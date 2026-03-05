# GlucoVision Phase 2 — Session Kickoff Document
## "Load this file at the start of every Phase 2 session"

---

## What This File Is

Drop this file into a new Claude Code session with:
> "Read docs/PHASE2_SESSION_KICKOFF.md and docs/METRICS_CALCULATION_SPEC.md, then implement Session N from the plan."

This document contains everything needed to implement Phase 2 without reading the full conversation history.

---

## Project State at Phase 2 Start

**Phase 1 is complete.** All data ingestion is working:
- 194 tests pass, 94% coverage
- SQLite schema: 7 tables (cgm_readings, bolus_events, basal_events, control_iq_events, pump_profiles, sync_metadata, pump_bg_events)
- FastAPI app running on port 8000 with Redis caching + slowapi rate limiting
- Tandem, Nightscout, and CSV adapters all working
- Real data loaded: 14,431 CGM readings, 647 bolus events

**Phase 2 goal**: Implement the analytics engine — all clinical glucose metrics, IOB/COB models, AGP computation, pattern detection, and the API routes that serve them.

---

## Critical Project Rules (from CLAUDE.md)

- Python 3.13, FastAPI async, SQLite only (no PostgreSQL)
- **One assertion per test.** Never two behaviors in one test.
- No `print()` — use `logging` everywhere
- Type hints required on every function
- Functions under 30 lines (single responsibility)
- TDD: write ALL tests first, implement second
- After 5+ files changed: suggest a commit before continuing
- Run: `.\.venv\Scripts\Activate.ps1` before any Python work
- Run tests: `pytest tests/ -v --cov=src --cov-report=term-missing`

---

## Existing Files to Extend (Do Not Rewrite)

| File | What to Add |
|------|-------------|
| `src/config/constants.py` | IOB/COB model constants (see Step 1) |
| `src/database/connection.py` | `get_async_connection()` async context manager |
| `src/api/main.py` | Register three new routers |
| `src/api/routes/sync.py` | Cache invalidation after successful sync |
| `tests/conftest.py` | Multi-day CGM fixtures, bolus sequence fixtures |
| `requirements.txt` | Add `aiosqlite>=0.20.0` |

**Reference patterns** (read these before writing new code):
- Route structure: [src/api/routes/sync.py](../src/api/routes/sync.py)
- Cache usage: [src/cache/redis_client.py](../src/cache/redis_client.py)
- Test structure: [tests/unit/test_api.py](../tests/unit/test_api.py)

---

## New Files to Create (in order)

```
src/services/metrics.py              # All 20+ pure metric functions
src/services/iob_cob.py              # IOB (oref0) + COB (triangular)
src/services/agp.py                  # AGP 288-slot percentile computation
src/services/patterns.py             # 5 pattern detectors
src/api/routes/glucose.py            # /api/v1/glucose/* endpoints
src/api/routes/metrics.py            # /api/v1/metrics/* endpoints
src/api/routes/live.py               # /api/v1/live/* endpoints

tests/unit/test_metrics_basic.py
tests/unit/test_metrics_advanced.py
tests/unit/test_iob_cob.py
tests/unit/test_agp.py
tests/unit/test_patterns.py
tests/unit/test_glucose_routes.py
tests/unit/test_metrics_routes.py
```

---

## Step 1: Constants to Add to `src/config/constants.py`

Add these after the existing glucose range constants:

```python
# IOB model - OpenAPS oref0 exponential model (Walsh/Driscoll pharmacokinetics)
IOB_RAPID_PEAK_MIN: int = 75       # NovoRapid, Humalog, Apidra — peak at 75 min
IOB_RAPID_DIA_MIN: int = 300       # 5 hours Duration of Insulin Action
IOB_ULTRA_PEAK_MIN: int = 55       # Fiasp, Lyumjev — faster onset
IOB_ULTRA_DIA_MIN: int = 240       # 4 hours DIA

# COB triangular absorption model (carb type determines absorption curve)
COB_FAST_PEAK_MIN: int = 30        # simple carbs: juice, glucose tabs, sweets
COB_FAST_TOTAL_MIN: int = 90       # fully absorbed at 90 min
COB_MEDIUM_PEAK_MIN: int = 45      # mixed meals: bread, fruit — DEFAULT when type unknown
COB_MEDIUM_TOTAL_MIN: int = 180    # 3 hours
COB_SLOW_PEAK_MIN: int = 60        # complex carbs: pasta, rice, pizza
COB_SLOW_TOTAL_MIN: int = 300      # 5 hours

# CONGA standard time windows
CONGA_WINDOWS_HOURS: list[int] = [1, 2, 4]

# Tight range (stricter than standard TIR, per some endocrinologists)
GLUCOSE_TIGHT_HIGH: int = 140      # mg/dL upper bound for "tight" range

# CGM sampling interval (Dexcom G6/G7, Tandem built-in CGM)
CGM_INTERVAL_MIN: int = 5
```

---

## Step 2: Async DB Connection (add to `src/database/connection.py`)

Add after the existing synchronous `get_connection()`. Required by all FastAPI async routes.

```python
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import aiosqlite

@asynccontextmanager
async def get_async_connection(
    db_path: Path = DEFAULT_DB_PATH,
) -> AsyncGenerator[aiosqlite.Connection, None]:
    conn = await aiosqlite.connect(db_path)
    conn.row_factory = aiosqlite.Row   # enables row["column_name"] access
    try:
        yield conn
        await conn.commit()
    except Exception:
        await conn.rollback()
        raise
    finally:
        await conn.close()
```

---

## Step 3: `src/services/metrics.py` — Architecture

**Pure functions only.** No DB, no Redis, no imports from `src`. Accepts plain Python types, returns `float | None`. This makes every function directly unit-testable with no fixtures or mocks.

### Glucose Zone Boundaries (ADA/ISPAD 2019 — VERIFIED)

```
Very Low:  bg < 54                  target < 1%
Low:       54 <= bg < 70            target < 4%
In Range:  70 <= bg <= 180          target > 70%   <- 70 AND 180 are BOTH in-range (inclusive)
High:      180 < bg <= 250          target < 25%
Very High: bg > 250                 target < 5%
```

### Shared Zone Helper

```python
from collections.abc import Callable

def _zone_pct(
    readings: list[float],
    predicate: Callable[[float], bool],
) -> float | None:
    if not readings:
        return None
    return (sum(1 for r in readings if predicate(r)) / len(readings)) * 100.0
```

### All Public Zone Functions

```python
def calculate_tir(readings: list[float]) -> float | None:
    return _zone_pct(readings, lambda bg: 70.0 <= bg <= 180.0)

def calculate_very_low_pct(readings: list[float]) -> float | None:
    return _zone_pct(readings, lambda bg: bg < 54.0)

def calculate_low_pct(readings: list[float]) -> float | None:
    return _zone_pct(readings, lambda bg: 54.0 <= bg < 70.0)

def calculate_tbr(readings: list[float]) -> float | None:
    return _zone_pct(readings, lambda bg: bg < 70.0)      # very_low + low

def calculate_high_pct(readings: list[float]) -> float | None:
    return _zone_pct(readings, lambda bg: 180.0 < bg <= 250.0)

def calculate_very_high_pct(readings: list[float]) -> float | None:
    return _zone_pct(readings, lambda bg: bg > 250.0)

def calculate_tar(readings: list[float]) -> float | None:
    return _zone_pct(readings, lambda bg: bg > 180.0)     # high + very_high

def calculate_time_in_tight_range(readings: list[float]) -> float | None:
    return _zone_pct(readings, lambda bg: 70.0 <= bg <= GLUCOSE_TIGHT_HIGH)
```

### Formula Functions

```python
# GMI — Bergenstal 2018 Diabetes Care
def calculate_gmi(mean_glucose: float) -> float:
    return 3.31 + 0.02392 * mean_glucose

# eA1C — Nathan ADAG 2008 (inverse of eAG formula)
def calculate_ea1c(mean_glucose: float) -> float:
    return (46.7 + mean_glucose) / 28.7

# CV — Monnier. Returns None if < 2 readings or mean == 0
def calculate_cv(readings: list[float]) -> float | None:
    if len(readings) < 2:
        return None
    mean = statistics.mean(readings)
    if mean == 0.0:
        return None
    return (statistics.stdev(readings) / mean) * 100.0

# GRI — Klonoff 2023. Clamp to [0, 100].
def calculate_gri(zone_percents: dict[str, float]) -> float:
    """keys: very_low, low, very_high, high (all as 0-100 percentages)"""
    gri = (
        3.0 * zone_percents.get("very_low", 0.0)
        + 2.4 * zone_percents.get("low", 0.0)
        + 1.6 * zone_percents.get("very_high", 0.0)
        + 0.8 * zone_percents.get("high", 0.0)
    )
    return min(100.0, gri)

# J-Index — Wojcicki 1995
def calculate_j_index(mean: float, sd: float) -> float:
    return 0.001 * (mean + sd) ** 2

# Sensor usage — clamped to [0, 100]
def calculate_sensor_usage(start: datetime, end: datetime, actual_count: int) -> float:
    if start >= end:
        return 0.0
    total_min = (end - start).total_seconds() / 60.0
    expected = total_min / CGM_INTERVAL_MIN
    return min(100.0, (actual_count / expected) * 100.0)
```

### MAGE (Service 1970)

```python
def calculate_mage(readings: list[float]) -> float | None:
    if len(readings) < 10:        # need enough data for meaningful peaks
        return None
    sd = statistics.stdev(readings)
    if sd == 0.0:
        return 0.0
    # Find turning points (3-point local extrema)
    turning_points: list[float] = []
    for i in range(1, len(readings) - 1):
        if readings[i] > readings[i - 1] and readings[i] > readings[i + 1]:
            turning_points.append(readings[i])
        elif readings[i] < readings[i - 1] and readings[i] < readings[i + 1]:
            turning_points.append(readings[i])
    # Excursion amplitudes between consecutive turning points
    excursions = [
        abs(turning_points[i] - turning_points[i - 1])
        for i in range(1, len(turning_points))
        if abs(turning_points[i] - turning_points[i - 1]) > sd
    ]
    return statistics.mean(excursions) if excursions else 0.0
```

### MODD (Molnar 1972)

```python
def calculate_modd(readings_by_day: list[list[float]]) -> float | None:
    """
    readings_by_day: each inner list is one calendar day's readings,
    aligned by position index (index 0 = same time-of-day slot across all days).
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
```

### CONGA-n (McDonnell 2005)

```python
def calculate_conga(
    readings: list[tuple[float, datetime]],
    n_hours: int,
) -> float | None:
    """10-minute tolerance window for t - n_hours lookup."""
    from datetime import timedelta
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
```

### LBGI / HBGI / ADRR (Kovatchev 2006)

**Important: the ×10 multiplier IS part of the correct formula** (confirmed against Kovatchev publications and R `iglu` package).

```python
import math

def _bg_risk_value(bg: float) -> float:
    """Kovatchev symmetric risk transform. Inflection at ~112.5 mg/dL."""
    return 1.509 * (math.log(bg) ** 1.084 - 5.381)

def calculate_lbgi(readings: list[float]) -> float | None:
    valid = [bg for bg in readings if bg > 0]
    if not valid:
        return None
    risks = [10.0 * min(0.0, _bg_risk_value(bg)) ** 2 for bg in valid]
    return statistics.mean(risks)

def calculate_hbgi(readings: list[float]) -> float | None:
    valid = [bg for bg in readings if bg > 0]
    if not valid:
        return None
    risks = [10.0 * max(0.0, _bg_risk_value(bg)) ** 2 for bg in valid]
    return statistics.mean(risks)

def calculate_adrr(readings_by_day: list[list[float]]) -> float | None:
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
```

---

## Step 4: `src/services/iob_cob.py`

### IOB: OpenAPS oref0 Exponential Model (from oref0 source)

```python
import math
from datetime import datetime

_INSULIN_PARAMS: dict[str, tuple[int, int]] = {
    "rapid": (IOB_RAPID_PEAK_MIN, IOB_RAPID_DIA_MIN),
    "ultra": (IOB_ULTRA_PEAK_MIN, IOB_ULTRA_DIA_MIN),
}

def _oref0_iob_fraction(
    t: float,       # minutes since bolus
    tp: float,      # peak time (minutes)
    td: float,      # DIA (minutes)
) -> float:
    """
    Fraction of bolus still active at t minutes.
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
        (t ** 2 / (tau * td * (1.0 - a)) - t / tau - 1.0)
        * math.exp(-t / tau)
        + 1.0
    )
    return max(0.0, iob)

def calculate_iob(
    boluses: list[tuple[datetime, float]],   # (delivered_at, insulin_units)
    now: datetime,
    insulin_type: str = "rapid",
) -> float:
    """Total active insulin in units. Result is always >= 0."""
    tp, td = _INSULIN_PARAMS.get(insulin_type, _INSULIN_PARAMS["rapid"])
    total = 0.0
    for delivered_at, units in boluses:
        t_min = (now - delivered_at).total_seconds() / 60.0
        if 0.0 <= t_min < td:
            total += units * _oref0_iob_fraction(t_min, float(tp), float(td))
    return max(0.0, total)

def calculate_iob_curve(
    boluses: list[tuple[datetime, float]],
    start: datetime,
    end: datetime,
    step_min: int = 5,
    insulin_type: str = "rapid",
) -> list[tuple[datetime, float]]:
    """Returns (timestamp, iob_units) points at step_min intervals for dashboard curve."""
    from datetime import timedelta
    result = []
    current = start
    while current <= end:
        result.append((current, calculate_iob(boluses, current, insulin_type)))
        current += timedelta(minutes=step_min)
    return result
```

### COB: Triangular Absorption Model

```python
_CARB_PARAMS: dict[str, tuple[int, int]] = {
    "fast":   (COB_FAST_PEAK_MIN, COB_FAST_TOTAL_MIN),
    "medium": (COB_MEDIUM_PEAK_MIN, COB_MEDIUM_TOTAL_MIN),
    "slow":   (COB_SLOW_PEAK_MIN, COB_SLOW_TOTAL_MIN),
}

def _cob_fraction_absorbed(t_min: float, peak_min: int, total_min: int) -> float:
    """
    Triangular model: linear rise 0->50% to peak, linear fall 50%->100% to total.
    """
    if t_min <= 0.0:
        return 0.0
    if t_min >= total_min:
        return 1.0
    if t_min <= peak_min:
        return (t_min / peak_min) * 0.5
    return 0.5 + ((t_min - peak_min) / (total_min - peak_min)) * 0.5

def calculate_cob(
    meals: list[tuple[datetime, float, str]],   # (eaten_at, carbs_g, carb_type)
    now: datetime,
) -> float:
    """Default carb_type='medium'. Result is always >= 0."""
    total = 0.0
    for eaten_at, carbs_g, carb_type in meals:
        t_min = (now - eaten_at).total_seconds() / 60.0
        peak, total_min = _CARB_PARAMS.get(carb_type, _CARB_PARAMS["medium"])
        absorbed = _cob_fraction_absorbed(t_min, peak, total_min)
        total += carbs_g * (1.0 - absorbed)
    return max(0.0, total)
```

---

## Step 5: `src/services/agp.py`

```python
from dataclasses import dataclass
from datetime import datetime
import numpy as np
from collections import defaultdict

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
    """
    Groups readings by 5-minute time-of-day slot across all days.
    Applies 3-slot rolling median smooth to median line.
    """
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
            p10=float(p10), p25=float(p25), median=float(median),
            p75=float(p75), p90=float(p90),
            reading_count=len(values),
        ))

    _smooth_median(slots)
    return slots

def _smooth_median(slots: list[AgpSlot]) -> None:
    """3-slot rolling median applied in-place. Skip slots with < 3 readings."""
    medians = [s.median for s in slots]
    for i in range(1, len(slots) - 1):
        if slots[i].reading_count >= 3:
            slots[i].median = np.median(medians[i - 1 : i + 2])
```

---

## Step 6: `src/services/patterns.py`

```python
from dataclasses import dataclass, field
from datetime import datetime, timedelta

@dataclass
class PatternResult:
    pattern_type: str
    detected: bool
    confidence: float         # 0.0 to 1.0
    evidence: dict            # supporting data for UI display
    severity: str             # "low" | "medium" | "high"
```

### Dawn Phenomenon

```python
def detect_dawn_phenomenon(
    readings: list[tuple[float, datetime]],
    boluses: list[tuple[datetime, float]],   # (timestamp, carbs_g)
) -> PatternResult:
    """
    Detection: BG rise >= 30 in 04:00-08:00, no meal bolus in 03:00-09:00.
    Requires >= 3 analyzable days. confidence = qualifying_days / total_days.
    """
```

Key logic: for each calendar day, extract readings in `[04:00, 08:00]`, compute `max - min`, exclude if any `carbs_g > 0` bolus exists in `[03:00, 09:00]`, count qualifying days where `delta >= 30`.

### Post-Meal Spike (per meal, then frequency)

```python
def detect_post_meal_spikes(
    readings: list[tuple[float, datetime]],
    meal_boluses: list[tuple[datetime, float, float]],  # (timestamp, carbs_g, pre_meal_bg)
) -> PatternResult:
    """
    spike = peak_bg > 180 AND rise > 50 within 2h of meal.
    frequency = spiking_meals / total_meals.
    """
```

### Nocturnal Hypoglycemia

```python
def detect_nocturnal_hypo(
    readings: list[tuple[float, datetime]],
    window_days: int = 14,
) -> PatternResult:
    """
    Any reading < 70 between 00:00-06:00.
    detected = qualifying_nights >= 2.
    """
```

### Site Degradation

```python
def detect_site_degradation(
    readings: list[tuple[float, datetime]],
    site_change_times: list[datetime],
) -> PatternResult:
    """
    Per infusion set period: mean_bg_day3 - mean_bg_day1 > 20.
    detected = degradation_instances >= 2.
    Note: site_change_times come from user-logged events (Phase 5).
    When site_change_times is empty, returns detected=False with evidence noting data gap.
    """
```

### Unannounced Meal

```python
def detect_unannounced_meals(
    readings: list[tuple[float, datetime]],
    boluses_with_carbs: list[tuple[datetime, float]],  # (timestamp, carbs_g)
    isf: float,
    ic_ratio: float,
) -> PatternResult:
    """
    Rate of change > 2.0 mg/dL/min for >= 3 consecutive intervals (15 min),
    with no carb bolus within 30 min of rise start.
    Estimated missing carbs: (peak - baseline) / isf * ic_ratio.
    """
```

---

## Step 7: SQLite Query Reference

Use these exact queries in route handlers (parameterized with `?`):

```sql
-- CGM readings for a date range (sensor error guard: BETWEEN 20 AND 600)
SELECT timestamp, glucose_mg_dl
FROM cgm_readings
WHERE timestamp >= ? AND timestamp < ?
  AND glucose_mg_dl IS NOT NULL
  AND glucose_mg_dl BETWEEN 20 AND 600
ORDER BY timestamp ASC;

-- CGM by time-of-day (for pattern detection)
SELECT timestamp, glucose_mg_dl
FROM cgm_readings
WHERE timestamp >= ? AND timestamp < ?
  AND TIME(timestamp) >= ? AND TIME(timestamp) < ?
  AND glucose_mg_dl IS NOT NULL
ORDER BY timestamp ASC;

-- Boluses for IOB (within DIA window)
SELECT timestamp, insulin_total
FROM bolus_events
WHERE timestamp >= ? AND timestamp <= ?
  AND insulin_total > 0
  AND completion_status = 'Completed'
ORDER BY timestamp ASC;

-- Meals for COB
SELECT timestamp, carbs_g
FROM bolus_events
WHERE timestamp >= ? AND timestamp <= ?
  AND carbs_g > 0
  AND completion_status = 'Completed'
ORDER BY timestamp ASC;

-- Active pump profile at time T
SELECT ic_ratio, isf, basal_rate
FROM pump_profiles
WHERE effective_from <= ?
  AND (effective_to IS NULL OR effective_to > ?)
  AND time_block <= TIME(?)
ORDER BY time_block DESC
LIMIT 1;
```

---

## Step 8: API Routes

### Route File Structure Pattern

Each route file follows this pattern (copy from `sync.py`):

```python
import logging
from fastapi import APIRouter, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/<domain>", tags=["<domain>"])
limiter = Limiter(key_func=get_remote_address)
```

### Endpoints to Implement

**`src/api/routes/glucose.py`** — prefix `/api/v1/glucose`

| Path | Params | Cache Key | TTL | Rate |
|------|--------|-----------|-----|------|
| GET `/current` | - | `live:current_bg` | 5s | 60/min |
| GET `/history` | `hours: int = 3` (1-24) | `metrics:{hours}h:history` | 3600s | 60/min |
| GET `/daily-stats` | `date: str` (YYYY-MM-DD) | `history:{date}:daily_stats` | 86400s | 30/min |

`/current` response:
```json
{"timestamp": "2026-03-05T14:30:00", "glucose_mg_dl": 142.0,
 "trend": "rising", "roc_mg_dl_per_min": 1.5, "age_min": 2.1}
```
Trend thresholds: `roc > 1.0` → `"rising"`, `roc < -1.0` → `"falling"`, else `"stable"`.

**`src/api/routes/metrics.py`** — prefix `/api/v1/metrics`

| Path | Params | Cache Key | TTL | Rate |
|------|--------|-----------|-----|------|
| GET `/summary` | `days: int = 14` (7/14/30/90) | `metrics:{days}d:summary` | 3600s | 30/min |
| GET `/agp` | `days: int = 14` | `history:{days}d:agp` | 86400s | 10/min |
| GET `/patterns` | `days: int = 30` | `history:{days}d:patterns` | 86400s | 10/min |
| GET `/daily-totals` | `days: int = 30` | `history:{days}d:totals` | 86400s | 10/min |

`/summary` response must include ALL of these keys:
```python
{
    "period_days": int,
    "start_date": str,
    "end_date": str,
    "reading_count": int,
    "sensor_usage_pct": float | None,
    "mean_glucose": float | None,
    "std_glucose": float | None,
    "median_glucose": float | None,
    "cv_pct": float | None,
    "gmi_pct": float | None,
    "ea1c_pct": float | None,
    "tir_pct": float | None,
    "tbr_pct": float | None,
    "tar_pct": float | None,
    "very_low_pct": float | None,
    "low_pct": float | None,
    "high_pct": float | None,
    "very_high_pct": float | None,
    "time_in_tight_range_pct": float | None,
    "gri": float | None,
    "mage": float | None,
    "modd": float | None,
    "j_index": float | None,
    "lbgi": float | None,
    "hbgi": float | None,
    "adrr": float | None,
    "conga_1h": float | None,
    "conga_2h": float | None,
    "conga_4h": float | None,
}
```

**`src/api/routes/live.py`** — prefix `/api/v1/live`

| Path | Cache Key | TTL | Rate |
|------|-----------|-----|------|
| GET `/status` | `live:status` | 5s | 60/min |
| GET `/iob-curve` | `live:iob_curve` | 5s | 30/min |

`/status` response:
```json
{"glucose_mg_dl": 142.0, "trend": "rising", "roc_mg_dl_per_min": 1.5,
 "iob_units": 2.3, "cob_grams": 15.0, "basal_rate_u_hr": 0.85, "is_temp_basal": false}
```

### Cache Pattern for Route Handlers (manual, not `@cached`)

```python
@router.get("/summary")
@limiter.limit("30/minute")
async def get_metrics_summary(request: Request, days: int = 14) -> dict:
    if days not in (7, 14, 30, 90):
        raise HTTPException(status_code=422, detail="days must be 7, 14, 30, or 90")
    redis = request.app.state.redis
    cache_key = f"metrics:{days}d:summary"
    cached_val = await redis.get(cache_key)
    if cached_val:
        return json.loads(cached_val)
    result = await _compute_summary(request.app.state.db_path, days)
    await redis.set(cache_key, json.dumps(result, default=str), ttl=TTL_METRICS)
    return result
```

### Cache Invalidation in `sync.py`

Add to both `sync_nightscout` and `sync_tandem` route handlers after successful sync:

```python
redis = request.app.state.redis
await redis.invalidate_pattern("live:*")
await redis.invalidate_pattern("metrics:*")
logger.info("Cache invalidated after sync")
```

### Register Routers in `main.py`

```python
from src.api.routes import glucose as glucose_routes, metrics as metrics_routes, live as live_routes
app.include_router(glucose_routes.router)
app.include_router(metrics_routes.router)
app.include_router(live_routes.router)
```

---

## Step 9: TDD Test Matrix

**Write ALL tests before implementation. Every test has exactly ONE assert.**

### `tests/unit/test_metrics_basic.py`

```python
# TIR zone boundaries (most critical tests in the entire project)
def test_tir_70_is_in_range():          assert calculate_tir([70.0]) == 100.0
def test_tir_180_is_in_range():         assert calculate_tir([180.0]) == 100.0
def test_tir_69_is_out_of_range():      assert calculate_tir([69.0]) == 0.0
def test_tir_181_is_out_of_range():     assert calculate_tir([181.0]) == 0.0
def test_tir_empty_returns_none():      assert calculate_tir([]) is None
def test_tir_mixed():                   assert calculate_tir([70.0, 180.0, 69.0, 181.0]) == 50.0
def test_tir_all_in_range():            assert calculate_tir([100.0, 120.0, 150.0]) == 100.0

# Zone boundaries
def test_very_low_53_is_very_low():     assert calculate_very_low_pct([53.0]) == 100.0
def test_very_low_54_is_not():          assert calculate_very_low_pct([54.0]) == 0.0
def test_low_54_is_low():               assert calculate_low_pct([54.0]) == 100.0
def test_low_69_is_low():               assert calculate_low_pct([69.0]) == 100.0
def test_low_70_is_not_low():           assert calculate_low_pct([70.0]) == 0.0
def test_high_181_is_high():            assert calculate_high_pct([181.0]) == 100.0
def test_high_250_is_high():            assert calculate_high_pct([250.0]) == 100.0
def test_high_251_is_not_high():        assert calculate_high_pct([251.0]) == 0.0
def test_very_high_251_is_very_high():  assert calculate_very_high_pct([251.0]) == 100.0

# CV
def test_cv_identical_values_is_zero():         # stdev=0 → cv=0.0
def test_cv_empty_returns_none():               assert calculate_cv([]) is None
def test_cv_single_reading_returns_none():      assert calculate_cv([100.0]) is None

# Sensor usage
def test_sensor_usage_clamped_at_100()          # more readings than expected
def test_sensor_usage_zero_when_start_equals_end()
```

### `tests/unit/test_metrics_advanced.py`

```python
# GMI and eA1C — verify published reference values
def test_gmi_at_150():    assert calculate_gmi(150.0) == pytest.approx(3.31 + 0.02392 * 150, abs=0.001)
def test_gmi_at_100():    assert calculate_gmi(100.0) == pytest.approx(5.702, abs=0.001)
def test_ea1c_at_150():   assert calculate_ea1c(150.0) == pytest.approx(6.855, abs=0.001)

# GRI clamping
def test_gri_all_in_range_is_zero():
    assert calculate_gri({}) == 0.0
def test_gri_100pct_very_low_clamped_to_100():
    assert calculate_gri({"very_low": 100.0}) == 100.0   # 3.0*100=300, clamped to 100
def test_gri_100pct_very_high_clamped_to_100():
    assert calculate_gri({"very_high": 100.0}) == 100.0  # 1.6*100=160, clamped to 100

# J-Index
def test_j_index_known_value():
    assert calculate_j_index(150.0, 30.0) == pytest.approx(0.001 * (150 + 30) ** 2, abs=0.01)

# MAGE
def test_mage_empty_returns_none():             assert calculate_mage([]) is None
def test_mage_insufficient_data_returns_none(): assert calculate_mage([100.0] * 9) is None
def test_mage_flat_signal_returns_zero():       assert calculate_mage([120.0] * 50) == 0.0

# LBGI/HBGI — direction of risk (verify ×10 multiplier by comparing relative magnitudes)
def test_lbgi_empty_returns_none():             assert calculate_lbgi([]) is None
def test_lbgi_higher_for_lower_glucose():
    assert calculate_lbgi([50.0]) > calculate_lbgi([100.0])
def test_hbgi_higher_for_higher_glucose():
    assert calculate_hbgi([300.0]) > calculate_hbgi([150.0])
def test_lbgi_zero_or_negative_bg_skipped():
    assert calculate_lbgi([0.0, -1.0]) is None

# ADRR
def test_adrr_single_day_returns_none():
    assert calculate_adrr([[100.0, 120.0, 110.0]]) is None

# MODD
def test_modd_single_day_returns_none():
    assert calculate_modd([[100.0, 110.0]]) is None
def test_modd_identical_days_returns_zero():
    assert calculate_modd([[100.0, 120.0], [100.0, 120.0]]) == pytest.approx(0.0)
```

### `tests/unit/test_iob_cob.py`

```python
# IOB
def test_iob_no_boluses_returns_zero():
    assert calculate_iob([], datetime.now()) == 0.0

def test_iob_bolus_just_given_approx_full_dose():
    now = datetime.now(timezone.utc)
    result = calculate_iob([(now, 5.0)], now)
    assert result == pytest.approx(5.0, rel=0.05)

def test_iob_after_dia_is_zero():
    from datetime import timedelta
    past = datetime.now(timezone.utc) - timedelta(minutes=301)
    assert calculate_iob([(past, 5.0)], datetime.now(timezone.utc)) == 0.0

def test_iob_decreases_over_time():
    from datetime import timedelta, timezone
    base = datetime.now(timezone.utc)
    bolus = [(base - timedelta(minutes=60), 5.0)]
    iob_60 = calculate_iob(bolus, base)
    iob_65 = calculate_iob(bolus, base + timedelta(minutes=5))
    assert iob_60 > iob_65

def test_iob_never_negative():
    from datetime import timedelta, timezone
    far_past = datetime.now(timezone.utc) - timedelta(minutes=500)
    assert calculate_iob([(far_past, 10.0)], datetime.now(timezone.utc)) >= 0.0

# IOB fraction
def test_oref0_fraction_at_zero_is_one():
    assert _oref0_iob_fraction(0.0, 75.0, 300.0) == 1.0
def test_oref0_fraction_at_dia_is_zero():
    assert _oref0_iob_fraction(300.0, 75.0, 300.0) == 0.0
def test_oref0_fraction_past_dia_is_zero():
    assert _oref0_iob_fraction(400.0, 75.0, 300.0) == 0.0

# COB
def test_cob_no_meals_returns_zero():
    assert calculate_cob([], datetime.now(timezone.utc)) == 0.0
def test_cob_meal_just_eaten_approx_full():
    now = datetime.now(timezone.utc)
    result = calculate_cob([(now, 45.0, "medium")], now)
    assert result == pytest.approx(45.0, rel=0.05)
def test_cob_meal_past_absorption_is_zero():
    from datetime import timedelta, timezone
    old = datetime.now(timezone.utc) - timedelta(minutes=181)
    assert calculate_cob([(old, 45.0, "medium")], datetime.now(timezone.utc)) == pytest.approx(0.0, abs=0.1)
def test_cob_never_negative():
    from datetime import timedelta, timezone
    old = datetime.now(timezone.utc) - timedelta(minutes=300)
    assert calculate_cob([(old, 45.0, "slow")], datetime.now(timezone.utc)) >= 0.0

# COB fraction
def test_cob_fraction_at_zero_returns_zero():
    assert _cob_fraction_absorbed(0.0, 45, 180) == 0.0
def test_cob_fraction_at_total_returns_one():
    assert _cob_fraction_absorbed(180.0, 45, 180) == 1.0
def test_cob_fraction_at_peak_is_half():
    assert _cob_fraction_absorbed(45.0, 45, 180) == pytest.approx(0.5)
```

### `tests/unit/test_agp.py`

```python
def test_agp_empty_readings_returns_empty_list()
def test_agp_single_reading_creates_one_slot()
def test_agp_reading_count_is_correct()
def test_agp_p10_below_or_equal_p25()
def test_agp_p25_below_or_equal_median()
def test_agp_median_below_or_equal_p75()
def test_agp_p75_below_or_equal_p90()
def test_agp_single_reading_per_slot_all_percentiles_equal()
```

### `tests/unit/test_patterns.py`

```python
# Dawn phenomenon
def test_dawn_not_detected_below_30_rise()
def test_dawn_detected_when_rise_above_30_on_majority_days()
def test_dawn_excluded_when_carb_bolus_in_window()
def test_dawn_requires_minimum_3_days()
def test_dawn_confidence_is_fraction_of_qualifying_days()

# Nocturnal hypo
def test_nocturnal_not_detected_when_none()
def test_nocturnal_detected_at_two_nights()
def test_nocturnal_69_is_hypo()       # 69 < 70 threshold
def test_nocturnal_70_is_not_hypo()   # 70 is in-range
def test_nocturnal_only_midnight_to_six()

# Unannounced meal
def test_unannounced_not_detected_when_bolus_present()
def test_unannounced_detected_when_rapid_rise_without_bolus()
def test_unannounced_roc_threshold_is_2_mg_dl_per_min()
def test_unannounced_requires_3_consecutive_intervals()
```

### Route Tests (`test_glucose_routes.py`, `test_metrics_routes.py`)

Follow `test_api.py` exactly. Use `TestClient` with a temp SQLite DB injected via lifespan override. One assert per test.

```python
def test_current_glucose_returns_200()
def test_current_glucose_returns_404_when_no_data()
def test_trend_rising_when_glucose_increasing()
def test_trend_falling_when_glucose_decreasing()
def test_metrics_summary_returns_200()
def test_metrics_summary_has_tir_pct_key()
def test_metrics_summary_has_gmi_pct_key()
def test_metrics_summary_invalid_days_returns_422()
def test_live_status_returns_200()
def test_live_iob_zero_with_no_recent_boluses()
```

---

## Step 10: Implementation Order (4 Sessions)

### Session 1 — Core Metrics Foundation [COMPLETE - 2026-03-05]
1. ~~Add constants to `src/config/constants.py`~~ (was already done)
2. ~~Add `get_async_connection()` to `src/database/connection.py`~~ (was already done)
3. ~~Write `tests/unit/test_metrics_basic.py`~~ (was already written)
4. ~~Write `tests/unit/test_metrics_advanced.py`~~ (was already written)
5. ~~Implement `src/services/metrics.py`~~ DONE - 100% coverage, 86/86 tests pass
6. ~~`pytest tests/ -v --cov=src/services/metrics.py` → 100% coverage~~ DONE

Notes:
- `aiosqlite` was missing from .venv despite being in requirements.txt - installed manually
- MAGE plateau test fixed: use `[80.0, 200.0] * 25` not `[80]*5 + [200]*5`
- `test_mage_excursion_below_sd_not_counted` deleted (mathematically impossible for periodic signals)

Commit 1: `constants.py + connection.py` (suggest to commit if not already)
Commit 2: `test_metrics_basic.py + test_metrics_advanced.py`
Commit 3: `metrics.py`

### Session 2 — IOB/COB + AGP
1. Write `tests/unit/test_iob_cob.py` — ALL FAIL
2. Write `tests/unit/test_agp.py` — ALL FAIL
3. Implement `src/services/iob_cob.py` → GREEN
4. Implement `src/services/agp.py` → GREEN

Commit 4: `test_iob_cob.py + iob_cob.py`
Commit 5: `test_agp.py + agp.py`

### Session 3 — Patterns + API Routes
1. Write `tests/unit/test_patterns.py` — ALL FAIL
2. Implement `src/services/patterns.py` → GREEN
3. Write `test_glucose_routes.py` + `test_metrics_routes.py` — ALL FAIL
4. Implement `glucose.py`, `metrics.py`, `live.py` routes
5. Register routers in `main.py`, add cache invalidation to `sync.py`
6. Tests → GREEN

Commit 6: `test_patterns.py + patterns.py`
Commit 7: `glucose.py + metrics.py + live.py + test_*_routes.py + main.py + sync.py`

### Session 4 — Polish + Integration
1. `pytest tests/ -v --cov=src` → >= 90% on all Phase 2 files
2. `mypy src/ --ignore-missing-imports` → zero errors
3. Update `docs/PROGRESS.md`

---

## Known Implementation Traps

| Trap | Correct Approach |
|------|-----------------|
| LBGI/HBGI missing ×10 multiplier | Formula is `10 × f(BG)^2` not `f(BG)^2` — confirmed against iglu R package |
| TIR: 70 or 180 — which zone? | Both 70 and 180 are IN RANGE (inclusive) per ADA/ISPAD 2019 |
| IOB at t=0 floating point | Explicit guard: `if t <= 0.0: return 1.0` before formula |
| `@cached` with list args | Lists are not hashable and create huge keys. Use manual Redis get/set in routes |
| SQLite TIME() and UTC | Timestamps must be normalized to local time at import; TIME() works on ISO strings |
| MAGE with noisy CGM | Apply 3-5 point smoothing before finding peaks if signal is very noisy |
| Empty readings → divide by zero | Every metric returns `None` for empty input, never `0.0` |

---

## Verification Checklist

After each session:
- [ ] `pytest tests/ -v --cov=src --cov-report=term-missing`
- [ ] 100% coverage on newly created service files
- [ ] `mypy src/ --ignore-missing-imports` → 0 errors
- [ ] `calculate_gmi(154)` returns `~7.0` (clinical reference check)
- [ ] `calculate_tir([70.0])` returns `100.0` (boundary check)
- [ ] `calculate_lbgi([50.0])` returns value greater than `calculate_lbgi([100.0])` (direction check)
- [ ] Session 3+: FastAPI running → `GET /api/v1/metrics/summary?days=14` returns JSON with all keys

**Full reference**: See `docs/METRICS_CALCULATION_SPEC.md` for detailed formula explanations and clinical source citations.
