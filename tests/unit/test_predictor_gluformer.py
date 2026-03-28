# -*- coding: utf-8 -*-
import pytest
import torch
from unittest.mock import MagicMock
from datetime import datetime, timedelta
from src.services.glucose_predictor import GluformerPredictor


def _make_readings(n: int, base: float = 120.0) -> list[tuple[datetime, float]]:
    t0 = datetime(2026, 1, 1, 8, 0)
    return [(t0 + timedelta(minutes=5 * i), base + i * 0.1) for i in range(n)]


def _mock_gluformer(len_seq: int = 24) -> MagicMock:
    mock = MagicMock()
    mock.return_value = (
        torch.tensor([100.0 + i for i in range(12)]).reshape(1, 12, 1),
        torch.tensor([[[-0.5]]]),
    )
    return mock


def test_gluformer_predict_returns_12_predictions():
    predictor = GluformerPredictor()
    predictor._model = _mock_gluformer()
    predictor._len_seq = 24
    preds, _ = predictor.predict(_make_readings(30))
    assert len(preds) == 12


def test_gluformer_predict_returns_12_log_vars():
    predictor = GluformerPredictor()
    predictor._model = _mock_gluformer()
    predictor._len_seq = 24
    _, log_vars = predictor.predict(_make_readings(30))
    assert len(log_vars) == 12


def test_gluformer_passes_subject_id_zero():
    predictor = GluformerPredictor()
    mock_model = _mock_gluformer()
    predictor._model = mock_model
    predictor._len_seq = 24
    predictor.predict(_make_readings(30))
    call_args = mock_model.call_args[0]
    assert call_args[0] == 0


def test_gluformer_pads_short_sequence_to_len_seq():
    predictor = GluformerPredictor()
    mock_model = _mock_gluformer()
    predictor._model = mock_model
    predictor._len_seq = 24
    predictor.predict(_make_readings(10))  # fewer than len_seq
    call_args = mock_model.call_args[0]
    assert call_args[2].shape[1] == 24


def test_gluformer_truncates_long_sequence_to_len_seq():
    predictor = GluformerPredictor()
    mock_model = _mock_gluformer()
    predictor._model = mock_model
    predictor._len_seq = 24
    predictor.predict(_make_readings(60))  # more than len_seq
    call_args = mock_model.call_args[0]
    assert call_args[2].shape[1] == 24


def test_gluformer_pad_timestamps_are_before_first_real_timestamp():
    predictor = GluformerPredictor()
    mock_model = _mock_gluformer()
    predictor._model = mock_model
    predictor._len_seq = 24
    readings = _make_readings(10)
    predictor.predict(readings)
    call_args = mock_model.call_args[0]
    pad_timestamps = call_args[1]
    assert pad_timestamps[0][0].item() < int(readings[0][0].timestamp() * 1e9)


def test_gluformer_predictions_are_floats():
    predictor = GluformerPredictor()
    predictor._model = _mock_gluformer()
    predictor._len_seq = 24
    preds, _ = predictor.predict(_make_readings(30))
    assert all(isinstance(p, float) for p in preds)


def test_gluformer_predict_raises_on_empty_readings():
    predictor = GluformerPredictor()
    predictor._model = _mock_gluformer()
    predictor._len_seq = 24
    with pytest.raises(ValueError, match="at least one reading"):
        predictor.predict([])


def test_gluformer_pad_glucose_uses_first_real_value():
    predictor = GluformerPredictor()
    mock_model = _mock_gluformer()
    predictor._model = mock_model
    predictor._len_seq = 24
    readings = _make_readings(10)
    predictor.predict(readings)
    call_args = mock_model.call_args[0]
    glucose_passed = call_args[2]
    assert glucose_passed[0][0] == readings[0][1]
