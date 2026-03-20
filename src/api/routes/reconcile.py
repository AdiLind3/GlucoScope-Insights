# -*- coding: utf-8 -*-
"""Reconciliation endpoints — compare local CGM data against Nightscout (ground truth)."""
import asyncio
import json
import logging
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config.constants import TTL_HISTORY
from src.config.settings import get_sync_settings
from src.services.nightscout_reconciler import (
    compute_metrics_from_records,
    compute_reconciliation,
    compare_metrics,
    fetch_local_cgm,
    fetch_ns_cgm,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/reconcile", tags=["reconcile"])
limiter = Limiter(key_func=get_remote_address)

_RATE_LIMIT_RECONCILE = "5/minute"
_VALID_DAYS = {7, 14, 30, 90}


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _require_ns(request: Request) -> None:
    if getattr(request.app.state, "nightscout_adapter", None) is None:
        raise HTTPException(status_code=503, detail="Nightscout not configured")


def _validate_days(days: int) -> None:
    if days not in _VALID_DAYS:
        raise HTTPException(
            status_code=422,
            detail=f"days must be one of {sorted(_VALID_DAYS)}, got {days}",
        )


def _date_window(days: int) -> tuple[datetime, datetime]:
    until = datetime.now(timezone.utc)
    since = until - timedelta(days=days)
    return since, until


async def _fetch_both(
    url: str,
    api_secret: str,
    db_path: Path,
    since: datetime,
    until: datetime,
) -> tuple[list[dict], list[dict]]:
    return await asyncio.gather(
        fetch_ns_cgm(url, api_secret, since, until),
        fetch_local_cgm(db_path, since, until),
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/cgm")
@limiter.limit(_RATE_LIMIT_RECONCILE)
async def reconcile_cgm(request: Request, days: int = 7) -> dict:
    """Compare CGM records between Nightscout (ground truth) and local DB."""
    _validate_days(days)
    _require_ns(request)

    cache_key = f"reconcile:{days}d:cgm"
    redis = request.app.state.redis
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    settings = get_sync_settings()
    db_path: Path = request.app.state.db_path
    since, until = _date_window(days)

    try:
        ns_records, local_records = await _fetch_both(
            settings.nightscout_url, settings.nightscout_api_secret, db_path, since, until
        )
    except (PermissionError, RuntimeError) as exc:
        logger.error("Reconcile CGM fetch failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    reconciliation = await compute_reconciliation(
        ns_records, local_records, days, since, until, db_path
    )
    result = asdict(reconciliation)
    await redis.set(cache_key, json.dumps(result), ex=TTL_HISTORY)
    return result


@router.get("/metrics")
@limiter.limit(_RATE_LIMIT_RECONCILE)
async def reconcile_metrics(request: Request, days: int = 30) -> dict:
    """Compare computed CGM metrics between Nightscout and local DB."""
    _validate_days(days)
    _require_ns(request)

    cache_key = f"reconcile:{days}d:metrics"
    redis = request.app.state.redis
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    settings = get_sync_settings()
    db_path: Path = request.app.state.db_path
    since, until = _date_window(days)

    try:
        ns_records, local_records = await _fetch_both(
            settings.nightscout_url, settings.nightscout_api_secret, db_path, since, until
        )
    except (PermissionError, RuntimeError) as exc:
        logger.error("Reconcile metrics fetch failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    ns_metrics = compute_metrics_from_records(ns_records)
    local_metrics = compute_metrics_from_records(local_records)
    deltas = compare_metrics(ns_metrics, local_metrics)

    result = {
        "period_days": days,
        "ns_record_count": len(ns_records),
        "local_record_count": len(local_records),
        "deltas": [asdict(d) for d in deltas],
    }
    await redis.set(cache_key, json.dumps(result), ex=TTL_HISTORY)
    return result


@router.get("/report")
@limiter.limit(_RATE_LIMIT_RECONCILE)
async def reconcile_report(request: Request, days: int = 7) -> dict:
    """Combined CGM record comparison + metrics diff in a single call."""
    _validate_days(days)
    _require_ns(request)

    cache_key = f"reconcile:{days}d:report"
    redis = request.app.state.redis
    cached = await redis.get(cache_key)
    if cached:
        return json.loads(cached)

    settings = get_sync_settings()
    db_path: Path = request.app.state.db_path
    since, until = _date_window(days)

    try:
        ns_records, local_records = await _fetch_both(
            settings.nightscout_url, settings.nightscout_api_secret, db_path, since, until
        )
    except (PermissionError, RuntimeError) as exc:
        logger.error("Reconcile report fetch failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    reconciliation = await compute_reconciliation(
        ns_records, local_records, days, since, until, db_path
    )
    ns_metrics = compute_metrics_from_records(ns_records)
    local_metrics = compute_metrics_from_records(local_records)
    deltas = compare_metrics(ns_metrics, local_metrics)

    result = {
        "cgm": asdict(reconciliation),
        "metrics": {
            "period_days": days,
            "ns_record_count": len(ns_records),
            "local_record_count": len(local_records),
            "deltas": [asdict(d) for d in deltas],
        },
    }
    await redis.set(cache_key, json.dumps(result), ex=TTL_HISTORY)
    return result
