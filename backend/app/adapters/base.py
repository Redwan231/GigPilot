"""Source-adapter contract + unified job shape (P2-4, 04_TRD §4.1).

Each adapter implements `fetch(since) -> list[RawJob]` (raw source payloads) and
`normalize(raw) -> NormalizedJob` (the unified shape that maps 1:1 to the `jobs`
table, 05_Schema §3.5). Adapters set a descriptive User-Agent, back off on 429,
and must never hard-fail the whole aggregation — per-item normalize errors are
isolated by `fetch_normalized`.
"""

from __future__ import annotations

import datetime
import html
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
_INLINE_WS_RE = re.compile(r"[^\S\n]+")
_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_END_RE = re.compile(r"</(?:p|div|h[1-6]|tr|li)>", re.IGNORECASE)
_BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
_LI_OPEN_RE = re.compile(r"<li[^>]*>", re.IGNORECASE)
_HEADING_OPEN_RE = re.compile(r"<h[1-6][^>]*>", re.IGNORECASE)
_MULTI_NL_RE = re.compile(r"\n{3,}")
_MOJIBAKE_RE = re.compile(r"[\xc2-\xef][\x80-\xbf]")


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
    text = value
    if _MOJIBAKE_RE.search(text):
        try:
            text = text.encode("latin-1").decode("utf-8")
        except (UnicodeDecodeError, UnicodeEncodeError):
            pass
    text = html.unescape(text)
    text = _HEADING_OPEN_RE.sub("\n\n", text)
    text = _LI_OPEN_RE.sub("\n• ", text)
    text = _BR_RE.sub("\n", text)
    text = _BLOCK_END_RE.sub("\n", text)
    text = _TAG_RE.sub("", text)
    lines = []
    for line in text.splitlines():
        lines.append(_INLINE_WS_RE.sub(" ", line).strip())
    text = "\n".join(lines)
    text = _MULTI_NL_RE.sub("\n\n", text)
    return text.strip()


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
