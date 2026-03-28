# -*- coding: utf-8 -*-
import json
import sqlite3
import pytest
import aiosqlite
from datetime import datetime, timedelta, timezone
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.database.connection import init_db
from src.api.routes.meals import router as meals_router
from src.services.carb_estimator import CarbEstimateResult, FoodItemResult


@pytest.mark.asyncio
async def test_meal_logs_table_exists(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        async with db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='meal_logs'"
        ) as cur:
            row = await cur.fetchone()
    assert row is not None


@pytest.mark.asyncio
async def test_meal_logs_has_foods_json_column(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        async with db.execute("PRAGMA table_info(meal_logs)") as cur:
            columns = [row[1] async for row in cur]
    assert "foods_json" in columns


@pytest.mark.asyncio
async def test_meal_logs_required_columns_present(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        async with db.execute("PRAGMA table_info(meal_logs)") as cur:
            columns = [row[1] async for row in cur]
    assert "logged_at" in columns


@pytest.mark.asyncio
async def test_meal_logs_source_column_present(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        async with db.execute("PRAGMA table_info(meal_logs)") as cur:
            columns = [row[1] async for row in cur]
    assert "source" in columns


@pytest.mark.asyncio
async def test_meal_logs_total_carbs_round_trips(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "INSERT INTO meal_logs (logged_at, total_carbs_g, source, foods_json) VALUES (?, ?, ?, ?)",
            ("2026-01-01T12:00:00+00:00", 43.1, "manual", "[]"),
        )
        await db.commit()
        async with db.execute("SELECT total_carbs_g FROM meal_logs") as cur:
            row = await cur.fetchone()
    assert row[0] == 43.1


@pytest.mark.asyncio
async def test_meal_logs_photo_data_nullable(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "INSERT INTO meal_logs (logged_at, total_carbs_g, source, foods_json, photo_data) VALUES (?, ?, ?, ?, ?)",
            ("2026-01-01T12:00:00+00:00", 43.1, "manual", "[]", None),
        )
        await db.commit()
    # no exception = photo_data is nullable
    assert True


# --- Route tests ---


def _make_app(db_path: str) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db_path = db_path
        app.state.redis = MagicMock()
        app.state.settings = MagicMock(
            gemini_api_key=None, usda_api_key=None, meal_estimation_tier="auto"
        )
        yield

    app = FastAPI(lifespan=lifespan)
    app.include_router(meals_router, prefix="/api/v1/meals")
    return app


def _fixed_estimate() -> CarbEstimateResult:
    return CarbEstimateResult(
        items=[FoodItemResult(name="rice", grams=150.0, carbs_per_100g=28.7, carbs_g=43.1)],
        total_carbs_g=43.1,
        confidence="medium",
        source="tier1_moondream",
    )


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "test.db")
    init_db(path)
    return path


def test_analyze_returns_food_items(db_path: str) -> None:
    with patch("src.api.routes.meals.estimate", AsyncMock(return_value=_fixed_estimate())):
        with TestClient(_make_app(db_path)) as c:
            resp = c.post("/api/v1/meals/analyze", json={"photo_b64": "aW1hZ2U="})
    assert resp.status_code == 200


def test_analyze_returns_correct_total_carbs(db_path: str) -> None:
    with patch("src.api.routes.meals.estimate", AsyncMock(return_value=_fixed_estimate())):
        with TestClient(_make_app(db_path)) as c:
            resp = c.post("/api/v1/meals/analyze", json={"photo_b64": "aW1hZ2U="})
    assert resp.json()["total_carbs_g"] == 43.1


def test_analyze_missing_photo_returns_422(db_path: str) -> None:
    with TestClient(_make_app(db_path)) as c:
        resp = c.post("/api/v1/meals/analyze", json={})
    assert resp.status_code == 422


def test_save_meal_returns_200(db_path: str) -> None:
    payload = {
        "total_carbs_g": 43.1,
        "foods": [{"name": "rice", "grams": 150.0, "carbs_per_100g": 28.7, "carbs_g": 43.1}],
    }
    with TestClient(_make_app(db_path)) as c:
        resp = c.post("/api/v1/meals/", json=payload)
    assert resp.status_code == 200


def test_save_meal_returns_id(db_path: str) -> None:
    payload = {
        "total_carbs_g": 43.1,
        "foods": [{"name": "rice", "grams": 150.0, "carbs_per_100g": 28.7, "carbs_g": 43.1}],
    }
    with TestClient(_make_app(db_path)) as c:
        resp = c.post("/api/v1/meals/", json=payload)
    assert "id" in resp.json()


def test_list_meals_returns_saved_meal(db_path: str) -> None:
    payload = {
        "total_carbs_g": 55.0,
        "foods": [{"name": "pasta", "grams": 200.0, "carbs_per_100g": 30.9, "carbs_g": 61.8}],
    }
    with TestClient(_make_app(db_path)) as c:
        c.post("/api/v1/meals/", json=payload)
        resp = c.get("/api/v1/meals/")
    assert len(resp.json()) == 1


def test_list_meals_excludes_old_entries(db_path: str) -> None:
    old_date = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO meal_logs (logged_at, total_carbs_g, source, confidence, foods_json) "
            "VALUES (?, 40.0, 'manual', 'high', '[]')",
            (old_date,),
        )
        conn.commit()
    with TestClient(_make_app(db_path)) as c:
        resp = c.get("/api/v1/meals/")
    assert len(resp.json()) == 0


def test_foods_json_round_trips_correctly(db_path: str) -> None:
    payload = {
        "total_carbs_g": 43.1,
        "foods": [{"name": "rice", "grams": 150.0, "carbs_per_100g": 28.7, "carbs_g": 43.1}],
    }
    with TestClient(_make_app(db_path)) as c:
        c.post("/api/v1/meals/", json=payload)
        resp = c.get("/api/v1/meals/")
    assert resp.json()[0]["foods"][0]["name"] == "rice"
