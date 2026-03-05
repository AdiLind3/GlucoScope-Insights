# -*- coding: utf-8 -*-
"""Sync status and manual trigger endpoints."""
import logging
from dataclasses import asdict

from fastapi import APIRouter, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from src.config.constants import RATE_LIMIT_SYNC
from src.database.connection import get_connection

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/sync", tags=["sync"])
limiter = Limiter(key_func=get_remote_address)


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
    except Exception as exc:
        logger.exception("Failed to read sync_metadata")
        return {"error": str(exc)}


@router.post("/nightscout")
@limiter.limit(RATE_LIMIT_SYNC)
async def trigger_nightscout_sync(request: Request) -> dict:
    """Manually trigger a Nightscout data sync."""
    adapter = getattr(request.app.state, "nightscout_adapter", None)
    if adapter is None:
        return {"status": "error", "error": "Nightscout adapter not configured"}
    db_path = request.app.state.db_path
    result = await adapter.sync(db_path=db_path)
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
    return asdict(result)
