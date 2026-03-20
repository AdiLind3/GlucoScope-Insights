# -*- coding: utf-8 -*-
"""One-off diagnostic: show unique eventType values from NS treatments.

Run from repo root with venv active:
    .venv/Scripts/python.exe scripts/diagnose_ns_treatments.py

Reads NS_URL and NS_API_SECRET from .env automatically.
"""
import hashlib
import logging
import sys
from collections import Counter

import httpx
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


def _auth_headers(api_secret: str) -> dict:
    hashed = hashlib.sha1(api_secret.encode()).hexdigest()
    return {"api-secret": hashed, "Accept": "application/json"}


def main() -> None:
    import os
    url = os.getenv("NIGHTSCOUT_URL", "").rstrip("/")
    secret = os.getenv("NIGHTSCOUT_API_SECRET", "")
    if not url or not secret:
        logger.error("NIGHTSCOUT_URL and NIGHTSCOUT_API_SECRET must be set in .env")
        sys.exit(1)

    params = {"count": 500}
    logger.info("Fetching up to %d treatments from %s ...", params["count"], url)

    resp = httpx.get(
        f"{url}/api/v1/treatments.json",
        headers=_auth_headers(secret),
        params=params,
        timeout=15.0,
    )
    if resp.status_code != 200:
        logger.error("HTTP %d: %s", resp.status_code, resp.text[:200])
        sys.exit(1)

    treatments = resp.json()
    logger.info("Received %d treatments", len(treatments))

    event_types: Counter = Counter()
    for t in treatments:
        et = t.get("eventType") or "(missing)"
        event_types[et] += 1

    logger.info("--- eventType distribution (last 500 treatments) ---")
    for et, count in event_types.most_common():
        logger.info("  %4d  %s", count, et)

    logger.info("--- sample Meal Bolus / Correction Bolus (if any) ---")
    for t in treatments:
        et = t.get("eventType") or ""
        if "bolus" in et.lower() or "meal" in et.lower():
            logger.info(
                "  eventType=%r  insulin=%s  carbs=%s  created_at=%s",
                et, t.get("insulin"), t.get("carbs"), t.get("created_at"),
            )
            break
    else:
        logger.info("  (none found in sample — check eventType list above)")


if __name__ == "__main__":
    main()
