# -*- coding: utf-8 -*-
"""TandemAdapter — syncs data from Tandem Source via tconnectsync.

Requires: pip install tconnectsync setuptools==68.0.0
  - tconnectsync uses TandemSourceApi with PKCE OIDC against tdcservices.tandemdiabetes.com
  - setuptools==68.0.0 is required because tconnectsync imports pkg_resources at load time
  - Region must be "EU" for Israel/Europe/Middle East, "US" for Americas

There is no httpx fallback: Tandem Source uses a full PKCE OIDC flow that cannot
be replicated without tconnectsync. If tconnectsync is absent, sync returns an error.
"""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.database.connection import get_connection
from src.services.data_source_base import DataSourceAdapter, SyncResult

logger = logging.getLogger(__name__)

_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tandem-sync")
_SYNC_DAYS_DEFAULT = 1
# Tandem device timestamps count seconds from this epoch
_TANDEM_EPOCH = datetime(2008, 1, 1, tzinfo=timezone.utc)

_TCONNECTSYNC_INSTALL_HINT = (
    "tconnectsync not installed. Run: pip install tconnectsync setuptools==68.0.0"
)


class TandemAdapter(DataSourceAdapter):
    """Sync Tandem t:slim X2 data into GlucoVision's SQLite database."""

    source_name = "tandem"

    def __init__(self, email: str, password: str, timezone: str = "UTC", region: str = "US") -> None:
        self._email = email
        self._password = password
        self._timezone = timezone
        self._region = region

    def is_configured(self) -> bool:
        return bool(self._email and self._password)

    def _get_api(self):
        """Return an authenticated TandemSourceApi instance. Raises ImportError if tconnectsync is absent."""
        from tconnectsync.api.tandemsource import TandemSourceApi  # type: ignore[import]

        return TandemSourceApi(self._email, self._password, region=self._region)

    async def test_connection(self) -> bool:
        try:
            await asyncio.get_event_loop().run_in_executor(_EXECUTOR, self._get_api)
            return True
        except ImportError:
            logger.error(_TCONNECTSYNC_INSTALL_HINT)
            return False
        except Exception:
            logger.exception("Tandem connection test failed")
            return False

    def _fetch_events(self, start_date: str, end_date: str) -> list:
        """Authenticate and fetch pump events synchronously (runs in executor)."""
        api = self._get_api()
        device_id = api.pump_event_metadata()[0]["tconnectDeviceId"]
        return list(api.pump_events(device_id, min_date=start_date, max_date=end_date))

    async def sync(self, db_path: Path, since: datetime | None = None) -> SyncResult:
        start_date = (since or datetime.now(timezone.utc) - timedelta(days=_SYNC_DAYS_DEFAULT)).strftime(
            "%Y-%m-%d"
        )
        end_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        try:
            events = await asyncio.get_event_loop().run_in_executor(
                _EXECUTOR, self._fetch_events, start_date, end_date
            )
        except ImportError:
            error = _TCONNECTSYNC_INSTALL_HINT
            logger.error(error)
            self._update_metadata(db_path, 0, "error", error)
            return SyncResult(source=self.source_name, status="error", error=error)
        except Exception as exc:
            logger.exception("Tandem sync failed")
            self._update_metadata(db_path, 0, "error", str(exc))
            return SyncResult(source=self.source_name, status="error", error=str(exc))

        cgm_rows = self._normalize_cgm(events)
        bolus_rows = self._normalize_bolus(events)
        partial = False
        try:
            basal_rows = self._normalize_basal(events)
        except Exception as exc:
            logger.warning("Basal normalization failed entirely: %s", exc)
            basal_rows = []
            partial = True

        latest_ts = self._max_cgm_timestamp(cgm_rows)
        cgm_inserted = self._insert_cgm(db_path, cgm_rows)
        bolus_inserted = self._insert_bolus(db_path, bolus_rows)
        basal_inserted = self._insert_basal(db_path, basal_rows)

        status = "partial" if partial else "success"
        total = cgm_inserted + bolus_inserted + basal_inserted
        self._update_metadata(db_path, total, status, None)
        logger.info(
            "Tandem sync — cgm: %d, bolus: %d, basal: %d, status: %s",
            cgm_inserted, bolus_inserted, basal_inserted, status,
        )
        return SyncResult(
            source=self.source_name,
            cgm_count=cgm_inserted,
            bolus_count=bolus_inserted,
            basal_count=basal_inserted,
            status=status,
            latest_reading_ts=latest_ts,
        )

    @staticmethod
    def _max_cgm_timestamp(cgm_rows: list[tuple]) -> datetime | None:
        """Return the max timestamp from cgm_rows (each row is (ts_str, glucose))."""
        latest: datetime | None = None
        for row in cgm_rows:
            try:
                ts = datetime.fromisoformat(row[0])
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if latest is None or ts > latest:
                    latest = ts
            except (ValueError, IndexError):
                pass
        return latest

    @staticmethod
    def _tandem_ts(raw_seconds: int) -> str:
        """Convert Tandem device epoch (seconds since 2008-01-01 UTC) to naive UTC ISO string."""
        return (_TANDEM_EPOCH + timedelta(seconds=raw_seconds)).strftime("%Y-%m-%dT%H:%M:%S")

    def _normalize_cgm(self, events: list) -> list[tuple]:
        """Extract CGM readings from LidCgmDataG7 events."""
        rows = []
        for e in events:
            if not hasattr(e, "currentglucosedisplayvalue"):
                continue
            ts = self._tandem_ts(e.egvTimestamp)
            rows.append((ts, float(e.currentglucosedisplayvalue)))
        return rows

    @staticmethod
    def _extract_carbs(e) -> float | None:
        """Safely probe tconnectsync event attributes for carb input."""
        opts = getattr(e, "bolusRequestOptions", None)
        if opts is None:
            return None
        for attr in ("carbInput", "carbGrams", "carbs"):
            val = getattr(opts, attr, None)
            if val is not None:
                try:
                    carbs = float(val)
                    return carbs if carbs > 0 else None
                except (ValueError, TypeError):
                    pass
        return None

    def _normalize_bolus(self, events: list) -> list[tuple]:
        """Extract bolus deliveries from LidBolusDelivery events (skip zero-delivery)."""
        rows = []
        for e in events:
            if not hasattr(e, "deliveredTotal"):
                continue
            if not e.deliveredTotal:
                continue  # cancelled or not-yet-delivered bolus
            ts = self._tandem_ts(e.raw.timestampRaw)
            insulin = e.deliveredTotal / 1000.0
            correction = (e.correction or 0) / 1000.0
            food = max(insulin - correction, 0.0)
            carbs = self._extract_carbs(e)
            rows.append((ts, "Bolus", "Standard", None, insulin, food, correction, "Completed", carbs, self.source_name))
        return rows

    def _normalize_basal(self, events: list) -> list[tuple]:
        """Extract basal rate changes from LidBasalRateChange events."""
        rows = []
        skipped = 0
        for e in events:
            if not hasattr(e, "commandedbasalrate"):
                continue
            try:
                ts = self._tandem_ts(e.raw.timestampRaw)
                rate = e.commandedbasalrate
                base = getattr(e, "basebasalrate", None)
                basal_type = "scheduled" if base is not None and abs(rate - base) < 0.001 else "temp"
                rows.append((ts, rate, None, basal_type, self.source_name))
            except Exception as exc:
                skipped += 1
                logger.warning("Skipping basal event: %s", exc)
        if skipped:
            logger.warning("Skipped %d basal events due to parse errors", skipped)
        return rows

    def _insert_cgm(self, db_path: Path, rows: list[tuple]) -> int:
        if not rows:
            return 0
        inserted = 0
        with get_connection(db_path) as conn:
            for ts, glucose in rows:
                existing = conn.execute(
                    "SELECT 1 FROM cgm_readings "
                    "WHERE ABS(strftime('%s', timestamp) - strftime('%s', ?)) < 60",
                    (ts,),
                ).fetchone()
                if existing:
                    continue
                conn.execute(
                    "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
                    (ts, glucose),
                )
                inserted += 1
        return inserted

    def _insert_bolus(self, db_path: Path, rows: list[tuple]) -> int:
        if not rows:
            return 0
        with get_connection(db_path) as conn:
            cursor = conn.executemany(
                """INSERT OR IGNORE INTO bolus_events
                   (timestamp, bolus_type, delivery_method, glucose_mg_dl,
                    insulin_total, insulin_food, insulin_correction, completion_status, carbs_g, source)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                rows,
            )
            return cursor.rowcount

    def _insert_basal(self, db_path: Path, rows: list[tuple]) -> int:
        if not rows:
            return 0
        with get_connection(db_path) as conn:
            cursor = conn.executemany(
                """INSERT OR IGNORE INTO basal_events
                   (timestamp, basal_rate, duration_mins, basal_type, source)
                   VALUES (?, ?, ?, ?, ?)""",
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
                    INSERT INTO sync_metadata
                        (source, last_sync_at, last_sync_status, rows_synced, error_message)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(source) DO UPDATE SET
                        last_sync_at     = excluded.last_sync_at,
                        last_sync_status = excluded.last_sync_status,
                        rows_synced      = excluded.rows_synced,
                        error_message    = excluded.error_message
                    """,
                    (self.source_name, now, status, rows_synced, error),
                )
        except Exception:
            logger.exception("Failed to update sync_metadata for source=%s", self.source_name)
