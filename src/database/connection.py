# -*- coding: utf-8 -*-
"""SQLite connection utilities.

Synchronous get_connection() is used by import scripts and CLI tools.
Async get_async_connection() is used by FastAPI route handlers.
"""
import logging
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import AsyncGenerator, Generator

import aiosqlite

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH: Path = Path(__file__).resolve().parents[2] / "glucovision.db"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS cgm_readings (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp      TEXT    NOT NULL UNIQUE,
    glucose_mg_dl  REAL    NOT NULL,
    source         TEXT
);

CREATE TABLE IF NOT EXISTS pump_bg_events (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp      TEXT    NOT NULL UNIQUE,
    glucose_mg_dl  REAL    NOT NULL,
    event_type     TEXT    NOT NULL,
    note           TEXT
);

CREATE TABLE IF NOT EXISTS bolus_events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp           TEXT    NOT NULL UNIQUE,
    bolus_type          TEXT,
    delivery_method     TEXT,
    glucose_mg_dl       REAL,
    insulin_total       REAL,
    insulin_food        REAL,
    insulin_correction  REAL,
    completion_status   TEXT,
    bolex_start         TEXT,
    bolex_completion    TEXT,
    bolex_insulin       REAL,
    bolex_status        TEXT,
    standard_percent    REAL,
    duration_mins       REAL,
    carbs_g             REAL,
    target_bg           REAL,
    correction_factor   REAL,
    carb_ratio          REAL,
    source              TEXT    NOT NULL DEFAULT 'unknown'
);

CREATE TABLE IF NOT EXISTS basal_events (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp     TEXT    NOT NULL UNIQUE,
    basal_rate    REAL    NOT NULL,
    duration_mins REAL,
    basal_type    TEXT    NOT NULL,
    source        TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS control_iq_events (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp         TEXT    NOT NULL UNIQUE,
    event_type        TEXT    NOT NULL,
    insulin_delivered REAL,
    reason            TEXT,
    source            TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS pump_profiles (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_name   TEXT    NOT NULL,
    effective_from TEXT    NOT NULL,
    effective_to   TEXT,
    time_block     TEXT    NOT NULL,
    ic_ratio       REAL,
    isf            REAL,
    basal_rate     REAL,
    source         TEXT    NOT NULL,
    UNIQUE(profile_name, effective_from, time_block)
);

CREATE TABLE IF NOT EXISTS sync_metadata (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    source           TEXT    NOT NULL UNIQUE,
    last_sync_at     TEXT,
    last_sync_status TEXT,
    rows_synced      INTEGER DEFAULT 0,
    error_message    TEXT
);

CREATE TABLE IF NOT EXISTS site_changes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT    NOT NULL UNIQUE,
    change_type TEXT    NOT NULL DEFAULT 'site',
    note        TEXT,
    source      TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_data_audit (
    date            TEXT    PRIMARY KEY,
    cgm_count       INTEGER NOT NULL DEFAULT 0,
    bolus_count     INTEGER NOT NULL DEFAULT 0,
    basal_count     INTEGER NOT NULL DEFAULT 0,
    carbs_count     INTEGER NOT NULL DEFAULT 0,
    has_problem     INTEGER NOT NULL DEFAULT 0,
    problem_types   TEXT    NOT NULL DEFAULT '',
    retry_count     INTEGER NOT NULL DEFAULT 0,
    last_retry_at   TEXT,
    status          TEXT    NOT NULL DEFAULT 'ok',
    last_updated_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    predicted_at TEXT NOT NULL,
    horizon_min INTEGER NOT NULL,
    predicted_mg_dl REAL NOT NULL,
    lower_band_mg_dl REAL NOT NULL,
    upper_band_mg_dl REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_predictions_predicted_at ON predictions (predicted_at);

CREATE TABLE IF NOT EXISTS prediction_steps (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    predicted_at    TEXT NOT NULL,
    target_time     TEXT NOT NULL,
    model           TEXT NOT NULL DEFAULT 'ensemble',
    predicted_mg_dl REAL NOT NULL,
    model_version   TEXT NOT NULL DEFAULT 'base',
    UNIQUE(predicted_at, target_time, model, model_version)
);

CREATE INDEX IF NOT EXISTS idx_prediction_steps_target ON prediction_steps (target_time);

CREATE TABLE IF NOT EXISTS meal_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    logged_at   TEXT    NOT NULL,
    total_carbs_g REAL  NOT NULL,
    source      TEXT    NOT NULL,
    confidence  TEXT    CHECK(confidence IN ('high', 'medium', 'low')),
    foods_json  TEXT    NOT NULL,
    photo_data  TEXT,   -- base64-encoded JPEG; NULL when no photo submitted
    notes       TEXT
);

CREATE INDEX IF NOT EXISTS idx_meal_logs_logged_at ON meal_logs (logged_at);
"""


def _add_column_if_missing(conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
    """Add a column to an existing table only if it is not already present."""
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")
            logger.info("Migration: added column '%s' to table '%s'", column, table)
        except sqlite3.OperationalError as exc:
            raise RuntimeError(
                f"Failed to add column '{column}' to table '{table}': {exc}"
            ) from exc


def _migrate_prediction_steps_unique(conn: sqlite3.Connection) -> None:
    """Recreate prediction_steps with model_version in the UNIQUE key if needed.

    The old constraint was UNIQUE(predicted_at, target_time, model).
    The new constraint is UNIQUE(predicted_at, target_time, model, model_version).
    SQLite cannot ALTER a constraint, so we use rename-create-copy-drop.
    """
    index_info = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name='prediction_steps'"
        " AND name='sqlite_autoindex_prediction_steps_1'"
    ).fetchone()
    if index_info and "model_version" not in (index_info[0] or ""):
        logger.info("Migration: rebuilding prediction_steps with updated UNIQUE constraint")
        conn.executescript("""
            ALTER TABLE prediction_steps RENAME TO _prediction_steps_old;

            CREATE TABLE prediction_steps (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                predicted_at    TEXT NOT NULL,
                target_time     TEXT NOT NULL,
                model           TEXT NOT NULL DEFAULT 'ensemble',
                predicted_mg_dl REAL NOT NULL,
                model_version   TEXT NOT NULL DEFAULT 'base',
                UNIQUE(predicted_at, target_time, model, model_version)
            );

            INSERT OR IGNORE INTO prediction_steps
                (id, predicted_at, target_time, model, predicted_mg_dl, model_version)
            SELECT id, predicted_at, target_time, model, predicted_mg_dl, model_version
            FROM _prediction_steps_old;

            DROP TABLE _prediction_steps_old;

            CREATE INDEX IF NOT EXISTS idx_prediction_steps_target
                ON prediction_steps (target_time);
        """)
        logger.info("Migration: prediction_steps UNIQUE constraint updated")


def init_db(db_path: str | Path = DEFAULT_DB_PATH) -> None:
    """Create all tables if they do not already exist."""
    db_path = Path(db_path)
    logger.info("Initialising database at %s", db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(_SCHEMA_SQL)
        _add_column_if_missing(conn, "bolus_events", "source", "TEXT NOT NULL DEFAULT 'unknown'")
        _add_column_if_missing(conn, "cgm_readings", "source", "TEXT")
        _add_column_if_missing(
            conn, "prediction_steps", "model_version", "TEXT NOT NULL DEFAULT 'base'"
        )
        _migrate_prediction_steps_unique(conn)
        # Normalize legacy +00:00 timestamps written by old TandemAdapter
        result = conn.execute(
            "UPDATE cgm_readings SET timestamp = REPLACE(timestamp, '+00:00', '') "
            "WHERE timestamp LIKE '%+%'"
        )
        if result.rowcount:
            logger.info("Normalised %d legacy +00:00 timestamps in cgm_readings", result.rowcount)
        result = conn.execute(
            "UPDATE basal_events SET timestamp = REPLACE(timestamp, '+00:00', '') "
            "WHERE timestamp LIKE '%+00:00%'"
        )
        if result.rowcount:
            logger.info("Normalised %d legacy +00:00 timestamps in basal_events", result.rowcount)
        conn.commit()
    logger.info("Database ready.")


@contextmanager
def get_connection(db_path: Path = DEFAULT_DB_PATH) -> Generator[sqlite3.Connection, None, None]:
    """Yield a committed sqlite3 connection; roll back on exception."""
    conn = sqlite3.connect(db_path, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@asynccontextmanager
async def get_async_connection(
    db_path: Path = DEFAULT_DB_PATH,
) -> AsyncGenerator[aiosqlite.Connection, None]:
    """Async context manager for FastAPI route handlers. Enables row['column'] access."""
    conn = await aiosqlite.connect(db_path)
    conn.row_factory = aiosqlite.Row
    try:
        yield conn
        await conn.commit()
    except Exception:
        await conn.rollback()
        raise
    finally:
        await conn.close()
