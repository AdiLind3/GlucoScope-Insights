# -*- coding: utf-8 -*-
import httpx
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.services.usda_client import lookup_carbs_per_100g


def _make_redis(cached_value: str | None = None) -> MagicMock:
    redis = MagicMock()
    redis.get = AsyncMock(return_value=cached_value)
    redis.set = AsyncMock()
    return redis


def _make_http(carbs_value: float = 28.0) -> MagicMock:
    nutrient = {"nutrientId": 1005, "value": carbs_value}
    food = {"foodNutrients": [nutrient]}
    response = MagicMock()
    response.json.return_value = {"foods": [food]}
    response.raise_for_status = MagicMock()
    http = MagicMock()
    http.get = AsyncMock(return_value=response)
    return http


@pytest.mark.asyncio
async def test_cache_hit_returns_cached_value() -> None:
    redis = _make_redis(cached_value="35.5")
    http = _make_http()
    result = await lookup_carbs_per_100g("rice", redis, api_key="key", http_client=http)
    assert result == 35.5


@pytest.mark.asyncio
async def test_cache_hit_skips_http_call() -> None:
    redis = _make_redis(cached_value="35.5")
    http = _make_http()
    await lookup_carbs_per_100g("rice", redis, api_key="key", http_client=http)
    assert http.get.call_count == 0


@pytest.mark.asyncio
async def test_cache_miss_calls_usda_api() -> None:
    redis = _make_redis()
    http = _make_http(carbs_value=28.0)
    result = await lookup_carbs_per_100g("chicken", redis, api_key="key", http_client=http)
    assert result == 28.0


@pytest.mark.asyncio
async def test_cache_miss_stores_result_in_redis() -> None:
    redis = _make_redis()
    http = _make_http(carbs_value=28.0)
    await lookup_carbs_per_100g("chicken", redis, api_key="key", http_client=http)
    redis.set.assert_called_once_with("usda:chicken", "28.0", ex=86400)


@pytest.mark.asyncio
async def test_no_api_key_uses_hardcoded_fallback() -> None:
    redis = _make_redis()
    http = _make_http()
    result = await lookup_carbs_per_100g("rice", redis, api_key=None, http_client=http)
    assert result == 28.7


@pytest.mark.asyncio
async def test_no_api_key_skips_http_call() -> None:
    redis = _make_redis()
    http = _make_http()
    await lookup_carbs_per_100g("rice", redis, api_key=None, http_client=http)
    assert http.get.call_count == 0


@pytest.mark.asyncio
async def test_unknown_food_no_api_key_returns_zero() -> None:
    redis = _make_redis()
    http = _make_http()
    result = await lookup_carbs_per_100g("xyzzy_unknown_food", redis, api_key=None, http_client=http)
    assert result == 0.0


@pytest.mark.asyncio
async def test_uppercase_input_matches_lowercase_fallback() -> None:
    redis = _make_redis()
    http = _make_http()
    result = await lookup_carbs_per_100g("RICE", redis, api_key=None, http_client=http)
    assert result == 28.7


@pytest.mark.asyncio
async def test_missing_nutrient_1005_returns_zero() -> None:
    redis = _make_redis()
    response = MagicMock()
    response.json.return_value = {"foods": [{"foodNutrients": [{"nutrientId": 9999, "value": 100}]}]}
    response.raise_for_status = MagicMock()
    http = MagicMock()
    http.get = AsyncMock(return_value=response)
    result = await lookup_carbs_per_100g("mystery", redis, api_key="key", http_client=http)
    assert result == 0.0


@pytest.mark.asyncio
async def test_empty_foods_list_returns_zero() -> None:
    redis = _make_redis()
    response = MagicMock()
    response.json.return_value = {"foods": []}
    response.raise_for_status = MagicMock()
    http = MagicMock()
    http.get = AsyncMock(return_value=response)
    result = await lookup_carbs_per_100g("nothing", redis, api_key="key", http_client=http)
    assert result == 0.0


@pytest.mark.asyncio
async def test_api_network_error_returns_zero() -> None:
    redis = _make_redis()
    http = MagicMock()
    http.get = AsyncMock(side_effect=httpx.ConnectError("timeout"))
    result = await lookup_carbs_per_100g("rice", redis, api_key="key", http_client=http)
    assert result == 0.0
