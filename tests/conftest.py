# -*- coding: utf-8 -*-
"""Shared pytest fixtures for all test suites.

Fixture data is defined as module-level constants so tests can reference
the expected values instead of repeating hardcoded literals in assertions.
"""
from pathlib import Path

import pytest


# --- Fixture data constants ---
# Tests must reference these rather than duplicating values inline.

CGM_ROWS = [
    ("2020-01-01T00:00:00", 120),
    ("2020-01-01T00:05:00", 125),
    ("2020-01-01T00:10:00", 130),
]

BG_ROWS = [
    ("2020-01-01T08:00:00", 110, ""),
    ("2020-01-01T12:00:00", 180, "calibration"),
]

BOLUS_ROWS = [
    {
        "bolus_type": "Food",
        "delivery_method": "Standard",
        "glucose_mg_dl": 110,
        "timestamp": "2020-01-01T08:05:00",
        "insulin_total": 3.5,
        "insulin_food": 3.5,
        "insulin_correction": 0.0,
        "carbs_g": 30,
        "target_bg": 0,
        "correction_factor": 0,
        "carb_ratio": 8.0,
        "completion_status": "Completed",
    },
    {
        "bolus_type": "Auto",
        "delivery_method": "Auto",
        "glucose_mg_dl": 125,
        "timestamp": "2020-01-01T00:30:00",
        "insulin_total": 1.2,
        "insulin_food": 0.0,
        "insulin_correction": 0.0,
        "carbs_g": 0,
        "target_bg": 110,
        "correction_factor": 30,
        "carb_ratio": 0.0,
        "completion_status": "Completed",
    },
]

EXPECTED_CGM_COUNT = len(CGM_ROWS)
EXPECTED_BG_COUNT = len(BG_ROWS)
EXPECTED_BOLUS_COUNT = len(BOLUS_ROWS)

FOOD_BOLUS = next(b for b in BOLUS_ROWS if b["bolus_type"] == "Food")
AUTO_BOLUS = next(b for b in BOLUS_ROWS if b["bolus_type"] == "Auto")


def _build_csv_content() -> str:
    header = (
        "Tandem Diabetes Care Inc.,\n"
        "Source Daily Timeline Data Export,\n"
        "Patient Name,Test Patient\n"
        'Patient DOB,"01 Jan 2000"\n'
        'Report Generated On,"01 Jan 2020, 00:00:00"\n'
        "\n"
    )

    cgm_lines = ["DeviceType,SerialNumber,Description,EventDateTime,Readings (mg/dL)"]
    for ts, glucose in CGM_ROWS:
        cgm_lines.append(f"t:slim X2,1234567,EGV,{ts},{glucose}")
    cgm_lines.append("")

    bg_lines = ["DeviceType,SerialNumber,Description,EventDateTime,BG (mg/dL),Note"]
    for ts, glucose, note in BG_ROWS:
        bg_lines.append(f"t:slim X2,1234567,BG,{ts},{glucose},{note}")
    bg_lines.append("")

    bolus_header = (
        "Type,BolusType,BolusDeliveryMethod,BG (mg/dL),SerialNumber,"
        "CompletionDateTime,InsulinDelivered,FoodDelivered,CorrectionDelivered,"
        "CompletionStatusDesc,BolexStartDateTime,BolexCompletionDateTime,"
        "BolexInsulinDelivered,BolexCompletionStatusDesc,StandardPercent,"
        "Duration (mins),CarbSize,TargetBG (mg/dL),CorrectionFactor,CarbRatio"
    )
    bolus_lines = [bolus_header]
    for b in BOLUS_ROWS:
        bolus_lines.append(
            f"Bolus,{b['bolus_type']},{b['delivery_method']},{b['glucose_mg_dl']},"
            f"1234567,{b['timestamp']},{b['insulin_total']},{b['insulin_food']},"
            f"{b['insulin_correction']},{b['completion_status']},,,,,"
            f"100,0,{b['carbs_g']},{b['target_bg']},{b['correction_factor']},{b['carb_ratio']}"
        )

    sections = [
        header,
        "\n".join(cgm_lines),
        "\n".join(bg_lines),
        "\n".join(bolus_lines),
    ]
    return "\n".join(sections)


@pytest.fixture()
def tandem_csv_file(tmp_path: Path) -> Path:
    """Write a minimal valid Tandem CSV to a temp file and return its path."""
    csv_path = tmp_path / "test_tandem.csv"
    csv_path.write_text(_build_csv_content(), encoding="utf-8")
    return csv_path


@pytest.fixture()
def temp_db_path(tmp_path: Path) -> Path:
    """Return a temporary database path (file not yet created)."""
    return tmp_path / "test_glucovision.db"


# ---------------------------------------------------------------------------
# Nightscout fixture data
# ---------------------------------------------------------------------------

NS_SGV_ENTRIES = [
    {"sgv": 142, "date": 1577865600000, "dateString": "2020-01-01T08:00:00.000Z", "direction": "Flat"},
    {"sgv": 155, "date": 1577865900000, "dateString": "2020-01-01T08:05:00.000Z", "direction": "SingleUp"},
]

NS_TREATMENTS = [
    {
        "eventType": "Combo Bolus",
        "insulin": 3.5,
        "carbs": None,
        "created_at": "2020-01-01T08:05:00.000Z",
        "glucose": 110,
    },
    {
        "eventType": "Temp Basal",
        "rate": 0.5,
        "duration": 30,
        "created_at": "2020-01-01T10:00:00.000Z",
    },
    {
        "eventType": "Carb Correction",
        "carbs": 15,
        "created_at": "2020-01-01T14:00:00.000Z",
    },
    {
        "eventType": "Carbs Only",
        "carbs": 20,
        "created_at": "2020-01-01T15:00:00.000Z",
    },
    {
        "eventType": "Site Change",
        "created_at": "2020-01-01T07:00:00.000Z",
        "notes": "morning site change",
    },
]

NS_PROFILE = {
    "defaultProfile": "Default",
    "store": {
        "Default": {
            "carbratio": [{"time": "00:00", "value": 8.0}],
            "sens": [{"time": "00:00", "value": 40.0}],
            "basal": [{"time": "00:00", "value": 0.85}],
            "timezone": "UTC",
        }
    },
}

EXPECTED_NS_CGM_COUNT = len(NS_SGV_ENTRIES)
EXPECTED_NS_BOLUS_COUNT = 3  # Combo Bolus + Carb Correction + Carbs Only
EXPECTED_NS_BASAL_COUNT = 1  # only "Temp Basal" maps to a basal event
EXPECTED_NS_SITE_CHANGE_COUNT = 1  # only "Site Change" maps to a site_changes event

# ---------------------------------------------------------------------------
# Tandem pump_events fixture data
# (mirrors binary event objects returned by TandemSourceApi.pump_events)
# Timestamps use Tandem epoch: seconds since 2008-01-01 00:00:00 UTC
# 2020-01-01T08:00:00 UTC = 378547200 + (8*3600) = 378576000
# 2020-01-01T08:05:00 UTC = 378576300
# 2020-01-01T00:00:00 UTC = 378547200
# 2020-01-01T01:00:00 UTC = 378550800
# ---------------------------------------------------------------------------

class _TandemCgmEvent:
    """Mock of LidCgmDataG7 — identified by hasattr(e, 'currentglucosedisplayvalue')."""
    def __init__(self, glucose: int, egv_ts: int) -> None:
        self.currentglucosedisplayvalue = glucose
        self.egvTimestamp = egv_ts


class _BolusRequestOptions:
    """Mock of tconnectsync bolusRequestOptions sub-object."""
    def __init__(self, carbs: float) -> None:
        self.carbInput = carbs


class _TandemBolusEvent:
    """Mock of LidBolusDelivery — identified by hasattr(e, 'deliveredTotal')."""
    class _Raw:
        def __init__(self, ts: int) -> None:
            self.timestampRaw = ts

    def __init__(
        self, delivered_milliU: int, correction_milliU: int, ts: int, carbs_g: float | None = None
    ) -> None:
        self.deliveredTotal = delivered_milliU
        self.correction = correction_milliU
        self.raw = self._Raw(ts)
        if carbs_g is not None:
            self.bolusRequestOptions = _BolusRequestOptions(carbs=carbs_g)


class _TandemBasalEvent:
    """Mock of LidBasalRateChange — identified by hasattr(e, 'commandedbasalrate')."""
    class _Raw:
        def __init__(self, ts: int) -> None:
            self.timestampRaw = ts

    def __init__(self, commanded: float, base: float, ts: int) -> None:
        self.commandedbasalrate = commanded
        self.basebasalrate = base
        self.raw = self._Raw(ts)


TANDEM_PUMP_EVENTS = [
    _TandemCgmEvent(glucose=142, egv_ts=378576000),   # 2020-01-01T08:00:00Z
    _TandemCgmEvent(glucose=155, egv_ts=378576300),   # 2020-01-01T08:05:00Z
    _TandemBolusEvent(delivered_milliU=3500, correction_milliU=0, ts=378576300, carbs_g=45.0),
    _TandemBasalEvent(commanded=0.85, base=0.85, ts=378547200),  # scheduled
    _TandemBasalEvent(commanded=0.50, base=0.85, ts=378550800),  # temp
]

EXPECTED_TANDEM_CGM_COUNT = 0  # Tandem no longer inserts CGM — NS is the authoritative source
EXPECTED_TANDEM_BOLUS_COUNT = 1
EXPECTED_TANDEM_BASAL_COUNT = 2

# ---------------------------------------------------------------------------
# Additional DB fixture data for new tables
# ---------------------------------------------------------------------------

BASAL_ROWS = [
    {
        "timestamp": "2020-01-01T00:00:00",
        "basal_rate": 0.85,
        "duration_mins": 60.0,
        "basal_type": "scheduled",
        "source": "nightscout",
    },
    {
        "timestamp": "2020-01-01T01:00:00",
        "basal_rate": 0.5,
        "duration_mins": 30.0,
        "basal_type": "temp",
        "source": "nightscout",
    },
]

PROFILE_ROWS = [
    {
        "profile_name": "Default",
        "effective_from": "2020-01-01T00:00:00",
        "effective_to": None,
        "time_block": "00:00",
        "ic_ratio": 8.0,
        "isf": 40.0,
        "basal_rate": 0.85,
        "source": "nightscout",
    },
]
