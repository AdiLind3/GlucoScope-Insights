# -*- coding: utf-8 -*-
"""Application settings loaded from environment variables / .env file."""
import logging

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class SyncSettings(BaseSettings):
    """Credentials and config for each data source adapter."""

    nightscout_url: str = ""
    nightscout_api_secret: str = ""

    tandem_email: str = ""
    tandem_password: str = ""
    tandem_timezone: str = "UTC"
    tandem_region: str = "US"  # "US" or "EU" (Israel/Europe uses EU)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    def log_configured_sources(self) -> None:
        ns_ok = bool(self.nightscout_url and self.nightscout_api_secret)
        tandem_ok = bool(self.tandem_email and self.tandem_password)
        logger.info(
            "Data sources configured — nightscout: %s, tandem: %s",
            ns_ok,
            tandem_ok,
        )


_settings: SyncSettings | None = None


def get_sync_settings() -> SyncSettings:
    global _settings
    if _settings is None:
        _settings = SyncSettings()
    return _settings
