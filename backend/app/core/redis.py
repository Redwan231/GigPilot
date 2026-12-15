"""Async Redis client (broker/cache). Used for the daily scoring cap (04_TRD §5.7)
and other ephemeral counters. A single lazily-created client is reused.

Upstash uses `rediss://` (TLS). redis-py's `from_url` auto-enables SSL for
that scheme, but we explicitly set `ssl_cert_reqs` to enforce cert validation.
"""

import ssl

from redis import asyncio as aioredis

from app.config import settings

_client: aioredis.Redis | None = None


def get_redis_client() -> aioredis.Redis:
    global _client
    if _client is None:
        kwargs: dict = {"decode_responses": True}
        if settings.redis_url.startswith("rediss://"):
            kwargs["ssl_cert_reqs"] = ssl.CERT_REQUIRED
        _client = aioredis.from_url(settings.redis_url, **kwargs)
    return _client


async def get_redis() -> aioredis.Redis:
    """FastAPI dependency; overridden in tests."""
    return get_redis_client()
