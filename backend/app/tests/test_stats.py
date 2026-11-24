"""P2-14: GET /me/stats — win-rate, outcome counts, avg won/lost score.
Derives US-E2."""

import uuid

from httpx import AsyncClient
from sqlalchemy import text

from app.tests.conftest import engine


async def _signup(client: AsyncClient, email: str = "st@example.com") -> tuple[str, str]:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    return r.json()["access_token"], r.json()["user"]["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _job(ext: str) -> str:
    async with engine.begin() as conn:
        return str(
            await conn.scalar(
                text(
                    "INSERT INTO jobs (platform, external_id, title, description, url, raw)"
                    " VALUES ('remoteok',:e,'Dev','Build','https://x/'||:e,'{}'::jsonb)"
                    " RETURNING id"
                ),
                {"e": ext},
            )
        )


async def _score(user_id: str, job_id: str, score: int) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO scores (user_id, job_id, profile_version, score, confidence,"
                " dimensions) VALUES (:u,:j,1,:s,0.8, cast(:d as jsonb))"
            ),
            {
                "u": uuid.UUID(user_id),
                "j": uuid.UUID(job_id),
                "s": score,
                "d": '{"skills":1,"seniority":1,"rate":1,"freshness":1}',
            },
        )


async def _proposal(client: AsyncClient, token: str, job_id: str, outcome: str) -> None:
    pid = (
        await client.post(
            "/proposals", headers=_auth(token), json={"job_id": job_id, "content": "x"}
        )
    ).json()["id"]
    if outcome != "pending":
        await client.patch(f"/proposals/{pid}", headers=_auth(token), json={"outcome": outcome})


async def test_empty_stats(client: AsyncClient) -> None:
    token, _ = await _signup(client)
    r = await client.get("/me/stats", headers=_auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total_proposals"] == 0
    assert body["win_rate"] == 0.0
    assert body["avg_won_score"] is None


async def test_win_rate_and_avg_scores(client: AsyncClient) -> None:
    token, user_id = await _signup(client, "st2@example.com")
    jobs = {o: await _job(o) for o in ("won1", "won2", "lost1", "pend1")}
    await _score(user_id, jobs["won1"], 90)
    await _score(user_id, jobs["won2"], 80)
    await _score(user_id, jobs["lost1"], 40)

    await _proposal(client, token, jobs["won1"], "won")
    await _proposal(client, token, jobs["won2"], "won")
    await _proposal(client, token, jobs["lost1"], "lost")
    await _proposal(client, token, jobs["pend1"], "pending")

    body = (await client.get("/me/stats", headers=_auth(token))).json()
    assert body["total_proposals"] == 4
    assert body["by_outcome"]["won"] == 2
    assert body["outcome_marked"] == 3  # won+lost+no_response (pending excluded)
    assert body["win_rate"] == round(2 / 3, 4)
    assert body["avg_won_score"] == 85.0  # (90+80)/2
    assert body["avg_lost_score"] == 40.0


async def test_sent_over_time_series(client: AsyncClient) -> None:
    # Reconciliation of 02_AppFlow §4.9: proposals-per-day series.
    token, _ = await _signup(client, "st3@example.com")
    j1 = await _job("s1")
    j2 = await _job("s2")
    await _proposal(client, token, j1, "pending")
    await _proposal(client, token, j2, "pending")

    body = (await client.get("/me/stats", headers=_auth(token))).json()
    series = body["sent_over_time"]
    assert isinstance(series, list) and len(series) >= 1
    assert sum(pt["count"] for pt in series) == 2
    assert all("date" in pt and "count" in pt for pt in series)
