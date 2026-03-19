# -*- coding: utf-8 -*-
"""Tests for GET /api/v1/metrics/* endpoints.

Uses TestClient with a fake lifespan and temp SQLite DB.
One assertion per test.
"""
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from src.database.connection import init_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _insert_cgm(db_path: Path, rows: list[tuple[str, float]]) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
            rows,
        )
        conn.commit()


def _cgm_rows_for_days(days: int, bg: float = 120.0) -> list[tuple[str, float]]:
    """Generate one reading per 5-min slot over the last N days."""
    now = datetime.now(timezone.utc)
    rows = []
    for i in range(days * 288):  # 288 readings/day
        ts = now - timedelta(minutes=i * 5)
        rows.append((ts.isoformat(), bg))
    return rows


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


@pytest.fixture()
def api_client_with_data(db_path: Path, mock_redis: AsyncMock):
    """TestClient with 14 days of CGM readings pre-loaded."""
    _insert_cgm(db_path, _cgm_rows_for_days(14, bg=120.0))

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
# GET /api/v1/metrics/summary
# ---------------------------------------------------------------------------


class TestMetricsSummary:
    def test_metrics_summary_returns_200(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        response = client.get("/api/v1/metrics/summary?days=14")
        assert response.status_code == 200

    def test_metrics_summary_has_tir_pct_key(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/summary?days=14").json()
        assert "tir_pct" in data

    def test_metrics_summary_has_gmi_pct_key(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/summary?days=14").json()
        assert "gmi_pct" in data

    def test_metrics_summary_has_cv_pct_key(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/summary?days=14").json()
        assert "cv_pct" in data

    def test_metrics_summary_has_gri_key(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/summary?days=14").json()
        assert "gri" in data

    def test_metrics_summary_has_period_days_key(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/summary?days=14").json()
        assert "period_days" in data

    def test_metrics_summary_invalid_days_returns_422(self, api_client) -> None:
        client, _ = api_client
        response = client.get("/api/v1/metrics/summary?days=15")
        assert response.status_code == 422

    def test_metrics_summary_default_days_is_14(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/summary").json()
        assert data["period_days"] == 14

    def test_metrics_summary_accepts_7_days(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        response = client.get("/api/v1/metrics/summary?days=7")
        assert response.status_code == 200

    def test_metrics_summary_accepts_90_days(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        response = client.get("/api/v1/metrics/summary?days=90")
        assert response.status_code == 200


# ---------------------------------------------------------------------------
# GET /api/v1/metrics/agp
# ---------------------------------------------------------------------------


class TestMetricsAgp:
    def test_agp_returns_200(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        response = client.get("/api/v1/metrics/agp?days=14")
        assert response.status_code == 200

    def test_agp_returns_list(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/agp?days=14").json()
        assert isinstance(data, list)

    def test_agp_slots_have_median_key(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/agp?days=14").json()
        assert len(data) > 0 and "median" in data[0]


# ---------------------------------------------------------------------------
# GET /api/v1/metrics/patterns
# ---------------------------------------------------------------------------


class TestMetricsPatterns:
    def test_patterns_returns_200(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        response = client.get("/api/v1/metrics/patterns?days=30")
        assert response.status_code == 200

    def test_patterns_response_has_dawn_key(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/patterns?days=30").json()
        assert "dawn_phenomenon" in data

    def test_patterns_response_has_nocturnal_hypo_key(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/patterns?days=30").json()
        assert "nocturnal_hypo" in data


# ---------------------------------------------------------------------------
# GET /api/v1/metrics/daily-totals
# ---------------------------------------------------------------------------


class TestMetricsDailyTotals:
    def test_daily_totals_returns_200(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        response = client.get("/api/v1/metrics/daily-totals?days=7")
        assert response.status_code == 200

    def test_daily_totals_returns_list(self, api_client_with_data) -> None:
        client, _ = api_client_with_data
        data = client.get("/api/v1/metrics/daily-totals?days=7").json()
        assert isinstance(data, list)
