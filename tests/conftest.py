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

class _Raw:
    def __init__(self, ts: int) -> None:
        self.timestampRaw = ts
        self.seqNum = ts


class _TandemCgmEvent:
    """Mock of LidCgmDataG7 (tconnectsync >= 3.0)."""
    NAME = "LID_CGM_DATA_G7"

    def __init__(self, glucose: int, egv_ts: int, status: int = 0) -> None:
        self.currentGlucoseDisplayValue = glucose
        self.egvTimeStamp = egv_ts
        self.glucoseValueStatusRaw = status
        self.raw = _Raw(egv_ts)


class _TandemBolusCompleted:
    """Mock of LidBolusCompleted (tconnectsync >= 3.0)."""
    NAME = "LID_BOLUS_COMPLETED"

    def __init__(self, bolus_id: int, delivered_u: float, ts: int, status: int = 3) -> None:
        self.bolusId = bolus_id
        self.insulinDelivered = delivered_u
        self.completionStatusRaw = status
        self.raw = _Raw(ts)


class _TandemBolusRequestedMsg1:
    """Mock of LidBolusRequestedMsg1 — carbs + BG for a bolusId."""
    NAME = "LID_BOLUS_REQUESTED_MSG1"

    def __init__(self, bolus_id: int, carb_amount: float = 0.0, bg: int = 0) -> None:
        self.bolusId = bolus_id
        self.carbAmount = carb_amount
        self.bg = bg
        self.raw = _Raw(0)


class _TandemBolusRequestedMsg3:
    """Mock of LidBolusRequestedMsg3 — food/correction unit split for a bolusId."""
    NAME = "LID_BOLUS_REQUESTED_MSG3"

    def __init__(self, bolus_id: int, food: float, correction: float) -> None:
        self.bolusId = bolus_id
        self.foodBolusSize = food
        self.correctionBolusSize = correction
        self.raw = _Raw(0)


class _TandemBasalEvent:
    """Mock of LidBasalRateChange (tconnectsync >= 3.0)."""
    NAME = "LID_BASAL_RATE_CHANGE"

    def __init__(self, commanded: float, base: float, ts: int) -> None:
        self.commandedBasalRate = commanded
        self.baseBasalRate = base
        self.raw = _Raw(ts)


# Tandem epoch is 2008-01-01, so raw 378576000s -> 2019-12-30T16:00:00 UTC.
TANDEM_PUMP_EVENTS = [
    _TandemCgmEvent(glucose=142, egv_ts=378576000),
    _TandemCgmEvent(glucose=155, egv_ts=378576300),
    _TandemBolusCompleted(bolus_id=1, delivered_u=3.5, ts=378576300),
    _TandemBolusRequestedMsg1(bolus_id=1, carb_amount=45.0, bg=120),
    _TandemBolusRequestedMsg3(bolus_id=1, food=3.0, correction=0.5),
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
