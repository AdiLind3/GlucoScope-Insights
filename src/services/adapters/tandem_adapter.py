# -*- coding: utf-8 -*-
"""TandemAdapter — syncs data from Tandem Source via tconnectsync (>= 3.0).

Requires: pip install tconnectsync setuptools==68.0.0
  - tconnectsync uses TandemSourceApi with PKCE OIDC against tdcservices.tandemdiabetes.com
  - setuptools==68.0.0 is required because tconnectsync imports pkg_resources at load time
  - Region must be "EU" for Israel/Europe/Middle East, "US" for Americas

tconnectsync 3.x changed the pump-logs API and event schema:
  - the device id is get_pumper()["pumps"][].assignmentId (was pump_event_metadata())
  - event fields are camelCase (commandedBasalRate, currentGlucoseDisplayValue, ...)
  - bolus detail is split across LidBolusCompleted + LidBolusRequestedMsg1/Msg3,
    correlated by bolusId

There is no httpx fallback: Tandem Source uses a full PKCE OIDC flow that cannot
be replicated without tconnectsync. If tconnectsync is absent, sync returns an error.

sync() stores bolus + basal only. CGM is deliberately skipped at runtime because
Nightscout is the authoritative CGM source; the CGM normaliser here exists for the
historical backfill script (backfill_pump_45d.py).
"""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from src.database.connection import get_connection
from src.services.data_source_base import DataSourceAdapter, SyncResult

logger = logging.getLogger(__name__)

_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tandem-sync")
_SYNC_DAYS_DEFAULT = 1
# Tandem device timestamps count seconds from this epoch (naive — device stores local time)
_TANDEM_EPOCH = datetime(2008, 1, 1)

# CGM sentinel handling mirrors Tandem Source's CgmBuilder.determineGlucoseValue.
_CGM_LIMIT_LOW = 40
_CGM_LIMIT_HIGH = 400

_TCONNECTSYNC_INSTALL_HINT = (
    "tconnectsync not installed. Run: pip install tconnectsync setuptools==68.0.0"
)


def _event_name(e: Any) -> str:
    return getattr(e, "NAME", "") or ""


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
        """Return an authenticated TandemSourceApi. Raises ImportError if tconnectsync is absent."""
        from tconnectsync.api.tandemsource import TandemSourceApi  # type: ignore[import]

        return TandemSourceApi(self._email, self._password, region=self._region)

    @staticmethod
    def _device_id(api: Any) -> str:
        """Return the assignmentId of the pump with the most recent events.

        tconnectsync 3.x lists pumps via get_pumper()["pumps"]; assignmentId (a UUID)
        is the id the pump-logs endpoint expects.
        """
        pumps = api.get_pumper().get("pumps", [])
        if not pumps:
            raise RuntimeError("No pumps found on this Tandem Source account")
        with_events = [p for p in pumps if p.get("maxDateOfEvents")]
        chosen = max(with_events or pumps, key=lambda p: p.get("maxDateOfEvents") or "")
        logger.info(
            "Tandem pump serial=%s lastEvent=%s",
            chosen.get("serialNumber"),
            chosen.get("maxDateOfEvents"),
        )
        return chosen["assignmentId"]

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

    def _fetch_events(self, start_date: str, end_date: str, api: Any | None = None) -> list:
        """Authenticate (unless an api is supplied) and fetch pump events (runs in executor)."""
        api = api or self._get_api()
        device_id = self._device_id(api)
        return list(api.pump_events(device_id, min_date=start_date, max_date=end_date))

    async def sync(self, db_path: Path, since: datetime | None = None) -> SyncResult:
        start_date = (
            since or datetime.now(timezone.utc) - timedelta(days=_SYNC_DAYS_DEFAULT)
        ).strftime("%Y-%m-%d")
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

        bolus_rows = self._normalize_bolus(events)
        partial = False
        basal_error: str | None = None
        try:
            basal_rows = self._normalize_basal(events)
        except Exception as exc:
            basal_error = str(exc)
            logger.warning("Basal normalization failed entirely: %s", basal_error)
            basal_rows = []
            partial = True

        bolus_inserted = self._insert_bolus(db_path, bolus_rows)
        basal_inserted = self._insert_basal(db_path, basal_rows)

        status = "partial" if partial else "success"
        total = bolus_inserted + basal_inserted
        self._update_metadata(db_path, total, status, basal_error)
        logger.info(
            "Tandem sync — cgm: skipped (NS authoritative), bolus: %d, basal: %d, status: %s",
            bolus_inserted, basal_inserted, status,
        )
        return SyncResult(
            source=self.source_name,
            cgm_count=0,
            bolus_count=bolus_inserted,
            basal_count=basal_inserted,
            status=status,
        )

    @staticmethod
    def _tandem_ts(raw_seconds: int, tz_name: str = "UTC") -> str:
        """Convert Tandem device epoch (local seconds since 2008-01-01) to UTC ISO string."""
        naive_local = _TANDEM_EPOCH + timedelta(seconds=raw_seconds)
        local_aware = naive_local.replace(tzinfo=ZoneInfo(tz_name))
        utc_dt = local_aware.astimezone(timezone.utc)
        return utc_dt.strftime("%Y-%m-%dT%H:%M:%S")

    # -- CGM ---------------------------------------------------------------

    def _normalize_cgm(self, events: list) -> list[tuple[str, float]]:
        """Extract (utc_ts, mg_dl) from LidCgmData* events.

        Not used by sync() — Nightscout owns CGM at runtime — but the backfill
        script pulls historical CGM directly from the pump through here.
        """
        rows: list[tuple[str, float]] = []
        for e in events:
            value = getattr(e, "currentGlucoseDisplayValue", None)
            egv_ts = getattr(e, "egvTimeStamp", None)
            if value is None or egv_ts is None:
                continue
            if getattr(e, "glucoseValueStatusRaw", 0) != 0:
                continue  # special high/low/"do not show" — skip sentinel readings
            if not (_CGM_LIMIT_LOW <= value <= _CGM_LIMIT_HIGH):
                continue
            # egvTimeStamp is the reading time (more reliable than event-store time on backfills)
            ts = self._tandem_ts(int(egv_ts), self._timezone)
            try:
                self._validate_ts(ts)
            except ValueError:
                logger.warning("Skipping future-dated CGM reading: %s", ts)
                continue
            rows.append((ts, float(value)))
        return rows

    def _insert_cgm(self, db_path: Path, rows: list[tuple[str, float]]) -> int:
        """Insert CGM rows, skipping any within 60s of an existing reading (source-agnostic)."""
        if not rows:
            return 0
        inserted = 0
        with get_connection(db_path) as conn:
            for ts, glucose in rows:
                hit = conn.execute(
                    "SELECT 1 FROM cgm_readings "
                    "WHERE ABS(strftime('%s', timestamp) - strftime('%s', ?)) < 60",
                    (ts,),
                ).fetchone()
                if hit:
                    continue
                cur = conn.execute(
                    "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl, source) "
                    "VALUES (?, ?, ?)",
                    (ts, glucose, self.source_name),
                )
                inserted += cur.rowcount
        return inserted

    # -- Bolus ------------------------------------------------------------

    @staticmethod
    def _extract_carbs(msg1: Any | None) -> float | None:
        """Carb grams from a correlated LidBolusRequestedMsg1, or None if absent/zero."""
        if msg1 is None:
            return None
        carbs = getattr(msg1, "carbAmount", None)
        try:
            carbs = float(carbs)
        except (TypeError, ValueError):
            return None
        return carbs if carbs > 0 else None

    def _normalize_bolus(self, events: list) -> list[tuple]:
        """One row per completed LidBolusCompleted, enriched from its request messages.

        Bolus detail is spread across events sharing a bolusId:
          LidBolusCompleted     -> delivered units, completion status, timestamp
          LidBolusRequestedMsg1 -> carb grams, BG at bolus
          LidBolusRequestedMsg3 -> food / correction unit split
        """
        by_id: dict[int, dict[str, Any]] = {}
        for e in events:
            bolus_id = getattr(e, "bolusId", None)
            name = _event_name(e)
            if bolus_id is None or name not in (
                "LID_BOLUS_COMPLETED",
                "LID_BOLUS_REQUESTED_MSG1",
                "LID_BOLUS_REQUESTED_MSG3",
            ):
                continue
            by_id.setdefault(bolus_id, {})[name] = e

        rows = []
        for parts in by_id.values():
            completed = parts.get("LID_BOLUS_COMPLETED")
            if completed is None or getattr(completed, "completionStatusRaw", None) != 3:
                continue
            ts = self._tandem_ts(completed.raw.timestampRaw, self._timezone)
            try:
                self._validate_ts(ts)
            except ValueError:
                logger.warning("Skipping bolus event with future timestamp: %s", ts)
                continue

            insulin = float(getattr(completed, "insulinDelivered", 0.0) or 0.0)
            if insulin <= 0:
                continue

            msg1 = parts.get("LID_BOLUS_REQUESTED_MSG1")
            msg3 = parts.get("LID_BOLUS_REQUESTED_MSG3")
            food = getattr(msg3, "foodBolusSize", None)
            correction = getattr(msg3, "correctionBolusSize", None)
            if correction is None:
                correction = 0.0
            if food is None:
                food = max(insulin - float(correction), 0.0)
            bg = getattr(msg1, "bg", None)
            glucose = float(bg) if bg and bg > 0 else None

            rows.append((
                ts, "Bolus", "Standard", glucose,
                round(insulin, 3), round(float(food), 3), round(float(correction), 3),
                "Completed", self._extract_carbs(msg1), self.source_name,
            ))
        return rows

    # -- Basal ----------------------------------------------------------

    def _normalize_basal(self, events: list) -> list[tuple]:
        """Extract basal rate changes from LidBasalRateChange events."""
        rows = []
        skipped = 0
        for e in events:
            if _event_name(e) != "LID_BASAL_RATE_CHANGE" and not hasattr(e, "commandedBasalRate"):
                continue
            try:
                ts = self._tandem_ts(e.raw.timestampRaw, self._timezone)
                self._validate_ts(ts)
                rate = float(e.commandedBasalRate)
                base = getattr(e, "baseBasalRate", None)
                basal_type = (
                    "scheduled"
                    if base is not None and abs(rate - float(base)) < 0.001
                    else "temp"
                )
                rows.append((ts, rate, None, basal_type, self.source_name))
            except Exception as exc:
                skipped += 1
                logger.warning("Skipping basal event: %s", exc)
        if skipped:
            logger.warning("Skipped %d basal events due to parse errors", skipped)
        return rows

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
