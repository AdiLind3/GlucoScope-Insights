import logging
import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv
from tqdm import tqdm

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-8s %(message)s")
logger = logging.getLogger(__name__)

# Load .env from project root
load_dotenv(Path(__file__).parent / ".env")

# CGM and CGM_ALERTS are excluded — that data already exists from CSV import.
# Explicitly listing features prevents accidental CGM upload if tconnectsync defaults change.
SYNC_FEATURES = ["BASAL", "BOLUS", "PUMP_EVENTS", "PROFILES"]

# tconnectsync uses different env var names than our .env convention — map them here
_ENV_MAP = {
    "TCONNECT_EMAIL": os.getenv("TANDEM_EMAIL", ""),
    "TCONNECT_PASSWORD": os.getenv("TANDEM_PASSWORD", ""),
    "NS_URL": os.getenv("NIGHTSCOUT_URL", ""),
    "NS_SECRET": os.getenv("NIGHTSCOUT_API_SECRET", ""),
    "TCONNECT_REGION": os.getenv("TANDEM_REGION", "US"),
}


def _build_env() -> dict[str, str]:
    env = os.environ.copy()
    env.update(_ENV_MAP)
    return env


def _validate_config() -> bool:
    missing = [k for k, v in _ENV_MAP.items() if not v]
    if missing:
        logger.error("Missing required config: %s — check your .env file", missing)
        return False
    return True


def run_backfill() -> None:
    if not _validate_config():
        return

    today = datetime.now()
    env = _build_env()

    chunks = list(range(0, 91, 7))
    for i in tqdm(chunks, desc="Backfill", unit="chunk"):
        start_date = (today - timedelta(days=i + 7)).strftime("%Y-%m-%d")
        end_date = (today - timedelta(days=i)).strftime("%Y-%m-%d")

        tqdm.write(f"Syncing {start_date} to {end_date}")

        try:
            subprocess.run(
                [
                    "tconnectsync",
                    "--start-date", start_date,
                    "--end-date", end_date,
                    "--features", *SYNC_FEATURES,
                ],
                check=True,
                env=env,
            )
        except subprocess.CalledProcessError as e:
            tqdm.write(f"ERROR: chunk {start_date} to {end_date} failed: {e}")


if __name__ == "__main__":
    run_backfill()