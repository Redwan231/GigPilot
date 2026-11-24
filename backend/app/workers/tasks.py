"""Celery tasks. `aggregate_jobs` fetches all sources, upserts into the global
`jobs` table (idempotent on platform+external_id) and records source health
(P2-5, derives US-B1, 04_TRD §6).

Each source runs in its own transaction so one source failing never drops the
others (per-source isolation). Writes go through the privileged system session —
`jobs`/`source_health` are global tables, never touched by the tenant path.
"""

from __future__ import annotations

import asyncio
import datetime

from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.adapters.base import NormalizedJob, SourceAdapter
from app.adapters.himalayas import HimalayasAdapter
from app.adapters.remoteok import RemoteOKAdapter
from app.adapters.remotive import RemotiveAdapter
from app.adapters.weworkremotely import WeWorkRemotelyAdapter
from app.db.models.job import Job
from app.db.models.source_health import SourceHealth
from app.db.session import system_session
from app.workers.celery_app import celery_app

DOWN_THRESHOLD = 3  # consecutive failures before a source is marked "down"

_UPSERT_COLS = (
    "title",
    "description",
    "company",
    "category",
    "skills",
    "budget_min",
    "budget_max",
    "currency",
    "url",
    "posted_at",
    "is_active",
    "raw",
    "fetched_at",
)


def default_adapters() -> list[SourceAdapter]:
    return [
        RemoteOKAdapter(),
        RemotiveAdapter(),
        HimalayasAdapter(),
        WeWorkRemotelyAdapter(),
    ]


async def _upsert_jobs(session, jobs: list[NormalizedJob]) -> int:  # type: ignore[no-untyped-def]
    now = datetime.datetime.now(datetime.UTC)
    count = 0
    for job in jobs:
        values = job.model_dump()
        values["fetched_at"] = now
        stmt = pg_insert(Job).values(**values)
        stmt = stmt.on_conflict_do_update(
            constraint="uq_jobs_platform_external",
            set_={c: stmt.excluded[c] for c in _UPSERT_COLS},
        )
        await session.execute(stmt)
        count += 1
    return count


async def _mark_health(session, platform: str, ok: bool, now: datetime.datetime) -> None:  # type: ignore[no-untyped-def]
    row = await session.get(SourceHealth, platform)
    if row is None:
        row = SourceHealth(platform=platform)
        session.add(row)
    if ok:
        row.status = "healthy"
        row.last_success_at = now
        row.consecutive_failures = 0
    else:
        row.consecutive_failures = (row.consecutive_failures or 0) + 1
        row.last_error_at = now
        row.status = "down" if row.consecutive_failures >= DOWN_THRESHOLD else "degraded"


async def run_aggregation(
    adapters: list[SourceAdapter] | None = None,
    since: datetime.datetime | None = None,
) -> dict[str, int]:
    """Fetch + upsert every source; return per-platform upsert counts."""
    adapters = adapters if adapters is not None else default_adapters()
    results: dict[str, int] = {}
    for adapter in adapters:
        now = datetime.datetime.now(datetime.UTC)
        try:
            jobs = await adapter.fetch_normalized(since)
            async with system_session() as session:
                count = await _upsert_jobs(session, jobs)
                await _mark_health(session, adapter.platform, True, now)
            results[adapter.platform] = count
        except Exception:  # noqa: BLE001 — isolate per source; record and continue
            async with system_session() as session:
                await _mark_health(session, adapter.platform, False, now)
            results[adapter.platform] = 0
    return results


@celery_app.task(name="app.workers.tasks.aggregate_jobs")
def aggregate_jobs() -> dict[str, int]:
    return asyncio.run(run_aggregation())
