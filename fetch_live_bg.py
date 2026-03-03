# -*- coding: utf-8 -*-
"""Diagnostic: authenticate with Tandem Source and fetch the latest CGM reading.

Run from project root with venv active:
    python fetch_live_bg.py

Reads credentials from .env (TANDEM_EMAIL, TANDEM_PASSWORD, TANDEM_REGION).
Uses tconnectsync TandemSourceApi (the only supported auth path — PKCE OIDC).
"""
import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)
logger = logging.getLogger(__name__)

# Tandem device timestamps are seconds since 2008-01-01 UTC
_TANDEM_EPOCH = datetime(2008, 1, 1, tzinfo=timezone.utc)


def tandem_ts_to_dt(raw_seconds: int) -> datetime:
    return _TANDEM_EPOCH + timedelta(seconds=raw_seconds)


def find_latest_cgm(events) -> tuple[datetime, float] | None:
    """Scan tconnectsync event objects for CGM readings, return (timestamp, glucose)."""
    best_ts: datetime | None = None
    best_val: float | None = None

    for e in events:
        glucose = getattr(e, "currentglucosedisplayvalue", None)
        ts_raw = getattr(e, "egvTimestamp", None)
        if glucose is None or ts_raw is None:
            continue
        ts = tandem_ts_to_dt(ts_raw)
        if best_ts is None or ts > best_ts:
            best_ts = ts
            best_val = float(glucose)

    if best_ts is None:
        return None
    return best_ts, best_val


def run(email: str, password: str, region: str) -> None:
    try:
        from tconnectsync.api.tandemsource import TandemSourceApi
    except ImportError:
        logger.error("tconnectsync is not installed. Run: pip install tconnectsync setuptools==68.0.0")
        sys.exit(1)

    logger.info("Connecting to Tandem Source (%s region)...", region)
    try:
        api = TandemSourceApi(email, password, region=region)
    except Exception:
        logger.exception("Authentication failed")
        sys.exit(1)

    logger.info("Authenticated. pumperId=%s accountId=%s", api.pumperId, api.accountId)

    # Get device list
    metadata = api.pump_event_metadata()
    if not metadata:
        logger.error("No pumps found on this account")
        sys.exit(1)

    device = metadata[0]
    device_id = device["tconnectDeviceId"]
    logger.info(
        "Pump: serial=%s model=%s deviceId=%s lastUpload=%s",
        device.get("serialNumber"),
        device.get("modelNumber"),
        device_id,
        device.get("lastUpload"),
    )

    # Fetch a 3-day window. max_date is exclusive in the tconnectsync API,
    # so we set it to tomorrow to ensure today's readings are included.
    now = datetime.now(timezone.utc)
    start_date = (now - timedelta(days=2)).strftime("%Y-%m-%d")
    end_date = (now + timedelta(days=1)).strftime("%Y-%m-%d")
    logger.info("Fetching events from %s to %s...", start_date, end_date)

    events = api.pump_events(device_id, min_date=start_date, max_date=end_date)
    all_events = list(events)
    logger.info("Total events decoded: %d", len(all_events))

    result = find_latest_cgm(all_events)
    if result is None:
        logger.warning("No CGM readings found in events.")
        # Show what event types are present to help debug
        types = set()
        for e in all_events:
            t = getattr(e, "__class__", None)
            if t:
                types.add(t.__name__)
        logger.info("Event types present: %s", types)
        sys.exit(0)

    ts, glucose = result
    age_mins = (now - ts).total_seconds() / 60

    print()
    print("=" * 50)
    print("  Latest CGM reading (Tandem Source)")
    print(f"  Glucose : {glucose:.0f} mg/dL")
    print(f"  Time    : {ts.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print(f"  Age     : {age_mins:.1f} minutes ago")
    print(f"  Device  : {device.get('serialNumber', 'unknown')}")
    print("=" * 50)


def main() -> None:
    load_dotenv()

    email = os.getenv("TANDEM_EMAIL", "").strip()
    password = os.getenv("TANDEM_PASSWORD", "").strip()
    region = os.getenv("TANDEM_REGION", "US").strip()

    if not email or not password:
        logger.error("TANDEM_EMAIL and TANDEM_PASSWORD must be set in .env")
        sys.exit(1)

    logger.info("Region=%s  Email=%s", region, email)
    run(email, password, region)


if __name__ == "__main__":
    main()
