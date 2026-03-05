# -*- coding: utf-8 -*-
"""TDD tests for advanced glucose metrics in src/services/metrics.py.

Covers: GMI, eA1C, GRI, J-Index, MAGE, MODD, CONGA, LBGI, HBGI, ADRR.

Clinical sources:
  GMI: Bergenstal et al., Diabetes Care 2018
  eA1C: Nathan et al., ADAG 2008
  GRI: Klonoff et al., Diabetes Care 2023
  LBGI/HBGI/ADRR: Kovatchev et al. 2006 - formula includes 10x multiplier
  J-Index: Wojcicki 1995
  MAGE: Service et al. 1970
  MODD: Molnar et al. 1972
  CONGA: McDonnell et al. 2005
"""
import math
import statistics
from datetime import datetime, timedelta, timezone

import pytest

from src.services.metrics import (
    calculate_adrr,
    calculate_conga,
    calculate_ea1c,
    calculate_gmi,
    calculate_gri,
    calculate_hbgi,
    calculate_j_index,
    calculate_lbgi,
    calculate_mage,
    calculate_modd,
)


# ---------------------------------------------------------------------------
# GMI - Glucose Management Indicator (Bergenstal 2018)
# Formula: GMI (%) = 3.31 + 0.02392 * mean_glucose_mg_dl
# ---------------------------------------------------------------------------


def test_gmi_at_150():
    expected = 3.31 + 0.02392 * 150.0
    assert calculate_gmi(150.0) == pytest.approx(expected, abs=0.001)


def test_gmi_at_100():
    # 3.31 + 0.02392*100 = 5.702
    assert calculate_gmi(100.0) == pytest.approx(5.702, abs=0.001)


def test_gmi_at_154():
    # Clinical reference: mean BG ~154 mg/dL corresponds to ~7% GMI
    assert calculate_gmi(154.0) == pytest.approx(7.0, abs=0.05)


def test_gmi_increases_with_glucose():
    assert calculate_gmi(200.0) > calculate_gmi(150.0)


# ---------------------------------------------------------------------------
# eA1C - estimated A1c (Nathan ADAG 2008)
# Formula: eA1C = (46.7 + mean_glucose) / 28.7
# ---------------------------------------------------------------------------


def test_ea1c_at_150():
    expected = (46.7 + 150.0) / 28.7
    assert calculate_ea1c(150.0) == pytest.approx(expected, abs=0.001)


def test_ea1c_at_154():
    # ~7% expected (close to A1C=7.0 clinical reference for mean ~154)
    assert calculate_ea1c(154.0) == pytest.approx(7.0, abs=0.1)


def test_ea1c_increases_with_glucose():
    assert calculate_ea1c(200.0) > calculate_ea1c(150.0)


# ---------------------------------------------------------------------------
# GRI - Glycemia Risk Index (Klonoff 2023)
# Formula: GRI = 3.0*VL% + 2.4*L% + 1.6*VH% + 0.8*H%, clamped to [0, 100]
# ---------------------------------------------------------------------------


def test_gri_all_in_range_is_zero():
    assert calculate_gri({}) == 0.0


def test_gri_100pct_very_low_clamped_to_100():
    # 3.0 * 100 = 300, must be clamped to 100
    assert calculate_gri({"very_low": 100.0}) == 100.0


def test_gri_100pct_very_high_clamped_to_100():
    # 1.6 * 100 = 160, must be clamped to 100
    assert calculate_gri({"very_high": 100.0}) == 100.0


def test_gri_formula_mixed_zones():
    # 3.0*2 + 2.4*3 + 1.6*1 + 0.8*4 = 6 + 7.2 + 1.6 + 3.2 = 18.0
    zones = {"very_low": 2.0, "low": 3.0, "very_high": 1.0, "high": 4.0}
    assert calculate_gri(zones) == pytest.approx(18.0, abs=0.01)


def test_gri_missing_keys_treated_as_zero():
    # only very_low provided = 3.0 * 10 = 30
    assert calculate_gri({"very_low": 10.0}) == pytest.approx(30.0, abs=0.01)


# ---------------------------------------------------------------------------
# J-Index (Wojcicki 1995)
# Formula: J = 0.001 * (mean + sd)^2
# ---------------------------------------------------------------------------


def test_j_index_known_value():
    # 0.001 * (150 + 30)^2 = 0.001 * 32400 = 32.4
    assert calculate_j_index(150.0, 30.0) == pytest.approx(32.4, abs=0.01)


def test_j_index_zero_sd():
    # 0.001 * (120 + 0)^2 = 14.4
    assert calculate_j_index(120.0, 0.0) == pytest.approx(14.4, abs=0.01)


def test_j_index_increases_with_sd():
    assert calculate_j_index(150.0, 40.0) > calculate_j_index(150.0, 20.0)


# ---------------------------------------------------------------------------
# MAGE - Mean Amplitude of Glycemic Excursions (Service 1970)
# ---------------------------------------------------------------------------


def test_mage_empty_returns_none():
    assert calculate_mage([]) is None


def test_mage_insufficient_data_returns_none():
    # Fewer than 10 readings -> None
    assert calculate_mage([100.0] * 9) is None


def test_mage_flat_signal_returns_zero():
    # No turning points, no excursions -> 0.0
    assert calculate_mage([120.0] * 50) == pytest.approx(0.0)


def test_mage_large_excursion_counted():
    # Alternating signal: strict local extrema at every reading, amplitude = 120
    # SD ~60, excursion 120 >> SD -> all qualify -> MAGE ~120
    readings = [80.0, 200.0] * 25
    result = calculate_mage(readings)
    assert result is not None
    assert result > 50.0


# ---------------------------------------------------------------------------
# MODD - Mean of Daily Differences (Molnar 1972)
# ---------------------------------------------------------------------------


def test_modd_single_day_returns_none():
    assert calculate_modd([[100.0, 110.0, 120.0]]) is None


def test_modd_identical_days_returns_zero():
    day = [100.0, 120.0, 140.0, 110.0]
    assert calculate_modd([day, day]) == pytest.approx(0.0)


def test_modd_different_days_computes_mean_difference():
    day_a = [100.0, 120.0]
    day_b = [110.0, 130.0]
    # differences: |100-110|=10, |120-130|=10 -> mean=10
    assert calculate_modd([day_a, day_b]) == pytest.approx(10.0, abs=0.01)


def test_modd_requires_two_days():
    assert calculate_modd([]) is None


# ---------------------------------------------------------------------------
# CONGA-n (McDonnell 2005)
# SD of (BG(t) - BG(t - n_hours)) pairs within 10-min tolerance
# ---------------------------------------------------------------------------


def test_conga_empty_returns_none():
    assert calculate_conga([], 1) is None


def test_conga_constant_glucose_returns_zero():
    # Same BG at all times -> all differences = 0 -> SD = 0
    base = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    readings = [(120.0, base + timedelta(hours=i)) for i in range(5)]
    assert calculate_conga(readings, 1) == pytest.approx(0.0, abs=0.01)


def test_conga_requires_at_least_two_matched_pairs():
    # Only one reading, cannot find any t - n_hours match -> None
    base = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert calculate_conga([(120.0, base)], 1) is None


def test_conga_sd_nonzero_when_glucose_changes():
    base = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    readings = [
        (100.0, base),
        (110.0, base + timedelta(hours=1)),
        (130.0, base + timedelta(hours=2)),
        (90.0, base + timedelta(hours=3)),
        (115.0, base + timedelta(hours=4)),
    ]
    result = calculate_conga(readings, 1)
    assert result is not None
    assert result > 0.0


# ---------------------------------------------------------------------------
# LBGI / HBGI / ADRR (Kovatchev 2006)
# Correct formula: 10 * max(0, f(bg))^2 and 10 * min(0, f(bg))^2
# where f(bg) = 1.509 * (ln(bg)^1.084 - 5.381)
# ---------------------------------------------------------------------------


def test_lbgi_empty_returns_none():
    assert calculate_lbgi([]) is None


def test_lbgi_zero_bg_filtered():
    # bg <= 0 triggers log(0) - must be filtered out -> None if no valid readings
    assert calculate_lbgi([0.0, -5.0]) is None


def test_lbgi_higher_for_lower_glucose():
    # Lower glucose -> higher low-glucose risk
    assert calculate_lbgi([50.0]) > calculate_lbgi([100.0])


def test_lbgi_high_glucose_has_near_zero_lbgi():
    # bg well above 112.5 mg/dL -> f(bg) > 0 -> rl = 0 -> lbgi near 0
    result = calculate_lbgi([300.0])
    assert result == pytest.approx(0.0, abs=0.01)


def test_hbgi_empty_returns_none():
    assert calculate_hbgi([]) is None


def test_hbgi_zero_bg_filtered():
    assert calculate_hbgi([0.0]) is None


def test_hbgi_higher_for_higher_glucose():
    assert calculate_hbgi([300.0]) > calculate_hbgi([150.0])


def test_hbgi_low_glucose_has_near_zero_hbgi():
    # bg well below 112.5 mg/dL -> f(bg) < 0 -> rh = 0 -> hbgi near 0
    result = calculate_hbgi([50.0])
    assert result == pytest.approx(0.0, abs=0.01)


def test_adrr_single_day_returns_none():
    assert calculate_adrr([[100.0, 120.0, 80.0]]) is None


def test_adrr_empty_returns_none():
    assert calculate_adrr([]) is None


def test_adrr_two_days_returns_value():
    day = [70.0, 100.0, 150.0, 200.0, 250.0]
    result = calculate_adrr([day, day])
    assert result is not None
    assert result >= 0.0


def test_adrr_higher_risk_days_give_higher_score():
    stable_days = [[100.0, 110.0, 105.0], [100.0, 110.0, 105.0]]
    risky_days = [[40.0, 110.0, 350.0], [40.0, 110.0, 350.0]]
    assert calculate_adrr(risky_days) > calculate_adrr(stable_days)


def test_adrr_skips_days_with_all_zero_bg():
    # One valid day, one all-zero day (skipped) -> result from the valid day only
    valid_day = [100.0, 150.0, 200.0]
    zero_day = [0.0, 0.0, 0.0]
    result = calculate_adrr([valid_day, zero_day])
    assert result is not None
