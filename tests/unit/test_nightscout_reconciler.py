# -*- coding: utf-8 -*-
"""TDD tests for nightscout_reconciler — pure functions and DB-dependent functions."""
from datetime import datetime, timezone
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _iso(dt_str: str) -> str:
    """Return ISO string without tz suffix, matching DB format."""
    return dt_str  # already in %Y-%m-%dT%H:%M:%S form


def _rec(timestamp: str, glucose: float) -> dict:
    return {"timestamp": timestamp, "glucose_mg_dl": glucose}


def _make_records(base_epoch_secs: int, count: int, step_secs: int = 300) -> list[dict]:
    """Generate CGM records starting at base_epoch_secs, every step_secs."""
    result = []
    for i in range(count):
        epoch = base_epoch_secs + i * step_secs
        ts = datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        glucose = 100.0 + (i % 10) * 5.0
        result.append({"timestamp": ts, "glucose_mg_dl": glucose})
    return result


_BASE_EPOCH = 1704067200  # 2024-01-01T00:00:00 UTC


# ---------------------------------------------------------------------------
# TestAlignByTimestamp
# ---------------------------------------------------------------------------


class TestAlignByTimestamp:
    def test_exact_match_places_pair_in_matched(self) -> None:
        from src.services.nightscout_reconciler import align_by_timestamp

        ns = [_rec("2024-01-01T08:00:00", 120.0)]
        local = [_rec("2024-01-01T08:00:00", 120.0)]
        result = align_by_timestamp(ns, local)
        assert len(result.matched) == 1

    def test_within_tolerance_is_matched(self) -> None:
        from src.services.nightscout_reconciler import align_by_timestamp

        ns = [_rec("2024-01-01T08:00:00", 120.0)]
        local = [_rec("2024-01-01T08:00:25", 120.0)]  # 25s drift, within 30s
        result = align_by_timestamp(ns, local, tolerance_secs=30)
        assert len(result.matched) == 1

    def test_beyond_tolerance_goes_to_unmatched_ns(self) -> None:
        from src.services.nightscout_reconciler import align_by_timestamp

        ns = [_rec("2024-01-01T08:00:00", 120.0)]
        local = [_rec("2024-01-01T08:01:00", 120.0)]  # 60s drift, beyond 30s
        result = align_by_timestamp(ns, local, tolerance_secs=30)
        assert len(result.unmatched_ns) == 1

    def test_beyond_tolerance_goes_to_unmatched_local(self) -> None:
        from src.services.nightscout_reconciler import align_by_timestamp

        ns = [_rec("2024-01-01T08:00:00", 120.0)]
        local = [_rec("2024-01-01T08:01:00", 120.0)]  # 60s drift
        result = align_by_timestamp(ns, local, tolerance_secs=30)
        assert len(result.unmatched_local) == 1

    def test_local_only_record_is_unmatched_local(self) -> None:
        from src.services.nightscout_reconciler import align_by_timestamp

        ns: list[dict] = []
        local = [_rec("2024-01-01T08:00:00", 120.0)]
        result = align_by_timestamp(ns, local)
        assert len(result.unmatched_local) == 1

    def test_matched_count_correct_for_perfect_set(self) -> None:
        from src.services.nightscout_reconciler import align_by_timestamp

        ns = _make_records(_BASE_EPOCH, 5)
        local = _make_records(_BASE_EPOCH, 5)
        result = align_by_timestamp(ns, local)
        assert len(result.matched) == 5

    def test_each_local_record_matched_at_most_once(self) -> None:
        from src.services.nightscout_reconciler import align_by_timestamp

        # Two NS records both within tolerance of same local record
        ns = [
            _rec("2024-01-01T08:00:00", 120.0),
            _rec("2024-01-01T08:00:10", 121.0),
        ]
        local = [_rec("2024-01-01T08:00:05", 120.0)]
        result = align_by_timestamp(ns, local)
        assert len(result.matched) == 1

    def test_unmatched_ns_count_for_partial_overlap(self) -> None:
        from src.services.nightscout_reconciler import align_by_timestamp

        ns = _make_records(_BASE_EPOCH, 5)
        local = _make_records(_BASE_EPOCH, 3)
        result = align_by_timestamp(ns, local)
        assert len(result.unmatched_ns) == 2


# ---------------------------------------------------------------------------
# TestComputeMetricsFromRecords
# ---------------------------------------------------------------------------


class TestComputeMetricsFromRecords:
    def test_returns_none_for_empty_records(self) -> None:
        from src.services.nightscout_reconciler import compute_metrics_from_records

        result = compute_metrics_from_records([])
        assert result["tir_pct"] is None

    def test_returns_none_for_single_record(self) -> None:
        from src.services.nightscout_reconciler import compute_metrics_from_records

        result = compute_metrics_from_records([_rec("2024-01-01T08:00:00", 120.0)])
        assert result["gmi_pct"] is None

    def test_tir_pct_is_float_for_valid_records(self) -> None:
        from src.services.nightscout_reconciler import compute_metrics_from_records

        records = _make_records(_BASE_EPOCH, 50)
        result = compute_metrics_from_records(records)
        assert isinstance(result["tir_pct"], float)

    def test_gmi_pct_is_float_for_valid_records(self) -> None:
        from src.services.nightscout_reconciler import compute_metrics_from_records

        records = _make_records(_BASE_EPOCH, 50)
        result = compute_metrics_from_records(records)
        assert isinstance(result["gmi_pct"], float)

    def test_all_eight_keys_present_in_result(self) -> None:
        from src.services.nightscout_reconciler import compute_metrics_from_records, _METRIC_TOLERANCES

        records = _make_records(_BASE_EPOCH, 50)
        result = compute_metrics_from_records(records)
        assert set(result.keys()) == set(_METRIC_TOLERANCES.keys())

    def test_cv_pct_is_float_for_valid_records(self) -> None:
        from src.services.nightscout_reconciler import compute_metrics_from_records

        records = _make_records(_BASE_EPOCH, 50)
        result = compute_metrics_from_records(records)
        assert isinstance(result["cv_pct"], float)


# ---------------------------------------------------------------------------
# TestCompareMetrics
# ---------------------------------------------------------------------------


class TestCompareMetrics:
    def test_within_tolerance_true_when_delta_small(self) -> None:
        from src.services.nightscout_reconciler import compare_metrics

        ns = {"tir_pct": 70.0, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
              "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        local = {"tir_pct": 70.5, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
                 "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        deltas = compare_metrics(ns, local)
        tir_delta = next(d for d in deltas if d.metric_name == "tir_pct")
        assert tir_delta.within_tolerance is True

    def test_within_tolerance_false_when_delta_large(self) -> None:
        from src.services.nightscout_reconciler import compare_metrics

        ns = {"tir_pct": 70.0, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
              "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        local = {"tir_pct": 55.0, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
                 "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        deltas = compare_metrics(ns, local)
        tir_delta = next(d for d in deltas if d.metric_name == "tir_pct")
        assert tir_delta.within_tolerance is False

    def test_delta_is_none_when_ns_value_is_none(self) -> None:
        from src.services.nightscout_reconciler import compare_metrics

        ns = {"tir_pct": None, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
              "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        local = {"tir_pct": 70.0, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
                 "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        deltas = compare_metrics(ns, local)
        tir_delta = next(d for d in deltas if d.metric_name == "tir_pct")
        assert tir_delta.delta is None

    def test_within_tolerance_false_when_delta_is_none(self) -> None:
        from src.services.nightscout_reconciler import compare_metrics

        ns = {"tir_pct": None, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
              "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        local = {"tir_pct": 70.0, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
                 "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        deltas = compare_metrics(ns, local)
        tir_delta = next(d for d in deltas if d.metric_name == "tir_pct")
        assert tir_delta.within_tolerance is False

    def test_returns_eight_metric_deltas(self) -> None:
        from src.services.nightscout_reconciler import compare_metrics

        ns = {"tir_pct": 70.0, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
              "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        local = ns.copy()
        deltas = compare_metrics(ns, local)
        assert len(deltas) == 8

    def test_delta_value_is_ns_minus_local(self) -> None:
        from src.services.nightscout_reconciler import compare_metrics

        ns = {"tir_pct": 72.0, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
              "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        local = {"tir_pct": 70.0, "tbr_pct": 2.0, "tar_pct": 20.0, "cv_pct": 30.0,
                 "gmi_pct": 6.5, "mage": 50.0, "lbgi": 2.0, "hbgi": 3.0}
        deltas = compare_metrics(ns, local)
        tir_delta = next(d for d in deltas if d.metric_name == "tir_pct")
        assert abs(tir_delta.delta - 2.0) < 0.001


# ---------------------------------------------------------------------------
# TestFindLocalNearDuplicates (uses real tmp DB)
# ---------------------------------------------------------------------------


@pytest.fixture()
def dup_db(tmp_path: Path) -> Path:
    from src.database.connection import init_db

    db = tmp_path / "dup_test.db"
    init_db(db)
    return db


def _insert_cgm_sync(db_path: Path, rows: list[tuple[str, float]]) -> None:
    import sqlite3

    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO cgm_readings (timestamp, glucose_mg_dl) VALUES (?, ?)",
            rows,
        )


class TestFindLocalNearDuplicates:
    @pytest.mark.asyncio
    async def test_returns_empty_when_records_far_apart(self, dup_db: Path) -> None:
        from src.services.nightscout_reconciler import find_local_near_duplicates

        _insert_cgm_sync(dup_db, [
            ("2024-01-01T08:00:00", 120.0),
            ("2024-01-01T08:05:00", 125.0),  # 300s apart
        ])
        result = await find_local_near_duplicates(dup_db, window_secs=60)
        assert len(result) == 0

    @pytest.mark.asyncio
    async def test_detects_pair_within_window(self, dup_db: Path) -> None:
        from src.services.nightscout_reconciler import find_local_near_duplicates

        _insert_cgm_sync(dup_db, [
            ("2024-01-01T08:00:00", 120.0),
            ("2024-01-01T08:00:30", 122.0),  # 30s apart — within 60s
        ])
        result = await find_local_near_duplicates(dup_db, window_secs=60)
        assert len(result) == 1

    @pytest.mark.asyncio
    async def test_delta_secs_is_correct(self, dup_db: Path) -> None:
        from src.services.nightscout_reconciler import find_local_near_duplicates

        _insert_cgm_sync(dup_db, [
            ("2024-01-01T08:00:00", 120.0),
            ("2024-01-01T08:00:45", 122.0),  # 45s apart
        ])
        result = await find_local_near_duplicates(dup_db, window_secs=60)
        assert result[0].delta_secs == 45

    @pytest.mark.asyncio
    async def test_boundary_exactly_at_window_is_excluded(self, dup_db: Path) -> None:
        from src.services.nightscout_reconciler import find_local_near_duplicates

        _insert_cgm_sync(dup_db, [
            ("2024-01-01T08:00:00", 120.0),
            ("2024-01-01T08:01:00", 122.0),  # exactly 60s — NOT within (<60)
        ])
        result = await find_local_near_duplicates(dup_db, window_secs=60)
        assert len(result) == 0


# ---------------------------------------------------------------------------
# TestComputeReconciliation (uses real tmp DB)
# ---------------------------------------------------------------------------


@pytest.fixture()
def rec_db(tmp_path: Path) -> Path:
    from src.database.connection import init_db

    db = tmp_path / "rec_test.db"
    init_db(db)
    return db


class TestComputeReconciliation:
    @pytest.mark.asyncio
    async def test_missing_in_local_populated_for_unmatched_ns(self, rec_db: Path) -> None:
        from src.services.nightscout_reconciler import compute_reconciliation
        from datetime import timedelta

        now = datetime(2024, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
        since = now - timedelta(hours=1)
        ns_records = [_rec("2024-01-01T09:00:00", 120.0), _rec("2024-01-01T09:05:00", 125.0)]
        local_records: list[dict] = []
        result = await compute_reconciliation(ns_records, local_records, 1, since, now, rec_db)
        assert len(result.missing_in_local) == 2

    @pytest.mark.asyncio
    async def test_extra_in_local_populated_for_unmatched_local(self, rec_db: Path) -> None:
        from src.services.nightscout_reconciler import compute_reconciliation
        from datetime import timedelta

        now = datetime(2024, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
        since = now - timedelta(hours=1)
        ns_records: list[dict] = []
        local_records = [_rec("2024-01-01T09:00:00", 120.0)]
        result = await compute_reconciliation(ns_records, local_records, 1, since, now, rec_db)
        assert len(result.extra_in_local) == 1

    @pytest.mark.asyncio
    async def test_coverage_pct_is_100_when_all_matched(self, rec_db: Path) -> None:
        from src.services.nightscout_reconciler import compute_reconciliation
        from datetime import timedelta

        now = datetime(2024, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
        since = now - timedelta(hours=1)
        ns_records = [_rec("2024-01-01T09:00:00", 120.0), _rec("2024-01-01T09:05:00", 125.0)]
        local_records = [_rec("2024-01-01T09:00:00", 120.0), _rec("2024-01-01T09:05:00", 125.0)]
        result = await compute_reconciliation(ns_records, local_records, 1, since, now, rec_db)
        assert result.coverage_pct == 100.0

    @pytest.mark.asyncio
    async def test_coverage_pct_is_0_when_total_ns_is_0(self, rec_db: Path) -> None:
        from src.services.nightscout_reconciler import compute_reconciliation
        from datetime import timedelta

        now = datetime(2024, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
        since = now - timedelta(hours=1)
        result = await compute_reconciliation([], [], 1, since, now, rec_db)
        assert result.coverage_pct == 0.0

    @pytest.mark.asyncio
    async def test_value_mismatches_detected_above_threshold(self, rec_db: Path) -> None:
        from src.services.nightscout_reconciler import compute_reconciliation
        from datetime import timedelta

        now = datetime(2024, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
        since = now - timedelta(hours=1)
        ns_records = [_rec("2024-01-01T09:00:00", 120.0)]
        local_records = [_rec("2024-01-01T09:00:00", 130.0)]  # 10 mg/dL delta > 2.0 threshold
        result = await compute_reconciliation(ns_records, local_records, 1, since, now, rec_db)
        assert len(result.value_mismatches) == 1

    @pytest.mark.asyncio
    async def test_value_mismatches_empty_below_threshold(self, rec_db: Path) -> None:
        from src.services.nightscout_reconciler import compute_reconciliation
        from datetime import timedelta

        now = datetime(2024, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
        since = now - timedelta(hours=1)
        ns_records = [_rec("2024-01-01T09:00:00", 120.0)]
        local_records = [_rec("2024-01-01T09:00:00", 121.0)]  # 1 mg/dL delta < 2.0 threshold
        result = await compute_reconciliation(ns_records, local_records, 1, since, now, rec_db)
        assert len(result.value_mismatches) == 0

    @pytest.mark.asyncio
    async def test_total_ns_count_correct(self, rec_db: Path) -> None:
        from src.services.nightscout_reconciler import compute_reconciliation
        from datetime import timedelta

        now = datetime(2024, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
        since = now - timedelta(hours=1)
        ns_records = _make_records(_BASE_EPOCH, 10)
        local_records = _make_records(_BASE_EPOCH, 7)
        result = await compute_reconciliation(ns_records, local_records, 1, since, now, rec_db)
        assert result.total_ns == 10

    @pytest.mark.asyncio
    async def test_total_local_count_correct(self, rec_db: Path) -> None:
        from src.services.nightscout_reconciler import compute_reconciliation
        from datetime import timedelta

        now = datetime(2024, 1, 1, 10, 0, 0, tzinfo=timezone.utc)
        since = now - timedelta(hours=1)
        ns_records = _make_records(_BASE_EPOCH, 10)
        local_records = _make_records(_BASE_EPOCH, 7)
        result = await compute_reconciliation(ns_records, local_records, 1, since, now, rec_db)
        assert result.total_local == 7
