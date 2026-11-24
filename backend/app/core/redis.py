"""Async Redis client (broker/cache). Used for the daily scoring cap (04_TRD §5.7)
and other ephemeral counters. A single lazily-created client is reused."""

from redis import asyncio as aioredis

from app.config import settings

_client: aioredis.Redis | None = None


def get_redis_client() -> aioredis.Redis:
    global _client
    if _client is None:
        _client = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _client


async def get_redis() -> aioredis.Redis:
    """FastAPI dependency; overridden in tests."""
    return get_redis_client()
