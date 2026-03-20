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

logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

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
        print("ERROR: NIGHTSCOUT_URL and NIGHTSCOUT_API_SECRET must be set in .env")
        return

    now = datetime.now(timezone.utc)
    since = now - timedelta(days=3)
    since_str = since.strftime("%Y-%m-%dT%H:%M:%S")
    since_z = since_str + "Z"

    print(f"--- Verification for period starting {since_str} ---")

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        db_rows = conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings WHERE timestamp >= ? ORDER BY timestamp",
            (since_str,),
        ).fetchall()

    db_cgm = {(row["timestamp"], float(row["glucose_mg_dl"])) for row in db_rows}
    db_readings = [float(row["glucose_mg_dl"]) for row in db_rows]
    print(f"[Local DB] CGM Count: {len(db_rows)}")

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

    print(f"[Nightscout] CGM Count: {len(ns_cgm)}")

    exact_matches = len(db_cgm & ns_cgm)
    db_only = len(db_cgm - ns_cgm)
    ns_only = len(ns_cgm - db_cgm)

    print(f"\n--- Duplication & Continuity Analysis ---")
    print(f"Exact Matches: {exact_matches}")
    print(f"In DB but not in NS (potential duplicates/shifted): {db_only}")
    print(f"In NS but not in DB: {ns_only}")

    intervals = []
    for i in range(1, len(db_rows)):
        t1 = datetime.fromisoformat(db_rows[i - 1]["timestamp"].replace("Z", ""))
        t2 = datetime.fromisoformat(db_rows[i]["timestamp"].replace("Z", ""))
        intervals.append((t2 - t1).total_seconds() / 60.0)

    c = Counter(round(x, 1) for x in intervals)
    print("\nLocal DB Interval Distribution (Top 3):")
    for k, v in c.most_common(3):
        print(f"  {k} mins: {v} times")

    print("\n--- Metrics Comparison ---")
    db_tir = _calc_tir(db_readings)
    ns_tir = _calc_tir(ns_readings)

    print("Local DB TIR:")
    for k, v in db_tir.items():
        print(f"  {k}: {v}")

    print("\nNightscout (True) TIR:")
    for k, v in ns_tir.items():
        print(f"  {k}: {v}")

    if db_readings:
        print(f"\nLocal DB Mean: {statistics.mean(db_readings):.1f} mg/dL, SD: {statistics.stdev(db_readings):.1f}")
    if ns_readings:
        print(f"Nightscout Mean: {statistics.mean(ns_readings):.1f} mg/dL, SD: {statistics.stdev(ns_readings):.1f}")


if __name__ == "__main__":
    asyncio.run(verify())
