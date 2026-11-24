"""RemoteOK adapter — public JSON endpoint (04_TRD §4.1)."""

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
    to_decimal,
)


class RemoteOKAdapter(SourceAdapter):
    platform = "remoteok"
    ENDPOINT = "https://remoteok.com/api"

    async def fetch(self, since: datetime.datetime | None = None) -> list[RawJob]:
        data = await self._get_json(self.ENDPOINT)
        items = data if isinstance(data, list) else []
        # The first element is a legal/metadata notice with no "id" — drop it.
        return [x for x in items if isinstance(x, dict) and x.get("id")]

    def normalize(self, raw: RawJob) -> NormalizedJob:
        title = clean(raw.get("position") or raw.get("title"))  # type: ignore[arg-type]
        if not title:
            raise ValueError("missing title")
        return NormalizedJob(
            platform=self.platform,
            external_id=str(raw["id"]),
            title=title,
            description=strip_html(raw.get("description")),  # type: ignore[arg-type]
            company=clean(raw.get("company")) or None,  # type: ignore[arg-type]
            skills=norm_skills(raw.get("tags")),
            budget_min=to_decimal(raw.get("salary_min")),
            budget_max=to_decimal(raw.get("salary_max")),
            url=str(raw.get("url") or raw.get("apply_url") or ""),
            posted_at=parse_dt(raw.get("date") or raw.get("epoch")),
            raw=dict(raw),
        )
