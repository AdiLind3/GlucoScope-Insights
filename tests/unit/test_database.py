# -*- coding: utf-8 -*-
"""TDD tests for the database connection and schema initialisation.

Tests are written BEFORE implementation (PRD requirement).
Run: pytest tests/unit/test_database.py -v
"""
import sqlite3
from pathlib import Path

import pytest

from src.database.connection import DEFAULT_DB_PATH, get_connection, init_db


class TestInitDb:
    """Database initialisation creates the required tables."""

    def test_init_creates_file(self, temp_db_path: Path) -> None:
        init_db(temp_db_path)
        assert temp_db_path.exists()

    def test_cgm_readings_table_exists(self, temp_db_path: Path) -> None:
        init_db(temp_db_path)
        with sqlite3.connect(temp_db_path) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        assert "cgm_readings" in tables

    def test_pump_bg_events_table_exists(self, temp_db_path: Path) -> None:
        init_db(temp_db_path)
        with sqlite3.connect(temp_db_path) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        assert "pump_bg_events" in tables

    def test_bolus_events_table_exists(self, temp_db_path: Path) -> None:
        init_db(temp_db_path)
        with sqlite3.connect(temp_db_path) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
        assert "bolus_events" in tables

    def test_init_is_idempotent(self, temp_db_path: Path) -> None:
        """Calling init_db twice must not raise."""
        init_db(temp_db_path)
        init_db(temp_db_path)

    def test_cgm_readings_columns(self, temp_db_path: Path) -> None:
        init_db(temp_db_path)
        with sqlite3.connect(temp_db_path) as conn:
            cols = {
                row[1]
                for row in conn.execute(
                    "PRAGMA table_info(cgm_readings)"
                ).fetchall()
            }
        assert {"id", "timestamp", "glucose_mg_dl"}.issubset(cols)

    def test_bolus_events_columns(self, temp_db_path: Path) -> None:
        init_db(temp_db_path)
        with sqlite3.connect(temp_db_path) as conn:
            cols = {
                row[1]
                for row in conn.execute(
                    "PRAGMA table_info(bolus_events)"
                ).fetchall()
            }
        expected = {
            "id", "timestamp", "bolus_type", "delivery_method",
            "glucose_mg_dl", "insulin_total", "insulin_food",
            "insulin_correction", "completion_status", "bolex_start",
            "bolex_completion", "bolex_insulin", "bolex_status",
            "standard_percent", "duration_mins", "carbs_g",
            "target_bg", "correction_factor", "carb_ratio", "source",
        }
        assert cols == expected


class TestGetConnection:
    """Context manager yields a usable sqlite3 connection."""

    def test_can_insert_and_read(self, temp_db_path: Path) -> None:
        init_db(temp_db_path)
        with get_connection(temp_db_path) as conn:
            conn.execute(
                "INSERT INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
                ("2026-01-01T00:00:00", 120.0),
            )
        with get_connection(temp_db_path) as conn:
            row = conn.execute("SELECT glucose_mg_dl FROM cgm_readings").fetchone()
        assert row[0] == 120.0

    def test_unique_constraint_on_timestamp(self, temp_db_path: Path) -> None:
        """Duplicate timestamps must be silently ignored (INSERT OR IGNORE)."""
        init_db(temp_db_path)
        with get_connection(temp_db_path) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
                ("2026-01-01T00:00:00", 120.0),
            )
            conn.execute(
                "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
                ("2026-01-01T00:00:00", 999.0),
            )
        with get_connection(temp_db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM cgm_readings").fetchone()[0]
        assert count == 1

    def test_rollback_on_exception(self, temp_db_path: Path) -> None:
        """Exceptions inside the context manager trigger a rollback."""
        init_db(temp_db_path)
        try:
            with get_connection(temp_db_path) as conn:
                conn.execute(
                    "INSERT INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
                    ("2026-01-01T00:00:00", 120.0),
                )
                raise RuntimeError("simulated failure")
        except RuntimeError:
            pass
        with get_connection(temp_db_path) as conn:
            count = conn.execute("SELECT COUNT(*) FROM cgm_readings").fetchone()[0]
        assert count == 0
