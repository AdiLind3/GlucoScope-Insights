# -*- coding: utf-8 -*-
"""Tests for src/services/patterns.py pattern detection functions.

TDD: all tests written before patterns.py exists. One assertion per test.
"""
from datetime import date, datetime, timedelta

import pytest

from src.services.patterns import (
    PatternResult,
    detect_dawn_phenomenon,
    detect_nocturnal_hypo,
    detect_post_meal_spikes,
    detect_unannounced_meals,
)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _dawn_readings(
    start: date,
    n_days: int,
    bg_at_4am: float,
    bg_at_8am: float,
) -> list[tuple[float, datetime]]:
    """Two readings per day at 04:00 and 08:00."""
    result = []
    for i in range(n_days):
        day = datetime(start.year, start.month, start.day) + timedelta(days=i)
        result.append((bg_at_4am, day.replace(hour=4, minute=0, second=0)))
        result.append((bg_at_8am, day.replace(hour=8, minute=0, second=0)))
    return result


def _night_readings(
    bg: float,
    hour: int,
    n_nights: int,
    start: date | None = None,
) -> list[tuple[float, datetime]]:
    """One reading per night at the given hour."""
    if start is None:
        start = date(2026, 3, 1)
    result = []
    for i in range(n_nights):
        day = datetime(start.year, start.month, start.day) + timedelta(days=i)
        result.append((bg, day.replace(hour=hour, minute=0, second=0)))
    return result


def _rapid_rise(
    base: datetime,
    roc_per_min: float,
    n_readings: int = 5,
) -> list[tuple[float, datetime]]:
    """Evenly spaced 5-min readings with a fixed rate of change."""
    bg = 100.0
    result = []
    for i in range(n_readings):
        result.append((bg, base + timedelta(minutes=i * 5)))
        bg += roc_per_min * 5
    return result


# ---------------------------------------------------------------------------
# Dawn Phenomenon
# ---------------------------------------------------------------------------


class TestDawnPhenomenon:
    def test_dawn_not_detected_below_30_rise(self) -> None:
        readings = _dawn_readings(date(2026, 3, 1), n_days=4, bg_at_4am=100.0, bg_at_8am=125.0)
        result = detect_dawn_phenomenon(readings, boluses=[])
        assert result.detected is False

    def test_dawn_detected_when_rise_above_30_on_majority_days(self) -> None:
        readings = _dawn_readings(date(2026, 3, 1), n_days=4, bg_at_4am=80.0, bg_at_8am=115.0)
        result = detect_dawn_phenomenon(readings, boluses=[])
        assert result.detected is True

    def test_dawn_excluded_when_carb_bolus_in_window(self) -> None:
        readings = _dawn_readings(date(2026, 3, 1), n_days=4, bg_at_4am=80.0, bg_at_8am=115.0)
        boluses = [
            (datetime(2026, 3, 1, 6, 0) + timedelta(days=i), 30.0)
            for i in range(4)
        ]
        result = detect_dawn_phenomenon(readings, boluses=boluses)
        assert result.detected is False

    def test_dawn_requires_minimum_3_days(self) -> None:
        readings = _dawn_readings(date(2026, 3, 1), n_days=2, bg_at_4am=80.0, bg_at_8am=115.0)
        result = detect_dawn_phenomenon(readings, boluses=[])
        assert result.detected is False

    def test_dawn_confidence_is_fraction_of_qualifying_days(self) -> None:
        big = _dawn_readings(date(2026, 3, 1), n_days=3, bg_at_4am=80.0, bg_at_8am=120.0)
        small = _dawn_readings(date(2026, 3, 4), n_days=2, bg_at_4am=100.0, bg_at_8am=115.0)
        result = detect_dawn_phenomenon(big + small, boluses=[])
        assert result.confidence == pytest.approx(3.0 / 5.0)


# ---------------------------------------------------------------------------
# Nocturnal Hypoglycemia
# ---------------------------------------------------------------------------


class TestNocturnalHypo:
    def test_nocturnal_not_detected_when_none(self) -> None:
        readings = _night_readings(bg=90.0, hour=2, n_nights=10)
        result = detect_nocturnal_hypo(readings)
        assert result.detected is False

    def test_nocturnal_detected_at_two_nights(self) -> None:
        readings = _night_readings(bg=65.0, hour=2, n_nights=2)
        result = detect_nocturnal_hypo(readings)
        assert result.detected is True

    def test_nocturnal_69_is_hypo(self) -> None:
        readings = _night_readings(bg=69.0, hour=2, n_nights=2)
        result = detect_nocturnal_hypo(readings)
        assert result.detected is True

    def test_nocturnal_70_is_not_hypo(self) -> None:
        readings = _night_readings(bg=70.0, hour=2, n_nights=5)
        result = detect_nocturnal_hypo(readings)
        assert result.detected is False

    def test_nocturnal_only_midnight_to_six(self) -> None:
        readings = _night_readings(bg=65.0, hour=7, n_nights=5)
        result = detect_nocturnal_hypo(readings)
        assert result.detected is False


# ---------------------------------------------------------------------------
# Post-Meal Spikes
# ---------------------------------------------------------------------------


class TestPostMealSpikes:
    def test_spike_not_detected_when_peak_below_180(self) -> None:
        meal_time = datetime(2026, 3, 1, 12, 0)
        readings = [
            (100.0, meal_time),
            (150.0, meal_time + timedelta(hours=1)),
            (140.0, meal_time + timedelta(hours=2)),
        ]
        result = detect_post_meal_spikes(readings, meal_boluses=[(meal_time, 50.0, 100.0)])
        assert result.detected is False

    def test_spike_detected_when_peak_above_180_and_rise_above_50(self) -> None:
        meal_time = datetime(2026, 3, 1, 12, 0)
        readings = [
            (100.0, meal_time - timedelta(minutes=5)),
            (160.0, meal_time + timedelta(minutes=30)),
            (200.0, meal_time + timedelta(hours=1)),
            (170.0, meal_time + timedelta(hours=2)),
        ]
        result = detect_post_meal_spikes(readings, meal_boluses=[(meal_time, 50.0, 100.0)])
        assert result.detected is True


# ---------------------------------------------------------------------------
# Unannounced Meals
# ---------------------------------------------------------------------------


class TestUnannouncedMeals:
    def test_unannounced_not_detected_when_bolus_present(self) -> None:
        base = datetime(2026, 3, 1, 14, 0)
        readings = _rapid_rise(base, roc_per_min=3.0, n_readings=5)
        boluses = [(base, 30.0)]
        result = detect_unannounced_meals(readings, boluses, isf=50.0, ic_ratio=10.0)
        assert result.detected is False

    def test_unannounced_detected_when_rapid_rise_without_bolus(self) -> None:
        base = datetime(2026, 3, 1, 14, 0)
        readings = _rapid_rise(base, roc_per_min=3.0, n_readings=5)
        result = detect_unannounced_meals(readings, boluses_with_carbs=[], isf=50.0, ic_ratio=10.0)
        assert result.detected is True

    def test_unannounced_roc_threshold_is_2_mg_dl_per_min(self) -> None:
        # Exactly 2.0 mg/dL/min should NOT trigger (threshold is > 2.0)
        base = datetime(2026, 3, 1, 14, 0)
        readings = _rapid_rise(base, roc_per_min=2.0, n_readings=5)
        result = detect_unannounced_meals(readings, boluses_with_carbs=[], isf=50.0, ic_ratio=10.0)
        assert result.detected is False

    def test_unannounced_requires_3_consecutive_intervals(self) -> None:
        # Only 2 consecutive intervals above 2.0 then flat — should not trigger
        base = datetime(2026, 3, 1, 14, 0)
        readings = [
            (100.0, base),
            (115.0, base + timedelta(minutes=5)),   # +3.0/min
            (130.0, base + timedelta(minutes=10)),  # +3.0/min  (only 2 intervals so far)
            (130.0, base + timedelta(minutes=15)),  # flat
            (130.0, base + timedelta(minutes=20)),  # flat
        ]
        result = detect_unannounced_meals(readings, boluses_with_carbs=[], isf=50.0, ic_ratio=10.0)
        assert result.detected is False
