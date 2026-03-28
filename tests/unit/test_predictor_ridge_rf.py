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


def test_ridge_rf_train_sets_trained_flag():
    predictor = RidgeRFPredictor()
    predictor.train(_make_readings(200))
    assert predictor._is_trained is True


def test_ridge_rf_train_creates_model_for_15min_horizon():
    predictor = RidgeRFPredictor()
    predictor.train(_make_readings(200))
    assert 15 in predictor._models


def test_ridge_rf_train_creates_model_for_180min_horizon():
    predictor = RidgeRFPredictor()
    predictor.train(_make_readings(200))
    assert 180 in predictor._models


def test_ridge_rf_predict_returns_p15():
    predictor = RidgeRFPredictor()
    readings = _make_readings(250)
    predictor.train(readings)
    result = predictor.predict(readings[-14:])
    assert "p15" in result


def test_ridge_rf_predict_returns_p30():
    predictor = RidgeRFPredictor()
    readings = _make_readings(250)
    predictor.train(readings)
    assert "p30" in predictor.predict(readings[-14:])


def test_ridge_rf_predict_returns_p60():
    predictor = RidgeRFPredictor()
    readings = _make_readings(250)
    predictor.train(readings)
    assert "p60" in predictor.predict(readings[-14:])


def test_ridge_rf_predict_returns_p180():
    predictor = RidgeRFPredictor()
    readings = _make_readings(250)
    predictor.train(readings)
    assert "p180" in predictor.predict(readings[-14:])


def test_ridge_rf_predict_raises_when_not_trained():
    predictor = RidgeRFPredictor()
    with pytest.raises(RuntimeError, match="train"):
        predictor.predict(_make_readings(14))


def test_ridge_rf_p60_is_physiologically_plausible():
    predictor = RidgeRFPredictor()
    readings = _make_readings(250, base=120.0)
    predictor.train(readings)
    result = predictor.predict(readings[-14:])
    assert 30.0 <= result["p60"] <= 500.0


def test_ridge_rf_train_raises_on_insufficient_data():
    predictor = RidgeRFPredictor()
    with pytest.raises(ValueError, match="readings"):
        predictor.train(_make_readings(10))


def test_ridge_rf_predict_raises_on_short_input():
    predictor = RidgeRFPredictor()
    readings = _make_readings(250)
    predictor.train(readings)
    with pytest.raises(ValueError, match="readings"):
        predictor.predict(readings[:5])
