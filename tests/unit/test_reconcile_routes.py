# -*- coding: utf-8 -*-
"""Tests for GET /api/v1/reconcile/* endpoints.

Uses TestClient with a fake lifespan and mocked NS fetch functions.
One assertion per test.
"""
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.database.connection import init_db


@pytest.fixture(autouse=True)
def reset_rate_limits() -> None:
    """Reset slowapi in-memory storage between tests so rate limits don't accumulate.

    The reconcile.py limiter is a separate Limiter instance from main.py.
    It tracks its hits in its own MemoryStorage — we reset it here.
    """
    from src.api.routes.reconcile import limiter

    limiter._storage.reset()
    yield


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


def _cgm_rows(count: int, base_val: float = 120.0) -> list[tuple[str, float]]:
    now = datetime.now(timezone.utc)
    return [
        ((now - timedelta(minutes=i * 5)).strftime("%Y-%m-%dT%H:%M:%S"), base_val + (i % 10))
        for i in range(count)
    ]


def _rec_list(count: int, base_val: float = 120.0) -> list[dict]:
    now = datetime.now(timezone.utc)
    return [
        {
            "timestamp": (now - timedelta(minutes=i * 5)).strftime("%Y-%m-%dT%H:%M:%S"),
            "glucose_mg_dl": base_val + (i % 10),
        }
        for i in range(count)
    ]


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
def mock_ns_adapter() -> MagicMock:
    adapter = MagicMock()
    adapter.is_configured.return_value = True
    return adapter


@pytest.fixture()
def api_client_with_ns(db_path: Path, mock_redis: AsyncMock, mock_ns_adapter: MagicMock):
    """TestClient with NS adapter configured and 50 CGM rows pre-loaded."""
    _insert_cgm(db_path, _cgm_rows(50))

    from src.api.main import app

    @asynccontextmanager
    async def fake_lifespan(inner_app):
        inner_app.state.db_path = db_path
        inner_app.state.redis = mock_redis
        inner_app.state.nightscout_adapter = mock_ns_adapter
        inner_app.state.tandem_adapter = None
        inner_app.state.scheduler = MagicMock()
        yield

    original = app.router.lifespan_context
    app.router.lifespan_context = fake_lifespan
    try:
        with TestClient(app, raise_server_exceptions=True) as client:
            yield client
    finally:
        app.router.lifespan_context = original


@pytest.fixture()
def api_client_no_ns(db_path: Path, mock_redis: AsyncMock):
    """TestClient with NS adapter NOT configured."""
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
            yield client
    finally:
        app.router.lifespan_context = original


_NS_RECORDS = _rec_list(50)
_LOCAL_RECORDS = _rec_list(50)


# ---------------------------------------------------------------------------
# TestReconcileCgmRoute
# ---------------------------------------------------------------------------


class TestReconcileCgmRoute:
    def test_returns_200_for_valid_days(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/cgm?days=7")
        assert resp.status_code == 200

    def test_returns_422_for_invalid_days(self, api_client_with_ns) -> None:
        resp = api_client_with_ns.get("/api/v1/reconcile/cgm?days=5")
        assert resp.status_code == 422

    def test_returns_503_when_ns_not_configured(self, api_client_no_ns) -> None:
        resp = api_client_no_ns.get("/api/v1/reconcile/cgm?days=7")
        assert resp.status_code == 503

    def test_response_has_total_ns_key(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/cgm?days=7")
        assert "total_ns" in resp.json()

    def test_response_has_coverage_pct_key(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/cgm?days=7")
        assert "coverage_pct" in resp.json()

    def test_response_has_duplicate_candidates_key(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/cgm?days=7")
        assert "duplicate_candidates" in resp.json()

    def test_response_has_missing_in_local_key(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/cgm?days=7")
        assert "missing_in_local" in resp.json()

    def test_total_ns_matches_mocked_records_count(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/cgm?days=7")
        assert resp.json()["total_ns"] == len(_NS_RECORDS)


# ---------------------------------------------------------------------------
# TestReconcileMetricsRoute
# ---------------------------------------------------------------------------


class TestReconcileMetricsRoute:
    def test_returns_200_for_valid_days(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/metrics?days=30")
        assert resp.status_code == 200

    def test_returns_422_for_invalid_days(self, api_client_with_ns) -> None:
        resp = api_client_with_ns.get("/api/v1/reconcile/metrics?days=15")
        assert resp.status_code == 422

    def test_response_has_deltas_key(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/metrics?days=30")
        assert "deltas" in resp.json()

    def test_deltas_is_list(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/metrics?days=30")
        assert isinstance(resp.json()["deltas"], list)

    def test_deltas_contains_eight_entries(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/metrics?days=30")
        assert len(resp.json()["deltas"]) == 8

    def test_returns_503_when_ns_not_configured(self, api_client_no_ns) -> None:
        resp = api_client_no_ns.get("/api/v1/reconcile/metrics?days=30")
        assert resp.status_code == 503


# ---------------------------------------------------------------------------
# TestReconcileReportRoute
# ---------------------------------------------------------------------------


class TestReconcileReportRoute:
    def test_returns_200_for_valid_days(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/report?days=7")
        assert resp.status_code == 200

    def test_response_has_cgm_key(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/report?days=7")
        assert "cgm" in resp.json()

    def test_response_has_metrics_key(self, api_client_with_ns) -> None:
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            resp = api_client_with_ns.get("/api/v1/reconcile/report?days=7")
        assert "metrics" in resp.json()

    def test_returns_422_for_invalid_days(self, api_client_with_ns) -> None:
        resp = api_client_with_ns.get("/api/v1/reconcile/report?days=3")
        assert resp.status_code == 422

    def test_returns_503_when_ns_not_configured(self, api_client_no_ns) -> None:
        resp = api_client_no_ns.get("/api/v1/reconcile/report?days=7")
        assert resp.status_code == 503

    def test_ns_fetch_called_once_not_twice(self, api_client_with_ns) -> None:
        """Report endpoint must fetch NS data once and share it (not call twice)."""
        with patch("src.api.routes.reconcile.fetch_ns_cgm", new_callable=AsyncMock) as mock_ns, \
             patch("src.api.routes.reconcile.fetch_local_cgm", new_callable=AsyncMock) as mock_local:
            mock_ns.return_value = _NS_RECORDS
            mock_local.return_value = _LOCAL_RECORDS
            api_client_with_ns.get("/api/v1/reconcile/report?days=7")
        assert mock_ns.call_count == 1
