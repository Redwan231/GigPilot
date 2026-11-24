"""P2-1: GET /me (identity + profile) and PATCH /me/profile (upsert, version
bump, onboarding completion). Derives US-A3, 02_AppFlow §4.4."""

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def _signup(client: AsyncClient, email: str = "a@example.com") -> str:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_get_me_before_profile(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.get("/me", headers=_auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["email"] == "a@example.com"
    assert body["profile_complete"] is False
    assert body["profile"] is None


async def test_patch_partial_does_not_complete(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.patch(
        "/me/profile",
        headers=_auth(token),
        json={"display_name": "Ada", "skills": ["python"]},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["profile"]["display_name"] == "Ada"
    # Only 1 skill and no category/level → not complete yet.
    assert body["profile_complete"] is False


async def test_patch_full_profile_completes(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.patch(
        "/me/profile",
        headers=_auth(token),
        json={
            "display_name": "Ada",
            "primary_category": "Web Development",
            "skills": ["python", "fastapi", "postgres"],
            "experience_level": "senior",
            "hourly_rate": "85.00",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["profile_complete"] is True
    assert body["profile"]["skills"] == ["python", "fastapi", "postgres"]
    assert body["profile"]["experience_level"] == "senior"


async def test_profile_version_bumps_on_change(client: AsyncClient) -> None:
    token = await _signup(client)
    r1 = await client.patch(
        "/me/profile", headers=_auth(token), json={"display_name": "Ada"}
    )
    v1 = r1.json()["profile"]["profile_version"]
    r2 = await client.patch(
        "/me/profile", headers=_auth(token), json={"bio": "I build APIs"}
    )
    v2 = r2.json()["profile"]["profile_version"]
    assert v2 == v1 + 1


async def test_skills_deduped_and_trimmed(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.patch(
        "/me/profile",
        headers=_auth(token),
        json={"skills": [" python ", "Python", "fastapi", ""]},
    )
    assert r.status_code == 200, r.text
    assert r.json()["profile"]["skills"] == ["python", "fastapi"]


async def test_invalid_experience_level_rejected(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.patch(
        "/me/profile", headers=_auth(token), json={"experience_level": "wizard"}
    )
    assert r.status_code == 422, r.text


async def test_unknown_field_rejected(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.patch(
        "/me/profile", headers=_auth(token), json={"nickname": "ace"}
    )
    assert r.status_code == 422, r.text


async def test_me_requires_auth(client: AsyncClient) -> None:
    r = await client.get("/me")
    assert r.status_code == 401
