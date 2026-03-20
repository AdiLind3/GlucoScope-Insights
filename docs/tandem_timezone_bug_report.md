# Tandem Timestamp Timezone Bug — Investigation Report

**Date:** 2026-03-20
**Status:** Root cause confirmed, fix not yet applied
**Severity:** CRITICAL — all Tandem-sourced data has wrong timestamps, corrupting IOB/COB,
pattern detection, and metric calculations

---

## 1. What We Found

### The Symptom

Running `scripts/verify_data.py --days 7` against Nightscout (NS ground truth) revealed:

| Check | Result |
|-------|--------|
| NS records in 7 days | 2,012 |
| Local DB records in 7 days | 4,255 |
| Ratio | 2.11x |
| Coverage (all NS records found locally) | 100% |
| Extra records in local (not in NS) | **2,243** |
| TIR mismatch vs NS | +1.26% (above tolerance) |
| TAR mismatch vs NS | -1.16% (above tolerance) |
| CV mismatch vs NS | -1.28% (above tolerance) |

**Summary:** every NS reading exists locally, but the local DB has 2,243 extra records NS
does not know about. Metrics are skewed as a result.

### Root Cause Identified

The 2,243 extra records are Tandem CGM readings stored **2 hours ahead** of their real UTC time.

Example from the offset detection:
- Tandem CGM at `2026-03-13T09:13:50` (stored time) vs NS CGM at `2026-03-13T07:13:50` (real UTC)
- Pairing the two 288-reading series at every offset from -36 to +36 readings confirmed that
  offset **+24 readings = +120 minutes** yields a **0.0 mg/dL average glucose difference**,
  proving the Tandem timestamps are exactly 2 hours ahead of NS.

---

## 2. Root Cause — Code Level

**File:** `src/services/adapters/tandem_adapter.py`
**Function:** `_tandem_ts` (line 137)

```python
# CURRENT (WRONG)
@staticmethod
def _tandem_ts(raw_seconds: int) -> str:
    """Convert Tandem device epoch (seconds since 2008-01-01 UTC) to naive UTC ISO string."""
    return (_TANDEM_EPOCH + timedelta(seconds=raw_seconds)).strftime("%Y-%m-%dT%H:%M:%S")
```

**The problem:** The Tandem pump stores `raw_seconds` as seconds elapsed since 2008-01-01
**in device-local time** (Jerusalem = UTC+2 in winter, UTC+3 in summer DST).
The function treats these seconds as UTC, producing timestamps that are 2 hours in the future.

`_tandem_ts` is called in three places, corrupting all three data types:
- Line 147: CGM readings — `e.egvTimestamp`
- Line 175: Bolus events — `e.raw.timestampRaw`
- Line 191: Basal events — `e.raw.timestampRaw`

**Why the docstring said "UTC":** This was an incorrect assumption in the original implementation.
The Tandem API documentation is sparse; it states epoch is "seconds since 2008-01-01" without
specifying whether local or UTC. The code author assumed UTC. It is actually local time.

---

## 3. How tconnectsync Handles This

tconnectsync (the open-source Tandem-to-Nightscout library, used to write to NS) handles
the timezone correctly. It reads the configured device timezone from the pump's settings API
and applies the offset when converting `raw_seconds` to a UTC timestamp before writing to NS.

This is why NS has correct UTC timestamps — it received them through tconnectsync which did
the timezone math. Our GlucoVision adapter replicated the raw epoch conversion but skipped
the timezone offset step.

**Practical check:** NS CGM timestamps are correct UTC. Every NS record was matched locally at
100% coverage, confirming NS data is the reliable ground truth. The extra 2,243 records are
pure Tandem CGM (shifted 2h) with no NS counterpart at that shifted timestamp.

---

## 4. Does This Bug Occur Elsewhere?

Yes, in three tables and two additional forms:

### 4a. Direct timestamp corruption (primary bug)

| Table | Source column | Records affected | Shift |
|-------|--------------|-----------------|-------|
| `cgm_readings` | no source column, all merged | ~2,243 in 7d window; unknown total (Tandem CGM merged with NS CGM) | +2h |
| `bolus_events` | `source = 'tandem'` | 117 records | +2h |
| `basal_events` | `source = 'tandem'` | 5,131 records | +2h |

NS basal events (7,798 records) and unknown-source bolus events (1,260 records) are unaffected.

### 4b. Timestamp format inconsistency (secondary bug)

Tandem bolus and basal records in the DB have **two different timestamp formats**:
- Newer records (from recent code): `2026-03-19T20:20:16` (no suffix)
- Older records (from an earlier code version): `2026-03-18T00:05:57+00:00` (with `+00:00`)

The `_insert_bolus` method uses `INSERT OR IGNORE` which does an **exact string match** on the
`timestamp` unique index. Because `T00:05:57` != `T00:05:57+00:00` as strings, the same bolus
event was inserted twice with different formats — **9 confirmed duplicate bolus pairs**.

The `_insert_cgm` method uses a 60-second SQL window check (not exact match), so CGM deduplication
is unaffected by this format inconsistency.

### 4c. Impact scope on calculated metrics

All downstream calculations use the wrong glucose-treatment alignment:

| Feature | Impact |
|---------|--------|
| **IOB curve** | Bolus recorded 2h after actual delivery — insulin curve starts 2h late |
| **COB calculation** | Same as IOB — meal carb absorption curve shifted 2h |
| **Post-meal spike detection** | Compares CGM to bolus timestamps — both shifted 2h, so relative spike timing looks plausible but absolute window is wrong |
| **Unannounced meal detection** | May miss real unannounced meals because phantom Tandem CGM fills in the "missing" NS window |
| **Dawn phenomenon detection** | CGM readings at wrong timestamps — pattern window 04:00-08:00 UTC is actually 02:00-06:00 real data |
| **Site degradation detection** | RoC computed from a mix of shifted (Tandem) and correct (NS) CGM readings |
| **TIR / TAR / TBR metrics** | Skewed because local DB has 2x the readings, all with shifted context |
| **Settings advisor (autotune)** | IC/ISF ratios computed from glucose-bolus pairs that are 2h misaligned |

---

## 5. Fix Options

### Option A — Fix `_tandem_ts`, nuke and re-sync (RECOMMENDED)

**Step 1 — Fix the function** in `src/services/adapters/tandem_adapter.py`:

```python
from zoneinfo import ZoneInfo

@staticmethod
def _tandem_ts(raw_seconds: int, tz_name: str = "UTC") -> str:
    """Convert Tandem device epoch (local seconds since 2008-01-01) to UTC ISO string.

    The pump stores raw_seconds in device-local time, not UTC. We must interpret
    the naive datetime as local, then convert to UTC before storing.
    """
    naive_local = _TANDEM_EPOCH.replace(tzinfo=None) + timedelta(seconds=raw_seconds)
    local_aware = naive_local.replace(tzinfo=ZoneInfo(tz_name))
    utc_dt = local_aware.astimezone(timezone.utc)
    return utc_dt.strftime("%Y-%m-%dT%H:%M:%S")
```

Then update all three callers to pass `self._timezone`:
- `self._tandem_ts(e.egvTimestamp, self._timezone)` — CGM
- `self._tandem_ts(e.raw.timestampRaw, self._timezone)` — bolus
- `self._tandem_ts(e.raw.timestampRaw, self._timezone)` — basal

**Step 2 — Purge all Tandem data from the DB:**

```sql
DELETE FROM cgm_readings;
DELETE FROM bolus_events WHERE source = 'tandem';
DELETE FROM basal_events WHERE source = 'tandem';
DELETE FROM sync_metadata WHERE source = 'tandem';
```

Note: `cgm_readings` has no source column, so deleting ALL CGM is required. NS CGM will be
re-populated on the next NS sync cycle (the scheduler does this automatically).

**Step 3 — Re-sync Tandem** via the scheduler or manual trigger. All new records will have
correct UTC timestamps.

---

### Option B — In-place SQL migration (NOT recommended)

Update existing records:
```sql
UPDATE bolus_events SET timestamp = datetime(timestamp, '-2 hours') WHERE source = 'tandem';
UPDATE basal_events SET timestamp = datetime(timestamp, '-2 hours') WHERE source = 'tandem';
-- CGM cannot be fixed in-place because there is no source column
DELETE FROM cgm_readings
    WHERE timestamp NOT IN (SELECT timestamp FROM <ns_cgm_snapshot>);
```

Problems with Option B:
- Cannot fix CGM in-place (no source column to filter by)
- The `-2 hours` constant is only correct for UTC+2 (Israel standard time, winter)
  — during DST (UTC+3, roughly April–October) the offset would be -3 hours
  — any records that fell during past DST periods would be under-corrected by 1 hour
- The 9 duplicate bolus pairs still need manual deduplication
- Does not fix the `_tandem_ts` function — next sync would re-introduce the bug

---

## 6. Why Option A Is More Professional and Safer

| Criterion | Option A (re-sync) | Option B (in-place) |
|-----------|-------------------|---------------------|
| DST handling | Correct always (code applies real tz offset per timestamp) | Wrong for DST-period historical data |
| CGM fixable | Yes (purge + re-sync) | No (no source column) |
| Duplicate cleanup | Automatic (INSERT dedup) | Manual SQL needed |
| Future syncs | Safe (bug fixed in code) | Next sync re-introduces bug |
| Data integrity | Guaranteed clean state | Unknown — manual migration may leave edge cases |
| Effort | One re-sync run | Complex migration + manual verification |

**Verdict:** Option A is the only approach that is correct across DST transitions, fixes CGM,
eliminates duplicates, and ensures future syncs are clean. Pay the re-sync cost once and get
a correct database.

---

## 7. Prevention — How to Stop This From Happening Again

### 7a. Add a timestamp normalization test to the adapter test suite

```python
def test_tandem_ts_produces_utc_not_local(self):
    """_tandem_ts must return UTC, not Jerusalem local time.

    Regression guard for the 2026-03-20 +2h offset bug.
    Device raw_seconds encode local Jerusalem time (UTC+2/UTC+3).
    If the function is wrong, this will be exactly 2 hours off.
    """
    # raw_seconds = 0 means device thinks it is 2008-01-01T00:00:00 local Jerusalem time
    # UTC equivalent is 2007-12-31T22:00:00Z (UTC+2 winter)
    result = TandemAdapter._tandem_ts(0, "Asia/Jerusalem")
    assert result == "2007-12-31T22:00:00"
```

### 7b. Add a `source` column to `cgm_readings`

Without a source column, CGM data from different adapters cannot be distinguished.
This is what made Option B impossible for CGM and prevented precise cleanup.

```sql
ALTER TABLE cgm_readings ADD COLUMN source TEXT;
```

Update `NightscoutAdapter._insert_cgm` and `TandemAdapter._insert_cgm` to write the
source name. This is a non-breaking migration (column is nullable, existing rows get NULL).

### 7c. Add a timestamp sanity check in `_insert_cgm` and `_insert_bolus`

Before inserting, assert that the timestamp is within a reasonable window of `now()`:

```python
MAX_FUTURE_SECS = 60        # allow 1 minute clock skew
MAX_PAST_DAYS = 730         # 2 years of historical backfill

def _validate_ts(ts: str) -> None:
    dt = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if dt > now + timedelta(seconds=MAX_FUTURE_SECS):
        raise ValueError(f"Timestamp {ts} is in the future — likely timezone bug")
    if dt < now - timedelta(days=MAX_PAST_DAYS):
        raise ValueError(f"Timestamp {ts} is too far in the past")
```

A future timestamp would have caught the +2h Tandem bug at insert time.

### 7d. Add a periodic data drift check to the scheduler

The `verify_data.py` script already computes NS-vs-local alignment. Wire it into the
scheduler (weekly) and alert if `len(aligned.unmatched_local) > 50` or any metric
tolerance failure. This would have surfaced the problem automatically within days.

### 7e. Normalize all stored timestamps to bare UTC ISO format

Decide once: all `timestamp` columns store `YYYY-MM-DDTHH:MM:SS` (no suffix, no microseconds).
Add a DB CHECK constraint and enforce it in all insert helpers. This eliminates the secondary
bug where `T00:05:57` and `T00:05:57+00:00` are treated as distinct by `INSERT OR IGNORE`.

---

## 8. Summary of All Issues Found

| # | Bug | Tables | Records | Severity |
|---|-----|--------|---------|----------|
| 1 | `_tandem_ts` treats local Jerusalem seconds as UTC | `cgm_readings`, `bolus_events`, `basal_events` | All Tandem data | CRITICAL |
| 2 | Timestamp format inconsistency (`+00:00` vs bare) causes `INSERT OR IGNORE` to miss duplicates | `bolus_events`, `basal_events` | 9 bolus dup pairs, unknown basal | HIGH |
| 3 | No `source` column in `cgm_readings` — cannot audit or correct CGM per-adapter | `cgm_readings` | 28,813 rows | MEDIUM (architectural) |

---

## 9. Files to Change in the Fix Session

| File | Change |
|------|--------|
| `src/services/adapters/tandem_adapter.py` | Fix `_tandem_ts` to use `zoneinfo.ZoneInfo`, pass `self._timezone` at all 3 call sites |
| `src/database/connection.py` | Add `source TEXT` column to `cgm_readings` schema + migration guard |
| `src/services/adapters/nightscout_adapter.py` | Write `source='nightscout'` to CGM inserts |
| `src/services/adapters/tandem_adapter.py` | Write `source='tandem'` to CGM inserts, add `_validate_ts` guard |
| `tests/unit/test_tandem_adapter.py` | Add regression test for correct UTC output from `_tandem_ts` |

After code fix: run the DB purge SQL above, then restart the server to trigger re-sync.
