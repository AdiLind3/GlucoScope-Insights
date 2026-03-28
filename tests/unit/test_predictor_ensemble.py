# -*- coding: utf-8 -*-
import pytest
from unittest.mock import MagicMock
from datetime import datetime, timedelta
from src.services.glucose_predictor import EnsemblePredictor, PredictionResult


def _make_readings(n: int = 250, base: float = 120.0) -> list[tuple[datetime, float]]:
    import random
    random.seed(7)
    t0 = datetime(2026, 1, 1, 8, 0)
    readings: list[tuple[datetime, float]] = []
    g = base
    for i in range(n):
        g = max(40.0, min(400.0, g + random.gauss(0, 5)))
        readings.append((t0 + timedelta(minutes=5 * i), g))
    return readings


def _make_trained_ensemble() -> EnsemblePredictor:
    ensemble = EnsemblePredictor()
    readings = _make_readings(250)
    ensemble._ridge_rf.train(readings)
    mock_gf = MagicMock()
    mock_gf.predict.return_value = (
        [110.0 + i for i in range(12)],
        [0.1] * 12,
    )
    ensemble._gluformer = mock_gf
    return ensemble


def test_ensemble_predict_returns_prediction_result():
    ensemble = _make_trained_ensemble()
    result = ensemble.predict(_make_readings(50))
    assert isinstance(result, PredictionResult)


def test_ensemble_predict_p15_is_float():
    ensemble = _make_trained_ensemble()
    result = ensemble.predict(_make_readings(50))
    assert isinstance(result.p15, float)


def test_ensemble_predict_p180_is_float():
    ensemble = _make_trained_ensemble()
    result = ensemble.predict(_make_readings(50))
    assert isinstance(result.p180, float)


def test_ensemble_upper_band_above_lower_band():
    ensemble = _make_trained_ensemble()
    result = ensemble.predict(_make_readings(50))
    assert result.upper_band >= result.lower_band


def test_ensemble_returns_12_steps_5min_when_gluformer_available():
    ensemble = _make_trained_ensemble()
    result = ensemble.predict(_make_readings(50))
    assert len(result.steps_5min) == 12


def test_ensemble_falls_back_to_ridge_when_gluformer_fails():
    ensemble = EnsemblePredictor()
    readings = _make_readings(250)
    ensemble._ridge_rf.train(readings)
    mock_gf = MagicMock()
    mock_gf.predict.side_effect = RuntimeError("model unavailable")
    ensemble._gluformer = mock_gf
    result = ensemble.predict(readings[-50:])
    assert isinstance(result, PredictionResult)


def test_ensemble_fallback_steps_5min_has_12_interpolated_steps():
    ensemble = EnsemblePredictor()
    readings = _make_readings(250)
    ensemble._ridge_rf.train(readings)
    mock_gf = MagicMock()
    mock_gf.predict.side_effect = RuntimeError("model unavailable")
    ensemble._gluformer = mock_gf
    result = ensemble.predict(readings[-50:])
    assert len(result.steps_5min) == 12


def test_ensemble_p60_physiologically_plausible():
    ensemble = _make_trained_ensemble()
    result = ensemble.predict(_make_readings(50))
    assert 30.0 <= result.p60 <= 500.0
