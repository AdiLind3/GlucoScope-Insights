"""Tests for src/cache/redis_client.py — all Redis calls are mocked."""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import redis.asyncio as aioredis

from src.cache.redis_client import RedisClient, cache_key, cached, get_redis_client


# ---------------------------------------------------------------------------
# cache_key helpers
# ---------------------------------------------------------------------------


class TestCacheKey:
    def test_cache_key_single_part_returns_string(self) -> None:
        assert isinstance(cache_key("live"), str)

    def test_cache_key_multiple_parts_joined_by_colon(self) -> None:
        assert cache_key("metrics", "30d", "tir") == "metrics:30d:tir"

    def test_cache_key_single_part_has_no_colon(self) -> None:
        assert ":" not in cache_key("live")

    def test_cache_key_preserves_order(self) -> None:
        assert cache_key("a", "b") != cache_key("b", "a")


# ---------------------------------------------------------------------------
# RedisClient.ping
# ---------------------------------------------------------------------------


class TestRedisClientPing:
    @pytest.fixture()
    def client(self) -> RedisClient:
        return RedisClient("redis://localhost:6379/0")

    async def test_ping_returns_true_when_connected(self, client: RedisClient) -> None:
        mock_redis = AsyncMock()
        mock_redis.ping.return_value = True
        client._redis = mock_redis
        assert await client.ping() is True

    async def test_ping_returns_false_on_connection_error(self, client: RedisClient) -> None:
        mock_redis = AsyncMock()
        mock_redis.ping.side_effect = aioredis.RedisError("refused")
        client._redis = mock_redis
        assert await client.ping() is False


# ---------------------------------------------------------------------------
# RedisClient.get
# ---------------------------------------------------------------------------


class TestRedisClientGet:
    @pytest.fixture()
    def client(self) -> RedisClient:
        return RedisClient("redis://localhost:6379/0")

    async def test_get_returns_value_when_key_exists(self, client: RedisClient) -> None:
        mock_redis = AsyncMock()
        mock_redis.get.return_value = "cached_value"
        client._redis = mock_redis
        assert await client.get("some_key") == "cached_value"

    async def test_get_returns_none_when_key_missing(self, client: RedisClient) -> None:
        mock_redis = AsyncMock()
        mock_redis.get.return_value = None
        client._redis = mock_redis
        assert await client.get("missing_key") is None

    async def test_get_returns_none_on_redis_error_without_raising(self, client: RedisClient) -> None:
        mock_redis = AsyncMock()
        mock_redis.get.side_effect = aioredis.RedisError("timeout")
        client._redis = mock_redis
        assert await client.get("any_key") is None


# ---------------------------------------------------------------------------
# RedisClient.set
# ---------------------------------------------------------------------------


class TestRedisClientSet:
    @pytest.fixture()
    def client(self) -> RedisClient:
        return RedisClient("redis://localhost:6379/0")

    async def test_set_calls_setex_with_correct_ttl(self, client: RedisClient) -> None:
        mock_redis = AsyncMock()
        client._redis = mock_redis
        await client.set("k", "v", ttl=60)
        mock_redis.setex.assert_called_once_with("k", 60, "v")

    async def test_set_does_not_raise_on_redis_error(self, client: RedisClient) -> None:
        mock_redis = AsyncMock()
        mock_redis.setex.side_effect = aioredis.RedisError("full")
        client._redis = mock_redis
        await client.set("k", "v", ttl=60)  # must not raise


# ---------------------------------------------------------------------------
# RedisClient.invalidate_pattern
# ---------------------------------------------------------------------------


class TestRedisClientInvalidatePattern:
    @pytest.fixture()
    def client(self) -> RedisClient:
        return RedisClient("redis://localhost:6379/0")

    async def test_invalidate_deletes_all_matching_keys(self, client: RedisClient) -> None:
        mock_redis = AsyncMock()
        mock_redis.keys.return_value = ["metrics:30d:tir", "metrics:7d:tir"]
        mock_redis.delete.return_value = 2
        client._redis = mock_redis
        await client.invalidate_pattern("metrics:*")
        mock_redis.delete.assert_called_once_with("metrics:30d:tir", "metrics:7d:tir")

    async def test_invalidate_returns_count_of_deleted_keys(self, client: RedisClient) -> None:
        mock_redis = AsyncMock()
        mock_redis.keys.return_value = ["k1", "k2", "k3"]
        mock_redis.delete.return_value = 3
        client._redis = mock_redis
        count = await client.invalidate_pattern("k*")
        assert count == 3

    async def test_invalidate_returns_zero_when_no_matches(self, client: RedisClient) -> None:
        mock_redis = AsyncMock()
        mock_redis.keys.return_value = []
        client._redis = mock_redis
        count = await client.invalidate_pattern("nothing:*")
        assert count == 0


# ---------------------------------------------------------------------------
# @cached decorator
# ---------------------------------------------------------------------------


class TestCachedDecorator:
    @pytest.fixture()
    def mock_client(self) -> AsyncMock:
        return AsyncMock(spec=RedisClient)

    async def test_cached_returns_stored_value_on_cache_hit(self, mock_client: AsyncMock) -> None:
        mock_client.get.return_value = json.dumps({"result": 42})

        with patch("src.cache.redis_client.get_redis_client", return_value=mock_client):
            @cached(ttl=60)
            async def compute() -> dict:
                return {"result": 99}  # should NOT be called

            result = await compute()
        assert result == {"result": 42}

    async def test_cached_calls_function_on_cache_miss(self, mock_client: AsyncMock) -> None:
        mock_client.get.return_value = None
        mock_client.set = AsyncMock()
        called = []

        with patch("src.cache.redis_client.get_redis_client", return_value=mock_client):
            @cached(ttl=60)
            async def compute() -> dict:
                called.append(1)
                return {"result": 7}

            await compute()
        assert len(called) == 1

    async def test_cached_stores_result_with_correct_ttl(self, mock_client: AsyncMock) -> None:
        mock_client.get.return_value = None
        mock_client.set = AsyncMock()

        with patch("src.cache.redis_client.get_redis_client", return_value=mock_client):
            @cached(ttl=300)
            async def compute() -> dict:
                return {"x": 1}

            await compute()

        call_kwargs = mock_client.set.call_args
        assert call_kwargs.kwargs.get("ttl", call_kwargs.args[2] if len(call_kwargs.args) > 2 else None) == 300

    async def test_cached_calls_function_again_when_get_returns_none(self, mock_client: AsyncMock) -> None:
        mock_client.get.return_value = None
        mock_client.set = AsyncMock()
        call_count = 0

        with patch("src.cache.redis_client.get_redis_client", return_value=mock_client):
            @cached(ttl=60)
            async def compute() -> dict:
                nonlocal call_count
                call_count += 1
                return {"n": call_count}

            await compute()
            await compute()
        assert call_count == 2


# ---------------------------------------------------------------------------
# RedisClient.connect / disconnect
# ---------------------------------------------------------------------------


class TestRedisClientConnectDisconnect:
    async def test_connect_initialises_internal_redis(self) -> None:
        client = RedisClient("redis://localhost:6379/0")
        with patch("src.cache.redis_client.aioredis.from_url") as mock_from_url:
            mock_from_url.return_value = AsyncMock()
            await client.connect()
        assert client._redis is not None

    async def test_disconnect_sets_redis_to_none(self) -> None:
        client = RedisClient("redis://localhost:6379/0")
        client._redis = AsyncMock()
        await client.disconnect()
        assert client._redis is None

    async def test_disconnect_calls_aclose(self) -> None:
        client = RedisClient("redis://localhost:6379/0")
        mock_redis = AsyncMock()
        client._redis = mock_redis
        await client.disconnect()
        mock_redis.aclose.assert_called_once()


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------


class TestGetRedisClient:
    async def test_get_redis_client_returns_redis_client_instance(self) -> None:
        import src.cache.redis_client as redis_module
        redis_module._client = None  # reset singleton
        client = await get_redis_client()
        assert isinstance(client, RedisClient)
        redis_module._client = None  # cleanup
