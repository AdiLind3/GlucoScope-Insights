# -*- coding: utf-8 -*-
"""Data quality auditor: detects per-day gaps in CGM, bolus, and basal data.

Pipeline context:
  CGM   -> Dexcom sensor -> Nightscout (direct)
  Bolus/Basal/Carbs -> Tandem Source -> Nightscout (via tconnectsync)

Key indicator: 'tandem_sync_gap' = CGM present but bolus OR basal suspiciously low,
meaning the Tandem Source -> Nightscout pipeline broke for that day.
"""
import logging
import statistics
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from src.database.connection import get_connection

logger = logging.getLogger(__name__)

_MAX_RETRIES = 3
_MIN_GOOD_DAY_CGM = 200        # CGM readings required to be a "baseline good day"
_DEFAULT_BOLUS_THRESHOLD = 2   # absolute minimum for T1D (no baseline fallback)
_DEFAULT_BASAL_THRESHOLD = 1   # at least 1 basal event expected per day

_UPSERT_SQL = """
INSERT INTO daily_data_audit
    (date, cgm_count, bolus_count, basal_count, carbs_count,
     has_problem, problem_types, retry_count, last_retry_at, status, last_updated_at)
VALUES (?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?)
ON CONFLICT(date) DO UPDATE SET
    cgm_count     = excluded.cgm_count,
    bolus_count   = excluded.bolus_count,
    basal_count   = excluded.basal_count,
    carbs_count   = excluded.carbs_count,
    has_problem   = excluded.has_problem,
    problem_types = excluded.problem_types,
    status        = CASE
        WHEN excluded.has_problem = 0 THEN 'ok'
        WHEN daily_data_audit.retry_count >= 3 THEN 'failed'
        ELSE 'problem' END,
    last_updated_at = excluded.last_updated_at
"""


@dataclass
class DayStats:
    date: str
    cgm_count: int
    bolus_count: int
    basal_count: int
    carbs_count: int


@dataclass
class Baseline:
    cgm_median: float
    bolus_median: float
    basal_median: float
    carbs_median: float
    good_day_count: int


def compute_day_stats(conn, target_date: str) -> DayStats:
    """Count CGM, bolus, basal, and carb-bolus rows for a single date."""
    cgm = conn.execute(
        "SELECT COUNT(*) FROM cgm_readings WHERE DATE(timestamp) = ?", (target_date,)
    ).fetchone()[0]
    bolus = conn.execute(
        "SELECT COUNT(*) FROM bolus_events WHERE DATE(timestamp) = ?", (target_date,)
    ).fetchone()[0]
    basal = conn.execute(
        "SELECT COUNT(*) FROM basal_events WHERE DATE(timestamp) = ?", (target_date,)
    ).fetchone()[0]
    carbs = conn.execute(
        "SELECT COUNT(*) FROM bolus_events WHERE DATE(timestamp) = ? AND carbs_g > 0",
        (target_date,),
    ).fetchone()[0]
    return DayStats(date=target_date, cgm_count=cgm, bolus_count=bolus, basal_count=basal, carbs_count=carbs)


def compute_baseline(conn, window_days: int = 14) -> Baseline | None:
    """Compute median counts from good days (CGM >= _MIN_GOOD_DAY_CGM) in window."""
    cgm_rows = conn.execute(
        "SELECT DATE(timestamp) as day, COUNT(*) FROM cgm_readings "
        "WHERE timestamp >= DATE('now', ?) GROUP BY day HAVING COUNT(*) >= ?",
        (f"-{window_days} days", _MIN_GOOD_DAY_CGM),
    ).fetchall()
    if len(cgm_rows) < 3:
        return None
    good_days = tuple(r[0] for r in cgm_rows)
    ph = ",".join("?" * len(good_days))
    bolus_map = dict(conn.execute(
        f"SELECT DATE(timestamp), COUNT(*) FROM bolus_events WHERE DATE(timestamp) IN ({ph}) GROUP BY DATE(timestamp)",
        good_days,
    ).fetchall())
    basal_map = dict(conn.execute(
        f"SELECT DATE(timestamp), COUNT(*) FROM basal_events WHERE DATE(timestamp) IN ({ph}) GROUP BY DATE(timestamp)",
        good_days,
    ).fetchall())
    carbs_map = dict(conn.execute(
        f"SELECT DATE(timestamp), COUNT(*) FROM bolus_events "
        f"WHERE DATE(timestamp) IN ({ph}) AND carbs_g > 0 GROUP BY DATE(timestamp)",
        good_days,
    ).fetchall())
    return Baseline(
        cgm_median=statistics.median(r[1] for r in cgm_rows),
        bolus_median=statistics.median(bolus_map.get(d, 0) for d in good_days),
        basal_median=statistics.median(basal_map.get(d, 0) for d in good_days),
        carbs_median=statistics.median(carbs_map.get(d, 0) for d in good_days),
        good_day_count=len(cgm_rows),
    )


def detect_problems(stats: DayStats, baseline: Baseline | None) -> list[str]:
    """Return a list of problem codes for a day's stats compared to the baseline."""
    if stats.cgm_count == 0:
        return ["cgm_missing"]

    problems = []
    cgm_threshold = (baseline.cgm_median * 0.5) if baseline else (_MIN_GOOD_DAY_CGM * 0.5)
    if stats.cgm_count < cgm_threshold:
        problems.append("cgm_low")

    if stats.cgm_count >= 50:
        bolus_min = max(_DEFAULT_BOLUS_THRESHOLD, (baseline.bolus_median * 0.3) if baseline else 0)
        basal_min = max(_DEFAULT_BASAL_THRESHOLD, (baseline.basal_median * 0.3) if baseline else 0)
        if stats.bolus_count < bolus_min or stats.basal_count < basal_min:
            problems.append("tandem_sync_gap")

        # carbs_gap: tconnectsync stopped delivering carb entries.
        # Fires when: no carbs at all, or < 20% of the typical baseline carbs median.
        # Requires baseline carbs_median >= 1 to avoid false positives on low-carb users.
        if baseline and baseline.carbs_median >= 1:
            carbs_min = baseline.carbs_median * 0.2
            if stats.carbs_count < carbs_min:
                problems.append("carbs_gap")
        elif baseline is None and stats.carbs_count == 0:
            # No baseline yet: flag any day with CGM but zero carbs as a soft warning.
            problems.append("carbs_gap")

    return problems


def upsert_audit_row(db_path: Path, stats: DayStats, problems: list[str]) -> None:
    """Write or refresh the audit row for a date, preserving retry_count on updates."""
    status = "ok" if not problems else "problem"
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            _UPSERT_SQL,
            (stats.date, stats.cgm_count, stats.bolus_count, stats.basal_count, stats.carbs_count,
             1 if problems else 0, ",".join(problems), status, now),
        )


def mark_retry_attempted(db_path: Path, target_date: str) -> None:
    """Increment retry_count and update status. Sets 'failed' when max retries reached."""
    now = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE daily_data_audit SET retry_count = retry_count + 1, last_retry_at = ?, "
            "status = CASE WHEN retry_count + 1 >= ? THEN 'failed' ELSE 'retrying' END "
            "WHERE date = ?",
            (now, _MAX_RETRIES, target_date),
        )
    logger.info("Retry attempted for %s", target_date)


def refresh_audit_table(db_path: Path, scan_days: int = 30) -> list[str]:
    """Recompute stats and problems for every day in the range. Returns list of problem dates."""
    today = date.today()
    problem_dates: list[str] = []
    now = datetime.now(timezone.utc).isoformat()

    with get_connection(db_path) as conn:
        baseline = compute_baseline(conn, window_days=min(scan_days, 14))
        rows_to_write: list[tuple] = []
        for i in range(scan_days, -1, -1):
            target = (today - timedelta(days=i)).isoformat()
            stats = compute_day_stats(conn, target)
            problems = detect_problems(stats, baseline)
            if problems:
                problem_dates.append(target)
            status = "ok" if not problems else "problem"
            rows_to_write.append((
                stats.date, stats.cgm_count, stats.bolus_count, stats.basal_count, stats.carbs_count,
                1 if problems else 0, ",".join(problems), status, now,
            ))
        conn.executemany(_UPSERT_SQL, rows_to_write)

    logger.info("Audit refresh: %d days, %d with problems", scan_days + 1, len(problem_dates))
    return problem_dates


def get_problem_dates(db_path: Path) -> list[dict]:
    """Return audit rows that have problems and have not yet exhausted retries."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT date, problem_types, retry_count FROM daily_data_audit "
            "WHERE has_problem = 1 AND retry_count < ? AND status != 'failed'",
            (_MAX_RETRIES,),
        ).fetchall()
    return [{"date": r[0], "problem_types": r[1], "retry_count": r[2]} for r in rows]


def read_audit_table(db_path: Path, days: int = 30) -> list[dict]:
    """Return all audit rows for the last N days, newest first."""
    cols = ["date", "cgm_count", "bolus_count", "basal_count", "carbs_count",
            "has_problem", "problem_types", "retry_count", "last_retry_at", "status", "last_updated_at"]
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT " + ", ".join(cols) + " FROM daily_data_audit "
            "WHERE date >= DATE('now', ?) ORDER BY date DESC",
            (f"-{days} days",),
        ).fetchall()
    return [dict(zip(cols, row)) for row in rows]
