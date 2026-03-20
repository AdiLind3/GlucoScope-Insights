# GlucoVision Data Verification Report

**Generated:** 2026-03-20 09:13 UTC
**Period:** last 7 days (2026-03-13 to 2026-03-20)
**Nightscout:** `https://al-ns.herokuapp.com/`

---

## Executive Summary

| Check | Result |
|-------|--------|
| CGM coverage (NS records matched locally) | PASS 100.0% |
| Missing records (in NS but not local) | PASS 0 records |
| Extra records (in local but not NS) | FAIL 2243 records |
| Value accuracy (matched pairs within 2 mg/dL) | PASS 0 mismatches |
| Near-duplicate readings in local DB | PASS 0 pairs |
| Metrics match NS within tolerance | FAIL No |

---

## 1. CGM Record Count

| Source | Records | Readings/day (expected ~288) |
|--------|---------|------------------------------|
| Nightscout (ground truth) | 2012 | 287 |
| Local DB | 4255 | 608 |
| Ratio (local / NS) | 2.11x | — |

## 2. CGM Reading Interval Distribution

How regular are the 5-minute CGM readings? `pct_5min` = % of gaps within 285-315 seconds.

| Metric | Nightscout | Local DB |
|--------|-----------|----------|
| Min gap | 299.0s | 0.0s |
| Max gap | 901.0s | 301.0s |
| Mean gap | 300.6s | 142.1s |
| % at 5 min | 99.9% | 1.8% |

## 3. Timestamp Alignment (tolerance: 30 seconds)

- **Matched pairs:** 2012
- **Missing in local (in NS only):** 0
- **Extra in local (not in NS):** 2243
- **Coverage:** 100.00%

**Sample extra timestamps (in local DB but not in NS):**

- `2026-03-13T09:13:50.146` — 108.0 mg/dL
- `2026-03-13T09:15:28` — 134.0 mg/dL
- `2026-03-13T09:18:50.146` — 106.0 mg/dL
- `2026-03-13T09:20:28` — 131.0 mg/dL
- `2026-03-13T09:23:50.146` — 113.0 mg/dL
- _(and 2238 more)_

## 4. Value Accuracy

Matched pairs where glucose values differ by more than 2 mg/dL: **0**

## 5. Near-Duplicate Detection (local DB)

Pairs of readings in local DB within 60 seconds of each other: **0**

No near-duplicates detected.

## 6. Metrics Comparison

Metrics computed independently from NS raw data and local DB data, then diffed.

| Metric | Nightscout | Local DB | Delta | Tolerance | Status |
|--------|-----------|----------|-------|-----------|--------|
| tir_pct | 80.82 | 79.55 | +1.262 | ±1.0 | FAIL |
| tbr_pct | 4.17 | 4.28 | -0.102 | ±1.0 | PASS |
| tar_pct | 15.01 | 16.17 | -1.159 | ±1.0 | FAIL |
| cv_pct | 32.48 | 33.75 | -1.275 | ±1.0 | FAIL |
| gmi_pct | 6.55 | 6.58 | -0.032 | ±0.1 | PASS |
| mage | 73.64 | 74.78 | -1.132 | ±5.0 | PASS |
| lbgi | 1.13 | 1.20 | -0.066 | ±0.5 | PASS |
| hbgi | 3.34 | 3.61 | -0.264 | ±0.5 | PASS |

## 7. Data Source Breakdown

Note: `cgm_readings` has no source column — all CGM sources are merged.

**Bolus events by source:**

- `tandem`: 115
- `unknown`: 1260

**Basal events by source:**

- `nightscout`: 7798
- `tandem`: 5074

---

## 8. Conclusion

**4 issue(s) detected:**

1. 2243 readings exist locally that have no match in Nightscout — possible phantom data.
2. Metric `tir_pct` diverges by +1.262 (tolerance ±1.0).
3. Metric `tar_pct` diverges by -1.159 (tolerance ±1.0).
4. Metric `cv_pct` diverges by -1.275 (tolerance ±1.0).

**Recommendation:** Resolve data quality issues before using metrics for clinical insights.
Inconsistent source data will produce skewed TIR, GMI, and variability metrics.