# -*- coding: utf-8 -*-
"""TDD tests for SyncScheduler — all adapter calls mocked, no real DB or network."""
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.data_source_base import SyncResult


@pytest.fixture()
def db(tmp_path: Path) -> Path:
    from src.database.connection import init_db

    p = tmp_path / "sched_test.db"
    init_db(p)
    return p


def _make_ns_adapter(is_configured: bool = True, latest_ts: datetime | None = None) -> MagicMock:
    # is_configured() is synchronous — use MagicMock so it returns a plain bool
    adapter = MagicMock()
    adapter.is_configured.return_value = is_configured
    adapter.sync = AsyncMock(
        return_value=SyncResult(source="nightscout", cgm_count=2, latest_reading_ts=latest_ts)
    )
    return adapter


def _make_tandem_adapter(is_configured: bool = True, latest_ts: datetime | None = None) -> MagicMock:
    adapter = MagicMock()
    adapter.is_configured.return_value = is_configured
    adapter.sync = AsyncMock(
        return_value=SyncResult(source="tandem", cgm_count=1, latest_reading_ts=latest_ts)
    )
    return adapter


class TestSyncSchedulerStartup:
    @pytest.mark.asyncio
    async def test_scheduler_starts_with_configured_nightscout_adapter(self, db: Path) -> None:
        from src.services.sync_scheduler import SyncScheduler

        ns = _make_ns_adapter()
        scheduler = SyncScheduler(db, nightscout_adapter=ns)
        with patch.object(scheduler._scheduler, "start") as mock_start:
            with patch.object(scheduler._scheduler, "add_job"):
                with patch.object(scheduler._scheduler, "get_jobs", return_value=["job"]):
                    await scheduler.start()
        mock_start.assert_called_once()

    @pytest.mark.asyncio
    async def test_scheduler_skips_tandem_job_when_not_configured(self, db: Path) -> None:
        from src.services.sync_scheduler import SyncScheduler

        ns = _make_ns_adapter()
        tandem = _make_tandem_adapter(is_configured=False)
        scheduler = SyncScheduler(db, nightscout_adapter=ns, tandem_adapter=tandem)
        added_ids: list[str] = []

        def capture_add_job(*args, **kwargs):
            added_ids.append(kwargs.get("id", ""))

        with patch.object(scheduler._scheduler, "start"):
            with patch.object(scheduler._scheduler, "add_job", side_effect=capture_add_job):
                await scheduler.start()
        assert "tandem_sync" not in added_ids


class TestSyncSchedulerJobs:
    @pytest.mark.asyncio
    async def test_run_nightscout_sync_calls_adapter_sync(self, db: Path) -> None:
        from src.services.sync_scheduler import SyncScheduler

        ns = _make_ns_adapter(latest_ts=datetime.now(timezone.utc))
        scheduler = SyncScheduler(db, nightscout_adapter=ns)
        await scheduler._run_nightscout_sync()
        ns.sync.assert_called_once_with(db)

    @pytest.mark.asyncio
    async def test_run_tandem_sync_calls_adapter_sync(self, db: Path) -> None:
        from src.services.sync_scheduler import SyncScheduler

        tandem = _make_tandem_adapter(latest_ts=datetime.now(timezone.utc))
        scheduler = SyncScheduler(db, tandem_adapter=tandem)
        await scheduler._run_tandem_sync()
        tandem.sync.assert_called_once_with(db)


class TestSyncSchedulerStaleness:
    @pytest.mark.asyncio
    async def test_stale_data_logs_warning(self, db: Path, caplog) -> None:
        from src.services.sync_scheduler import SyncScheduler

        stale_ts = datetime.now(timezone.utc) - timedelta(minutes=30)
        ns = _make_ns_adapter(latest_ts=stale_ts)
        scheduler = SyncScheduler(db, nightscout_adapter=ns, stale_threshold_minutes=15)

        with caplog.at_level(logging.WARNING, logger="src.services.sync_scheduler"):
            await scheduler._run_nightscout_sync()

        assert any("stale" in record.message.lower() for record in caplog.records)

    @pytest.mark.asyncio
    async def test_fresh_data_no_warning_logged(self, db: Path, caplog) -> None:
        from src.services.sync_scheduler import SyncScheduler

        fresh_ts = datetime.now(timezone.utc) - timedelta(minutes=3)
        ns = _make_ns_adapter(latest_ts=fresh_ts)
        scheduler = SyncScheduler(db, nightscout_adapter=ns, stale_threshold_minutes=15)

        with caplog.at_level(logging.WARNING, logger="src.services.sync_scheduler"):
            await scheduler._run_nightscout_sync()

        warning_records = [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert len(warning_records) == 0
