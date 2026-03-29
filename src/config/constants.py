"""Clinical glucose constants and application-wide configuration values.

Glucose thresholds: Battelino et al., Diabetes Care 2019 (International Consensus on TIR).
Color codes: ADA/Nightscout standard palette.
Cache TTLs and rate limits: GlucoVision PRD v2.1.
"""

from typing import Final

# Glucose thresholds (mg/dL)
GLUCOSE_VERY_LOW: int = 54
GLUCOSE_LOW: int = 70
GLUCOSE_HIGH: int = 180
GLUCOSE_VERY_HIGH: int = 250

# Glucose zone colors (ADA/Nightscout palette)
COLOR_VERY_LOW: str = "#991B1B"
COLOR_LOW: str = "#DC2626"
COLOR_IN_RANGE: str = "#059669"
COLOR_HIGH: str = "#F59E0B"
COLOR_VERY_HIGH: str = "#EA580C"

# Redis cache TTLs (seconds)
TTL_LIVE: int = 5          # live glucose, IOB, COB
TTL_RECENT: int = 60       # recent CGM history windows (3h/6h/12h/24h trace)
TTL_METRICS: int = 3600    # TIR, GMI, CV, GRI (1 hour)
TTL_HISTORY: int = 86400   # AGP, patterns, 90-day summaries (24 hours)

# slowapi rate limit strings
RATE_LIMIT_SYNC: str = "3/hour"      # manual sync triggers (POST /sync/*)
RATE_LIMIT_BACKFILL: str = "5/hour"  # historical backfill (heavier, less frequent)
RATE_LIMIT_API: str = "120/minute"   # general API endpoints

# IOB model - OpenAPS oref0 exponential model (Walsh/Driscoll pharmacokinetics)
IOB_RAPID_PEAK_MIN: int = 75       # NovoRapid, Humalog, Apidra - peak at 75 min
IOB_RAPID_DIA_MIN: int = 300       # 5 hours Duration of Insulin Action
IOB_ULTRA_PEAK_MIN: int = 55       # Fiasp, Lyumjev - faster onset
IOB_ULTRA_DIA_MIN: int = 240       # 4 hours DIA

# COB triangular absorption model (carb type determines absorption curve)
COB_FAST_PEAK_MIN: int = 30        # simple carbs: juice, glucose tabs, sweets
COB_FAST_TOTAL_MIN: int = 90       # fully absorbed at 90 min
COB_MEDIUM_PEAK_MIN: int = 45      # mixed meals: bread, fruit - DEFAULT when type unknown
COB_MEDIUM_TOTAL_MIN: int = 180    # 3 hours
COB_SLOW_PEAK_MIN: int = 60        # complex carbs: pasta, rice, pizza
COB_SLOW_TOTAL_MIN: int = 300      # 5 hours

# CONGA standard time windows (McDonnell 2005)
CONGA_WINDOWS_HOURS: list[int] = [1, 2, 4]

# Tight range - stricter than standard TIR
GLUCOSE_TIGHT_HIGH: int = 140      # mg/dL upper bound for "tight" range

# CGM sampling interval (Dexcom G6/G7, Tandem built-in CGM)
CGM_INTERVAL_MIN: int = 5

# Prediction engine
PREDICTION_MIN_READINGS: int = 50
PREDICTION_RIDGE_RF_LOOKBACK: int = 13
PREDICTION_HORIZONS_MIN: Final[tuple[int, ...]] = (15, 30, 60, 180)
PREDICTION_HORIZONS_STEPS: Final[dict[int, int]] = {15: 3, 30: 6, 60: 12, 180: 36}
PREDICTION_GLUFORMER_MODEL_ID: str = "njeffrie/Gluformer-tiny"
PREDICTION_GLUFORMER_DEFAULT_LEN_SEQ: int = 48
TTL_PREDICTIONS: Final[int] = 30
