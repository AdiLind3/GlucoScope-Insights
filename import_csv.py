# -*- coding: utf-8 -*-
"""Import all Tandem CSV files from the data/ directory into glucovision.db.

Usage:
    python import_csv.py

Re-running is safe: UNIQUE constraints silently skip duplicate timestamps.
"""
import logging
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from src.database.connection import DEFAULT_DB_PATH, get_connection, init_db
from src.services.parser import parse_tandem_csv

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent / "data"


def _insert_cgm(conn: sqlite3.Connection, df: pd.DataFrame) -> int:
    rows = [
        (str(row.timestamp), float(row.glucose_mg_dl))
        for row in df.itertuples()
        if not pd.isna(row.glucose_mg_dl)
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
        rows,
    )
    return len(rows)


def _insert_pump_bg_events(conn: sqlite3.Connection, df: pd.DataFrame) -> int:
    rows = [
        (
            str(row.timestamp),
            float(row.glucose_mg_dl),
            row.event_type,
            row.note if pd.notna(row.note) else None,
        )
        for row in df.itertuples()
        if not pd.isna(row.glucose_mg_dl)
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO pump_bg_events
            (timestamp, glucose_mg_dl, event_type, note)
        VALUES (?, ?, ?, ?)
        """,
        rows,
    )
    return len(rows)


def _insert_bolus(conn: sqlite3.Connection, df: pd.DataFrame) -> int:
    def _v(val: Any) -> Any | None:
        return None if pd.isna(val) else val

    rows = [
        (
            str(row.timestamp),
            _v(row.bolus_type),
            _v(row.delivery_method),
            _v(row.glucose_mg_dl),
            _v(row.insulin_total),
            _v(row.insulin_food),
            _v(row.insulin_correction),
            _v(row.completion_status),
            _v(row.bolex_start),
            _v(row.bolex_completion),
            _v(row.bolex_insulin),
            _v(row.bolex_status),
            _v(row.standard_percent),
            _v(row.duration_mins),
            _v(row.carbs_g),
            _v(row.target_bg),
            _v(row.correction_factor),
            _v(row.carb_ratio),
        )
        for row in df.itertuples()
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO bolus_events (
            timestamp, bolus_type, delivery_method, glucose_mg_dl,
            insulin_total, insulin_food, insulin_correction,
            completion_status, bolex_start, bolex_completion, bolex_insulin,
            bolex_status, standard_percent, duration_mins, carbs_g,
            target_bg, correction_factor, carb_ratio
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """,
        rows,
    )
    return len(rows)


def main() -> None:
    csv_files = sorted(DATA_DIR.glob("*.csv"))
    if not csv_files:
        logger.error("No CSV files found in %s", DATA_DIR)
        sys.exit(1)

    logger.info("Found %d CSV file(s)", len(csv_files))
    init_db(DEFAULT_DB_PATH)

    total_cgm = total_pbe = total_bolus = 0

    with get_connection(DEFAULT_DB_PATH) as conn:
        for csv_path in csv_files:
            logger.info("--- %s ---", csv_path.name)
            try:
                cgm_df, pbe_df, bolus_df = parse_tandem_csv(csv_path)
            except Exception as exc:
                logger.error("Failed to parse %s: %s", csv_path.name, exc)
                continue

            n_cgm = _insert_cgm(conn, cgm_df)
            n_pbe = _insert_pump_bg_events(conn, pbe_df)
            n_bolus = _insert_bolus(conn, bolus_df)

            logger.info(
                "  cgm=%d  pump_bg_events=%d  bolus=%d",
                n_cgm, n_pbe, n_bolus,
            )
            total_cgm += n_cgm
            total_pbe += n_pbe
            total_bolus += n_bolus

    logger.info("=== Import complete ===")
    logger.info("  cgm_readings    : %d rows", total_cgm)
    logger.info("  pump_bg_events  : %d rows", total_pbe)
    logger.info("  bolus_events    : %d rows", total_bolus)
    logger.info("  Database        : %s", DEFAULT_DB_PATH)


if __name__ == "__main__":
    main()
