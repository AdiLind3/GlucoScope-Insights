"""Tests for Ambulatory Glucose Profile (AGP) computation.

AGP groups readings by 5-minute time-of-day slot and computes
percentile curves (p10/p25/median/p75/p90) across all days.

Source: Bergenstal et al., Diabetes Technology & Therapeutics 2013.
"""

import pytest
from datetime import datetime, timezone

from src.services.agp import AgpSlot, compute_agp


def _ts(hour: int, minute: int, day: int = 1) -> datetime:
    """Create a UTC datetime for testing at a given time-of-day and day-of-month."""
    return datetime(2026, 3, day, hour, minute, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_agp_empty_readings_returns_empty_list():
    assert compute_agp([]) == []


def test_agp_single_reading_creates_one_slot():
    result = compute_agp([(120.0, _ts(8, 0))])
    assert len(result) == 1


def test_agp_returns_list_of_agp_slot():
    result = compute_agp([(120.0, _ts(8, 0))])
    assert isinstance(result[0], AgpSlot)


# ---------------------------------------------------------------------------
# Slot assignment
# ---------------------------------------------------------------------------


def test_agp_reading_assigned_to_correct_slot():
    result = compute_agp([(120.0, _ts(8, 0))])
    assert result[0].time_of_day_min == 480  # 8*60 = 480


def test_agp_reading_at_midnight_assigned_to_slot_zero():
    result = compute_agp([(90.0, _ts(0, 0))])
    assert result[0].time_of_day_min == 0


def test_agp_reading_at_23_55_assigned_to_slot_1435():
    result = compute_agp([(150.0, _ts(23, 55))])
    assert result[0].time_of_day_min == 1435  # 23*60+55 = 1435


def test_agp_readings_near_same_slot_grouped_together():
    # 08:00 and 08:02 are both in the 08:00 slot (5-min bins)
    readings = [(100.0, _ts(8, 0)), (120.0, _ts(8, 2))]
    result = compute_agp(readings)
    assert len(result) == 1


def test_agp_readings_in_different_slots_create_two_slots():
    readings = [(100.0, _ts(8, 0)), (120.0, _ts(8, 5))]
    result = compute_agp(readings)
    assert len(result) == 2


# ---------------------------------------------------------------------------
# Reading count
# ---------------------------------------------------------------------------


def test_agp_reading_count_is_correct():
    readings = [(100.0, _ts(8, 0, day=1)), (120.0, _ts(8, 0, day=2)), (110.0, _ts(8, 0, day=3))]
    result = compute_agp(readings)
    assert result[0].reading_count == 3


def test_agp_single_reading_per_slot_count_is_one():
    result = compute_agp([(120.0, _ts(10, 0))])
    assert result[0].reading_count == 1


# ---------------------------------------------------------------------------
# Percentile ordering
# ---------------------------------------------------------------------------


def test_agp_p10_below_or_equal_p25():
    readings = [(float(v), _ts(8, 0, day=i)) for i, v in enumerate(range(60, 200, 10), start=1)]
    result = compute_agp(readings)
    assert result[0].p10 <= result[0].p25


def test_agp_p25_below_or_equal_median():
    readings = [(float(v), _ts(8, 0, day=i)) for i, v in enumerate(range(60, 200, 10), start=1)]
    result = compute_agp(readings)
    assert result[0].p25 <= result[0].median


def test_agp_median_below_or_equal_p75():
    readings = [(float(v), _ts(8, 0, day=i)) for i, v in enumerate(range(60, 200, 10), start=1)]
    result = compute_agp(readings)
    assert result[0].median <= result[0].p75


def test_agp_p75_below_or_equal_p90():
    readings = [(float(v), _ts(8, 0, day=i)) for i, v in enumerate(range(60, 200, 10), start=1)]
    result = compute_agp(readings)
    assert result[0].p75 <= result[0].p90


# ---------------------------------------------------------------------------
# Single reading per slot: all percentiles equal
# ---------------------------------------------------------------------------


def test_agp_single_reading_per_slot_all_percentiles_equal():
    result = compute_agp([(120.0, _ts(8, 0))])
    slot = result[0]
    assert slot.p10 == slot.p25 == slot.median == slot.p75 == slot.p90 == 120.0


# ---------------------------------------------------------------------------
# Multiple slots ordering
# ---------------------------------------------------------------------------


def test_agp_slots_sorted_by_time_of_day():
    readings = [
        (100.0, _ts(10, 0)),
        (120.0, _ts(8, 0)),
        (130.0, _ts(9, 0)),
    ]
    result = compute_agp(readings)
    times = [s.time_of_day_min for s in result]
    assert times == sorted(times)


# ---------------------------------------------------------------------------
# Median smoothing
# ---------------------------------------------------------------------------


def test_agp_smoothing_does_not_change_extremes_for_monotone_signal():
    """Smoothed median of [100, 110, 120] at mid-slot should remain 110."""
    readings = []
    for day in range(1, 6):
        readings.append((100.0, _ts(8, 0, day=day)))
        readings.append((110.0, _ts(8, 5, day=day)))
        readings.append((120.0, _ts(8, 10, day=day)))
    result = compute_agp(readings)
    slot_times = {s.time_of_day_min: s for s in result}
    # Middle slot (8:05 = 485 min) median should remain 110 after smoothing
    assert slot_times[485].median == pytest.approx(110.0, abs=1.0)


def test_agp_slot_with_less_than_3_readings_median_not_smoothed():
    """A slot with 2 readings: smoothing is skipped (reading_count < 3 guard)."""
    readings = [
        (50.0, _ts(8, 0, day=1)),
        (200.0, _ts(8, 0, day=2)),
    ]
    result = compute_agp(readings)
    # median of [50, 200] = 125 (numpy percentile 50 on 2 values)
    assert result[0].median == pytest.approx(125.0, abs=1.0)
