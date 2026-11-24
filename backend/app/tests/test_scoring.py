"""P2-8: POST /jobs/{id}/score — AI score over 4 dims, cached by profile_version,
daily cap. Derives US-C1/C3, 04_TRD §5, §5b."""

import uuid

import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import text

from app.ai import llm
from app.ai.llm import LLMResult
from app.core.redis import get_redis
from app.main import app
from app.tests.conftest import engine


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, int] = {}

    async def incr(self, key: str) -> int:
        self.store[key] = self.store.get(key, 0) + 1
        return self.store[key]

    async def expire(self, key: str, ttl: int) -> bool:
        return True


@pytest_asyncio.fixture
async def fake_redis():
    fr = FakeRedis()
    app.dependency_overrides[get_redis] = lambda: fr
    yield fr
    app.dependency_overrides.pop(get_redis, None)


async def _signup(client: AsyncClient, email: str = "sc@example.com") -> tuple[str, str]:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    return r.json()["access_token"], r.json()["user"]["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _complete_profile(client: AsyncClient, token: str) -> None:
    r = await client.patch(
        "/me/profile",
        headers=_auth(token),
        json={
            "display_name": "Dev",
            "primary_category": "Software",
            "skills": ["python", "fastapi", "postgres"],
            "experience_level": "senior",
            "hourly_rate": "80",
        },
    )
    assert r.status_code == 200, r.text


async def _insert_job(skills: list[str] | None = None) -> uuid.UUID:
    async with engine.begin() as conn:
        return await conn.scalar(
            text(
                "INSERT INTO jobs (platform, external_id, title, description, skills, url, raw)"
                " VALUES ('remoteok','j1','Python Engineer','Build APIs',:skills,"
                " 'https://x/j1','{}'::jsonb) RETURNING id"
            ),
            {"skills": skills or ["python", "fastapi"]},
        )


async def _insert_job_ext(ext_id: str, skills: list[str] | None = None) -> uuid.UUID:
    async with engine.begin() as conn:
        return await conn.scalar(
            text(
                "INSERT INTO jobs (platform, external_id, title, description, skills, url, raw)"
                " VALUES ('remoteok',:e,'Python Engineer','Build APIs',:skills,"
                " 'https://x/'||:e,'{}'::jsonb) RETURNING id"
            ),
            {"e": ext_id, "skills": skills or ["python", "fastapi"]},
        )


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


async def test_score_job_returns_dims_and_caches(client, monkeypatch, fake_redis) -> None:
    token, _ = await _signup(client)
    await _complete_profile(client, token)
    job_id = await _insert_job()
    calls = _canned_score(monkeypatch)

    r1 = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
    assert r1.status_code == 200, r1.text
    body = r1.json()
    assert body["score"] == 82
    assert set(body["dimensions"]) == {"skills", "seniority", "rate", "freshness"}
    assert body["cached"] is False
    assert calls["n"] == 1

    # Second call for the same (user, job, profile_version) is a cache hit — no AI.
    r2 = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
    assert r2.json()["cached"] is True
    assert calls["n"] == 1


async def test_profile_version_bump_invalidates_cache(client, monkeypatch, fake_redis) -> None:
    token, _ = await _signup(client)
    await _complete_profile(client, token)
    job_id = await _insert_job()
    calls = _canned_score(monkeypatch)

    await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
    # bump profile_version
    await client.patch("/me/profile", headers=_auth(token), json={"bio": "updated"})
    r = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
    assert r.json()["cached"] is False
    assert calls["n"] == 2  # re-scored after version bump


async def test_cap_exceeded_returns_429(client, monkeypatch, fake_redis) -> None:
    token, _ = await _signup(client)
    await _complete_profile(client, token)
    job_id = await _insert_job()
    _canned_score(monkeypatch)
    monkeypatch.setattr(llm.settings, "free_scores_per_day", 0)

    r = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
    assert r.status_code == 429, r.text
    assert "Daily scoring limit" in r.json()["detail"]


async def test_p4_2_cap_blocks_with_reset_messaging(client, monkeypatch, fake_redis) -> None:
    """P4-2 gate: once the daily scoring cap is hit, further scoring is blocked
    (429) and the message tells the user when it resets (02_AppFlow §6)."""
    token, _ = await _signup(client)
    await _complete_profile(client, token)
    calls = _canned_score(monkeypatch)
    monkeypatch.setattr(llm.settings, "free_scores_per_day", 2)

    # First two distinct jobs score fine (consume the 2-per-day allowance).
    for i in range(2):
        job_id = await _insert_job_ext(f"cap{i}")
        r = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
        assert r.status_code == 200, r.text

    # Third fresh job is over the cap.
    over = await _insert_job_ext("capover")
    blocked = await client.post(f"/jobs/{over}/score", headers=_auth(token))
    assert blocked.status_code == 429, blocked.text
    detail = blocked.json()["detail"]
    assert "Daily scoring limit of 2" in detail
    assert "Resets" in detail  # tells the user when the cap clears
    assert calls["n"] == 2  # the blocked call never reached the model


async def test_p4_2_cached_score_does_not_consume_cap(client, monkeypatch, fake_redis) -> None:
    """P4-2/§5: re-reading an already-scored job is a cache hit — it must not
    count against the daily cap, so a capped-out user can still see prior scores."""
    token, _ = await _signup(client)
    await _complete_profile(client, token)
    job_id = await _insert_job()
    _canned_score(monkeypatch)
    monkeypatch.setattr(llm.settings, "free_scores_per_day", 1)

    first = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
    assert first.status_code == 200
    # The cap is now spent; the same job is a cache hit and still returns 200.
    again = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
    assert again.status_code == 200, again.text
    assert again.json()["cached"] is True


async def test_profile_required_returns_400(client, monkeypatch, fake_redis) -> None:
    token, _ = await _signup(client)  # no profile created
    job_id = await _insert_job()
    _canned_score(monkeypatch)
    r = await client.post(f"/jobs/{job_id}/score", headers=_auth(token))
    assert r.status_code == 400


async def test_score_unknown_job_404(client, fake_redis) -> None:
    token, _ = await _signup(client)
    await _complete_profile(client, token)
    r = await client.post(
        "/jobs/00000000-0000-0000-0000-000000000000/score", headers=_auth(token)
    )
    assert r.status_code == 404
