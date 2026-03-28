# -*- coding: utf-8 -*-
"""Glucose prediction engine: Ridge+RF (Tier 1) + Gluformer-tiny (Tier 3) ensemble."""
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class PredictionResult:
    p15: float
    p30: float
    p60: float
    p180: float
    lower_band: float
    upper_band: float
    steps_5min: list[float] = field(default_factory=list)


class RidgeRFPredictor:
    """Ridge regression + Random Forest ensemble for short-to-medium glucose prediction."""

    def __init__(self) -> None:
        self._models: dict[int, tuple[Any, Any]] = {}  # horizon -> (ridge, rf)
        self._is_trained: bool = False

    def _extract_features(self, glucose_window: list[float], ts: datetime) -> np.ndarray:
        """Build a 10-element feature vector from the last 13+ CGM readings."""
        from src.config.constants import PREDICTION_RIDGE_RF_LOOKBACK
        if len(glucose_window) < 3:
            raise ValueError(
                f"glucose_window needs at least 3 readings, got {len(glucose_window)}"
            )
        if len(glucose_window) < PREDICTION_RIDGE_RF_LOOKBACK:
            logger.warning(
                "Short window (%d readings, need %d) — delta features will be degraded",
                len(glucose_window), PREDICTION_RIDGE_RF_LOOKBACK,
            )
        current = glucose_window[-1]
        delta_5 = glucose_window[-1] - glucose_window[-2]
        delta_15 = glucose_window[-1] - glucose_window[-4] if len(glucose_window) >= 4 else delta_5
        delta_30 = glucose_window[-1] - glucose_window[-7] if len(glucose_window) >= 7 else delta_15
        delta_60 = glucose_window[-1] - glucose_window[-13] if len(glucose_window) >= 13 else delta_30
        acceleration = (glucose_window[-1] - 2 * glucose_window[-2] + glucose_window[-3])
        hour_rad = ts.hour * 2 * np.pi / 24
        day_rad = ts.weekday() * 2 * np.pi / 7
        return np.array([
            current, delta_5, delta_15, delta_30, delta_60, acceleration,
            np.sin(hour_rad), np.cos(hour_rad),
            np.sin(day_rad), np.cos(day_rad),
        ], dtype=np.float64)
