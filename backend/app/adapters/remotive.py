"""Remotive adapter — public JSON API (04_TRD §4.1)."""

from __future__ import annotations

import datetime

from app.adapters.base import (
    NormalizedJob,
    RawJob,
    SourceAdapter,
    clean,
    norm_skills,
    parse_dt,
    strip_html,
)


class RemotiveAdapter(SourceAdapter):
    platform = "remotive"
    ENDPOINT = "https://remotive.com/api/remote-jobs"

    async def fetch(self, since: datetime.datetime | None = None) -> list[RawJob]:
        data = await self._get_json(self.ENDPOINT)
        jobs = data.get("jobs") if isinstance(data, dict) else None
        return [x for x in jobs if isinstance(x, dict)] if isinstance(jobs, list) else []

    def normalize(self, raw: RawJob) -> NormalizedJob:
        title = clean(raw.get("title"))  # type: ignore[arg-type]
        if not title:
            raise ValueError("missing title")
        return NormalizedJob(
            platform=self.platform,
            external_id=str(raw["id"]),
            title=title,
            description=strip_html(raw.get("description")),  # type: ignore[arg-type]
            company=clean(raw.get("company_name")) or None,  # type: ignore[arg-type]
            category=clean(raw.get("category")) or None,  # type: ignore[arg-type]
            skills=norm_skills(raw.get("tags")),
            url=str(raw.get("url") or ""),
            posted_at=parse_dt(raw.get("publication_date")),
            raw=dict(raw),
        )
