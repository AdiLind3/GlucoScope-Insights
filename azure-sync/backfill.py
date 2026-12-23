# -*- coding: utf-8 -*-
"""Backfill Tandem Source -> Nightscout for a date range, including gaps mid-range.

Usage (from azure-sync/ with venv active):
    python backfill.py --start 2026-03-21 --end 2026-03-25 --dry-run
    python backfill.py --start 2026-03-21 --end 2026-03-25

Reads credentials from local.settings.json in the same directory.

tconnectsync itself only uploads events newer than the last uploaded one, so it cannot
fill a gap that has later data after it. This script diffs by pump event id instead.
"""
import argparse
import hashlib
import json
import logging
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

FEATURES = ["BASAL", "BOLUS", "PUMP_EVENTS"]
BATCH_SIZE = 200
REQUEST_TIMEOUT_SECONDS = 60
MAX_EXISTING = 100_000


class CaptureNightscout:
    """Stands in for NightscoutApi: collects what tconnectsync would upload."""

    def __init__(self) -> None:
        self.entries: list[dict] = []

    def last_uploaded_entry(self, *_args: object, **_kwargs: object) -> None:
        return None

    def upload_entry(self, entry: dict, entity: str = "treatments") -> None:
        if entity != "treatments":
            raise ValueError(f"Unexpected Nightscout entity: {entity}")
        self.entries.append(entry)


def _type_and_second(entry: dict) -> tuple[str, int]:
    created_at = datetime.fromisoformat(entry["created_at"].replace("Z", "+00:00"))
    return entry["eventType"], round(created_at.timestamp())


def find_missing_entries(planned: list[dict], existing: list[dict]) -> list[dict]:
    """Nightscout upserts on (eventType, created_at), so matches on either key are skipped."""
    known_ids = {e["pump_event_id"] for e in existing if e.get("pump_event_id")}
    known_keys = {_type_and_second(e) for e in existing}
    return [
        e
        for e in planned
        if e["pump_event_id"] not in known_ids and _type_and_second(e) not in known_keys
    ]


def load_settings() -> None:
    settings_path = Path(__file__).parent / "local.settings.json"
    if not settings_path.exists():
        logger.error("local.settings.json not found at %s", settings_path)
        sys.exit(1)
    with open(settings_path, encoding="utf-8") as f:
        data = json.load(f)
    for key, value in data.get("Values", {}).items():
        os.environ.setdefault(key, str(value))
    logger.info("Loaded credentials from local.settings.json")


def _nightscout_request(method: str, **kwargs: object) -> list[dict]:
    import requests

    response = requests.request(
        method,
        os.environ["NS_URL"].rstrip("/") + "/api/v1/treatments.json",
        headers={"api-secret": hashlib.sha1(os.environ["NS_SECRET"].encode()).hexdigest()},
        timeout=REQUEST_TIMEOUT_SECONDS,
        **kwargs,
    )
    response.raise_for_status()
    return response.json()


def fetch_existing(start: datetime, end: datetime) -> list[dict]:
    margin = timedelta(days=1)
    params = {
        "find[created_at][$gte]": (start - margin).isoformat(),
        "find[created_at][$lte]": (end + margin).isoformat(),
        "count": MAX_EXISTING,
    }
    return _nightscout_request("GET", params=params)


def fetch_planned(start: datetime, end: datetime) -> list[dict]:
    from tconnectsync import (  # type: ignore[import]
        TandemSourceChooseDevice,
        TandemSourceProcessTimeRange,
        TConnectApi,
        secret,
    )

    secret.PUMP_SERIAL_NUMBER = None
    tconnect = TConnectApi(
        os.environ["TCONNECT_EMAIL"],
        os.environ["TCONNECT_PASSWORD"],
        os.environ.get("TCONNECT_REGION", "EU"),
    )
    device = TandemSourceChooseDevice(secret, tconnect).choose()
    capture = CaptureNightscout()
    TandemSourceProcessTimeRange(
        tconnect, capture, device, pretend=False, secret=secret, features=FEATURES
    ).process(start, end)
    return capture.entries


def upload(entries: list[dict]) -> None:
    for i in range(0, len(entries), BATCH_SIZE):
        _nightscout_request("POST", json=entries[i : i + BATCH_SIZE])
        logger.info("Uploaded %d/%d", min(i + BATCH_SIZE, len(entries)), len(entries))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Backfill Tandem -> Nightscout")
    parser.add_argument("--start", required=True, help="Start date YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="End date YYYY-MM-DD (inclusive)")
    parser.add_argument("--dry-run", action="store_true", help="Report only, upload nothing")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    start = datetime.strptime(args.start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    end = datetime.strptime(args.end, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    end = min(end + timedelta(days=1, seconds=-1), datetime.now(timezone.utc))
    if end < start:
        logger.error("--end must be >= --start, and --start must not be in the future")
        sys.exit(1)

    load_settings()
    # tconnectsync logs every request and entry at INFO, including the Tandem token claims.
    logging.getLogger("tconnectsync").setLevel(logging.WARNING)

    missing = find_missing_entries(fetch_planned(start, end), fetch_existing(start, end))
    by_type = dict(Counter(e["eventType"] for e in missing))
    logger.info("Missing %d entries: %s", len(missing), by_type)
    if args.dry_run:
        logger.info("Dry run, nothing uploaded")
        return
    upload(missing)
    logger.info("Backfill complete")


if __name__ == "__main__":
    main()
