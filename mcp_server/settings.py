# -*- coding: utf-8 -*-
"""Configuration for the GlucoVision MCP server, loaded from environment / .env."""
import logging

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class McpSettings(BaseSettings):
    """Points the MCP server at a running GlucoVision backend instance."""

    glucovision_api_url: str = "http://localhost:8000"
    glucovision_api_timeout_seconds: float = 15.0

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


_settings: McpSettings | None = None


def get_mcp_settings() -> McpSettings:
    global _settings
    if _settings is None:
        _settings = McpSettings()
    return _settings
