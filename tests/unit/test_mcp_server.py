# -*- coding: utf-8 -*-
"""TDD tests for the GlucoVision MCP server's tool registration and input validation."""
import pytest

from mcp_server import server as mcp_server_module

EXPECTED_TOOL_NAMES = {
    "glucovision_get_current_glucose",
    "glucovision_get_glucose_history",
    "glucovision_get_daily_stats",
    "glucovision_get_day_detail",
    "glucovision_get_live_status",
    "glucovision_get_metrics_summary",
    "glucovision_get_agp",
    "glucovision_get_patterns",
    "glucovision_get_prediction",
    "glucovision_get_prediction_accuracy",
    "glucovision_get_recent_meals",
    "glucovision_sync_nightscout",
}


class TestToolRegistration:
    async def test_registers_every_expected_tool(self) -> None:
        tools = await mcp_server_module.mcp.list_tools()
        assert {t.name for t in tools} == EXPECTED_TOOL_NAMES

    async def test_sync_nightscout_is_marked_not_read_only(self) -> None:
        tools = await mcp_server_module.mcp.list_tools()
        sync_tool = next(t for t in tools if t.name == "glucovision_sync_nightscout")
        assert sync_tool.annotations.readOnlyHint is False

    async def test_get_current_glucose_is_marked_read_only(self) -> None:
        tools = await mcp_server_module.mcp.list_tools()
        current_tool = next(t for t in tools if t.name == "glucovision_get_current_glucose")
        assert current_tool.annotations.readOnlyHint is True


class TestMetricsSummaryInputValidation:
    async def test_rejects_a_days_value_outside_the_allowed_set(self) -> None:
        from mcp.server.fastmcp.exceptions import ToolError

        with pytest.raises(ToolError):
            await mcp_server_module.mcp.call_tool(
                "glucovision_get_metrics_summary", {"params": {"days": 13}}
            )

    async def test_accepts_a_valid_days_value(self, monkeypatch: pytest.MonkeyPatch) -> None:
        async def fake_api_request(method: str, path: str, params=None) -> dict:
            return {"period_days": params["days"]}

        monkeypatch.setattr(mcp_server_module, "api_request", fake_api_request)

        content, _ = await mcp_server_module.mcp.call_tool(
            "glucovision_get_metrics_summary", {"params": {"days": 30}}
        )

        assert "30" in content[0].text


class TestGlucoseHistoryInputValidation:
    async def test_rejects_an_hours_value_above_the_maximum(self) -> None:
        from mcp.server.fastmcp.exceptions import ToolError

        with pytest.raises(ToolError):
            await mcp_server_module.mcp.call_tool(
                "glucovision_get_glucose_history", {"params": {"hours": 99999}}
            )
