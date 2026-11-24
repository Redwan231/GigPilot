"""P4-13 — MCP smoke (04_TRD §10): drive the server the way a local MCP client
(Claude Desktop / Cursor) would — search_jobs → score_job → draft_proposal — and
verify bearer-token auth and credit enforcement hold end to end.

The stdio transport wiring (build_server) is covered by running the server from a
real client; this smoke exercises the same `dispatch` pipeline every tool call
goes through, under the authenticated user's tenant scope.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.ai import llm
from app.ai.llm import LLMResult
from app.config import settings
from app.mcp import server
from app.mcp.server import MCPAuthError, dispatch
from app.tests.conftest import engine

TOKEN = "mcp-smoke-token"
MCP_EMAIL = "mcpsmoke@example.com"


class _FakeRedis:
    async def incr(self, key: str) -> int:
        return 1

    async def expire(self, key: str, ttl: int) -> bool:
        return True


@pytest.fixture(autouse=True)
def _mcp_config(monkeypatch):
    monkeypatch.setattr(settings, "mcp_auth_token", TOKEN)
    monkeypatch.setattr(settings, "mcp_user_email", MCP_EMAIL)
    monkeypatch.setattr(server, "get_redis_client", lambda: _FakeRedis())


def _mock_llm(monkeypatch) -> None:
    async def _fake(messages, *, json_mode, temperature, max_tokens):
        content = (
            '{"score":84,"confidence":0.8,'
            '"dims":{"skills":84,"seniority":80,"rate":70,"freshness":90}}'
            if json_mode
            else "Here is my tailored, voice-matched proposal for your project."
        )
        return LLMResult(content=content, input_tokens=120, output_tokens=60,
                         model="glm-5.3-flash")

    monkeypatch.setattr(llm, "_create_completion", _fake)


async def _signup(client: AsyncClient) -> str:
    r = await client.post("/auth/signup", json={"email": MCP_EMAIL, "password": "password1"})
    return r.json()["access_token"]


async def _complete_profile(client: AsyncClient, token: str) -> None:
    await client.patch(
        "/me/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "display_name": "MCP Smoke",
            "primary_category": "Software",
            "skills": ["python", "fastapi", "postgres"],
            "experience_level": "senior",
            "hourly_rate": "80",
        },
    )


async def _insert_job() -> str:
    async with engine.begin() as conn:
        return str(
            await conn.scalar(
                text(
                    "INSERT INTO jobs (platform, external_id, title, description, skills, url, raw)"
                    " VALUES ('remoteok','mcpsmoke','Senior Python Dev','Build an async API',"
                    " ARRAY['python','fastapi'],'https://x/mcpsmoke','{}'::jsonb) RETURNING id"
                )
            )
        )


async def test_p4_13_mcp_client_full_loop_with_auth_and_credit(
    client: AsyncClient, monkeypatch
) -> None:
    token = await _signup(client)
    await _complete_profile(client, token)
    job_id = await _insert_job()
    _mock_llm(monkeypatch)

    # Auth gate: a wrong bearer token is rejected before any work.
    with pytest.raises(MCPAuthError):
        await dispatch("search_jobs", {"auth_token": "nope"})

    # 1) search_jobs — the client discovers the seeded job.
    search = await dispatch("search_jobs", {"auth_token": TOKEN})
    assert job_id in [j["id"] for j in search["jobs"]]

    # 2) score_job — returns the 4 MVP dimensions.
    scored = await dispatch("score_job", {"auth_token": TOKEN, "job_id": job_id})
    assert scored["score"] == 84
    assert set(scored["dimensions"]) == {"skills", "seniority", "rate", "freshness"}

    # 3) draft_proposal — returns text AND consumes exactly one draft credit.
    drafted = await dispatch("draft_proposal", {"auth_token": TOKEN, "job_id": job_id})
    assert drafted["draft"].strip()
    assert drafted["credits_remaining"] == 29

    async with engine.begin() as conn:
        used = await conn.scalar(
            text("SELECT drafts_used FROM subscriptions WHERE user_id = ("
                 "SELECT id FROM users WHERE email = :e)"),
            {"e": MCP_EMAIL},
        )
    assert used == 1  # credit enforcement held through the MCP path
