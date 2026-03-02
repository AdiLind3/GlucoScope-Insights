# -*- coding: utf-8 -*-
"""Tandem t:slim CSV parser.

The Tandem daily-timeline export embeds three distinct tables in a single file,
each preceded by its own header row.  This parser splits the file into those
sections and returns three tidy DataFrames.

Sections (in order):
    1. CGM (EGV) readings  - header contains "Readings (mg/dL)"
    2. Pump BG readings    - header contains "BG (mg/dL)" and "Note"
    3. Bolus events        - header starts with "Type,BolusType"
"""
import io
import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

# Sentinels used to detect each section's header row
_CGM_SENTINEL = "Readings (mg/dL)"
_BG_SENTINEL = "BG (mg/dL)"
_BOLUS_SENTINEL = "Type,BolusType"

# Column renames: raw CSV name -> normalised DataFrame column
_CGM_RENAME = {
    "EventDateTime": "timestamp",
    "Readings (mg/dL)": "glucose_mg_dl",
}

_BG_RENAME = {
    "EventDateTime": "timestamp",
    "BG (mg/dL)": "glucose_mg_dl",
    "Description": "event_type",
    "Note": "note",
}

_BOLUS_RENAME = {
    "CompletionDateTime": "timestamp",
    "BolusType": "bolus_type",
    "BolusDeliveryMethod": "delivery_method",
    "BG (mg/dL)": "glucose_mg_dl",
    "InsulinDelivered": "insulin_total",
    "FoodDelivered": "insulin_food",
    "CorrectionDelivered": "insulin_correction",
    "CompletionStatusDesc": "completion_status",
    "BolexStartDateTime": "bolex_start",
    "BolexCompletionDateTime": "bolex_completion",
    "BolexInsulinDelivered": "bolex_insulin",
    "BolexCompletionStatusDesc": "bolex_status",
    "StandardPercent": "standard_percent",
    "Duration (mins)": "duration_mins",
    "CarbSize": "carbs_g",
    "TargetBG (mg/dL)": "target_bg",
    "CorrectionFactor": "correction_factor",
    "CarbRatio": "carb_ratio",
}


def parse_tandem_csv(
    csv_path: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Parse a Tandem t:slim daily-timeline CSV export.

    Returns:
        cgm_df     - CGM readings (timestamp, glucose_mg_dl)
        pbe_df     - Pump BG / finger-stick events
        bolus_df   - Bolus delivery events
    """
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    logger.info("Parsing Tandem CSV: %s", csv_path)

    raw_lines = csv_path.read_text(encoding="utf-8-sig").splitlines()
    cgm_lines, bg_lines, bolus_lines = _split_sections(raw_lines)

    cgm_df = _parse_section(cgm_lines, _CGM_RENAME, numeric_cols=["glucose_mg_dl"])
    pbe_df = _parse_section(bg_lines, _BG_RENAME, numeric_cols=["glucose_mg_dl"])
    bolus_df = _parse_section(
        bolus_lines,
        _BOLUS_RENAME,
        numeric_cols=[
            "glucose_mg_dl", "insulin_total", "insulin_food",
            "insulin_correction", "bolex_insulin", "standard_percent",
            "duration_mins", "carbs_g", "target_bg",
            "correction_factor", "carb_ratio",
        ],
    )

    logger.info(
        "Parsed: cgm=%d  pump_bg=%d  bolus=%d",
        len(cgm_df), len(pbe_df), len(bolus_df),
    )
    return cgm_df, pbe_df, bolus_df


def _split_sections(
    lines: list[str],
) -> tuple[list[str], list[str], list[str]]:
    """Identify and return the raw lines belonging to each section."""
    cgm_start = bg_start = bolus_start = -1

    for i, line in enumerate(lines):
        if _CGM_SENTINEL in line and "DeviceType" in line:
            cgm_start = i
        elif _BG_SENTINEL in line and "Note" in line and "DeviceType" in line:
            bg_start = i
        elif line.startswith(_BOLUS_SENTINEL):
            bolus_start = i

    cgm_end = bg_start if bg_start != -1 else (bolus_start if bolus_start != -1 else len(lines))
    bg_end = bolus_start if bolus_start != -1 else len(lines)

    cgm_lines: list[str] = []
    bg_lines: list[str] = []
    bolus_lines: list[str] = []

    if cgm_start != -1:
        cgm_lines = [l for l in lines[cgm_start:cgm_end] if l.strip()]
    if bg_start != -1:
        bg_lines = [l for l in lines[bg_start:bg_end] if l.strip()]
    if bolus_start != -1:
        bolus_lines = [l for l in lines[bolus_start:] if l.strip()]

    return cgm_lines, bg_lines, bolus_lines


def _parse_section(
    lines: list[str],
    rename_map: dict[str, str],
    numeric_cols: list[str],
) -> pd.DataFrame:
    """Parse a list of CSV lines into a renamed, typed DataFrame."""
    if not lines:
        return pd.DataFrame(columns=list(rename_map.values()))

    text = "\n".join(lines)
    df = pd.read_csv(io.StringIO(text), dtype=str)

    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Drop columns not referenced in the rename map (device type, serial, etc.)
    keep = [c for c in df.columns if c in rename_map.values()]
    return df[keep].reset_index(drop=True)
