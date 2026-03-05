"""Ambulatory Glucose Profile (AGP) computation.

Groups CGM readings by 5-minute time-of-day slot across all days and
computes percentile curves (p10/p25/median/p75/p90).

Source: Bergenstal et al., Diabetes Technology & Therapeutics 2013.
"""

import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class AgpSlot:
    time_of_day_min: int   # 0, 5, 10, ..., 1435 (288 slots per day)
    p10: float
    p25: float
    median: float
    p75: float
    p90: float
    reading_count: int


def compute_agp(readings: list[tuple[float, datetime]]) -> list[AgpSlot]:
    """Group readings by 5-minute time-of-day slot and compute percentile curves.

    Applies a 3-slot rolling median smooth to the median line.
    """
    if not readings:
        return []

    buckets: dict[int, list[float]] = defaultdict(list)
    for bg, ts in readings:
        slot = (ts.hour * 60 + ts.minute) // 5 * 5
        buckets[slot].append(bg)

    slots: list[AgpSlot] = []
    for slot_min in sorted(buckets):
        values = np.array(buckets[slot_min])
        p10, p25, median, p75, p90 = np.percentile(values, [10, 25, 50, 75, 90])
        slots.append(AgpSlot(
            time_of_day_min=slot_min,
            p10=float(p10),
            p25=float(p25),
            median=float(median),
            p75=float(p75),
            p90=float(p90),
            reading_count=len(values),
        ))

    _smooth_median(slots)
    return slots


def _smooth_median(slots: list[AgpSlot]) -> None:
    """3-slot rolling median applied in-place. Skips slots with < 3 readings."""
    medians = [s.median for s in slots]
    for i in range(1, len(slots) - 1):
        if slots[i].reading_count >= 3:
            slots[i].median = float(np.median(medians[i - 1: i + 2]))
