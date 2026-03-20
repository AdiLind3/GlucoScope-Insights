# -*- coding: utf-8 -*-
"""Nightscout reconciliation — compare local SQLite CGM data against Nightscout (ground truth).

Nightscout is treated as the source of truth. This module:
- Fetches raw CGM entries from NS without storing them (read-only comparison)
- Aligns local vs NS records by timestamp (within tolerance)
- Detects near-duplicate records in the local DB
- Computes identical metrics from both datasets and diffs them
"""
import bisect
import hashlib
import logging
import statistics
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import httpx

from src.database.connection import get_async_connection
from src.services.metrics import (
    calculate_cv,
    calculate_gmi,
    calculate_hbgi,
    calculate_lbgi,
    calculate_mage,
    calculate_tar,
    calculate_tbr,
    calculate_tir,
)

logger = logging.getLogger(__name__)

_EPOCH_TO_UTC_FMT = "%Y-%m-%dT%H:%M:%S"
_MISMATCH_THRESHOLD_MG_DL = 2.0
_DUP_QUERY_LIMIT = 500
_TIMEOUT = 15.0

_METRIC_TOLERANCES: dict[str, float] = {
    "tir_pct": 1.0,
    "tbr_pct": 1.0,
    "tar_pct": 1.0,
    "cv_pct": 1.0,
    "gmi_pct": 0.1,
    "mage": 5.0,
    "lbgi": 0.5,
    "hbgi": 0.5,
}


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass
class ValueMismatch:
    timestamp: str
    ns_value: float
    local_value: float
    delta: float


@dataclass
class DuplicateCandidate:
    ts1: str
    ts2: str
    val1: float
    val2: float
    delta_secs: int


@dataclass
class MetricDelta:
    metric_name: str
    ns_value: float | None
    local_value: float | None
    delta: float | None
    within_tolerance: bool


@dataclass
class AlignedResult:
    matched: list[tuple[dict, dict]]
    unmatched_ns: list[dict]
    unmatched_local: list[dict]


@dataclass
class CgmReconciliation:
    period_days: int
    since_iso: str
    until_iso: str
    total_ns: int
    total_local: int
    matched_count: int
    missing_in_local: list[str]
    extra_in_local: list[str]
    value_mismatches: list[ValueMismatch]
    coverage_pct: float
    duplicate_candidates: list[DuplicateCandidate]
    duplicates_truncated: bool


# ---------------------------------------------------------------------------
# I/O — NS fetch
# ---------------------------------------------------------------------------


def _sha1_header(api_secret: str) -> dict[str, str]:
    hashed = hashlib.sha1(api_secret.encode()).hexdigest()
    return {"api-secret": hashed, "Accept": "application/json"}


async def fetch_ns_cgm(
    url: str,
    api_secret: str,
    since_dt: datetime,
    until_dt: datetime,
) -> list[dict]:
    """Fetch SGV entries from Nightscout for the given window. Does not store anything."""
    base = url.rstrip("/")
    since_iso = since_dt.strftime(_EPOCH_TO_UTC_FMT)
    until_iso = until_dt.strftime(_EPOCH_TO_UTC_FMT)
    params = {
        "count": 10000,
        "find[dateString][$gte]": since_iso,
        "find[dateString][$lte]": until_iso,
    }
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.get(
            f"{base}/api/v1/entries.json",
            headers=_sha1_header(api_secret),
            params=params,
        )
    if resp.status_code == 401:
        raise PermissionError("Nightscout authentication failed (401)")
    if resp.status_code >= 400:
        raise RuntimeError(f"Nightscout entries fetch failed: HTTP {resp.status_code}")

    records = []
    for entry in resp.json():
        sgv = entry.get("sgv")
        epoch = entry.get("date")
        if sgv is None or not epoch:
            continue
        try:
            ts = datetime.fromtimestamp(float(epoch) / 1000.0, tz=timezone.utc).strftime(
                _EPOCH_TO_UTC_FMT
            )
        except (ValueError, OSError):
            logger.warning("Skipping NS entry with invalid epoch: %s", epoch)
            continue
        records.append({"timestamp": ts, "glucose_mg_dl": float(sgv)})

    logger.info("Fetched %d CGM entries from Nightscout (%s to %s)", len(records), since_iso, until_iso)
    return records


# ---------------------------------------------------------------------------
# I/O — local DB fetch
# ---------------------------------------------------------------------------


async def fetch_local_cgm(
    db_path: Path,
    since_dt: datetime,
    until_dt: datetime,
) -> list[dict]:
    """Fetch CGM readings from local SQLite for the given window."""
    async with get_async_connection(db_path) as conn:
        rows = await conn.execute(
            "SELECT timestamp, glucose_mg_dl FROM cgm_readings "
            "WHERE timestamp >= ? AND timestamp < ? "
            "AND glucose_mg_dl BETWEEN 20 AND 600 "
            "ORDER BY timestamp ASC",
            (since_dt.strftime(_EPOCH_TO_UTC_FMT), until_dt.strftime(_EPOCH_TO_UTC_FMT)),
        )
        data = await rows.fetchall()
    return [{"timestamp": row[0], "glucose_mg_dl": row[1]} for row in data]


# ---------------------------------------------------------------------------
# Timestamp alignment
# ---------------------------------------------------------------------------


def _ts_to_epoch(ts: str) -> int:
    """Parse ISO UTC string to integer epoch seconds. Handles optional sub-seconds and tz suffix."""
    clean = ts[:19]  # take only YYYY-MM-DDTHH:MM:SS regardless of trailing content
    return int(datetime.strptime(clean, _EPOCH_TO_UTC_FMT).replace(tzinfo=timezone.utc).timestamp())


def _find_nearest(
    epoch_list: list[int],
    consumed: list[bool],
    target: int,
    tolerance_secs: int,
) -> int | None:
    """Return index of nearest unclaimed epoch within tolerance, or None."""
    pos = bisect.bisect_left(epoch_list, target)
    best_idx: int | None = None
    best_dist = tolerance_secs + 1

    for i in (pos - 1, pos):
        if 0 <= i < len(epoch_list) and not consumed[i]:
            dist = abs(epoch_list[i] - target)
            if dist < best_dist:
                best_dist = dist
                best_idx = i

    return best_idx


def align_by_timestamp(
    ns_records: list[dict],
    local_records: list[dict],
    tolerance_secs: int = 30,
) -> AlignedResult:
    """Greedy nearest-neighbor alignment. Each local record is claimed at most once."""
    if not local_records:
        return AlignedResult(matched=[], unmatched_ns=list(ns_records), unmatched_local=[])

    local_sorted = sorted(local_records, key=lambda r: r["timestamp"])
    local_epochs = [_ts_to_epoch(r["timestamp"]) for r in local_sorted]
    consumed = [False] * len(local_sorted)

    matched: list[tuple[dict, dict]] = []
    unmatched_ns: list[dict] = []

    for ns_rec in ns_records:
        target = _ts_to_epoch(ns_rec["timestamp"])
        idx = _find_nearest(local_epochs, consumed, target, tolerance_secs)
        if idx is not None:
            consumed[idx] = True
            matched.append((ns_rec, local_sorted[idx]))
        else:
            unmatched_ns.append(ns_rec)

    unmatched_local = [local_sorted[i] for i, c in enumerate(consumed) if not c]
    return AlignedResult(matched=matched, unmatched_ns=unmatched_ns, unmatched_local=unmatched_local)


# ---------------------------------------------------------------------------
# Near-duplicate detection
# ---------------------------------------------------------------------------


async def find_local_near_duplicates(
    db_path: Path,
    window_secs: int = 60,
) -> list[DuplicateCandidate]:
    """Return pairs of local CGM readings within window_secs of each other."""
    sql = """
        SELECT
            a.timestamp,
            b.timestamp,
            a.glucose_mg_dl,
            b.glucose_mg_dl,
            ABS(strftime('%s', b.timestamp) - strftime('%s', a.timestamp)) AS delta_secs
        FROM cgm_readings a
        JOIN cgm_readings b
            ON b.timestamp > a.timestamp
            AND ABS(strftime('%s', b.timestamp) - strftime('%s', a.timestamp)) < ?
        ORDER BY a.timestamp ASC
        LIMIT ?
    """
    async with get_async_connection(db_path) as conn:
        cursor = await conn.execute(sql, (window_secs, _DUP_QUERY_LIMIT))
        rows = await cursor.fetchall()

    return [
        DuplicateCandidate(
            ts1=row[0], ts2=row[1], val1=row[2], val2=row[3], delta_secs=int(row[4])
        )
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Metrics computation and comparison
# ---------------------------------------------------------------------------


def compute_metrics_from_records(records: list[dict]) -> dict[str, float | None]:
    """Compute 8 key CGM metrics from a list of records. Returns None for all if < 2 records."""
    none_result: dict[str, float | None] = {k: None for k in _METRIC_TOLERANCES}
    if len(records) < 2:
        return none_result

    readings = [r["glucose_mg_dl"] for r in records]
    mean_bg = statistics.mean(readings)
    return {
        "tir_pct": calculate_tir(readings),
        "tbr_pct": calculate_tbr(readings),
        "tar_pct": calculate_tar(readings),
        "cv_pct": calculate_cv(readings),
        "gmi_pct": calculate_gmi(mean_bg),
        "mage": calculate_mage(readings),
        "lbgi": calculate_lbgi(readings),
        "hbgi": calculate_hbgi(readings),
    }


def compare_metrics(
    ns_metrics: dict[str, float | None],
    local_metrics: dict[str, float | None],
) -> list[MetricDelta]:
    """Diff metrics from NS vs local. delta = ns_value - local_value."""
    results = []
    for metric_name, tolerance in _METRIC_TOLERANCES.items():
        ns_val = ns_metrics.get(metric_name)
        local_val = local_metrics.get(metric_name)
        if ns_val is not None and local_val is not None:
            delta: float | None = ns_val - local_val
            within = abs(delta) <= tolerance
        else:
            delta = None
            within = False
        results.append(MetricDelta(
            metric_name=metric_name,
            ns_value=ns_val,
            local_value=local_val,
            delta=delta,
            within_tolerance=within,
        ))
    return results


# ---------------------------------------------------------------------------
# Reconciliation orchestration
# ---------------------------------------------------------------------------


def _build_value_mismatches(matched: list[tuple[dict, dict]]) -> list[ValueMismatch]:
    """Extract matched pairs where glucose values differ by more than the threshold."""
    mismatches = []
    for ns_rec, local_rec in matched:
        delta = ns_rec["glucose_mg_dl"] - local_rec["glucose_mg_dl"]
        if abs(delta) > _MISMATCH_THRESHOLD_MG_DL:
            mismatches.append(ValueMismatch(
                timestamp=ns_rec["timestamp"],
                ns_value=ns_rec["glucose_mg_dl"],
                local_value=local_rec["glucose_mg_dl"],
                delta=delta,
            ))
    return mismatches


async def compute_reconciliation(
    ns_records: list[dict],
    local_records: list[dict],
    period_days: int,
    since_dt: datetime,
    until_dt: datetime,
    db_path: Path,
) -> CgmReconciliation:
    """Orchestrate full CGM comparison between NS and local DB data."""
    aligned = align_by_timestamp(ns_records, local_records)
    missing_in_local = [r["timestamp"] for r in aligned.unmatched_ns]
    extra_in_local = [r["timestamp"] for r in aligned.unmatched_local]
    mismatches = _build_value_mismatches(aligned.matched)

    dup_candidates = await find_local_near_duplicates(db_path)
    duplicates_truncated = len(dup_candidates) >= _DUP_QUERY_LIMIT

    total_ns = len(ns_records)
    coverage_pct = (len(aligned.matched) / total_ns * 100.0) if total_ns > 0 else 0.0

    return CgmReconciliation(
        period_days=period_days,
        since_iso=since_dt.strftime(_EPOCH_TO_UTC_FMT),
        until_iso=until_dt.strftime(_EPOCH_TO_UTC_FMT),
        total_ns=total_ns,
        total_local=len(local_records),
        matched_count=len(aligned.matched),
        missing_in_local=missing_in_local,
        extra_in_local=extra_in_local,
        value_mismatches=mismatches,
        coverage_pct=round(coverage_pct, 2),
        duplicate_candidates=dup_candidates,
        duplicates_truncated=duplicates_truncated,
    )
