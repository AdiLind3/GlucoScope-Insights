# -*- coding: utf-8 -*-
"""Glucose data endpoints — current reading, history, and daily stats."""
import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config.constants import TTL_LIVE, TTL_METRICS, TTL_HISTORY
from src.database.connection import get_async_connection

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/glucose", tags=["glucose"])
limiter = Limiter(key_func=get_remote_address)

_MAX_HISTORY_HOURS = 2160  # 90 days


# ---------------------------------------------------------------------------
# GET /current
# ---------------------------------------------------------------------------


@router.get("/current")
@limiter.limit("60/minute")
async def get_current_glucose(request: Request) -> dict:
    redis = request.app.state.redis
    cache_key = "live:current_bg"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    db_path = request.app.state.db_path
    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings "
            "WHERE glucose_mg_dl BETWEEN 20 AND 600 "
            "ORDER BY timestamp DESC LIMIT 2"
        )
        rows = await rows.fetchall()

    if not rows:
        raise HTTPException(status_code=404, detail="No glucose data available")

    latest_ts_str = rows[0]["timestamp"]
    latest_bg = float(rows[0]["glucose_mg_dl"])
    # Timestamps stored without tz suffix — treat as UTC
    latest_ts = datetime.fromisoformat(latest_ts_str).replace(tzinfo=timezone.utc)
    now_utc = datetime.now(timezone.utc)
    age_min = (now_utc - latest_ts).total_seconds() / 60.0

    roc: float | None = None
    if len(rows) >= 2:
        prev_ts = datetime.fromisoformat(rows[1]["timestamp"]).replace(tzinfo=timezone.utc)
        prev_bg = float(rows[1]["glucose_mg_dl"])
        dt_min = (latest_ts - prev_ts).total_seconds() / 60.0
        if dt_min > 0:
            roc = (latest_bg - prev_bg) / dt_min

    trend = "stable"
    if roc is not None:
        if roc > 1.0:
            trend = "rising"
        elif roc < -1.0:
            trend = "falling"

    result = {
        "timestamp": latest_ts.isoformat(),
        "glucose_mg_dl": latest_bg,
        "trend": trend,
        "roc_mg_dl_per_min": roc,
        "age_min": round(age_min, 1),
    }
    await redis.set(cache_key, json.dumps(result, default=str), ttl=TTL_LIVE)
    return result


# ---------------------------------------------------------------------------
# GET /history
# ---------------------------------------------------------------------------


@router.get("/history")
@limiter.limit("60/minute")
async def get_glucose_history(request: Request, hours: int = 3) -> list:
    if not (1 <= hours <= _MAX_HISTORY_HOURS):
        raise HTTPException(status_code=422, detail=f"hours must be between 1 and {_MAX_HISTORY_HOURS}")

    redis = request.app.state.redis
    cache_key = f"metrics:{hours}h:history"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    db_path = request.app.state.db_path
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings "
            "WHERE timestamp >= ? AND glucose_mg_dl BETWEEN 20 AND 600 "
            "ORDER BY timestamp ASC",
            (cutoff.replace(tzinfo=None).isoformat(),),
        )
        rows = await rows.fetchall()

    result = [
        {"timestamp": row["timestamp"], "glucose_mg_dl": float(row["glucose_mg_dl"])}
        for row in rows
    ]
    await redis.set(cache_key, json.dumps(result), ttl=TTL_METRICS)
    return result


# ---------------------------------------------------------------------------
# GET /daily-stats
# ---------------------------------------------------------------------------


@router.get("/daily-stats")
@limiter.limit("30/minute")
async def get_daily_stats(request: Request, date: str = "") -> dict:
    """Daily glucose statistics for YYYY-MM-DD. Defaults to today (UTC)."""
    if not date:
        date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    try:
        day_start = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=422, detail="date must be YYYY-MM-DD")

    day_end = day_start + timedelta(days=1)
    redis = request.app.state.redis
    cache_key = f"history:{date}:daily_stats"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    db_path = request.app.state.db_path
    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT glucose_mg_dl FROM cgm_readings "
            "WHERE timestamp >= ? AND timestamp < ? "
            "AND glucose_mg_dl BETWEEN 20 AND 600",
            (day_start.isoformat(), day_end.isoformat()),
        )
        rows = await rows.fetchall()

    readings = [float(r["glucose_mg_dl"]) for r in rows]
    if not readings:
        result: dict = {"date": date, "reading_count": 0}
    else:
        import statistics as _stats
        result = {
            "date": date,
            "reading_count": len(readings),
            "mean_glucose": round(_stats.mean(readings), 1),
            "min_glucose": min(readings),
            "max_glucose": max(readings),
        }

    await redis.set(cache_key, json.dumps(result), ttl=TTL_HISTORY)
    return result
