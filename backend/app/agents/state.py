"""Shared state for the per-job drafting graph (P2-10, 04_TRD §2).

Nodes read/write this TypedDict. It carries job facts + the (already computed)
score used for conditional routing, the retrieved voice chunks, and the produced
draft. Live dependencies (DB session, user id) are bound into the node closures
by `graph.build_draft_graph`, not stored here.
"""

from typing import TypedDict


class GigPilotState(TypedDict, total=False):
    user_id: str
    job_id: str
    job_title: str
    job_description: str
    profile: dict  # style_tone/style_length/style_greeting for cold-start
    score: int | None
    force_draft: bool  # user explicitly requested a draft (always proceed)
    voice_chunks: list[str]
    voice_matched: bool
    draft: str
