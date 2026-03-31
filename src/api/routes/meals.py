# -*- coding: utf-8 -*-
"""Meal logging endpoints: analyze photo, save meal, list history."""
import base64
import json
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from src.database.connection import get_async_connection
from src.services.carb_estimator import estimate

logger = logging.getLogger(__name__)

router = APIRouter()


class FoodAnalysisItem(BaseModel):
    """Food item returned from /analyze — all fields present from AI."""
    name: str
    grams: float
    carbs_per_100g: float
    carbs_g: float


class MealFood(BaseModel):
    """Food item as stored — grams/carbs_per_100g optional for manually entered items."""
    name: str
    carbs: float
    grams: float | None = None
    carbs_per_100g: float | None = None
    source: str | None = None


class CarbEstimateOut(BaseModel):
    items: list[FoodAnalysisItem]
    total_carbs_g: float
    confidence: str
    source: str


class AnalyzeRequest(BaseModel):
    photo_b64: str


class MealLogIn(BaseModel):
    total_carbs_g: float
    foods: list[MealFood]
    notes: str | None = None
    photo_data: str | None = None
    source: str = "manual"
    confidence: str | None = None


class MealLogOut(BaseModel):
    id: int
    logged_at: str
    total_carbs_g: float
    source: str
    confidence: str | None
    foods: list[MealFood]
    notes: str | None


@router.post("/analyze", response_model=CarbEstimateOut)
async def analyze_meal_photo(request: Request, body: AnalyzeRequest) -> CarbEstimateOut:
    raw_b64 = body.photo_b64.split(",", 1)[-1]
    try:
        image_bytes = base64.b64decode(raw_b64, validate=True)
    except Exception:
        raise HTTPException(status_code=422, detail="Invalid base64 image data")
    settings = request.app.state.settings
    redis = request.app.state.redis
    try:
        result = await estimate(image_bytes, redis, settings)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("Carb estimation failed: %s", exc)
        raise HTTPException(status_code=500, detail="Estimation failed")
    logger.info("Analyzed meal photo: %.1fg carbs via %s", result.total_carbs_g, result.source)
    return CarbEstimateOut(
        items=[FoodAnalysisItem(**item.model_dump()) for item in result.items],
        total_carbs_g=result.total_carbs_g,
        confidence=result.confidence,
        source=result.source,
    )


@router.post("/", response_model=MealLogOut)
async def save_meal_log(request: Request, body: MealLogIn) -> MealLogOut:
    db_path = request.app.state.db_path
    logged_at = datetime.now(timezone.utc).isoformat()
    foods_json = json.dumps([f.model_dump() for f in body.foods])
    async with get_async_connection(db_path) as db:
        cur = await db.execute(
            "INSERT INTO meal_logs (logged_at, total_carbs_g, source, confidence, foods_json, photo_data, notes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (logged_at, body.total_carbs_g, body.source, body.confidence, foods_json, body.photo_data, body.notes),
        )
        row_id = cur.lastrowid
    logger.info("Saved meal log id=%s total_carbs=%.1fg", row_id, body.total_carbs_g)
    return MealLogOut(
        id=row_id,
        logged_at=logged_at,
        total_carbs_g=body.total_carbs_g,
        source=body.source,
        confidence=body.confidence,
        foods=body.foods,
        notes=body.notes,
    )


@router.get("/", response_model=list[MealLogOut])
async def list_meal_logs(request: Request) -> list[MealLogOut]:
    db_path = request.app.state.db_path
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    async with get_async_connection(db_path) as db:
        async with db.execute(
            "SELECT * FROM meal_logs WHERE logged_at >= ? ORDER BY logged_at DESC",
            (cutoff,),
        ) as cur:
            rows = await cur.fetchall()
    return [
        MealLogOut(
            id=row["id"],
            logged_at=row["logged_at"],
            total_carbs_g=row["total_carbs_g"],
            source=row["source"],
            confidence=row["confidence"],
            foods=[MealFood(**item) for item in json.loads(row["foods_json"])],
            notes=row["notes"],
        )
        for row in rows
    ]
