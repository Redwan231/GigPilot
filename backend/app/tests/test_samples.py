"""P2-2: writing samples CRUD with size/count limits. Derives US-A4."""

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def _signup(client: AsyncClient, email: str = "s@example.com") -> str:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_list_empty(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.get("/me/samples", headers=_auth(token))
    assert r.status_code == 200
    assert r.json() == []


async def test_create_and_list(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.post(
        "/me/samples",
        headers=_auth(token),
        json={"source_type": "paste", "content": "Hello, I build reliable APIs."},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["source_type"] == "paste"
    assert body["content"] == "Hello, I build reliable APIs."
    assert "id" in body and "created_at" in body

    r2 = await client.get("/me/samples", headers=_auth(token))
    assert r2.status_code == 200
    assert len(r2.json()) == 1


async def test_default_source_type_is_paste(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.post("/me/samples", headers=_auth(token), json={"content": "abc"})
    assert r.status_code == 201
    assert r.json()["source_type"] == "paste"


async def test_oversized_content_rejected(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.post(
        "/me/samples", headers=_auth(token), json={"content": "x" * 20_001}
    )
    assert r.status_code == 422, r.text


async def test_empty_content_rejected(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.post(
        "/me/samples", headers=_auth(token), json={"content": "   "}
    )
    assert r.status_code == 422, r.text


async def test_sixth_sample_rejected(client: AsyncClient) -> None:
    token = await _signup(client)
    for i in range(5):
        r = await client.post(
            "/me/samples", headers=_auth(token), json={"content": f"sample {i}"}
        )
        assert r.status_code == 201, r.text
    r6 = await client.post(
        "/me/samples", headers=_auth(token), json={"content": "one too many"}
    )
    assert r6.status_code == 409, r6.text


async def test_invalid_source_type_rejected(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.post(
        "/me/samples",
        headers=_auth(token),
        json={"source_type": "scan", "content": "abc"},
    )
    assert r.status_code == 422, r.text


async def test_unknown_field_rejected(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.post(
        "/me/samples", headers=_auth(token), json={"content": "abc", "title": "x"}
    )
    assert r.status_code == 422, r.text


async def test_delete_sample(client: AsyncClient) -> None:
    token = await _signup(client)
    created = await client.post(
        "/me/samples", headers=_auth(token), json={"content": "to delete"}
    )
    sample_id = created.json()["id"]

    r = await client.delete(f"/me/samples/{sample_id}", headers=_auth(token))
    assert r.status_code == 204

    r2 = await client.get("/me/samples", headers=_auth(token))
    assert r2.json() == []


async def test_delete_missing_sample_404(client: AsyncClient) -> None:
    token = await _signup(client)
    r = await client.delete(
        "/me/samples/00000000-0000-0000-0000-000000000000", headers=_auth(token)
    )
    assert r.status_code == 404


async def test_samples_require_auth(client: AsyncClient) -> None:
    r = await client.get("/me/samples")
    assert r.status_code == 401
