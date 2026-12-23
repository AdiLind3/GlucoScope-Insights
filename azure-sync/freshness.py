# -*- coding: utf-8 -*-
"""Checks that pump data keeps arriving in Nightscout.

An Azure alert fires when PUMP_DATA_FRESH stops being logged, so it also covers a dead
function app or an unreachable Nightscout, not only stale data.
"""
import hashlib
import logging
import os
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

MAX_AGE = timedelta(days=3)
SEARCH_WINDOW = timedelta(days=60)
REQUEST_TIMEOUT_SECONDS = 30


def latest_event_time(treatments: list[dict]) -> datetime | None:
    times = [datetime.fromisoformat(t["created_at"].replace("Z", "+00:00")) for t in treatments]
    return max(times, default=None)


def is_fresh(latest: datetime | None, now: datetime) -> bool:
    return latest is not None and now - latest <= MAX_AGE


def fetch_latest_pump_treatment(now: datetime) -> list[dict]:
    import requests

    response = requests.get(
        os.environ["NS_URL"].rstrip("/") + "/api/v1/treatments.json",
        params={
            "find[enteredBy]": "Pump (tconnectsync)",
            "find[eventType]": "Temp Basal",
            "find[created_at][$gte]": (now - SEARCH_WINDOW).isoformat(),
            "count": 1,
        },
        headers={"api-secret": hashlib.sha1(os.environ["NS_SECRET"].encode()).hexdigest()},
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    return response.json()


def report_freshness(now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    latest = latest_event_time(fetch_latest_pump_treatment(now))
    if is_fresh(latest, now):
        logger.info("PUMP_DATA_FRESH: latest pump event at %s", latest)
    else:
        logger.error("PUMP_DATA_STALE: latest pump event at %s", latest)
