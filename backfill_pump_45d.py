# -*- coding: utf-8 -*-
"""Day-by-day backfill of pump data (CGM, bolus, basal) from Tandem Source.

Authenticates once against Tandem Source via tconnectsync, then walks the
requested window one calendar day at a time. Each day is fetched, normalized and
written independently so a single failed day never aborts the whole run.

Idempotent: every insert is INSERT OR IGNORE (CGM also gets a 60s fuzzy check
against existing readings), so re-running only fills gaps.

Usage:
    .venv/Scripts/python.exe backfill_pump_45d.py --days 45
    .venv/Scripts/python.exe backfill_pump_45d.py --start 2026-07-16 --end 2026-08-30
    .venv/Scripts/python.exe backfill_pump_45d.py --days 45 --skip-cgm   # insulin only
"""
import argparse
import logging
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv

from src.config.settings import get_sync_settings
from src.database.connection import init_db
from src.services.adapters.tandem_adapter import TandemAdapter

load_dotenv(Path(__file__).parent / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("backfill_pump")

DB_PATH = Path("glucovision.db")


def _resolve_window(args: argparse.Namespace) -> tuple[datetime, datetime]:
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    if args.start:
        start = datetime.fromisoformat(args.start).replace(tzinfo=timezone.utc)
        end = datetime.fromisoformat(args.end).replace(tzinfo=timezone.utc) if args.end else today
    else:
        end = today
        start = end - timedelta(days=args.days)
    return start, end


def backfill(adapter: TandemAdapter, start: datetime, end: datetime,
             db_path: Path, skip_cgm: bool) -> None:
    api = adapter._get_api()
    device_id = adapter._device_id(api)
    logger.info("Authenticated. Backfilling %s -> %s (device %s)",
                start.date(), end.date(), device_id)

    totals = {"cgm": 0, "bolus": 0, "basal": 0, "failed": 0}
    day = start
    while day <= end:
        d0 = day.strftime("%Y-%m-%d")
        d1 = (day + timedelta(days=1)).strftime("%Y-%m-%d")
        try:
            events = list(api.pump_events(device_id, min_date=d0, max_date=d1))
            cgm_n = 0 if skip_cgm else adapter._insert_cgm(db_path, adapter._normalize_cgm(events))
            bolus_n = adapter._insert_bolus(db_path, adapter._normalize_bolus(events))
            try:
                basal_n = adapter._insert_basal(db_path, adapter._normalize_basal(events))
            except Exception as exc:
                logger.warning("  %s basal normalize failed: %s", d0, exc)
                basal_n = 0
            totals["cgm"] += cgm_n
            totals["bolus"] += bolus_n
            totals["basal"] += basal_n
            logger.info("  %s  events=%-5d cgm+=%-4d bolus+=%-3d basal+=%-4d",
                        d0, len(events), cgm_n, bolus_n, basal_n)
        except Exception:
            logger.exception("  %s FAILED — skipping", d0)
            totals["failed"] += 1
        day += timedelta(days=1)
        time.sleep(0.5)  # be gentle on the Tandem API

    adapter._update_metadata(
        db_path, totals["cgm"] + totals["bolus"] + totals["basal"],
        "success" if not totals["failed"] else "partial", None,
    )
    logger.info("Done. CGM +%d, bolus +%d, basal +%d (%d day(s) failed)",
                totals["cgm"], totals["bolus"], totals["basal"], totals["failed"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill pump data from Tandem Source")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--days", type=int, default=45, help="Days back to backfill (default: 45)")
    group.add_argument("--start", type=str, help="Start date YYYY-MM-DD (use with --end)")
    parser.add_argument("--end", type=str, help="End date YYYY-MM-DD (default: today)")
    parser.add_argument("--skip-cgm", action="store_true", help="Only backfill bolus + basal")
    parser.add_argument("--db", type=str, default=str(DB_PATH), help="SQLite path")
    args = parser.parse_args()

    settings = get_sync_settings()
    if not (settings.tandem_email and settings.tandem_password):
        logger.error("TANDEM_EMAIL / TANDEM_PASSWORD not set in .env")
        sys.exit(1)

    db_path = Path(args.db)
    init_db(db_path)

    adapter = TandemAdapter(
        email=settings.tandem_email,
        password=settings.tandem_password,
        timezone=settings.tandem_timezone,
        region=settings.tandem_region,
    )
    start, end = _resolve_window(args)
    backfill(adapter, start, end, db_path, args.skip_cgm)


if __name__ == "__main__":
    main()
