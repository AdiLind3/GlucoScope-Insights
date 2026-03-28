# -*- coding: utf-8 -*-
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.database.connection import init_db
from src.services.evaluator import PredictionEvaluator


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    init_db(path)
    return path


def _ts(minutes_from_now: int = 0) -> str:
    """Return an ISO timestamp relative to now (positive = future, negative = past)."""
    t = datetime.now(tz=timezone.utc) + timedelta(minutes=minutes_from_now)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _insert_pair(
    db_path: Path,
    predicted_at_offset: int,
    target_offset: int,
    predicted: float,
    actual: float,
    model: str = "ensemble",
    model_version: str = "base",
) -> None:
    """Insert a prediction row and a matching CGM reading at relative offsets from now."""
    predicted_at = _ts(predicted_at_offset)
    target_time = _ts(target_offset)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO prediction_steps "
            "(predicted_at, target_time, model, predicted_mg_dl, model_version) "
            "VALUES (?, ?, ?, ?, ?)",
            (predicted_at, target_time, model, predicted, model_version),
        )
        conn.execute(
            "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl, source) "
            "VALUES (?, ?, 'test')",
            (target_time, actual),
        )
        conn.commit()


# --- RMSE ---

def test_rmse_zero_when_perfect(db_path):
    # predicted_at = -15 min ago, target = now => delta = 15 min => h15
    _insert_pair(db_path, predicted_at_offset=-15, target_offset=0, predicted=120.0, actual=120.0)
    result = PredictionEvaluator(db_path).evaluate(hours=1)
    assert result["overall"]["ensemble"]["h15"]["rmse"] == pytest.approx(0.0)


def test_rmse_correct_on_known_values(db_path):
    _insert_pair(db_path, predicted_at_offset=-15, target_offset=0, predicted=130.0, actual=120.0)
    result = PredictionEvaluator(db_path).evaluate(hours=1)
    assert result["overall"]["ensemble"]["h15"]["rmse"] == pytest.approx(10.0)


# --- MAE ---

def test_mae_correct_on_known_values(db_path):
    _insert_pair(db_path, predicted_at_offset=-15, target_offset=0, predicted=110.0, actual=120.0)
    result = PredictionEvaluator(db_path).evaluate(hours=1)
    assert result["overall"]["ensemble"]["h15"]["mae"] == pytest.approx(10.0)


# --- MARD ---

def test_mard_correct_on_known_values(db_path):
    # |132 - 120| / 120 * 100 = 10.0%
    _insert_pair(db_path, predicted_at_offset=-15, target_offset=0, predicted=132.0, actual=120.0)
    result = PredictionEvaluator(db_path).evaluate(hours=1)
    assert result["overall"]["ensemble"]["h15"]["mard"] == pytest.approx(10.0)


# --- Clarke Error Grid ---

def test_clarke_zone_a_within_20_percent(db_path):
    # predicted=138, actual=120 => 15% off => Zone A
    _insert_pair(db_path, predicted_at_offset=-15, target_offset=0, predicted=138.0, actual=120.0)
    result = PredictionEvaluator(db_path).evaluate(hours=1)
    assert result["overall"]["ensemble"]["h15"]["clarke"]["A"] == 1


def test_clarke_zone_e_dangerous_reversal(db_path):
    # actual=40 (hypo), predicted=300 (severe hyper) => Zone E
    _insert_pair(db_path, predicted_at_offset=-15, target_offset=0, predicted=300.0, actual=40.0)
    result = PredictionEvaluator(db_path).evaluate(hours=1)
    assert result["overall"]["ensemble"]["h15"]["clarke"]["E"] == 1


# --- model_version filter ---

def test_model_version_filter_returns_only_matching(db_path):
    # Insert one base row (h15: error=10) and one finetuned row (different target time, h15: error=5)
    _insert_pair(
        db_path, predicted_at_offset=-15, target_offset=0,
        predicted=130.0, actual=120.0, model_version="base",
    )
    _insert_pair(
        db_path, predicted_at_offset=-16, target_offset=-1,
        predicted=125.0, actual=120.0, model_version="finetuned-v1",
    )
    result = PredictionEvaluator(db_path).evaluate(hours=1, model_version="base")
    assert result["overall"]["ensemble"]["h15"]["rmse"] == pytest.approx(10.0)


# --- empty result ---

def test_empty_result_when_no_matched_pairs(db_path):
    result = PredictionEvaluator(db_path).evaluate(hours=24)
    assert result["overall"] == {}
