# -*- coding: utf-8 -*-
"""FastAPI application — entry point for the GlucoVision backend.

Lifespan: initialises Redis and SyncScheduler on startup, tears them down on shutdown.
Middleware: CORS, request logging, slowapi rate limiting.
"""
import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import AsyncGenerator

import aiosqlite

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette.middleware.base import BaseHTTPMiddleware

from src.api.routes.glucose import router as glucose_router
from src.api.routes.live import router as live_router
from src.api.routes.metrics import router as metrics_router
from src.api.routes.predictions import router as predictions_router
from src.api.routes.reconcile import router as reconcile_router
from src.api.routes.sync import router as sync_router
from src.cache.redis_client import RedisClient, get_redis_client
from src.config.constants import PREDICTION_MIN_READINGS
from src.config.settings import get_sync_settings
from src.database.connection import get_connection, init_db
from src.services.glucose_predictor import EnsemblePredictor
from src.services.adapters.nightscout_adapter import NightscoutAdapter
from src.services.adapters.tandem_adapter import TandemAdapter
from src.services.sync_scheduler import SyncScheduler

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Health helpers (thin wrappers kept separate for easy mocking in tests)
# ---------------------------------------------------------------------------


def _check_db(db_path: Path) -> bool:
    try:
        with get_connection(db_path) as conn:
            conn.execute("SELECT 1 FROM sync_metadata LIMIT 1")
        return True
    except Exception as exc:
        logger.warning("DB health check failed: %s", exc)
        return False


async def _check_redis(client: RedisClient) -> bool:
    return await client.ping()


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    settings = get_sync_settings()
    db_path = Path(settings.db_path)
    init_db(db_path)
    app.state.db_path = db_path

    redis_client = RedisClient(settings.redis_url)
    await redis_client.connect()
    app.state.redis = redis_client

    ns_adapter: NightscoutAdapter | None = None
    if settings.nightscout_url and settings.nightscout_api_secret:
        ns_adapter = NightscoutAdapter(
            url=settings.nightscout_url,
            api_secret=settings.nightscout_api_secret,
        )
    app.state.nightscout_adapter = ns_adapter

    tandem_adapter: TandemAdapter | None = None
    if settings.tandem_email and settings.tandem_password:
        tandem_adapter = TandemAdapter(
            email=settings.tandem_email,
            password=settings.tandem_password,
            timezone=settings.tandem_timezone,
            region=settings.tandem_region,
        )
    app.state.tandem_adapter = tandem_adapter

    scheduler = SyncScheduler(
        db_path=db_path,
        nightscout_adapter=ns_adapter,
        tandem_adapter=tandem_adapter,
        stale_threshold_minutes=settings.stale_data_threshold_minutes,
    )
    await scheduler.start()
    app.state.scheduler = scheduler

    predictor = EnsemblePredictor()
    try:
        async with aiosqlite.connect(db_path) as pred_conn:
            async with pred_conn.execute(
                "SELECT timestamp, glucose_mg_dl FROM cgm_readings ORDER BY timestamp"
            ) as cur:
                rows = await cur.fetchall()
        readings = [(datetime.fromisoformat(r[0]), float(r[1])) for r in rows]
        if len(readings) >= PREDICTION_MIN_READINGS:
            await asyncio.to_thread(predictor.train, readings)
            logger.info("Predictor trained on %d CGM readings", len(readings))
        else:
            logger.warning(
                "Insufficient readings for training (%d < %d)", len(readings), PREDICTION_MIN_READINGS
            )
    except Exception as exc:
        logger.error("Predictor training failed: %s", exc)
    app.state.predictor = predictor

    logger.info("GlucoVision startup complete — db=%s, redis=%s", db_path, settings.redis_url)
    yield

    await scheduler.stop()
    await redis_client.disconnect()
    logger.info("GlucoVision shutdown complete")


# ---------------------------------------------------------------------------
# Request logging middleware
# ---------------------------------------------------------------------------


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "%s %s -> %d (%.1f ms)",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response


# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="GlucoVision",
    description="T1D management platform",
    version="2.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestLoggingMiddleware)

app.include_router(sync_router)
app.include_router(glucose_router)
app.include_router(metrics_router)
app.include_router(live_router)
app.include_router(reconcile_router)
app.include_router(predictions_router, prefix="/api/v1/predictions", tags=["predictions"])


# ---------------------------------------------------------------------------
# /health
# ---------------------------------------------------------------------------


@app.get("/health", tags=["health"])
async def health_check(request: Request) -> dict:
    """Liveness check — never raises, always returns 200."""
    db_path: Path = getattr(request.app.state, "db_path", Path("glucovision.db"))
    redis_client: RedisClient = getattr(request.app.state, "redis", None)

    db_ok = _check_db(db_path)
    redis_ok = await _check_redis(redis_client) if redis_client else False

    ns_adapter = getattr(request.app.state, "nightscout_adapter", None)
    tandem_adapter = getattr(request.app.state, "tandem_adapter", None)

    return {
        "status": "ok" if db_ok and redis_ok else "degraded",
        "database": db_ok,
        "redis": redis_ok,
        "adapters": {
            "nightscout": {"configured": ns_adapter is not None},
            "tandem": {"configured": tandem_adapter is not None},
        },
    }
