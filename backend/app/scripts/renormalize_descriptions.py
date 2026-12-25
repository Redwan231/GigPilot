"""One-off script: re-apply strip_html() to existing job descriptions.

Reads raw["description"] (the original HTML from the source) for every job row
and overwrites the flat `description` column with the structure-preserving
version. Safe to re-run (idempotent).

Run from backend/:
    python -m app.scripts.renormalize_descriptions
"""

from __future__ import annotations

import asyncio
import os

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.adapters.base import strip_html
from app.db.models.job import Job


async def renormalize() -> None:
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise SystemExit("DATABASE_URL is not set")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

    engine = create_async_engine(url)
    async with AsyncSession(engine) as session:
        rows = (await session.execute(select(Job))).scalars().all()
        updated = 0
        for job in rows:
            raw_desc = (job.raw or {}).get("description", "")
            if not raw_desc:
                continue
            new_desc = strip_html(raw_desc)
            if new_desc != job.description:
                job.description = new_desc
                updated += 1
        if updated:
            await session.commit()
        print(f"Renormalized {updated}/{len(rows)} job descriptions.")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(renormalize())
