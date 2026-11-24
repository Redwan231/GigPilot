"""P4-8 — cost guard (04_TRD §5):
- an unchanged (user, job, profile_version) is NEVER re-scored (cache hit, no AI);
- every real LLM call writes an `ai_usage` row carrying a non-zero cost.
"""

from httpx import AsyncClient
from sqlalchemy import text

from app.ai import llm
from app.ai.llm import LLMResult
from app.core.redis import get_redis
from app.main import app
from app.tests.conftest import engine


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


async def _complete_profile(client: AsyncClient, token: str) -> None:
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


async def _insert_job() -> str:
    async with engine.begin() as conn:
        return str(
            await conn.scalar(
                text(
                    "INSERT INTO jobs (platform, external_id, title, description, skills, url, raw)"
                    " VALUES ('remoteok','cost1','Dev','Build',ARRAY['python'],"
                    " 'https://x/cost1','{}'::jsonb) RETURNING id"
                )
            )
        )


async def _usage_rows() -> list[tuple[str, float]]:
    async with engine.begin() as conn:
        rows = await conn.execute(
            text("SELECT operation, cost_usd FROM ai_usage ORDER BY created_at")
        )
        return [(r[0], float(r[1])) for r in rows.all()]


def _canned_score(monkeypatch) -> dict[str, int]:
    calls = {"n": 0}

    async def _fake(messages, *, json_mode, temperature, max_tokens):
        calls["n"] += 1
        return LLMResult(
            content='{"score":82,"confidence":0.8,'
            '"dims":{"skills":85,"seniority":70,"rate":60,"freshness":90}}',
            input_tokens=500,
            output_tokens=60,
            model="glm-5.3-flash",
        )

    monkeypatch.setattr(llm, "_create_completion", _fake)
    return calls


async def test_p4_8_unchanged_pair_not_rescored_and_usage_has_cost(
    client: AsyncClient, monkeypatch
) -> None:
    token = await _signup(client, "cost@example.com")
    await _complete_profile(client, token)
    job_id = await _insert_job()
    calls = _canned_score(monkeypatch)
    app.dependency_overrides[get_redis] = lambda: _FakeRedis()
    try:
        # First score: AI called once, one ai_usage row with non-zero cost.
        r1 = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
        assert r1.status_code == 200
        assert r1.json()["cached"] is False
        assert calls["n"] == 1
        usage = await _usage_rows()
        assert len(usage) == 1
        assert usage[0][0] == "score"
        assert usage[0][1] > 0  # cost recorded

        # Re-score the SAME (user, job, profile_version): cache hit, no AI,
        # and NO new ai_usage row — the cost guard held.
        r2 = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
        assert r2.json()["cached"] is True
        assert calls["n"] == 1  # model not called again
        assert len(await _usage_rows()) == 1  # no extra billed call
    finally:
        app.dependency_overrides.pop(get_redis, None)


async def test_p4_8_profile_version_bump_rescores_and_bills_again(
    client: AsyncClient, monkeypatch
) -> None:
    token = await _signup(client, "cost2@example.com")
    await _complete_profile(client, token)
    job_id = await _insert_job()
    calls = _canned_score(monkeypatch)
    app.dependency_overrides[get_redis] = lambda: _FakeRedis()
    try:
        await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
        # Change the profile -> profile_version bumps -> the pair is now "changed".
        await client.patch("/me/profile", headers=_auth(token), json={"bio": "updated"})
        r = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
        assert r.json()["cached"] is False
        assert calls["n"] == 2  # a genuinely changed pair is re-scored
        assert len(await _usage_rows()) == 2  # and billed again
    finally:
        app.dependency_overrides.pop(get_redis, None)
