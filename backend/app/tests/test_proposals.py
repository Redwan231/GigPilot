"""P2-13: Proposals API — create, list/filter, get, patch (edit/outcome), delete.
Derives US-D3/E1, 02_AppFlow §4.7–4.8."""

from httpx import AsyncClient
from sqlalchemy import text

from app.tests.conftest import engine


async def _signup(client: AsyncClient, email: str = "p@example.com") -> str:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _insert_job(ext: str = "pj") -> str:
    async with engine.begin() as conn:
        jid = await conn.scalar(
            text(
                "INSERT INTO jobs (platform, external_id, title, description, url, raw)"
                " VALUES ('remoteok',:e,'Dev','Build','https://x/'||:e,'{}'::jsonb)"
                " RETURNING id"
            ),
            {"e": ext},
        )
        return str(jid)


async def test_create_and_get(client: AsyncClient) -> None:
    token = await _signup(client)
    job_id = await _insert_job()
    r = await client.post(
        "/proposals",
        headers=_auth(token),
        json={"job_id": job_id, "content": "My proposal.", "voice_matched": True},
    )
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assert r.json()["status"] == "used"
    assert r.json()["outcome"] == "pending"

    got = await client.get(f"/proposals/{pid}", headers=_auth(token))
    assert got.status_code == 200
    assert got.json()["content"] == "My proposal."


async def test_create_unknown_job_404(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.post(
        "/proposals",
        headers=_auth(token),
        json={"job_id": "00000000-0000-0000-0000-000000000000", "content": "x"},
    )
    assert r.status_code == 404


async def test_list_and_filter_by_outcome(client: AsyncClient) -> None:
    token = await _signup(client)
    j1 = await _insert_job("a")
    j2 = await _insert_job("b")
    p1 = (
        await client.post("/proposals", headers=_auth(token), json={"job_id": j1, "content": "one"})
    ).json()["id"]
    await client.post("/proposals", headers=_auth(token), json={"job_id": j2, "content": "two"})
    await client.patch(f"/proposals/{p1}", headers=_auth(token), json={"outcome": "won"})

    all_r = await client.get("/proposals", headers=_auth(token))
    assert len(all_r.json()["items"]) == 2
    won_r = await client.get("/proposals?outcome=won", headers=_auth(token))
    assert [p["id"] for p in won_r.json()["items"]] == [p1]


async def test_set_outcome_accepts_hyphen(client: AsyncClient) -> None:
    token = await _signup(client)
    job_id = await _insert_job()
    pid = (
        await client.post(
            "/proposals", headers=_auth(token), json={"job_id": job_id, "content": "x"}
        )
    ).json()["id"]
    r = await client.patch(
        f"/proposals/{pid}", headers=_auth(token), json={"outcome": "no-response"}
    )
    assert r.status_code == 200
    assert r.json()["outcome"] == "no_response"


async def test_edit_content(client: AsyncClient) -> None:
    token = await _signup(client)
    job_id = await _insert_job()
    pid = (
        await client.post(
            "/proposals", headers=_auth(token), json={"job_id": job_id, "content": "old"}
        )
    ).json()["id"]
    r = await client.patch(f"/proposals/{pid}", headers=_auth(token), json={"content": "new"})
    assert r.json()["content"] == "new"


async def test_invalid_outcome_422(client: AsyncClient) -> None:
    token = await _signup(client)
    job_id = await _insert_job()
    pid = (
        await client.post(
            "/proposals", headers=_auth(token), json={"job_id": job_id, "content": "x"}
        )
    ).json()["id"]
    r = await client.patch(f"/proposals/{pid}", headers=_auth(token), json={"outcome": "maybe"})
    assert r.status_code == 422


async def test_delete(client: AsyncClient) -> None:
    token = await _signup(client)
    job_id = await _insert_job()
    pid = (
        await client.post(
            "/proposals", headers=_auth(token), json={"job_id": job_id, "content": "x"}
        )
    ).json()["id"]
    r = await client.delete(f"/proposals/{pid}", headers=_auth(token))
    assert r.status_code == 204
    assert (await client.get(f"/proposals/{pid}", headers=_auth(token))).status_code == 404


async def test_requires_auth(client: AsyncClient) -> None:
    assert (await client.get("/proposals")).status_code == 401


async def test_includes_linked_job_title_platform(client: AsyncClient) -> None:
    # Reconciliation of 02_AppFlow §4.7: list + detail carry the job's title/platform.
    token = await _signup(client)
    job_id = await _insert_job("withjob")
    created = await client.post(
        "/proposals", headers=_auth(token), json={"job_id": job_id, "content": "x"}
    )
    assert created.json()["job_title"] == "Dev"
    assert created.json()["job_platform"] == "remoteok"

    pid = created.json()["id"]
    detail = await client.get(f"/proposals/{pid}", headers=_auth(token))
    assert detail.json()["job_title"] == "Dev"
    assert detail.json()["job_platform"] == "remoteok"

    listed = (await client.get("/proposals", headers=_auth(token))).json()["items"][0]
    assert listed["job_title"] == "Dev"
    assert listed["job_platform"] == "remoteok"
