"""P4-11 — the seed/demo script builds a demo Pro user + a populated feed (PRD §5).

Exercises the script's DB-side building blocks against the test DB (the autouse
embedding stub makes voice embedding deterministic/offline). Live aggregation and
the CLI wrapper are covered by running `python -m app.scripts.seed_demo`.
"""

from sqlalchemy import func, select

from app.config import settings
from app.db.models.job import Job
from app.db.models.sample import SampleChunk, WritingSample
from app.db.models.user import Profile, Subscription, User
from app.db.session import system_session
from app.scripts import seed_demo


async def test_p4_11_seeds_pro_user_profile_samples_and_jobs(clean_db: None) -> None:
    async with system_session() as session:
        user_id = await seed_demo._upsert_demo_user(session, "demo@example.com", "demopass123")
        embedded = await seed_demo._seed_samples(session, user_id)
        inserted = await seed_demo._ensure_jobs(session)

    async with system_session() as session:
        user = await session.get(User, user_id)
        profile = await session.get(Profile, user_id)
        sub = await session.get(Subscription, user_id)
        sample_count = await session.scalar(
            select(func.count()).select_from(WritingSample).where(WritingSample.user_id == user_id)
        )
        chunk_count = await session.scalar(
            select(func.count()).select_from(SampleChunk).where(SampleChunk.user_id == user_id)
        )
        job_count = await session.scalar(select(func.count()).select_from(Job))

    # Demo user is a verified, complete Pro account.
    assert user is not None and user.email_verified and user.profile_complete
    assert profile is not None and profile.display_name and len(profile.skills) >= 3
    assert sub is not None and sub.tier == "pro"
    assert sub.drafts_quota == settings.pro_drafts_per_month
    assert sub.drafts_used == 0

    # Samples stored and embedded (voice RAG ready) + a populated feed.
    assert sample_count == len(seed_demo.SAMPLES)
    assert embedded is True
    assert chunk_count > 0
    assert inserted == len(seed_demo.DEMO_JOBS)
    assert job_count == len(seed_demo.DEMO_JOBS)


async def test_p4_11_is_idempotent(clean_db: None) -> None:
    async with system_session() as session:
        uid1 = await seed_demo._upsert_demo_user(session, "demo2@example.com", "pw12345678")
        await seed_demo._seed_samples(session, uid1)
        await seed_demo._ensure_jobs(session)

    # Re-run: same user, samples replaced (not duplicated), no duplicate jobs.
    async with system_session() as session:
        uid2 = await seed_demo._upsert_demo_user(session, "demo2@example.com", "pw12345678")
        await seed_demo._seed_samples(session, uid2)
        again = await seed_demo._ensure_jobs(session)

    assert uid1 == uid2
    async with system_session() as session:
        samples = await session.scalar(
            select(func.count()).select_from(WritingSample).where(WritingSample.user_id == uid1)
        )
        jobs = await session.scalar(select(func.count()).select_from(Job))
    assert samples == len(seed_demo.SAMPLES)  # replaced, not accumulated
    assert again == 0  # jobs already present -> nothing re-inserted
    assert jobs == len(seed_demo.DEMO_JOBS)
