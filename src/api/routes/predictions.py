# -*- coding: utf-8 -*-
"""Prediction routes: next-hour glucose forecast with uncertainty bands."""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

import aiosqlite
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config.constants import TTL_HISTORY, TTL_PREDICTIONS

TTL_PREDICTIONS_ACCURACY = TTL_HISTORY  # 24 hours — expensive to compute, changes at most once per day
from src.services.evaluator import PredictionEvaluator

logger = logging.getLogger(__name__)
router = APIRouter()
limiter = Limiter(key_func=get_remote_address)

_MAX_HISTORY_HOURS = 168  # 7 days of stored accuracy
_MAX_ACCURACY_HOURS = 720  # 30 days for accuracy comparison


async def _persist_steps(
    db_path: str,
    predicted_at: datetime,
    steps_by_model: dict[str, list[float]],
    model_version: str = "base",
) -> None:
    """Save prediction steps to prediction_steps table (fire-and-forget)."""
    rows: list[tuple[str, str, str, float, str]] = []
    predicted_at_str = predicted_at.isoformat()
    for model, steps in steps_by_model.items():
        for i, mg_dl in enumerate(steps):
            target_ts = (predicted_at + timedelta(minutes=(i + 1) * 5)).isoformat()
            rows.append((predicted_at_str, target_ts, model, mg_dl, model_version))
    try:
        async with aiosqlite.connect(db_path) as conn:
            await conn.executemany(
                "INSERT OR IGNORE INTO prediction_steps "
                "(predicted_at, target_time, model, predicted_mg_dl, model_version) "
                "VALUES (?, ?, ?, ?, ?)",
                rows,
            )
            await conn.commit()
        logger.debug("Persisted %d prediction step rows (version=%s)", len(rows), model_version)
    except Exception:
        logger.warning("Failed to persist prediction steps", exc_info=True)


@router.get("/next-hour")
@limiter.limit("60/minute")
async def get_next_hour_predictions(request: Request) -> JSONResponse:
    """Return ensemble glucose forecast for the next 60 minutes (12 x 5-min steps)."""
    redis = request.app.state.redis
    cache_key = "predictions:next-hour"

    cached = await redis.get(cache_key)
    if cached:
        return JSONResponse(json.loads(cached))

    db_path = request.app.state.db_path
    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings ORDER BY timestamp DESC LIMIT 48"
        ) as cur:
            rows = await cur.fetchall()

    if not rows:
        raise HTTPException(status_code=404, detail="No CGM readings available for prediction")

    readings = [(datetime.fromisoformat(r[0]), float(r[1])) for r in reversed(rows)]

    predictor = request.app.state.predictor
    if not getattr(predictor, "_ridge_rf", None) or not predictor._ridge_rf._is_trained:
        raise HTTPException(status_code=503, detail="Prediction model not yet trained")

    result = await asyncio.to_thread(predictor.predict, readings)
    last_ts = readings[-1][0]

    payload = {
        "predicted_at": last_ts.isoformat() + "Z",
        "p15_mg_dl": result.p15,
        "p30_mg_dl": result.p30,
        "p60_mg_dl": result.p60,
        "p180_mg_dl": result.p180,
        "lower_band_mg_dl": result.lower_band,
        "upper_band_mg_dl": result.upper_band,
        "steps_5min": [
            {"minutes_ahead": (i + 1) * 5, "mg_dl": v}
            for i, v in enumerate(result.steps_5min)
        ],
        "ridge_rf_steps": [
            {"minutes_ahead": (i + 1) * 5, "mg_dl": v}
            for i, v in enumerate(result.ridge_rf_steps)
        ],
        "gluformer_steps": [
            {"minutes_ahead": (i + 1) * 5, "mg_dl": v}
            for i, v in enumerate(result.gluformer_steps)
        ],
    }

    await redis.set(cache_key, json.dumps(payload), ttl=TTL_PREDICTIONS)
    logger.info(
        "Prediction: p15=%.1f p60=%.1f band=[%.1f, %.1f]",
        result.p15, result.p60, result.lower_band, result.upper_band,
    )

    # Persist steps in background so response is not delayed.
    steps_by_model: dict[str, list[float]] = {"ensemble": result.steps_5min}
    if result.ridge_rf_steps:
        steps_by_model["ridge_rf"] = result.ridge_rf_steps
    if result.gluformer_steps:
        steps_by_model["gluformer"] = result.gluformer_steps
    model_version = getattr(predictor, "model_version", "base")
    asyncio.create_task(_persist_steps(str(db_path), last_ts, steps_by_model, model_version))

    return JSONResponse(payload)


@router.get("/past")
@limiter.limit("60/minute")
async def get_past_predictions(request: Request, hours: int = 3) -> JSONResponse:
    """Return stored prediction accuracy data for the past N hours.

    Each item maps a target_time to what each model predicted for that moment.
    Compare against actual CGM readings to visualise accuracy.
    """
    if not (1 <= hours <= _MAX_HISTORY_HOURS):
        raise HTTPException(status_code=422, detail=f"hours must be between 1 and {_MAX_HISTORY_HOURS}")

    redis = request.app.state.redis
    cache_key = f"predictions:past:{hours}h"
    cached = await redis.get(cache_key)
    if cached:
        return JSONResponse(json.loads(cached))

    cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).replace(tzinfo=None).isoformat()
    db_path = request.app.state.db_path

    async with aiosqlite.connect(db_path) as conn:
        async with conn.execute(
            "SELECT target_time, model, predicted_mg_dl "
            "FROM prediction_steps "
            "WHERE target_time >= ? "
            "ORDER BY target_time ASC, model ASC",
            (cutoff,),
        ) as cur:
            rows = await cur.fetchall()

    # Collapse into {target_time: {model: value}} then flatten to list
    buckets: dict[str, dict[str, float]] = {}
    for target_time, model, mg_dl in rows:
        ts_z = target_time + "Z" if not target_time.endswith("Z") else target_time
        if ts_z not in buckets:
            buckets[ts_z] = {}
        buckets[ts_z][model] = round(float(mg_dl), 1)

    result = [
        {"target_time": ts, **models}
        for ts, models in sorted(buckets.items())
    ]

    await redis.set(cache_key, json.dumps(result), ttl=30)
    logger.debug("Past predictions: %d target-time buckets for %dh window", len(result), hours)
    return JSONResponse(result)


@router.get("/accuracy")
@limiter.limit("20/minute")
async def get_prediction_accuracy(request: Request, hours: int = 168) -> JSONResponse:
    """Return RMSE, MAE, MARD and Clarke Error Grid per model per horizon.

    Includes a by_version breakdown to compare base vs fine-tuned model accuracy.
    """
    if not (1 <= hours <= _MAX_ACCURACY_HOURS):
        raise HTTPException(
            status_code=422,
            detail=f"hours must be between 1 and {_MAX_ACCURACY_HOURS}",
        )

    redis = request.app.state.redis
    cache_key = f"predictions:accuracy:{hours}h"
    cached = await redis.get(cache_key)
    if cached:
        return JSONResponse(json.loads(cached))

    db_path = request.app.state.db_path
    evaluator = PredictionEvaluator(db_path)
    payload = await asyncio.to_thread(evaluator.evaluate_by_version, hours)
    payload["evaluated_at"] = datetime.now(timezone.utc).isoformat() + "Z"
    payload["hours_window"] = hours

    await redis.set(cache_key, json.dumps(payload), ttl=TTL_PREDICTIONS_ACCURACY)
    logger.debug(
        "Accuracy evaluated: %d models in overall, %d versions in by_version",
        len(payload.get("overall", {})),
        len(payload.get("by_version", {})),
    )
    return JSONResponse(payload)
