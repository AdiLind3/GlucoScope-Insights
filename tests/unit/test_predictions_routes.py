# -*- coding: utf-8 -*-
import asyncio
import json
import pytest
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import aiosqlite
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.api.routes.predictions import router
from src.services.glucose_predictor import EnsemblePredictor, PredictionResult


def _mock_result() -> PredictionResult:
    return PredictionResult(
        p15=118.0, p30=121.0, p60=125.0, p180=115.0,
        lower_band=110.0, upper_band=135.0,
        steps_5min=[118.0 + i for i in range(12)],
    )


async def _setup_db(db_path: str) -> None:
    async with aiosqlite.connect(db_path) as db:
        await db.execute("""
            CREATE TABLE cgm_readings (
                id INTEGER PRIMARY KEY,
                timestamp TEXT NOT NULL,
                glucose_mg_dl REAL NOT NULL,
                source TEXT
            )
        """)
        t0 = datetime(2026, 1, 1, 8, 0)
        for i in range(60):
            ts = (t0 + timedelta(minutes=5 * i)).isoformat()
            await db.execute(
                "INSERT INTO cgm_readings (timestamp, glucose_mg_dl, source) VALUES (?,?,?)",
                (ts, 120.0 + i * 0.5, "test"),
            )
        await db.commit()


def _make_app(db_path: str, mock_predictor: MagicMock) -> FastAPI:
    @asynccontextmanager
    async def fake_lifespan(app: FastAPI):
        app.state.db_path = db_path
        app.state.redis = AsyncMock()
        app.state.redis.get.return_value = None
        app.state.redis.set = AsyncMock()
        app.state.predictor = mock_predictor
        yield

    app = FastAPI(lifespan=fake_lifespan)
    limiter = Limiter(key_func=get_remote_address)
    app.state.limiter = limiter
    app.include_router(router, prefix="/api/v1/predictions")
    return app


@pytest.fixture
def client(tmp_path):
    db_path = str(tmp_path / "test.db")
    asyncio.run(_setup_db(db_path))
    mock_predictor = MagicMock(spec=EnsemblePredictor)
    mock_predictor._ridge_rf = MagicMock()
    mock_predictor._ridge_rf._is_trained = True
    mock_predictor.predict.return_value = _mock_result()
    with TestClient(_make_app(db_path, mock_predictor)) as c:
        yield c


def test_next_hour_returns_200(client):
    response = client.get("/api/v1/predictions/next-hour")
    assert response.status_code == 200


def test_next_hour_has_p15_key(client):
    data = client.get("/api/v1/predictions/next-hour").json()
    assert "p15_mg_dl" in data


def test_next_hour_has_p60_key(client):
    data = client.get("/api/v1/predictions/next-hour").json()
    assert "p60_mg_dl" in data


def test_next_hour_has_lower_band(client):
    data = client.get("/api/v1/predictions/next-hour").json()
    assert "lower_band_mg_dl" in data


def test_next_hour_has_steps_5min(client):
    data = client.get("/api/v1/predictions/next-hour").json()
    assert "steps_5min" in data


def test_next_hour_steps_5min_has_12_entries(client):
    data = client.get("/api/v1/predictions/next-hour").json()
    assert len(data["steps_5min"]) == 12


def test_next_hour_returns_cached_response(tmp_path):
    db_path = str(tmp_path / "test.db")
    asyncio.run(_setup_db(db_path))
    mock_predictor = MagicMock(spec=EnsemblePredictor)
    mock_predictor._ridge_rf = MagicMock()
    mock_predictor._ridge_rf._is_trained = True
    cached_payload = json.dumps({
        "p15_mg_dl": 99.0, "p30_mg_dl": 100.0, "p60_mg_dl": 101.0,
        "p180_mg_dl": 102.0, "lower_band_mg_dl": 90.0, "upper_band_mg_dl": 110.0,
        "steps_5min": [], "predicted_at": "2026-01-01T08:00:00",
    })
    app = _make_app(db_path, mock_predictor)

    @asynccontextmanager
    async def patched_lifespan(a: FastAPI):
        a.state.db_path = db_path
        a.state.redis = AsyncMock()
        a.state.redis.get.return_value = cached_payload.encode()
        a.state.redis.set = AsyncMock()
        a.state.predictor = mock_predictor
        yield

    app.router.lifespan_context = patched_lifespan
    with TestClient(app) as c:
        data = c.get("/api/v1/predictions/next-hour").json()
    assert data["p15_mg_dl"] == pytest.approx(99.0)


def test_next_hour_returns_503_when_model_not_trained(tmp_path):
    db_path = str(tmp_path / "test.db")
    asyncio.run(_setup_db(db_path))
    mock_predictor = MagicMock(spec=EnsemblePredictor)
    mock_predictor._ridge_rf = MagicMock()
    mock_predictor._ridge_rf._is_trained = False
    with TestClient(_make_app(db_path, mock_predictor)) as c:
        response = c.get("/api/v1/predictions/next-hour")
    assert response.status_code == 503


def test_next_hour_returns_404_when_no_readings(tmp_path):
    db_path = str(tmp_path / "empty.db")
    # Create DB with empty cgm_readings table
    async def _setup_empty_db(path: str) -> None:
        async with aiosqlite.connect(path) as db:
            await db.execute("""
                CREATE TABLE cgm_readings (
                    id INTEGER PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    glucose_mg_dl REAL NOT NULL,
                    source TEXT
                )
            """)
            await db.commit()
    asyncio.run(_setup_empty_db(db_path))
    mock_predictor = MagicMock(spec=EnsemblePredictor)
    mock_predictor._ridge_rf = MagicMock()
    mock_predictor._ridge_rf._is_trained = True
    with TestClient(_make_app(db_path, mock_predictor)) as c:
        response = c.get("/api/v1/predictions/next-hour")
    assert response.status_code == 404
