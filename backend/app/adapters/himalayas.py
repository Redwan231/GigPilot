"""Himalayas adapter — public JSON API (04_TRD §4.1)."""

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


class HimalayasAdapter(SourceAdapter):
    platform = "himalayas"
    ENDPOINT = "https://himalayas.app/jobs/api"

    async def fetch(self, since: datetime.datetime | None = None) -> list[RawJob]:
        data = await self._get_json(self.ENDPOINT)
        jobs = data.get("jobs") if isinstance(data, dict) else None
        return [x for x in jobs if isinstance(x, dict)] if isinstance(jobs, list) else []

    def normalize(self, raw: RawJob) -> NormalizedJob:
        title = clean(raw.get("title"))  # type: ignore[arg-type]
        if not title:
            raise ValueError("missing title")
        categories = raw.get("categories")
        category = None
        if isinstance(categories, (list, tuple)) and categories:
            category = clean(str(categories[0])) or None
        return NormalizedJob(
            platform=self.platform,
            external_id=str(raw.get("guid") or raw.get("id")),
            title=title,
            description=strip_html(raw.get("description")),  # type: ignore[arg-type]
            company=clean(raw.get("companyName")) or None,  # type: ignore[arg-type]
            category=category,
            skills=norm_skills(raw.get("categories")),
            url=str(raw.get("applicationLink") or raw.get("url") or ""),
            posted_at=parse_dt(raw.get("pubDate")),
            raw=dict(raw),
        )
