# -*- coding: utf-8 -*-
import numpy as np
import pytest
from datetime import datetime, timedelta
from src.services.glucose_predictor import RidgeRFPredictor


def _make_readings(n: int = 200, base: float = 120.0) -> list[tuple[datetime, float]]:
    import random
    random.seed(42)
    t0 = datetime(2026, 1, 1, 8, 0)
    readings: list[tuple[datetime, float]] = []
    glucose = base
    for i in range(n):
        glucose = max(40.0, min(400.0, glucose + random.gauss(0, 5)))
        readings.append((t0 + timedelta(minutes=5 * i), glucose))
    return readings


def test_ridge_rf_not_trained_initially():
    predictor = RidgeRFPredictor()
    assert predictor._is_trained is False


def test_ridge_rf_extract_features_returns_10_values():
    predictor = RidgeRFPredictor()
    glucose_window = [100.0 + i for i in range(13)]
    ts = datetime(2026, 1, 1, 12, 0)
    features = predictor._extract_features(glucose_window, ts)
    assert features.shape == (10,)


def test_ridge_rf_extract_features_current_glucose_is_first():
    predictor = RidgeRFPredictor()
    glucose_window = [100.0] * 12 + [142.0]
    ts = datetime(2026, 1, 1, 12, 0)
    features = predictor._extract_features(glucose_window, ts)
    assert features[0] == pytest.approx(142.0)


def test_ridge_rf_extract_features_delta_5min_correct():
    predictor = RidgeRFPredictor()
    glucose_window = [100.0] * 11 + [110.0, 115.0]
    ts = datetime(2026, 1, 1, 12, 0)
    features = predictor._extract_features(glucose_window, ts)
    assert features[1] == pytest.approx(5.0)  # 115 - 110


def test_ridge_rf_extract_features_acceleration_correct():
    predictor = RidgeRFPredictor()
    # glucose: ..., 100, 110, 115 -> acceleration = 115 - 2*110 + 100 = -5
    glucose_window = [100.0] * 10 + [100.0, 110.0, 115.0]
    ts = datetime(2026, 1, 1, 12, 0)
    features = predictor._extract_features(glucose_window, ts)
    assert features[5] == pytest.approx(-5.0)


def test_ridge_rf_extract_features_raises_on_too_short_window():
    predictor = RidgeRFPredictor()
    with pytest.raises(ValueError):
        predictor._extract_features([100.0, 110.0], datetime(2026, 1, 1, 12, 0))
