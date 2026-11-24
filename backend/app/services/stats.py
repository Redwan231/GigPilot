"""Proposal/outcome stats for the dashboard (P2-14, derives US-E2, 02_AppFlow §4.9)."""

from __future__ import annotations

import uuid

from sqlalchemy import Date, cast, func, select

from app.db.models.proposal import Proposal
from app.db.models.score import Score

_OUTCOMES = ("pending", "won", "lost", "no_response")


async def get_stats(session, user_id: uuid.UUID) -> dict:  # type: ignore[no-untyped-def]
    counts = dict.fromkeys(_OUTCOMES, 0)
    rows = await session.execute(
        select(Proposal.outcome, func.count())
        .where(Proposal.user_id == user_id)
        .group_by(Proposal.outcome)
    )
    for outcome, n in rows:
        counts[outcome] = n

    total = sum(counts.values())
    marked = counts["won"] + counts["lost"] + counts["no_response"]
    win_rate = round(counts["won"] / marked, 4) if marked else 0.0

    # Average of the user's latest score per job, split by won/lost outcome.
    latest = (
        select(Score.job_id.label("job_id"), Score.score.label("score"))
        .where(Score.user_id == user_id)
        .distinct(Score.job_id)
        .order_by(Score.job_id, Score.created_at.desc())
        .subquery()
    )
    avg_rows = await session.execute(
        select(Proposal.outcome, func.avg(latest.c.score))
        .join(latest, latest.c.job_id == Proposal.job_id)
        .where(Proposal.user_id == user_id, Proposal.outcome.in_(["won", "lost"]))
        .group_by(Proposal.outcome)
    )
    avg = {"won": None, "lost": None}
    for outcome, value in avg_rows:
        avg[outcome] = round(float(value), 1) if value is not None else None

    # Proposals created per day, ascending (02_AppFlow §4.9 line chart).
    day = cast(Proposal.created_at, Date).label("day")
    series_rows = await session.execute(
        select(day, func.count()).where(Proposal.user_id == user_id).group_by(day).order_by(day)
    )
    sent_over_time = [
        {"date": d.isoformat(), "count": int(n)} for d, n in series_rows if d is not None
    ]

    return {
        "total_proposals": total,
        "by_outcome": counts,
        "outcome_marked": marked,
        "win_rate": win_rate,
        "avg_won_score": avg["won"],
        "avg_lost_score": avg["lost"],
        "sent_over_time": sent_over_time,
    }
