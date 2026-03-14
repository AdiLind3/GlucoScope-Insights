# -*- coding: utf-8 -*-
"""Tests for src/services/data_auditor.py.

TDD: tests written before implementation.
One assertion per test.
"""
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest

from src.database.connection import get_connection, init_db


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    init_db(path)
    return path


def _insert_cgm(db_path: Path, day: str, count: int) -> None:
    """Insert up to 288 CGM readings (5-min intervals) for a given date."""
    all_slots = [
        f"{day}T{h:02d}:{m:02d}:00"
        for h in range(24)
        for m in range(0, 60, 5)
    ]
    rows = [(ts, 100.0) for ts in all_slots[:count]]
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)", rows
        )
        conn.commit()


def _insert_bolus(db_path: Path, day: str, count: int, carbs: float = 0.0) -> None:
    rows = [(f"{day}T{h:02d}:30:00", 1.0, carbs) for h in range(min(count, 24))]
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO bolus_events (timestamp, insulin_total, carbs_g, completion_status) "
            "VALUES (?, ?, ?, 'Completed')",
            rows,
        )
        conn.commit()


def _insert_basal(db_path: Path, day: str, count: int) -> None:
    rows = [(f"{day}T{h:02d}:00:00", 0.9, "scheduled", "tandem") for h in range(min(count, 24))]
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO basal_events (timestamp, basal_rate, basal_type, source) "
            "VALUES (?, ?, ?, ?)",
            rows,
        )
        conn.commit()


def _today() -> str:
    return date.today().isoformat()


def _days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


# ---------------------------------------------------------------------------
# compute_day_stats
# ---------------------------------------------------------------------------


class TestComputeDayStats:
    def test_cgm_count_zero_for_empty_day(self, db_path) -> None:
        from src.services.data_auditor import compute_day_stats

        with get_connection(db_path) as conn:
            stats = compute_day_stats(conn, _today())
        assert stats.cgm_count == 0

    def test_cgm_count_matches_inserted_rows(self, db_path) -> None:
        from src.services.data_auditor import compute_day_stats

        _insert_cgm(db_path, _today(), 12)
        with get_connection(db_path) as conn:
            stats = compute_day_stats(conn, _today())
        assert stats.cgm_count == 12

    def test_bolus_count_matches_inserted_rows(self, db_path) -> None:
        from src.services.data_auditor import compute_day_stats

        _insert_bolus(db_path, _today(), 5)
        with get_connection(db_path) as conn:
            stats = compute_day_stats(conn, _today())
        assert stats.bolus_count == 5

    def test_basal_count_matches_inserted_rows(self, db_path) -> None:
        from src.services.data_auditor import compute_day_stats

        _insert_basal(db_path, _today(), 3)
        with get_connection(db_path) as conn:
            stats = compute_day_stats(conn, _today())
        assert stats.basal_count == 3

    def test_carbs_count_only_bolus_with_carbs(self, db_path) -> None:
        from src.services.data_auditor import compute_day_stats

        _insert_bolus(db_path, _today(), 3, carbs=40.0)  # 3 with carbs
        _insert_bolus(db_path, _days_ago(0), 0)           # no extra no-carb bolus today (already inserted)
        with get_connection(db_path) as conn:
            stats = compute_day_stats(conn, _today())
        assert stats.carbs_count == 3

    def test_carbs_count_zero_when_no_carbs_logged(self, db_path) -> None:
        from src.services.data_auditor import compute_day_stats

        _insert_bolus(db_path, _today(), 4, carbs=0.0)
        with get_connection(db_path) as conn:
            stats = compute_day_stats(conn, _today())
        assert stats.carbs_count == 0

    def test_stats_date_matches_target(self, db_path) -> None:
        from src.services.data_auditor import compute_day_stats

        target = _days_ago(3)
        with get_connection(db_path) as conn:
            stats = compute_day_stats(conn, target)
        assert stats.date == target


# ---------------------------------------------------------------------------
# compute_baseline
# ---------------------------------------------------------------------------


class TestComputeBaseline:
    def _populate_good_days(self, db_path: Path, n: int = 5) -> None:
        for i in range(2, 2 + n):
            day = _days_ago(i)
            _insert_cgm(db_path, day, 250)  # 250 readings > _MIN_GOOD_DAY_CGM threshold
            _insert_bolus(db_path, day, 6, carbs=30.0)
            _insert_basal(db_path, day, 8)

    def test_returns_none_when_fewer_than_3_good_days(self, db_path) -> None:
        from src.services.data_auditor import compute_baseline

        with get_connection(db_path) as conn:
            result = compute_baseline(conn, window_days=7)
        assert result is None

    def test_returns_baseline_when_enough_good_days(self, db_path) -> None:
        from src.services.data_auditor import compute_baseline

        self._populate_good_days(db_path, n=5)
        with get_connection(db_path) as conn:
            result = compute_baseline(conn, window_days=14)
        assert result is not None

    def test_good_day_count_is_correct(self, db_path) -> None:
        from src.services.data_auditor import compute_baseline

        self._populate_good_days(db_path, n=4)
        with get_connection(db_path) as conn:
            result = compute_baseline(conn, window_days=14)
        assert result.good_day_count == 4

    def test_bolus_median_is_positive(self, db_path) -> None:
        from src.services.data_auditor import compute_baseline

        self._populate_good_days(db_path, n=5)
        with get_connection(db_path) as conn:
            result = compute_baseline(conn, window_days=14)
        assert result.bolus_median > 0

    def test_basal_median_is_positive(self, db_path) -> None:
        from src.services.data_auditor import compute_baseline

        self._populate_good_days(db_path, n=5)
        with get_connection(db_path) as conn:
            result = compute_baseline(conn, window_days=14)
        assert result.basal_median > 0

    def test_carbs_median_is_positive_when_carbs_logged(self, db_path) -> None:
        from src.services.data_auditor import compute_baseline

        self._populate_good_days(db_path, n=5)
        with get_connection(db_path) as conn:
            result = compute_baseline(conn, window_days=14)
        assert result.carbs_median > 0


# ---------------------------------------------------------------------------
# detect_problems
# ---------------------------------------------------------------------------


class TestDetectProblems:
    def _good_stats(self, day: str = "2026-03-10"):
        from src.services.data_auditor import DayStats
        return DayStats(date=day, cgm_count=280, bolus_count=8, basal_count=12, carbs_count=4)

    def _baseline(self):
        from src.services.data_auditor import Baseline
        return Baseline(cgm_median=270.0, bolus_median=8.0, basal_median=12.0, carbs_median=4.0, good_day_count=10)

    def test_no_problems_for_good_day(self, db_path) -> None:
        from src.services.data_auditor import detect_problems

        assert detect_problems(self._good_stats(), self._baseline()) == []

    def test_cgm_missing_when_zero(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        stats = DayStats(date="2026-03-10", cgm_count=0, bolus_count=5, basal_count=5, carbs_count=2)
        assert "cgm_missing" in detect_problems(stats, self._baseline())

    def test_cgm_low_when_below_threshold(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        stats = DayStats(date="2026-03-10", cgm_count=50, bolus_count=5, basal_count=5, carbs_count=2)
        assert "cgm_low" in detect_problems(stats, self._baseline())

    def test_tandem_sync_gap_when_basal_missing(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        stats = DayStats(date="2026-03-10", cgm_count=250, bolus_count=8, basal_count=0, carbs_count=3)
        assert "tandem_sync_gap" in detect_problems(stats, self._baseline())

    def test_tandem_sync_gap_when_bolus_missing(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        stats = DayStats(date="2026-03-10", cgm_count=250, bolus_count=0, basal_count=12, carbs_count=0)
        assert "tandem_sync_gap" in detect_problems(stats, self._baseline())

    def test_no_tandem_gap_flagged_when_cgm_also_missing(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        stats = DayStats(date="2026-03-10", cgm_count=0, bolus_count=0, basal_count=0, carbs_count=0)
        assert "tandem_sync_gap" not in detect_problems(stats, self._baseline())

    def test_no_problems_without_baseline_when_counts_ok(self, db_path) -> None:
        from src.services.data_auditor import detect_problems

        assert detect_problems(self._good_stats(), None) == []

    def test_tandem_sync_gap_without_baseline_uses_absolute_min(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        stats = DayStats(date="2026-03-10", cgm_count=200, bolus_count=0, basal_count=0, carbs_count=0)
        assert "tandem_sync_gap" in detect_problems(stats, None)

    def test_carbs_gap_when_zero_carbs_with_baseline(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        stats = DayStats(date="2026-03-10", cgm_count=250, bolus_count=8, basal_count=12, carbs_count=0)
        assert "carbs_gap" in detect_problems(stats, self._baseline())

    def test_carbs_gap_when_significantly_below_baseline(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        # carbs_median=4.0, threshold=4*0.2=0.8, so carbs_count=0 triggers gap
        stats = DayStats(date="2026-03-10", cgm_count=250, bolus_count=8, basal_count=12, carbs_count=0)
        assert "carbs_gap" in detect_problems(stats, self._baseline())

    def test_no_carbs_gap_when_carbs_near_baseline(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        # carbs_median=4.0, threshold=0.8; carbs_count=2 is above threshold
        stats = DayStats(date="2026-03-10", cgm_count=250, bolus_count=8, basal_count=12, carbs_count=2)
        assert "carbs_gap" not in detect_problems(stats, self._baseline())

    def test_carbs_gap_suppressed_when_baseline_carbs_median_zero(self, db_path) -> None:
        from src.services.data_auditor import Baseline, DayStats, detect_problems

        # User never logs carbs - baseline carbs_median=0; should not false-positive
        baseline = Baseline(cgm_median=270.0, bolus_median=8.0, basal_median=12.0, carbs_median=0.0, good_day_count=10)
        stats = DayStats(date="2026-03-10", cgm_count=250, bolus_count=8, basal_count=12, carbs_count=0)
        assert "carbs_gap" not in detect_problems(stats, baseline)

    def test_carbs_gap_without_baseline_fires_when_zero_carbs(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        stats = DayStats(date="2026-03-10", cgm_count=200, bolus_count=5, basal_count=8, carbs_count=0)
        assert "carbs_gap" in detect_problems(stats, None)

    def test_carbs_gap_not_raised_when_cgm_too_low(self, db_path) -> None:
        from src.services.data_auditor import DayStats, detect_problems

        # CGM < 50, the tandem/carbs checks are skipped entirely
        stats = DayStats(date="2026-03-10", cgm_count=20, bolus_count=0, basal_count=0, carbs_count=0)
        assert "carbs_gap" not in detect_problems(stats, self._baseline())


# ---------------------------------------------------------------------------
# upsert_audit_row / read_audit_table
# ---------------------------------------------------------------------------


class TestAuditPersistence:
    def _good_stats(self):
        from src.services.data_auditor import DayStats
        return DayStats(date=_today(), cgm_count=280, bolus_count=8, basal_count=12, carbs_count=4)

    def test_row_is_created_after_upsert(self, db_path) -> None:
        from src.services.data_auditor import read_audit_table, upsert_audit_row

        upsert_audit_row(db_path, self._good_stats(), [])
        rows = read_audit_table(db_path, days=1)
        assert len(rows) == 1

    def test_ok_status_when_no_problems(self, db_path) -> None:
        from src.services.data_auditor import read_audit_table, upsert_audit_row

        upsert_audit_row(db_path, self._good_stats(), [])
        assert read_audit_table(db_path, days=1)[0]["status"] == "ok"

    def test_problem_status_when_problems_exist(self, db_path) -> None:
        from src.services.data_auditor import read_audit_table, upsert_audit_row

        upsert_audit_row(db_path, self._good_stats(), ["tandem_sync_gap"])
        assert read_audit_table(db_path, days=1)[0]["status"] == "problem"

    def test_retry_count_preserved_on_second_upsert(self, db_path) -> None:
        from src.services.data_auditor import mark_retry_attempted, read_audit_table, upsert_audit_row

        upsert_audit_row(db_path, self._good_stats(), ["tandem_sync_gap"])
        mark_retry_attempted(db_path, _today())
        upsert_audit_row(db_path, self._good_stats(), ["tandem_sync_gap"])  # second refresh
        assert read_audit_table(db_path, days=1)[0]["retry_count"] == 1

    def test_problem_types_stored_as_string(self, db_path) -> None:
        from src.services.data_auditor import read_audit_table, upsert_audit_row

        upsert_audit_row(db_path, self._good_stats(), ["tandem_sync_gap", "cgm_low"])
        row = read_audit_table(db_path, days=1)[0]
        assert "tandem_sync_gap" in row["problem_types"]


# ---------------------------------------------------------------------------
# mark_retry_attempted
# ---------------------------------------------------------------------------


class TestMarkRetryAttempted:
    def test_retry_count_increments(self, db_path) -> None:
        from src.services.data_auditor import DayStats, mark_retry_attempted, read_audit_table, upsert_audit_row

        stats = DayStats(date=_today(), cgm_count=200, bolus_count=0, basal_count=0, carbs_count=0)
        upsert_audit_row(db_path, stats, ["tandem_sync_gap"])
        mark_retry_attempted(db_path, _today())
        assert read_audit_table(db_path, days=1)[0]["retry_count"] == 1

    def test_status_becomes_failed_at_max_retries(self, db_path) -> None:
        from src.services.data_auditor import DayStats, mark_retry_attempted, read_audit_table, upsert_audit_row

        stats = DayStats(date=_today(), cgm_count=200, bolus_count=0, basal_count=0, carbs_count=0)
        upsert_audit_row(db_path, stats, ["tandem_sync_gap"])
        for _ in range(3):
            mark_retry_attempted(db_path, _today())
        assert read_audit_table(db_path, days=1)[0]["status"] == "failed"


# ---------------------------------------------------------------------------
# refresh_audit_table / get_problem_dates
# ---------------------------------------------------------------------------


class TestRefreshAndProblemDates:
    def test_refresh_creates_rows_for_scan_range(self, db_path) -> None:
        from src.services.data_auditor import read_audit_table, refresh_audit_table

        refresh_audit_table(db_path, scan_days=3)
        rows = read_audit_table(db_path, days=4)
        assert len(rows) >= 3

    def test_refresh_returns_problem_dates(self, db_path) -> None:
        from src.services.data_auditor import refresh_audit_table

        _insert_cgm(db_path, _days_ago(1), 20)  # 20 readings = cgm_low, bolus/basal missing
        problem_dates = refresh_audit_table(db_path, scan_days=2)
        assert len(problem_dates) >= 1

    def test_get_problem_dates_excludes_ok_rows(self, db_path) -> None:
        from src.services.data_auditor import DayStats, get_problem_dates, upsert_audit_row

        stats = DayStats(date=_today(), cgm_count=280, bolus_count=8, basal_count=12, carbs_count=4)
        upsert_audit_row(db_path, stats, [])
        assert get_problem_dates(db_path) == []

    def test_get_problem_dates_returns_problem_rows(self, db_path) -> None:
        from src.services.data_auditor import DayStats, get_problem_dates, upsert_audit_row

        stats = DayStats(date=_today(), cgm_count=200, bolus_count=0, basal_count=0, carbs_count=0)
        upsert_audit_row(db_path, stats, ["tandem_sync_gap"])
        assert len(get_problem_dates(db_path)) == 1

    def test_get_problem_dates_excludes_failed_rows(self, db_path) -> None:
        from src.services.data_auditor import DayStats, get_problem_dates, mark_retry_attempted, upsert_audit_row

        stats = DayStats(date=_today(), cgm_count=200, bolus_count=0, basal_count=0, carbs_count=0)
        upsert_audit_row(db_path, stats, ["tandem_sync_gap"])
        for _ in range(3):
            mark_retry_attempted(db_path, _today())
        assert get_problem_dates(db_path) == []

    def test_get_problem_dates_has_date_field(self, db_path) -> None:
        from src.services.data_auditor import DayStats, get_problem_dates, upsert_audit_row

        stats = DayStats(date=_today(), cgm_count=200, bolus_count=0, basal_count=0, carbs_count=0)
        upsert_audit_row(db_path, stats, ["tandem_sync_gap"])
        assert "date" in get_problem_dates(db_path)[0]
