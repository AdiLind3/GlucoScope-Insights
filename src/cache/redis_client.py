# -*- coding: utf-8 -*-
"""Async Redis wrapper with graceful degradation and a caching decorator.

Redis is enhancement-only: get() and set() never raise. The app works
without Redis — cache misses just fall through to the underlying function.
"""
import functools
import json
import logging
from typing import Any, Callable

import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

_client: "RedisClient | None" = None


def cache_key(*parts: str) -> str:
    """Join parts with ':' to form a namespaced cache key."""
    return ":".join(parts)


class RedisClient:
    """Thin async wrapper around redis.asyncio.Redis."""

    def __init__(self, url: str) -> None:
        self._url = url
        self._redis: aioredis.Redis | None = None

    async def connect(self) -> None:
        self._redis = aioredis.from_url(self._url, decode_responses=True)
        logger.info("Redis client initialised for %s", self._url)

    async def disconnect(self) -> None:
        if self._redis:
            await self._redis.aclose()
            self._redis = None
            logger.info("Redis client closed")

    async def ping(self) -> bool:
        try:
            return bool(await self._redis.ping())  # type: ignore[union-attr]
        except Exception as exc:
            logger.warning("Redis ping failed: %s", exc)
            return False

    async def get(self, key: str) -> str | None:
        try:
            return await self._redis.get(key)  # type: ignore[union-attr]
        except Exception as exc:
            logger.warning("Redis get failed key=%s: %s", key, exc)
            return None

    async def set(self, key: str, value: str, *, ttl: int) -> None:
        try:
            await self._redis.setex(key, ttl, value)  # type: ignore[union-attr]
        except Exception as exc:
            logger.warning("Redis set failed key=%s: %s", key, exc)

    async def invalidate_pattern(self, pattern: str) -> int:
        """Delete all keys matching pattern. Returns count of deleted keys."""
        try:
            keys = await self._redis.keys(pattern)  # type: ignore[union-attr]
            if not keys:
                return 0
            return await self._redis.delete(*keys)  # type: ignore[union-attr]
        except Exception as exc:
            logger.warning("Redis invalidate_pattern failed pattern=%s: %s", pattern, exc)
            return 0


async def get_redis_client() -> RedisClient:
    """Return the module-level singleton RedisClient (not yet connected)."""
    global _client
    if _client is None:
        _client = RedisClient("redis://localhost:6379/0")
    return _client


def cached(ttl: int) -> Callable:
    """Async decorator that caches the return value of a coroutine in Redis.

    Uses JSON serialisation. Cache key is derived from the function's qualified
    name and all arguments. A cache miss calls the function and stores the result.
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            client = await get_redis_client()
            key = cache_key(func.__module__, func.__qualname__, str(args), str(sorted(kwargs.items())))
            cached_val = await client.get(key)
            if cached_val is not None:
                return json.loads(cached_val)
            result = await func(*args, **kwargs)
            if result is not None:
                await client.set(key, json.dumps(result, default=str), ttl=ttl)
            return result
        return wrapper
    return decorator
