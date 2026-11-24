"""P2-10: LangGraph drafting graph — conditional entry, retrieve_voice → draft.
Derives 04_TRD §2."""

import uuid

from httpx import AsyncClient

from app.agents.graph import build_draft_graph
from app.ai import llm
from app.ai.llm import LLMResult
from app.db.session import system_session


async def _signup(client: AsyncClient, email: str) -> tuple[str, str]:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    return r.json()["access_token"], r.json()["user"]["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _canned_draft(monkeypatch) -> None:
    async def _fake(messages, *, json_mode, temperature, max_tokens):
        return LLMResult(
            content="Hello, I'd love to help with your project.",
            input_tokens=400,
            output_tokens=80,
            model="glm-5.3-flash",
        )

    monkeypatch.setattr(llm, "_create_completion", _fake)


async def test_graph_voice_path(client: AsyncClient, monkeypatch) -> None:
    token, user_id = await _signup(client, "g1@example.com")
    # creating a sample writes voice chunks (embeddings stubbed in conftest)
    r = await client.post(
        "/me/samples", headers=_auth(token), json={"content": "I write clean, tested code."}
    )
    assert r.status_code == 201
    _canned_draft(monkeypatch)

    async with system_session() as session:
        graph = build_draft_graph(session, uuid.UUID(user_id))
        result = await graph.ainvoke(
            {
                "user_id": user_id,
                "job_title": "Backend Engineer",
                "job_description": "Build APIs",
                "force_draft": True,
            }
        )
    assert result["voice_matched"] is True
    assert result["draft"].startswith("Hello")


async def test_graph_cold_start_path(client: AsyncClient, monkeypatch) -> None:
    token, user_id = await _signup(client, "g2@example.com")  # no samples
    _canned_draft(monkeypatch)

    async with system_session() as session:
        graph = build_draft_graph(session, uuid.UUID(user_id))
        result = await graph.ainvoke(
            {
                "user_id": user_id,
                "job_title": "Writer",
                "job_description": "Write blog posts",
                "profile": {"style_tone": "friendly", "style_length": "short"},
                "force_draft": True,
            }
        )
    assert result["voice_matched"] is False
    assert result["draft"]


async def test_graph_routes_end_on_low_score(client: AsyncClient, monkeypatch) -> None:
    token, user_id = await _signup(client, "g3@example.com")
    _canned_draft(monkeypatch)

    async with system_session() as session:
        graph = build_draft_graph(session, uuid.UUID(user_id))
        result = await graph.ainvoke(
            {
                "user_id": user_id,
                "job_title": "X",
                "job_description": "Y",
                "score": 0,
                "force_draft": False,
            }
        )
    assert "draft" not in result  # routed straight to END, no drafting
