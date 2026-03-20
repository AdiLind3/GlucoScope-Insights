# -*- coding: utf-8 -*-
"""Verify local DB matches Nightscout ground truth.

Compares CGM counts, exact matches, and key metrics (TIR, mean glucose)
between the local SQLite DB and Nightscout over the last 3 days.

Run from repo root with venv active:
    .venv/Scripts/python.exe scripts/verify_data.py

Reads NIGHTSCOUT_URL and NIGHTSCOUT_API_SECRET from .env automatically.
"""
import asyncio
import hashlib
import logging
import os
import sqlite3
import statistics
from collections import Counter
from datetime import datetime, timedelta, timezone

import httpx
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

DB_PATH = "glucovision.db"


def _auth_headers(api_secret: str) -> dict:
    hashed = hashlib.sha1(api_secret.encode()).hexdigest()
    return {"api-secret": hashed, "Accept": "application/json"}


def _epoch_to_utc_str(epoch_ms: float) -> str:
    return datetime.fromtimestamp(epoch_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def _calc_tir(readings: list[float]) -> dict[str, str]:
    if not readings:
        return {}
    n = len(readings)
    return {
        "Very Low (<54)": f"{sum(1 for bg in readings if bg < 54) / n * 100:.1f}%",
        "Low (54-69)": f"{sum(1 for bg in readings if 54 <= bg < 70) / n * 100:.1f}%",
        "In Range (70-180)": f"{sum(1 for bg in readings if 70 <= bg <= 180) / n * 100:.1f}%",
        "High (181-250)": f"{sum(1 for bg in readings if 180 < bg <= 250) / n * 100:.1f}%",
        "Very High (>250)": f"{sum(1 for bg in readings if bg > 250) / n * 100:.1f}%",
    }


async def verify() -> None:
    ns_url = os.getenv("NIGHTSCOUT_URL", "").rstrip("/")
    ns_secret = os.getenv("NIGHTSCOUT_API_SECRET", "")
    if not ns_url or not ns_secret:
        logger.error("NIGHTSCOUT_URL and NIGHTSCOUT_API_SECRET must be set in .env")
        return

    now = datetime.now(timezone.utc)
    since = now - timedelta(days=3)
    since_str = since.strftime("%Y-%m-%dT%H:%M:%S")
    since_z = since_str + "Z"

    logger.info("--- Verification for period starting %s ---", since_str)

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        db_rows = conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings WHERE timestamp >= ? ORDER BY timestamp",
            (since_str,),
        ).fetchall()

    db_cgm = {(row["timestamp"], float(row["glucose_mg_dl"])) for row in db_rows}
    db_readings = [float(row["glucose_mg_dl"]) for row in db_rows]
    logger.info("[Local DB] CGM Count: %d", len(db_rows))

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(
            f"{ns_url}/api/v1/entries.json",
            headers=_auth_headers(ns_secret),
            params={"count": 5000, "find[dateString][$gte]": since_z},
        )
    ns_entries = resp.json() if resp.status_code == 200 else []

    ns_cgm: set[tuple[str, float]] = set()
    ns_readings: list[float] = []
    for e in ns_entries:
        sgv = e.get("sgv")
        epoch = e.get("date")
        if sgv and epoch:
            try:
                ns_cgm.add((_epoch_to_utc_str(float(epoch)), float(sgv)))
                ns_readings.append(float(sgv))
            except (ValueError, TypeError):
                pass

    logger.info("[Nightscout] CGM Count: %d", len(ns_cgm))

    exact_matches = len(db_cgm & ns_cgm)
    db_only = len(db_cgm - ns_cgm)
    ns_only = len(ns_cgm - db_cgm)

    logger.info("--- Duplication & Continuity Analysis ---")
    logger.info("Exact Matches: %d", exact_matches)
    logger.info("In DB but not in NS (potential duplicates/shifted): %d", db_only)
    logger.info("In NS but not in DB: %d", ns_only)

    intervals = []
    for i in range(1, len(db_rows)):
        t1 = datetime.fromisoformat(db_rows[i - 1]["timestamp"].replace("Z", ""))
        t2 = datetime.fromisoformat(db_rows[i]["timestamp"].replace("Z", ""))
        intervals.append((t2 - t1).total_seconds() / 60.0)

    c = Counter(round(x, 1) for x in intervals)
    logger.info("Local DB Interval Distribution (Top 3):")
    for k, v in c.most_common(3):
        logger.info("  %s mins: %d times", k, v)

    logger.info("--- Metrics Comparison ---")
    db_tir = _calc_tir(db_readings)
    ns_tir = _calc_tir(ns_readings)

    logger.info("Local DB TIR:")
    for k, v in db_tir.items():
        logger.info("  %s: %s", k, v)

    logger.info("Nightscout (True) TIR:")
    for k, v in ns_tir.items():
        logger.info("  %s: %s", k, v)

    if db_readings:
        logger.info(
            "Local DB Mean: %.1f mg/dL, SD: %.1f",
            statistics.mean(db_readings), statistics.stdev(db_readings),
        )
    if ns_readings:
        logger.info(
            "Nightscout Mean: %.1f mg/dL, SD: %.1f",
            statistics.mean(ns_readings), statistics.stdev(ns_readings),
        )


if __name__ == "__main__":
    asyncio.run(verify())
