# -*- coding: utf-8 -*-
import asyncio
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.api.routes.predictions import router
from src.database.connection import init_db


def _ts(minutes_from_now: int = 0) -> str:
    t = datetime.now(tz=timezone.utc) + timedelta(minutes=minutes_from_now)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _setup_db(db_path) -> None:
    """Create schema and insert a matched prediction/CGM pair at h15 horizon."""
    init_db(db_path)
    predicted_at = _ts(-15)
    target_time = _ts(0)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO prediction_steps "
            "(predicted_at, target_time, model, predicted_mg_dl, model_version) "
            "VALUES (?, ?, 'ensemble', 130.0, 'base')",
            (predicted_at, target_time),
        )
        conn.execute(
            "INSERT INTO cgm_readings (timestamp, glucose_mg_dl, source) VALUES (?, 120.0, 'test')",
            (target_time,),
        )
        conn.commit()


def _make_app(db_path) -> FastAPI:
    @asynccontextmanager
    async def fake_lifespan(app: FastAPI):
        app.state.db_path = str(db_path)
        app.state.redis = AsyncMock()
        app.state.redis.get.return_value = None
        app.state.redis.set = AsyncMock()
        yield

    app = FastAPI(lifespan=fake_lifespan)
    app.state.limiter = Limiter(key_func=get_remote_address)
    app.include_router(router, prefix="/api/v1/predictions")
    return app


@pytest.fixture()
def client(tmp_path):
    db_path = tmp_path / "test.db"
    _setup_db(db_path)
    with TestClient(_make_app(db_path)) as c:
        yield c


def test_accuracy_returns_200(client):
    response = client.get("/api/v1/predictions/accuracy?hours=1")
    assert response.status_code == 200


def test_accuracy_has_overall_key(client):
    data = client.get("/api/v1/predictions/accuracy?hours=1").json()
    assert "overall" in data


def test_accuracy_has_by_version_key(client):
    data = client.get("/api/v1/predictions/accuracy?hours=1").json()
    assert "by_version" in data


def test_accuracy_hours_too_low_returns_422(client):
    response = client.get("/api/v1/predictions/accuracy?hours=0")
    assert response.status_code == 422


def test_accuracy_hours_too_high_returns_422(client):
    response = client.get("/api/v1/predictions/accuracy?hours=721")
    assert response.status_code == 422


def test_accuracy_by_version_contains_base(client):
    data = client.get("/api/v1/predictions/accuracy?hours=1").json()
    assert "base" in data["by_version"]


def test_accuracy_by_version_finetuned_empty_when_no_data(client):
    data = client.get("/api/v1/predictions/accuracy?hours=1").json()
    assert "finetuned-v1" not in data["by_version"]
