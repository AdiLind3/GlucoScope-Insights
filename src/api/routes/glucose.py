# -*- coding: utf-8 -*-
"""Glucose data endpoints — current reading, history, and daily stats."""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config.constants import TTL_LIVE, TTL_RECENT, TTL_METRICS, TTL_HISTORY
from src.database.connection import get_async_connection
from src.services.iob_cob import calculate_iob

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
    try:
        cached = await redis.get(cache_key)
        if cached:
            return json.loads(cached)
    except Exception:
        logger.warning("Cache read failed for %s", cache_key)
        cached = None

    db_path = request.app.state.db_path
    try:
        async with get_async_connection(db_path) as conn:
            rows = await conn.execute(
                "SELECT timestamp, glucose_mg_dl FROM cgm_readings "
                "WHERE glucose_mg_dl BETWEEN 20 AND 600 "
                "ORDER BY timestamp DESC LIMIT 2"
            )
            rows = await rows.fetchall()
    except Exception:
        logger.exception("DB query failed for get_current_glucose")
        raise HTTPException(status_code=500, detail="Database error")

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
    try:
        await redis.set(cache_key, json.dumps(result, default=str), ttl=TTL_LIVE)
    except Exception:
        logger.warning("Cache write failed for %s", cache_key)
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
    try:
        cached = await redis.get(cache_key)
        if cached:
            return json.loads(cached)
    except Exception:
        logger.warning("Cache read failed for %s", cache_key)

    db_path = request.app.state.db_path
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

    try:
        async with get_async_connection(db_path) as conn:
            rows = await conn.execute(
                "SELECT timestamp, glucose_mg_dl FROM cgm_readings "
                "WHERE timestamp >= ? AND glucose_mg_dl BETWEEN 20 AND 600 "
                "ORDER BY timestamp ASC",
                (cutoff.replace(tzinfo=None).isoformat(),),
            )
            rows = await rows.fetchall()
    except Exception:
        logger.exception("DB query failed for get_glucose_history hours=%d", hours)
        raise HTTPException(status_code=500, detail="Database error")

    # DB stores UTC-naive strings. Append 'Z' so clients (JS/date-fns) treat them
    # as UTC rather than local time, which would shift display by the user's UTC offset.
    result = [
        {"timestamp": row["timestamp"] + "Z", "glucose_mg_dl": float(row["glucose_mg_dl"])}
        for row in rows
    ]
    try:
        await redis.set(cache_key, json.dumps(result), ttl=TTL_RECENT)
    except Exception:
        logger.warning("Cache write failed for %s", cache_key)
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
    try:
        cached = await redis.get(cache_key)
        if cached:
            return json.loads(cached)
    except Exception:
        logger.warning("Cache read failed for %s", cache_key)

    db_path = request.app.state.db_path
    try:
        async with get_async_connection(db_path) as conn:
            rows = await conn.execute(
                "SELECT glucose_mg_dl FROM cgm_readings "
                "WHERE timestamp >= ? AND timestamp < ? "
                "AND glucose_mg_dl BETWEEN 20 AND 600",
                (day_start.isoformat(), day_end.isoformat()),
            )
            rows = await rows.fetchall()
    except Exception:
        logger.exception("DB query failed for get_daily_stats date=%s", date)
        raise HTTPException(status_code=500, detail="Database error")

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

    try:
        await redis.set(cache_key, json.dumps(result), ttl=TTL_HISTORY)
    except Exception:
        logger.warning("Cache write failed for %s", cache_key)
    return result


# ---------------------------------------------------------------------------
# Helpers for /day/{date}
# ---------------------------------------------------------------------------

# IOB_DIA_MINUTES kept for the window_start lookback only; actual decay uses iob_cob.py model.
IOB_DIA_MINUTES = 360  # 6-hour duration of insulin action


async def _fetch_day_cgm(db_path: Path, start: str, end: str) -> list[dict]:
    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings "
            "WHERE timestamp >= ? AND timestamp < ? "
            "AND glucose_mg_dl BETWEEN 20 AND 600 ORDER BY timestamp",
            (start, end))
        rows = await rows.fetchall()
    return [{"timestamp": r["timestamp"], "glucose_mg_dl": float(r["glucose_mg_dl"])} for r in rows]


async def _fetch_day_boluses(db_path: Path, start: str, end: str) -> list[dict]:
    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT timestamp, insulin_total, insulin_food, insulin_correction, "
            "carbs_g, bolus_type, delivery_method FROM bolus_events "
            "WHERE timestamp >= ? AND timestamp < ? AND completion_status = 'Completed' "
            "ORDER BY timestamp",
            (start, end))
        rows = await rows.fetchall()
    return [
        {
            "timestamp": r["timestamp"],
            "insulin_total": float(r["insulin_total"]) if r["insulin_total"] is not None else None,
            "insulin_food": float(r["insulin_food"]) if r["insulin_food"] is not None else None,
            "insulin_correction": float(r["insulin_correction"]) if r["insulin_correction"] is not None else None,
            "carbs_g": float(r["carbs_g"]) if r["carbs_g"] is not None else None,
            "bolus_type": r["bolus_type"],
            "delivery_method": r["delivery_method"],
        }
        for r in rows
    ]


async def _fetch_day_basal(db_path: Path, start: str, end: str) -> list[dict]:
    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT timestamp, basal_rate, duration_mins, basal_type FROM basal_events "
            "WHERE timestamp >= ? AND timestamp < ? ORDER BY timestamp",
            (start, end))
        rows = await rows.fetchall()
    return [
        {
            "timestamp": r["timestamp"],
            "basal_rate": float(r["basal_rate"]),
            "duration_mins": float(r["duration_mins"]) if r["duration_mins"] is not None else None,
            "basal_type": r["basal_type"],
        }
        for r in rows
    ]


def _compute_iob_curve(boluses: list[dict], day_start: datetime, day_end: datetime) -> list[dict]:
    """Reconstruct IOB for each 5-min slot using the oref0 exponential model (iob_cob.py)."""
    bolus_tuples: list[tuple[datetime, float]] = [
        (datetime.fromisoformat(b["timestamp"]), b["insulin_total"])
        for b in boluses
        if b["insulin_total"] is not None
    ]
    result = []
    current = day_start
    while current < day_end:
        iob = calculate_iob(bolus_tuples, current)
        result.append({"timestamp": current.isoformat(), "iob_units": round(iob, 3)})
        current += timedelta(minutes=5)
    return result


@router.get("/day/{date}")
@limiter.limit("60/minute")
async def get_day_detail(request: Request, date: str) -> dict:
    try:
        day_start = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=422, detail="date must be YYYY-MM-DD")

    redis = request.app.state.redis
    cache_key = f"history:{date}:day_detail"
    try:
        cached = await redis.get(cache_key)
        if cached:
            return json.loads(cached)
    except Exception:
        logger.warning("Cache read failed for %s", cache_key)

    day_end = day_start + timedelta(days=1)
    db_path = request.app.state.db_path
    try:
        cgm = await _fetch_day_cgm(db_path, day_start.isoformat(), day_end.isoformat())
        if not cgm:
            raise HTTPException(status_code=404, detail=f"No data for {date}")
        boluses = await _fetch_day_boluses(db_path, day_start.isoformat(), day_end.isoformat())
        basal = await _fetch_day_basal(db_path, day_start.isoformat(), day_end.isoformat())
    except HTTPException:
        raise
    except Exception:
        logger.exception("DB query failed for get_day_detail date=%s", date)
        raise HTTPException(status_code=500, detail="Database error")

    result = {"date": date, "cgm_readings": cgm, "bolus_events": boluses, "basal_events": basal}
    try:
        await redis.set(cache_key, json.dumps(result, default=str), ttl=TTL_HISTORY)
    except Exception:
        logger.warning("Cache write failed for %s", cache_key)
    logger.info("Day detail for %s: %d CGM, %d bolus, %d basal", date, len(cgm), len(boluses), len(basal))
    return result


@router.get("/day/{date}/iob")
@limiter.limit("30/minute")
async def get_day_iob(request: Request, date: str) -> list:
    try:
        day_start = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=422, detail="date must be YYYY-MM-DD")

    redis = request.app.state.redis
    cache_key = f"history:{date}:iob_curve"
    try:
        cached = await redis.get(cache_key)
        if cached:
            return json.loads(cached)
    except Exception:
        logger.warning("Cache read failed for %s", cache_key)

    day_end = day_start + timedelta(days=1)
    window_start = day_start - timedelta(minutes=IOB_DIA_MINUTES)
    db_path = request.app.state.db_path
    try:
        boluses = await _fetch_day_boluses(db_path, window_start.isoformat(), day_end.isoformat())
    except Exception:
        logger.exception("DB query failed for get_day_iob date=%s", date)
        raise HTTPException(status_code=500, detail="Database error")

    if not boluses:
        return []

    curve = await asyncio.to_thread(_compute_iob_curve, boluses, day_start, day_end)
    try:
        await redis.set(cache_key, json.dumps(curve), ttl=TTL_HISTORY)
    except Exception:
        logger.warning("Cache write failed for %s", cache_key)
    logger.info("IOB curve for %s: %d points from %d boluses", date, len(curve), len(boluses))
    return curve
