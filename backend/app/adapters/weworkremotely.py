"""WeWorkRemotely adapter — per-category RSS feeds (04_TRD §4.1).

Parsed with the stdlib XML parser (robust for RSS; not a new dependency). Feed
titles are usually "Company: Position" — split into company + title.
"""

from __future__ import annotations

import datetime
from xml.etree import ElementTree as ET  # noqa: N817

from app.adapters.base import (
    NormalizedJob,
    RawJob,
    SourceAdapter,
    clean,
    parse_dt,
    strip_html,
)

# A representative set of category feeds (free, read-only).
FEEDS = (
    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-design-jobs.rss",
    "https://weworkremotely.com/categories/remote-writing-jobs.rss",
)


def parse_items(xml_text: str, category: str | None = None) -> list[RawJob]:
    """Turn an RSS document into a list of raw item dicts."""
    root = ET.fromstring(xml_text)  # noqa: S314 — trusted public feed, no DTDs used
    items: list[RawJob] = []
    for item in root.iter("item"):
        row: RawJob = {child.tag: (child.text or "") for child in item}
        if category and "category" not in row:
            row["category"] = category
        items.append(row)
    return items


class WeWorkRemotelyAdapter(SourceAdapter):
    platform = "wwr"

    async def fetch(self, since: datetime.datetime | None = None) -> list[RawJob]:
        rows: list[RawJob] = []
        for feed in FEEDS:
            try:
                text = await self._get_text(feed)
                rows.extend(parse_items(text))
            except Exception:  # noqa: BLE001 — one category feed failing is non-fatal
                continue
        return rows

    def normalize(self, raw: RawJob) -> NormalizedJob:
        raw_title = clean(raw.get("title"))  # type: ignore[arg-type]
        if not raw_title:
            raise ValueError("missing title")
        company: str | None = None
        title = raw_title
        if ": " in raw_title:
            company, _, title = raw_title.partition(": ")
            company = clean(company) or None
            title = clean(title) or raw_title
        link = str(raw.get("link") or "")
        return NormalizedJob(
            platform=self.platform,
            external_id=str(raw.get("guid") or link),
            title=title,
            description=strip_html(raw.get("description")),  # type: ignore[arg-type]
            company=company,
            category=clean(raw.get("category")) or None,  # type: ignore[arg-type]
            url=link,
            posted_at=parse_dt(raw.get("pubDate")),
            raw=dict(raw),
        )
