"""P2-9: GET /jobs/{id}/score/why — lazy-generate + cache reasoning. Derives US-C2."""

import uuid

from httpx import AsyncClient
from sqlalchemy import text

from app.ai import llm
from app.ai.llm import LLMResult
from app.tests.conftest import engine


async def _signup(client: AsyncClient, email: str = "why@example.com") -> tuple[str, str]:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    return r.json()["access_token"], r.json()["user"]["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _insert_job() -> uuid.UUID:
    async with engine.begin() as conn:
        return await conn.scalar(
            text(
                "INSERT INTO jobs (platform, external_id, title, description, skills, url, raw)"
                " VALUES ('remoteok','w1','Python Engineer','Build APIs',ARRAY['python'],"
                " 'https://x/w1','{}'::jsonb) RETURNING id"
            )
        )


async def _insert_score(user_id: str, job_id: uuid.UUID) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO scores (user_id, job_id, profile_version, score, confidence,"
                " dimensions) VALUES (:u,:j,1,80,0.80, cast(:d as jsonb))"
            ),
            {
                "u": uuid.UUID(user_id),
                "j": job_id,
                "d": '{"skills":85,"seniority":70,"rate":60,"freshness":90}',
            },
        )


def _canned_text(monkeypatch) -> dict[str, int]:
    calls = {"n": 0}

    async def _fake(messages, *, json_mode, temperature, max_tokens):
        calls["n"] += 1
        return LLMResult(
            content="Strong skills overlap and a fresh posting lifted the score.",
            input_tokens=300,
            output_tokens=40,
            model="glm-5.3-flash",
        )

    monkeypatch.setattr(llm, "_create_completion", _fake)
    return calls


async def test_why_generates_then_caches(client: AsyncClient, monkeypatch) -> None:
    token, user_id = await _signup(client)
    job_id = await _insert_job()
    await _insert_score(user_id, job_id)
    calls = _canned_text(monkeypatch)

    r1 = await client.get(f"/jobs/{job_id}/score/why", headers=_auth(token))
    assert r1.status_code == 200, r1.text
    assert r1.json()["cached"] is False
    assert "skills" in r1.json()["reasoning"].lower()
    assert calls["n"] == 1

    r2 = await client.get(f"/jobs/{job_id}/score/why", headers=_auth(token))
    assert r2.json()["cached"] is True
    assert calls["n"] == 1  # served from cached reasoning, no new AI call


async def test_why_without_score_404(client: AsyncClient) -> None:
    token, _ = await _signup(client)
    job_id = await _insert_job()
    r = await client.get(f"/jobs/{job_id}/score/why", headers=_auth(token))
    assert r.status_code == 404


async def test_why_unknown_job_404(client: AsyncClient) -> None:
    token, _ = await _signup(client)
    r = await client.get(
        "/jobs/00000000-0000-0000-0000-000000000000/score/why", headers=_auth(token)
    )
    assert r.status_code == 404
