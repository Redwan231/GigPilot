"""Jobs feed + detail (P2-6, derives US-B1–B3, 02_AppFlow §4.5–4.6, 04_TRD §4.3).

`jobs` is a global table; the per-user score is joined from `scores` (RLS +
explicit user filter scope it to the caller). Null-budget jobs are never hidden
by a budget filter. List results are opaque-cursor paginated (offset-based).
"""

import base64
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import LLMError
from app.api.deps import get_current_user_id, get_tenant_db
from app.core.redis import get_redis
from app.db.models.job import Job
from app.db.models.proposal import Proposal
from app.db.models.score import Score
from app.db.models.user import Profile, Subscription
from app.schemas.drafting import DraftResponse
from app.schemas.jobs import (
    JobDetail,
    JobList,
    JobListItem,
    ProposalSummary,
    ScoreDetail,
    ScoreSummary,
)
from app.schemas.scoring import ReasoningResponse, ScoreResponse
from app.services.credits import CreditsExhausted, consume_draft_credit, has_credit
from app.services.drafting import DraftFailed, generate_draft_for_job
from app.services.scoring import (
    ProfileRequired,
    ScoringCapExceeded,
    generate_reasoning,
    score_job,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])

MAX_LIMIT = 50
DEFAULT_LIMIT = 20


def _encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(str(offset).encode()).decode()


def _decode_cursor(cursor: str) -> int:
    try:
        return max(0, int(base64.urlsafe_b64decode(cursor.encode()).decode()))
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid cursor."
        ) from None


def _latest_score_subq(user_id: uuid.UUID):  # type: ignore[no-untyped-def]
    """DISTINCT ON (job_id): the caller's most recent score per job."""
    return (
        select(
            Score.job_id.label("job_id"),
            Score.score.label("score"),
            Score.confidence.label("confidence"),
            Score.dimensions.label("dimensions"),
        )
        .where(Score.user_id == user_id)
        .distinct(Score.job_id)
        .order_by(Score.job_id, Score.created_at.desc())
        .subquery()
    )


@router.get("", response_model=JobList)
async def list_jobs(
    platform: str | None = Query(None),
    category: str | None = Query(None),
    skill: str | None = Query(None),
    budget_min: Decimal | None = Query(None, ge=0),
    budget_max: Decimal | None = Query(None, ge=0),
    min_score: int | None = Query(None, ge=0, le=100),
    sort: str = Query("newest", pattern="^(newest|score)$"),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    cursor: str | None = Query(None),
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> JobList:
    offset = _decode_cursor(cursor) if cursor else 0
    latest = _latest_score_subq(user_id)

    stmt = select(
        Job, latest.c.score, latest.c.confidence, latest.c.dimensions
    ).outerjoin(latest, latest.c.job_id == Job.id)
    stmt = stmt.where(Job.is_active.is_(True))

    if platform:
        stmt = stmt.where(Job.platform == platform)
    if category:
        stmt = stmt.where(Job.category == category)
    if skill:
        stmt = stmt.where(Job.skills.contains([skill.lower()]))
    # Budget filters only constrain jobs that HAVE a value; null-budget stays in.
    if budget_min is not None:
        stmt = stmt.where(or_(Job.budget_max.is_(None), Job.budget_max >= budget_min))
    if budget_max is not None:
        stmt = stmt.where(or_(Job.budget_min.is_(None), Job.budget_min <= budget_max))
    if min_score is not None:
        stmt = stmt.where(latest.c.score >= min_score)

    if sort == "score":
        stmt = stmt.order_by(
            latest.c.score.desc().nulls_last(),
            Job.posted_at.desc().nulls_last(),
            Job.id.desc(),
        )
    else:
        stmt = stmt.order_by(Job.posted_at.desc().nulls_last(), Job.id.desc())

    stmt = stmt.offset(offset).limit(limit + 1)
    rows = (await db.execute(stmt)).all()
    has_more = len(rows) > limit
    rows = rows[:limit]

    items: list[JobListItem] = []
    for job, score, confidence, dimensions in rows:
        item = JobListItem.model_validate(job)
        if score is not None:
            item.score = ScoreSummary(score=score, confidence=confidence, dimensions=dimensions)
        items.append(item)

    next_cursor = _encode_cursor(offset + limit) if has_more else None
    return JobList(items=items, next_cursor=next_cursor)


@router.get("/{job_id}", response_model=JobDetail)
async def get_job(
    job_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> JobDetail:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    score = await db.scalar(
        select(Score)
        .where(Score.user_id == user_id, Score.job_id == job_id)
        .order_by(Score.created_at.desc())
        .limit(1)
    )
    proposals = await db.scalars(
        select(Proposal)
        .where(Proposal.user_id == user_id, Proposal.job_id == job_id)
        .order_by(Proposal.created_at.desc())
    )

    detail = JobDetail.model_validate(job)
    if score is not None:
        detail.score = ScoreDetail(
            score=score.score,
            confidence=score.confidence,
            dimensions=score.dimensions,
            reasoning=score.reasoning,
        )
    detail.proposals = [ProposalSummary.model_validate(p) for p in proposals]
    return detail


@router.post("/{job_id}/score", response_model=ScoreResponse)
async def score_job_endpoint(
    job_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
    redis=Depends(get_redis),  # type: ignore[no-untyped-def]
) -> ScoreResponse:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    profile = await db.get(Profile, user_id)
    subscription = await db.get(Subscription, user_id)
    tier = subscription.tier if subscription is not None else "free"

    try:
        row, cached = await score_job(
            db, redis, user_id=user_id, job=job, profile=profile, tier=tier
        )
    except ProfileRequired:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Complete your profile before scoring jobs.",
        ) from None
    except ScoringCapExceeded as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily scoring limit of {exc.limit} reached. Resets at 00:00 UTC.",
        ) from None

    return ScoreResponse(
        score=row.score,
        confidence=row.confidence,
        dimensions=row.dimensions,
        reasoning=row.reasoning,
        profile_version=row.profile_version,
        cached=cached,
    )


@router.get("/{job_id}/score/why", response_model=ReasoningResponse)
async def score_why(
    job_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> ReasoningResponse:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    score = await db.scalar(
        select(Score)
        .where(Score.user_id == user_id, Score.job_id == job_id)
        .order_by(Score.created_at.desc())
        .limit(1)
    )
    if score is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Score this job first."
        )
    reasoning, cached = await generate_reasoning(db, user_id=user_id, job=job, score=score)
    return ReasoningResponse(reasoning=reasoning, cached=cached)


@router.post("/{job_id}/draft", response_model=DraftResponse)
async def draft_proposal(
    job_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_tenant_db),
) -> DraftResponse:
    job = await db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    # Pre-check so we never call the model when the user is out of credits.
    if not await has_credit(db, user_id):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="You've used all your drafts this month. Upgrade to Pro for more.",
        )

    profile = await db.get(Profile, user_id)
    try:
        draft, voice_matched = await generate_draft_for_job(
            db, user_id=user_id, job=job, profile=profile
        )
    except (LLMError, DraftFailed):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Draft failed — your credit was not charged. Retry.",
        ) from None

    # Deduct only on success (atomic check+increment under a row lock).
    try:
        remaining = await consume_draft_credit(db, user_id)
    except CreditsExhausted:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="You've used all your drafts this month. Upgrade to Pro for more.",
        ) from None
    return DraftResponse(draft=draft, voice_matched=voice_matched, credits_remaining=remaining)
