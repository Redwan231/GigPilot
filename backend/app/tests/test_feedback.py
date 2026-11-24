"""P2-15: bounded feedback loop — recent outcomes + top winning skills injected
into the scoring prompt (no training). Derives US-E3, 04_TRD §5c."""

import uuid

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
            "display_name": "Dev",
            "primary_category": "Software",
            "skills": ["python", "django"],
            "experience_level": "senior",
        },
    )


async def _job(ext: str, skills: list[str]) -> str:
    async with engine.begin() as conn:
        return str(
            await conn.scalar(
                text(
                    "INSERT INTO jobs (platform, external_id, title, description, skills,"
                    " url, raw) VALUES ('remoteok',:e,'Dev','Build',:s,'https://x/'||:e,"
                    " '{}'::jsonb) RETURNING id"
                ),
                {"e": ext, "s": skills},
            )
        )


async def test_feedback_line_empty_without_outcomes(client: AsyncClient) -> None:
    from app.db.session import system_session
    from app.services.scoring import build_feedback_line

    _, user_id = await _signup(client, "fb0@example.com")
    async with system_session() as session:
        line = await build_feedback_line(session, uuid.UUID(user_id))
    assert line == ""


async def test_feedback_injected_into_scoring_prompt(client: AsyncClient, monkeypatch) -> None:
    token, _ = await _signup(client, "fb1@example.com")
    await _complete_profile(client, token)

    # two won proposals on python jobs
    for ext in ("w1", "w2"):
        jid = await _job(ext, ["python"])
        pid = (
            await client.post("/proposals", headers=_auth(token),
                              json={"job_id": jid, "content": "x"})
        ).json()["id"]
        await client.patch(f"/proposals/{pid}", headers=_auth(token), json={"outcome": "won"})

    target = await _job("target", ["python", "django"])

    captured = {}

    async def _fake(messages, *, json_mode, temperature, max_tokens):
        captured["user"] = messages[-1]["content"]
        return LLMResult(
            content='{"score":70,"confidence":0.6,'
            '"dims":{"skills":70,"seniority":70,"rate":60,"freshness":70}}',
            input_tokens=100,
            output_tokens=40,
            model="glm-5.3-flash",
        )

    monkeypatch.setattr(llm, "_create_completion", _fake)
    fr = FakeRedis()
    app.dependency_overrides[get_redis] = lambda: fr
    try:
        r = await client.post(f"/jobs/{target}/score", headers=_auth(token))
    finally:
        app.dependency_overrides.pop(get_redis, None)

    assert r.status_code == 200, r.text
    prompt = captured["user"]
    assert "won 2" in prompt
    assert "python" in prompt  # top winning skill surfaced
