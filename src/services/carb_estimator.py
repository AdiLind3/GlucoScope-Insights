# -*- coding: utf-8 -*-
"""Two-tier carb estimation: Moondream2 (local) or Gemini flash (cloud)."""
import asyncio
import io
import json
import logging
import re
from typing import Any

from pydantic import BaseModel

from src.services import usda_client

logger = logging.getLogger(__name__)

_moondream_cache: tuple | None = None

_MOONDREAM_PROMPT = (
    "List each food item visible with its estimated weight in grams. "
    "Use this format exactly, one item per line: foodname: Xg"
)

_GEMINI_PROMPT = (
    "Identify each food item in this meal photo. Use the plate as a ~10 inch (25 cm) "
    "reference to estimate portion weight in grams. For each item provide: name, "
    "estimated grams, carbs per 100g (from standard nutrition data). "
    "Prefer slightly conservative (higher) carb estimates for insulin safety. "
    'Respond ONLY with JSON: {"items": [{"name": str, "grams": float, '
    '"carbs_per_100g": float, "carbs_g": float}], "total_carbs_g": float, '
    '"confidence": "high"|"medium"|"low"}'
)


class FoodItemResult(BaseModel):
    name: str
    grams: float
    carbs_per_100g: float
    carbs_g: float


class CarbEstimateResult(BaseModel):
    items: list[FoodItemResult]
    total_carbs_g: float
    confidence: str
    source: str


def _load_moondream() -> tuple:
    from transformers import AutoModelForCausalLM, AutoTokenizer

    logger.info("Loading Moondream2 model (first request)...")
    model = AutoModelForCausalLM.from_pretrained(
        "vikhyatk/moondream2", trust_remote_code=True, revision="2025-01-09"
    )
    tokenizer = AutoTokenizer.from_pretrained(
        "vikhyatk/moondream2", revision="2025-01-09"
    )
    return model, tokenizer


def _run_moondream(image_bytes: bytes) -> list[dict[str, float]]:
    global _moondream_cache
    from PIL import Image

    if _moondream_cache is None:
        _moondream_cache = _load_moondream()
    model, tokenizer = _moondream_cache
    image = Image.open(io.BytesIO(image_bytes))
    encoded = model.encode_image(image)
    answer = model.answer_question(encoded, _MOONDREAM_PROMPT, tokenizer)
    return _parse_moondream_output(answer)


def _parse_moondream_output(text: str) -> list[dict[str, float]]:
    items = []
    for line in text.strip().split("\n"):
        match = re.search(r"([a-zA-Z][a-zA-Z\s]+):\s*(\d+(?:\.\d+)?)\s*g", line)
        if match:
            items.append({"name": match.group(1).strip(), "grams": float(match.group(2))})
    return items


async def estimate_tier1(
    image_bytes: bytes,
    redis: Any,
    usda_api_key: str | None,
) -> CarbEstimateResult:
    raw_items = await asyncio.to_thread(_run_moondream, image_bytes)
    food_items: list[FoodItemResult] = []
    for raw in raw_items:
        carbs_per_100g = await usda_client.lookup_carbs_per_100g(
            raw["name"], redis, api_key=usda_api_key
        )
        carbs_g = round(raw["grams"] * carbs_per_100g / 100, 1)
        food_items.append(
            FoodItemResult(
                name=raw["name"],
                grams=raw["grams"],
                carbs_per_100g=carbs_per_100g,
                carbs_g=carbs_g,
            )
        )
    total = round(sum(f.carbs_g for f in food_items), 1)
    return CarbEstimateResult(
        items=food_items,
        total_carbs_g=total,
        confidence="medium",
        source="tier1_moondream",
    )


async def estimate_tier2(image_bytes: bytes, api_key: str) -> CarbEstimateResult:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-3.1-flash-lite-preview",
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
            types.Part.from_text(text=_GEMINI_PROMPT),
        ],
    )
    data = json.loads(response.text)
    items = [FoodItemResult(**item) for item in data["items"]]
    return CarbEstimateResult(
        items=items,
        total_carbs_g=data["total_carbs_g"],
        confidence=data.get("confidence", "medium"),
        source="tier2_gemini",
    )


async def estimate(image_bytes: bytes, redis: Any, settings: Any) -> CarbEstimateResult:
    tier = settings.meal_estimation_tier
    gemini_key = settings.gemini_api_key
    if tier == "tier2" and not gemini_key:
        raise ValueError("gemini_api_key is required for tier2 estimation")
    if tier == "tier2" or (tier == "auto" and gemini_key):
        logger.info("Using Tier 2 (Gemini) for carb estimation")
        return await estimate_tier2(image_bytes, gemini_key)
    logger.info("Using Tier 1 (Moondream2 + USDA) for carb estimation")
    return await estimate_tier1(image_bytes, redis, settings.usda_api_key)
