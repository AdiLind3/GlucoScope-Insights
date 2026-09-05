#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GlucoVision MCP server.

Exposes the local GlucoVision backend (glucose, IOB/COB, metrics, patterns,
predictions, meals — all synced from Nightscout/Tandem) as MCP tools, so a
Claude session can answer free-form questions about your glucose data.

Requires the GlucoVision backend to be running:
    uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000

Run this server (stdio transport):
    python -m mcp_server.server
"""
import json
import logging
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field

from mcp_server.client import GlucoVisionApiError, api_request

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

mcp = FastMCP("glucovision_mcp")

_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"


class GlucoseHistoryInput(BaseModel):
    """Input for fetching a window of recent CGM readings."""

    model_config = ConfigDict(extra="forbid")

    hours: int = Field(
        default=3,
        description="Size of the lookback window in hours (e.g. 3, 6, 12, 24, 168 for a week)",
        ge=1,
        le=2160,
    )


class DailyStatsInput(BaseModel):
    """Input for a single day's glucose summary."""

    model_config = ConfigDict(extra="forbid")

    date: str | None = Field(
        default=None,
        description="Day to summarize as YYYY-MM-DD (e.g. '2026-09-01'). Omit for today (UTC).",
        pattern=_DATE_PATTERN,
    )


class DayDetailInput(BaseModel):
    """Input for a full day's CGM, bolus, and basal timeline."""

    model_config = ConfigDict(extra="forbid")

    date: str = Field(..., description="Day to inspect as YYYY-MM-DD (e.g. '2026-09-01')", pattern=_DATE_PATTERN)


class MetricsSummaryInput(BaseModel):
    """Input for the clinical metrics summary (GMI, TIR, GRI, CV, MAGE, ...)."""

    model_config = ConfigDict(extra="forbid")

    days: Literal[7, 14, 30, 90] = Field(
        default=14, description="Lookback window in days — must be 7, 14, 30, or 90"
    )


class AgpInput(BaseModel):
    """Input for the Ambulatory Glucose Profile (percentile bands by time of day)."""

    model_config = ConfigDict(extra="forbid")

    days: int = Field(default=14, description="Lookback window in days", ge=1, le=90)


class PatternsInput(BaseModel):
    """Input for automated pattern detection (dawn phenomenon, nocturnal hypo, unannounced meals)."""

    model_config = ConfigDict(extra="forbid")

    days: int = Field(default=30, description="Lookback window in days", ge=1, le=90)


class PredictionAccuracyInput(BaseModel):
    """Input for historical prediction accuracy (RMSE, MAE, MARD, Clarke zones)."""

    model_config = ConfigDict(extra="forbid")

    hours: int = Field(default=168, description="Lookback window in hours (default 7 days)", ge=1, le=720)


def _as_json(data: object) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False, default=str)


@mcp.tool(
    name="glucovision_get_current_glucose",
    annotations=ToolAnnotations(
        title="Get Current Glucose",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_current_glucose() -> str:
    """Get the latest CGM reading, its age, trend arrow, and rate of change.

    Returns JSON: {timestamp, glucose_mg_dl, trend ("rising"|"falling"|"stable"),
    roc_mg_dl_per_min, age_min}. Use this for "what's my sugar right now" questions.
    Returns an "Error: ..." string if the backend has no data or is unreachable.
    """
    try:
        return _as_json(await api_request("GET", "/api/v1/glucose/current"))
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_get_glucose_history",
    annotations=ToolAnnotations(
        title="Get Glucose History",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_glucose_history(params: GlucoseHistoryInput) -> str:
    """Get raw CGM readings (5-minute intervals) over a recent time window.

    Returns JSON: a list of {timestamp, glucose_mg_dl}, oldest first. Use this
    to plot a trace or eyeball a trend over the last few hours or days.
    Returns an "Error: ..." string on failure.
    """
    try:
        data = await api_request("GET", "/api/v1/glucose/history", params={"hours": params.hours})
        return _as_json(data)
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_get_daily_stats",
    annotations=ToolAnnotations(
        title="Get Daily Glucose Stats",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_daily_stats(params: DailyStatsInput) -> str:
    """Get mean/min/max glucose and reading count for a single calendar day.

    Returns JSON: {date, reading_count, mean_glucose, min_glucose, max_glucose}.
    Returns an "Error: ..." string on failure.
    """
    try:
        data = await api_request(
            "GET", "/api/v1/glucose/daily-stats", params={"date": params.date} if params.date else None
        )
        return _as_json(data)
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_get_day_detail",
    annotations=ToolAnnotations(
        title="Get Full Day Timeline",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_day_detail(params: DayDetailInput) -> str:
    """Get the full timeline for one day: CGM readings, bolus/carb events, and basal rates.

    Returns JSON: {date, cgm_readings: [...], bolus_events: [...], basal_events: [...]}.
    Use this to explain what happened around a specific spike or low.
    Returns an "Error: ..." string if that day has no data.
    """
    try:
        data = await api_request("GET", f"/api/v1/glucose/day/{params.date}")
        return _as_json(data)
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_get_live_status",
    annotations=ToolAnnotations(
        title="Get Live Status (BG + IOB + COB + Basal)",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_live_status() -> str:
    """Get the full live dashboard snapshot: glucose, trend, insulin/carbs on board, basal rate.

    Returns JSON: {glucose_mg_dl, trend, roc_mg_dl_per_min, iob_units, cob_grams,
    basal_rate_u_hr, is_temp_basal}. Use this for "how much insulin/carbs do I have
    on board right now" style questions. Returns an "Error: ..." string on failure.
    """
    try:
        return _as_json(await api_request("GET", "/api/v1/live/status"))
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_get_metrics_summary",
    annotations=ToolAnnotations(
        title="Get Clinical Metrics Summary",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_metrics_summary(params: MetricsSummaryInput) -> str:
    """Get the standard clinical glucose metrics over a lookback window.

    Returns JSON with GMI, eA1C, TIR/TBR/TAR percentages, CV, GRI, MAGE, MODD,
    LBGI/HBGI, ADRR, CONGA at 1/2/4h, plus mean/median/std glucose and sensor
    usage — everything needed to answer "how has my control been this month".
    Returns an "Error: ..." string on failure.
    """
    try:
        data = await api_request("GET", "/api/v1/metrics/summary", params={"days": params.days})
        return _as_json(data)
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_get_agp",
    annotations=ToolAnnotations(
        title="Get Ambulatory Glucose Profile",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_agp(params: AgpInput) -> str:
    """Get the Ambulatory Glucose Profile — glucose percentile bands (p10/p25/p75/p90) by time of day.

    Returns JSON: a list of time-of-day slots with percentile glucose values,
    useful for spotting recurring patterns (e.g. "am I usually high after lunch").
    Returns an "Error: ..." string on failure.
    """
    try:
        data = await api_request("GET", "/api/v1/metrics/agp", params={"days": params.days})
        return _as_json(data)
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_get_patterns",
    annotations=ToolAnnotations(
        title="Get Detected Glucose Patterns",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_patterns(params: PatternsInput) -> str:
    """Get automatically detected glucose patterns over a lookback window.

    Returns JSON: {dawn_phenomenon, nocturnal_hypo, unannounced_meals} — each
    describing whether the pattern was detected and its supporting stats.
    Returns an "Error: ..." string on failure.
    """
    try:
        data = await api_request("GET", "/api/v1/metrics/patterns", params={"days": params.days})
        return _as_json(data)
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_get_prediction",
    annotations=ToolAnnotations(
        title="Get Next-Hour Glucose Prediction",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_prediction() -> str:
    """Get the ML ensemble's glucose forecast for the next 60 minutes.

    Returns JSON: {predicted_at, p15_mg_dl, p30_mg_dl, p60_mg_dl, p180_mg_dl,
    lower_band_mg_dl, upper_band_mg_dl, steps_5min: [...]}. Use this for
    "where is my sugar heading" questions. Returns an "Error: ..." string if
    the model has not trained yet or the backend is unreachable.
    """
    try:
        return _as_json(await api_request("GET", "/api/v1/predictions/next-hour"))
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_get_prediction_accuracy",
    annotations=ToolAnnotations(
        title="Get Prediction Accuracy",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_prediction_accuracy(params: PredictionAccuracyInput) -> str:
    """Get historical accuracy of the glucose prediction models (RMSE, MAE, MARD, Clarke zones).

    Returns JSON with an "overall" breakdown per model and a "by_version"
    breakdown comparing base vs. fine-tuned model versions.
    Returns an "Error: ..." string on failure.
    """
    try:
        data = await api_request("GET", "/api/v1/predictions/accuracy", params={"hours": params.hours})
        return _as_json(data)
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_get_recent_meals",
    annotations=ToolAnnotations(
        title="Get Recent Meal Logs",
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_get_recent_meals() -> str:
    """Get logged meals from the last 7 days.

    Returns JSON: a list of {id, logged_at, total_carbs_g, source, confidence,
    foods: [...], notes}, most recent first. Use this to correlate glucose
    excursions with what was eaten. Returns an "Error: ..." string on failure.
    """
    try:
        return _as_json(await api_request("GET", "/api/v1/meals/"))
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


@mcp.tool(
    name="glucovision_sync_nightscout",
    annotations=ToolAnnotations(
        title="Trigger Nightscout Sync",
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=True,
    ),
)
async def glucovision_sync_nightscout() -> str:
    """Trigger an immediate pull of new readings from the configured Nightscout instance.

    Call this before answering a question if the user says the data looks stale
    — normal background sync runs every 5 minutes, so this is only needed to
    force a refresh sooner. Returns JSON: {status, cgm_count, bolus_count, ...}
    or {status: "error", error: "..."} if Nightscout is not configured.
    """
    try:
        return _as_json(await api_request("POST", "/api/v1/sync/nightscout"))
    except GlucoVisionApiError as exc:
        return f"Error: {exc}"


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
