# -*- coding: utf-8 -*-
"""Pure glucose metric functions for GlucoVision analytics engine.

No DB, no Redis, no src imports. All functions accept plain Python types
and return float | None. This makes every function directly unit-testable.

Clinical sources documented per function.
"""
import logging
import math
import statistics
from collections.abc import Callable
from datetime import datetime, timedelta

from src.config.constants import CGM_INTERVAL_MIN, GLUCOSE_TIGHT_HIGH

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helper
# ---------------------------------------------------------------------------


def _zone_pct(
    readings: list[float],
    predicate: Callable[[float], bool],
) -> float | None:
    if not readings:
        return None
    return (sum(1 for r in readings if predicate(r)) / len(readings)) * 100.0


# ---------------------------------------------------------------------------
# Zone percentage functions (ADA/ISPAD 2019 International Consensus)
# ---------------------------------------------------------------------------


def calculate_tir(readings: list[float]) -> float | None:
    """% time 70-180 mg/dL inclusive (in-range). Target > 70%."""
    return _zone_pct(readings, lambda bg: 70.0 <= bg <= 180.0)


def calculate_very_low_pct(readings: list[float]) -> float | None:
    """% time < 54 mg/dL (Level 2 hypo). Target < 1%."""
    return _zone_pct(readings, lambda bg: bg < 54.0)


def calculate_low_pct(readings: list[float]) -> float | None:
    """% time 54-69 mg/dL (Level 1 hypo). Target < 4% combined with very_low."""
    return _zone_pct(readings, lambda bg: 54.0 <= bg < 70.0)


def calculate_tbr(readings: list[float]) -> float | None:
    """% time below range (bg < 70, combines very_low + low). Target < 4%."""
    return _zone_pct(readings, lambda bg: bg < 70.0)


def calculate_high_pct(readings: list[float]) -> float | None:
    """% time 181-250 mg/dL (Level 1 hyper). Target < 25% combined with very_high."""
    return _zone_pct(readings, lambda bg: 180.0 < bg <= 250.0)


def calculate_very_high_pct(readings: list[float]) -> float | None:
    """% time > 250 mg/dL (Level 2 hyper). Target < 5%."""
    return _zone_pct(readings, lambda bg: bg > 250.0)


def calculate_tar(readings: list[float]) -> float | None:
    """% time above range (bg > 180, combines high + very_high). Target < 25%."""
    return _zone_pct(readings, lambda bg: bg > 180.0)


def calculate_time_in_tight_range(readings: list[float]) -> float | None:
    """% time 70-140 mg/dL (stricter than standard TIR)."""
    return _zone_pct(readings, lambda bg: 70.0 <= bg <= float(GLUCOSE_TIGHT_HIGH))


# ---------------------------------------------------------------------------
# Formula-based metrics
# ---------------------------------------------------------------------------


def calculate_gmi(mean_glucose: float) -> float:
    """Glucose Management Indicator. Bergenstal et al., Diabetes Care 2018.

    GMI(%) = 3.31 + 0.02392 * mean_glucose_mg_dL
    """
    return 3.31 + 0.02392 * mean_glucose


def calculate_ea1c(mean_glucose: float) -> float:
    """Estimated A1C via ADAG formula. Nathan et al., Diabetes Care 2008.

    eA1C(%) = (46.7 + mean_glucose) / 28.7
    """
    return (46.7 + mean_glucose) / 28.7


def calculate_cv(readings: list[float]) -> float | None:
    """Coefficient of Variation (%). Monnier et al.

    Returns None for < 2 readings or zero mean.
    """
    if len(readings) < 2:
        return None
    mean = statistics.mean(readings)
    if mean == 0.0:
        return None
    return (statistics.stdev(readings) / mean) * 100.0


def calculate_gri(zone_percents: dict[str, float]) -> float:
    """Glycemia Risk Index. Klonoff et al., J Diabetes Sci Technol 2022.

    GRI = 3.0*VL% + 2.4*L% + 1.6*VH% + 0.8*H%, clamped to [0, 100].
    Keys: very_low, low, very_high, high (all as 0-100 percentages).
    """
    gri = (
        3.0 * zone_percents.get("very_low", 0.0)
        + 2.4 * zone_percents.get("low", 0.0)
        + 1.6 * zone_percents.get("very_high", 0.0)
        + 0.8 * zone_percents.get("high", 0.0)
    )
    return min(100.0, gri)


def calculate_j_index(mean: float, sd: float) -> float:
    """J-Index. Wojcicki, Hormone and Metabolic Research 1995.

    J = 0.001 * (mean + sd)^2
    """
    return 0.001 * (mean + sd) ** 2


def calculate_sensor_usage(start: datetime, end: datetime, actual_count: int) -> float:
    """Sensor wear percentage, clamped to [0, 100]."""
    if start >= end:
        return 0.0
    total_min = (end - start).total_seconds() / 60.0
    expected = total_min / CGM_INTERVAL_MIN
    return min(100.0, (actual_count / expected) * 100.0)


# ---------------------------------------------------------------------------
# MAGE - Mean Amplitude of Glycemic Excursions (Service 1970)
# ---------------------------------------------------------------------------


def calculate_mage(readings: list[float]) -> float | None:
    """Mean amplitude of qualifying excursions (amplitude > 1 SD).

    Requires >= 10 readings for meaningful peak detection.
    Returns 0.0 if no qualifying excursions. Returns None for insufficient data.
    """
    if len(readings) < 10:
        return None
    sd = statistics.stdev(readings)
    if sd == 0.0:
        return 0.0
    turning_points: list[float] = []
    for i in range(1, len(readings) - 1):
        if readings[i] > readings[i - 1] and readings[i] > readings[i + 1]:
            turning_points.append(readings[i])
        elif readings[i] < readings[i - 1] and readings[i] < readings[i + 1]:
            turning_points.append(readings[i])
    excursions = [
        abs(turning_points[i] - turning_points[i - 1])
        for i in range(1, len(turning_points))
        if abs(turning_points[i] - turning_points[i - 1]) > sd
    ]
    return statistics.mean(excursions) if excursions else 0.0


# ---------------------------------------------------------------------------
# MODD - Mean of Daily Differences (Molnar 1972)
# ---------------------------------------------------------------------------


def calculate_modd(readings_by_day: list[list[float]]) -> float | None:
    """Mean absolute difference between same-position readings on consecutive days.

    readings_by_day: each inner list is one calendar day, aligned by index.
    Returns None for < 2 days or no valid differences.
    """
    if len(readings_by_day) < 2:
        return None
    diffs: list[float] = []
    for i in range(len(readings_by_day) - 1):
        day_a = readings_by_day[i]
        day_b = readings_by_day[i + 1]
        for j in range(min(len(day_a), len(day_b))):
            diffs.append(abs(day_a[j] - day_b[j]))
    return statistics.mean(diffs) if diffs else None


# ---------------------------------------------------------------------------
# CONGA-n - Continuous Overall Net Glycemic Action (McDonnell 2005)
# ---------------------------------------------------------------------------


def calculate_conga(
    readings: list[tuple[float, datetime]],
    n_hours: int,
) -> float | None:
    """SD of (BG(t) - BG(t - n_hours)) with 10-minute tolerance window.

    Returns None if fewer than 2 matched pairs found.
    """
    tolerance = timedelta(minutes=10)
    delta = timedelta(hours=n_hours)
    diffs: list[float] = []
    for bg_t, ts_t in readings:
        target_ts = ts_t - delta
        match = next(
            (bg for bg, ts in readings if abs(ts - target_ts) <= tolerance),
            None,
        )
        if match is not None:
            diffs.append(bg_t - match)
    if len(diffs) < 2:
        return None
    return statistics.stdev(diffs)


# ---------------------------------------------------------------------------
# LBGI / HBGI / ADRR - Kovatchev Risk Indices (Kovatchev 2006)
# Formula: 10 * f(bg)^2 where f(bg) = 1.509 * (ln(bg)^1.084 - 5.381)
# ---------------------------------------------------------------------------


def _bg_risk_value(bg: float) -> float:
    """Kovatchev symmetric risk transform. Zero crossing at ~112.5 mg/dL."""
    return 1.509 * (math.log(bg) ** 1.084 - 5.381)


def calculate_lbgi(readings: list[float]) -> float | None:
    """Low Blood Glucose Index. Kovatchev et al., Diabetes Care 2006.

    Filters bg <= 0 (log undefined). Returns None if no valid readings.
    """
    valid = [bg for bg in readings if bg > 0]
    if not valid:
        return None
    risks = [10.0 * min(0.0, _bg_risk_value(bg)) ** 2 for bg in valid]
    return statistics.mean(risks)


def calculate_hbgi(readings: list[float]) -> float | None:
    """High Blood Glucose Index. Kovatchev et al., Diabetes Care 2006.

    Filters bg <= 0 (log undefined). Returns None if no valid readings.
    """
    valid = [bg for bg in readings if bg > 0]
    if not valid:
        return None
    risks = [10.0 * max(0.0, _bg_risk_value(bg)) ** 2 for bg in valid]
    return statistics.mean(risks)


def calculate_adrr(readings_by_day: list[list[float]]) -> float | None:
    """Average Daily Risk Range. Kovatchev et al., Diabetes Care 2006.

    Returns None for < 2 days or all days with no valid readings.
    """
    if len(readings_by_day) < 2:
        return None
    daily_risks: list[float] = []
    for day in readings_by_day:
        valid = [bg for bg in day if bg > 0]
        if not valid:
            continue
        max_lr = max(10.0 * min(0.0, _bg_risk_value(bg)) ** 2 for bg in valid)
        max_hr = max(10.0 * max(0.0, _bg_risk_value(bg)) ** 2 for bg in valid)
        daily_risks.append(max_lr + max_hr)
    return statistics.mean(daily_risks) if daily_risks else None
