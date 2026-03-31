# -*- coding: utf-8 -*-
"""Export CGM readings from SQLite for Gluformer fine-tuning on Google Colab.

Usage:
    .venv/Scripts/python.exe scripts/export_for_training.py
    .venv/Scripts/python.exe scripts/export_for_training.py --db glucovision.db --out exports/

Output:
    exports/gluformer_train.csv  - 80% of readings (chronological, earliest)
    exports/gluformer_val.csv    - 20% of readings (chronological, most recent)

The validation set is intentionally the most recent data so the model is tested
on patterns it has never seen, which reflects real-world performance.
"""
import argparse
import csv
import logging
import sqlite3
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

DEFAULT_DB = Path(__file__).resolve().parents[1] / "glucovision.db"
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "exports"
TRAIN_SPLIT = 0.80


def _load_readings(db_path: Path) -> list[tuple[str, float]]:
    """Return all CGM readings ordered chronologically as (timestamp_iso, glucose_mg_dl)."""
    if not db_path.exists():
        logger.error("Database not found: %s", db_path)
        sys.exit(1)
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings ORDER BY timestamp ASC"
        ).fetchall()
    return [(str(r[0]), float(r[1])) for r in rows]


def _write_csv(path: Path, rows: list[tuple[str, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp_iso", "glucose_mg_dl"])
        writer.writerows(rows)


def export(db_path: Path = DEFAULT_DB, out_dir: Path = DEFAULT_OUT) -> None:
    readings = _load_readings(db_path)
    total = len(readings)
    if total == 0:
        logger.error("No CGM readings found in %s", db_path)
        sys.exit(1)

    split_idx = int(total * TRAIN_SPLIT)
    train = readings[:split_idx]
    val = readings[split_idx:]

    train_path = out_dir / "gluformer_train.csv"
    val_path = out_dir / "gluformer_val.csv"
    _write_csv(train_path, train)
    _write_csv(val_path, val)

    logger.info(
        "Total: %d readings | %s to %s",
        total,
        readings[0][0][:10],
        readings[-1][0][:10],
    )
    logger.info(
        "Train: %d readings (%s to %s) -> %s",
        len(train),
        train[0][0][:10],
        train[-1][0][:10],
        train_path,
    )
    logger.info(
        "Val:   %d readings (%s to %s) -> %s",
        len(val),
        val[0][0][:10],
        val[-1][0][:10],
        val_path,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export CGM data for Gluformer fine-tuning")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="Path to glucovision.db")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output directory")
    args = parser.parse_args()
    export(db_path=args.db, out_dir=args.out)
