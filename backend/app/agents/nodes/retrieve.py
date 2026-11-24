"""retrieve_voice node: per-user ANN over the freelancer's writing chunks
(P2-10, 04_TRD §2). Retrieval always filters by user_id first (per-tenant ANN,
05_Schema §3.4)."""

from __future__ import annotations

import uuid

from sqlalchemy import text

from app.agents.state import GigPilotState
from app.ai import embeddings

TOP_K = 5


def _vec_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(float(x)) for x in vector) + "]"


async def retrieve_voice(
    state: GigPilotState,
    session,  # type: ignore[no-untyped-def]
    user_id: uuid.UUID,
) -> dict:
    """Return the user's writing chunks most relevant to the job (cosine ANN),
    or an empty list → cold-start when the user has no samples."""
    job_text = f"{state.get('job_title', '')} {state.get('job_description', '')}".strip()
    query_vec: list[float] | None = None
    if job_text:
        try:
            query_vec = (await embeddings.embed_texts([job_text]))[0]
        except Exception:  # noqa: BLE001 — degrade to recency fallback
            query_vec = None

    if query_vec is not None:
        rows = await session.execute(
            text(
                "SELECT content FROM sample_chunks WHERE user_id = :u"
                " ORDER BY embedding <=> cast(:q as vector) LIMIT :k"
            ),
            {"u": user_id, "q": _vec_literal(query_vec), "k": TOP_K},
        )
    else:
        rows = await session.execute(
            text(
                "SELECT content FROM sample_chunks WHERE user_id = :u"
                " ORDER BY created_at DESC LIMIT :k"
            ),
            {"u": user_id, "k": TOP_K},
        )

    chunks = [r[0] for r in rows]
    return {"voice_chunks": chunks, "voice_matched": bool(chunks)}
