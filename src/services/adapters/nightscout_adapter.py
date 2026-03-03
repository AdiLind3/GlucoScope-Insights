# -*- coding: utf-8 -*-
"""NightscoutAdapter — pulls CGM, bolus, basal, and profile from Nightscout REST API v1."""
import hashlib
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src.database.connection import get_connection
from src.services.data_source_base import DataSourceAdapter, SyncResult

logger = logging.getLogger(__name__)

_TIMEOUT = 15.0
_TREATMENT_TYPES_BOLUS = {"Meal Bolus", "Correction Bolus", "SMB"}
_TREATMENT_TYPES_BASAL = {"Temp Basal"}


class NightscoutAdapter(DataSourceAdapter):
    """Sync data from a Nightscout instance into GlucoVision's SQLite database."""

    source_name = "nightscout"

    def __init__(self, url: str, api_secret: str) -> None:
        self._url = url.rstrip("/")
        self._api_secret = api_secret

    def is_configured(self) -> bool:
        return bool(self._url and self._api_secret)

    def _auth_headers(self) -> dict[str, str]:
        hashed = hashlib.sha1(self._api_secret.encode()).hexdigest()
        return {"api-secret": hashed, "Accept": "application/json"}

    async def test_connection(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                resp = await client.get(
                    f"{self._url}/api/v1/status.json",
                    headers=self._auth_headers(),
                )
            return resp.status_code == 200
        except Exception:
            logger.exception("Nightscout connection test failed")
            return False

    async def sync(
        self, db_path: Path, since: datetime | None = None
    ) -> SyncResult:
        params: dict[str, Any] = {"count": 1000}
        if since:
            iso = since.isoformat()
            params["find[dateString][$gte]"] = iso
            params["find[created_at][$gte]"] = iso

        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                entries_resp = await client.get(
                    f"{self._url}/api/v1/entries.json",
                    headers=self._auth_headers(),
                    params={"count": params["count"]},
                )
                if entries_resp.status_code == 401:
                    raise PermissionError("Nightscout authentication failed (401)")
                if entries_resp.status_code >= 400:
                    raise RuntimeError(
                        f"Nightscout entries fetch failed: HTTP {entries_resp.status_code}"
                    )

                treatments_resp = await client.get(
                    f"{self._url}/api/v1/treatments.json",
                    headers=self._auth_headers(),
                    params={"count": params["count"]},
                )
                if treatments_resp.status_code >= 400:
                    raise RuntimeError(
                        f"Nightscout treatments fetch failed: HTTP {treatments_resp.status_code}"
                    )

                profile_resp = await client.get(
                    f"{self._url}/api/v1/profile/current",
                    headers=self._auth_headers(),
                )
        except (PermissionError, RuntimeError) as exc:
            logger.error("Nightscout sync error: %s", exc)
            self._update_metadata(db_path, 0, "error", str(exc))
            return SyncResult(source=self.source_name, status="error", error=str(exc))
        except Exception as exc:
            logger.exception("Nightscout sync unexpected error")
            self._update_metadata(db_path, 0, "error", str(exc))
            return SyncResult(source=self.source_name, status="error", error=str(exc))

        entries = entries_resp.json() if entries_resp.status_code == 200 else []
        treatments = (
            treatments_resp.json() if treatments_resp.status_code == 200 else []
        )
        profile_data = (
            profile_resp.json()
            if profile_resp.status_code == 200
            else {}
        )

        latest_ts = self._max_cgm_timestamp(entries)
        cgm_inserted = self._store_cgm(db_path, entries)
        bolus_inserted = self._store_bolus(db_path, treatments)
        basal_inserted = self._store_basal(db_path, treatments)
        profile_updated = self._store_profile(db_path, profile_data)

        total = cgm_inserted + bolus_inserted + basal_inserted
        self._update_metadata(db_path, total, "success", None)
        logger.info(
            "Nightscout sync — cgm: %d, bolus: %d, basal: %d",
            cgm_inserted,
            bolus_inserted,
            basal_inserted,
        )
        return SyncResult(
            source=self.source_name,
            cgm_count=cgm_inserted,
            bolus_count=bolus_inserted,
            basal_count=basal_inserted,
            profile_updated=profile_updated,
            status="success",
            latest_reading_ts=latest_ts,
        )

    @staticmethod
    def _max_cgm_timestamp(entries: list[dict]) -> datetime | None:
        latest: datetime | None = None
        for entry in entries:
            ts_str = entry.get("dateString", "")
            if not ts_str:
                continue
            try:
                ts = datetime.fromisoformat(
                    ts_str.replace("Z", "").replace(".000", "")
                ).replace(tzinfo=timezone.utc)
                if latest is None or ts > latest:
                    latest = ts
            except ValueError:
                pass
        return latest

    def _store_cgm(self, db_path: Path, entries: list[dict]) -> int:
        rows = []
        for entry in entries:
            sgv = entry.get("sgv")
            ts = entry.get("dateString", "")
            if sgv is None or not ts:
                continue
            ts_clean = ts.replace("Z", "").replace(".000", "")
            rows.append((ts_clean, float(sgv)))
        if not rows:
            return 0
        with get_connection(db_path) as conn:
            cursor = conn.executemany(
                "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
                rows,
            )
            return cursor.rowcount

    def _store_bolus(self, db_path: Path, treatments: list[dict]) -> int:
        rows = []
        for t in treatments:
            if t.get("eventType") not in _TREATMENT_TYPES_BOLUS:
                continue
            ts = (t.get("created_at") or "").replace("Z", "").replace(".000", "")
            if not ts:
                continue
            insulin = t.get("insulin") or 0.0
            carbs = t.get("carbs") or 0.0
            glucose = t.get("glucose") or None
            rows.append((
                ts, "Food" if t.get("eventType") == "Meal Bolus" else "Correction",
                "Standard", glucose, float(insulin), float(insulin), 0.0,
                "Completed", float(carbs) if carbs else None,
            ))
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

    def _store_basal(self, db_path: Path, treatments: list[dict]) -> int:
        rows = []
        for t in treatments:
            if t.get("eventType") not in _TREATMENT_TYPES_BASAL:
                continue
            ts = (t.get("created_at") or "").replace("Z", "").replace(".000", "")
            if not ts:
                continue
            rate = t.get("rate") or 0.0
            duration = t.get("duration") or None
            rows.append((ts, float(rate), duration, "temp", self.source_name))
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

    def _store_profile(self, db_path: Path, profile_data: dict) -> bool:
        if not profile_data:
            return False
        default_name = profile_data.get("defaultProfile", "Default")
        store = profile_data.get("store", {})
        profile = store.get(default_name, {})
        if not profile:
            return False

        now = datetime.now(timezone.utc).isoformat()
        carb_ratios = {item["time"]: item["value"] for item in profile.get("carbratio", [])}
        sens = {item["time"]: item["value"] for item in profile.get("sens", [])}
        basals = {item["time"]: item["value"] for item in profile.get("basal", [])}

        all_times = sorted(set(carb_ratios) | set(sens) | set(basals))
        rows = []
        for time_block in all_times:
            rows.append((
                default_name, now, None, time_block,
                carb_ratios.get(time_block),
                sens.get(time_block),
                basals.get(time_block),
                self.source_name,
            ))
        if not rows:
            return False
        with get_connection(db_path) as conn:
            conn.executemany(
                """INSERT OR REPLACE INTO pump_profiles
                   (profile_name, effective_from, effective_to, time_block,
                    ic_ratio, isf, basal_rate, source)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                rows,
            )
        return True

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
