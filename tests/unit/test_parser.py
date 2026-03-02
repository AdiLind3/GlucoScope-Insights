# -*- coding: utf-8 -*-
"""TDD tests for the Tandem CSV parser.

Tests verify parser behaviour (correct columns, types, row counts, mappings)
using the fixture constants defined in conftest.py.  No date or glucose values
are hardcoded here: expected values always come from the fixture constants so
the fixture and the tests stay in sync automatically.

Run: pytest tests/unit/test_parser.py -v
"""
import pytest
import pandas as pd
from pathlib import Path

from src.services.parser import parse_tandem_csv
from tests.conftest import (
    EXPECTED_CGM_COUNT,
    EXPECTED_BG_COUNT,
    EXPECTED_BOLUS_COUNT,
    FOOD_BOLUS,
    AUTO_BOLUS,
    CGM_ROWS,
)


class TestCGMSection:
    """CGM (EGV) readings - section 1 of the Tandem export."""

    def test_returns_three_dataframes(self, tandem_csv_file: Path) -> None:
        result = parse_tandem_csv(tandem_csv_file)
        assert len(result) == 3

    def test_cgm_has_required_columns(self, tandem_csv_file: Path) -> None:
        cgm_df, _, _ = parse_tandem_csv(tandem_csv_file)
        assert "timestamp" in cgm_df.columns
        assert "glucose_mg_dl" in cgm_df.columns

    def test_cgm_row_count_matches_fixture(self, tandem_csv_file: Path) -> None:
        cgm_df, _, _ = parse_tandem_csv(tandem_csv_file)
        assert len(cgm_df) == EXPECTED_CGM_COUNT

    def test_cgm_glucose_values_are_numeric(self, tandem_csv_file: Path) -> None:
        cgm_df, _, _ = parse_tandem_csv(tandem_csv_file)
        assert pd.api.types.is_numeric_dtype(cgm_df["glucose_mg_dl"])

    def test_cgm_glucose_values_match_fixture(self, tandem_csv_file: Path) -> None:
        """Glucose values must match what was written to the fixture file."""
        cgm_df, _, _ = parse_tandem_csv(tandem_csv_file)
        expected_values = [glucose for _, glucose in CGM_ROWS]
        assert list(cgm_df["glucose_mg_dl"]) == expected_values

    def test_cgm_timestamps_are_valid_datetimes(self, tandem_csv_file: Path) -> None:
        cgm_df, _, _ = parse_tandem_csv(tandem_csv_file)
        parsed = pd.to_datetime(cgm_df["timestamp"], errors="coerce")
        assert not parsed.isna().any()

    def test_cgm_glucose_values_in_physiological_range(self, tandem_csv_file: Path) -> None:
        """No metadata row should have leaked into the glucose column."""
        cgm_df, _, _ = parse_tandem_csv(tandem_csv_file)
        assert cgm_df["glucose_mg_dl"].between(20, 600).all()


class TestBGSection:
    """Pump BG (finger-stick) readings - section 2 of the Tandem export."""

    def test_pbe_has_required_columns(self, tandem_csv_file: Path) -> None:
        _, pbe_df, _ = parse_tandem_csv(tandem_csv_file)
        for col in ("timestamp", "glucose_mg_dl", "event_type", "note"):
            assert col in pbe_df.columns

    def test_pbe_row_count_matches_fixture(self, tandem_csv_file: Path) -> None:
        _, pbe_df, _ = parse_tandem_csv(tandem_csv_file)
        assert len(pbe_df) == EXPECTED_BG_COUNT

    def test_pbe_event_type_is_bg(self, tandem_csv_file: Path) -> None:
        _, pbe_df, _ = parse_tandem_csv(tandem_csv_file)
        assert (pbe_df["event_type"] == "BG").all()

    def test_pbe_glucose_values_are_numeric(self, tandem_csv_file: Path) -> None:
        _, pbe_df, _ = parse_tandem_csv(tandem_csv_file)
        assert pd.api.types.is_numeric_dtype(pbe_df["glucose_mg_dl"])

    def test_pbe_timestamps_are_valid_datetimes(self, tandem_csv_file: Path) -> None:
        _, pbe_df, _ = parse_tandem_csv(tandem_csv_file)
        parsed = pd.to_datetime(pbe_df["timestamp"], errors="coerce")
        assert not parsed.isna().any()

    def test_pbe_note_column_present_for_all_rows(self, tandem_csv_file: Path) -> None:
        _, pbe_df, _ = parse_tandem_csv(tandem_csv_file)
        assert "note" in pbe_df.columns


class TestBolusSection:
    """Bolus delivery events - section 3 of the Tandem export."""

    def test_bolus_has_required_columns(self, tandem_csv_file: Path) -> None:
        _, _, bolus_df = parse_tandem_csv(tandem_csv_file)
        required = [
            "timestamp", "bolus_type", "delivery_method", "glucose_mg_dl",
            "insulin_total", "insulin_food", "insulin_correction",
            "completion_status", "carbs_g", "target_bg",
            "correction_factor", "carb_ratio",
        ]
        for col in required:
            assert col in bolus_df.columns, f"Missing column: {col}"

    def test_bolus_row_count_matches_fixture(self, tandem_csv_file: Path) -> None:
        _, _, bolus_df = parse_tandem_csv(tandem_csv_file)
        assert len(bolus_df) == EXPECTED_BOLUS_COUNT

    def test_bolus_insulin_values_are_numeric(self, tandem_csv_file: Path) -> None:
        _, _, bolus_df = parse_tandem_csv(tandem_csv_file)
        assert pd.api.types.is_numeric_dtype(bolus_df["insulin_total"])

    def test_bolus_timestamps_are_valid_datetimes(self, tandem_csv_file: Path) -> None:
        _, _, bolus_df = parse_tandem_csv(tandem_csv_file)
        parsed = pd.to_datetime(bolus_df["timestamp"], errors="coerce")
        assert not parsed.isna().any()

    def test_food_bolus_carbs_match_fixture(self, tandem_csv_file: Path) -> None:
        """Food bolus carb value must match the fixture definition."""
        _, _, bolus_df = parse_tandem_csv(tandem_csv_file)
        food_rows = bolus_df[bolus_df["bolus_type"] == "Food"]
        assert len(food_rows) == 1
        assert food_rows.iloc[0]["carbs_g"] == FOOD_BOLUS["carbs_g"]

    def test_food_bolus_insulin_matches_fixture(self, tandem_csv_file: Path) -> None:
        _, _, bolus_df = parse_tandem_csv(tandem_csv_file)
        food_rows = bolus_df[bolus_df["bolus_type"] == "Food"]
        assert food_rows.iloc[0]["insulin_total"] == FOOD_BOLUS["insulin_total"]

    def test_auto_bolus_has_no_carbs(self, tandem_csv_file: Path) -> None:
        """Auto (Control-IQ) boluses carry no carbs."""
        _, _, bolus_df = parse_tandem_csv(tandem_csv_file)
        auto_rows = bolus_df[bolus_df["bolus_type"] == "Auto"]
        assert len(auto_rows) == 1
        assert auto_rows.iloc[0]["carbs_g"] == AUTO_BOLUS["carbs_g"]

    def test_bolus_types_include_food_and_auto(self, tandem_csv_file: Path) -> None:
        _, _, bolus_df = parse_tandem_csv(tandem_csv_file)
        types = set(bolus_df["bolus_type"].unique())
        assert "Food" in types
        assert "Auto" in types


class TestEdgeCases:
    """Parser robustness."""

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            parse_tandem_csv(tmp_path / "nonexistent.csv")

    def test_file_without_bolus_section_returns_empty_bolus_df(self, tmp_path: Path) -> None:
        from tests.conftest import _build_csv_content
        content_lines = _build_csv_content().splitlines()
        no_bolus = [l for l in content_lines if not l.startswith("Bolus") and "BolusType" not in l]
        csv_path = tmp_path / "no_bolus.csv"
        csv_path.write_text("\n".join(no_bolus), encoding="utf-8")
        _, _, bolus_df = parse_tandem_csv(csv_path)
        assert len(bolus_df) == 0

    def test_cgm_low_string_coerces_to_nan(self, tmp_path: Path) -> None:
        """Tandem/Dexcom exports 'LOW'/'HIGH' strings instead of numbers below/above sensor range.
        Parser must coerce these to NaN rather than crashing."""
        from tests.conftest import _build_csv_content
        ts, glucose = CGM_ROWS[0]
        content = _build_csv_content().replace(
            f"t:slim X2,1234567,EGV,{ts},{glucose}",
            f"t:slim X2,1234567,EGV,{ts},LOW",
        )
        csv_path = tmp_path / "low_cgm.csv"
        csv_path.write_text(content, encoding="utf-8")
        cgm_df, _, _ = parse_tandem_csv(csv_path)
        assert cgm_df["glucose_mg_dl"].isna().sum() == 1
