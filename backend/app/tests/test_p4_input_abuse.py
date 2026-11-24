"""P4-9 — input abuse (04_TRD §7, §7b):
- oversized writing samples are rejected (size limit),
- untrusted job text (HTML/script) is sanitized before it is ever sent to the
  LLM, so a scripted payload cannot ride into a prompt or a draft.

Render-execution safety ("XSS not executed on render") is a frontend guarantee:
job/AI text is rendered through React's default escaping with no
`dangerouslySetInnerHTML` anywhere, and is exercised live in the P4-10 Playwright
e2e. This module covers the server-side half of §7/§7b.
"""

from httpx import AsyncClient
from sqlalchemy import text

from app.ai import llm
from app.ai.llm import LLMResult
from app.core.redis import get_redis
from app.main import app
from app.tests.conftest import engine

XSS = "<script>alert('pwned')</script>"


class _FakeRedis:
    async def incr(self, key: str) -> int:
        return 1

    async def expire(self, key: str, ttl: int) -> bool:
        return True


async def _signup(client: AsyncClient, email: str) -> str:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_p4_9_oversized_sample_rejected(client: AsyncClient) -> None:
    token = await _signup(client, "abuse-s@example.com")
    # Far beyond the per-sample content cap -> 422, nothing stored.
    big = await client.post(
        "/me/samples", headers=_auth(token), json={"content": "x" * 2_000_000}
    )
    assert big.status_code == 422, big.text
    assert (await client.get("/me/samples", headers=_auth(token))).json() == []


async def test_p4_9_xss_in_job_text_sanitized_before_llm(client: AsyncClient, monkeypatch) -> None:
    token = await _signup(client, "abuse-x@example.com")
    await client.patch(
        "/me/profile",
        headers=_auth(token),
        json={
            "display_name": "Dev",
            "primary_category": "Software",
            "skills": ["python", "fastapi", "sql"],
            "experience_level": "senior",
            "hourly_rate": "80",
        },
    )
    async with engine.begin() as conn:
        job_id = str(
            await conn.scalar(
                text(
                    "INSERT INTO jobs (platform, external_id, title, description, skills,"
                    " url, raw) VALUES ('remoteok','xss',:title,:desc,ARRAY['python'],"
                    " 'https://x/xss','{}'::jsonb) RETURNING id"
                ),
                {"title": f"Dev {XSS}", "desc": f"Build APIs. {XSS} Thanks."},
            )
        )

    captured: dict[str, str] = {}

    async def _fake(messages, *, json_mode, temperature, max_tokens):
        captured["user"] = messages[-1]["content"]
        return LLMResult(
            content='{"score":70,"confidence":0.7,'
            '"dims":{"skills":70,"seniority":70,"rate":70,"freshness":70}}',
            input_tokens=100,
            output_tokens=50,
            model="glm-5.3-flash",
        )

    monkeypatch.setattr(llm, "_create_completion", _fake)
    app.dependency_overrides[get_redis] = lambda: _FakeRedis()
    try:
        r = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
        assert r.status_code == 200, r.text
    finally:
        app.dependency_overrides.pop(get_redis, None)

    prompt = captured["user"]
    # The executable payload is stripped before the model ever sees it.
    assert "<script>" not in prompt
    assert "alert('pwned')" not in prompt
