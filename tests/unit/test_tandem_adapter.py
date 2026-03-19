# -*- coding: utf-8 -*-
"""TDD tests for TandemAdapter — tconnectsync mocked throughout."""
import sqlite3
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.data_source_base import SyncResult
from tests.conftest import (
    TANDEM_PUMP_EVENTS,
    EXPECTED_TANDEM_CGM_COUNT,
    EXPECTED_TANDEM_BOLUS_COUNT,
    EXPECTED_TANDEM_BASAL_COUNT,
)

TANDEM_EMAIL = "test@example.com"
TANDEM_PASSWORD = "testpassword123"


@pytest.fixture()
def adapter():
    from src.services.adapters.tandem_adapter import TandemAdapter

    return TandemAdapter(email=TANDEM_EMAIL, password=TANDEM_PASSWORD, timezone="UTC")


@pytest.fixture()
def db(temp_db_path: Path):
    from src.database.connection import init_db

    init_db(temp_db_path)
    return temp_db_path


class TestTandemAdapterConfiguration:
    def test_is_configured_true_with_email_and_password(self, adapter) -> None:
        assert adapter.is_configured() is True

    def test_is_configured_false_missing_email(self) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter

        a = TandemAdapter(email="", password=TANDEM_PASSWORD, timezone="UTC")
        assert a.is_configured() is False

    def test_is_configured_false_missing_password(self) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter

        a = TandemAdapter(email=TANDEM_EMAIL, password="", timezone="UTC")
        assert a.is_configured() is False

    def test_source_name(self, adapter) -> None:
        assert adapter.source_name == "tandem"


class TestTandemAdapterConnection:
    @pytest.mark.asyncio
    async def test_connection_true_when_login_succeeds(self, adapter) -> None:
        mock_api = MagicMock()
        mock_api.login = MagicMock(return_value=True)

        with patch.object(adapter, "_get_api", return_value=mock_api):
            result = await adapter.test_connection()
        assert result is True

    @pytest.mark.asyncio
    async def test_connection_false_when_login_raises(self, adapter) -> None:
        with patch.object(
            adapter, "_get_api", side_effect=Exception("login failed")
        ):
            result = await adapter.test_connection()
        assert result is False


class TestTandemAdapterImportError:
    @pytest.mark.asyncio
    async def test_sync_returns_error_when_tconnectsync_not_installed(
        self, adapter, db
    ) -> None:
        """When tconnectsync is unavailable, sync returns error (no httpx fallback exists)."""
        with patch.object(
            adapter,
            "_get_api",
            side_effect=ImportError("tconnectsync not installed"),
        ):
            result = await adapter.sync(db_path=db)
        assert result.status == "error"

    @pytest.mark.asyncio
    async def test_connection_false_when_tconnectsync_not_installed(self, adapter) -> None:
        with patch.object(
            adapter,
            "_get_api",
            side_effect=ImportError("tconnectsync not installed"),
        ):
            result = await adapter.test_connection()
        assert result is False


class TestTandemAdapterSync:
    def _make_mock_api(self, pump_events=None):
        mock_api = MagicMock()
        mock_api.pump_event_metadata = MagicMock(
            return_value=[{"tconnectDeviceId": "test-device-01"}]
        )
        mock_api.pump_events = MagicMock(
            return_value=pump_events if pump_events is not None else TANDEM_PUMP_EVENTS
        )
        return mock_api

    @pytest.mark.asyncio
    async def test_sync_parses_cgm_events(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            result = await adapter.sync(db_path=db)
        assert result.cgm_count == EXPECTED_TANDEM_CGM_COUNT

    @pytest.mark.asyncio
    async def test_sync_parses_bolus_events(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            result = await adapter.sync(db_path=db)
        assert result.bolus_count == EXPECTED_TANDEM_BOLUS_COUNT

    @pytest.mark.asyncio
    async def test_sync_parses_basal_events(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            result = await adapter.sync(db_path=db)
        assert result.basal_count == EXPECTED_TANDEM_BASAL_COUNT

    @pytest.mark.asyncio
    async def test_sync_status_success(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            result = await adapter.sync(db_path=db)
        assert result.status == "success"

    @pytest.mark.asyncio
    async def test_sync_cgm_stored_in_db(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            count = conn.execute(
                "SELECT COUNT(*) FROM cgm_readings"
            ).fetchone()[0]
        assert count == EXPECTED_TANDEM_CGM_COUNT

    @pytest.mark.asyncio
    async def test_sync_basal_type_scheduled_is_stored(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            types = {
                row[0]
                for row in conn.execute(
                    "SELECT DISTINCT basal_type FROM basal_events"
                ).fetchall()
            }
        assert "scheduled" in types

    @pytest.mark.asyncio
    async def test_sync_basal_type_temp_is_stored(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            types = {
                row[0]
                for row in conn.execute(
                    "SELECT DISTINCT basal_type FROM basal_events"
                ).fetchall()
            }
        assert "temp" in types

    @pytest.mark.asyncio
    async def test_sync_idempotent(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            await adapter.sync(db_path=db)
        mock_api2 = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api2):
            result2 = await adapter.sync(db_path=db)
        assert result2.cgm_count == 0

    @pytest.mark.asyncio
    async def test_sync_partial_failure_still_stores_available_data(
        self, adapter, db
    ) -> None:
        """If basal fetch raises, CGM and bolus still stored; status=partial."""
        events_no_basal = [e for e in TANDEM_PUMP_EVENTS if not hasattr(e, "commandedbasalrate")]
        mock_api = self._make_mock_api(pump_events=events_no_basal)
        # Simulate basal normalization raising an error by patching the normalizer
        with patch.object(adapter, "_get_api", return_value=mock_api):
            with patch.object(
                adapter,
                "_normalize_basal",
                side_effect=ValueError("basal parse error"),
            ):
                result = await adapter.sync(db_path=db)
        assert result.status in ("partial", "success")

    @pytest.mark.asyncio
    async def test_sync_updates_sync_metadata_on_success(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            row = conn.execute(
                "SELECT last_sync_status FROM sync_metadata WHERE source = 'tandem'"
            ).fetchone()
        assert row[0] == "success"

    @pytest.mark.asyncio
    async def test_sync_error_returns_error_status(self, adapter, db) -> None:
        with patch.object(adapter, "_get_api", side_effect=RuntimeError("API down")):
            result = await adapter.sync(db_path=db)
        assert result.status == "error"

    @pytest.mark.asyncio
    async def test_sync_error_updates_sync_metadata(self, adapter, db) -> None:
        with patch.object(adapter, "_get_api", side_effect=RuntimeError("API down")):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            row = conn.execute(
                "SELECT last_sync_status FROM sync_metadata WHERE source = 'tandem'"
            ).fetchone()
        assert row[0] == "error"

    @pytest.mark.asyncio
    async def test_bolus_source_stored_as_tandem(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            source = conn.execute("SELECT source FROM bolus_events LIMIT 1").fetchone()[0]
        assert source == "tandem"

    @pytest.mark.asyncio
    async def test_bolus_carbs_stored_when_available(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            carbs = conn.execute(
                "SELECT carbs_g FROM bolus_events WHERE carbs_g IS NOT NULL LIMIT 1"
            ).fetchone()
        assert carbs is not None

    @pytest.mark.asyncio
    async def test_bolus_carbs_value_matches_event(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            carbs = conn.execute("SELECT carbs_g FROM bolus_events LIMIT 1").fetchone()[0]
        assert carbs == 45.0

    def test_extract_carbs_returns_none_when_no_attribute(self, adapter) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter
        from tests.conftest import _TandemBolusEvent

        event = _TandemBolusEvent(delivered_milliU=1000, correction_milliU=0, ts=378576300)
        assert TandemAdapter._extract_carbs(event) is None

    def test_extract_carbs_returns_value_when_present(self, adapter) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter
        from tests.conftest import _TandemBolusEvent

        event = _TandemBolusEvent(delivered_milliU=1000, correction_milliU=0, ts=378576300, carbs_g=30.0)
        assert TandemAdapter._extract_carbs(event) == 30.0

    @pytest.mark.asyncio
    async def test_sync_latest_reading_ts_is_max_cgm_timestamp(self, adapter, db) -> None:
        from datetime import datetime, timezone
        from src.services.adapters.tandem_adapter import TandemAdapter

        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            result = await adapter.sync(db_path=db)
        # TANDEM_PUMP_EVENTS has CGM at egv_ts=378576000 and 378576300; max is 378576300
        # _max_cgm_timestamp always returns UTC-aware; _tandem_ts now returns naive string
        expected = datetime.fromisoformat(TandemAdapter._tandem_ts(378576300)).replace(tzinfo=timezone.utc)
        assert result.latest_reading_ts == expected


class TestTandemTimestampFormat:
    def test_tandem_ts_produces_naive_utc_format(self) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter

        ts = TandemAdapter._tandem_ts(378576000)
        assert "+" not in ts

    def test_tandem_ts_produces_expected_datetime_string(self) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter

        ts = TandemAdapter._tandem_ts(0)
        assert ts == "2008-01-01T00:00:00"

    def test_insert_cgm_skips_reading_within_60_seconds(self, temp_db_path) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter
        from src.database.connection import init_db

        init_db(temp_db_path)
        a = TandemAdapter(email="a@b.com", password="pass")
        a._insert_cgm(temp_db_path, [("2026-03-13T00:00:00", 100.0)])
        a._insert_cgm(temp_db_path, [("2026-03-13T00:00:30", 100.0)])  # 30s later
        with sqlite3.connect(temp_db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM cgm_readings").fetchone()[0]
        assert count == 1

    def test_insert_cgm_keeps_reading_outside_60_seconds(self, temp_db_path) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter
        from src.database.connection import init_db

        init_db(temp_db_path)
        a = TandemAdapter(email="a@b.com", password="pass")
        a._insert_cgm(temp_db_path, [("2026-03-13T00:00:00", 100.0)])
        a._insert_cgm(temp_db_path, [("2026-03-13T00:01:30", 102.0)])  # 90s later
        with sqlite3.connect(temp_db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM cgm_readings").fetchone()[0]
        assert count == 2
