"""P2-5: aggregate_jobs upserts idempotently and records source health.
Per-source isolation. Derives US-B1, 04_TRD §6."""

import datetime

from sqlalchemy import text

from app.adapters.base import NormalizedJob, RawJob, SourceAdapter
from app.tests.conftest import engine
from app.workers.tasks import run_aggregation


class FakeAdapter(SourceAdapter):
    def __init__(self, platform: str, jobs: list[NormalizedJob], fail: bool = False) -> None:
        self.platform = platform
        self._jobs = jobs
        self._fail = fail

    async def fetch(self, since: datetime.datetime | None = None) -> list[RawJob]:
        if self._fail:
            raise RuntimeError("source down")
        return []

    def normalize(self, raw: RawJob) -> NormalizedJob:  # pragma: no cover
        raise NotImplementedError

    async def fetch_normalized(
        self, since: datetime.datetime | None = None
    ) -> list[NormalizedJob]:
        if self._fail:
            raise RuntimeError("source down")
        return self._jobs


def _job(ext_id: str, title: str = "Developer", platform: str = "remoteok") -> NormalizedJob:
    return NormalizedJob(
        platform=platform,
        external_id=ext_id,
        title=title,
        description="desc",
        url=f"https://x/{ext_id}",
        skills=["python"],
    )


async def _count(platform: str, ext_id: str) -> int:
    async with engine.begin() as conn:
        r = await conn.execute(
            text("SELECT count(*) FROM jobs WHERE platform=:p AND external_id=:e"),
            {"p": platform, "e": ext_id},
        )
        return r.scalar_one()


async def _health(platform: str) -> tuple[str, int]:
    async with engine.begin() as conn:
        r = await conn.execute(
            text("SELECT status, consecutive_failures FROM source_health WHERE platform=:p"),
            {"p": platform},
        )
        row = r.one()
        return row[0], row[1]


async def test_upsert_and_mark_healthy(client) -> None:  # client → truncates jobs
    adapter = FakeAdapter("remoteok", [_job("a1"), _job("a2")])
    result = await run_aggregation(adapters=[adapter])
    assert result == {"remoteok": 2}
    assert await _count("remoteok", "a1") == 1
    status, failures = await _health("remoteok")
    assert status == "healthy"
    assert failures == 0


async def test_upsert_is_idempotent_and_updates(client) -> None:
    await run_aggregation(adapters=[FakeAdapter("remoteok", [_job("dup", title="Old")])])
    await run_aggregation(adapters=[FakeAdapter("remoteok", [_job("dup", title="New")])])
    assert await _count("remoteok", "dup") == 1  # no duplicate row
    async with engine.begin() as conn:
        title = await conn.scalar(
            text("SELECT title FROM jobs WHERE platform='remoteok' AND external_id='dup'")
        )
    assert title == "New"  # upsert updated the row


async def test_same_external_id_different_platform_is_two_rows(client) -> None:
    await run_aggregation(adapters=[FakeAdapter("remoteok", [_job("shared", platform="remoteok")])])
    await run_aggregation(adapters=[FakeAdapter("remotive", [_job("shared", platform="remotive")])])
    assert await _count("remoteok", "shared") == 1
    assert await _count("remotive", "shared") == 1


async def test_p4_4_same_job_stored_once(client) -> None:
    """P4-4 gate (04_TRD §6): a job identified by (platform, external_id) is stored
    exactly once, whether it arrives twice in one fetch batch or across repeated
    aggregation runs. Dedup key is (platform, external_id) per TRD §6 — the only
    canonical dedup the aggregator performs.

    NOTE/FLAG: 02_AppFlow §6 additionally mentions cross-platform "fuzzy title"
    dedup. TRD §6 (the doc this task derives from) specifies ONLY
    (platform, external_id); no fuzzy cross-platform matching is implemented. See
    the Phase-4 note in the Progress Log / response flagging the doc conflict."""
    # Same external_id appears twice within a single fetch batch -> one row.
    dupe_batch = FakeAdapter("remoteok", [_job("same", title="A"), _job("same", title="B")])
    await run_aggregation(adapters=[dupe_batch])
    assert await _count("remoteok", "same") == 1

    # And again on a later run -> still one row (idempotent across runs).
    await run_aggregation(adapters=[FakeAdapter("remoteok", [_job("same", title="C")])])
    assert await _count("remoteok", "same") == 1


async def test_source_failure_marks_unhealthy_and_isolates(client) -> None:
    # reset the seeded row to a known baseline first (source_health is not truncated)
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE source_health SET status='healthy', consecutive_failures=0 "
                 "WHERE platform='himalayas'")
        )
    good = FakeAdapter("remoteok", [_job("ok1")])
    bad = FakeAdapter("himalayas", [], fail=True)
    result = await run_aggregation(adapters=[good, bad])

    assert result["remoteok"] == 1  # healthy source still aggregated
    assert result["himalayas"] == 0
    assert await _count("remoteok", "ok1") == 1

    status, failures = await _health("himalayas")
    assert failures == 1
    assert status == "degraded"  # down only at >= DOWN_THRESHOLD (P4-5)


async def test_p4_5_repeated_failure_marks_down_others_unaffected(client) -> None:
    """P4-5 gate (04_TRD §6): a source that keeps failing is marked 'down' at the
    consecutive-failure threshold, while a healthy source in the same run keeps
    aggregating — one adapter's outage never drops the others."""
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE source_health SET status='healthy', consecutive_failures=0 "
                 "WHERE platform='remotive'")
        )
    good = FakeAdapter("remoteok", [_job("alive")])
    bad = FakeAdapter("remotive", [], fail=True)

    for _ in range(3):  # DOWN_THRESHOLD consecutive failures
        result = await run_aggregation(adapters=[good, bad])
        assert result["remoteok"] == 1  # healthy source unaffected every run

    assert await _count("remoteok", "alive") == 1
    status, failures = await _health("remotive")
    assert failures == 3
    assert status == "down"
