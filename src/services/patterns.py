# -*- coding: utf-8 -*-
"""Pattern detection functions for GlucoVision analytics.

Detects clinically significant glucose patterns from CGM and treatment data.
Each function returns a PatternResult with detection status and supporting evidence.
"""
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

logger = logging.getLogger(__name__)


@dataclass
class PatternResult:
    pattern_type: str
    detected: bool
    confidence: float       # 0.0 to 1.0
    evidence: dict          # supporting data for UI display
    severity: str           # "low" | "medium" | "high"


def _severity_from_confidence(confidence: float) -> str:
    if confidence >= 0.7:
        return "high"
    if confidence >= 0.3:
        return "medium"
    return "low"


# ---------------------------------------------------------------------------
# Dawn Phenomenon
# ---------------------------------------------------------------------------


def detect_dawn_phenomenon(
    readings: list[tuple[float, datetime]],
    boluses: list[tuple[datetime, float]],  # (timestamp, carbs_g)
) -> PatternResult:
    """BG rise >= 30 mg/dL in 04:00-08:00, no meal bolus in 03:00-09:00.

    Requires >= 3 analyzable days. confidence = qualifying_days / total_analyzable_days.
    """
    by_day: dict[date, list[tuple[float, datetime]]] = defaultdict(list)
    for bg, ts in readings:
        by_day[ts.date()].append((bg, ts))

    boluses_by_day: dict[date, list[datetime]] = defaultdict(list)
    for ts, carbs_g in boluses:
        if carbs_g > 0:
            boluses_by_day[ts.date()].append(ts)

    analyzable = 0
    qualifying = 0

    for day, day_readings in by_day.items():
        dawn_bgs = [
            bg for bg, ts in day_readings
            if 4 <= ts.hour < 8 or (ts.hour == 8 and ts.minute == 0)
        ]
        if not dawn_bgs:
            continue

        has_carb_bolus = any(
            3 <= ts.hour < 9
            for ts in boluses_by_day.get(day, [])
        )
        if has_carb_bolus:
            continue

        analyzable += 1
        if max(dawn_bgs) - min(dawn_bgs) >= 30.0:
            qualifying += 1

    if analyzable < 3:
        return PatternResult(
            pattern_type="dawn_phenomenon",
            detected=False,
            confidence=0.0,
            evidence={"analyzable_days": analyzable, "qualifying_days": qualifying},
            severity="low",
        )

    confidence = qualifying / analyzable
    return PatternResult(
        pattern_type="dawn_phenomenon",
        detected=confidence > 0.5,
        confidence=confidence,
        evidence={"analyzable_days": analyzable, "qualifying_days": qualifying},
        severity=_severity_from_confidence(confidence),
    )


# ---------------------------------------------------------------------------
# Post-Meal Spikes
# ---------------------------------------------------------------------------


def detect_post_meal_spikes(
    readings: list[tuple[float, datetime]],
    meal_boluses: list[tuple[datetime, float, float]],  # (timestamp, carbs_g, pre_meal_bg)
) -> PatternResult:
    """spike = peak_bg > 180 AND rise > 50 within 2h of meal.

    frequency = spiking_meals / total_meals.
    """
    if not meal_boluses:
        return PatternResult(
            pattern_type="post_meal_spike",
            detected=False,
            confidence=0.0,
            evidence={"total_meals": 0, "spiking_meals": 0},
            severity="low",
        )

    spiking = 0
    for meal_ts, _carbs, pre_meal_bg in meal_boluses:
        window_end = meal_ts + timedelta(hours=2)
        post_bgs = [bg for bg, ts in readings if meal_ts <= ts <= window_end]
        if not post_bgs:
            continue
        peak = max(post_bgs)
        if peak > 180.0 and (peak - pre_meal_bg) > 50.0:
            spiking += 1

    total = len(meal_boluses)
    confidence = spiking / total if total > 0 else 0.0
    return PatternResult(
        pattern_type="post_meal_spike",
        detected=spiking > 0,
        confidence=confidence,
        evidence={"total_meals": total, "spiking_meals": spiking},
        severity=_severity_from_confidence(confidence),
    )


# ---------------------------------------------------------------------------
# Nocturnal Hypoglycemia
# ---------------------------------------------------------------------------


def detect_nocturnal_hypo(
    readings: list[tuple[float, datetime]],
    window_days: int = 14,
) -> PatternResult:
    """Any reading < 70 between 00:00-06:00.

    detected = qualifying_nights >= 2.
    """
    qualifying_nights: set[date] = set()
    for bg, ts in readings:
        if ts.hour < 6 and bg < 70.0:
            qualifying_nights.add(ts.date())

    night_count = len(qualifying_nights)
    detected = night_count >= 2
    confidence = min(1.0, night_count / max(1, window_days))

    return PatternResult(
        pattern_type="nocturnal_hypo",
        detected=detected,
        confidence=confidence,
        evidence={
            "qualifying_nights": night_count,
            "nights": sorted(str(d) for d in qualifying_nights),
        },
        severity="high" if night_count >= 4 else "medium" if detected else "low",
    )


# ---------------------------------------------------------------------------
# Site Degradation
# ---------------------------------------------------------------------------


def detect_site_degradation(
    readings: list[tuple[float, datetime]],
    site_change_times: list[datetime],
) -> PatternResult:
    """mean_bg_day3 - mean_bg_day1 > 20 per infusion set period.

    detected = degradation_instances >= 2.
    When site_change_times is empty, returns detected=False noting data gap.
    """
    if not site_change_times:
        return PatternResult(
            pattern_type="site_degradation",
            detected=False,
            confidence=0.0,
            evidence={"note": "no site change data available"},
            severity="low",
        )

    degradation_count = 0
    for i, change_time in enumerate(site_change_times):
        next_change = site_change_times[i + 1] if i + 1 < len(site_change_times) else None
        day1_end = change_time + timedelta(hours=24)
        day3_start = change_time + timedelta(hours=48)
        day3_end = change_time + timedelta(hours=72)

        if next_change and next_change < day3_end:
            continue

        day1_bgs = [bg for bg, ts in readings if change_time <= ts < day1_end]
        day3_bgs = [bg for bg, ts in readings if day3_start <= ts < day3_end]

        if not day1_bgs or not day3_bgs:
            continue

        mean_day1 = sum(day1_bgs) / len(day1_bgs)
        mean_day3 = sum(day3_bgs) / len(day3_bgs)
        if mean_day3 - mean_day1 > 20.0:
            degradation_count += 1

    detected = degradation_count >= 2
    confidence = min(1.0, degradation_count / max(1, len(site_change_times)))
    return PatternResult(
        pattern_type="site_degradation",
        detected=detected,
        confidence=confidence,
        evidence={"degradation_instances": degradation_count},
        severity=_severity_from_confidence(confidence),
    )


# ---------------------------------------------------------------------------
# Unannounced Meals
# ---------------------------------------------------------------------------


def detect_unannounced_meals(
    readings: list[tuple[float, datetime]],
    boluses_with_carbs: list[tuple[datetime, float]],  # (timestamp, carbs_g)
    isf: float,
    ic_ratio: float,
) -> PatternResult:
    """Rate of change > 2.0 mg/dL/min for >= 3 consecutive 5-min intervals,
    with no carb bolus within 30 min of rise start.

    Estimated missing carbs: (peak - baseline) / isf * ic_ratio.
    """
    if len(readings) < 4:
        return PatternResult(
            pattern_type="unannounced_meal",
            detected=False,
            confidence=0.0,
            evidence={"events": []},
            severity="low",
        )

    sorted_reads = sorted(readings, key=lambda r: r[1])
    events: list[dict] = []
    i = 0

    while i <= len(sorted_reads) - 4:
        consecutive = True
        for j in range(3):
            bg_curr, ts_curr = sorted_reads[i + j]
            bg_next, ts_next = sorted_reads[i + j + 1]
            dt_min = (ts_next - ts_curr).total_seconds() / 60.0
            if dt_min <= 0 or (bg_next - bg_curr) / dt_min <= 2.0:
                consecutive = False
                break

        if consecutive:
            rise_start_ts = sorted_reads[i][1]
            has_bolus = any(
                abs((bts - rise_start_ts).total_seconds()) <= 30 * 60
                for bts, _ in boluses_with_carbs
            )
            if not has_bolus:
                bg_start = sorted_reads[i][0]
                bg_end = sorted_reads[i + 3][0]
                est_carbs = (bg_end - bg_start) / isf * ic_ratio if isf > 0 else 0.0
                events.append({
                    "rise_start": rise_start_ts.isoformat(),
                    "estimated_carbs_g": round(est_carbs, 1),
                })
            i += 3
        else:
            i += 1

    detected = len(events) > 0
    confidence = min(1.0, len(events) / 5.0)
    return PatternResult(
        pattern_type="unannounced_meal",
        detected=detected,
        confidence=confidence,
        evidence={"events": events, "event_count": len(events)},
        severity="high" if len(events) >= 3 else "medium" if detected else "low",
    )
