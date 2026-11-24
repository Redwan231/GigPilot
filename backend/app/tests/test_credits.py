"""P2-12: draft credit check+increment on success only, monthly reset,
GET /me/credits. Derives US-D4/F1–F3, 05_Schema §3.8."""

import datetime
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
                "INSERT INTO jobs (platform, external_id, title, description, url, raw)"
                " VALUES ('remoteok','cr','Dev','Build',' https://x/cr','{}'::jsonb)"
                " RETURNING id"
            )
        )


async def _set_subscription(user_id: str, *, used: int, period_end: datetime.date) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE subscriptions SET drafts_used = :u, period_end = :pe"
                " WHERE user_id = :uid"
            ),
            {"u": used, "pe": period_end, "uid": uuid.UUID(user_id)},
        )


def _canned_draft(monkeypatch) -> dict[str, int]:
    calls = {"n": 0}

    async def _fake(messages, *, json_mode, temperature, max_tokens):
        calls["n"] += 1
        return LLMResult(content="My proposal.", input_tokens=100, output_tokens=50,
                         model="glm-5.3-flash")

    monkeypatch.setattr(llm, "_create_completion", _fake)
    return calls


async def test_credits_start_at_quota(client: AsyncClient) -> None:
    token, _ = await _signup(client, "c0@example.com")
    r = await client.get("/me/credits", headers=_auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["tier"] == "free"
    assert body["drafts_quota"] == 30
    assert body["drafts_used"] == 0
    assert body["drafts_remaining"] == 30


async def test_draft_deducts_one_credit(client: AsyncClient, monkeypatch) -> None:
    token, _ = await _signup(client, "c1@example.com")
    job_id = await _insert_job()
    _canned_draft(monkeypatch)
    r = await client.post(f"/jobs/{job_id}/draft", headers=_auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["credits_remaining"] == 29
    credits = (await client.get("/me/credits", headers=_auth(token))).json()
    assert credits["drafts_used"] == 1
    assert credits["drafts_remaining"] == 29


async def test_zero_credits_blocks_before_ai(client: AsyncClient, monkeypatch) -> None:
    token, user_id = await _signup(client, "c2@example.com")
    job_id = await _insert_job()
    calls = _canned_draft(monkeypatch)
    future = datetime.date.today() + datetime.timedelta(days=10)
    await _set_subscription(user_id, used=30, period_end=future)
    r = await client.post(f"/jobs/{job_id}/draft", headers=_auth(token))
    assert r.status_code == 402, r.text
    assert calls["n"] == 0  # AI never called when out of credits


async def test_ai_failure_does_not_deduct(client: AsyncClient, monkeypatch) -> None:
    token, _ = await _signup(client, "c3@example.com")
    job_id = await _insert_job()

    async def _boom(messages, *, json_mode, temperature, max_tokens):
        raise LLMError("down")

    async def _no_sleep(_s):
        return None

    monkeypatch.setattr(llm, "_create_completion", _boom)
    monkeypatch.setattr(llm.asyncio, "sleep", _no_sleep)
    r = await client.post(f"/jobs/{job_id}/draft", headers=_auth(token))
    assert r.status_code == 502
    credits = (await client.get("/me/credits", headers=_auth(token))).json()
    assert credits["drafts_used"] == 0  # not charged on failure


async def test_monthly_reset(client: AsyncClient) -> None:
    token, user_id = await _signup(client, "c4@example.com")
    past = datetime.date.today() - datetime.timedelta(days=1)
    await _set_subscription(user_id, used=30, period_end=past)
    credits = (await client.get("/me/credits", headers=_auth(token))).json()
    assert credits["drafts_used"] == 0  # period rolled over
    assert credits["drafts_remaining"] == 30
    assert datetime.date.fromisoformat(credits["period_end"]) > datetime.date.today()


async def test_p4_1_reset_restores_drafting_after_exhaustion(
    client: AsyncClient, monkeypatch
) -> None:
    """P4-1 gate: a user who has exhausted the month's quota is blocked, then after
    the monthly period rolls over can draft again (credit deducts from the fresh
    quota). Combines 0-credits-block + monthly-reset into one end-to-end path
    (02_AppFlow §6)."""
    token, user_id = await _signup(client, "c5@example.com")
    job_id = await _insert_job()
    _canned_draft(monkeypatch)

    # Exhausted within the current (future-ending) period -> draft blocked, no AI.
    future = datetime.date.today() + datetime.timedelta(days=5)
    await _set_subscription(user_id, used=30, period_end=future)
    blocked = await client.post(f"/jobs/{job_id}/draft", headers=_auth(token))
    assert blocked.status_code == 402, blocked.text

    # The period ends -> next action rolls it over and drafting succeeds again.
    past = datetime.date.today() - datetime.timedelta(days=1)
    await _set_subscription(user_id, used=30, period_end=past)
    ok = await client.post(f"/jobs/{job_id}/draft", headers=_auth(token))
    assert ok.status_code == 200, ok.text
    assert ok.json()["credits_remaining"] == 29  # drew from the reset quota
