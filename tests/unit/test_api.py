"""Tests for FastAPI app — /health and /api/v1/sync/* endpoints.

Uses TestClient with a fake lifespan that injects mock state so no real
Redis, DB connections, or adapters are needed beyond a temp SQLite file.
"""
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.main import _check_db, lifespan
from src.config.settings import SyncSettings
from src.database.connection import init_db
from src.services.data_source_base import SyncResult


# ---------------------------------------------------------------------------
# Shared fixtures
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
    return r


@pytest.fixture()
def api_client(db_path: Path, mock_redis: AsyncMock):
    """TestClient with a fake lifespan — no real Redis or scheduler."""
    from src.api.main import app

    @asynccontextmanager
    async def fake_lifespan(inner_app):
        inner_app.state.db_path = db_path
        inner_app.state.redis = mock_redis
        inner_app.state.nightscout_adapter = None
        inner_app.state.tandem_adapter = None
        inner_app.state.scheduler = MagicMock()
        yield

    original_lifespan = app.router.lifespan_context
    app.router.lifespan_context = fake_lifespan
    try:
        with TestClient(app, raise_server_exceptions=True) as client:
            yield client, app
    finally:
        app.router.lifespan_context = original_lifespan


# ---------------------------------------------------------------------------
# /health
# ---------------------------------------------------------------------------


class TestHealthEndpoint:
    def test_health_returns_200(self, api_client) -> None:
        client, _ = api_client
        response = client.get("/health")
        assert response.status_code == 200

    def test_health_response_has_status_key(self, api_client) -> None:
        client, _ = api_client
        data = client.get("/health").json()
        assert "status" in data

    def test_health_response_has_database_key(self, api_client) -> None:
        client, _ = api_client
        data = client.get("/health").json()
        assert "database" in data

    def test_health_response_has_redis_key(self, api_client) -> None:
        client, _ = api_client
        data = client.get("/health").json()
        assert "redis" in data

    def test_health_response_has_adapters_key(self, api_client) -> None:
        client, _ = api_client
        data = client.get("/health").json()
        assert "adapters" in data

    def test_health_status_is_ok_when_db_and_redis_up(self, api_client) -> None:
        client, _ = api_client
        # mock_redis.ping returns True and db_path has the schema -> both checks pass
        data = client.get("/health").json()
        assert data["status"] == "ok"

    def test_health_status_is_degraded_when_redis_down(self, api_client) -> None:
        client, app = api_client
        app.state.redis.ping.return_value = False
        data = client.get("/health").json()
        assert data["status"] == "degraded"


# ---------------------------------------------------------------------------
# /api/v1/sync/status
# ---------------------------------------------------------------------------


class TestSyncStatusEndpoint:
    def test_sync_status_returns_200(self, api_client) -> None:
        client, _ = api_client
        response = client.get("/api/v1/sync/status")
        assert response.status_code == 200

    def test_sync_status_response_is_dict(self, api_client) -> None:
        client, _ = api_client
        data = client.get("/api/v1/sync/status").json()
        assert isinstance(data, dict)

    def test_sync_status_empty_when_no_syncs_recorded(self, api_client) -> None:
        client, _ = api_client
        data = client.get("/api/v1/sync/status").json()
        assert data == {}


# ---------------------------------------------------------------------------
# POST /api/v1/sync/nightscout
# ---------------------------------------------------------------------------


class TestNightscoutSyncTrigger:
    def test_post_sync_nightscout_returns_200_when_configured(self, api_client) -> None:
        client, app = api_client
        mock_adapter = AsyncMock()
        mock_adapter.is_configured.return_value = True
        mock_adapter.sync.return_value = SyncResult(source="nightscout", cgm_count=5)
        app.state.nightscout_adapter = mock_adapter
        response = client.post("/api/v1/sync/nightscout")
        assert response.status_code == 200

    def test_post_sync_nightscout_returns_error_when_not_configured(self, api_client) -> None:
        client, app = api_client
        app.state.nightscout_adapter = None
        data = client.post("/api/v1/sync/nightscout").json()
        assert data["status"] == "error"


# ---------------------------------------------------------------------------
# POST /api/v1/sync/tandem
# ---------------------------------------------------------------------------


class TestTandemSyncTrigger:
    def test_post_sync_tandem_returns_200_when_configured(self, api_client) -> None:
        client, app = api_client
        mock_adapter = AsyncMock()
        mock_adapter.is_configured.return_value = True
        mock_adapter.sync.return_value = SyncResult(source="tandem", cgm_count=3)
        app.state.tandem_adapter = mock_adapter
        response = client.post("/api/v1/sync/tandem")
        assert response.status_code == 200

    def test_post_sync_tandem_returns_error_when_not_configured(self, api_client) -> None:
        client, app = api_client
        app.state.tandem_adapter = None
        data = client.post("/api/v1/sync/tandem").json()
        assert data["status"] == "error"


# ---------------------------------------------------------------------------
# CORS middleware
# ---------------------------------------------------------------------------


class TestMiddleware:
    def test_cors_allow_origin_header_present(self, api_client) -> None:
        client, _ = api_client
        response = client.get("/health", headers={"Origin": "http://localhost:3000"})
        assert "access-control-allow-origin" in response.headers


# ---------------------------------------------------------------------------
# _check_db helper
# ---------------------------------------------------------------------------


class TestCheckDb:
    def test_check_db_returns_true_when_schema_exists(self, db_path: Path) -> None:
        assert _check_db(db_path) is True

    def test_check_db_returns_false_on_bad_path(self) -> None:
        result = _check_db(Path("/nonexistent/path/to.db"))
        assert result is False


# ---------------------------------------------------------------------------
# Lifespan startup / shutdown
# ---------------------------------------------------------------------------


def _make_mock_settings(db_path: Path) -> SyncSettings:
    return SyncSettings(
        db_path=str(db_path),
        nightscout_url="",
        nightscout_api_secret="",
        tandem_email="",
        tandem_password="",
        _env_file=None,
    )


class TestLifespan:
    async def test_lifespan_completes_startup_and_shutdown(self, db_path: Path) -> None:
        mock_redis = AsyncMock()
        mock_scheduler = AsyncMock()
        inner_app = FastAPI()
        settings = _make_mock_settings(db_path)

        with patch("src.api.main.get_sync_settings", return_value=settings), \
             patch("src.api.main.init_db"), \
             patch("src.api.main.RedisClient", return_value=mock_redis), \
             patch("src.api.main.SyncScheduler", return_value=mock_scheduler):
            async with lifespan(inner_app):
                pass

        mock_redis.connect.assert_called_once()
        mock_redis.disconnect.assert_called_once()

    async def test_lifespan_calls_scheduler_start_and_stop(self, db_path: Path) -> None:
        mock_redis = AsyncMock()
        mock_scheduler = AsyncMock()
        inner_app = FastAPI()
        settings = _make_mock_settings(db_path)

        with patch("src.api.main.get_sync_settings", return_value=settings), \
             patch("src.api.main.init_db"), \
             patch("src.api.main.RedisClient", return_value=mock_redis), \
             patch("src.api.main.SyncScheduler", return_value=mock_scheduler):
            async with lifespan(inner_app):
                pass

        mock_scheduler.start.assert_called_once()
        mock_scheduler.stop.assert_called_once()

    async def test_lifespan_creates_nightscout_adapter_when_configured(self, db_path: Path) -> None:
        mock_redis = AsyncMock()
        mock_scheduler = AsyncMock()
        mock_ns_adapter = MagicMock()
        inner_app = FastAPI()
        settings = SyncSettings(
            db_path=str(db_path),
            nightscout_url="http://ns.example.com",
            nightscout_api_secret="secret",
            tandem_email="",
            tandem_password="",
            _env_file=None,
        )

        with patch("src.api.main.get_sync_settings", return_value=settings), \
             patch("src.api.main.init_db"), \
             patch("src.api.main.RedisClient", return_value=mock_redis), \
             patch("src.api.main.NightscoutAdapter", return_value=mock_ns_adapter), \
             patch("src.api.main.SyncScheduler", return_value=mock_scheduler):
            async with lifespan(inner_app):
                assert inner_app.state.nightscout_adapter is not None

    async def test_lifespan_creates_tandem_adapter_when_configured(self, db_path: Path) -> None:
        mock_redis = AsyncMock()
        mock_scheduler = AsyncMock()
        mock_tandem_adapter = MagicMock()
        inner_app = FastAPI()
        settings = SyncSettings(
            db_path=str(db_path),
            nightscout_url="",
            nightscout_api_secret="",
            tandem_email="user@example.com",
            tandem_password="secret",
            _env_file=None,
        )

        with patch("src.api.main.get_sync_settings", return_value=settings), \
             patch("src.api.main.init_db"), \
             patch("src.api.main.RedisClient", return_value=mock_redis), \
             patch("src.api.main.TandemAdapter", return_value=mock_tandem_adapter), \
             patch("src.api.main.SyncScheduler", return_value=mock_scheduler):
            async with lifespan(inner_app):
                assert inner_app.state.tandem_adapter is not None
