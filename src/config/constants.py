"""Clinical glucose constants and application-wide configuration values.

Glucose thresholds: Battelino et al., Diabetes Care 2019 (International Consensus on TIR).
Color codes: ADA/Nightscout standard palette.
Cache TTLs and rate limits: GlucoVision PRD v2.1.
"""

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
TTL_LIVE: int = 5        # live glucose, IOB, COB
TTL_METRICS: int = 3600  # TIR, GMI, CV, GRI (1 hour)
TTL_HISTORY: int = 86400  # AGP, patterns, 90-day summaries (24 hours)

# slowapi rate limit strings
RATE_LIMIT_SYNC: str = "3/hour"     # manual sync triggers (POST /sync/*)
RATE_LIMIT_API: str = "120/minute"  # general API endpoints
