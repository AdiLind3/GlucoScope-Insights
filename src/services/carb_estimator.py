# -*- coding: utf-8 -*-
"""Two-tier carb estimation: Moondream2 (local) or Gemini flash (cloud)."""
import asyncio
import io
import json
import logging
import re
import threading
from typing import Any, Literal

from pydantic import BaseModel

from src.services import usda_client

logger = logging.getLogger(__name__)

_moondream_cache: tuple | None = None
_moondream_lock = threading.Lock()

_MOONDREAM_PROMPT = (
    "List each food item visible with its estimated weight in grams. "
    "Use this format exactly, one item per line: foodname: Xg"
)

_GEMINI_MODEL = "gemini-3.7-flash"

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
    confidence: Literal["high", "medium", "low"]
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
        with _moondream_lock:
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
        match = re.match(r"^([a-zA-Z][a-zA-Z\s]+):\s*(\d+(?:\.\d+)?)\s*g", line.strip())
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


_MAX_IMAGE_PX = 1024


def _normalize_image(image_bytes: bytes) -> bytes:
    """Resize to max 1024px on the long side and re-encode as clean JPEG."""
    from PIL import Image

    original_kb = len(image_bytes) / 1024
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    w, h = img.size
    scale = min(1.0, _MAX_IMAGE_PX / max(w, h))
    if scale < 1.0:
        new_w, new_h = int(w * scale), int(h * scale)
        img = img.resize((new_w, new_h), Image.LANCZOS)
        logger.info(
            "Image resized %dx%d -> %dx%d (%.0f KB input)",
            w, h, new_w, new_h, original_kb,
        )
    else:
        logger.info("Image %dx%d, %.0f KB (no resize needed)", w, h, original_kb)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    result = buf.getvalue()
    logger.info("Normalized image: %.0f KB ready to send", len(result) / 1024)
    return result


def _call_gemini(api_key: str, image_bytes: bytes, model: str = _GEMINI_MODEL) -> dict:
    """Run synchronous Gemini API call. Intended for asyncio.to_thread."""
    from google import genai
    from google.genai import types

    logger.info("Normalizing image for Gemini...")
    clean_bytes = _normalize_image(image_bytes)
    logger.info("Calling Gemini model %s (%.0f KB image)...", model, len(clean_bytes) / 1024)
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model,
        contents=[
            types.Part.from_bytes(data=clean_bytes, mime_type="image/jpeg"),
            types.Part.from_text(text=_GEMINI_PROMPT),
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        ),
    )
    logger.info("Gemini responded, parsing result...")
    raw = response.text or ""
    # strip markdown code fences if model ignores mime_type hint
    raw = re.sub(r"^```(?:json)?\s*", "", raw.strip())
    raw = re.sub(r"\s*```$", "", raw)
    if not raw:
        logger.error("Gemini returned empty response. Finish reason: %s", response.candidates)
        raise ValueError("Gemini returned an empty response")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        logger.error("Gemini response not valid JSON: %r", raw[:500])
        raise


async def estimate_tier2(
    image_bytes: bytes, api_key: str, model: str = _GEMINI_MODEL
) -> CarbEstimateResult:
    try:
        data = await asyncio.to_thread(_call_gemini, api_key, image_bytes, model)
    except Exception as exc:
        logger.error("Gemini estimation failed: %s", exc)
        raise

    items = [FoodItemResult(**item) for item in data.get("items", [])]
    total = round(sum(i.carbs_g for i in items), 1)
    return CarbEstimateResult(
        items=items,
        total_carbs_g=total,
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
        model = getattr(settings, "gemini_model", None) or _GEMINI_MODEL
        return await estimate_tier2(image_bytes, gemini_key, model)
    logger.info("Using Tier 1 (Moondream2 + USDA) for carb estimation")
    return await estimate_tier1(image_bytes, redis, settings.usda_api_key)
