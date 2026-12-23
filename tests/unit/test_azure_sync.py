# -*- coding: utf-8 -*-
"""Tests for the Azure Tandem -> Nightscout sync: version pin, lookback and backfill diff."""
import importlib.util
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        f"azure_sync_{name}", ROOT / "azure-sync" / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _pinned_version(requirements: Path) -> str | None:
    match = re.search(r"^tconnectsync==([\d.]+)", requirements.read_text("utf-8"), re.MULTILINE)
    return match.group(1) if match else None


@pytest.fixture(scope="module")
def backfill() -> ModuleType:
    return _load("backfill")


def _entry(event_id: str, created_at: str, event_type: str = "Temp Basal") -> dict:
    return {"eventType": event_type, "created_at": created_at, "pump_event_id": event_id}


class TestVersionPin:
    def test_azure_pins_version_with_event_codes_fix(self) -> None:
        assert _pinned_version(ROOT / "azure-sync" / "requirements.txt") == "3.0.4"

    def test_local_app_pins_same_version_as_azure(self) -> None:
        assert _pinned_version(ROOT / "requirements.txt") == _pinned_version(
            ROOT / "azure-sync" / "requirements.txt"
        )


class TestLookback:
    def test_default_lookback_covers_a_week_of_late_pump_uploads(self) -> None:
        pytest.importorskip("azure.functions")
        assert _load("function_app").DEFAULT_HOURS_BACK == 168


class TestFindMissingEntries:
    def test_event_absent_from_nightscout_is_missing(self, backfill) -> None:
        planned = [_entry("2", "2026-12-02 10:00:00+02:00")]
        existing = [_entry("1", "2026-12-02T07:00:00.000Z")]
        assert backfill.find_missing_entries(planned, existing) == planned

    def test_event_with_known_pump_id_is_skipped(self, backfill) -> None:
        planned = [_entry("1", "2026-12-02 10:00:00+02:00", "Note")]
        existing = [_entry("1", "2026-12-02T08:00:00.000Z", "Site Change")]
        assert backfill.find_missing_entries(planned, existing) == []

    def test_same_type_and_instant_is_skipped_to_avoid_overwrite(self, backfill) -> None:
        planned = [_entry("2", "2026-12-02 10:00:00+02:00")]
        existing = [_entry("1", "2026-12-02T08:00:00.000Z")]
        assert backfill.find_missing_entries(planned, existing) == []

    def test_same_instant_with_other_type_is_missing(self, backfill) -> None:
        planned = [_entry("2", "2026-12-02 10:00:00+02:00", "Combo Bolus")]
        existing = [_entry("1", "2026-12-02T08:00:00.000Z")]
        assert backfill.find_missing_entries(planned, existing) == planned


class TestCaptureNightscout:
    def test_reports_no_previous_upload(self, backfill) -> None:
        assert backfill.CaptureNightscout().last_uploaded_entry("Temp Basal") is None

    def test_collects_entries_instead_of_uploading(self, backfill) -> None:
        capture = backfill.CaptureNightscout()
        capture.upload_entry({"eventType": "Note"})
        assert capture.entries == [{"eventType": "Note"}]


NOW = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def freshness() -> ModuleType:
    return _load("freshness")


class TestFreshness:
    def test_data_newer_than_three_days_is_fresh(self, freshness) -> None:
        assert freshness.is_fresh(NOW - timedelta(hours=71), NOW) is True

    def test_data_older_than_three_days_is_stale(self, freshness) -> None:
        assert freshness.is_fresh(NOW - timedelta(hours=73), NOW) is False

    def test_no_data_at_all_is_stale(self, freshness) -> None:
        assert freshness.is_fresh(None, NOW) is False

    def test_latest_event_time_is_parsed_as_utc(self, freshness) -> None:
        treatments = [{"created_at": "2026-12-22T19:00:00.000Z"}]
        assert freshness.latest_event_time(treatments) == NOW - timedelta(hours=1)

    def test_latest_event_time_is_none_without_treatments(self, freshness) -> None:
        assert freshness.latest_event_time([]) is None

    def test_fresh_data_logs_the_marker_the_azure_alert_looks_for(
        self, freshness, caplog, monkeypatch
    ) -> None:
        monkeypatch.setattr(
            freshness, "fetch_latest_pump_treatment", lambda now: [{"created_at": now.isoformat()}]
        )
        with caplog.at_level("INFO"):
            freshness.report_freshness(NOW)
        assert "PUMP_DATA_FRESH" in caplog.text

    def test_stale_data_does_not_log_the_fresh_marker(
        self, freshness, caplog, monkeypatch
    ) -> None:
        monkeypatch.setattr(freshness, "fetch_latest_pump_treatment", lambda now: [])
        with caplog.at_level("INFO"):
            freshness.report_freshness(NOW)
        assert "PUMP_DATA_FRESH" not in caplog.text
