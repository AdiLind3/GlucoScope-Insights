# -*- coding: utf-8 -*-
"""GlucoVision data discovery script.

Reads every CSV in the data/ directory and logs a structured summary:
  - File metadata (size, encoding, row/column counts)
  - Column types, non-null counts, unique counts, sample values
  - Detected date/time columns with date range and approximate frequency
  - Probable glucose, insulin, and carb columns
  - Device/source heuristics (Tandem, Dexcom, Libre, etc.)
  - First 3 raw rows

Run: python discover_data.py
"""
import logging
from pathlib import Path

import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

_DATA_DIR = Path("data")

_DEVICE_KEYWORDS: dict[str, list[str]] = {
    "dexcom": ["dexcom", "clarity", "g6", "g7", "transmitter"],
    "libre": ["libre", "freestyle", "abbott", "librelink"],
    "medtronic": ["medtronic", "guardian", "minimed", "670g", "770g", "780g"],
    "omnipod": ["omnipod", "dash", "insulet"],
    "tandem": ["tandem", "t:slim", "control-iq", "controliq"],
    "xdrip": ["xdrip", "nightscout"],
    "tidepool": ["tidepool"],
    "diasend": ["diasend", "glooko"],
}

_DATE_FORMATS = [
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%Y-%m-%dT%H:%M:%S",
]

_INSULIN_KEYWORDS = ["insulin", "bolus", "basal", "dose", "units", "injection"]
_CARB_KEYWORDS = ["carb", "food", "meal", "cho", "nutrition"]


def _try_read_csv(csv_path: Path) -> pd.DataFrame | None:
    for encoding in ("utf-8", "utf-8-sig", "latin-1", "cp1252", "iso-8859-8"):
        try:
            return pd.read_csv(csv_path, encoding=encoding, low_memory=False)
        except (UnicodeDecodeError, pd.errors.ParserError, ValueError):
            continue
    return None


def _log_column_analysis(df: pd.DataFrame) -> None:
    logger.info("  Column Analysis:")
    header = f"  {'Column':<40} {'Type':<15} {'Non-Null':<12} {'Unique':<10} {'Sample Values'}"
    logger.info(header)
    logger.info("  %s", "-" * 110)
    for col in df.columns:
        non_null = df[col].notna().sum()
        unique = df[col].nunique()
        samples = str(df[col].dropna().head(3).tolist())[:50]
        logger.info(
            "  %-40s %-15s %-12s %-10s %s",
            str(col)[:40], str(df[col].dtype), non_null, unique, samples,
        )


def _log_date_columns(df: pd.DataFrame) -> None:
    logger.info("  Potential Date Columns:")
    for col in df.columns:
        sample = df[col].dropna().iloc[0] if df[col].notna().any() else None
        if not (sample and isinstance(sample, str)):
            continue
        for fmt in _DATE_FORMATS:
            try:
                pd.to_datetime(df[col].dropna().head(100), format=fmt)
                date_col = pd.to_datetime(df[col].dropna())
                span = (date_col.max() - date_col.min()).days
                logger.info("  '%s' matches format: %s", col, fmt)
                logger.info("     Range: %s -> %s  (%d days)", date_col.min(), date_col.max(), span)
                break
            except ValueError:
                continue


def _log_glucose_columns(df: pd.DataFrame) -> None:
    logger.info("  Potential Glucose Columns:")
    for col in df.columns:
        if df[col].dtype not in ("float64", "int64"):
            continue
        mean_val = df[col].dropna().mean() if df[col].notna().any() else 0
        col_range = f"{df[col].min():.1f}-{df[col].max():.1f}"
        if 30 < mean_val < 500:
            logger.info("  '%s' [mg/dL?] mean: %.1f, range: %s", col, mean_val, col_range)
        elif 1 < mean_val < 30:
            logger.info("  '%s' [mmol/L?] mean: %.1f, range: %s", col, mean_val, col_range)


def _log_insulin_columns(df: pd.DataFrame) -> None:
    logger.info("  Potential Insulin Columns:")
    for col in df.columns:
        col_lower = str(col).lower()
        if not any(kw in col_lower for kw in _INSULIN_KEYWORDS):
            continue
        non_null = df[col].notna().sum()
        if non_null == 0:
            continue
        logger.info("  '%s' -- non-null: %d, sample: %s", col, non_null,
                    df[col].dropna().head(5).tolist())


def _log_carb_columns(df: pd.DataFrame) -> None:
    logger.info("  Potential Carb Columns:")
    for col in df.columns:
        col_lower = str(col).lower()
        if not any(kw in col_lower for kw in _CARB_KEYWORDS):
            continue
        non_null = df[col].notna().sum()
        if non_null == 0:
            continue
        logger.info("  '%s' -- non-null: %d, sample: %s", col, non_null,
                    df[col].dropna().head(5).tolist())


def _log_device_detection(df: pd.DataFrame) -> None:
    logger.info("  Device/Source Detection:")
    all_text = " ".join(str(c).lower() for c in df.columns)
    if len(df) > 0:
        all_text += " " + " ".join(
            str(v).lower() for v in df.iloc[0].values if pd.notna(v)
        )
    detected = [
        device
        for device, keywords in _DEVICE_KEYWORDS.items()
        if any(kw in all_text for kw in keywords)
    ]
    if detected:
        logger.info("  Detected source(s): %s", ", ".join(detected))
    else:
        logger.info("  Could not auto-detect source. Manual mapping needed.")


def _analyse_file(csv_path: Path) -> None:
    logger.info("=" * 60)
    logger.info("File: %s", csv_path)
    logger.info("   Size: %.1f KB", csv_path.stat().st_size / 1024)

    df = _try_read_csv(csv_path)
    if df is None:
        logger.error("   Could not read %s with any supported encoding.", csv_path)
        return

    logger.info("   Rows: %d", len(df))
    logger.info("   Columns: %d", len(df.columns))

    _log_column_analysis(df)
    _log_date_columns(df)
    _log_glucose_columns(df)
    _log_insulin_columns(df)
    _log_carb_columns(df)
    _log_device_detection(df)

    logger.info("  First 3 rows (raw):")
    for i, row in enumerate(df.head(3).itertuples(index=False)):
        logger.info("  row %d: %s", i, list(row))

    logger.info("=" * 60)


def main() -> None:
    csv_files = sorted(_DATA_DIR.glob("**/*.csv"))
    if not csv_files:
        logger.warning("No CSV files found in %s", _DATA_DIR)
        return

    logger.info("Found %d CSV file(s) in %s", len(csv_files), _DATA_DIR)
    for csv_path in csv_files:
        _analyse_file(csv_path)


if __name__ == "__main__":
    main()
