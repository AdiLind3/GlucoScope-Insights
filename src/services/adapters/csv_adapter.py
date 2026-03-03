# -*- coding: utf-8 -*-
"""CsvAdapter — wraps parse_tandem_csv into the DataSourceAdapter interface."""
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from src.database.connection import get_connection, init_db
from src.services.data_source_base import DataSourceAdapter, SyncResult
from src.services.parser import parse_tandem_csv

logger = logging.getLogger(__name__)


class CsvAdapter(DataSourceAdapter):
    """Import a Tandem-format CSV file into SQLite."""

    source_name = "csv"

    def __init__(self, csv_path: Path) -> None:
        self._csv_path = csv_path

    def is_configured(self) -> bool:
        return self._csv_path.exists()

    async def test_connection(self) -> bool:
        return self._csv_path.exists()

    async def sync(
        self, db_path: Path, since: datetime | None = None
    ) -> SyncResult:
        if not self._csv_path.exists():
            self._update_metadata(db_path, 0, "error", "CSV file not found")
            return SyncResult(
                source=self.source_name,
                status="error",
                error=f"CSV file not found: {self._csv_path}",
            )

        try:
            cgm_df, bg_df, bolus_df = parse_tandem_csv(self._csv_path)
        except Exception as exc:
            logger.exception("Failed to parse CSV %s", self._csv_path)
            self._update_metadata(db_path, 0, "error", str(exc))
            return SyncResult(
                source=self.source_name, status="error", error=str(exc)
            )

        cgm_inserted = self._insert_cgm(db_path, cgm_df)
        bolus_inserted = self._insert_bolus(db_path, bolus_df)
        total = cgm_inserted + bolus_inserted
        self._update_metadata(db_path, total, "success", None)

        logger.info(
            "CSV sync complete — cgm: %d, bolus: %d", cgm_inserted, bolus_inserted
        )
        return SyncResult(
            source=self.source_name,
            cgm_count=cgm_inserted,
            bolus_count=bolus_inserted,
            status="success",
        )

    def _insert_cgm(self, db_path: Path, df) -> int:
        rows = [
            (str(row.timestamp), float(row.glucose_mg_dl))
            for row in df.itertuples(index=False)
            if row.glucose_mg_dl == row.glucose_mg_dl  # exclude NaN
        ]
        if not rows:
            return 0
        with get_connection(db_path) as conn:
            cursor = conn.executemany(
                "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
                rows,
            )
            return cursor.rowcount

    def _insert_bolus(self, db_path: Path, df) -> int:
        columns = [
            "timestamp", "bolus_type", "delivery_method", "glucose_mg_dl",
            "insulin_total", "insulin_food", "insulin_correction",
            "completion_status", "carbs_g", "target_bg",
            "correction_factor", "carb_ratio",
        ]
        placeholders = ", ".join("?" * len(columns))
        col_str = ", ".join(columns)

        def _val(v):
            if v != v:  # NaN check
                return None
            return v

        rows = [
            tuple(_val(getattr(row, col, None)) for col in columns)
            for row in df.itertuples(index=False)
        ]
        if not rows:
            return 0
        with get_connection(db_path) as conn:
            cursor = conn.executemany(
                f"INSERT OR IGNORE INTO bolus_events ({col_str}) VALUES ({placeholders})",
                rows,
            )
            return cursor.rowcount

    def _update_metadata(
        self, db_path: Path, rows_synced: int, status: str, error: str | None
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        try:
            with get_connection(db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO sync_metadata (source, last_sync_at, last_sync_status, rows_synced, error_message)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(source) DO UPDATE SET
                        last_sync_at = excluded.last_sync_at,
                        last_sync_status = excluded.last_sync_status,
                        rows_synced = excluded.rows_synced,
                        error_message = excluded.error_message
                    """,
                    (self.source_name, now, status, rows_synced, error),
                )
        except Exception:
            logger.exception("Failed to update sync_metadata for source=%s", self.source_name)
