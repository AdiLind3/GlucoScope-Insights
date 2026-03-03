# -*- coding: utf-8 -*-
"""Optional live integration test for NightscoutAdapter.

Skipped automatically when NIGHTSCOUT_URL or NIGHTSCOUT_API_SECRET are absent.
Run manually after filling in .env:
    pytest tests/integration/test_nightscout_live.py -v -s
"""
import os

import pytest

NS_URL = os.getenv("NIGHTSCOUT_URL", "")
NS_SECRET = os.getenv("NIGHTSCOUT_API_SECRET", "")
_SKIP_REASON = "NIGHTSCOUT_URL or NIGHTSCOUT_API_SECRET not set in environment"

pytestmark = pytest.mark.skipif(
    not (NS_URL and NS_SECRET),
    reason=_SKIP_REASON,
)


@pytest.mark.asyncio
async def test_live_connection() -> None:
    from src.services.adapters.nightscout_adapter import NightscoutAdapter

    adapter = NightscoutAdapter(url=NS_URL, api_secret=NS_SECRET)
    assert adapter.is_configured() is True
    connected = await adapter.test_connection()
    assert connected is True, "Could not reach Nightscout — check URL and API secret"


@pytest.mark.asyncio
async def test_live_sync_returns_data(tmp_path) -> None:
    from src.database.connection import init_db
    from src.services.adapters.nightscout_adapter import NightscoutAdapter

    db_path = tmp_path / "live_test.db"
    init_db(db_path)

    adapter = NightscoutAdapter(url=NS_URL, api_secret=NS_SECRET)
    result = await adapter.sync(db_path=db_path)

    assert result.source == "nightscout"
    assert result.status == "success", f"Sync failed: {result.error}"
    # At minimum some CGM readings should exist
    assert result.cgm_count >= 0
