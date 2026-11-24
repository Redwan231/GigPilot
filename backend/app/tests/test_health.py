"""P2-16: GET /health (liveness) + GET /health/ready (fails when DB/Redis down)."""

from httpx import AsyncClient

from app.api.routes import health


async def test_health_liveness(client: AsyncClient) -> None:
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


async def test_ready_ok_when_deps_up(client: AsyncClient, monkeypatch) -> None:
    async def _ok() -> bool:
        return True

    monkeypatch.setattr(health, "_check_db", _ok)
    monkeypatch.setattr(health, "_check_redis", _ok)
    r = await client.get("/health/ready")
    assert r.status_code == 200
    assert r.json()["status"] == "ready"


async def test_ready_503_when_redis_down(client: AsyncClient, monkeypatch) -> None:
    async def _ok() -> bool:
        return True

    async def _down() -> bool:
        return False

    monkeypatch.setattr(health, "_check_db", _ok)
    monkeypatch.setattr(health, "_check_redis", _down)
    r = await client.get("/health/ready")
    assert r.status_code == 503
    assert r.json()["detail"]["redis"] is False


async def test_ready_503_when_db_down(client: AsyncClient, monkeypatch) -> None:
    async def _ok() -> bool:
        return True

    async def _down() -> bool:
        return False

    monkeypatch.setattr(health, "_check_db", _down)
    monkeypatch.setattr(health, "_check_redis", _ok)
    r = await client.get("/health/ready")
    assert r.status_code == 503
    assert r.json()["detail"]["db"] is False
