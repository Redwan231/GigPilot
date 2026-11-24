"""P2-7: GLM client — JSON mode, retries, ai_usage metering. Mock + opt-in live
smoke. Derives 04_TRD §4.2, §5."""

import os
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.ai import llm
from app.ai.llm import LLMError, LLMResult
from app.db.session import system_session
from app.tests.conftest import engine


async def _signup(client: AsyncClient, email: str = "llm@example.com") -> str:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    assert r.status_code == 201, r.text
    return r.json()["user"]["id"]


async def _usage_rows(user_id: str) -> list[tuple]:
    async with engine.begin() as conn:
        r = await conn.execute(
            text(
                "SELECT operation, input_tokens, output_tokens, cost_usd FROM ai_usage"
                " WHERE user_id = :u"
            ),
            {"u": uuid.UUID(user_id)},
        )
        return [tuple(row) for row in r.all()]


def _canned(content: str, pt: int = 1000, ct: int = 200):
    async def _fake(messages, *, json_mode, temperature, max_tokens):
        return LLMResult(content=content, input_tokens=pt, output_tokens=ct, model="glm-5.3-flash")

    return _fake


async def test_chat_json_parses_and_logs_usage(client: AsyncClient, monkeypatch) -> None:
    user_id = await _signup(client)
    monkeypatch.setattr(llm, "_create_completion", _canned('{"score": 80, "confidence": 0.7}'))
    async with system_session() as session:
        data = await llm.chat_json(
            session, system="sys", user="usr", operation="score", user_id=uuid.UUID(user_id)
        )
    assert data == {"score": 80, "confidence": 0.7}
    rows = await _usage_rows(user_id)
    assert len(rows) == 1
    op, pt, ct, cost = rows[0]
    assert op == "score"
    assert pt == 1000 and ct == 200
    # 1000/1e6*0.05 + 200/1e6*0.45 = 0.00014
    assert float(cost) == pytest.approx(0.00014)


async def test_chat_text_returns_and_logs(client: AsyncClient, monkeypatch) -> None:
    user_id = await _signup(client)
    monkeypatch.setattr(llm, "_create_completion", _canned("Dear hiring manager, ..."))
    async with system_session() as session:
        text_out = await llm.chat_text(
            session, system="sys", user="usr", operation="draft", user_id=uuid.UUID(user_id)
        )
    assert text_out.startswith("Dear hiring manager")
    rows = await _usage_rows(user_id)
    assert [r[0] for r in rows] == ["draft"]


async def test_invalid_json_raises_and_no_usage(client: AsyncClient, monkeypatch) -> None:
    user_id = await _signup(client)
    monkeypatch.setattr(llm, "_create_completion", _canned("this is not json"))
    with pytest.raises(LLMError):
        async with system_session() as session:
            await llm.chat_json(
                session, system="s", user="u", operation="score", user_id=uuid.UUID(user_id)
            )
    assert await _usage_rows(user_id) == []  # no charge logged on failure


async def test_retries_then_raises_without_usage(client: AsyncClient, monkeypatch) -> None:
    user_id = await _signup(client)
    calls = {"n": 0}

    async def _always_fail(messages, *, json_mode, temperature, max_tokens):
        calls["n"] += 1
        raise RuntimeError("boom")

    async def _no_sleep(_seconds):
        return None

    monkeypatch.setattr(llm, "_create_completion", _always_fail)
    monkeypatch.setattr(llm.asyncio, "sleep", _no_sleep)
    with pytest.raises(LLMError):
        async with system_session() as session:
            await llm.chat_json(
                session, system="s", user="u", operation="score", user_id=uuid.UUID(user_id)
            )
    assert calls["n"] == llm.MAX_RETRIES + 1  # retried
    assert await _usage_rows(user_id) == []


@pytest.mark.skipif(
    not os.getenv("LLM_LIVE_SMOKE"), reason="set LLM_LIVE_SMOKE=1 (needs real LLM_API_KEY)"
)
async def test_live_smoke(client: AsyncClient) -> None:
    user_id = await _signup(client)
    async with system_session() as session:
        data = await llm.chat_json(
            session,
            system="Return a JSON object with a single key 'ok' set to true.",
            user="ping",
            operation="score",
            user_id=uuid.UUID(user_id),
        )
    assert isinstance(data, dict)
