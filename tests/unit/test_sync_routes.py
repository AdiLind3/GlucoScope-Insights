# -*- coding: utf-8 -*-
"""Tests for POST /api/v1/sync/backfill and GET /api/v1/sync/coverage endpoints.

Uses TestClient with a fake lifespan that injects mock adapters.
One assertion per test.
"""
import sqlite3
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.database.connection import init_db
from src.services.data_source_base import SyncResult


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_sync_result(source: str, cgm_count: int = 10) -> SyncResult:
    return SyncResult(source=source, cgm_count=cgm_count, status="success")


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
def mock_tandem() -> AsyncMock:
    adapter = AsyncMock()
    adapter.sync.return_value = _make_sync_result("tandem", cgm_count=100)
    return adapter


@pytest.fixture()
def mock_ns() -> AsyncMock:
    adapter = AsyncMock()
    adapter.sync.return_value = _make_sync_result("nightscout", cgm_count=50)
    return adapter


@pytest.fixture(autouse=True)
def reset_rate_limits() -> Generator[None, None, None]:
    """Reset slowapi in-memory counters so rate limits do not bleed between tests."""
    from src.api.routes.sync import limiter

    limiter._storage.reset()
    yield
    limiter._storage.reset()


def _make_client(db_path: Path, mock_redis, tandem=None, ns=None) -> Generator[TestClient, None, None]:
    from src.api.main import app

    @asynccontextmanager
    async def fake_lifespan(inner_app: FastAPI) -> AsyncGenerator[None, None]:
        inner_app.state.db_path = db_path
        inner_app.state.redis = mock_redis
        inner_app.state.tandem_adapter = tandem
        inner_app.state.nightscout_adapter = ns
        inner_app.state.scheduler = MagicMock()
        yield

    original = app.router.lifespan_context
    app.router.lifespan_context = fake_lifespan
    client = TestClient(app, raise_server_exceptions=True)
    client.__enter__()
    yield client
    client.__exit__(None, None, None)
    app.router.lifespan_context = original


@pytest.fixture()
def client_no_adapters(db_path, mock_redis):
    yield from _make_client(db_path, mock_redis)


@pytest.fixture()
def client_with_tandem(db_path, mock_redis, mock_tandem):
    yield from _make_client(db_path, mock_redis, tandem=mock_tandem)


@pytest.fixture()
def client_with_both(db_path, mock_redis, mock_tandem, mock_ns):
    yield from _make_client(db_path, mock_redis, tandem=mock_tandem, ns=mock_ns)


# ---------------------------------------------------------------------------
# POST /api/v1/sync/backfill - no adapters
# ---------------------------------------------------------------------------


class TestBackfillNoAdapters:
    def test_returns_200(self, client_no_adapters) -> None:
        resp = client_no_adapters.post("/api/v1/sync/backfill")
        assert resp.status_code == 200

    def test_returns_error_status(self, client_no_adapters) -> None:
        data = client_no_adapters.post("/api/v1/sync/backfill").json()
        assert data["status"] == "error"

    def test_error_message_mentions_adapters(self, client_no_adapters) -> None:
        data = client_no_adapters.post("/api/v1/sync/backfill").json()
        assert "adapter" in data["error"].lower()


# ---------------------------------------------------------------------------
# POST /api/v1/sync/backfill - validation
# ---------------------------------------------------------------------------


class TestBackfillValidation:
    def test_days_zero_returns_error(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill?days=0").json()
        assert data["status"] == "error"

    def test_days_91_returns_error(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill?days=91").json()
        assert data["status"] == "error"

    def test_days_1_is_valid(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill?days=1").json()
        assert data["status"] == "ok"

    def test_days_90_is_valid(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill?days=90").json()
        assert data["status"] == "ok"


# ---------------------------------------------------------------------------
# POST /api/v1/sync/backfill - response shape
# ---------------------------------------------------------------------------


class TestBackfillResponseShape:
    def test_ok_status_returned(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill?days=7").json()
        assert data["status"] == "ok"

    def test_days_echoed_in_response(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill?days=7").json()
        assert data["days"] == 7

    def test_since_present_in_response(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill?days=7").json()
        assert "since" in data

    def test_since_is_approximately_7_days_ago(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill?days=7").json()
        since = datetime.fromisoformat(data["since"].replace("Z", "+00:00"))
        expected = datetime.now(timezone.utc) - timedelta(days=7)
        diff = abs((since - expected).total_seconds())
        assert diff < 5  # within 5 seconds

    def test_default_days_is_7(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill").json()
        assert data["days"] == 7

    def test_tandem_result_in_response(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill?days=7").json()
        assert "tandem" in data["results"]

    def test_nightscout_result_in_response(self, client_with_both) -> None:
        data = client_with_both.post("/api/v1/sync/backfill?days=7").json()
        assert "nightscout" in data["results"]

    def test_tandem_cgm_count_in_result(self, client_with_tandem) -> None:
        data = client_with_tandem.post("/api/v1/sync/backfill?days=7").json()
        assert data["results"]["tandem"]["cgm_count"] == 100


# ---------------------------------------------------------------------------
# POST /api/v1/sync/backfill - adapter calls
# ---------------------------------------------------------------------------


class TestBackfillAdapterCalls:
    def test_tandem_sync_called_once(self, client_with_tandem, mock_tandem) -> None:
        client_with_tandem.post("/api/v1/sync/backfill?days=7")
        assert mock_tandem.sync.call_count == 1

    def test_tandem_sync_called_with_since(self, client_with_tandem, mock_tandem) -> None:
        client_with_tandem.post("/api/v1/sync/backfill?days=7")
        _, kwargs = mock_tandem.sync.call_args
        assert "since" in kwargs

    def test_tandem_since_is_7_days_ago(self, client_with_tandem, mock_tandem) -> None:
        client_with_tandem.post("/api/v1/sync/backfill?days=7")
        _, kwargs = mock_tandem.sync.call_args
        since: datetime = kwargs["since"]
        expected = datetime.now(timezone.utc) - timedelta(days=7)
        diff = abs((since - expected).total_seconds())
        assert diff < 5

    def test_nightscout_sync_called_with_since(self, client_with_both, mock_ns) -> None:
        client_with_both.post("/api/v1/sync/backfill?days=7")
        _, kwargs = mock_ns.sync.call_args
        assert "since" in kwargs

    def test_cache_invalidated_after_backfill(self, client_with_tandem, mock_redis) -> None:
        client_with_tandem.post("/api/v1/sync/backfill?days=7")
        assert mock_redis.invalidate_pattern.called


# ---------------------------------------------------------------------------
# GET /api/v1/sync/coverage - gap detection
# ---------------------------------------------------------------------------


def _insert_cgm_on_day(db_path: Path, day: str, count: int) -> None:
    """Insert `count` CGM rows with timestamps on the given ISO date."""
    rows = [(f"{day}T{h:02d}:00:00", 100.0) for h in range(min(count, 24))]
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
            rows,
        )
        conn.commit()


class TestCoverageGapDetection:
    def test_coverage_returns_200(self, client_no_adapters) -> None:
        resp = client_no_adapters.get("/api/v1/sync/coverage")
        assert resp.status_code == 200

    def test_coverage_has_gaps_key(self, client_no_adapters) -> None:
        data = client_no_adapters.get("/api/v1/sync/coverage").json()
        assert "gaps" in data

    def test_coverage_has_coverage_key(self, client_no_adapters) -> None:
        data = client_no_adapters.get("/api/v1/sync/coverage").json()
        assert "coverage" in data

    def test_coverage_has_earliest_gap_key(self, client_no_adapters) -> None:
        data = client_no_adapters.get("/api/v1/sync/coverage").json()
        assert "earliest_gap" in data

    def test_coverage_has_recommended_backfill_days_key(self, client_no_adapters) -> None:
        data = client_no_adapters.get("/api/v1/sync/coverage").json()
        assert "recommended_backfill_days" in data

    def test_missing_day_appears_in_gaps(self, client_no_adapters, db_path) -> None:
        today = date.today().isoformat()
        _insert_cgm_on_day(db_path, today, 288)  # today is full, yesterday is absent
        data = client_no_adapters.get("/api/v1/sync/coverage?scan_days=2").json()
        statuses = {g["status"] for g in data["gaps"]}
        assert "missing" in statuses

    def test_partial_day_appears_in_gaps(self, client_no_adapters, db_path) -> None:
        today = date.today().isoformat()
        _insert_cgm_on_day(db_path, today, 10)  # only 10 readings = partial
        data = client_no_adapters.get("/api/v1/sync/coverage?scan_days=1").json()
        statuses = {g["status"] for g in data["gaps"]}
        assert "partial" in statuses

    def test_full_day_not_in_gaps(self, client_no_adapters, db_path) -> None:
        today = date.today().isoformat()
        # insert 200 rows (one per minute, spread across hours)
        rows = [(f"{today}T{h:02d}:{m:02d}:00", 100.0) for h in range(24) for m in range(0, 60, 7)][:200]
        with sqlite3.connect(db_path) as conn:
            conn.executemany(
                "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)", rows
            )
            conn.commit()
        data = client_no_adapters.get("/api/v1/sync/coverage?scan_days=1").json()
        assert all(g["date"] != today for g in data["gaps"])

    def test_earliest_gap_is_oldest_missing_date(self, client_no_adapters, db_path) -> None:
        today = date.today()
        _insert_cgm_on_day(db_path, today.isoformat(), 288)  # today full, 2 days ago missing
        data = client_no_adapters.get("/api/v1/sync/coverage?scan_days=3").json()
        gap_dates = [g["date"] for g in data["gaps"]]
        assert data["earliest_gap"] == min(gap_dates)

    def test_recommended_backfill_covers_earliest_gap(self, client_no_adapters, db_path) -> None:
        today = date.today()
        yesterday = (today - timedelta(days=1)).isoformat()
        _insert_cgm_on_day(db_path, today.isoformat(), 288)  # today full, yesterday missing
        data = client_no_adapters.get("/api/v1/sync/coverage?scan_days=3").json()
        assert data["recommended_backfill_days"] >= 1

    def test_gap_entry_has_date_field(self, client_no_adapters) -> None:
        data = client_no_adapters.get("/api/v1/sync/coverage?scan_days=1").json()
        if data["gaps"]:
            assert "date" in data["gaps"][0]

    def test_gap_entry_has_cgm_readings_field(self, client_no_adapters) -> None:
        data = client_no_adapters.get("/api/v1/sync/coverage?scan_days=1").json()
        if data["gaps"]:
            assert "cgm_readings" in data["gaps"][0]
