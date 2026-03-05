"""Tests for IOB/COB calculation models.

IOB: OpenAPS oref0 exponential model (Walsh/Driscoll pharmacokinetics).
COB: Triangular absorption model (fast/medium/slow carb types).
"""

import pytest
from datetime import datetime, timedelta, timezone

from src.services.iob_cob import (
    _oref0_iob_fraction,
    _cob_fraction_absorbed,
    calculate_iob,
    calculate_iob_curve,
    calculate_cob,
)


# ---------------------------------------------------------------------------
# _oref0_iob_fraction unit tests
# ---------------------------------------------------------------------------


def test_oref0_fraction_at_zero_is_one():
    assert _oref0_iob_fraction(0.0, 75.0, 300.0) == 1.0


def test_oref0_fraction_at_dia_is_zero():
    assert _oref0_iob_fraction(300.0, 75.0, 300.0) == 0.0


def test_oref0_fraction_past_dia_is_zero():
    assert _oref0_iob_fraction(400.0, 75.0, 300.0) == 0.0


def test_oref0_fraction_negative_t_is_one():
    assert _oref0_iob_fraction(-10.0, 75.0, 300.0) == 1.0


def test_oref0_fraction_midpoint_between_zero_and_one():
    frac = _oref0_iob_fraction(150.0, 75.0, 300.0)
    assert 0.0 < frac < 1.0


def test_oref0_fraction_decreases_over_time():
    frac_60 = _oref0_iob_fraction(60.0, 75.0, 300.0)
    frac_120 = _oref0_iob_fraction(120.0, 75.0, 300.0)
    assert frac_60 > frac_120


# ---------------------------------------------------------------------------
# calculate_iob tests
# ---------------------------------------------------------------------------


def test_iob_no_boluses_returns_zero():
    assert calculate_iob([], datetime.now(timezone.utc)) == 0.0


def test_iob_bolus_just_given_approx_full_dose():
    now = datetime.now(timezone.utc)
    result = calculate_iob([(now, 5.0)], now)
    assert result == pytest.approx(5.0, rel=0.05)


def test_iob_after_dia_is_zero():
    past = datetime.now(timezone.utc) - timedelta(minutes=301)
    assert calculate_iob([(past, 5.0)], datetime.now(timezone.utc)) == 0.0


def test_iob_decreases_over_time():
    base = datetime.now(timezone.utc)
    bolus = [(base - timedelta(minutes=60), 5.0)]
    iob_60 = calculate_iob(bolus, base)
    iob_65 = calculate_iob(bolus, base + timedelta(minutes=5))
    assert iob_60 > iob_65


def test_iob_never_negative():
    far_past = datetime.now(timezone.utc) - timedelta(minutes=500)
    assert calculate_iob([(far_past, 10.0)], datetime.now(timezone.utc)) >= 0.0


def test_iob_multiple_boluses_sums_correctly():
    now = datetime.now(timezone.utc)
    single = calculate_iob([(now, 5.0)], now)
    double = calculate_iob([(now, 5.0), (now, 5.0)], now)
    assert double == pytest.approx(single * 2, rel=0.01)


def test_iob_ultra_insulin_decays_faster_than_rapid():
    base = datetime.now(timezone.utc)
    bolus = [(base - timedelta(minutes=200), 5.0)]
    iob_rapid = calculate_iob(bolus, base, insulin_type="rapid")
    iob_ultra = calculate_iob(bolus, base, insulin_type="ultra")
    assert iob_ultra < iob_rapid


def test_iob_unknown_type_falls_back_to_rapid():
    now = datetime.now(timezone.utc)
    result_rapid = calculate_iob([(now, 5.0)], now, insulin_type="rapid")
    result_unknown = calculate_iob([(now, 5.0)], now, insulin_type="unknown_type")
    assert result_unknown == pytest.approx(result_rapid, rel=0.001)


def test_iob_bolus_before_now_included():
    now = datetime.now(timezone.utc)
    past = now - timedelta(minutes=30)
    result = calculate_iob([(past, 3.0)], now)
    assert result > 0.0


def test_iob_bolus_after_now_excluded():
    now = datetime.now(timezone.utc)
    future = now + timedelta(minutes=10)
    result = calculate_iob([(future, 3.0)], now)
    assert result == 0.0


# ---------------------------------------------------------------------------
# calculate_iob_curve tests
# ---------------------------------------------------------------------------


def test_iob_curve_returns_list_of_tuples():
    now = datetime.now(timezone.utc)
    curve = calculate_iob_curve([(now, 5.0)], now, now + timedelta(minutes=10))
    assert isinstance(curve, list)
    assert isinstance(curve[0], tuple)


def test_iob_curve_first_point_is_start_time():
    now = datetime.now(timezone.utc)
    curve = calculate_iob_curve([(now, 5.0)], now, now + timedelta(minutes=10))
    assert curve[0][0] == now


def test_iob_curve_decreasing_over_time():
    now = datetime.now(timezone.utc)
    start = now - timedelta(minutes=60)
    end = now
    curve = calculate_iob_curve([(start, 5.0)], start, end, step_min=5)
    values = [v for _, v in curve]
    assert values[0] >= values[-1]


def test_iob_curve_step_controls_point_count():
    now = datetime.now(timezone.utc)
    curve = calculate_iob_curve(
        [(now, 5.0)], now, now + timedelta(minutes=20), step_min=5
    )
    assert len(curve) == 5  # 0, 5, 10, 15, 20 minutes


# ---------------------------------------------------------------------------
# _cob_fraction_absorbed unit tests
# ---------------------------------------------------------------------------


def test_cob_fraction_at_zero_returns_zero():
    assert _cob_fraction_absorbed(0.0, 45, 180) == 0.0


def test_cob_fraction_at_total_returns_one():
    assert _cob_fraction_absorbed(180.0, 45, 180) == 1.0


def test_cob_fraction_at_peak_is_half():
    assert _cob_fraction_absorbed(45.0, 45, 180) == pytest.approx(0.5)


def test_cob_fraction_past_total_returns_one():
    assert _cob_fraction_absorbed(300.0, 45, 180) == 1.0


def test_cob_fraction_negative_t_returns_zero():
    assert _cob_fraction_absorbed(-5.0, 45, 180) == 0.0


def test_cob_fraction_midpoint_between_zero_and_one():
    frac = _cob_fraction_absorbed(90.0, 45, 180)
    assert 0.0 < frac < 1.0


def test_cob_fraction_rises_monotonically():
    frac_30 = _cob_fraction_absorbed(30.0, 45, 180)
    frac_90 = _cob_fraction_absorbed(90.0, 45, 180)
    frac_150 = _cob_fraction_absorbed(150.0, 45, 180)
    assert frac_30 < frac_90 < frac_150


# ---------------------------------------------------------------------------
# calculate_cob tests
# ---------------------------------------------------------------------------


def test_cob_no_meals_returns_zero():
    assert calculate_cob([], datetime.now(timezone.utc)) == 0.0


def test_cob_meal_just_eaten_approx_full():
    now = datetime.now(timezone.utc)
    result = calculate_cob([(now, 45.0, "medium")], now)
    assert result == pytest.approx(45.0, rel=0.05)


def test_cob_meal_past_absorption_is_zero():
    old = datetime.now(timezone.utc) - timedelta(minutes=181)
    assert calculate_cob([(old, 45.0, "medium")], datetime.now(timezone.utc)) == pytest.approx(0.0, abs=0.1)


def test_cob_never_negative():
    old = datetime.now(timezone.utc) - timedelta(minutes=300)
    assert calculate_cob([(old, 45.0, "slow")], datetime.now(timezone.utc)) >= 0.0


def test_cob_fast_absorbs_before_medium():
    now = datetime.now(timezone.utc)
    eaten = now - timedelta(minutes=60)
    cob_fast = calculate_cob([(eaten, 30.0, "fast")], now)
    cob_medium = calculate_cob([(eaten, 30.0, "medium")], now)
    assert cob_fast < cob_medium


def test_cob_medium_absorbs_before_slow():
    now = datetime.now(timezone.utc)
    eaten = now - timedelta(minutes=120)
    cob_medium = calculate_cob([(eaten, 30.0, "medium")], now)
    cob_slow = calculate_cob([(eaten, 30.0, "slow")], now)
    assert cob_medium < cob_slow


def test_cob_unknown_type_defaults_to_medium():
    now = datetime.now(timezone.utc)
    eaten = now - timedelta(minutes=60)
    cob_medium = calculate_cob([(eaten, 30.0, "medium")], now)
    cob_unknown = calculate_cob([(eaten, 30.0, "mystery_carb")], now)
    assert cob_unknown == pytest.approx(cob_medium, rel=0.001)


def test_cob_multiple_meals_sums_correctly():
    now = datetime.now(timezone.utc)
    single = calculate_cob([(now, 30.0, "medium")], now)
    double = calculate_cob([(now, 30.0, "medium"), (now, 30.0, "medium")], now)
    assert double == pytest.approx(single * 2, rel=0.01)


def test_cob_slow_fully_absorbed_after_300_min():
    old = datetime.now(timezone.utc) - timedelta(minutes=301)
    assert calculate_cob([(old, 60.0, "slow")], datetime.now(timezone.utc)) == pytest.approx(0.0, abs=0.1)


def test_cob_fast_fully_absorbed_after_90_min():
    old = datetime.now(timezone.utc) - timedelta(minutes=91)
    assert calculate_cob([(old, 20.0, "fast")], datetime.now(timezone.utc)) == pytest.approx(0.0, abs=0.1)
