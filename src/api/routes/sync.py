# -*- coding: utf-8 -*-
"""Sync status, manual trigger, and historical backfill endpoints."""
import logging
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config.constants import RATE_LIMIT_BACKFILL, RATE_LIMIT_SYNC
from src.database.connection import get_connection
from src.services.data_auditor import (
    get_problem_dates,
    mark_retry_attempted,
    read_audit_table,
    refresh_audit_table,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/sync", tags=["sync"])
limiter = Limiter(key_func=get_remote_address)

# A day with fewer CGM readings than this is considered partial (full day = 288 at 5-min intervals)
_CGM_PARTIAL_THRESHOLD = 200


def _find_daily_gaps(conn, scan_days: int) -> list[dict]:
    """Return dates with missing or partial CGM coverage within the last scan_days."""
    rows = conn.execute(
        "SELECT DATE(timestamp) as day, COUNT(*) as cnt FROM cgm_readings "
        "WHERE timestamp >= DATE('now', ?) GROUP BY day",
        (f"-{scan_days} days",),
    ).fetchall()
    day_counts = {row[0]: row[1] for row in rows}

    gaps = []
    current = date.today() - timedelta(days=scan_days)
    while current <= date.today():
        day_str = current.isoformat()
        count = day_counts.get(day_str, 0)
        if count < _CGM_PARTIAL_THRESHOLD:
            status = "missing" if count == 0 else "partial"
            gaps.append({"date": day_str, "cgm_readings": count, "status": status})
        current += timedelta(days=1)
    return gaps


@router.get("/status")
async def get_sync_status(request: Request) -> dict:
    """Return the last sync metadata for all known sources."""
    db_path = request.app.state.db_path
    try:
        with get_connection(db_path) as conn:
            rows = conn.execute(
                "SELECT source, last_sync_at, last_sync_status, rows_synced, error_message "
                "FROM sync_metadata"
            ).fetchall()
        return {
            row[0]: {
                "last_sync_at": row[1],
                "last_sync_status": row[2],
                "rows_synced": row[3],
                "error_message": row[4],
            }
            for row in rows
        }
    except Exception:
        logger.exception("Failed to read sync_metadata")
        raise HTTPException(status_code=500, detail="Failed to read sync status")


@router.get("/coverage")
async def get_data_coverage(request: Request, scan_days: int = 90) -> dict:
    """Return latest timestamps per data type and a day-by-day list of CGM gaps."""
    scan_days = max(1, min(90, scan_days))
    db_path = request.app.state.db_path
    now = datetime.now(timezone.utc)

    table_queries = {
        "cgm": "SELECT MAX(timestamp), COUNT(*) FROM cgm_readings",
        "bolus": "SELECT MAX(timestamp), COUNT(*) FROM bolus_events",
        "basal": "SELECT MAX(timestamp), COUNT(*) FROM basal_events",
    }
    coverage: dict[str, dict] = {}
    gaps: list[dict] = []
    try:
        with get_connection(db_path) as conn:
            for key, sql in table_queries.items():
                latest_str, count = conn.execute(sql).fetchone()
                gap_days: float | None = None
                if latest_str:
                    latest = datetime.fromisoformat(latest_str)
                    if latest.tzinfo is None:
                        latest = latest.replace(tzinfo=timezone.utc)
                    gap_days = round((now - latest).total_seconds() / 86400, 1)
                coverage[key] = {"latest_at": latest_str, "gap_days": gap_days, "total_rows": count}
            gaps = _find_daily_gaps(conn, scan_days)
    except Exception:
        logger.exception("Failed to query data coverage")
        raise HTTPException(status_code=500, detail="Failed to read data coverage")

    earliest_gap = gaps[0]["date"] if gaps else None
    backfill_days = (date.today() - date.fromisoformat(earliest_gap)).days + 1 if earliest_gap else 0
    logger.info("Coverage: %d gap dates over last %d days", len(gaps), scan_days)
    return {
        "checked_at": now.isoformat(),
        "coverage": coverage,
        "gaps": gaps,
        "earliest_gap": earliest_gap,
        "recommended_backfill_days": min(90, backfill_days),
    }


async def _invalidate_cache(request: Request) -> None:
    redis = getattr(request.app.state, "redis", None)
    if redis is None:
        return
    await redis.invalidate_pattern("live:*")
    await redis.invalidate_pattern("metrics:*")
    await redis.invalidate_pattern("history:*:iob_curve")
    await redis.invalidate_pattern("history:*:day_detail")
    logger.info("Cache invalidated after sync")


@router.post("/nightscout")
@limiter.limit(RATE_LIMIT_SYNC)
async def trigger_nightscout_sync(request: Request) -> dict:
    """Manually trigger a Nightscout data sync."""
    adapter = getattr(request.app.state, "nightscout_adapter", None)
    if adapter is None:
        return {"status": "error", "error": "Nightscout adapter not configured"}
    db_path = request.app.state.db_path
    result = await adapter.sync(db_path=db_path)
    await _invalidate_cache(request)
    return asdict(result)


@router.post("/tandem")
@limiter.limit(RATE_LIMIT_SYNC)
async def trigger_tandem_sync(request: Request) -> dict:
    """Manually trigger a Tandem pump data sync."""
    adapter = getattr(request.app.state, "tandem_adapter", None)
    if adapter is None:
        return {"status": "error", "error": "Tandem adapter not configured"}
    db_path = request.app.state.db_path
    result = await adapter.sync(db_path=db_path)
    await _invalidate_cache(request)
    return asdict(result)


@router.get("/audit")
async def get_audit(request: Request, days: int = 30) -> dict:
    """Return the daily data audit table — per-day counts and gap status."""
    days = max(1, min(90, days))
    db_path = request.app.state.db_path
    rows = read_audit_table(db_path, days=days)
    problem_count = sum(1 for r in rows if r["has_problem"])
    return {"days": days, "total_rows": len(rows), "problem_count": problem_count, "audit": rows}


async def _retry_problem_days(request: Request, problem_days: list[dict]) -> tuple[list[str], int]:
    """Trigger sync for each problem day and mark the retry. Returns (retried dates, failed count)."""
    db_path = request.app.state.db_path
    tandem = getattr(request.app.state, "tandem_adapter", None)
    ns = getattr(request.app.state, "nightscout_adapter", None)
    retried: list[str] = []
    failed = 0

    for item in problem_days:
        target_date = item["date"]
        since = datetime.fromisoformat(target_date).replace(tzinfo=timezone.utc)
        mark_retry_attempted(db_path, target_date)
        try:
            if tandem:
                await tandem.sync(db_path=db_path, since=since)
            if ns:
                await ns.sync(db_path=db_path, since=since)
            retried.append(target_date)
            logger.info("Retry sync triggered for %s", target_date)
        except Exception:
            logger.exception("Retry sync failed for %s", target_date)
            failed += 1

    return retried, failed


@router.post("/audit/refresh")
@limiter.limit(RATE_LIMIT_BACKFILL)
async def trigger_audit_refresh(request: Request, days: int = 30) -> dict:
    """Recompute per-day audit, then auto-retry any problem days (up to 3 attempts)."""
    days = max(1, min(90, days))
    db_path = request.app.state.db_path

    problem_dates = refresh_audit_table(db_path, scan_days=days)
    problem_days = get_problem_dates(db_path)
    retried, retry_failures = await _retry_problem_days(request, problem_days)

    if retried:
        refresh_audit_table(db_path, scan_days=days)
        await _invalidate_cache(request)

    logger.info(
        "Audit refresh done — problems: %d, retried: %d, failed: %d",
        len(problem_dates),
        len(retried),
        retry_failures,
    )
    return {
        "status": "ok",
        "scan_days": days,
        "problem_dates": problem_dates,
        "retried_dates": retried,
        "retry_failures": retry_failures,
    }


@router.post("/backfill")
@limiter.limit(RATE_LIMIT_BACKFILL)
async def trigger_backfill(request: Request, days: int = 7) -> dict:
    """Sync historical data for the last N days (1-90) from all configured adapters."""
    if days < 1 or days > 90:
        return {"status": "error", "error": "days must be between 1 and 90"}

    since = datetime.now(timezone.utc) - timedelta(days=days)
    db_path = request.app.state.db_path
    results: dict[str, dict] = {}

    tandem = getattr(request.app.state, "tandem_adapter", None)
    if tandem:
        result = await tandem.sync(db_path=db_path, since=since)
        results["tandem"] = asdict(result)

    ns = getattr(request.app.state, "nightscout_adapter", None)
    if ns:
        result = await ns.sync(db_path=db_path, since=since)
        results["nightscout"] = asdict(result)

    if not results:
        return {"status": "error", "error": "No adapters configured"}

    await _invalidate_cache(request)
    logger.info("Backfill complete — days=%d, adapters=%s", days, list(results))
    return {"status": "ok", "days": days, "since": since.isoformat(), "results": results}
