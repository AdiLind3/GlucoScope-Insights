# -*- coding: utf-8 -*-
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from src.services.carb_estimator import estimate, estimate_tier1, CarbEstimateResult, FoodItemResult, _parse_moondream_output


def _make_settings(
    tier: str = "auto",
    gemini_key: str | None = None,
    usda_key: str | None = None,
) -> MagicMock:
    s = MagicMock()
    s.meal_estimation_tier = tier
    s.gemini_api_key = gemini_key
    s.usda_api_key = usda_key
    return s


def _fixed_tier1_result() -> CarbEstimateResult:
    return CarbEstimateResult(
        items=[FoodItemResult(name="rice", grams=150.0, carbs_per_100g=28.7, carbs_g=43.05)],
        total_carbs_g=43.05,
        confidence="medium",
        source="tier1_moondream",
    )


def _fixed_tier2_result() -> CarbEstimateResult:
    return CarbEstimateResult(
        items=[FoodItemResult(name="pasta", grams=200.0, carbs_per_100g=30.9, carbs_g=61.8)],
        total_carbs_g=61.8,
        confidence="high",
        source="tier2_gemini",
    )


@pytest.mark.asyncio
async def test_auto_tier_uses_tier2_when_gemini_key_set() -> None:
    settings = _make_settings(tier="auto", gemini_key="key123")
    with patch("src.services.carb_estimator.estimate_tier2", AsyncMock(return_value=_fixed_tier2_result())) as t2, \
         patch("src.services.carb_estimator.estimate_tier1", AsyncMock(return_value=_fixed_tier1_result())):
        await estimate(b"img", MagicMock(), settings)
    assert t2.called


@pytest.mark.asyncio
async def test_auto_tier_falls_back_to_tier1_when_no_gemini_key() -> None:
    settings = _make_settings(tier="auto", gemini_key=None)
    with patch("src.services.carb_estimator.estimate_tier1", AsyncMock(return_value=_fixed_tier1_result())) as t1, \
         patch("src.services.carb_estimator.estimate_tier2", AsyncMock(return_value=_fixed_tier2_result())):
        await estimate(b"img", MagicMock(), settings)
    assert t1.called


@pytest.mark.asyncio
async def test_explicit_tier1_setting_uses_tier1() -> None:
    settings = _make_settings(tier="tier1", gemini_key="key123")
    with patch("src.services.carb_estimator.estimate_tier1", AsyncMock(return_value=_fixed_tier1_result())) as t1, \
         patch("src.services.carb_estimator.estimate_tier2", AsyncMock(return_value=_fixed_tier2_result())):
        await estimate(b"img", MagicMock(), settings)
    assert t1.called


@pytest.mark.asyncio
async def test_explicit_tier2_setting_uses_tier2() -> None:
    settings = _make_settings(tier="tier2", gemini_key="key123")
    with patch("src.services.carb_estimator.estimate_tier2", AsyncMock(return_value=_fixed_tier2_result())) as t2, \
         patch("src.services.carb_estimator.estimate_tier1", AsyncMock(return_value=_fixed_tier1_result())):
        await estimate(b"img", MagicMock(), settings)
    assert t2.called


@pytest.mark.asyncio
async def test_tier2_without_api_key_raises() -> None:
    settings = _make_settings(tier="tier2", gemini_key=None)
    with pytest.raises(ValueError, match="gemini_api_key"):
        await estimate(b"img", MagicMock(), settings)


@pytest.mark.asyncio
async def test_tier1_computes_carbs_g_from_grams_and_rate() -> None:
    redis = MagicMock()
    fake_items = [{"name": "rice", "grams": 150.0}]
    with patch("src.services.carb_estimator._run_moondream", return_value=fake_items), \
         patch("src.services.carb_estimator.asyncio.to_thread", new=AsyncMock(side_effect=lambda fn, *a: fn(*a))), \
         patch("src.services.usda_client.lookup_carbs_per_100g", AsyncMock(return_value=28.0)):
        result = await estimate_tier1(b"img", redis, usda_api_key=None)
    assert result.items[0].carbs_g == 42.0


@pytest.mark.asyncio
async def test_tier1_total_carbs_is_sum_of_items() -> None:
    redis = MagicMock()
    fake_items = [{"name": "rice", "grams": 100.0}, {"name": "apple", "grams": 100.0}]
    usda_returns = [28.0, 14.0]
    with patch("src.services.carb_estimator._run_moondream", return_value=fake_items), \
         patch("src.services.carb_estimator.asyncio.to_thread", new=AsyncMock(side_effect=lambda fn, *a: fn(*a))), \
         patch("src.services.usda_client.lookup_carbs_per_100g", AsyncMock(side_effect=usda_returns)):
        result = await estimate_tier1(b"img", redis, usda_api_key=None)
    assert result.total_carbs_g == 42.0


@pytest.mark.asyncio
async def test_moondream_model_loaded_only_once() -> None:
    import src.services.carb_estimator as mod
    mod._moondream_cache = None  # reset singleton
    redis = MagicMock()
    call_count = 0

    def fake_load() -> tuple:
        nonlocal call_count
        call_count += 1
        fake_model = MagicMock()
        fake_model.encode_image.return_value = MagicMock()
        fake_model.answer_question.return_value = "rice: 100g"
        return fake_model, MagicMock()

    async def fake_to_thread(fn, *args):
        return fn(*args)

    fake_pil = MagicMock()
    fake_pil.Image.open.return_value = MagicMock()
    with patch("src.services.carb_estimator._load_moondream", side_effect=fake_load), \
         patch("asyncio.to_thread", side_effect=fake_to_thread), \
         patch.dict("sys.modules", {"PIL": fake_pil, "PIL.Image": fake_pil.Image}), \
         patch("src.services.usda_client.lookup_carbs_per_100g", AsyncMock(return_value=28.0)):
        await mod.estimate_tier1(b"img", redis, usda_api_key=None)
        await mod.estimate_tier1(b"img", redis, usda_api_key=None)
    assert call_count == 1


def test_parse_moondream_output_extracts_items() -> None:
    text = "rice: 150g\npasta: 200g"
    result = _parse_moondream_output(text)
    assert result[0]["name"] == "rice"


def test_parse_moondream_output_skips_non_matching_lines() -> None:
    text = "rice: 150g\nnot a food item\napple: 80g"
    result = _parse_moondream_output(text)
    assert len(result) == 2
