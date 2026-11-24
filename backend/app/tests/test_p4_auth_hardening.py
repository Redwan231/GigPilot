"""P4-6 — auth hardening (04_TRD §7):
- per-IP brute-force rate limit on auth endpoints,
- refresh-token reuse → full revoke (also asserted in test_auth.py),
- expired refresh → 401 (the backend signal the FE turns into /login?expired=1).
"""

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.config import settings
from app.core import security
from app.db.session import engine
from app.main import app

EMAIL = "harden@example.com"
PASSWORD = "password1"


@pytest.mark.asyncio
async def test_p4_6_login_brute_force_rate_limited(client: AsyncClient, monkeypatch) -> None:
    """After the per-IP allowance is spent, further login attempts get 429 —
    independent of whether the credentials are right (anti-brute-force)."""
    monkeypatch.setattr(settings, "auth_rate_limit", "3/minute")
    await client.post("/auth/signup", json={"email": EMAIL, "password": PASSWORD})

    codes = []
    for _ in range(5):
        r = await client.post("/auth/login", json={"email": EMAIL, "password": "wrongpass1"})
        codes.append(r.status_code)

    assert codes.count(429) >= 1, codes  # the limiter kicked in
    assert 429 in codes[3:]  # only after the 3/min allowance was used


@pytest.mark.asyncio
async def test_p4_6_expired_refresh_returns_401(client: AsyncClient) -> None:
    """An expired refresh token is rejected with 401; the frontend maps this to
    /login?expired=1 (02_AppFlow §4.3/§6)."""
    await client.post("/auth/signup", json={"email": "exp@example.com", "password": PASSWORD})
    raw = client.cookies.get("refresh_token")

    # Age the token past its expiry.
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE refresh_tokens SET expires_at = now() - interval '1 day' "
                "WHERE token_hash = :h"
            ),
            {"h": security.hash_refresh_token(raw)},
        )

    other = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    async with other as c:
        c.cookies.set("refresh_token", raw)
        r = await c.post("/auth/refresh")
    assert r.status_code == 401

    # The expired token is now revoked — a retry still fails (no silent revival).
    retry = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    async with retry as c:
        c.cookies.set("refresh_token", raw)
        assert (await c.post("/auth/refresh")).status_code == 401


@pytest.mark.asyncio
async def test_p4_6_reuse_after_expiry_window(client: AsyncClient) -> None:
    """Replaying a refresh token outside the benign grace window is treated as
    theft: 401 and every outstanding token for that user is revoked."""
    await client.post("/auth/signup", json={"email": "reuse@example.com", "password": PASSWORD})
    r1 = client.cookies.get("refresh_token")
    await client.post("/auth/refresh")  # r1 -> r2
    r2 = client.cookies.get("refresh_token")

    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE refresh_tokens SET revoked_at = now() - interval '30 seconds' "
                "WHERE token_hash = :h"
            ),
            {"h": security.hash_refresh_token(r1)},
        )

    attacker = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    async with attacker as c:
        c.cookies.set("refresh_token", r1)
        assert (await c.post("/auth/refresh")).status_code == 401

    # The legitimate successor r2 is now revoked too (full revoke on theft).
    legit = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    async with legit as c:
        c.cookies.set("refresh_token", r2)
        assert (await c.post("/auth/refresh")).status_code == 401
