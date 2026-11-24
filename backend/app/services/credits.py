"""Draft credit accounting (P2-12, derives US-D4/F1–F3, 05_Schema §3.8).

The DB subscription row is the source of truth (`drafts_used < drafts_quota`).
A credit is consumed only on draft success, via an atomic check+increment under
a row lock (`SELECT … FOR UPDATE`). The monthly period auto-resets when the
current period has ended. Scoring is NOT metered here (it has a daily Redis cap).
"""

from __future__ import annotations

import calendar
import datetime
import uuid

from sqlalchemy import select

from app.config import settings
from app.db.models.user import Subscription


class CreditsExhausted(Exception):
    def __init__(self, quota: int) -> None:
        self.quota = quota
        super().__init__(f"draft quota of {quota} exhausted")


def _add_one_month(d: datetime.date) -> datetime.date:
    year = d.year + (d.month // 12)
    month = d.month % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return datetime.date(year, month, day)


def _quota_for(tier: str) -> int:
    return settings.pro_drafts_per_month if tier == "pro" else settings.free_drafts_per_month


def _apply_monthly_reset(sub: Subscription, today: datetime.date) -> None:
    if today >= sub.period_end:
        sub.period_start = today
        sub.period_end = _add_one_month(today)
        sub.drafts_used = 0
        sub.drafts_quota = _quota_for(sub.tier)


async def get_credits(session, user_id: uuid.UUID) -> dict:  # type: ignore[no-untyped-def]
    """Current credit state (applies a due monthly reset). For US-F2."""
    sub = await session.scalar(select(Subscription).where(Subscription.user_id == user_id))
    if sub is None:
        return {"tier": "free", "drafts_quota": 0, "drafts_used": 0, "drafts_remaining": 0,
                "period_end": None}
    _apply_monthly_reset(sub, datetime.date.today())
    await session.flush()
    remaining = max(0, sub.drafts_quota - sub.drafts_used)
    return {
        "tier": sub.tier,
        "drafts_quota": sub.drafts_quota,
        "drafts_used": sub.drafts_used,
        "drafts_remaining": remaining,
        "period_end": sub.period_end,
    }


async def has_credit(session, user_id: uuid.UUID) -> bool:  # type: ignore[no-untyped-def]
    """Cheap pre-check before an expensive AI call (no lock)."""
    return (await get_credits(session, user_id))["drafts_remaining"] > 0


async def consume_draft_credit(session, user_id: uuid.UUID) -> int:  # type: ignore[no-untyped-def]
    """Atomically check+increment under a row lock; return remaining credits.
    Raises CreditsExhausted if none left. Call only on draft success."""
    sub = await session.scalar(
        select(Subscription).where(Subscription.user_id == user_id).with_for_update()
    )
    if sub is None:
        raise CreditsExhausted(0)
    _apply_monthly_reset(sub, datetime.date.today())
    if sub.drafts_used >= sub.drafts_quota:
        raise CreditsExhausted(sub.drafts_quota)
    sub.drafts_used += 1
    await session.flush()
    return sub.drafts_quota - sub.drafts_used
