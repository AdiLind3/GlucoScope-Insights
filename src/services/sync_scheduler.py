# -*- coding: utf-8 -*-
"""Service to schedule periodic data synchronization from various sources."""
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from src.config.settings import get_sync_settings
from src.services.data_source_base import DataSourceAdapter, SyncResult

logger = logging.getLogger(__name__)


class SyncScheduler:
    """Manages periodic data synchronization from different sources."""

    def __init__(
        self,
        db_path: Path,
        nightscout_adapter: Optional[DataSourceAdapter] = None,
        tandem_adapter: Optional[DataSourceAdapter] = None,
        stale_threshold_minutes: int = 15,
    ):
        settings = get_sync_settings()
        self._db_path = db_path
        self._ns_adapter = nightscout_adapter
        self._tandem_adapter = tandem_adapter
        self._stale_threshold_minutes = stale_threshold_minutes
        self._scheduler = AsyncIOScheduler()

        # Use intervals from settings
        self.ns_sync_interval = settings.nightscout_sync_interval_minutes
        self.tandem_sync_interval = settings.tandem_sync_interval_minutes

    async def _run_sync(self, adapter: DataSourceAdapter) -> None:
        """Run sync for a given adapter and check for data staleness."""
        logger.info("Running sync for %s...", adapter.source_name)
        try:
            result: SyncResult = await adapter.sync(self._db_path)
            logger.info(
                "Sync for %s completed. CGM readings synced: %d.",
                result.source,
                result.cgm_count,
            )
            if result.latest_reading_ts:
                ts = result.latest_reading_ts
                if ts.tzinfo is None:
                    logger.error(
                        "Adapter '%s' returned naive latest_reading_ts — cannot compute data age",
                        result.source,
                    )
                else:
                    age = datetime.now(timezone.utc) - ts
                    if age.total_seconds() > self._stale_threshold_minutes * 60:
                        logger.warning(
                            "STALE DATA WARNING: Latest reading from %s is %.1f minutes old.",
                            result.source,
                            age.total_seconds() / 60,
                        )
        except Exception:
            logger.exception("Error during %s sync.", adapter.source_name)

    async def _run_nightscout_sync(self) -> None:
        if self._ns_adapter:
            await self._run_sync(self._ns_adapter)

    async def _run_tandem_sync(self) -> None:
        if self._tandem_adapter:
            await self._run_sync(self._tandem_adapter)

    async def start(self) -> None:
        """Start the scheduler and add jobs for configured data sources."""
        logger.info("Starting sync scheduler...")

        if self._ns_adapter and self._ns_adapter.is_configured():
            logger.info(
                "Nightscout is configured. Scheduling sync every %d minutes.",
                self.ns_sync_interval,
            )
            self._scheduler.add_job(
                self._run_nightscout_sync,
                "interval",
                minutes=self.ns_sync_interval,
                id="nightscout_sync",
                name="Nightscout Sync",
            )
            # Run once immediately on startup
            await self._run_nightscout_sync()
        else:
            logger.info("Nightscout adapter not configured, skipping job.")

        if self._tandem_adapter and self._tandem_adapter.is_configured():
            logger.warning(
                "Tandem adapter is configured but has been retired — "
                "Nightscout is now the authoritative source for all CGM data. "
                "Tandem bolus/basal sync is disabled. Remove TANDEM_EMAIL/TANDEM_PASSWORD "
                "from .env to suppress this warning."
            )
        else:
            logger.info("Tandem adapter not configured, skipping job.")

        if self._scheduler.get_jobs():
            self._scheduler.start()
            logger.info("Scheduler started with %d jobs.", len(self._scheduler.get_jobs()))
        else:
            logger.warning("No sync jobs were scheduled.")

    async def stop(self) -> None:
        """Stop the scheduler."""
        if self._scheduler.running:
            logger.info("Stopping sync scheduler...")
            self._scheduler.shutdown()
