# -*- coding: utf-8 -*-
"""TDD tests for basic glucose zone metrics in src/services/metrics.py.

All zone boundary tests use ADA/ISPAD 2019 International Consensus thresholds:
  Very Low:  bg < 54
  Low:       54 <= bg < 70
  In Range:  70 <= bg <= 180   (both 70 and 180 are IN range - inclusive)
  High:      180 < bg <= 250
  Very High: bg > 250
"""
from datetime import datetime, timezone, timedelta

import pytest

from src.services.metrics import (
    calculate_cv,
    calculate_high_pct,
    calculate_low_pct,
    calculate_sensor_usage,
    calculate_tar,
    calculate_tbr,
    calculate_time_in_tight_range,
    calculate_tir,
    calculate_very_high_pct,
    calculate_very_low_pct,
)


# ---------------------------------------------------------------------------
# TIR - Time in Range (70-180 inclusive)
# ---------------------------------------------------------------------------


def test_tir_70_is_in_range():
    assert calculate_tir([70.0]) == 100.0


def test_tir_180_is_in_range():
    assert calculate_tir([180.0]) == 100.0


def test_tir_69_is_out_of_range():
    assert calculate_tir([69.0]) == 0.0


def test_tir_181_is_out_of_range():
    assert calculate_tir([181.0]) == 0.0


def test_tir_empty_returns_none():
    assert calculate_tir([]) is None


def test_tir_mixed():
    # 70 and 180 are in range; 69 and 181 are not -> 2/4 = 50%
    assert calculate_tir([70.0, 180.0, 69.0, 181.0]) == 50.0


def test_tir_all_in_range():
    assert calculate_tir([100.0, 120.0, 150.0]) == 100.0


def test_tir_all_out_of_range():
    assert calculate_tir([50.0, 300.0]) == 0.0


# ---------------------------------------------------------------------------
# Very Low zone (bg < 54)
# ---------------------------------------------------------------------------


def test_very_low_53_is_very_low():
    assert calculate_very_low_pct([53.0]) == 100.0


def test_very_low_54_is_not_very_low():
    assert calculate_very_low_pct([54.0]) == 0.0


def test_very_low_empty_returns_none():
    assert calculate_very_low_pct([]) is None


# ---------------------------------------------------------------------------
# Low zone (54 <= bg < 70)
# ---------------------------------------------------------------------------


def test_low_54_is_low():
    assert calculate_low_pct([54.0]) == 100.0


def test_low_69_is_low():
    assert calculate_low_pct([69.0]) == 100.0


def test_low_70_is_not_low():
    assert calculate_low_pct([70.0]) == 0.0


def test_low_53_is_not_low():
    # 53 is very_low, not low
    assert calculate_low_pct([53.0]) == 0.0


def test_low_empty_returns_none():
    assert calculate_low_pct([]) is None


# ---------------------------------------------------------------------------
# TBR - Time Below Range (all bg < 70: very_low + low combined)
# ---------------------------------------------------------------------------


def test_tbr_69_is_below_range():
    assert calculate_tbr([69.0]) == 100.0


def test_tbr_53_is_below_range():
    assert calculate_tbr([53.0]) == 100.0


def test_tbr_70_is_not_below_range():
    assert calculate_tbr([70.0]) == 0.0


def test_tbr_empty_returns_none():
    assert calculate_tbr([]) is None


# ---------------------------------------------------------------------------
# High zone (180 < bg <= 250)
# ---------------------------------------------------------------------------


def test_high_181_is_high():
    assert calculate_high_pct([181.0]) == 100.0


def test_high_250_is_high():
    assert calculate_high_pct([250.0]) == 100.0


def test_high_251_is_not_high():
    # 251 is very_high, not high
    assert calculate_high_pct([251.0]) == 0.0


def test_high_180_is_not_high():
    # 180 is in range (inclusive)
    assert calculate_high_pct([180.0]) == 0.0


def test_high_empty_returns_none():
    assert calculate_high_pct([]) is None


# ---------------------------------------------------------------------------
# Very High zone (bg > 250)
# ---------------------------------------------------------------------------


def test_very_high_251_is_very_high():
    assert calculate_very_high_pct([251.0]) == 100.0


def test_very_high_250_is_not_very_high():
    # 250 is high, not very_high
    assert calculate_very_high_pct([250.0]) == 0.0


def test_very_high_empty_returns_none():
    assert calculate_very_high_pct([]) is None


# ---------------------------------------------------------------------------
# TAR - Time Above Range (all bg > 180: high + very_high combined)
# ---------------------------------------------------------------------------


def test_tar_181_is_above_range():
    assert calculate_tar([181.0]) == 100.0


def test_tar_300_is_above_range():
    assert calculate_tar([300.0]) == 100.0


def test_tar_180_is_not_above_range():
    assert calculate_tar([180.0]) == 0.0


def test_tar_empty_returns_none():
    assert calculate_tar([]) is None


# ---------------------------------------------------------------------------
# Time in Tight Range (70-140)
# ---------------------------------------------------------------------------


def test_tight_range_70_is_in_tight_range():
    assert calculate_time_in_tight_range([70.0]) == 100.0


def test_tight_range_140_is_in_tight_range():
    assert calculate_time_in_tight_range([140.0]) == 100.0


def test_tight_range_141_is_not_in_tight_range():
    assert calculate_time_in_tight_range([141.0]) == 0.0


def test_tight_range_69_is_not_in_tight_range():
    assert calculate_time_in_tight_range([69.0]) == 0.0


def test_tight_range_empty_returns_none():
    assert calculate_time_in_tight_range([]) is None


# ---------------------------------------------------------------------------
# CV - Coefficient of Variation
# ---------------------------------------------------------------------------


def test_cv_identical_values_is_zero():
    assert calculate_cv([100.0, 100.0, 100.0]) == pytest.approx(0.0)


def test_cv_empty_returns_none():
    assert calculate_cv([]) is None


def test_cv_single_reading_returns_none():
    assert calculate_cv([100.0]) is None


def test_cv_zero_mean_returns_none():
    # Mean of [0, 0] is 0 -> division guard returns None
    assert calculate_cv([0.0, 0.0]) is None


def test_cv_formula_correct():
    # mean=100, stdev computed by statistics.stdev (sample stdev)
    import statistics
    readings = [80.0, 100.0, 120.0]
    expected = (statistics.stdev(readings) / statistics.mean(readings)) * 100.0
    assert calculate_cv(readings) == pytest.approx(expected, rel=1e-6)


# ---------------------------------------------------------------------------
# Sensor Usage
# ---------------------------------------------------------------------------


def test_sensor_usage_100pct():
    # 24 hours = 1440 min / 5 min interval = 288 readings expected; provide 288
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc)
    assert calculate_sensor_usage(start, end, 288) == pytest.approx(100.0)


def test_sensor_usage_zero_when_start_equals_end():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert calculate_sensor_usage(now, now, 100) == 0.0


def test_sensor_usage_clamped_at_100():
    # Provide more readings than expected (impossible in practice but guard is needed)
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 1, 1, 1, 0, tzinfo=timezone.utc)  # 60 min -> 12 expected
    assert calculate_sensor_usage(start, end, 1000) == 100.0


def test_sensor_usage_partial():
    # 12 hours = 720 min / 5 = 144 expected, provide 72 -> 50%
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert calculate_sensor_usage(start, end, 72) == pytest.approx(50.0)
