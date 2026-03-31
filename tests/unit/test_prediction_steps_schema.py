# -*- coding: utf-8 -*-
import sqlite3

import pytest

from src.database.connection import init_db


@pytest.fixture()
def db(tmp_path):
    db_path = tmp_path / "test.db"
    init_db(db_path)
    return sqlite3.connect(db_path)


def test_model_version_column_exists(db):
    columns = {row[1] for row in db.execute("PRAGMA table_info(prediction_steps)")}
    assert "model_version" in columns


def test_model_version_default_is_base(db):
    db.execute(
        "INSERT INTO prediction_steps (predicted_at, target_time, model, predicted_mg_dl) "
        "VALUES ('2026-01-01T00:00:00Z', '2026-01-01T00:15:00Z', 'ensemble', 120.0)"
    )
    db.commit()
    row = db.execute("SELECT model_version FROM prediction_steps").fetchone()
    assert row[0] == "base"


def test_model_version_accepts_finetuned(db):
    db.execute(
        "INSERT INTO prediction_steps "
        "(predicted_at, target_time, model, predicted_mg_dl, model_version) "
        "VALUES ('2026-01-01T00:00:00Z', '2026-01-01T00:15:00Z', 'ensemble', 120.0, 'finetuned-v1')"
    )
    db.commit()
    row = db.execute("SELECT model_version FROM prediction_steps").fetchone()
    assert row[0] == "finetuned-v1"


def test_same_timestamp_different_model_version_both_stored(db):
    db.execute(
        "INSERT INTO prediction_steps "
        "(predicted_at, target_time, model, predicted_mg_dl, model_version) "
        "VALUES ('2026-01-01T00:00:00Z', '2026-01-01T00:15:00Z', 'ensemble', 120.0, 'base')"
    )
    db.execute(
        "INSERT INTO prediction_steps "
        "(predicted_at, target_time, model, predicted_mg_dl, model_version) "
        "VALUES ('2026-01-01T00:00:00Z', '2026-01-01T00:15:00Z', 'ensemble', 122.0, 'finetuned-v1')"
    )
    db.commit()
    count = db.execute("SELECT COUNT(*) FROM prediction_steps").fetchone()[0]
    assert count == 2
