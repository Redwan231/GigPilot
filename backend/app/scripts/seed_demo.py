"""P4-11 — seed/demo script (PRD §5).

Create (or reset) a demo **Pro** user with a complete profile and writing
samples, then populate the job feed so judges open a live, non-empty app.

Run (from backend/, with DATABASE_URL pointing at the target DB):
    python -m app.scripts.seed_demo
    python -m app.scripts.seed_demo --email demo@gigpilot.app --password demopass123

What it does:
  1. Upserts the demo user (email-verified, profile_complete) + a Pro subscription.
  2. Adds two writing samples and embeds them best-effort (voice RAG). If the
     embedding provider is unavailable the samples are still stored; drafting
     then falls back to cold-start.
  3. Runs the real aggregation to fetch jobs from the source adapters. If that
     yields an empty feed (e.g. offline), inserts a few demo jobs so the feed is
     never blank.

Idempotent: re-running resets the demo user's profile/samples/subscription and
re-aggregates. It never touches other users.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.ai import embeddings
from app.config import settings
from app.core import security
from app.db.models.job import Job
from app.db.models.sample import SampleChunk, WritingSample
from app.db.models.user import Profile, Subscription, User
from app.db.session import system_session
from app.guardrails.pii import redact_pii
from app.workers.tasks import run_aggregation

DEFAULT_EMAIL = "demo@gigpilot.app"
DEFAULT_PASSWORD = "demopass123"

SAMPLES = [
    (
        "Hi there — I noticed you need a reliable backend for your SaaS. I've shipped "
        "several FastAPI + Postgres services end to end, with async SQLAlchemy, clean "
        "migrations and real test coverage. I'd start by mapping your data model and "
        "the two riskiest endpoints, then deliver a thin vertical slice in week one so "
        "you can feel the shape early. Happy to share a repo walkthrough."
    ),
    (
        "Thanks for the detailed brief. My approach is pragmatic: get a working, "
        "observable path to production first, then harden. For this project I'd wire "
        "auth, the core resource API and CI, and keep you in the loop with short daily "
        "notes. I write small, reviewable PRs and I don't disappear — you'll always "
        "know where things stand."
    ),
]

DEMO_JOBS = [
    {
        "platform": "remoteok",
        "external_id": "demo-1",
        "title": "Senior Python / FastAPI Engineer (Remote)",
        "description": "Build and scale an async FastAPI + Postgres backend for a "
        "growing SaaS. Experience with SQLAlchemy 2.0, Alembic and pgvector a plus.",
        "company": "Northwind SaaS",
        "category": "Software",
        "skills": ["python", "fastapi", "postgres", "sqlalchemy"],
        "budget_min": 6000,
        "budget_max": 9000,
        "currency": "USD",
    },
    {
        "platform": "remotive",
        "external_id": "demo-2",
        "title": "Backend Developer — Python, Celery, Redis",
        "description": "Own our background job pipeline: Celery workers, Redis, "
        "idempotent upserts and retries. Must care about reliability and tests.",
        "company": "Brightloop",
        "category": "Software",
        "skills": ["python", "celery", "redis"],
        "budget_min": 5000,
        "budget_max": 7500,
        "currency": "USD",
    },
    {
        "platform": "himalayas",
        "external_id": "demo-3",
        "title": "Full-Stack Engineer (Next.js + FastAPI)",
        "description": "Ship product features across a Next.js 14 App Router frontend "
        "and a FastAPI backend. TypeScript, Tailwind, TanStack Query.",
        "company": "Cartwheel",
        "category": "Software",
        "skills": ["typescript", "nextjs", "fastapi", "tailwind"],
        "budget_min": None,
        "budget_max": None,
        "currency": "USD",
    },
    {
        "platform": "weworkremotely",
        "external_id": "demo-4",
        "title": "Platform Engineer — Postgres & pgvector",
        "description": "Help us build retrieval features on Postgres + pgvector (HNSW, "
        "cosine). You know indexes, query plans and how to keep embeddings fresh.",
        "company": "Vectorly",
        "category": "Software",
        "skills": ["postgres", "pgvector", "python"],
        "budget_min": 7000,
        "budget_max": 11000,
        "currency": "USD",
    },
]


def _add_one_month(d: datetime.date) -> datetime.date:
    import calendar

    year = d.year + (d.month // 12)
    month = d.month % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return datetime.date(year, month, day)


async def _upsert_demo_user(session, email: str, password: str) -> uuid.UUID:
    user = await session.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, password_hash=security.hash_password(password))
        session.add(user)
        await session.flush()
    else:
        user.password_hash = security.hash_password(password)
    user.email_verified = True
    user.profile_complete = True
    await session.flush()

    # Profile (complete).
    profile = await session.get(Profile, user.id)
    if profile is None:
        profile = Profile(user_id=user.id, display_name="Demo Dev", primary_category="Software")
        session.add(profile)
    profile.display_name = "Demo Dev"
    profile.primary_category = "Software"
    profile.skills = ["python", "fastapi", "postgres", "celery", "typescript"]
    profile.experience_level = "senior"
    profile.hourly_rate = 80
    profile.bio = "Backend-leaning full-stack engineer. Ships reliable APIs."

    # Pro subscription.
    today = datetime.date.today()
    sub = await session.get(Subscription, user.id)
    if sub is None:
        sub = Subscription(user_id=user.id, period_start=today, drafts_quota=0)
        session.add(sub)
    sub.tier = "pro"
    sub.period_start = today
    sub.period_end = _add_one_month(today)
    sub.drafts_quota = settings.pro_drafts_per_month
    sub.drafts_used = 0
    await session.flush()
    return user.id


async def _seed_samples(session, user_id: uuid.UUID) -> bool:
    """Replace the demo user's samples; embed best-effort. Returns True if
    embeddings were written."""
    await session.execute(delete(WritingSample).where(WritingSample.user_id == user_id))
    await session.flush()

    embedded = False
    for text_ in SAMPLES:
        sample = WritingSample(user_id=user_id, source_type="paste", content=text_)
        session.add(sample)
        await session.flush()
        try:
            chunks = embeddings.chunk_text(redact_pii(sample.content))
            if chunks:
                vectors = await embeddings.embed_texts(chunks)
                for idx, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
                    session.add(
                        SampleChunk(
                            sample_id=sample.id,
                            user_id=user_id,
                            chunk_index=idx,
                            content=chunk,
                            embedding=vector,
                        )
                    )
                await session.flush()
                embedded = True
        except Exception as exc:  # noqa: BLE001 — embedding is best-effort for the demo
            print(f"  (embedding skipped: {type(exc).__name__}: {exc})")
    return embedded


async def _ensure_jobs(session) -> int:
    now = datetime.datetime.now(datetime.UTC)
    inserted = 0
    for job in DEMO_JOBS:
        values = {
            **job,
            "url": f"https://example.com/{job['platform']}/{job['external_id']}",
            "raw": {},
            "posted_at": now,
        }
        stmt = pg_insert(Job).values(**values)
        stmt = stmt.on_conflict_do_nothing(constraint="uq_jobs_platform_external")
        result = await session.execute(stmt)
        inserted += result.rowcount or 0
    await session.flush()
    return inserted


async def seed(email: str, password: str) -> None:
    async with system_session() as session:
        user_id = await _upsert_demo_user(session, email, password)
        embedded = await _seed_samples(session, user_id)
    print(f"✓ demo Pro user ready: {email} (voice embeddings: {'yes' if embedded else 'no'})")

    # Fetch real jobs; fall back to demo jobs if the feed is empty.
    try:
        results = await run_aggregation()
        fetched = sum(results.values())
        print(f"✓ aggregation fetched {fetched} job(s): {results}")
    except Exception as exc:  # noqa: BLE001
        fetched = 0
        print(f"  (aggregation failed: {type(exc).__name__}: {exc})")

    async with system_session() as session:
        total = await session.scalar(select(func.count()).select_from(Job))
        if (total or 0) == 0:
            added = await _ensure_jobs(session)
            print(f"✓ feed was empty — inserted {added} demo job(s)")
        else:
            print(f"✓ feed populated: {total} job(s) total")

    print(f"\nDone. Log in as {email} / {password} to see a populated app.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed a demo Pro user + jobs (PRD §5).")
    parser.add_argument("--email", default=DEFAULT_EMAIL)
    parser.add_argument("--password", default=DEFAULT_PASSWORD)
    args = parser.parse_args()
    asyncio.run(seed(args.email, args.password))


if __name__ == "__main__":
    main()
