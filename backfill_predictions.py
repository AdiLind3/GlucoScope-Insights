# -*- coding: utf-8 -*-
"""Backfill prediction_steps for a historical window.

Trains the Ridge+RF ensemble on all available CGM data, then slides a window
over the requested date range and inserts retro-predictions so the live dashboard
has historical accuracy data visible.

Usage:
    .venv/Scripts/python.exe backfill_predictions.py --days 7
    .venv/Scripts/python.exe backfill_predictions.py --days 30
    .venv/Scripts/python.exe backfill_predictions.py --start 2026-03-01 --end 2026-03-31
"""
import argparse
import logging
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Ensure src/ is importable when run from project root
sys.path.insert(0, str(Path(__file__).parent))

from src.config.constants import PREDICTION_MIN_READINGS, PREDICTION_RIDGE_RF_LOOKBACK
from src.services.glucose_predictor import EnsemblePredictor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

DB_PATH = Path("glucovision.db")


def load_readings(db_path: Path) -> list[tuple[datetime, float]]:
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings ORDER BY timestamp"
        ).fetchall()
    return [(datetime.fromisoformat(r[0]), float(r[1])) for r in rows]


def insert_rows(db_path: Path, rows: list[tuple[str, str, str, float, str]]) -> int:
    with sqlite3.connect(db_path) as conn:
        cur = conn.executemany(
            "INSERT OR IGNORE INTO prediction_steps "
            "(predicted_at, target_time, model, predicted_mg_dl, model_version) VALUES (?, ?, ?, ?, ?)",
            rows,
        )
        conn.commit()
    return cur.rowcount


def backfill(
    readings: list[tuple[datetime, float]],
    predictor: EnsemblePredictor,
    start: datetime,
    end: datetime,
    db_path: Path,
) -> None:
    min_index = PREDICTION_RIDGE_RF_LOOKBACK
    version = predictor.model_version
    rows: list[tuple[str, str, str, float, str]] = []
    skipped = 0
    processed = 0

    for i in range(min_index, len(readings) - 12):
        ts, _ = readings[i]
        if ts < start or ts > end:
            continue

        window = readings[max(0, i - PREDICTION_RIDGE_RF_LOOKBACK + 1): i + 1]
        try:
            result = predictor.predict(window)
        except Exception as exc:
            skipped += 1
            logger.debug("Skipped %s: %s", ts.isoformat(), exc)
            continue

        predicted_at = ts.isoformat()
        for j, v in enumerate(result.steps_5min):
            target = (ts + timedelta(minutes=(j + 1) * 5)).isoformat()
            rows.append((predicted_at, target, "ensemble", round(v, 1), version))
        for j, v in enumerate(result.ridge_rf_steps):
            target = (ts + timedelta(minutes=(j + 1) * 5)).isoformat()
            rows.append((predicted_at, target, "ridge_rf", round(v, 1), version))
        if result.gluformer_steps:
            for j, v in enumerate(result.gluformer_steps):
                target = (ts + timedelta(minutes=(j + 1) * 5)).isoformat()
                rows.append((predicted_at, target, "gluformer", round(v, 1), version))

        processed += 1

        # Flush every 500 CGM points to avoid huge in-memory batches
        if len(rows) >= 15_000:
            inserted = insert_rows(db_path, rows)
            logger.info("Flushed %d rows (inserted %d new)", len(rows), inserted)
            rows = []

    if rows:
        inserted = insert_rows(db_path, rows)
        logger.info("Final flush: %d rows (inserted %d new)", len(rows), inserted)

    logger.info("Done. Processed %d CGM points, skipped %d.", processed, skipped)


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill glucose predictions")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--days", type=int, default=7, help="How many past days to backfill (default: 7)")
    group.add_argument("--start", type=str, help="Start date YYYY-MM-DD (use with --end)")
    parser.add_argument("--end", type=str, help="End date YYYY-MM-DD (default: today)")
    args = parser.parse_args()

    if not DB_PATH.exists():
        logger.error("Database not found at %s", DB_PATH)
        sys.exit(1)

    logger.info("Loading CGM readings from %s", DB_PATH)
    readings = load_readings(DB_PATH)
    logger.info("Loaded %d readings", len(readings))

    if len(readings) < PREDICTION_MIN_READINGS:
        logger.error("Not enough readings to train (%d < %d)", len(readings), PREDICTION_MIN_READINGS)
        sys.exit(1)

    logger.info("Training ensemble predictor...")
    predictor = EnsemblePredictor()
    predictor.train(readings)
    logger.info("Training complete")

    now = datetime.now()
    if args.start:
        start = datetime.fromisoformat(args.start)
        end = datetime.fromisoformat(args.end) if args.end else now
    else:
        end = now
        start = end - timedelta(days=args.days)

    logger.info("Backfilling predictions from %s to %s", start.date(), end.date())
    backfill(readings, predictor, start, end, DB_PATH)


if __name__ == "__main__":
    main()
