# -*- coding: utf-8 -*-
"""Tests for GET /api/v1/glucose/* and /api/v1/live/* endpoints.

Uses TestClient with a fake lifespan that injects a temp SQLite DB and mock Redis.
One assertion per test.
"""
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.database.connection import init_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _insert_cgm(db_path: Path, rows: list[tuple[str, float]]) -> None:
    """Insert (iso_timestamp, glucose_mg_dl) rows into cgm_readings."""
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
            rows,
        )
        conn.commit()


def _insert_bolus(db_path: Path, rows: list[tuple[str, float, float]]) -> None:
    """Insert (iso_timestamp, insulin_total, carbs_g) rows into bolus_events."""
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO bolus_events (timestamp, insulin_total, carbs_g, completion_status) "
            "VALUES (?, ?, ?, 'Completed')",
            rows,
        )
        conn.commit()


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    init_db(path)
    return path


@pytest.fixture()
def mock_redis() -> AsyncMock:
    r = AsyncMock()
    r.ping.return_value = True
    r.get.return_value = None
    r.set = AsyncMock()
    r.invalidate_pattern = AsyncMock()
    return r


@pytest.fixture()
def api_client(db_path: Path, mock_redis: AsyncMock):
    from src.api.main import app

    @asynccontextmanager
    async def fake_lifespan(inner_app):
        inner_app.state.db_path = db_path
        inner_app.state.redis = mock_redis
        inner_app.state.nightscout_adapter = None
        inner_app.state.tandem_adapter = None
        inner_app.state.scheduler = MagicMock()
        yield

    original = app.router.lifespan_context
    app.router.lifespan_context = fake_lifespan
    try:
        with TestClient(app, raise_server_exceptions=True) as client:
            yield client, app
    finally:
        app.router.lifespan_context = original


# ---------------------------------------------------------------------------
# GET /api/v1/glucose/current
# ---------------------------------------------------------------------------


class TestCurrentGlucose:
    def test_current_glucose_returns_200(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        _insert_cgm(db_path, [(now.isoformat(), 142.0)])
        client, _ = api_client
        response = client.get("/api/v1/glucose/current")
        assert response.status_code == 200

    def test_current_glucose_returns_404_when_no_data(self, api_client) -> None:
        client, _ = api_client
        response = client.get("/api/v1/glucose/current")
        assert response.status_code == 404

    def test_current_glucose_has_glucose_mg_dl_key(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        _insert_cgm(db_path, [(now.isoformat(), 142.0)])
        client, _ = api_client
        data = client.get("/api/v1/glucose/current").json()
        assert "glucose_mg_dl" in data

    def test_current_glucose_has_trend_key(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        _insert_cgm(db_path, [(now.isoformat(), 142.0)])
        client, _ = api_client
        data = client.get("/api/v1/glucose/current").json()
        assert "trend" in data

    def test_trend_rising_when_glucose_increasing(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        prev = now - timedelta(minutes=5)
        # 130 -> 150 in 5 min = +4.0 mg/dL/min > 1.0
        _insert_cgm(db_path, [(prev.isoformat(), 130.0), (now.isoformat(), 150.0)])
        client, _ = api_client
        data = client.get("/api/v1/glucose/current").json()
        assert data["trend"] == "rising"

    def test_trend_falling_when_glucose_decreasing(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        prev = now - timedelta(minutes=5)
        # 150 -> 130 in 5 min = -4.0 mg/dL/min < -1.0
        _insert_cgm(db_path, [(prev.isoformat(), 150.0), (now.isoformat(), 130.0)])
        client, _ = api_client
        data = client.get("/api/v1/glucose/current").json()
        assert data["trend"] == "falling"

    def test_trend_stable_when_glucose_flat(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        prev = now - timedelta(minutes=5)
        _insert_cgm(db_path, [(prev.isoformat(), 140.0), (now.isoformat(), 141.0)])
        client, _ = api_client
        data = client.get("/api/v1/glucose/current").json()
        assert data["trend"] == "stable"


# ---------------------------------------------------------------------------
# GET /api/v1/glucose/history
# ---------------------------------------------------------------------------


class TestGlucoseHistory:
    def test_history_returns_200(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        _insert_cgm(db_path, [(now.isoformat(), 120.0)])
        client, _ = api_client
        response = client.get("/api/v1/glucose/history?hours=3")
        assert response.status_code == 200

    def test_history_returns_list(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        _insert_cgm(db_path, [(now.isoformat(), 120.0)])
        client, _ = api_client
        data = client.get("/api/v1/glucose/history?hours=3").json()
        assert isinstance(data, list)

    def test_history_invalid_hours_returns_422(self, api_client) -> None:
        client, _ = api_client
        response = client.get("/api/v1/glucose/history?hours=9999")
        assert response.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/v1/live/status
# ---------------------------------------------------------------------------


class TestLiveStatus:
    def test_live_status_returns_200(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        _insert_cgm(db_path, [(now.isoformat(), 142.0)])
        client, _ = api_client
        response = client.get("/api/v1/live/status")
        assert response.status_code == 200

    def test_live_status_has_iob_units_key(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        _insert_cgm(db_path, [(now.isoformat(), 142.0)])
        client, _ = api_client
        data = client.get("/api/v1/live/status").json()
        assert "iob_units" in data

    def test_live_status_has_cob_grams_key(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        _insert_cgm(db_path, [(now.isoformat(), 142.0)])
        client, _ = api_client
        data = client.get("/api/v1/live/status").json()
        assert "cob_grams" in data

    def test_live_iob_zero_with_no_recent_boluses(self, api_client, db_path) -> None:
        now = datetime.now(timezone.utc)
        _insert_cgm(db_path, [(now.isoformat(), 142.0)])
        client, _ = api_client
        data = client.get("/api/v1/live/status").json()
        assert data["iob_units"] == 0.0

    def test_live_status_returns_404_when_no_glucose(self, api_client) -> None:
        client, _ = api_client
        response = client.get("/api/v1/live/status")
        assert response.status_code == 404


# ---------------------------------------------------------------------------
# GET /api/v1/live/iob-curve
# ---------------------------------------------------------------------------


class TestLiveIobCurve:
    def test_iob_curve_returns_200(self, api_client) -> None:
        client, _ = api_client
        response = client.get("/api/v1/live/iob-curve")
        assert response.status_code == 200

    def test_iob_curve_returns_list(self, api_client) -> None:
        client, _ = api_client
        data = client.get("/api/v1/live/iob-curve").json()
        assert isinstance(data, list)
