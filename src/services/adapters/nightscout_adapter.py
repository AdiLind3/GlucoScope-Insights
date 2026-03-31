# -*- coding: utf-8 -*-
"""NightscoutAdapter — pulls CGM, bolus, basal, and profile from Nightscout REST API v1."""
import asyncio
import hashlib
import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

from src.database.connection import get_connection
from src.services.data_source_base import DataSourceAdapter, SyncResult

logger = logging.getLogger(__name__)

_TIMEOUT = 15.0
_TREATMENT_TYPES_BOLUS = {"Meal Bolus", "Correction Bolus", "SMB", "Combo Bolus"}
_TREATMENT_TYPES_BASAL = {"Temp Basal"}
_TREATMENT_TYPES_CARB_ONLY = {"Carbs Only", "Carb Correction"}
_TREATMENT_TYPES_SITE_CHANGE = {"Site Change", "Cannula Change", "Reservoir Change"}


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

    @staticmethod
    def _build_params(since: datetime | None) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return (entry_params, treatment_params) for the Nightscout API requests."""
        count = 1000
        if since:
            since_aware = since if since.tzinfo else since.replace(tzinfo=timezone.utc)
            days_back = max(1, (datetime.now(timezone.utc) - since_aware).days + 1)
            count = max(1000, days_back * 300)
        entry_params: dict[str, Any] = {"count": count}
        treatment_params: dict[str, Any] = {"count": count}
        if since:
            iso = since.isoformat()
            entry_params["find[dateString][$gte]"] = iso
            treatment_params["find[created_at][$gte]"] = iso
        return entry_params, treatment_params

    async def sync(
        self, db_path: Path, since: datetime | None = None
    ) -> SyncResult:
        entry_params, treatment_params = self._build_params(since)

        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
                entries_resp = await client.get(
                    f"{self._url}/api/v1/entries.json",
                    headers=self._auth_headers(),
                    params=entry_params,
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
                    params=treatment_params,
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
            await asyncio.to_thread(self._update_metadata, db_path, 0, "error", str(exc))
            return SyncResult(source=self.source_name, status="error", error=str(exc))
        except Exception as exc:
            logger.exception("Nightscout sync unexpected error")
            await asyncio.to_thread(self._update_metadata, db_path, 0, "error", str(exc))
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
        cgm_inserted = await asyncio.to_thread(self._store_cgm, db_path, entries)
        bolus_inserted = await asyncio.to_thread(self._store_bolus, db_path, treatments)
        basal_inserted = await asyncio.to_thread(self._store_basal, db_path, treatments)
        carb_only_inserted = await asyncio.to_thread(self._store_carb_only, db_path, treatments)
        site_changes_inserted = await asyncio.to_thread(self._store_site_changes, db_path, treatments)
        try:
            profile_updated = await asyncio.to_thread(self._store_profile, db_path, profile_data)
        except Exception as exc:
            logger.warning("Profile storage failed: %s", exc)
            profile_updated = False

        total = cgm_inserted + bolus_inserted + basal_inserted + carb_only_inserted + site_changes_inserted
        await asyncio.to_thread(self._update_metadata, db_path, total, "success", None)
        logger.info(
            "Nightscout sync — entries_fetched: %d, cgm: %d, bolus: %d, basal: %d, carb_only: %d, site_changes: %d, latest_ts: %s",
            len(entries),
            cgm_inserted,
            bolus_inserted,
            basal_inserted,
            carb_only_inserted,
            site_changes_inserted,
            latest_ts.isoformat() if latest_ts else "none",
        )
        if cgm_inserted == 0 and entries:
            logger.warning(
                "Nightscout returned %d entries but 0 were inserted — "
                "all may already exist or timestamps failed to parse. "
                "Latest dateString from Nightscout: %s",
                len(entries),
                entries[0].get("dateString", "missing"),
            )
        return SyncResult(
            source=self.source_name,
            cgm_count=cgm_inserted,
            bolus_count=bolus_inserted + carb_only_inserted,
            basal_count=basal_inserted,
            site_changes_count=site_changes_inserted,
            profile_updated=profile_updated,
            status="success",
            latest_reading_ts=latest_ts,
        )

    @staticmethod
    def _epoch_to_utc_str(epoch_ms: int | float) -> str:
        """Convert Nightscout epoch-ms (always UTC) to ISO string without tz suffix."""
        return datetime.fromtimestamp(epoch_ms / 1000.0, tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%S"
        )

    @staticmethod
    def _max_cgm_timestamp(entries: list[dict]) -> datetime | None:
        latest: datetime | None = None
        for entry in entries:
            epoch = entry.get("date")
            if not epoch:
                continue
            try:
                ts = datetime.fromtimestamp(float(epoch) / 1000.0, tz=timezone.utc)
                if latest is None or ts > latest:
                    latest = ts
            except (ValueError, OSError):
                logger.warning("Could not parse epoch for max-timestamp calculation: %s", epoch)
        return latest

    def _store_cgm(self, db_path: Path, entries: list[dict]) -> int:
        rows = []
        for entry in entries:
            sgv = entry.get("sgv")
            epoch = entry.get("date")
            if sgv is None or not epoch:
                continue
            try:
                ts_clean = self._epoch_to_utc_str(float(epoch))
            except (ValueError, OSError):
                logger.warning("Malformed epoch in Nightscout entry, skipping: %s", epoch)
                continue
            try:
                self._validate_ts(ts_clean)
            except ValueError:
                logger.warning("Future-dated Nightscout CGM entry skipped (ts=%s)", ts_clean)
                continue
            rows.append((ts_clean, float(sgv)))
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
                    "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl, source) VALUES (?, ?, ?)",
                    (ts, glucose, self.source_name),
                )
                inserted += 1
        return inserted

    _BOLUS_TYPE_MAP = {"Meal Bolus": "Food", "Combo Bolus": "Combo"}

    def _store_bolus(self, db_path: Path, treatments: list[dict]) -> int:
        rows = []
        for t in treatments:
            if t.get("eventType") not in _TREATMENT_TYPES_BOLUS:
                continue
            ts = (t.get("created_at") or "").replace("Z", "").replace(".000", "")
            if not ts:
                continue
            try:
                self._validate_ts(ts)
            except ValueError:
                logger.warning("Future-dated bolus treatment skipped (ts=%s)", ts)
                continue
            insulin = t.get("insulin") or 0.0
            carbs = t.get("carbs") or 0.0
            glucose = t.get("glucose") or None
            bolus_type = self._BOLUS_TYPE_MAP.get(t.get("eventType", ""), "Correction")
            rows.append((
                ts, bolus_type,
                "Standard", glucose, float(insulin), float(insulin), 0.0,
                "Completed", float(carbs) if carbs else None, self.source_name,
            ))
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

    def _store_basal(self, db_path: Path, treatments: list[dict]) -> int:
        rows = []
        for t in treatments:
            if t.get("eventType") not in _TREATMENT_TYPES_BASAL:
                continue
            ts = (t.get("created_at") or "").replace("Z", "").replace(".000", "")
            if not ts:
                continue
            try:
                self._validate_ts(ts)
            except ValueError:
                logger.warning("Future-dated basal treatment skipped (ts=%s)", ts)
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

    def _store_carb_only(self, db_path: Path, treatments: list[dict]) -> int:
        """Store Carbs Only / Carb Correction treatments as bolus events with zero insulin."""
        rows = []
        for t in treatments:
            if t.get("eventType") not in _TREATMENT_TYPES_CARB_ONLY:
                continue
            ts = (t.get("created_at") or "").replace("Z", "").replace(".000", "")
            if not ts:
                continue
            try:
                self._validate_ts(ts)
            except ValueError:
                logger.warning("Future-dated carb-only treatment skipped (ts=%s)", ts)
                continue
            carbs = t.get("carbs") or 0.0
            if not carbs:
                continue
            rows.append((
                ts, "Carb", "Standard", None,
                0.0, 0.0, 0.0,
                "Completed", float(carbs), self.source_name,
            ))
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

    def _store_site_changes(self, db_path: Path, treatments: list[dict]) -> int:
        """Store Site Change / Cannula Change / Reservoir Change treatments."""
        rows = []
        for t in treatments:
            event_type = t.get("eventType") or ""
            if event_type not in _TREATMENT_TYPES_SITE_CHANGE:
                continue
            ts = (t.get("created_at") or "").replace("Z", "").replace(".000", "")
            if not ts:
                continue
            try:
                self._validate_ts(ts)
            except ValueError:
                logger.warning("Future-dated site change treatment skipped (ts=%s)", ts)
                continue
            change_type = event_type.lower().replace(" ", "_")
            note = t.get("notes") or t.get("note") or None
            rows.append((ts, change_type, note, self.source_name))
        if not rows:
            return 0
        with get_connection(db_path) as conn:
            cursor = conn.executemany(
                "INSERT OR IGNORE INTO site_changes (timestamp, change_type, note, source) VALUES (?, ?, ?, ?)",
                rows,
            )
            return cursor.rowcount

    def _store_profile(self, db_path: Path, profile_data: dict) -> bool:
        if not profile_data:
            return False
        if not isinstance(profile_data, dict):
            logger.warning("Nightscout profile response is not a dict (got %s), skipping", type(profile_data).__name__)
            return False
        default_name = profile_data.get("defaultProfile", "Default")
        store = profile_data.get("store", {})
        profile = store.get(default_name, {})
        if not profile:
            return False

        now = datetime.now(timezone.utc).isoformat()
        try:
            carb_ratios = {item["time"]: item["value"] for item in profile.get("carbratio", [])}
            sens = {item["time"]: item["value"] for item in profile.get("sens", [])}
            basals = {item["time"]: item["value"] for item in profile.get("basal", [])}
        except KeyError as exc:
            logger.warning("Nightscout profile has malformed entry, skipping profile storage: %s", exc)
            return False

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
