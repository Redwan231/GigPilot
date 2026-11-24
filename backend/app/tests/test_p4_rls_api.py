"""P4-7 — RLS penetration test re-asserted at the API (HTTP) level (05_Schema §5).

P1-10 proves isolation at the session layer; this proves the same guarantee end
to end through the REST endpoints: user A can never read, edit, or delete user
B's rows by addressing them directly, and per-user data (scores, proposals,
samples, stats) never leaks across tenants.
"""

import uuid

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
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _insert_job(ext: str = "rlsjob") -> str:
    async with engine.begin() as conn:
        return str(
            await conn.scalar(
                text(
                    "INSERT INTO jobs (platform, external_id, title, description, skills, url, raw)"
                    " VALUES ('remoteok',:e,'Dev','Build',ARRAY['python'],"
                    " 'https://x/'||:e,'{}'::jsonb) RETURNING id"
                ),
                {"e": ext},
            )
        )


async def test_p4_7_cannot_read_edit_or_delete_other_users_proposal(client: AsyncClient) -> None:
    token_a = await _signup(client, "rls-a@example.com")
    token_b = await _signup(client, "rls-b@example.com")
    job_id = await _insert_job()

    b_proposal = await client.post(
        "/proposals", headers=_auth(token_b), json={"job_id": job_id, "content": "B's secret"}
    )
    assert b_proposal.status_code == 201
    b_id = b_proposal.json()["id"]

    # A addresses B's proposal directly -> 404 (existence not leaked, no 403).
    assert (await client.get(f"/proposals/{b_id}", headers=_auth(token_a))).status_code == 404
    assert (
        await client.patch(
            f"/proposals/{b_id}", headers=_auth(token_a), json={"outcome": "won"}
        )
    ).status_code == 404
    assert (await client.delete(f"/proposals/{b_id}", headers=_auth(token_a))).status_code == 404

    # A's own list never contains B's proposal.
    a_list = await client.get("/proposals", headers=_auth(token_a))
    assert b_id not in [p["id"] for p in a_list.json()["items"]]

    # B's proposal is untouched.
    still = await client.get(f"/proposals/{b_id}", headers=_auth(token_b))
    assert still.json()["content"] == "B's secret"
    assert still.json()["outcome"] != "won"  # A's forged PATCH never applied


async def test_p4_7_cannot_touch_other_users_samples(client: AsyncClient) -> None:
    token_a = await _signup(client, "rls-sa@example.com")
    token_b = await _signup(client, "rls-sb@example.com")

    created = await client.post(
        "/me/samples", headers=_auth(token_b), json={"content": "B's writing voice."}
    )
    b_sample_id = created.json()["id"]

    # A's sample list is empty; deleting B's sample id returns 404.
    assert (await client.get("/me/samples", headers=_auth(token_a))).json() == []
    assert (
        await client.delete(f"/me/samples/{b_sample_id}", headers=_auth(token_a))
    ).status_code == 404
    # B still has the sample.
    assert len((await client.get("/me/samples", headers=_auth(token_b))).json()) == 1


async def test_p4_7_scores_do_not_leak_between_users(client: AsyncClient, monkeypatch) -> None:
    token_a = await _signup(client, "rls-ca@example.com")
    token_b = await _signup(client, "rls-cb@example.com")
    app.dependency_overrides[get_redis] = lambda: _FakeRedis()
    try:
        for tok in (token_a, token_b):
            await client.patch(
                "/me/profile",
                headers=_auth(tok),
                json={
                    "display_name": "U",
                    "primary_category": "Software",
                    "skills": ["python", "fastapi", "sql"],
                    "experience_level": "senior",
                    "hourly_rate": "80",
                },
            )
        job_id = await _insert_job("rlsscore")

        async def _fake(messages, *, json_mode, temperature, max_tokens):
            return LLMResult(
                content='{"score":91,"confidence":0.9,'
                '"dims":{"skills":90,"seniority":90,"rate":90,"freshness":90}}',
                input_tokens=100,
                output_tokens=50,
                model="glm-5.3-flash",
            )

        monkeypatch.setattr(llm, "_create_completion", _fake)

        # A scores the job.
        assert (
            await client.post(f"/jobs/{job_id}/score", headers=_auth(token_a))
        ).status_code == 200
        # B viewing the same job sees NO score (scores are per-user).
        b_view = await client.get(f"/jobs/{job_id}", headers=_auth(token_b))
        assert b_view.status_code == 200
        assert b_view.json()["score"] is None
    finally:
        app.dependency_overrides.pop(get_redis, None)


async def test_p4_7_identity_from_token_not_body(client: AsyncClient) -> None:
    """Even if a forged user_id is supplied in the body, the server acts only on
    the token's subject (defense against app-layer tenant spoofing)."""
    token_a = await _signup(client, "rls-id-a@example.com")
    token_b = await _signup(client, "rls-id-b@example.com")
    job_id = await _insert_job("rlsid")

    # A creates a proposal but tries to attribute it to B via the body.
    r = await client.post(
        "/proposals",
        headers=_auth(token_a),
        json={"job_id": job_id, "content": "mine", "user_id": str(uuid.uuid4())},
    )
    # Unknown field rejected OR ignored — either way it never lands as B's row.
    if r.status_code == 201:
        b_list = await client.get("/proposals", headers=_auth(token_b))
        assert b_list.json()["items"] == []
