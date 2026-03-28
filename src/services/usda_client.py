# -*- coding: utf-8 -*-
"""USDA FoodData Central carb lookup with Redis caching and hardcoded fallback."""
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_USDA_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
_NUTRIENT_ID_CARBS = 1005

_COMMON_CARBS: dict[str, float] = {
    "rice": 28.7,
    "white rice": 28.7,
    "brown rice": 23.0,
    "pasta": 30.9,
    "bread": 49.0,
    "white bread": 49.0,
    "whole wheat bread": 41.0,
    "potato": 17.0,
    "sweet potato": 20.1,
    "apple": 14.0,
    "banana": 23.0,
    "orange": 12.0,
    "chicken": 0.0,
    "beef": 0.0,
    "egg": 1.1,
    "milk": 4.8,
    "yogurt": 9.0,
    "oatmeal": 12.0,
    "corn": 19.0,
    "carrot": 10.0,
}


async def lookup_carbs_per_100g(
    name: str,
    redis: Any,
    api_key: str | None,
    http_client: httpx.AsyncClient | None = None,
) -> float:
    """Return carbs per 100g for a food name. Returns 0.0 if unknown."""
    normalized = name.lower().strip()
    cache_key = f"usda:{normalized}"

    cached = await redis.get(cache_key)
    if cached is not None:
        return float(cached)

    if api_key is None:
        value = _COMMON_CARBS.get(normalized, 0.0)
        logger.debug("USDA fallback for '%s': %.1fg carbs/100g", normalized, value)
        return value

    client = http_client or httpx.AsyncClient()
    try:
        response = await client.get(
            _USDA_SEARCH_URL,
            params={
                "query": name,
                "dataType": "Foundation,SR Legacy",
                "api_key": api_key,
                "pageSize": 1,
            },
            timeout=5.0,
        )
        data = response.json()
    except Exception:
        logger.warning("USDA API call failed for '%s', returning 0.0", name)
        return 0.0

    foods = data.get("foods", [])
    if not foods:
        return 0.0

    for nutrient in foods[0].get("foodNutrients", []):
        if nutrient.get("nutrientId") == _NUTRIENT_ID_CARBS:
            value = float(nutrient.get("value", 0))
            await redis.set(cache_key, str(value), ex=86400)
            logger.debug("USDA API for '%s': %.1fg carbs/100g (cached)", normalized, value)
            return value

    return 0.0
