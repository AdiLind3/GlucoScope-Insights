# -*- coding: utf-8 -*-
"""Abstract base class for all data source adapters.

Every adapter (CSV, Tandem, Nightscout, future pumps) implements this interface.
The rest of the application interacts only with DataSourceAdapter, never with
concrete classes — adding a new source requires no changes to calling code.
"""
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class SyncResult:
    """Outcome of a single sync operation from any data source."""

    source: str
    cgm_count: int = 0
    bolus_count: int = 0
    basal_count: int = 0
    site_changes_count: int = 0
    profile_updated: bool = False
    status: str = "success"
    error: str | None = None
    latest_reading_ts: datetime | None = None


class DataSourceAdapter(ABC):
    """Shared interface for all GlucoVision data sources."""

    source_name: str

    @abstractmethod
    async def sync(
        self, db_path: Path, since: datetime | None = None
    ) -> SyncResult:
        """Pull data (optionally since a cutoff datetime) and store to SQLite.

        Returns a SyncResult describing what was inserted and whether errors occurred.
        """

    @abstractmethod
    async def test_connection(self) -> bool:
        """Return True if the source is reachable and credentials are valid."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if all required configuration (credentials, paths) is present."""
