# -*- coding: utf-8 -*-
"""Live dashboard endpoints — current status and IOB curve."""
import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config.constants import IOB_RAPID_DIA_MIN, TTL_LIVE
from src.database.connection import get_async_connection
from src.services.iob_cob import calculate_cob, calculate_iob, calculate_iob_curve

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/live", tags=["live"])
limiter = Limiter(key_func=get_remote_address)


async def _fetch_current_bg(db_path, redis) -> tuple[dict, bool]:
    """Return (current_bg_dict, from_cache)."""
    cache_key = "live:current_bg"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached), True

    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings "
            "WHERE glucose_mg_dl BETWEEN 20 AND 600 "
            "ORDER BY timestamp DESC LIMIT 2"
        )
        rows = await rows.fetchall()

    if not rows:
        return {}, False

    latest_ts = datetime.fromisoformat(rows[0]["timestamp"])
    latest_bg = float(rows[0]["glucose_mg_dl"])
    roc: float | None = None
    if len(rows) >= 2:
        prev_ts = datetime.fromisoformat(rows[1]["timestamp"])
        dt_min = (latest_ts - prev_ts).total_seconds() / 60.0
        if dt_min > 0:
            roc = (latest_bg - float(rows[1]["glucose_mg_dl"])) / dt_min

    trend = "stable"
    if roc is not None:
        trend = "rising" if roc > 1.0 else "falling" if roc < -1.0 else "stable"

    return {
        "timestamp": latest_ts.isoformat(),
        "glucose_mg_dl": latest_bg,
        "trend": trend,
        "roc_mg_dl_per_min": roc,
    }, False


async def _fetch_iob_cob(db_path, now: datetime) -> tuple[float, float]:
    """Return (iob_units, cob_grams) at time now."""
    dia_window = now - timedelta(minutes=IOB_RAPID_DIA_MIN)

    async with get_async_connection(db_path) as conn:
        bolus_rows = await conn.execute(
            "SELECT timestamp, insulin_total FROM bolus_events "
            "WHERE timestamp >= ? AND timestamp <= ? "
            "AND insulin_total > 0 AND completion_status = 'Completed' "
            "ORDER BY timestamp ASC",
            (dia_window.isoformat(), now.isoformat()),
        )
        bolus_rows = await bolus_rows.fetchall()

        meal_rows = await conn.execute(
            "SELECT timestamp, carbs_g FROM bolus_events "
            "WHERE timestamp >= ? AND timestamp <= ? "
            "AND carbs_g > 0 AND completion_status = 'Completed' "
            "ORDER BY timestamp ASC",
            ((now - timedelta(minutes=300)).isoformat(), now.isoformat()),
        )
        meal_rows = await meal_rows.fetchall()

    boluses = [
        (datetime.fromisoformat(r["timestamp"]), float(r["insulin_total"]))
        for r in bolus_rows
    ]
    meals = [
        (datetime.fromisoformat(r["timestamp"]), float(r["carbs_g"]), "medium")
        for r in meal_rows
    ]

    iob = calculate_iob(boluses, now)
    cob = calculate_cob(meals, now)
    return round(iob, 2), round(cob, 1)


async def _fetch_basal(db_path, now: datetime) -> tuple[float, bool]:
    """Return (basal_rate_u_hr, is_temp_basal) at time now."""
    async with get_async_connection(db_path) as conn:
        row = await conn.execute(
            "SELECT basal_rate, basal_type FROM basal_events "
            "WHERE timestamp <= ? "
            "ORDER BY timestamp DESC LIMIT 1",
            (now.isoformat(),),
        )
        row = await row.fetchone()

    if not row:
        return 0.0, False
    return float(row["basal_rate"]), row["basal_type"] == "temp"


# ---------------------------------------------------------------------------
# GET /status
# ---------------------------------------------------------------------------


@router.get("/status")
@limiter.limit("60/minute")
async def get_live_status(request: Request) -> dict:
    redis = request.app.state.redis
    cache_key = "live:status"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    db_path = request.app.state.db_path
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    bg_data, _ = await _fetch_current_bg(db_path, redis)
    if not bg_data:
        raise HTTPException(status_code=404, detail="No glucose data available")

    iob, cob = await _fetch_iob_cob(db_path, now)
    basal_rate, is_temp = await _fetch_basal(db_path, now)

    result = {
        "glucose_mg_dl": bg_data["glucose_mg_dl"],
        "trend": bg_data.get("trend", "stable"),
        "roc_mg_dl_per_min": bg_data.get("roc_mg_dl_per_min"),
        "iob_units": iob,
        "cob_grams": cob,
        "basal_rate_u_hr": basal_rate,
        "is_temp_basal": is_temp,
    }
    await redis.set(cache_key, json.dumps(result, default=str), ttl=TTL_LIVE)
    return result


# ---------------------------------------------------------------------------
# GET /iob-curve
# ---------------------------------------------------------------------------


@router.get("/iob-curve")
@limiter.limit("30/minute")
async def get_iob_curve(request: Request) -> list:
    redis = request.app.state.redis
    cache_key = "live:iob_curve"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    db_path = request.app.state.db_path
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    dia_window = now - timedelta(minutes=IOB_RAPID_DIA_MIN)

    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT timestamp, insulin_total FROM bolus_events "
            "WHERE timestamp >= ? AND timestamp <= ? "
            "AND insulin_total > 0 AND completion_status = 'Completed'",
            (dia_window.isoformat(), now.isoformat()),
        )
        rows = await rows.fetchall()

    boluses = [
        (datetime.fromisoformat(r["timestamp"]), float(r["insulin_total"]))
        for r in rows
    ]
    curve = calculate_iob_curve(boluses, start=now, end=now + timedelta(hours=4))

    result = [
        {"timestamp": ts.isoformat(), "iob_units": round(iob, 3)}
        for ts, iob in curve
    ]
    await redis.set(cache_key, json.dumps(result), ttl=TTL_LIVE)
    return result
