# -*- coding: utf-8 -*-
"""Tests for GluformerPredictor local checkpoint fallback and model_version tagging."""
from pathlib import Path
from unittest.mock import patch

import pytest

from src.services.glucose_predictor import EnsemblePredictor


def test_model_version_is_base_when_no_local_path(tmp_path):
    with patch("src.services.glucose_predictor.get_sync_settings") as mock_settings:
        mock_settings.return_value.gluformer_local_path = None
        predictor = EnsemblePredictor()
    assert predictor.model_version == "base"


def test_model_version_is_base_when_path_does_not_exist(tmp_path):
    nonexistent = str(tmp_path / "no-such-dir")
    with patch("src.services.glucose_predictor.get_sync_settings") as mock_settings:
        mock_settings.return_value.gluformer_local_path = nonexistent
        predictor = EnsemblePredictor()
    assert predictor.model_version == "base"


def test_model_version_is_finetuned_when_path_exists(tmp_path):
    checkpoint_dir = tmp_path / "gluformer-finetuned"
    checkpoint_dir.mkdir()
    with patch("src.services.glucose_predictor.get_sync_settings") as mock_settings:
        mock_settings.return_value.gluformer_local_path = str(checkpoint_dir)
        predictor = EnsemblePredictor()
    assert predictor.model_version == "finetuned-v1"


def test_gluformer_uses_local_path_when_exists(tmp_path):
    checkpoint_dir = tmp_path / "gluformer-finetuned"
    checkpoint_dir.mkdir()
    with patch("src.services.glucose_predictor.get_sync_settings") as mock_settings:
        mock_settings.return_value.gluformer_local_path = str(checkpoint_dir)
        predictor = EnsemblePredictor()
    assert predictor._gluformer._model_path == str(checkpoint_dir)


def test_gluformer_uses_hf_model_id_when_no_local_path():
    from src.config.constants import PREDICTION_GLUFORMER_MODEL_ID
    with patch("src.services.glucose_predictor.get_sync_settings") as mock_settings:
        mock_settings.return_value.gluformer_local_path = None
        predictor = EnsemblePredictor()
    assert predictor._gluformer._model_path == PREDICTION_GLUFORMER_MODEL_ID
