"""P2-17: MCP tools run under the authenticated user, consume a credit on draft,
and never bypass RLS. Derives 04_TRD §10."""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.ai import llm
from app.ai.llm import LLMResult
from app.config import settings
from app.mcp import server
from app.mcp.server import MCPAuthError, dispatch
from app.tests.conftest import engine

TOKEN = "mcp-secret-token"
MCP_EMAIL = "mcpuser@example.com"


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, int] = {}

    async def incr(self, key: str) -> int:
        self.store[key] = self.store.get(key, 0) + 1
        return self.store[key]

    async def expire(self, key: str, ttl: int) -> bool:
        return True


@pytest.fixture(autouse=True)
def _mcp_config(monkeypatch):
    monkeypatch.setattr(settings, "mcp_auth_token", TOKEN)
    monkeypatch.setattr(settings, "mcp_user_email", MCP_EMAIL)
    monkeypatch.setattr(server, "get_redis_client", lambda: FakeRedis())


def _mock_llm(monkeypatch) -> None:
    async def _fake(messages, *, json_mode, temperature, max_tokens):
        if json_mode:
            content = ('{"score":77,"confidence":0.7,'
                       '"dims":{"skills":77,"seniority":70,"rate":60,"freshness":80}}')
        else:
            content = "Here is my tailored proposal."
        return LLMResult(content=content, input_tokens=100, output_tokens=50,
                         model="glm-5.3-flash")

    monkeypatch.setattr(llm, "_create_completion", _fake)


async def _signup(client: AsyncClient, email: str) -> tuple[str, str]:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    return r.json()["access_token"], r.json()["user"]["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _complete_profile(client: AsyncClient, token: str) -> None:
    await client.patch(
        "/me/profile",
        headers=_auth(token),
        json={
            "display_name": "MCP User",
            "primary_category": "Software",
            "skills": ["python", "fastapi", "sql"],
            "experience_level": "senior",
        },
    )


async def _insert_job(ext: str = "mcpjob") -> str:
    async with engine.begin() as conn:
        return str(
            await conn.scalar(
                text(
                    "INSERT INTO jobs (platform, external_id, title, description, skills,"
                    " url, raw) VALUES ('remoteok',:e,'Dev','Build',ARRAY['python'],"
                    " 'https://x/'||:e,'{}'::jsonb) RETURNING id"
                ),
                {"e": ext},
            )
        )


async def test_bad_token_rejected(client: AsyncClient) -> None:
    with pytest.raises(MCPAuthError):
        await dispatch("search_jobs", {"auth_token": "wrong"})


async def test_search_jobs(client: AsyncClient) -> None:
    await _signup(client, MCP_EMAIL)
    job_id = await _insert_job()
    result = await dispatch("search_jobs", {"auth_token": TOKEN})
    ids = [j["id"] for j in result["jobs"]]
    assert job_id in ids


async def test_score_job(client: AsyncClient, monkeypatch) -> None:
    token, _ = await _signup(client, MCP_EMAIL)
    await _complete_profile(client, token)
    job_id = await _insert_job()
    _mock_llm(monkeypatch)
    result = await dispatch("score_job", {"auth_token": TOKEN, "job_id": job_id})
    assert result["score"] == 77
    assert set(result["dimensions"]) == {"skills", "seniority", "rate", "freshness"}


async def test_draft_consumes_credit(client: AsyncClient, monkeypatch) -> None:
    token, user_id = await _signup(client, MCP_EMAIL)
    await _complete_profile(client, token)
    job_id = await _insert_job()
    _mock_llm(monkeypatch)
    result = await dispatch("draft_proposal", {"auth_token": TOKEN, "job_id": job_id})
    assert result["draft"].startswith("Here is")
    assert result["credits_remaining"] == 29  # one credit consumed
    async with engine.begin() as conn:
        used = await conn.scalar(
            text("SELECT drafts_used FROM subscriptions WHERE user_id = :u"),
            {"u": uuid.UUID(user_id)},
        )
    assert used == 1


async def test_list_proposals_tenant_isolated(client: AsyncClient) -> None:
    await _signup(client, MCP_EMAIL)
    # Another user with their own proposal — must never appear via MCP.
    token_b, _ = await _signup(client, "other@example.com")
    job_id = await _insert_job()
    other = await client.post(
        "/proposals", headers=_auth(token_b), json={"job_id": job_id, "content": "B's secret"}
    )
    other_id = other.json()["id"]

    result = await dispatch("list_proposals", {"auth_token": TOKEN})
    assert other_id not in [p["id"] for p in result["proposals"]]  # RLS holds


async def test_set_outcome(client: AsyncClient) -> None:
    token, _ = await _signup(client, MCP_EMAIL)
    job_id = await _insert_job()
    pid = (
        await client.post("/proposals", headers=_auth(token),
                          json={"job_id": job_id, "content": "x"})
    ).json()["id"]
    result = await dispatch(
        "set_outcome", {"auth_token": TOKEN, "proposal_id": pid, "outcome": "won"}
    )
    assert result["outcome"] == "won"
