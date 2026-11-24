"""Liveness + readiness probes (P2-16, 04_TRD §9).

GET /health is a cheap liveness check (the keep-alive cron hits this).
GET /health/ready verifies the DB and Redis are reachable and returns 503 if
either is down, so a load balancer / deploy gate can wait for dependencies.
"""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text

from app.core.redis import get_redis_client
from app.db.session import system_session

router = APIRouter(tags=["health"])


async def _check_db() -> bool:
    try:
        async with system_session() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001
        return False


async def _check_redis() -> bool:
    try:
        await get_redis_client().ping()
        return True
    except Exception:  # noqa: BLE001
        return False


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/health/ready")
async def ready() -> dict:
    db_ok = await _check_db()
    redis_ok = await _check_redis()
    if db_ok and redis_ok:
        return {"status": "ready", "db": True, "redis": True}
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail={"status": "not_ready", "db": db_ok, "redis": redis_ok},
    )
