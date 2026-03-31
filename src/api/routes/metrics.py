# -*- coding: utf-8 -*-
"""Metrics analytics endpoints — summary, AGP, patterns, daily totals."""
import asyncio
import json
import logging
import statistics as _stats
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config.constants import TTL_HISTORY, TTL_METRICS
from src.database.connection import get_async_connection
from src.services.agp import compute_agp
from src.services.metrics import (
    calculate_adrr,
    calculate_conga,
    calculate_cv,
    calculate_ea1c,
    calculate_gmi,
    calculate_gri,
    calculate_hbgi,
    calculate_j_index,
    calculate_lbgi,
    calculate_mage,
    calculate_modd,
    calculate_sensor_usage,
    calculate_tar,
    calculate_tbr,
    calculate_high_pct,
    calculate_low_pct,
    calculate_tir,
    calculate_time_in_tight_range,
    calculate_very_high_pct,
    calculate_very_low_pct,
)
from src.services.patterns import (
    detect_dawn_phenomenon,
    detect_nocturnal_hypo,
    detect_unannounced_meals,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])
limiter = Limiter(key_func=get_remote_address)

_VALID_SUMMARY_DAYS = {7, 14, 30, 90}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _group_by_day(
    timestamped: list[tuple[float, datetime]],
) -> list[list[float]]:
    """Group readings into per-day lists aligned by calendar date."""
    from collections import defaultdict
    by_date: dict[str, list[float]] = defaultdict(list)
    for bg, ts in timestamped:
        by_date[ts.strftime("%Y-%m-%d")].append(bg)
    return [v for _, v in sorted(by_date.items())]


async def _fetch_cgm(
    db_path: Path,
    start: datetime,
    end: datetime,
) -> list[tuple[float, datetime]]:
    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings "
            "WHERE timestamp >= ? AND timestamp < ? "
            "AND glucose_mg_dl BETWEEN 20 AND 600 "
            "ORDER BY timestamp ASC",
            (start.isoformat(), end.isoformat()),
        )
        rows = await rows.fetchall()
    return [
        (float(r["glucose_mg_dl"]), datetime.fromisoformat(r["timestamp"]))
        for r in rows
    ]


async def _fetch_boluses(
    db_path: Path,
    start: datetime,
    end: datetime,
) -> list[tuple[datetime, float]]:
    """Return (timestamp, carbs_g) for completed boluses with carbs > 0."""
    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT timestamp, carbs_g FROM bolus_events "
            "WHERE timestamp >= ? AND timestamp < ? "
            "AND carbs_g > 0 AND completion_status = 'Completed' "
            "ORDER BY timestamp ASC",
            (start.isoformat(), end.isoformat()),
        )
        rows = await rows.fetchall()
    return [(datetime.fromisoformat(r["timestamp"]), float(r["carbs_g"])) for r in rows]


# ---------------------------------------------------------------------------
# GET /summary
# ---------------------------------------------------------------------------


@router.get("/summary")
@limiter.limit("30/minute")
async def get_metrics_summary(request: Request, days: int = 14) -> dict:
    if days not in _VALID_SUMMARY_DAYS:
        raise HTTPException(status_code=422, detail="days must be 7, 14, 30, or 90")

    redis = request.app.state.redis
    cache_key = f"metrics:{days}d:summary"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    result = await _compute_summary(request.app.state.db_path, days)
    await redis.set(cache_key, json.dumps(result, default=str), ttl=TTL_METRICS)
    return result


async def _compute_summary(db_path: Path, days: int) -> dict:
    end = datetime.now(timezone.utc).replace(tzinfo=None)
    start = end - timedelta(days=days)
    timestamped = await _fetch_cgm(db_path, start, end)
    return await asyncio.to_thread(_compute_summary_cpu, timestamped, days, start, end)


def _compute_summary_cpu(
    timestamped: list[tuple[float, datetime]],
    days: int,
    start: datetime,
    end: datetime,
) -> dict:
    readings = [bg for bg, _ in timestamped]

    if not readings:
        return _empty_summary(days, start, end)

    mean_bg = _stats.mean(readings)
    std_bg = _stats.stdev(readings) if len(readings) >= 2 else None
    by_day = _group_by_day(timestamped)

    very_low = calculate_very_low_pct(readings)
    low = calculate_low_pct(readings)
    high = calculate_high_pct(readings)
    very_high = calculate_very_high_pct(readings)

    return {
        "period_days": days,
        "start_date": start.date().isoformat(),
        "end_date": end.date().isoformat(),
        "reading_count": len(readings),
        "sensor_usage_pct": calculate_sensor_usage(start, end, len(readings)),
        "mean_glucose": round(mean_bg, 1),
        "std_glucose": round(std_bg, 1) if std_bg is not None else None,
        "median_glucose": _stats.median(readings),
        "cv_pct": calculate_cv(readings),
        "gmi_pct": calculate_gmi(mean_bg),
        "ea1c_pct": calculate_ea1c(mean_bg),
        "tir_pct": calculate_tir(readings),
        "tbr_pct": calculate_tbr(readings),
        "tar_pct": calculate_tar(readings),
        "very_low_pct": very_low,
        "low_pct": low,
        "high_pct": high,
        "very_high_pct": very_high,
        "time_in_tight_range_pct": calculate_time_in_tight_range(readings),
        "gri": calculate_gri({
            "very_low": very_low or 0.0,
            "low": low or 0.0,
            "very_high": very_high or 0.0,
            "high": high or 0.0,
        }),
        "mage": calculate_mage(readings),
        "modd": calculate_modd(by_day) if len(by_day) >= 2 else None,
        "j_index": calculate_j_index(mean_bg, std_bg) if std_bg is not None else None,
        "lbgi": calculate_lbgi(readings),
        "hbgi": calculate_hbgi(readings),
        "adrr": calculate_adrr(by_day) if len(by_day) >= 2 else None,
        "conga_1h": calculate_conga(timestamped, 1),
        "conga_2h": calculate_conga(timestamped, 2),
        "conga_4h": calculate_conga(timestamped, 4),
    }


def _empty_summary(days: int, start: datetime, end: datetime) -> dict:
    return {
        "period_days": days,
        "start_date": start.date().isoformat(),
        "end_date": end.date().isoformat(),
        "reading_count": 0,
        "sensor_usage_pct": None,
        "mean_glucose": None,
        "std_glucose": None,
        "median_glucose": None,
        "cv_pct": None,
        "gmi_pct": None,
        "ea1c_pct": None,
        "tir_pct": None,
        "tbr_pct": None,
        "tar_pct": None,
        "very_low_pct": None,
        "low_pct": None,
        "high_pct": None,
        "very_high_pct": None,
        "time_in_tight_range_pct": None,
        "gri": None,
        "mage": None,
        "modd": None,
        "j_index": None,
        "lbgi": None,
        "hbgi": None,
        "adrr": None,
        "conga_1h": None,
        "conga_2h": None,
        "conga_4h": None,
    }


# ---------------------------------------------------------------------------
# GET /agp
# ---------------------------------------------------------------------------


@router.get("/agp")
@limiter.limit("10/minute")
async def get_agp(request: Request, days: int = 14) -> list:
    redis = request.app.state.redis
    cache_key = f"history:{days}d:agp"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    end = datetime.now(timezone.utc).replace(tzinfo=None)
    start = end - timedelta(days=days)

    timestamped = await _fetch_cgm(request.app.state.db_path, start, end)
    slots = await asyncio.to_thread(compute_agp, timestamped)
    result = [asdict(s) for s in slots]
    await redis.set(cache_key, json.dumps(result), ttl=TTL_HISTORY)
    return result


def _detect_patterns(
    timestamped: list[tuple[float, datetime]],
    boluses: list[tuple[datetime, float]],
    days: int,
) -> tuple:
    return (
        detect_dawn_phenomenon(timestamped, boluses),
        detect_nocturnal_hypo(timestamped, window_days=days),
        detect_unannounced_meals(timestamped, boluses, isf=50.0, ic_ratio=10.0),
    )


# ---------------------------------------------------------------------------
# GET /patterns
# ---------------------------------------------------------------------------


@router.get("/patterns")
@limiter.limit("10/minute")
async def get_patterns(request: Request, days: int = 30) -> dict:
    redis = request.app.state.redis
    cache_key = f"history:{days}d:patterns"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    end = datetime.now(timezone.utc).replace(tzinfo=None)
    start = end - timedelta(days=days)
    db_path = request.app.state.db_path

    timestamped = await _fetch_cgm(db_path, start, end)
    boluses = await _fetch_boluses(db_path, start, end)

    dawn, nocturnal, unannounced = await asyncio.to_thread(
        _detect_patterns, timestamped, boluses, days
    )

    result = {
        "dawn_phenomenon": asdict(dawn),
        "nocturnal_hypo": asdict(nocturnal),
        "unannounced_meals": asdict(unannounced),
    }
    await redis.set(cache_key, json.dumps(result, default=str), ttl=TTL_HISTORY)
    return result


# ---------------------------------------------------------------------------
# GET /daily-totals
# ---------------------------------------------------------------------------


@router.get("/daily-totals")
@limiter.limit("10/minute")
async def get_daily_totals(request: Request, days: int = 30) -> list:
    redis = request.app.state.redis
    cache_key = f"history:{days}d:totals"
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    end = datetime.now(timezone.utc).replace(tzinfo=None)
    start = end - timedelta(days=days)
    db_path = request.app.state.db_path

    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT DATE(timestamp) as day, "
            "SUM(insulin_total) as total_insulin, "
            "SUM(carbs_g) as total_carbs, "
            "COUNT(*) as bolus_count "
            "FROM bolus_events "
            "WHERE timestamp >= ? AND timestamp < ? "
            "AND completion_status = 'Completed' "
            "GROUP BY DATE(timestamp) "
            "ORDER BY day ASC",
            (start.isoformat(), end.isoformat()),
        )
        rows = await rows.fetchall()

    result = [
        {
            "date": row["day"],
            "total_insulin": row["total_insulin"],
            "total_carbs": row["total_carbs"],
            "bolus_count": row["bolus_count"],
        }
        for row in rows
    ]
    await redis.set(cache_key, json.dumps(result, default=str), ttl=TTL_HISTORY)
    return result
