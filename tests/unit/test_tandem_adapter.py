# -*- coding: utf-8 -*-
"""TDD tests for TandemAdapter — tconnectsync mocked throughout."""
import sqlite3
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.data_source_base import SyncResult
from tests.conftest import (
    TANDEM_PUMP_EVENTS,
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
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM bolus_events").fetchone()[0]
        assert count == EXPECTED_TANDEM_BOLUS_COUNT

    @pytest.mark.asyncio
    async def test_sync_partial_failure_still_stores_available_data(
        self, adapter, db
    ) -> None:
        """If basal fetch raises, CGM and bolus still stored; status=partial."""
        events_no_basal = [e for e in TANDEM_PUMP_EVENTS if not hasattr(e, "commandedbasalrate")]
        mock_api = self._make_mock_api(pump_events=events_no_basal)
        with patch.object(adapter, "_get_api", return_value=mock_api):
            with patch.object(
                adapter,
                "_normalize_basal",
                side_effect=ValueError("basal parse error"),
            ):
                result = await adapter.sync(db_path=db)
        assert result.status == "partial"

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
    async def test_sync_latest_reading_ts_is_none(self, adapter, db) -> None:
        mock_api = self._make_mock_api()
        with patch.object(adapter, "_get_api", return_value=mock_api):
            result = await adapter.sync(db_path=db)
        # Tandem no longer inserts CGM, so there is no latest CGM timestamp to report
        assert result.latest_reading_ts is None


class TestTandemTimestampFormat:
    def test_tandem_ts_produces_naive_utc_format(self) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter

        ts = TandemAdapter._tandem_ts(378576000)
        assert "+" not in ts

    def test_tandem_ts_produces_expected_datetime_string(self) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter

        ts = TandemAdapter._tandem_ts(0)
        assert ts == "2008-01-01T00:00:00"

    def test_tandem_ts_jerusalem_winter_converts_to_utc(self) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter

        # raw_seconds=0 → device reads 2008-01-01T00:00:00 Jerusalem (UTC+2 winter)
        # correct UTC is 2007-12-31T22:00:00 — exactly 2 hours earlier
        # If wrong (treats as UTC), result would be "2008-01-01T00:00:00"
        result = TandemAdapter._tandem_ts(0, "Asia/Jerusalem")
        assert result == "2007-12-31T22:00:00"

    @pytest.mark.asyncio
    async def test_sync_cgm_count_is_always_zero(self, adapter, db) -> None:
        from unittest.mock import MagicMock

        mock_api = MagicMock()
        mock_api.pump_event_metadata.return_value = [{"tconnectDeviceId": "test-device-01"}]
        mock_api.pump_events.return_value = TANDEM_PUMP_EVENTS
        with patch.object(adapter, "_get_api", return_value=mock_api):
            result = await adapter.sync(db_path=db)
        # Tandem never inserts CGM — NS is the authoritative CGM source
        assert result.cgm_count == 0


class TestTandemAdapterValidation:
    """Tests for timestamp validation guards."""

    def test_validate_ts_raises_for_future_timestamp(self) -> None:
        from datetime import datetime, timedelta, timezone
        from src.services.adapters.tandem_adapter import TandemAdapter

        future = (datetime.now(timezone.utc) + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%S")
        with pytest.raises(ValueError):
            TandemAdapter._validate_ts(future)

    def test_validate_ts_passes_for_current_timestamp(self) -> None:
        from datetime import datetime, timezone
        from src.services.adapters.tandem_adapter import TandemAdapter

        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        TandemAdapter._validate_ts(now)  # must not raise

    def test_normalize_bolus_skips_future_timestamp(self) -> None:
        from datetime import datetime, timedelta, timezone
        from src.services.adapters.tandem_adapter import TandemAdapter, _TANDEM_EPOCH
        from tests.conftest import _TandemBolusEvent

        # Calculate raw_seconds that will produce a timestamp 1 year in the future
        far_future_local = datetime.now(timezone.utc) + timedelta(days=365)
        far_future_seconds = int((far_future_local.replace(tzinfo=None) - _TANDEM_EPOCH).total_seconds())
        event = _TandemBolusEvent(delivered_milliU=3500, correction_milliU=0, ts=far_future_seconds)
        adapter = TandemAdapter(email="x@x.com", password="p", timezone="UTC")
        rows = adapter._normalize_bolus([event])
        assert rows == []

    def test_tandem_ts_jerusalem_summer_converts_to_utc(self) -> None:
        from src.services.adapters.tandem_adapter import TandemAdapter, _TANDEM_EPOCH

        # 2020-07-01T08:00:00 local Jerusalem time (IDT = UTC+3)
        # Expected UTC: 2020-07-01T05:00:00
        local_dt = datetime(2020, 7, 1, 8, 0, 0)
        raw = int((local_dt - _TANDEM_EPOCH).total_seconds())
        result = TandemAdapter._tandem_ts(raw, "Asia/Jerusalem")
        assert result == "2020-07-01T05:00:00"
