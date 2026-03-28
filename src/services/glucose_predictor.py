# -*- coding: utf-8 -*-
"""Glucose prediction engine: Ridge+RF (Tier 1) + Gluformer-tiny (Tier 3) ensemble."""
import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import torch

from src.config.settings import get_sync_settings

logger = logging.getLogger(__name__)


@dataclass
class PredictionResult:
    p15: float
    p30: float
    p60: float
    p180: float
    lower_band: float
    upper_band: float
    steps_5min: list[float] = field(default_factory=list)    # ensemble average
    ridge_rf_steps: list[float] = field(default_factory=list)
    gluformer_steps: list[float] = field(default_factory=list)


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

    def train(self, readings: list[tuple[datetime, float]]) -> None:
        """Train four Ridge+RF models (one per prediction horizon) on all available data."""
        from sklearn.ensemble import RandomForestRegressor
        from sklearn.linear_model import Ridge
        from src.config.constants import PREDICTION_HORIZONS_STEPS, PREDICTION_MIN_READINGS

        if len(readings) < PREDICTION_MIN_READINGS:
            raise ValueError(
                f"train() requires at least {PREDICTION_MIN_READINGS} readings, got {len(readings)}"
            )

        X: dict[int, list[np.ndarray]] = {h: [] for h in PREDICTION_HORIZONS_STEPS}
        y: dict[int, list[float]] = {h: [] for h in PREDICTION_HORIZONS_STEPS}
        max_steps = max(PREDICTION_HORIZONS_STEPS.values())

        for i in range(13, len(readings) - max_steps):
            ts = readings[i][0]
            window = [r[1] for r in readings[i - 12: i + 1]]
            features = self._extract_features(window, ts)
            for horizon, steps in PREDICTION_HORIZONS_STEPS.items():
                X[horizon].append(features)
                y[horizon].append(readings[i + steps][1])

        for horizon in PREDICTION_HORIZONS_STEPS:
            if not X[horizon]:
                logger.warning("No training samples for %dmin horizon", horizon)
                continue
            x_arr = np.array(X[horizon])
            y_arr = np.array(y[horizon])
            ridge = Ridge(alpha=1.0)
            rf = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)
            ridge.fit(x_arr, y_arr)
            rf.fit(x_arr, y_arr)
            self._models[horizon] = (ridge, rf)
            logger.info("Trained %dmin models on %d samples", horizon, len(y_arr))

        self._is_trained = True

    def predict(self, readings: list[tuple[datetime, float]]) -> dict[str, float]:
        """Return {p15, p30, p60, p180} predicted mg/dL values."""
        from src.config.constants import PREDICTION_RIDGE_RF_LOOKBACK
        if not self._is_trained:
            raise RuntimeError("Call train() before predict()")
        if len(readings) < PREDICTION_RIDGE_RF_LOOKBACK:
            raise ValueError(
                f"predict() requires at least {PREDICTION_RIDGE_RF_LOOKBACK} readings, got {len(readings)}"
            )
        ts = readings[-1][0]
        window = [r[1] for r in readings[-13:]]
        features = self._extract_features(window, ts).reshape(1, -1)
        result: dict[str, float] = {}
        for horizon, (ridge, rf) in self._models.items():
            ridge_pred = float(ridge.predict(features)[0])
            rf_pred = float(rf.predict(features)[0])
            result[f"p{horizon}"] = (ridge_pred + rf_pred) / 2.0
        return result


class GluformerPredictor:
    """Gluformer-tiny transformer predictor with uncertainty quantification."""

    SUBJECT_ID = 0

    def __init__(self, model_path: str | None = None) -> None:
        from src.config.constants import PREDICTION_GLUFORMER_DEFAULT_LEN_SEQ, PREDICTION_GLUFORMER_MODEL_ID
        self._model_path: str = model_path or PREDICTION_GLUFORMER_MODEL_ID
        self._model: Any = None
        self._len_seq: int = PREDICTION_GLUFORMER_DEFAULT_LEN_SEQ
        self._lock = threading.Lock()

    def _load(self) -> None:
        """Lazy-load Gluformer model from local checkpoint or HuggingFace."""
        from transformers import AutoConfig, AutoModel
        source = "local checkpoint" if Path(self._model_path).exists() else "HuggingFace"
        logger.info("Loading Gluformer from %s: %s", source, self._model_path)
        config = AutoConfig.from_pretrained(self._model_path, trust_remote_code=True)
        self._len_seq = getattr(config, "len_seq", self._len_seq)
        self._model = AutoModel.from_pretrained(self._model_path, trust_remote_code=True)
        self._model.eval()
        logger.info("Gluformer loaded (len_seq=%d)", self._len_seq)

    def predict(self, readings: list[tuple[datetime, float]]) -> tuple[list[float], list[float]]:
        """Return (predictions[12], log_vars[12]) for next 60 min at 5-min intervals."""
        if not readings:
            raise ValueError("predict() requires at least one reading")

        if self._model is None:
            with self._lock:
                if self._model is None:
                    self._load()

        glucose_vals = [r[1] for r in readings]
        timestamps = [r[0] for r in readings]

        if len(glucose_vals) < self._len_seq:
            pad_count = self._len_seq - len(glucose_vals)
            first_ts = timestamps[0]
            pad_ts = [first_ts - timedelta(minutes=5 * (pad_count - i)) for i in range(pad_count)]
            timestamps = pad_ts + timestamps
            glucose_vals = [glucose_vals[0]] * pad_count + glucose_vals
        else:
            glucose_vals = glucose_vals[-self._len_seq:]
            timestamps = timestamps[-self._len_seq:]

        # Model expects 2D inputs (batch_size=1, seq_len) to skip the buggy unsqueeze branch.
        # Timestamps must be nanoseconds since epoch (int64) for the internal datetime normaliser.
        glucose_2d = np.array(glucose_vals, dtype=np.float32).reshape(1, -1)
        ts_ns = np.array([int(t.timestamp() * 1e9) for t in timestamps], dtype=np.int64).reshape(1, -1)
        with torch.no_grad():
            pred, log_var = self._model(self.SUBJECT_ID, ts_ns, glucose_2d)

        # pred: (1, 12, 1) -> [12 floats]; log_var: (1, 1, 1) -> scalar broadcast to 12
        preds_list = pred.squeeze().tolist()
        lv_scalar = log_var.squeeze().item()
        return preds_list, [lv_scalar] * len(preds_list)


class EnsemblePredictor:
    """Combines RidgeRF + Gluformer-tiny with graceful Gluformer fallback."""

    def __init__(self, gluformer_path: str | None = None) -> None:
        self._ridge_rf = RidgeRFPredictor()

        # Resolve model path: explicit arg > settings env var > HuggingFace default
        resolved_path = gluformer_path
        if resolved_path is None:
            cfg_path = get_sync_settings().gluformer_local_path
            if cfg_path and Path(cfg_path).exists():
                resolved_path = cfg_path
                logger.info("Fine-tuned Gluformer checkpoint found at %s", resolved_path)
            elif cfg_path:
                logger.warning(
                    "GLUFORMER_LOCAL_PATH set but path does not exist: %s — using HuggingFace",
                    cfg_path,
                )

        self._model_version: str = "finetuned-v1" if resolved_path else "base"
        self._gluformer: Any = GluformerPredictor(model_path=resolved_path)

    @property
    def model_version(self) -> str:
        """Return 'finetuned-v1' if a local checkpoint is loaded, else 'base'."""
        return self._model_version

    def train(self, readings: list[tuple[datetime, float]]) -> None:
        self._ridge_rf.train(readings)

    def predict(self, readings: list[tuple[datetime, float]]) -> PredictionResult:
        """Run ensemble inference; falls back to Ridge+RF if Gluformer fails."""
        ridge_preds = self._ridge_rf.predict(readings)

        try:
            gluformer_preds, log_var = self._gluformer.predict(readings)
            return self._blend(ridge_preds, gluformer_preds, log_var, readings[-1][1])
        except Exception as exc:
            logger.warning("Gluformer fallback (Ridge+RF only): %s: %s", type(exc).__name__, exc)
            return self._ridge_only(ridge_preds, readings[-1][1])

    def _blend(
        self,
        ridge: dict[str, float],
        gluformer: list[float],
        log_var: list[float],
        current_bg: float,
    ) -> PredictionResult:
        """Average both models per horizon; derive confidence from disagreement + uncertainty."""
        if len(gluformer) < 12:
            raise ValueError(f"Gluformer output must have 12 steps, got {len(gluformer)}")
        g15 = float(np.mean(gluformer[:3]))
        g30 = float(gluformer[5])
        g60 = float(gluformer[11])

        p15 = (ridge["p15"] + g15) / 2.0
        p30 = (ridge["p30"] + g30) / 2.0
        p60 = (ridge["p60"] + g60) / 2.0

        gluformer_std = float(np.mean([np.exp(lv / 2) for lv in log_var]))
        disagreement = float(np.mean([
            abs(ridge["p15"] - g15),
            abs(ridge["p60"] - g60),
        ]))
        half_band = max(disagreement, gluformer_std) * 1.96

        ridge_steps = _interpolate_steps(current_bg, ridge["p15"], ridge["p30"], ridge["p60"])
        gf_steps = gluformer[:12]
        ensemble_steps = [(r + g) / 2.0 for r, g in zip(ridge_steps, gf_steps)]

        return PredictionResult(
            p15=p15, p30=p30, p60=p60, p180=ridge["p180"],
            lower_band=current_bg - half_band,
            upper_band=current_bg + half_band,
            steps_5min=ensemble_steps,
            ridge_rf_steps=ridge_steps,
            gluformer_steps=gf_steps,
        )

    def _ridge_only(self, ridge: dict[str, float], current_bg: float) -> PredictionResult:
        half_band = abs(ridge["p60"] - ridge["p15"]) * 0.5
        ridge_steps = _interpolate_steps(current_bg, ridge["p15"], ridge["p30"], ridge["p60"])
        return PredictionResult(
            p15=ridge["p15"], p30=ridge["p30"],
            p60=ridge["p60"], p180=ridge["p180"],
            lower_band=current_bg - half_band,
            upper_band=current_bg + half_band,
            steps_5min=ridge_steps,
            ridge_rf_steps=ridge_steps,
            gluformer_steps=[],
        )


def _interpolate_steps(start: float, p15: float, p30: float, p60: float) -> list[float]:
    """Generate 12 x 5-min steps by linear interpolation between horizon anchors."""
    anchors = [(0, start), (3, p15), (6, p30), (12, p60)]
    steps: list[float] = []
    for step in range(1, 13):
        for j in range(len(anchors) - 1):
            t0, v0 = anchors[j]
            t1, v1 = anchors[j + 1]
            if t0 < step <= t1:
                t = (step - t0) / (t1 - t0)
                steps.append(v0 + (v1 - v0) * t)
                break
    return steps
