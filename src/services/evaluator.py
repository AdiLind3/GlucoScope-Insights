# -*- coding: utf-8 -*-
"""Prediction accuracy evaluation: RMSE, MAE, MARD, Clarke Error Grid."""
import logging
import math
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.database.connection import DEFAULT_DB_PATH

logger = logging.getLogger(__name__)

# Horizon classification buckets (minutes): (min_inclusive, max_inclusive) -> label
_HORIZON_BUCKETS: list[tuple[int, int, str]] = [
    (10, 20, "h15"),
    (25, 35, "h30"),
    (55, 65, "h60"),
]

_MODELS = ("ridge_rf", "gluformer", "ensemble")

_STEPS_QUERY = """
    SELECT predicted_at, target_time, model, predicted_mg_dl, model_version
    FROM prediction_steps
    WHERE (JULIANDAY(?) - JULIANDAY(target_time)) * 24 BETWEEN 0 AND ?
    {version_clause}
"""

_CGM_QUERY = """
    SELECT timestamp, glucose_mg_dl FROM cgm_readings
    WHERE (JULIANDAY(?) - JULIANDAY(timestamp)) * 24 BETWEEN 0 AND ?
"""


def _clarke_zone(actual: float, predicted: float) -> str:
    """Classify a glucose (actual, predicted) pair into Clarke Error Grid zones A-E."""
    # Zone E: complete reversal — most dangerous, evaluated first
    if actual <= 70 and predicted >= 180:
        return "E"
    if actual >= 180 and predicted <= 70:
        return "E"
    # Zone A: clinically accurate (within 20% or both hypoglycemic)
    if abs(predicted - actual) / max(actual, 1) <= 0.20:
        return "A"
    if actual < 70 and predicted < 70:
        return "A"
    # Zone D: dangerous failure to detect hypo or hyper
    if actual >= 240 and 70 <= predicted <= 180:
        return "D"
    if actual <= 70 and 70 < predicted < 180:
        return "D"
    # Zone C: overcorrection
    if actual >= 240 and predicted > actual * 1.20:
        return "C"
    if actual <= 70 and predicted < actual * 0.80:
        return "C"
    return "B"


def _classify_horizon(delta_minutes: float) -> str | None:
    """Return horizon label (h15/h30/h60) or None if delta does not fit a bucket."""
    for lo, hi, label in _HORIZON_BUCKETS:
        if lo <= delta_minutes <= hi:
            return label
    return None


def _parse_utc(ts: str) -> datetime:
    """Parse an ISO timestamp (with or without trailing Z) to a UTC datetime."""
    ts = ts.rstrip("Z").replace("+00:00", "")
    return datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)


def _compute_metrics(pairs: list[tuple[float, float]]) -> dict[str, Any]:
    """Compute RMSE/MAE/MARD/Clarke from a list of (predicted, actual) pairs."""
    n = len(pairs)
    if n == 0:
        return {}

    sq_sum = abs_sum = rel_sum = 0.0
    clarke: dict[str, int] = {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0}

    for predicted, actual in pairs:
        err = predicted - actual
        sq_sum += err * err
        abs_sum += abs(err)
        rel_sum += abs(err) / max(actual, 1) * 100.0
        clarke[_clarke_zone(actual, predicted)] += 1

    return {
        "rmse": round(math.sqrt(sq_sum / n), 2),
        "mae": round(abs_sum / n, 2),
        "mard": round(rel_sum / n, 2),
        "clarke": clarke,
        "n": n,
    }


class PredictionEvaluator:
    """Evaluates glucose prediction accuracy from stored prediction_steps vs CGM readings."""

    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        self._db_path = db_path

    def evaluate(
        self,
        hours: int = 168,
        model_version: str | None = None,
        reference_time: datetime | None = None,
    ) -> dict[str, Any]:
        """Return accuracy metrics per model per horizon for the given window.

        Args:
            hours: How many hours back to include.
            model_version: If set, only rows with this version are included.
            reference_time: Upper bound for the time window (defaults to now). Used in tests.
        """
        rows = self._fetch(hours=hours, model_version=model_version, reference_time=reference_time)
        return {"overall": self._aggregate(rows)}

    def evaluate_by_version(
        self, hours: int = 168, reference_time: datetime | None = None
    ) -> dict[str, Any]:
        """Return overall + per-version breakdown for the API accuracy endpoint."""
        all_rows = self._fetch(hours=hours, reference_time=reference_time)
        overall = self._aggregate(all_rows)

        versions: set[str] = {r["model_version"] for r in all_rows}
        by_version: dict[str, Any] = {
            v: self._aggregate([r for r in all_rows if r["model_version"] == v])
            for v in versions
        }
        return {"overall": overall, "by_version": by_version}

    def _fetch(
        self,
        hours: int,
        model_version: str | None = None,
        reference_time: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch prediction_steps and CGM readings then match them in Python (5-min tolerance)."""
        ref = reference_time or datetime.now(tz=timezone.utc)
        ref_iso = ref.strftime("%Y-%m-%dT%H:%M:%SZ")

        version_clause = "AND model_version = ?" if model_version else ""
        steps_query = _STEPS_QUERY.format(version_clause=version_clause)

        steps_params: list[Any] = [ref_iso, hours]
        if model_version:
            steps_params.append(model_version)

        try:
            with sqlite3.connect(self._db_path) as conn:
                conn.row_factory = sqlite3.Row
                steps = [dict(r) for r in conn.execute(steps_query, steps_params).fetchall()]
                cgm_rows = conn.execute(_CGM_QUERY, [ref_iso, hours]).fetchall()
        except sqlite3.Error as exc:
            logger.error("Failed to fetch prediction data: %s", exc)
            return []

        # Build CGM lookup: timestamp_str -> glucose_mg_dl
        cgm_map: dict[str, float] = {row["timestamp"]: row["glucose_mg_dl"] for row in cgm_rows}

        # Match each prediction to nearest CGM reading within 5-minute tolerance
        result: list[dict[str, Any]] = []
        for step in steps:
            actual = self._nearest_cgm(step["target_time"], cgm_map)
            if actual is not None:
                result.append({**step, "actual_mg_dl": actual})

        return result

    def _nearest_cgm(
        self, target_time: str, cgm_map: dict[str, float]
    ) -> float | None:
        """Return glucose value of the CGM reading nearest to target_time (within 5 min)."""
        try:
            target_dt = _parse_utc(target_time)
        except (ValueError, TypeError):
            return None

        best_glucose: float | None = None
        best_delta = float("inf")

        for ts_str, glucose in cgm_map.items():
            try:
                ts_dt = _parse_utc(ts_str)
            except (ValueError, TypeError):
                continue
            delta = abs((ts_dt - target_dt).total_seconds() / 60.0)
            if delta <= 5.0 and delta < best_delta:
                best_delta = delta
                best_glucose = glucose

        return best_glucose

    def _aggregate(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        """Group rows by model + horizon and compute accuracy metrics."""
        buckets: dict[str, dict[str, list[tuple[float, float]]]] = {
            model: {"h15": [], "h30": [], "h60": []} for model in _MODELS
        }

        for row in rows:
            try:
                predicted_at = _parse_utc(row["predicted_at"])
                target_time = _parse_utc(row["target_time"])
            except (ValueError, TypeError):
                continue

            delta_min = (target_time - predicted_at).total_seconds() / 60.0
            horizon = _classify_horizon(delta_min)
            if horizon is None:
                continue

            model = row["model"]
            if model not in buckets:
                continue

            buckets[model][horizon].append(
                (float(row["predicted_mg_dl"]), float(row["actual_mg_dl"]))
            )

        result: dict[str, Any] = {}
        for model, horizons in buckets.items():
            model_result: dict[str, Any] = {}
            for horizon, pairs in horizons.items():
                metrics = _compute_metrics(pairs)
                if metrics:
                    model_result[horizon] = metrics
            if model_result:
                result[model] = model_result

        return result
