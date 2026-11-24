"""LangGraph StateGraph for the per-job drafting flow (P2-10, 04_TRD §2).

Flow: conditional entry on the (already computed) score → retrieve_voice →
draft → END. The conditional routes a drafting request to the voice-retrieval +
draft path; a very low score with no explicit request ends without drafting.
Node logic lives in `nodes/`; here they are bound to the request's DB session
and user id. A Celery task / request compiles and runs this graph for one
(user, job) pair — LangGraph owns routing, Celery owns execution (§2).
"""

from __future__ import annotations

import uuid

from langgraph.graph import END, START, StateGraph

from app.agents.nodes.draft import generate_draft
from app.agents.nodes.retrieve import retrieve_voice
from app.agents.state import GigPilotState

# A score at/above this proceeds to drafting; below it (and not explicitly
# requested) the graph ends. Drafting is user-initiated, so the endpoint sets
# force_draft and this threshold is a safety floor, not a gate.
LOW_SCORE_THRESHOLD = 1


def _route_from_score(state: GigPilotState) -> str:
    score = state.get("score")
    if state.get("force_draft") or score is None or score >= LOW_SCORE_THRESHOLD:
        return "draft"
    return "end"


def build_draft_graph(session, user_id: uuid.UUID):  # type: ignore[no-untyped-def]
    """Compile the drafting graph with nodes bound to this request's session."""

    async def _retrieve(state: GigPilotState) -> dict:
        return await retrieve_voice(state, session, user_id)

    async def _draft(state: GigPilotState) -> dict:
        return await generate_draft(state, session, user_id)

    builder = StateGraph(GigPilotState)
    builder.add_node("retrieve_voice", _retrieve)
    builder.add_node("generate_draft", _draft)
    builder.add_conditional_edges(
        START, _route_from_score, {"draft": "retrieve_voice", "end": END}
    )
    builder.add_edge("retrieve_voice", "generate_draft")
    builder.add_edge("generate_draft", END)
    return builder.compile()
