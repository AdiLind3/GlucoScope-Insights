# -*- coding: utf-8 -*-
"""
Demo cache warm-up script.

Hits every key API endpoint so Redis caches are populated before recording.
Run this right before starting the demo (after the server is up).

Usage:
    .venv/Scripts/python.exe warm_cache.py
    .venv/Scripts/python.exe warm_cache.py --demo          # extends TTLs for recording
    .venv/Scripts/python.exe warm_cache.py --days 4 --demo

TTL strategy (--demo mode):
    live keys (glucose/current, live/status, iob-curve)  ->  120s  (2 min)
    short history windows (3h/6h/12h/24h...)             ->  3600s (1 hour)
    metrics/summary, agp, patterns, totals               ->  86400s (1 day)
    per-day detail, predictions                          ->  86400s (1 day)
"""
import argparse
import asyncio
import logging
import sys
from datetime import date, timedelta

import httpx
import redis.asyncio as aioredis

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("warm_cache")

BASE_URL = "http://localhost:8000/api/v1"
REDIS_URL = "redis://localhost:6379/0"
TIMEOUT = 180.0
TIMEOUT_ACCURACY = 600.0  # accuracy on 30d of predictions can take several minutes

# Heavy endpoints — (path, label, timeout, redis_key_to_pin)
# redis_key_to_pin: if set, TTL is extended immediately after the response to prevent
# the scheduled sync from invalidating it before Phase 3 runs.
_HEAVY_ENDPOINTS = [
    ("/metrics/summary?days=90", "metrics/summary/90d", TIMEOUT_ACCURACY, "metrics:90d:summary"),
    ("/metrics/summary?days=30", "metrics/summary/30d", TIMEOUT_ACCURACY, "metrics:30d:summary"),
    ("/metrics/summary?days=14", "metrics/summary/14d", TIMEOUT,          "metrics:14d:summary"),
    ("/metrics/summary?days=7",  "metrics/summary/7d",  TIMEOUT,          "metrics:7d:summary"),
    ("/metrics/agp?days=90",     "metrics/agp/90d",     TIMEOUT_ACCURACY, "history:90d:agp"),
    ("/metrics/agp?days=30",     "metrics/agp/30d",     TIMEOUT_ACCURACY, "history:30d:agp"),
    ("/metrics/agp?days=14",     "metrics/agp/14d",     TIMEOUT,          "history:14d:agp"),
    ("/metrics/agp?days=7",      "metrics/agp/7d",      TIMEOUT,          "history:7d:agp"),
    ("/predictions/accuracy?hours=720", "predictions/accuracy/30d", TIMEOUT_ACCURACY, "predictions:accuracy:720h"),
    ("/predictions/accuracy?hours=168", "predictions/accuracy/7d",  TIMEOUT_ACCURACY, "predictions:accuracy:168h"),
    ("/predictions/accuracy?hours=24",  "predictions/accuracy/24h", TIMEOUT_ACCURACY, "predictions:accuracy:24h"),
    ("/predictions/next-hour",   "predictions/next-hour", TIMEOUT,         "predictions:next-hour"),
]

# Demo TTL map: Redis key pattern -> TTL in seconds
_DEMO_TTLS: list[tuple[str, int]] = [
    ("live:*",              120),     # glucose/current, live/status, iob-curve  -> 2 min
    ("metrics:*h:history",  3600),    # 3h/6h/12h/24h history windows            -> 1 hour
    ("metrics:*:summary",   86400),   # metrics summary                           -> 1 day
    ("history:*:agp",       86400),   # AGP                                       -> 1 day
    ("history:*:patterns",  86400),   # patterns                                  -> 1 day
    ("history:*:totals",    86400),   # daily totals                              -> 1 day
    ("history:*:day_detail",86400),   # per-day detail                            -> 1 day
    ("history:*:daily_stats",86400),  # per-day stats                             -> 1 day
    ("history:*:iob_curve", 86400),   # per-day IOB curve                         -> 1 day
    ("predictions:*",       86400),   # predictions                               -> 1 day
    ("sync:*",              3600),    # sync status                               -> 1 hour
]


async def fetch(client: httpx.AsyncClient, path: str, label: str, timeout: float = TIMEOUT) -> bool:
    url = f"{BASE_URL}{path}"
    try:
        resp = await client.get(url, timeout=timeout)
        if resp.status_code == 200:
            logger.info("OK  %s", label)
            return True
        logger.warning("HTTP %d  %s", resp.status_code, label)
        return False
    except httpx.TimeoutException:
        logger.error("TIMEOUT  %s", label)
        return False
    except Exception as exc:
        logger.error("ERROR  %s  — %s", label, exc)
        return False


async def extend_ttls() -> None:
    logger.info("Phase 3: extending TTLs for demo recording...")
    r = aioredis.from_url(REDIS_URL, decode_responses=True)
    try:
        total = 0
        for pattern, ttl in _DEMO_TTLS:
            keys = await r.keys(pattern)
            for key in keys:
                await r.expire(key, ttl)
                total += 1
                logger.info("TTL=%ds  %s", ttl, key)
        logger.info("Extended TTL on %d keys", total)
    finally:
        await r.aclose()


async def warm(history_days: int = 4, demo: bool = False) -> None:
    results: list[bool] = []
    r = aioredis.from_url(REDIS_URL, decode_responses=True) if demo else None

    async with httpx.AsyncClient() as client:
        # Phase 1: heavy endpoints sequentially so they don't starve each other.
        # In demo mode, pin each key immediately after it's populated so a
        # background sync cannot invalidate it before Phase 3 runs.
        logger.info("Phase 1: warming heavy endpoints (sequential)...")
        for entry in _HEAVY_ENDPOINTS:
            path, label, timeout, redis_key = entry
            ok = await fetch(client, path, label, timeout)
            results.append(ok)
            if ok and demo and r:
                await r.expire(redis_key, 86400)
                logger.info("pinned  %s  -> 86400s", redis_key)

        # Phase 2: all lightweight endpoints in parallel
        logger.info("Phase 2: warming lightweight endpoints (parallel)...")
        light: list[tuple[str, str]] = [
            ("/glucose/current",          "glucose/current"),
            ("/live/status",              "live/status"),
            ("/live/iob-curve",           "live/iob-curve"),
            ("/predictions/past?hours=3", "predictions/past/3h"),
            ("/metrics/patterns",         "metrics/patterns"),
            ("/metrics/daily-totals",     "metrics/daily-totals"),
            ("/sync/status",              "sync/status"),
        ]
        for hours in (3, 6, 12, 24, 48, 72, 96):
            light.append((f"/glucose/history?hours={hours}", f"history/{hours}h"))

        today = date.today()
        for offset in range(history_days):
            day_str = (today - timedelta(days=offset)).isoformat()
            light.append((f"/glucose/day/{day_str}",             f"glucose/day/{day_str}"))
            light.append((f"/glucose/day/{day_str}/iob",         f"glucose/day/{day_str}/iob"))
            light.append((f"/glucose/daily-stats?date={day_str}", f"daily-stats/{day_str}"))

        light_results = await asyncio.gather(*[fetch(client, p, l) for p, l in light])
        results.extend(light_results)

    total = len(results)
    ok = sum(results)
    failed = total - ok
    logger.info("HTTP warm-up: %d/%d OK%s", ok, total, f", {failed} failed" if failed else "")

    if demo:
        await extend_ttls()
        if r:
            await r.aclose()

    if failed:
        logger.warning("Some endpoints failed — check that the server is running and Redis is up.")
        sys.exit(1)

    logger.info("Cache warm-up complete%s", " (demo mode)" if demo else "")


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Pre-warm Redis cache for GlucoVision demo")
    p.add_argument("--base-url", default="http://localhost:8000/api/v1",
                   help="API base URL (default: http://localhost:8000/api/v1)")
    p.add_argument("--redis-url", default="redis://localhost:6379/0",
                   help="Redis URL (default: redis://localhost:6379/0)")
    p.add_argument("--days", type=int, default=4,
                   help="Number of past days to pre-warm per-day endpoints (default: 4)")
    p.add_argument("--demo", action="store_true",
                   help="Extend all TTLs after warming so data stays fresh during recording")
    return p.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    BASE_URL = args.base_url.rstrip("/")
    REDIS_URL = args.redis_url
    asyncio.run(warm(history_days=args.days, demo=args.demo))
