# -*- coding: utf-8 -*-
"""Backfill Tandem Source -> Nightscout for a date range.

Usage (from azure-sync/ with venv active):
    python backfill.py --start 2026-03-21 --end 2026-03-25

Reads credentials from local.settings.json in the same directory.
Syncs one day at a time to avoid long-running API calls.
"""
import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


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


def sync_day(tconnect, nightscout, device, secret, day: datetime) -> int:
    from tconnectsync import TandemSourceProcessTimeRange  # type: ignore[import]

    time_start = day.replace(hour=0, minute=0, second=0, microsecond=0)
    time_end = day.replace(hour=23, minute=59, second=59, microsecond=0)
    added, _ = TandemSourceProcessTimeRange(
        tconnect, nightscout, device, pretend=False, secret=secret
    ).process(time_start, time_end)
    return added


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill Tandem -> Nightscout")
    parser.add_argument("--start", required=True, help="Start date YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="End date YYYY-MM-DD (inclusive)")
    args = parser.parse_args()

    start = datetime.strptime(args.start, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    end = datetime.strptime(args.end, "%Y-%m-%d").replace(tzinfo=timezone.utc)

    if end < start:
        logger.error("--end must be >= --start")
        sys.exit(1)

    load_settings()

    from tconnectsync import (  # type: ignore[import]
        NightscoutApi,
        TConnectApi,
        TandemSourceChooseDevice,
    )
    from tconnectsync import secret  # type: ignore[import]

    secret.PUMP_SERIAL_NUMBER = None

    tconnect = TConnectApi(
        os.environ["TCONNECT_EMAIL"],
        os.environ["TCONNECT_PASSWORD"],
        os.environ.get("TCONNECT_REGION", "EU"),
    )
    nightscout = NightscoutApi(os.environ["NS_URL"], os.environ["NS_SECRET"])
    device = TandemSourceChooseDevice(secret, tconnect).choose()

    current = start
    total_added = 0
    failed_days = 0
    days_count = (end - start).days + 1

    logger.info("Backfilling %d days: %s to %s", days_count, args.start, args.end)

    while current <= end:
        day_str = current.strftime("%Y-%m-%d")
        logger.info("Syncing %s ...", day_str)
        try:
            added = sync_day(tconnect, nightscout, device, secret, current)
            total_added += added
            logger.info("  %s: %d events pushed", day_str, added)
        except Exception:
            logger.exception("  %s: sync failed, skipping", day_str)
            failed_days += 1
        current += timedelta(days=1)

    logger.info(
        "Backfill complete: %d total events pushed across %d days (%d failed)",
        total_added,
        days_count,
        failed_days,
    )


if __name__ == "__main__":
    main()
