# -*- coding: utf-8 -*-
"""TDD tests for NightscoutAdapter — all HTTP calls mocked."""
import hashlib
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import sqlite3

import pytest

from src.services.data_source_base import SyncResult
from tests.conftest import (
    NS_SGV_ENTRIES,
    NS_TREATMENTS,
    NS_PROFILE,
    EXPECTED_NS_CGM_COUNT,
    EXPECTED_NS_BOLUS_COUNT,
    EXPECTED_NS_BASAL_COUNT,
    EXPECTED_NS_SITE_CHANGE_COUNT,
)


NS_URL = "https://test.nightscout.example.com"
NS_SECRET = "mysecretpassword"
NS_SECRET_HASH = hashlib.sha1(NS_SECRET.encode()).hexdigest()


@pytest.fixture()
def adapter():
    from src.services.adapters.nightscout_adapter import NightscoutAdapter

    return NightscoutAdapter(url=NS_URL, api_secret=NS_SECRET)


@pytest.fixture()
def db(temp_db_path: Path):
    from src.database.connection import init_db

    init_db(temp_db_path)
    return temp_db_path


class TestNightscoutAdapterConfiguration:
    def test_is_configured_true_with_url_and_secret(self, adapter) -> None:
        assert adapter.is_configured() is True

    def test_is_configured_false_missing_url(self) -> None:
        from src.services.adapters.nightscout_adapter import NightscoutAdapter

        a = NightscoutAdapter(url="", api_secret=NS_SECRET)
        assert a.is_configured() is False

    def test_is_configured_false_missing_secret(self) -> None:
        from src.services.adapters.nightscout_adapter import NightscoutAdapter

        a = NightscoutAdapter(url=NS_URL, api_secret="")
        assert a.is_configured() is False

    def test_source_name(self, adapter) -> None:
        assert adapter.source_name == "nightscout"


class TestNightscoutAdapterConnection:
    @pytest.mark.asyncio
    async def test_connection_true_on_200(self, adapter) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_response)

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.test_connection()
        assert result is True

    @pytest.mark.asyncio
    async def test_connection_false_on_401(self, adapter) -> None:
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(return_value=mock_response)

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.test_connection()
        assert result is False

    @pytest.mark.asyncio
    async def test_connection_false_on_timeout(self, adapter) -> None:
        import httpx

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=httpx.TimeoutException("timeout"))

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.test_connection()
        assert result is False


class TestNightscoutAdapterAuth:
    @pytest.mark.asyncio
    async def test_auth_header_is_sha1_hash(self, adapter, db) -> None:
        call_args_list = []

        async def mock_get(url, **kwargs):
            call_args_list.append(kwargs)
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json = MagicMock(return_value=[])
            return mock_resp

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=mock_get)

        with patch("httpx.AsyncClient", return_value=mock_client):
            await adapter.sync(db_path=db)

        for kwargs in call_args_list:
            headers = kwargs.get("headers", {})
            assert headers.get("api-secret") == NS_SECRET_HASH


class TestNightscoutAdapterSync:
    def _make_mock_client(self, entries=None, treatments=None, profile=None):
        entries = entries if entries is not None else NS_SGV_ENTRIES
        treatments = treatments if treatments is not None else NS_TREATMENTS
        profile = profile if profile is not None else NS_PROFILE

        call_count = {"n": 0}

        async def mock_get(url, **kwargs):
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            if "entries" in url:
                mock_resp.json = MagicMock(return_value=entries)
            elif "treatments" in url:
                mock_resp.json = MagicMock(return_value=treatments)
            elif "profile" in url:
                mock_resp.json = MagicMock(return_value=profile)
            elif "status" in url:
                mock_resp.json = MagicMock(return_value={"status": "ok"})
            else:
                mock_resp.json = MagicMock(return_value=[])
            call_count["n"] += 1
            return mock_resp

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=mock_get)
        return mock_client

    @pytest.mark.asyncio
    async def test_sync_parses_cgm_entries(self, adapter, db) -> None:
        mock_client = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.cgm_count == EXPECTED_NS_CGM_COUNT

    @pytest.mark.asyncio
    async def test_sync_parses_meal_bolus(self, adapter, db) -> None:
        mock_client = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.bolus_count == EXPECTED_NS_BOLUS_COUNT

    @pytest.mark.asyncio
    async def test_sync_parses_temp_basal(self, adapter, db) -> None:
        mock_client = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.basal_count == EXPECTED_NS_BASAL_COUNT

    @pytest.mark.asyncio
    async def test_sync_parses_profile(self, adapter, db) -> None:
        mock_client = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.profile_updated is True

    @pytest.mark.asyncio
    async def test_sync_status_success(self, adapter, db) -> None:
        mock_client = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.status == "success"

    @pytest.mark.asyncio
    async def test_sync_cgm_stored_in_db(self, adapter, db) -> None:
        mock_client = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM cgm_readings").fetchone()[0]
        assert count == EXPECTED_NS_CGM_COUNT

    @pytest.mark.asyncio
    async def test_sync_idempotent_second_call_zero_new_rows(
        self, adapter, db
    ) -> None:
        mock_client = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client):
            await adapter.sync(db_path=db)
        mock_client2 = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client2):
            result2 = await adapter.sync(db_path=db)
        assert result2.cgm_count == 0

    @pytest.mark.asyncio
    async def test_sync_empty_response_success(self, adapter, db) -> None:
        mock_client = self._make_mock_client(entries=[], treatments=[], profile={})
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.status == "success"

    @pytest.mark.asyncio
    async def test_sync_401_returns_error(self, adapter, db) -> None:
        async def mock_get_401(url, **kwargs):
            mock_resp = MagicMock()
            mock_resp.status_code = 401
            mock_resp.json = MagicMock(return_value={})
            return mock_resp

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=mock_get_401)

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.status == "error"

    @pytest.mark.asyncio
    async def test_sync_timeout_returns_error(self, adapter, db) -> None:
        import httpx

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=httpx.TimeoutException("timeout"))

        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.status == "error"

    @pytest.mark.asyncio
    async def test_sync_updates_sync_metadata_on_success(self, adapter, db) -> None:
        mock_client = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            row = conn.execute(
                "SELECT last_sync_status FROM sync_metadata WHERE source = 'nightscout'"
            ).fetchone()
        assert row[0] == "success"

    @pytest.mark.asyncio
    async def test_sync_updates_sync_metadata_on_error(self, adapter, db) -> None:
        import httpx

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=httpx.TimeoutException("timeout"))

        with patch("httpx.AsyncClient", return_value=mock_client):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            row = conn.execute(
                "SELECT last_sync_status FROM sync_metadata WHERE source = 'nightscout'"
            ).fetchone()
        assert row[0] == "error"

    @pytest.mark.asyncio
    async def test_sync_latest_reading_ts_is_max_cgm_timestamp(self, adapter, db) -> None:
        from datetime import datetime, timezone

        mock_client = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        # NS_SGV_ENTRIES has entries at 08:00 and 08:05; max is 08:05
        expected = datetime(2020, 1, 1, 8, 5, 0, tzinfo=timezone.utc)
        assert result.latest_reading_ts == expected

    @pytest.mark.asyncio
    async def test_bolus_source_stored_as_nightscout(self, adapter, db) -> None:
        mock_client = self._make_mock_client()
        with patch("httpx.AsyncClient", return_value=mock_client):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            source = conn.execute("SELECT source FROM bolus_events LIMIT 1").fetchone()[0]
        assert source == "nightscout"

    @pytest.mark.asyncio
    async def test_sync_latest_reading_ts_is_none_when_no_entries(self, adapter, db) -> None:
        mock_client = self._make_mock_client(entries=[], treatments=[], profile={})
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.latest_reading_ts is None

    def test_store_cgm_dedup_window_prevents_near_duplicate(self, adapter, db) -> None:
        # Pre-insert a Tandem-sourced row at :28 seconds (within 60s of :00)
        with sqlite3.connect(db) as conn:
            conn.execute(
                "INSERT INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
                ("2020-01-01T00:00:28", 100.0),
            )
            conn.commit()
        # NS entry at :00 (1577836800000 ms = 2020-01-01T00:00:00 UTC)
        count = adapter._store_cgm(db, [{"sgv": 100, "date": 1577836800000}])
        assert count == 0


class TestNightscoutAdapterCarbOnly:
    """Carbs-only treatments (no bolus) must be stored in bolus_events with insulin=0."""

    def _make_mock_client(self, treatments):
        async def mock_get(url, **kwargs):
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            if "entries" in url:
                mock_resp.json = MagicMock(return_value=[])
            elif "treatments" in url:
                mock_resp.json = MagicMock(return_value=treatments)
            elif "profile" in url:
                mock_resp.json = MagicMock(return_value={})
            else:
                mock_resp.json = MagicMock(return_value=[])
            return mock_resp

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=mock_get)
        return mock_client

    @pytest.mark.asyncio
    async def test_carb_correction_stored_as_bolus_event(self, adapter, db) -> None:
        treatments = [{"eventType": "Carb Correction", "carbs": 15, "created_at": "2020-01-01T14:00:00.000Z"}]
        mock_client = self._make_mock_client(treatments)
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.bolus_count == 1

    @pytest.mark.asyncio
    async def test_carbs_only_stored_as_bolus_event(self, adapter, db) -> None:
        treatments = [{"eventType": "Carbs Only", "carbs": 20, "created_at": "2020-01-01T15:00:00.000Z"}]
        mock_client = self._make_mock_client(treatments)
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.bolus_count == 1

    def test_carb_only_event_has_zero_insulin(self, adapter, db) -> None:
        treatments = [{"eventType": "Carbs Only", "carbs": 20, "created_at": "2020-01-01T15:00:00.000Z"}]
        adapter._store_carb_only(db, treatments)
        with sqlite3.connect(db) as conn:
            row = conn.execute("SELECT insulin_total FROM bolus_events WHERE timestamp = '2020-01-01T15:00:00'").fetchone()
        assert row[0] == 0.0

    def test_carb_only_event_carbs_g_stored(self, adapter, db) -> None:
        treatments = [{"eventType": "Carbs Only", "carbs": 20, "created_at": "2020-01-01T15:00:00.000Z"}]
        adapter._store_carb_only(db, treatments)
        with sqlite3.connect(db) as conn:
            row = conn.execute("SELECT carbs_g FROM bolus_events WHERE timestamp = '2020-01-01T15:00:00'").fetchone()
        assert row[0] == 20.0


class TestNightscoutAdapterSiteChanges:
    """Site Change treatments must be stored in the site_changes table."""

    def _make_mock_client(self, treatments):
        async def mock_get(url, **kwargs):
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            if "entries" in url:
                mock_resp.json = MagicMock(return_value=[])
            elif "treatments" in url:
                mock_resp.json = MagicMock(return_value=treatments)
            elif "profile" in url:
                mock_resp.json = MagicMock(return_value={})
            else:
                mock_resp.json = MagicMock(return_value=[])
            return mock_resp

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        mock_client.get = AsyncMock(side_effect=mock_get)
        return mock_client

    @pytest.mark.asyncio
    async def test_site_change_count_in_sync_result(self, adapter, db) -> None:
        treatments = [{"eventType": "Site Change", "created_at": "2020-01-01T07:00:00.000Z"}]
        mock_client = self._make_mock_client(treatments)
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.site_changes_count == EXPECTED_NS_SITE_CHANGE_COUNT

    @pytest.mark.asyncio
    async def test_site_change_stored_in_db(self, adapter, db) -> None:
        treatments = [{"eventType": "Site Change", "created_at": "2020-01-01T07:00:00.000Z"}]
        mock_client = self._make_mock_client(treatments)
        with patch("httpx.AsyncClient", return_value=mock_client):
            await adapter.sync(db_path=db)
        with sqlite3.connect(db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM site_changes").fetchone()[0]
        assert count == 1

    def test_site_change_source_is_nightscout(self, adapter, db) -> None:
        treatments = [{"eventType": "Site Change", "created_at": "2020-01-01T07:00:00.000Z"}]
        adapter._store_site_changes(db, treatments)
        with sqlite3.connect(db) as conn:
            row = conn.execute("SELECT source FROM site_changes LIMIT 1").fetchone()
        assert row[0] == "nightscout"

    def test_cannula_change_stored_as_site_change(self, adapter, db) -> None:
        treatments = [{"eventType": "Cannula Change", "created_at": "2020-01-01T07:00:00.000Z"}]
        adapter._store_site_changes(db, treatments)
        with sqlite3.connect(db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM site_changes").fetchone()[0]
        assert count == 1

    @pytest.mark.asyncio
    async def test_full_sync_site_change_count(self, adapter, db) -> None:
        mock_client = self._make_mock_client(NS_TREATMENTS)
        with patch("httpx.AsyncClient", return_value=mock_client):
            result = await adapter.sync(db_path=db)
        assert result.site_changes_count == EXPECTED_NS_SITE_CHANGE_COUNT

    def test_site_change_note_field_from_note_key(self, adapter, db) -> None:
        treatments = [{"eventType": "Site Change", "created_at": "2020-01-01T07:00:00.000Z", "note": "reservoir swap"}]
        adapter._store_site_changes(db, treatments)
        with sqlite3.connect(db) as conn:
            row = conn.execute("SELECT note FROM site_changes LIMIT 1").fetchone()
        assert row[0] == "reservoir swap"

    def test_reservoir_change_stored_as_site_change(self, adapter, db) -> None:
        treatments = [{"eventType": "Reservoir Change", "created_at": "2020-01-01T07:00:00.000Z"}]
        adapter._store_site_changes(db, treatments)
        with sqlite3.connect(db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM site_changes").fetchone()[0]
        assert count == 1


class TestNightscoutAdapterValidation:
    """Tests for timestamp validation and data quality guards."""

    def test_validate_ts_raises_for_future_timestamp(self, adapter) -> None:
        from datetime import datetime, timedelta, timezone
        from src.services.adapters.nightscout_adapter import NightscoutAdapter

        future = (datetime.now(timezone.utc) + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%S")
        with pytest.raises(ValueError):
            NightscoutAdapter._validate_ts(future)

    def test_validate_ts_passes_for_current_timestamp(self, adapter) -> None:
        from datetime import datetime, timezone
        from src.services.adapters.nightscout_adapter import NightscoutAdapter

        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        NightscoutAdapter._validate_ts(now)  # must not raise

    def test_store_cgm_drops_future_dated_entry(self, adapter, db) -> None:
        from datetime import datetime, timedelta, timezone

        future_epoch_ms = int(
            (datetime.now(timezone.utc) + timedelta(hours=5)).timestamp() * 1000
        )
        count = adapter._store_cgm(db, [{"sgv": 180, "date": future_epoch_ms}])
        assert count == 0

    def test_cgm_source_stored_as_nightscout(self, adapter, db) -> None:
        count = adapter._store_cgm(db, [{"sgv": 142, "date": 1577865600000}])
        assert count == 1
        with sqlite3.connect(db) as conn:
            source = conn.execute("SELECT source FROM cgm_readings LIMIT 1").fetchone()[0]
        assert source == "nightscout"

    def test_carb_only_with_missing_carbs_is_skipped(self, adapter, db) -> None:
        treatments = [{"eventType": "Carbs Only", "created_at": "2020-01-01T15:00:00.000Z"}]
        count = adapter._store_carb_only(db, treatments)
        assert count == 0
