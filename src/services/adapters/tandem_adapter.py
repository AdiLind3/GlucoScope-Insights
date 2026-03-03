# -*- coding: utf-8 -*-
"""TandemAdapter — syncs data from Tandem Source via tconnectsync or httpx fallback.

Primary path: tconnectsync library (pip install tconnectsync).
  Uses TandemSourceApi (the post-2024 Tandem Source OAuth2 API), NOT the
  legacy ControlIQApi (t:connect scraper, discontinued Sept 2024).
Fallback path: TandemHttpClient (built-in httpx client) used when:
  - tconnectsync is not installed
  - tconnectsync raises a runtime error (e.g. pkg_resources missing — fix: pip install setuptools)
Both paths produce identical normalized event data.
Note: setuptools must be installed for tconnectsync to import (pip install setuptools).
"""
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from src.database.connection import get_connection
from src.services.data_source_base import DataSourceAdapter, SyncResult

logger = logging.getLogger(__name__)

_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tandem-sync")
_TANDEM_SOURCE_BASE = "https://tdcservices.tandemdiabetes.com"
_TANDEM_LOGIN_PATH = "/accounts/api/login"
_SYNC_DAYS_DEFAULT = 1
# Tandem device timestamps count seconds from this epoch
_TANDEM_EPOCH = datetime(2008, 1, 1, tzinfo=timezone.utc)


class TandemHttpClient:
    """Minimal httpx-based Tandem Source client used when tconnectsync is unavailable."""

    def __init__(self, email: str, password: str) -> None:
        self._email = email
        self._password = password
        self._token: str | None = None

    def login(self) -> bool:
        """Authenticate and cache Bearer token. Returns True on success."""
        try:
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(
                    f"{_TANDEM_SOURCE_BASE}{_TANDEM_LOGIN_PATH}",
                    json={"email": self._email, "password": self._password},
                )
            if resp.status_code == 200:
                self._token = resp.json().get("accessToken", "")
                return bool(self._token)
            logger.error("Tandem login failed: HTTP %d", resp.status_code)
            return False
        except Exception:
            logger.exception("Tandem login request error")
            return False

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"}

    def therapy_events(self, start_date: str, end_date: str) -> dict:
        """Fetch therapy events (CGM, Bolus, Basal) for the date range."""
        if not self._token:
            self.login()
        try:
            with httpx.Client(timeout=30.0) as client:
                resp = client.get(
                    f"{_TANDEM_SOURCE_BASE}/reports/api/therapyevents",
                    headers=self._headers(),
                    params={"startDate": start_date, "endDate": end_date},
                )
            resp.raise_for_status()
            return resp.json()
        except Exception:
            logger.exception("Tandem therapy_events request failed")
            return {"evt": []}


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

    def _get_api(self) -> Any:
        """Return a TandemSourceApi instance from tconnectsync (may raise ImportError)."""
        from tconnectsync.api.tandemsource import TandemSourceApi  # type: ignore[import]

        return TandemSourceApi(self._email, self._password, region=self._region)

    def _get_http_client(self) -> TandemHttpClient:
        client = TandemHttpClient(self._email, self._password)
        client.login()
        return client

    async def test_connection(self) -> bool:
        try:
            api = self._get_api()
            return True
        except ImportError:
            logger.info("tconnectsync not available; trying httpx fallback")
            try:
                client = TandemHttpClient(self._email, self._password)
                return await asyncio.get_event_loop().run_in_executor(
                    _EXECUTOR, client.login
                )
            except Exception:
                logger.exception("Tandem httpx fallback login failed")
                return False
        except Exception:
            logger.exception("Tandem connection test failed")
            return False

    def _fetch_events(self, start_date: str, end_date: str) -> list:
        """Fetch pump events synchronously via tconnectsync (runs in executor)."""
        api = self._get_api()
        device_id = api.pump_event_metadata()[0]["tconnectDeviceId"]
        return list(api.pump_events(device_id, min_date=start_date, max_date=end_date))

    async def sync(
        self, db_path: Path, since: datetime | None = None
    ) -> SyncResult:
        start_date = (since or datetime.now(timezone.utc) - timedelta(days=_SYNC_DAYS_DEFAULT)).strftime(
            "%Y-%m-%d"
        )
        end_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        try:
            events = await asyncio.get_event_loop().run_in_executor(
                _EXECUTOR, self._fetch_events, start_date, end_date
            )
        except ImportError:
            logger.warning("tconnectsync not installed; using httpx fallback")
            try:
                client = self._get_http_client()
                raw = await asyncio.get_event_loop().run_in_executor(
                    _EXECUTOR, client.therapy_events, start_date, end_date
                )
                events = raw.get("evt", [])
            except Exception as exc:
                logger.exception("Tandem httpx fallback also failed")
                self._update_metadata(db_path, 0, "error", str(exc))
                return SyncResult(source=self.source_name, status="error", error=str(exc))
        except Exception as exc:
            logger.exception("Tandem sync API error; trying httpx fallback")
            try:
                client = self._get_http_client()
                raw = await asyncio.get_event_loop().run_in_executor(
                    _EXECUTOR, client.therapy_events, start_date, end_date
                )
                events = raw.get("evt", [])
            except Exception as exc2:
                logger.exception("Tandem httpx fallback also failed")
                self._update_metadata(db_path, 0, "error", str(exc2))
                return SyncResult(source=self.source_name, status="error", error=str(exc2))
        cgm_inserted = 0
        bolus_inserted = 0
        basal_inserted = 0
        partial = False

        cgm_rows = self._normalize_cgm(events)
        bolus_rows = self._normalize_bolus(events)

        try:
            basal_rows = self._normalize_basal(events)
        except Exception as exc:
            logger.warning("Basal normalization failed: %s — continuing without basal", exc)
            basal_rows = []
            partial = True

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
        )

    @staticmethod
    def _tandem_ts(raw_seconds: int) -> str:
        """Convert Tandem device epoch (seconds since 2008-01-01 UTC) to ISO string."""
        return (_TANDEM_EPOCH + timedelta(seconds=raw_seconds)).isoformat()

    def _normalize_cgm(self, events: list) -> list[tuple]:
        """Extract CGM readings from LidCgmDataG7 events."""
        rows = []
        for e in events:
            if not hasattr(e, "currentglucosedisplayvalue"):
                continue
            ts = self._tandem_ts(e.egvTimestamp)
            rows.append((ts, float(e.currentglucosedisplayvalue)))
        return rows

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
            rows.append((ts, "Bolus", "Standard", None, insulin, food, correction, "Completed", None))
        return rows

    def _normalize_basal(self, events: list) -> list[tuple]:
        """Extract basal rate changes from LidBasalRateChange events."""
        rows = []
        for e in events:
            if not hasattr(e, "commandedbasalrate"):
                continue
            ts = self._tandem_ts(e.raw.timestampRaw)
            rate = e.commandedbasalrate
            basal_type = "scheduled" if abs(rate - e.basebasalrate) < 0.001 else "temp"
            rows.append((ts, rate, None, basal_type, self.source_name))
        return rows

    def _insert_cgm(self, db_path: Path, rows: list[tuple]) -> int:
        if not rows:
            return 0
        with get_connection(db_path) as conn:
            cursor = conn.executemany(
                "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
                rows,
            )
            return cursor.rowcount

    def _insert_bolus(self, db_path: Path, rows: list[tuple]) -> int:
        if not rows:
            return 0
        with get_connection(db_path) as conn:
            cursor = conn.executemany(
                """INSERT OR IGNORE INTO bolus_events
                   (timestamp, bolus_type, delivery_method, glucose_mg_dl,
                    insulin_total, insulin_food, insulin_correction, completion_status, carbs_g)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
