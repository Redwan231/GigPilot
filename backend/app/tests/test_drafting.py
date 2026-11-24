"""P2-11: POST /jobs/{id}/draft — voice RAG or cold-start, via LangGraph.
Derives US-D1, PRD §6. (Credit metering added in P2-12.)"""

import uuid

from httpx import AsyncClient
from sqlalchemy import text

from app.ai import llm
from app.ai.llm import LLMError, LLMResult
from app.tests.conftest import engine


async def _signup(client: AsyncClient, email: str) -> tuple[str, str]:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    return r.json()["access_token"], r.json()["user"]["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _insert_job() -> uuid.UUID:
    async with engine.begin() as conn:
        return await conn.scalar(
            text(
                "INSERT INTO jobs (platform, external_id, title, description, skills, url, raw)"
                " VALUES ('remoteok','d1','Backend Dev','Build APIs',ARRAY['python'],"
                " 'https://x/d1','{}'::jsonb) RETURNING id"
            )
        )


def _canned_draft(monkeypatch) -> None:
    async def _fake(messages, *, json_mode, temperature, max_tokens):
        return LLMResult(
            content="Hi there — here is my proposal for your project.",
            input_tokens=500,
            output_tokens=120,
            model="glm-5.3-flash",
        )

    monkeypatch.setattr(llm, "_create_completion", _fake)


async def test_draft_cold_start(client: AsyncClient, monkeypatch) -> None:
    token, _ = await _signup(client, "d-cold@example.com")
    job_id = await _insert_job()
    _canned_draft(monkeypatch)
    r = await client.post(f"/jobs/{job_id}/draft", headers=_auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["draft"].startswith("Hi there")
    assert body["voice_matched"] is False  # no samples uploaded


async def test_draft_voice_matched(client: AsyncClient, monkeypatch) -> None:
    token, _ = await _signup(client, "d-voice@example.com")
    await client.post(
        "/me/samples", headers=_auth(token), json={"content": "My concise writing voice."}
    )
    job_id = await _insert_job()
    _canned_draft(monkeypatch)
    r = await client.post(f"/jobs/{job_id}/draft", headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["voice_matched"] is True


async def test_draft_ai_failure_502(client: AsyncClient, monkeypatch) -> None:
    token, _ = await _signup(client, "d-fail@example.com")
    job_id = await _insert_job()

    async def _boom(messages, *, json_mode, temperature, max_tokens):
        raise LLMError("provider down")

    async def _no_sleep(_s):
        return None

    monkeypatch.setattr(llm, "_create_completion", _boom)
    monkeypatch.setattr(llm.asyncio, "sleep", _no_sleep)
    r = await client.post(f"/jobs/{job_id}/draft", headers=_auth(token))
    assert r.status_code == 502
    assert "not charged" in r.json()["detail"]


async def test_p4_3_cold_start_after_deleting_all_samples(
    client: AsyncClient, monkeypatch
) -> None:
    """P4-3 gate: a user with samples drafts in-voice; after deleting every
    sample, drafting falls back to cold-start (voice_matched=false) and still
    returns a non-empty draft (PRD §6, 02_AppFlow §6). The false flag is the
    contract the FE uses to show the cold-start banner."""
    token, _ = await _signup(client, "d-fallback@example.com")
    _canned_draft(monkeypatch)
    created = await client.post(
        "/me/samples", headers=_auth(token), json={"content": "My distinct writing voice."}
    )
    sample_id = created.json()["id"]
    job_id = await _insert_job()

    voiced = await client.post(f"/jobs/{job_id}/draft", headers=_auth(token))
    assert voiced.status_code == 200, voiced.text
    assert voiced.json()["voice_matched"] is True

    # Remove all samples -> next draft is cold-start, not voice-matched.
    assert (
        await client.delete(f"/me/samples/{sample_id}", headers=_auth(token))
    ).status_code == 204
    cold = await client.post(f"/jobs/{job_id}/draft", headers=_auth(token))
    assert cold.status_code == 200, cold.text
    assert cold.json()["voice_matched"] is False
    assert cold.json()["draft"].strip()  # template draft still produced


async def test_draft_unknown_job_404(client: AsyncClient) -> None:
    token, _ = await _signup(client, "d-404@example.com")
    r = await client.post(
        "/jobs/00000000-0000-0000-0000-000000000000/draft", headers=_auth(token)
    )
    assert r.status_code == 404
