# -*- coding: utf-8 -*-
import datetime
import logging
import os

import azure.functions as func

app = func.FunctionApp()

logger = logging.getLogger(__name__)


@app.timer_trigger(
    schedule="0 */15 * * * *",
    arg_name="timer",
    run_on_startup=False,
    use_monitor=False,
)
def tsconnect(timer: func.TimerRequest) -> None:
    if timer.past_due:
        logger.warning("Timer is past due, proceeding with sync anyway")

    hours_back = int(os.environ.get("SYNC_HOURS_BACK", "6"))
    time_end = datetime.datetime.now()
    time_start = time_end - datetime.timedelta(hours=hours_back)

    logger.info(
        "Starting Tandem -> Nightscout sync: %s to %s (%d hours)",
        time_start.isoformat(),
        time_end.isoformat(),
        hours_back,
    )

    # Import after Azure App Settings are loaded into os.environ.
    # tconnectsync.secret reads os.environ at import time.
    from tconnectsync import (  # type: ignore[import]
        NightscoutApi,
        TConnectApi,
        TandemSourceChooseDevice,
        TandemSourceProcessTimeRange,
    )
    from tconnectsync import secret  # type: ignore[import]

    # Tandem Source does not require a pump serial number for device selection.
    secret.PUMP_SERIAL_NUMBER = None

    tconnect = TConnectApi(
        os.environ["TCONNECT_EMAIL"],
        os.environ["TCONNECT_PASSWORD"],
        os.environ.get("TCONNECT_REGION", "EU"),
    )

    nightscout = NightscoutApi(
        os.environ["NS_URL"],
        os.environ["NS_SECRET"],
    )

    device = TandemSourceChooseDevice(secret, tconnect).choose()
    added, _ = TandemSourceProcessTimeRange(
        tconnect,
        nightscout,
        device,
        pretend=False,
        secret=secret,
    ).process(time_start, time_end)

    logger.info("Sync complete: %d events pushed to Nightscout", added)