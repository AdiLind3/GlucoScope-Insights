# -*- coding: utf-8 -*-
"""Prediction routes: next-hour glucose forecast with uncertainty bands."""
import asyncio
import json
import logging
from datetime import datetime

import aiosqlite
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config.constants import TTL_PREDICTIONS

logger = logging.getLogger(__name__)
router = APIRouter()
limiter = Limiter(key_func=get_remote_address)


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
    }

    await redis.set(cache_key, json.dumps(payload), ttl=TTL_PREDICTIONS)
    logger.info(
        "Prediction: p15=%.1f p60=%.1f band=[%.1f, %.1f]",
        result.p15, result.p60, result.lower_band, result.upper_band,
    )
    return JSONResponse(payload)
