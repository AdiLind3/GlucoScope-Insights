"""Insulin-on-Board (IOB) and Carbs-on-Board (COB) calculation models.

IOB architecture (matching AndroidAPS/oref0 design):
  - calculate_iob: bolus IOB only — always >= 0 (positive boluses only)
  - calculate_basal_iob: net basal deviation IOB — can be negative when
    temp basal was set below the scheduled rate (e.g., zero-temp/LGS)
  - calculate_net_iob: bolus + basal = total IOB shown on dashboard (can be negative)

IOB model: OpenAPS oref0 exponential model.
Source: oref0/lib/iob/calculate.js (Walsh/Driscoll pharmacokinetics).

COB: Triangular absorption model with fast/medium/slow carb types.
"""

import logging
import math
from datetime import datetime, timedelta

from src.config.constants import (
    COB_FAST_PEAK_MIN,
    COB_FAST_TOTAL_MIN,
    COB_MEDIUM_PEAK_MIN,
    COB_MEDIUM_TOTAL_MIN,
    COB_SLOW_PEAK_MIN,
    COB_SLOW_TOTAL_MIN,
    IOB_RAPID_DIA_MIN,
    IOB_RAPID_PEAK_MIN,
    IOB_ULTRA_DIA_MIN,
    IOB_ULTRA_PEAK_MIN,
)

logger = logging.getLogger(__name__)

_INSULIN_PARAMS: dict[str, tuple[int, int]] = {
    "rapid": (IOB_RAPID_PEAK_MIN, IOB_RAPID_DIA_MIN),
    "ultra": (IOB_ULTRA_PEAK_MIN, IOB_ULTRA_DIA_MIN),
}

_CARB_PARAMS: dict[str, tuple[int, int]] = {
    "fast": (COB_FAST_PEAK_MIN, COB_FAST_TOTAL_MIN),
    "medium": (COB_MEDIUM_PEAK_MIN, COB_MEDIUM_TOTAL_MIN),
    "slow": (COB_SLOW_PEAK_MIN, COB_SLOW_TOTAL_MIN),
}


def _oref0_iob_fraction(t: float, tp: float, td: float) -> float:
    """Fraction of a bolus still active at t minutes.

    Direct port of oref0/lib/iob/calculate.js exponential model.
    """
    if t <= 0.0:
        return 1.0
    if t >= td:
        return 0.0
    tau = tp * (1.0 - tp / td) / (1.0 - 2.0 * tp / td)
    a = 2.0 * tau / td
    S = 1.0 / (1.0 - a + (1.0 + a) * math.exp(-td / tau))
    iob = 1.0 - S * (1.0 - a) * (
        (t**2 / (tau * td * (1.0 - a)) - t / tau - 1.0) * math.exp(-t / tau) + 1.0
    )
    return max(0.0, iob)


def calculate_iob(
    boluses: list[tuple[datetime, float]],
    now: datetime,
    insulin_type: str = "rapid",
) -> float:
    """Bolus IOB: active insulin from boluses only.

    Always >= 0 because bolus units are always positive.
    Does NOT include basal deviations — use calculate_net_iob for the full picture.
    """
    tp, td = _INSULIN_PARAMS.get(insulin_type, _INSULIN_PARAMS["rapid"])
    total = 0.0
    for delivered_at, units in boluses:
        t_min = (now - delivered_at).total_seconds() / 60.0
        if 0.0 <= t_min < td:
            total += units * _oref0_iob_fraction(t_min, float(tp), float(td))
    return total


def calculate_basal_iob(
    basal_segments: list[tuple[datetime, datetime, float]],
    now: datetime,
    insulin_type: str = "rapid",
) -> float:
    """Net basal deviation IOB — can be negative.

    basal_segments: list of (start, end, delta_u_hr) where
        delta_u_hr = actual_rate - scheduled_rate.
    Negative delta means a temp basal below scheduled (LGS/zero-temp).
    Each segment is modeled as a series of micro-boluses (1-min intervals).
    """
    tp, td = _INSULIN_PARAMS.get(insulin_type, _INSULIN_PARAMS["rapid"])
    tp_f, td_f = float(tp), float(td)
    total = 0.0
    for seg_start, seg_end, delta_u_hr in basal_segments:
        delta_u_per_min = delta_u_hr / 60.0
        if delta_u_per_min == 0.0:
            continue
        current = seg_start
        while current < seg_end:
            t_min = (now - current).total_seconds() / 60.0
            if 0.0 <= t_min < td_f:
                total += delta_u_per_min * _oref0_iob_fraction(t_min, tp_f, td_f)
            current += timedelta(minutes=1)
    return total


def calculate_net_iob(
    boluses: list[tuple[datetime, float]],
    basal_segments: list[tuple[datetime, datetime, float]],
    now: datetime,
    insulin_type: str = "rapid",
) -> float:
    """Total net IOB shown on the dashboard — can be negative.

    Combines bolus IOB and basal deviation IOB.
    A zero-temp or reduced temp basal decreases net IOB below bolus IOB.
    """
    return (
        calculate_iob(boluses, now, insulin_type)
        + calculate_basal_iob(basal_segments, now, insulin_type)
    )


def calculate_iob_curve(
    boluses: list[tuple[datetime, float]],
    start: datetime,
    end: datetime,
    step_min: int = 5,
    insulin_type: str = "rapid",
) -> list[tuple[datetime, float]]:
    """(timestamp, iob_units) points at step_min intervals for dashboard curve."""
    result = []
    current = start
    while current <= end:
        result.append((current, calculate_iob(boluses, current, insulin_type)))
        current += timedelta(minutes=step_min)
    return result


def _cob_fraction_absorbed(t_min: float, peak_min: int, total_min: int) -> float:
    """Triangular model: linear rise 0->50% to peak, linear fall 50%->100% to total."""
    if t_min <= 0.0:
        return 0.0
    if t_min >= total_min:
        return 1.0
    if t_min <= peak_min:
        return (t_min / peak_min) * 0.5
    return 0.5 + ((t_min - peak_min) / (total_min - peak_min)) * 0.5


def calculate_cob(
    meals: list[tuple[datetime, float, str]],
    now: datetime,
) -> float:
    """Active carbs remaining in grams at time 'now'. Always >= 0.

    meals: list of (eaten_at, carbs_g, carb_type). Unknown carb_type defaults to 'medium'.
    """
    total = 0.0
    for eaten_at, carbs_g, carb_type in meals:
        t_min = (now - eaten_at).total_seconds() / 60.0
        peak, total_min = _CARB_PARAMS.get(carb_type, _CARB_PARAMS["medium"])
        absorbed = _cob_fraction_absorbed(t_min, peak, total_min)
        total += carbs_g * (1.0 - absorbed)
    return max(0.0, total)
