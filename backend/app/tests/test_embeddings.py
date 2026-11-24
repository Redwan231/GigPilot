"""P2-3: Gemini embeddings + chunking; embed on sample create, chunks cascade
on delete. Acceptance: chunks+vectors written, dim=768. Derives US-A4."""

import uuid

from httpx import AsyncClient
from sqlalchemy import text

from app.ai.embeddings import chunk_text
from app.tests.conftest import engine


async def _signup(client: AsyncClient, email: str = "e@example.com") -> tuple[str, str]:
    r = await client.post("/auth/signup", json={"email": email, "password": "password1"})
    assert r.status_code == 201, r.text
    body = r.json()
    return body["access_token"], body["user"]["id"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_chunk_short_text_single_chunk() -> None:
    assert chunk_text("a short sample") == ["a short sample"]


def test_chunk_empty_is_empty() -> None:
    assert chunk_text("   ") == []


def test_chunk_long_text_multiple_chunks() -> None:
    long = " ".join(["word"] * 2000)  # ~10k chars
    chunks = chunk_text(long, max_chars=1500, overlap=200)
    assert len(chunks) > 1
    assert all(len(c) <= 1500 for c in chunks)
    assert all(c.strip() for c in chunks)


async def _chunk_dims(user_id: str) -> list[int]:
    async with engine.begin() as conn:
        rows = await conn.execute(
            text("SELECT vector_dims(embedding) FROM sample_chunks WHERE user_id = :u"),
            {"u": uuid.UUID(user_id)},
        )
        return list(rows.scalars().all())


async def test_create_writes_chunks_with_dim_768(client: AsyncClient) -> None:
    token, user_id = await _signup(client)
    r = await client.post(
        "/me/samples",
        headers=_auth(token),
        json={"content": "I design resilient backends. " * 200},  # forces chunking
    )
    assert r.status_code == 201, r.text

    dims = await _chunk_dims(user_id)
    assert len(dims) >= 1  # chunks written
    assert all(d == 768 for d in dims)  # every vector is 768-d


async def test_delete_sample_cascades_chunks(client: AsyncClient) -> None:
    token, user_id = await _signup(client)
    created = await client.post(
        "/me/samples", headers=_auth(token), json={"content": "voice sample"}
    )
    sample_id = created.json()["id"]
    assert len(await _chunk_dims(user_id)) >= 1

    r = await client.delete(f"/me/samples/{sample_id}", headers=_auth(token))
    assert r.status_code == 204
    assert await _chunk_dims(user_id) == []
