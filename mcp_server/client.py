# -*- coding: utf-8 -*-
"""Shared HTTP client for calling the local GlucoVision REST API (src/api/main.py).

The MCP server does not talk to Nightscout or SQLite directly — it reuses the
backend's already-computed metrics, IOB/COB, patterns and predictions so the
two clients (this MCP server and the React frontend) never drift apart.
"""
import logging
from typing import Any

import httpx

from mcp_server.settings import get_mcp_settings

logger = logging.getLogger(__name__)


class GlucoVisionApiError(Exception):
    """Raised when the GlucoVision backend cannot fulfil a request."""


async def api_request(
    method: str,
    path: str,
    params: dict[str, Any] | None = None,
) -> Any:
    """Call the GlucoVision backend and return the decoded JSON body.

    Raises GlucoVisionApiError with an actionable message on any failure —
    connection refused (backend not running), timeout, or a non-2xx status.
    """
    settings = get_mcp_settings()
    url = f"{settings.glucovision_api_url}{path}"
    try:
        async with httpx.AsyncClient(timeout=settings.glucovision_api_timeout_seconds) as client:
            response = await client.request(method, url, params=params)
    except httpx.ConnectError as exc:
        raise GlucoVisionApiError(
            f"Could not reach the GlucoVision backend at {settings.glucovision_api_url}. "
            "Is it running? Start it with: "
            "uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000"
        ) from exc
    except httpx.TimeoutException as exc:
        raise GlucoVisionApiError(
            f"Request to {path} timed out after {settings.glucovision_api_timeout_seconds}s."
        ) from exc

    if response.status_code == 404:
        raise GlucoVisionApiError(f"No data found for {path} — {_extract_detail(response)}")
    if response.status_code == 422:
        raise GlucoVisionApiError(f"Invalid parameters for {path} — {_extract_detail(response)}")
    if response.status_code == 429:
        raise GlucoVisionApiError("Rate limit exceeded on the GlucoVision backend. Wait a moment and retry.")
    if response.status_code == 503:
        raise GlucoVisionApiError(f"GlucoVision backend not ready — {_extract_detail(response)}")
    if response.status_code >= 400:
        raise GlucoVisionApiError(
            f"GlucoVision backend returned HTTP {response.status_code} for {path} — {_extract_detail(response)}"
        )

    return response.json()


def _extract_detail(response: httpx.Response) -> str:
    try:
        return str(response.json().get("detail", response.text))
    except Exception:
        return response.text
