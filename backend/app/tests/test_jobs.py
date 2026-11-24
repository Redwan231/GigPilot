"""P2-6: GET /jobs (filters, sort, cursor pagination) + GET /jobs/{id}.
Derives US-B1–B3, 02_AppFlow §4.5–4.6, 04_TRD §4.3."""

import datetime
import uuid

from httpx import AsyncClient
from sqlalchemy import text

from app.tests.conftest import engine


async def _signup(client: AsyncClient, email: str = "j@example.com") -> tuple[str, str]:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    assert r.status_code == 201, r.text
    body = r.json()
    return body["access_token"], body["user"]["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _insert_job(
    platform: str,
    ext: str,
    title: str = "Developer",
    *,
    category: str | None = None,
    skills: list[str] | None = None,
    budget_min: float | None = None,
    budget_max: float | None = None,
    posted_at: datetime.datetime | None = None,
    is_active: bool = True,
) -> uuid.UUID:
    async with engine.begin() as conn:
        return await conn.scalar(
            text(
                "INSERT INTO jobs (platform, external_id, title, description, category,"
                " skills, budget_min, budget_max, url, posted_at, is_active, raw)"
                " VALUES (:p,:e,:t,'desc',:cat,:skills,:bmin,:bmax,:url,:posted,:active,"
                " '{}'::jsonb) RETURNING id"
            ),
            {
                "p": platform, "e": ext, "t": title, "cat": category,
                "skills": skills or [], "bmin": budget_min, "bmax": budget_max,
                "url": f"https://x/{ext}", "posted": posted_at, "active": is_active,
            },
        )


async def _insert_score(user_id: str, job_id: uuid.UUID, score: int) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO scores (user_id, job_id, profile_version, score, confidence,"
                " dimensions) VALUES (:u,:j,1,:s,0.80, cast(:dims as jsonb))"
            ),
            {
                "u": uuid.UUID(user_id),
                "j": job_id,
                "s": score,
                "dims": '{"skills":80,"seniority":70,"rate":60,"freshness":90}',
            },
        )


async def test_feed_lists_only_active(client: AsyncClient) -> None:
    token, _ = await _signup(client)
    await _insert_job("remoteok", "1")
    await _insert_job("remotive", "2")
    await _insert_job("wwr", "3", is_active=False)
    r = await client.get("/jobs", headers=_auth(token))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert {i["external_id"] for i in items} == {"1", "2"}


async def test_filter_by_platform_and_skill(client: AsyncClient) -> None:
    token, _ = await _signup(client)
    await _insert_job("remoteok", "1", skills=["python", "fastapi"])
    await _insert_job("remotive", "2", skills=["go"])
    r = await client.get("/jobs?platform=remoteok", headers=_auth(token))
    assert [i["external_id"] for i in r.json()["items"]] == ["1"]
    r2 = await client.get("/jobs?skill=go", headers=_auth(token))
    assert [i["external_id"] for i in r2.json()["items"]] == ["2"]


async def test_budget_filter_keeps_null_budget(client: AsyncClient) -> None:
    token, _ = await _signup(client)
    await _insert_job("remoteok", "null_b")  # no budget
    await _insert_job("remoteok", "low", budget_max=100)
    await _insert_job("remoteok", "high", budget_max=9000)
    r = await client.get("/jobs?budget_min=5000", headers=_auth(token))
    got = {i["external_id"] for i in r.json()["items"]}
    assert "null_b" in got  # null-budget never hidden
    assert "high" in got
    assert "low" not in got  # explicit budget below the floor is excluded


async def test_min_score_excludes_unscored(client: AsyncClient) -> None:
    token, user_id = await _signup(client)
    scored = await _insert_job("remoteok", "scored")
    await _insert_job("remoteok", "unscored")
    await _insert_score(user_id, scored, 82)
    r = await client.get("/jobs?min_score=50", headers=_auth(token))
    items = r.json()["items"]
    assert [i["external_id"] for i in items] == ["scored"]
    assert items[0]["score"]["score"] == 82


async def test_sort_by_score_ranks_scored_first(client: AsyncClient) -> None:
    token, user_id = await _signup(client)
    a = await _insert_job("remoteok", "a")
    await _insert_job("remoteok", "b")
    await _insert_score(user_id, a, 90)
    r = await client.get("/jobs?sort=score", headers=_auth(token))
    ids = [i["external_id"] for i in r.json()["items"]]
    assert ids[0] == "a"  # scored sinks unscored below


async def test_cursor_pagination(client: AsyncClient) -> None:
    token, _ = await _signup(client)
    base = datetime.datetime(2026, 11, 20, tzinfo=datetime.UTC)
    for i in range(3):
        await _insert_job("remoteok", str(i), posted_at=base + datetime.timedelta(hours=i))
    r1 = await client.get("/jobs?limit=2", headers=_auth(token))
    body1 = r1.json()
    assert len(body1["items"]) == 2
    assert body1["next_cursor"] is not None
    r2 = await client.get(f"/jobs?limit=2&cursor={body1['next_cursor']}", headers=_auth(token))
    body2 = r2.json()
    assert len(body2["items"]) == 1
    assert body2["next_cursor"] is None


async def test_get_job_detail_with_score_and_proposal(client: AsyncClient) -> None:
    token, user_id = await _signup(client)
    job_id = await _insert_job("remoteok", "d1", title="Rails Dev")
    await _insert_score(user_id, job_id, 75)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO proposals (user_id, job_id, content, status, outcome,"
                " voice_matched) VALUES (:u,:j,'draft text','draft','pending',true)"
            ),
            {"u": uuid.UUID(user_id), "j": job_id},
        )
    r = await client.get(f"/jobs/{job_id}", headers=_auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["title"] == "Rails Dev"
    assert body["description"] == "desc"
    assert body["score"]["score"] == 75
    assert body["score"]["dimensions"]["skills"] == 80
    assert len(body["proposals"]) == 1


async def test_get_job_404(client: AsyncClient) -> None:
    token, _ = await _signup(client)
    r = await client.get(
        "/jobs/00000000-0000-0000-0000-000000000000", headers=_auth(token)
    )
    assert r.status_code == 404


async def test_feed_requires_auth(client: AsyncClient) -> None:
    r = await client.get("/jobs")
    assert r.status_code == 401
