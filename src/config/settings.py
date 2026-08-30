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

    # Sync scheduler intervals (seconds converted to minutes for APScheduler)
    nightscout_sync_interval_minutes: int = 5
    tandem_sync_interval_minutes: int = 60
    stale_data_threshold_minutes: int = 15

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Application server
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # Database
    db_path: str = "glucovision.db"

    # Logging
    log_level: str = "INFO"

    # ML models
    # Path to a locally fine-tuned Gluformer checkpoint directory.
    # If set and the path exists, the app loads that checkpoint instead of HuggingFace.
    gluformer_local_path: str | None = None

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.7-flash"
    usda_api_key: str | None = None
    meal_estimation_tier: str = "auto"  # "auto" | "tier1" | "tier2"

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
