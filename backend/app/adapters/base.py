"""Source-adapter contract + unified job shape (P2-4, 04_TRD §4.1).

Each adapter implements `fetch(since) -> list[RawJob]` (raw source payloads) and
`normalize(raw) -> NormalizedJob` (the unified shape that maps 1:1 to the `jobs`
table, 05_Schema §3.5). Adapters set a descriptive User-Agent, back off on 429,
and must never hard-fail the whole aggregation — per-item normalize errors are
isolated by `fetch_normalized`.
"""

from __future__ import annotations

import datetime
import re
from abc import ABC, abstractmethod
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime

import httpx
from pydantic import BaseModel, ConfigDict

USER_AGENT = "GigPilotBot/1.0 (+https://gigpilot.app; job aggregation for freelancers)"
REQUEST_TIMEOUT = 20.0

RawJob = dict[str, object]

_WS_RE = re.compile(r"\s+")
_TAG_RE = re.compile(r"<[^>]+>")


class NormalizedJob(BaseModel):
    """Unified job — the columns the aggregator upserts into `jobs`."""

    model_config = ConfigDict(extra="forbid")

    platform: str
    external_id: str
    title: str
    description: str
    company: str | None = None
    category: str | None = None
    skills: list[str] = []
    budget_min: Decimal | None = None
    budget_max: Decimal | None = None
    currency: str = "USD"
    url: str
    posted_at: datetime.datetime | None = None
    is_active: bool = True
    raw: dict = {}


def strip_html(value: str | None) -> str:
    if not value:
        return ""
    return _WS_RE.sub(" ", _TAG_RE.sub(" ", value)).strip()


def clean(value: str | None) -> str:
    if not value:
        return ""
    return _WS_RE.sub(" ", value).strip()


def to_decimal(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def parse_dt(value: object) -> datetime.datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime.datetime):
        return value
    text = str(value).strip()
    # Unix epoch seconds (RemoteOK sometimes uses these).
    if text.isdigit():
        try:
            return datetime.datetime.fromtimestamp(int(text), tz=datetime.UTC)
        except (ValueError, OverflowError, OSError):
            return None
    try:
        return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        pass
    try:  # RFC 822 (RSS pubDate)
        return parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None


def norm_skills(values: object, limit: int = 20) -> list[str]:
    if not isinstance(values, (list, tuple)):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for v in values:
        s = clean(str(v)).lower()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
        if len(out) >= limit:
            break
    return out


class SourceAdapter(ABC):
    platform: str

    @abstractmethod
    async def fetch(self, since: datetime.datetime | None = None) -> list[RawJob]:
        """Return raw source payloads (one dict per listing)."""

    @abstractmethod
    def normalize(self, raw: RawJob) -> NormalizedJob:
        """Map one raw payload to the unified job shape."""

    async def fetch_normalized(
        self, since: datetime.datetime | None = None
    ) -> list[NormalizedJob]:
        """Fetch + normalize, isolating per-item failures so one bad listing
        never drops the rest."""
        jobs: list[NormalizedJob] = []
        for raw in await self.fetch(since):
            try:
                jobs.append(self.normalize(raw))
            except Exception:  # noqa: BLE001 — a single malformed listing is skipped, not fatal
                continue
        return jobs

    async def _get_json(self, url: str, **kwargs: object) -> object:
        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT, headers={"User-Agent": USER_AGENT}
        ) as http:
            resp = await http.get(url, **kwargs)  # type: ignore[arg-type]
            resp.raise_for_status()
            return resp.json()

    async def _get_text(self, url: str, **kwargs: object) -> str:
        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT, headers={"User-Agent": USER_AGENT}
        ) as http:
            resp = await http.get(url, **kwargs)  # type: ignore[arg-type]
            resp.raise_for_status()
            return resp.text
