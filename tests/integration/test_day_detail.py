# -*- coding: utf-8 -*-
"""TDD tests for GET /api/v1/glucose/day/{date} and /day/{date}/iob."""
import json
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from src.database.connection import init_db


def _insert_cgm(db_path: Path, rows: list[tuple[str, float]]) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)", rows)
        conn.commit()


def _insert_bolus(db_path: Path, rows: list[tuple]) -> None:
    # (timestamp, insulin_total, insulin_food, insulin_correction, carbs_g)
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO bolus_events "
            "(timestamp, insulin_total, insulin_food, insulin_correction, carbs_g, "
            "bolus_type, delivery_method, completion_status) "
            "VALUES (?, ?, ?, ?, ?, 'Food+Correction', 'Standard', 'Completed')", rows)
        conn.commit()


def _insert_basal(db_path: Path, rows: list[tuple]) -> None:
    # (timestamp, basal_rate, duration_mins, basal_type)
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO basal_events "
            "(timestamp, basal_rate, duration_mins, basal_type, source) "
            "VALUES (?, ?, ?, ?, 'test')", rows)
        conn.commit()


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


DATE = "2026-03-21"
TS = "2026-03-21T10:00:00"


class TestDayDetail:
    def test_returns_200_when_data_exists(self, api_client, db_path) -> None:
        _insert_cgm(db_path, [(TS, 120.0)])
        client, _ = api_client
        assert client.get(f"/api/v1/glucose/day/{DATE}").status_code == 200

    def test_returns_404_when_no_cgm_data(self, api_client) -> None:
        client, _ = api_client
        assert client.get(f"/api/v1/glucose/day/{DATE}").status_code == 404

    def test_invalid_date_returns_422(self, api_client) -> None:
        client, _ = api_client
        assert client.get("/api/v1/glucose/day/bad-date").status_code == 422

    def test_date_field_matches_request(self, api_client, db_path) -> None:
        _insert_cgm(db_path, [(TS, 120.0)])
        client, _ = api_client
        assert client.get(f"/api/v1/glucose/day/{DATE}").json()["date"] == DATE

    def test_cgm_readings_is_list(self, api_client, db_path) -> None:
        _insert_cgm(db_path, [(TS, 120.0)])
        client, _ = api_client
        assert isinstance(client.get(f"/api/v1/glucose/day/{DATE}").json()["cgm_readings"], list)

    def test_cgm_reading_glucose_value(self, api_client, db_path) -> None:
        _insert_cgm(db_path, [(TS, 120.0)])
        client, _ = api_client
        assert client.get(f"/api/v1/glucose/day/{DATE}").json()["cgm_readings"][0]["glucose_mg_dl"] == 120.0

    def test_bolus_event_insulin_total(self, api_client, db_path) -> None:
        _insert_cgm(db_path, [(TS, 120.0)])
        _insert_bolus(db_path, [(TS, 3.5, 3.0, 0.5, 45.0)])
        client, _ = api_client
        assert client.get(f"/api/v1/glucose/day/{DATE}").json()["bolus_events"][0]["insulin_total"] == 3.5

    def test_bolus_event_carbs_g(self, api_client, db_path) -> None:
        _insert_cgm(db_path, [(TS, 120.0)])
        _insert_bolus(db_path, [(TS, 3.5, 3.0, 0.5, 45.0)])
        client, _ = api_client
        assert client.get(f"/api/v1/glucose/day/{DATE}").json()["bolus_events"][0]["carbs_g"] == 45.0

    def test_basal_event_rate(self, api_client, db_path) -> None:
        _insert_cgm(db_path, [(TS, 120.0)])
        _insert_basal(db_path, [(TS, 0.65, 30.0, "scheduled")])
        client, _ = api_client
        assert client.get(f"/api/v1/glucose/day/{DATE}").json()["basal_events"][0]["basal_rate"] == 0.65

    def test_basal_event_type(self, api_client, db_path) -> None:
        _insert_cgm(db_path, [(TS, 120.0)])
        _insert_basal(db_path, [(TS, 0.65, 30.0, "scheduled")])
        client, _ = api_client
        assert client.get(f"/api/v1/glucose/day/{DATE}").json()["basal_events"][0]["basal_type"] == "scheduled"

    def test_only_returns_readings_for_that_date(self, api_client, db_path) -> None:
        _insert_cgm(db_path, [(TS, 120.0), ("2026-03-22T10:00:00", 150.0)])
        client, _ = api_client
        assert len(client.get(f"/api/v1/glucose/day/{DATE}").json()["cgm_readings"]) == 1

    def test_uses_redis_cache(self, api_client, db_path, mock_redis) -> None:
        _insert_cgm(db_path, [(TS, 120.0)])
        mock_redis.get.return_value = json.dumps(
            {"date": DATE, "cgm_readings": [], "bolus_events": [], "basal_events": []})
        client, _ = api_client
        assert client.get(f"/api/v1/glucose/day/{DATE}").json()["date"] == DATE


class TestDayIOB:
    def test_returns_200_when_bolus_exists(self, api_client, db_path) -> None:
        _insert_bolus(db_path, [(TS, 3.5, 3.0, 0.5, 45.0)])
        client, _ = api_client
        assert client.get(f"/api/v1/glucose/day/{DATE}/iob").status_code == 200

    def test_returns_list(self, api_client, db_path) -> None:
        _insert_bolus(db_path, [(TS, 3.5, 3.0, 0.5, 45.0)])
        client, _ = api_client
        assert isinstance(client.get(f"/api/v1/glucose/day/{DATE}/iob").json(), list)

    def test_each_point_has_timestamp(self, api_client, db_path) -> None:
        _insert_bolus(db_path, [(TS, 3.5, 3.0, 0.5, 45.0)])
        client, _ = api_client
        data = client.get(f"/api/v1/glucose/day/{DATE}/iob").json()
        assert "timestamp" in data[0]

    def test_each_point_has_iob_units(self, api_client, db_path) -> None:
        _insert_bolus(db_path, [(TS, 3.5, 3.0, 0.5, 45.0)])
        client, _ = api_client
        data = client.get(f"/api/v1/glucose/day/{DATE}/iob").json()
        assert "iob_units" in data[0]

    def test_iob_decays_to_zero_after_dia(self, api_client, db_path) -> None:
        # Bolus at 00:00, DIA=6h, last point at 23:55 should be ~0
        _insert_bolus(db_path, [("2026-03-21T00:00:00", 3.5, 3.0, 0.5, 45.0)])
        client, _ = api_client
        data = client.get(f"/api/v1/glucose/day/{DATE}/iob").json()
        last_iob = data[-1]["iob_units"]
        assert last_iob < 0.01

    def test_empty_list_when_no_boluses(self, api_client) -> None:
        client, _ = api_client
        data = client.get(f"/api/v1/glucose/day/{DATE}/iob").json()
        assert data == []

    def test_invalid_date_returns_422(self, api_client) -> None:
        client, _ = api_client
        assert client.get("/api/v1/glucose/day/bad-date/iob").status_code == 422
