"""Proposal drafting (P2-11, derives US-D1, PRD §6).

Thin orchestration over the LangGraph drafting flow: build the per-request graph,
run it for one (user, job), and return the draft text + whether it was
voice-matched (RAG) or produced from the cold-start style questionnaire. Credit
metering is applied by the endpoint (P2-12); GigPilot never auto-submits.
"""

from __future__ import annotations

import uuid

from app.agents.graph import build_draft_graph
from app.db.models.job import Job
from app.db.models.user import Profile


class DraftFailed(Exception):
    """The graph produced no usable draft."""


def _profile_style(profile: Profile | None) -> dict:
    if profile is None:
        return {}
    return {
        "style_tone": profile.style_tone,
        "style_length": profile.style_length,
        "style_greeting": profile.style_greeting,
    }


async def generate_draft_for_job(
    session,  # type: ignore[no-untyped-def]
    *,
    user_id: uuid.UUID,
    job: Job,
    profile: Profile | None,
    score: int | None = None,
) -> tuple[str, bool]:
    """Run the drafting graph; return (draft_text, voice_matched)."""
    graph = build_draft_graph(session, user_id)
    result = await graph.ainvoke(
        {
            "user_id": str(user_id),
            "job_id": str(job.id),
            "job_title": job.title,
            "job_description": job.description,
            "profile": _profile_style(profile),
            "score": score,
            "force_draft": True,
        }
    )
    draft = (result.get("draft") or "").strip()
    if not draft:
        raise DraftFailed
    return draft, bool(result.get("voice_matched", False))
