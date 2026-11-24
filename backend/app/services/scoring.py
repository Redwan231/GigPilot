"""Job scoring (P2-8, derives US-C1/C3, 04_TRD §5, §5b).

Flow: cache lookup by (user, job, profile_version) → on hit, return it free (no
AI, no cap). On miss: enforce the daily Redis cap (fail-open), build a terse
prompt over the 4 data-honest dimensions {skills, seniority, rate, freshness}
with the untrusted job text sanitized + delimited, call the LLM in JSON mode,
clamp the result and upsert it into `scores`.
"""

from __future__ import annotations

import datetime
import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.ai import llm
from app.config import settings
from app.db.models.job import Job
from app.db.models.proposal import Proposal
from app.db.models.score import Score
from app.db.models.user import Profile
from app.guardrails.injection import delimit, strip_injection
from app.guardrails.sanitize import sanitize

DIMS = ("skills", "seniority", "rate", "freshness")

SCORING_SYSTEM = (
    "You are GigPilot's job-fit scorer for a freelancer. Estimate a win-probability "
    "from 0-100 for how well the job fits the freelancer. Judge ONLY these four "
    "dimensions, each 0-100: skills (profile skills vs the job's needs), seniority "
    "(job level vs the freelancer's experience), rate (job budget vs the freelancer's "
    "hourly rate; if the job has no budget treat rate as neutral ~60, never penalize), "
    "freshness (newer postings score higher). Do NOT assess client history or "
    "competitor counts — that data does not exist for job boards. Return ONLY compact "
    'JSON: {"score":int,"confidence":number 0-1,"dims":{"skills":int,"seniority":int,'
    '"rate":int,"freshness":int}}.'
)


REASONING_SYSTEM = (
    "You explain a freelancer job-fit score. In 2-4 short sentences, say why the "
    "job earned this score, referencing the four dimensions (skills, seniority, "
    "rate, freshness). Be concrete and honest; do not invent data such as client "
    "history. Plain text, no preamble."
)


class ScoringCapExceeded(Exception):
    def __init__(self, limit: int) -> None:
        self.limit = limit
        super().__init__(f"daily scoring cap of {limit} reached")


class ProfileRequired(Exception):
    pass


def skill_overlap(profile_skills: list[str], job_skills: list[str]) -> float:
    """Fraction of the job's skills the profile covers (cheap non-AI pre-filter)."""
    job = {s.lower() for s in job_skills}
    if not job:
        return 0.0
    prof = {s.lower() for s in profile_skills}
    return len(prof & job) / len(job)


def _clamp_int(value: object, lo: int, hi: int, default: int) -> int:
    try:
        return max(lo, min(hi, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


async def _check_and_incr_cap(redis, user_id: uuid.UUID, limit: int) -> bool:  # type: ignore[no-untyped-def]
    """Increment today's counter; True if still within the cap. Fail-open on any
    Redis error (never block scoring because the cache is down) — P4-2."""
    key = f"score:{user_id}:{datetime.datetime.now(datetime.UTC):%Y%m%d}"
    try:
        n = await redis.incr(key)
        if n == 1:
            await redis.expire(key, 86_400)
        return n <= limit
    except Exception:  # noqa: BLE001 — fail-open
        return True


def _build_user_prompt(job: Job, profile: Profile) -> str:
    overlap = skill_overlap(list(profile.skills or []), list(job.skills or []))
    age_days = ""
    if job.posted_at is not None:
        delta = datetime.datetime.now(datetime.UTC) - job.posted_at
        age_days = f"{max(delta.days, 0)} days old"
    budget = "no budget listed"
    if job.budget_min is not None or job.budget_max is not None:
        budget = f"{job.budget_min or '?'}–{job.budget_max or '?'} {job.currency}"

    profile_summary = (
        f"Freelancer: level={profile.experience_level}, "
        f"hourly_rate={profile.hourly_rate or 'unset'} USD, "
        f"skills={', '.join(profile.skills or []) or 'none'}."
    )
    job_facts = (
        f"Job skills: {', '.join(job.skills or []) or 'none'}. "
        f"Skill overlap with profile: {overlap:.0%}. "
        f"Budget: {budget}. Posted: {age_days or 'unknown'}."
    )
    safe_title = strip_injection(sanitize(job.title, max_len=300))
    safe_desc = strip_injection(sanitize(job.description, max_len=4000))
    return (
        f"{profile_summary}\n{job_facts}\n"
        f"{delimit('job posting', f'{safe_title}\n{safe_desc}')}"
    )


async def build_feedback_line(session, user_id: uuid.UUID) -> str:  # type: ignore[no-untyped-def]
    """One bounded context line of the user's recent outcomes + top winning skills
    (US-E3, 04_TRD §5c). No training/weights — just retrieved context."""
    rows = await session.execute(
        select(Proposal.outcome, func.count())
        .where(
            Proposal.user_id == user_id,
            Proposal.outcome.in_(["won", "lost", "no_response"]),
        )
        .group_by(Proposal.outcome)
    )
    counts = {"won": 0, "lost": 0, "no_response": 0}
    for outcome, n in rows:
        counts[outcome] = n
    if sum(counts.values()) == 0:
        return ""

    skill = func.unnest(Job.skills).label("skill")
    skill_rows = await session.execute(
        select(skill, func.count().label("n"))
        .select_from(Proposal)
        .join(Job, Job.id == Proposal.job_id)
        .where(Proposal.user_id == user_id, Proposal.outcome == "won")
        .group_by(skill)
        .order_by(func.count().desc())
        .limit(3)
    )
    top = [r[0] for r in skill_rows]
    line = (
        f"This user's recent outcomes: won {counts['won']}, lost {counts['lost']}, "
        f"no-response {counts['no_response']}."
    )
    if top:
        line += f" They tend to win jobs needing: {', '.join(top)}."
    return line


async def score_job(
    session,  # type: ignore[no-untyped-def]
    redis,  # type: ignore[no-untyped-def]
    *,
    user_id: uuid.UUID,
    job: Job,
    profile: Profile | None,
    tier: str,
) -> tuple[Score, bool]:
    """Return (score_row, cached). Raises ScoringCapExceeded / ProfileRequired."""
    if profile is None:
        raise ProfileRequired

    cached = await session.scalar(
        select(Score).where(
            Score.user_id == user_id,
            Score.job_id == job.id,
            Score.profile_version == profile.profile_version,
        )
    )
    if cached is not None:
        return cached, True

    limit = settings.pro_scores_per_day if tier == "pro" else settings.free_scores_per_day
    if not await _check_and_incr_cap(redis, user_id, limit):
        raise ScoringCapExceeded(limit)

    user_prompt = _build_user_prompt(job, profile)
    feedback = await build_feedback_line(session, user_id)
    if feedback:
        user_prompt = f"{feedback}\n{user_prompt}"

    data = await llm.chat_json(
        session,
        system=SCORING_SYSTEM,
        user=user_prompt,
        operation="score",
        user_id=user_id,
        temperature=0.2,
        max_tokens=300,
    )

    raw_dims = data.get("dims", {}) if isinstance(data.get("dims"), dict) else {}
    dimensions = {d: _clamp_int(raw_dims.get(d), 0, 100, 50) for d in DIMS}
    score_val = _clamp_int(data.get("score"), 0, 100, round(sum(dimensions.values()) / 4))
    try:
        confidence = Decimal(str(data.get("confidence", 0.5)))
    except (TypeError, ValueError):
        confidence = Decimal("0.5")
    confidence = max(Decimal("0"), min(Decimal("1"), confidence))

    stmt = (
        pg_insert(Score)
        .values(
            user_id=user_id,
            job_id=job.id,
            profile_version=profile.profile_version,
            score=score_val,
            confidence=confidence,
            dimensions=dimensions,
        )
        .on_conflict_do_update(
            constraint="uq_scores_user_job_version",
            set_={"score": score_val, "confidence": confidence, "dimensions": dimensions},
        )
        .returning(Score.id)
    )
    score_id = await session.scalar(stmt)
    await session.flush()
    row = await session.get(Score, score_id)
    return row, False


async def generate_reasoning(
    session,  # type: ignore[no-untyped-def]
    *,
    user_id: uuid.UUID,
    job: Job,
    score: Score,
) -> tuple[str, bool]:
    """Return (reasoning, cached). Lazily generate per-dimension reasoning on the
    first 'Why?' request and cache it on the score row (US-C2, 04_TRD §5.3)."""
    if score.reasoning:
        return score.reasoning, True

    safe_title = strip_injection(sanitize(job.title, max_len=300))
    safe_desc = strip_injection(sanitize(job.description, max_len=2000))
    user_prompt = (
        f"Score: {score.score}/100. Dimensions: {score.dimensions}.\n"
        f"{delimit('job posting', f'{safe_title}\n{safe_desc}')}"
    )
    reasoning = await llm.chat_text(
        session,
        system=REASONING_SYSTEM,
        user=user_prompt,
        operation="score_reasoning",
        user_id=user_id,
        temperature=0.3,
        max_tokens=250,
    )
    score.reasoning = reasoning.strip()
    await session.flush()
    return score.reasoning, False
