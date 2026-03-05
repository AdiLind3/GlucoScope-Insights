# GlucoVision — Comprehensive Metrics & Analytics Calculation Specification

> **Purpose**: This document is the single source of truth for how every glucose metric, trend, and analytic is calculated. Each formula has been verified against its original peer-reviewed publication or open-source implementation. This document will guide step-by-step implementation across multiple sessions.

> **Status**: Documentation only — no implementation yet.

---

## Table of Contents

1. [Glucose Classification & Time-in-Range](#1-glucose-classification--time-in-range)
2. [Basic Statistical Metrics](#2-basic-statistical-metrics)
3. [Estimated A1C Metrics (GMI & eA1C)](#3-estimated-a1c-metrics-gmi--ea1c)
4. [Glycemic Variability Metrics](#4-glycemic-variability-metrics)
5. [Risk Index Metrics (LBGI, HBGI, ADRR, GRI)](#5-risk-index-metrics)
6. [Insulin-on-Board (IOB) Model](#6-insulin-on-board-iob-model)
7. [Carbs-on-Board (COB) Model](#7-carbs-on-board-cob-model)
8. [Ambulatory Glucose Profile (AGP)](#8-ambulatory-glucose-profile-agp)
9. [Pattern Detection & Anomaly Analysis](#9-pattern-detection--anomaly-analysis)
10. [Pump Settings Advisor](#10-pump-settings-advisor)
11. [Daily Aggregate Metrics](#11-daily-aggregate-metrics)
12. [Implementation Order & Dependencies](#12-implementation-order--dependencies)
13. [Verification Matrix](#13-verification-matrix)

---

## 1. Glucose Classification & Time-in-Range

### Source
Battelino et al., "Clinical Targets for Continuous Glucose Monitoring Data Interpretation," *Diabetes Care* 2019; ADA Standards of Care 2025.

### 1.1 Five-Zone Classification

Every CGM reading is classified into exactly one zone:

| Zone | Range (mg/dL) | Boundary Logic | Target | Color |
|------|--------------|----------------|--------|-------|
| Very Low (Level 2) | < 54 | `bg < 54` | < 1% | `#991B1B` |
| Low (Level 1) | 54–69 | `54 <= bg < 70` | < 4% (includes Very Low) | `#DC2626` |
| In Range | 70–180 | `70 <= bg <= 180` | > 70% | `#059669` |
| High (Level 1) | 181–250 | `180 < bg <= 250` | < 25% (includes Very High) | `#F59E0B` |
| Very High (Level 2) | > 250 | `bg > 250` | < 5% | `#EA580C` |

> [!IMPORTANT]
> **Boundary precision matters.** Per the Battelino 2019 consensus: In Range includes both 70 and 180. A reading of exactly 70 is "In Range," not "Low." A reading of exactly 180 is "In Range," not "High." The PRD table shows 54-70 for Low which is slightly ambiguous — the correct interpretation per the consensus is: Low = [54, 70), meaning 54 inclusive to 70 exclusive.

### 1.2 Time-in-Range (TIR) Calculation

```
Input:  readings[] — array of glucose values (mg/dL)
Output: dict with percentage for each zone

def calculate_tir(readings):
    if len(readings) == 0:
        return None  # Cannot calculate with no data
    
    n = len(readings)
    zones = {
        "very_low": count where bg < 54,
        "low":      count where 54 <= bg < 70,
        "in_range": count where 70 <= bg <= 180,
        "high":     count where 180 < bg <= 250,
        "very_high": count where bg > 250,
    }
    
    return {zone: (count / n) * 100 for zone, count in zones.items()}
```

**Additional derived metrics:**
- **TBR** (Time Below Range) = very_low% + low% — Target: < 4%
- **TAR** (Time Above Range) = high% + very_high% — Target: < 25%
- **Time in Tight Range** (TITR) = count where `70 <= bg <= 140` — stricter metric

### 1.3 Sensor Usage

```
sensor_usage% = (actual_readings / expected_readings) * 100

expected_readings = (period_hours * 60) / reading_interval_minutes
# For Dexcom G6/G7: reading_interval = 5 minutes
# 24 hours = 288 expected readings per day
# 14 days = 4032 expected readings

# Flag as unreliable if sensor_usage < 70%
```

**Source**: ADA/EASD consensus — metrics require ≥70% sensor wear for reliability, recommended 14 days.

---

## 2. Basic Statistical Metrics

### 2.1 Mean Glucose

```
mean_glucose = sum(readings) / len(readings)
```

### 2.2 Median Glucose

```
median_glucose = middle value of sorted readings
# If even count: average of two middle values
```

### 2.3 Standard Deviation (SD)

```
sd = sqrt(sum((bg - mean)^2 for bg in readings) / (n - 1))
# Use sample SD (n-1 denominator), not population SD
```

### 2.4 Coefficient of Variation (CV)

**Source**: Monnier et al., recommended by International Consensus.

```
CV(%) = (SD / Mean) * 100

Interpretation:
  CV < 36%  → STABLE glycemic control (target for T1D)
  CV >= 36% → UNSTABLE, high variability
```

> [!NOTE]
> CV is the preferred variability metric over SD because it normalizes for the mean. A person with mean glucose of 200 and SD of 60 has the same CV as someone with mean 100 and SD 30 — both have CV = 30%. But the clinical significance differs greatly.

---

## 3. Estimated A1C Metrics (GMI & eA1C)

### 3.1 GMI — Glucose Management Indicator

**Source**: Bergenstal et al., "Glucose Management Indicator (GMI): A New Term for Estimating A1C From Continuous Glucose Monitoring," *Diabetes Care* 2018.

```
GMI(%) = 3.31 + 0.02392 × mean_glucose_mg_dL

Requirements:
  - Minimum 14 days of CGM data
  - Minimum 70% sensor wear time
  
Example: mean_glucose = 154 mg/dL → GMI = 3.31 + 0.02392 × 154 = 6.99%
```

✅ **Verified**: Formula confirmed against Bergenstal 2018 and multiple clinical references including NIH, Diabetes Care journal.

### 3.2 eA1C — Estimated A1C (ADAG formula)

**Source**: Nathan et al., "Translating the A1C Assay Into Estimated Average Glucose Values," *Diabetes Care* 2008 (ADAG Study).

```
# Original ADAG formula (A1C → glucose):
#   eAG(mg/dL) = 28.7 × A1C - 46.7

# Inverse (glucose → A1C):
eA1C(%) = (46.7 + mean_glucose_mg_dL) / 28.7

Example: mean_glucose = 154 mg/dL → eA1C = (46.7 + 154) / 28.7 = 6.99%
```

✅ **Verified**: Formula confirmed against Nathan 2008 ADAG study.

> [!NOTE]
> **GMI vs eA1C**: Both estimate A1C from mean glucose, but use different regression coefficients from different study populations. GMI is the newer, preferred term. We display **both** for completeness, with a note explaining they may differ from lab A1C due to individual glycation rates.

---

## 4. Glycemic Variability Metrics

### 4.1 MAGE — Mean Amplitude of Glycemic Excursions

**Source**: Service et al., "Mean Amplitude of Glycemic Excursions, a Measure of Diabetic Instability," *Diabetes* 1970.

```
Algorithm:
1. Calculate SD of all glucose readings
2. Identify all peaks and nadirs (turning points) in the glucose trace
3. Calculate amplitude of each excursion (|peak - nadir|)
4. Keep only excursions with amplitude > 1 × SD
5. MAGE = mean of these qualifying excursion amplitudes

Pseudocode:
def calculate_mage(readings):
    if len(readings) < 3:
        return None
    
    sd = std_dev(readings)
    if sd == 0:
        return 0.0
    
    # Find turning points (peaks and nadirs)
    turning_points = []
    for i in range(1, len(readings) - 1):
        if readings[i] > readings[i-1] and readings[i] > readings[i+1]:
            turning_points.append(('peak', readings[i]))
        elif readings[i] < readings[i-1] and readings[i] < readings[i+1]:
            turning_points.append(('nadir', readings[i]))
    
    # Calculate excursion amplitudes between consecutive turning points
    excursions = []
    for i in range(1, len(turning_points)):
        amplitude = abs(turning_points[i][1] - turning_points[i-1][1])
        if amplitude > sd:  # Only count excursions > 1 SD
            excursions.append(amplitude)
    
    return mean(excursions) if excursions else 0.0
```

> [!TIP]
> **Smoothing**: In practice, CGM noise can create spurious peaks/nadirs. Apply a moving average filter (window = 3-5 readings) before detecting turning points. This matches the approach used in EasyGV and cgmquantify libraries.

✅ **Verified**: Algorithm confirmed against Service 1970 and multiple automated MAGE implementations.

### 4.2 MODD — Mean of Daily Differences

**Source**: Molnar, Taylor, Ho, "Day-to-day variation of continuously monitored glycaemia," *Diabetologia* 1972.

```
MODD = mean(|BG(t) - BG(t - 24h)|) for all matching time points

Algorithm:
1. For each time point t on day D, find the reading at the same
   time (±tolerance) on day D-1
2. Calculate absolute difference
3. MODD = average of all valid absolute differences

Pseudocode:
def calculate_modd(readings_with_timestamps):
    differences = []
    tolerance_minutes = 10  # Allow ±10 min for matching
    
    for reading in readings_with_timestamps:
        t = reading.timestamp
        t_minus_24h = t - timedelta(hours=24)
        
        match = find_closest_reading(readings, t_minus_24h, tolerance_minutes)
        if match is not None:
            differences.append(abs(reading.value - match.value))
    
    return mean(differences) if differences else None

Interpretation:
  MODD < 30 mg/dL → Low day-to-day variability
  MODD 30-50 mg/dL → Moderate variability
  MODD > 50 mg/dL → High day-to-day variability
```

✅ **Verified**: Formula confirmed against Molnar 1972.

### 4.3 CONGA-n — Continuous Overall Net Glycemic Action

**Source**: McDonnell et al., "A Novel Approach to Continuous Glucose Analysis Utilizing Glycemic Variation," *Diabetes Technology & Therapeutics* 2005.

```
CONGA-n = SD of (BG(t) - BG(t - n_hours)) for all valid pairs

Algorithm:
1. For each reading at time t, find the reading n hours prior
2. Calculate the difference: D(t) = BG(t) - BG(t - n_hours)
3. CONGA-n = standard deviation of all D(t) values

Common intervals:
  CONGA-1 (n=1): intra-hour variability
  CONGA-2 (n=2): 2-hour variability (correlates with post-meal spikes)
  CONGA-4 (n=4): captures larger patterns

Lower CONGA = more stable glucose
```

✅ **Verified**: Formula confirmed against McDonnell 2005.

### 4.4 J-Index

**Source**: Wójcicki, "J-index: A new proposition of the assessment of current glucose control in diabetic patients," *Hormone and Metabolic Research* 1995.

```
J-Index = 0.001 × (Mean + SD)^2

# For mmol/L: J-Index = 0.324 × (Mean + SD)^2

Interpretation (mg/dL):
  J < 10    → Ideal control
  J 10-20   → Good control
  J 20-30   → Fair control
  J > 30    → Poor control
```

✅ **Verified**: Formula confirmed against Wójcicki 1995.

---

## 5. Risk Index Metrics

### 5.1 LBGI & HBGI — Blood Glucose Risk Indices

**Source**: Kovatchev et al., "Symmetrization of the Blood Glucose Measurement Scale and Its Applications," *Diabetes Care* 1997; "Assessment of risk for severe hypoglycemia among adults with IDDM," *Diabetes Care* 1998; Updated 2006.

```
Core transformation function:
  f(BG) = 1.509 × (ln(BG)^1.084 - 5.381)

This transforms the asymmetric BG scale into a symmetric risk space.
f(BG) = 0 at approximately BG = 112.5 mg/dL (the clinical "ideal")
f(BG) < 0 for low BG values (hypo risk)
f(BG) > 0 for high BG values (hyper risk)

Risk components:
  rl(BG) = f(BG)  if f(BG) < 0, else 0    # low risk component
  rh(BG) = f(BG)  if f(BG) > 0, else 0    # high risk component

LBGI = (1/n) × Σ 10 × rl(BG_i)^2
HBGI = (1/n) × Σ 10 × rh(BG_i)^2

Pseudocode:
def calculate_bgri(readings):
    n = len(readings)
    lbgi_sum = 0
    hbgi_sum = 0
    
    for bg in readings:
        f_bg = 1.509 * (math.log(bg) ** 1.084 - 5.381)
        
        if f_bg < 0:
            rl = f_bg
            lbgi_sum += 10 * rl ** 2
        else:
            rh = f_bg
            hbgi_sum += 10 * rh ** 2
    
    lbgi = lbgi_sum / n
    hbgi = hbgi_sum / n
    return lbgi, hbgi
```

> [!IMPORTANT]
> **The ×10 multiplier**: The PRD shows `rl(BG)^2` and `rh(BG)^2` without the ×10. The actual Kovatchev formula uses `10 × f(BG)^2` to scale the risk values. This is confirmed by the R `iglu` package implementation and multiple published papers. **The implementation must include the ×10 factor.**

**LBGI Interpretation:**
| LBGI | Risk Level |
|------|-----------|
| < 1.1 | Minimal hypo risk |
| 1.1–2.5 | Low hypo risk |
| 2.5–5.0 | Moderate hypo risk |
| > 5.0 | High hypo risk |

**HBGI Interpretation:**
| HBGI | Risk Level |
|------|-----------|
| < 4.5 | Low hyper risk |
| 4.5–9.0 | Moderate hyper risk |
| > 9.0 | High hyper risk |

✅ **Verified**: Formula confirmed against Kovatchev publications and R `iglu` package.

### 5.2 ADRR — Average Daily Risk Range

**Source**: Kovatchev et al., "Evaluation of a New Measure of Blood Glucose Variability in Diabetes," *Diabetes Care* 2006.

```
ADRR = (1/D) × Σ (max_daily_LBRI + max_daily_HBRI) for each day

Where for each day d:
  max_daily_LBRI = max(10 × rl(BG_i)^2) over all readings in day d
  max_daily_HBRI = max(10 × rh(BG_i)^2) over all readings in day d

D = number of days

Pseudocode:
def calculate_adrr(readings_by_day):
    daily_risks = []
    
    for day_readings in readings_by_day:
        max_lr = 0
        max_hr = 0
        for bg in day_readings:
            f_bg = 1.509 * (math.log(bg) ** 1.084 - 5.381)
            lr = 10 * min(0, f_bg) ** 2
            hr = 10 * max(0, f_bg) ** 2
            max_lr = max(max_lr, lr)
            max_hr = max(max_hr, hr)
        daily_risks.append(max_lr + max_hr)
    
    return mean(daily_risks)

Interpretation:
  ADRR < 20  → Low risk
  ADRR 20-40 → Moderate risk
  ADRR > 40  → High risk
```

✅ **Verified**: Formula confirmed against Kovatchev 2006.

### 5.3 GRI — Glycemia Risk Index

**Source**: Klonoff et al., "A Glycemia Risk Index (GRI) of Hypoglycemia and Hyperglycemia for Continuous Glucose Monitoring Validated by Clinician Ratings," *J Diabetes Sci Technol* 2022.

```
GRI = (3.0 × VLow%) + (2.4 × Low%) + (1.6 × VHigh%) + (0.8 × High%)

Where:
  VLow%  = % time < 54 mg/dL
  Low%   = % time 54-<70 mg/dL
  High%  = % time >180-250 mg/dL
  VHigh% = % time >250 mg/dL

Score range: 0 (perfect) to 100 (theoretically possible)

Also compute the two component scores:
  Hypo Component = (3.0 × VLow%) + (2.4 × Low%)  — max 20
  Hyper Component = (1.6 × VHigh%) + (0.8 × High%) — max 80

GRI Grid Zone:
  Zone A (Green):  Best glycemia
  Zone B (Yellow): Improved glycemia needed
  Zone C (Orange): Suboptimal
  Zone D (Red):    Poor glycemia
  Zone E (Dark Red): Very poor
```

> [!NOTE]
> The PRD formula is correct. The weights reflect clinician judgment: severe hypo (×3.0) is weighted most heavily, then mild hypo (×2.4), then severe hyper (×1.6), then mild hyper (×0.8). This aligns with clinical priorities — hypoglycemia is more immediately dangerous.

✅ **Verified**: Formula confirmed against Klonoff 2022 and ADCES guidelines.

---

## 6. Insulin-on-Board (IOB) Model

### Source
OpenAPS oref0 exponential model. Source code: [`oref0/lib/iob/calculate.js`](https://github.com/openaps/oref0/blob/master/lib/iob/calculate.js). Based on Walsh/Driscoll pharmacokinetic data.

### 6.1 Insulin Activity Profiles

| Insulin Type | Curve | Peak (min) | DIA (min) | Examples |
|-------------|-------|-----------|-----------|----------|
| Rapid-Acting | `rapid-acting` | 75 | 300 (5h) | NovoRapid, Humalog, Apidra |
| Ultra-Rapid | `ultra-rapid` | 55 | 240 (4h) | Fiasp, Lyumjev |

### 6.2 Exponential IOB Formula (from oref0 source)

This is the actual formula from the OpenAPS oref0 source code:

```
Given:
  t    = minutes since bolus (minsAgo)
  td   = DIA in minutes (end = dia × 60)
  tp   = peak time in minutes

Derived constants:
  tau = tp × (1 - tp/td) / (1 - 2 × tp/td)     # time constant of exponential decay
  a   = 2 × tau / td                              # rise time factor
  S   = 1 / (1 - a + (1 + a) × exp(-td/tau))     # auxiliary scale factor

Activity (insulin used per minute):
  activity(t) = (S / tau²) × t × (1 - t/td) × exp(-t/tau)

IOB remaining (fraction of original dose):
  iob(t) = 1 - S × (1-a) × ((t²/(tau×td×(1-a)) - t/tau - 1) × exp(-t/tau) + 1)

For t >= td (DIA): activity = 0, iob = 0

Total IOB at current time:
  IOB_total = Σ dose_i × iob(minutes_since_dose_i)
  for all boluses where minutes_since_dose_i < DIA
```

### 6.3 Python Implementation Pseudocode

```python
import math

def calc_iob_exponential(dose: float, mins_ago: float, 
                          dia_hours: float = 5.0, peak_min: float = 75) -> dict:
    """
    Calculate IOB contribution from a single bolus.
    Returns: {"iob": float, "activity": float}
    """
    end = dia_hours * 60  # DIA in minutes
    
    if mins_ago >= end or mins_ago < 0:
        return {"iob": 0.0, "activity": 0.0}
    
    tp = peak_min
    td = end
    
    tau = tp * (1 - tp / td) / (1 - 2 * tp / td)
    a = 2 * tau / td
    S = 1 / (1 - a + (1 + a) * math.exp(-td / tau))
    
    t = mins_ago
    activity = dose * (S / tau**2) * t * (1 - t/td) * math.exp(-t / tau)
    iob = dose * (1 - S * (1 - a) * (
        (t**2 / (tau * td * (1 - a)) - t/tau - 1) * math.exp(-t / tau) + 1
    ))
    
    return {"iob": iob, "activity": activity}

def calc_total_iob(boluses: list, current_time: datetime,
                    dia_hours: float = 5.0, peak_min: float = 75) -> float:
    """Sum IOB from all recent boluses."""
    total_iob = 0.0
    for bolus in boluses:
        mins_ago = (current_time - bolus["time"]).total_seconds() / 60
        result = calc_iob_exponential(bolus["units"], mins_ago, dia_hours, peak_min)
        total_iob += result["iob"]
    return total_iob
```

### 6.4 Key Properties to Verify

- At t=0: IOB ≈ dose (full bolus still active)
- At t=peak: activity is at maximum
- At t=DIA: IOB ≈ 0 (fully absorbed)
- IOB curve is monotonically decreasing after peak
- Activity curve rises, peaks, then decays

✅ **Verified**: Formula extracted directly from OpenAPS oref0 source code on GitHub.

---

## 7. Carbs-on-Board (COB) Model

### Source
OpenAPS oref0 multi-rate absorption model. [oref0 documentation](https://openaps.readthedocs.io/en/latest/docs/While%20You%20Wait%20For%20Gear/understanding-insulin-on-board-calculations.html).

### 7.1 Simplified COB Model (for initial implementation)

```
For each carb entry:
  Absorption is modeled as linear decay over absorption_time.
  
  COB(t) = carbs × max(0, 1 - elapsed_minutes / absorption_time)
  
  Where absorption_time depends on carb type:
    Fast  (fruit, juice, sugar):     90 minutes
    Medium (bread, rice, pasta):     180 minutes (3h) — default
    Slow  (pizza, fat-heavy meals):  300 minutes (5h)

Total COB = Σ COB_i(t) for all active carb entries
```

### 7.2 Advanced COB Model (oref0-style)

```
OpenAPS oref0 uses a dynamic model based on observed BG deviations:

1. Initial absorption time:
   - Meals ≤ 60g: 3 hours (180 min)
   - Meals ≥ 90g: 4.5 hours (270 min) for first 90g

2. Min carb absorption rate:
   min_5m_carbimpact = 8 mg/dL per 5 min
   This translates to ~24g/hr at CSF of 4 mg/dL/g
   
   CSF (Carb Sensitivity Factor) = ISF / IC
   Where ISF = Insulin Sensitivity Factor, IC = Insulin-to-Carb ratio

3. Dynamic adjustment:
   - Monitor actual BG rise vs expected from carbs
   - If actual rise < expected → slow down absorption estimate
   - If actual rise > expected → speed up or flag unannounced meal

4. Triangular absorption curve:
   - Absorption rate increases linearly from start to peak
   - Peak at approximately halfway through absorption time
   - Decreases linearly from peak to zero at end of absorption
```

### 7.3 Implementation Strategy

**Phase 1**: Implement the simplified linear decay model. This is sufficient for dashboard display and basic analytics.

**Phase 2**: Implement the dynamic absorption model once we have real-time BG data flowing. This requires ISF and IC settings from the user's pump profile.

---

## 8. Ambulatory Glucose Profile (AGP)

### Source
International consensus on AGP standardization. Bergenstal et al., "Recommendations for standardizing glucose reporting and analysis to optimize clinical decision making in diabetes," *Diabetes Technology & Therapeutics* 2013.

### 8.1 Calculation Method

```
Input: 14 days of CGM data (minimum, ≥70% sensor wear)
Output: Percentile curves over a 24-hour period

Algorithm:
1. Normalize all readings to time-of-day (00:00–23:55)
2. Group readings into time bins (typically 15 or 30 min bins)
   - For 5-min CGM data into 30-min bins: group 6 readings per bin
   - 48 bins for 30-min resolution, 96 bins for 15-min
3. For each bin, calculate:
   - p5  (5th percentile)   — outer lower band
   - p25 (25th percentile)  — inner lower band (Q1)
   - p50 (50th percentile)  — median line (bold)
   - p75 (75th percentile)  — inner upper band (Q3)
   - p95 (95th percentile)  — outer upper band

Display layers (back to front):
  1. Light shaded area: p5 to p95 (90% of readings)
  2. Dark shaded area: p25 to p75 (IQR, 50% of readings)
  3. Bold median line: p50
  4. Target range band: 70–180 mg/dL (green background)

Pseudocode:
def calculate_agp(readings_with_timestamps, bin_minutes=30):
    bins = defaultdict(list)
    
    for reading in readings_with_timestamps:
        time_of_day = reading.timestamp.time()
        bin_index = (time_of_day.hour * 60 + time_of_day.minute) // bin_minutes
        bins[bin_index].append(reading.value)
    
    agp_data = []
    for bin_idx in sorted(bins.keys()):
        values = sorted(bins[bin_idx])
        agp_data.append({
            "time": bin_idx * bin_minutes,  # minutes since midnight
            "p5":  percentile(values, 5),
            "p25": percentile(values, 25),
            "p50": percentile(values, 50),
            "p75": percentile(values, 75),
            "p95": percentile(values, 95),
            "count": len(values),
        })
    
    return agp_data
```

### 8.2 AGP Interpretation Guidelines

- **Flat median** with tight IQR → excellent, consistent control
- **Wide IQR** at certain times → variable glucose at those times (investigate causes)
- **Rising median** in early morning → dawn phenomenon
- **Post-meal spikes** visible as peaks after typical meal times

---

## 9. Pattern Detection & Anomaly Analysis

### 9.1 Dawn Phenomenon Detection

```
Criteria (per Battelino/clinical practice):
  - BG rise > 30 mg/dL between 04:00–08:00
  - No carb entries or boluses during that window
  - Occurs on > 50% of analyzed days
  - Statistical test: paired t-test comparing 04:00 BG vs 08:00 BG

Algorithm:
def detect_dawn_phenomenon(data, min_days=7):
    dawn_events = 0
    valid_days = 0
    
    for each day:
        bg_4am = get_reading_at(day, 04:00, tolerance=15min)
        bg_8am = get_reading_at(day, 08:00, tolerance=15min)
        
        if bg_4am is None or bg_8am is None:
            continue
        
        has_carbs = any carb entry between 04:00–08:00
        has_bolus = any bolus between 04:00–08:00
        
        if not has_carbs and not has_bolus:
            valid_days += 1
            if (bg_8am - bg_4am) > 30:
                dawn_events += 1
    
    if valid_days >= min_days:
        frequency = dawn_events / valid_days
        detected = frequency > 0.50
        return {
            "detected": detected,
            "frequency": frequency,
            "avg_rise": mean of (bg_8am - bg_4am) for dawn event days,
            "confidence": "high" if valid_days >= 14 else "medium",
        }
```

### 9.2 Post-Meal Spike Detection

```
Criteria:
  - Peak BG > 180 mg/dL within 2h of a carb/bolus entry
  - Rise > 50 mg/dL from pre-meal baseline

Algorithm:
def detect_post_meal_spikes(data):
    for each meal_event (carb entry with timestamp):
        pre_meal_bg = reading closest to meal_time (within -15 to 0 min)
        
        # Find peak BG in the 2 hours after meal
        post_meal_readings = readings between meal_time and meal_time + 2h
        peak_bg = max(post_meal_readings)
        peak_time = timestamp of peak_bg
        
        rise = peak_bg - pre_meal_bg
        
        if peak_bg > 180 and rise > 50:
            spike = {
                "meal_time": meal_time,
                "pre_meal_bg": pre_meal_bg,
                "peak_bg": peak_bg,
                "rise": rise,
                "time_to_peak": peak_time - meal_time (in minutes),
                "carbs": meal_carbs,
                "bolus": associated_bolus_units,
            }
```

### 9.3 Nocturnal Hypoglycemia Detection

```
Criteria:
  - BG < 70 mg/dL between 00:00–06:00
  - Occurs on > 2 nights per 14-day period

Algorithm:
  For each night, check if any reading between 00:00–06:00 is < 70
  Track: frequency, duration, nadir (lowest value), recovery time
```

### 9.4 Unannounced Meal Detection

```
Criteria:
  - Rate of rise > 2 mg/dL/min sustained for > 15 minutes
  - No carb entry within ±30 minutes of the rise start
  - No correction bolus that could explain the rise

Estimated missing carbs:
  estimated_carbs = (peak_BG - baseline_BG) / ISF × IC_ratio
  Where ISF and IC come from the user's pump profile
```

### 9.5 Compression Low Detection (during sleep)

```
Criteria:
  - During sleep hours (typically 22:00–07:00)
  - Rapid BG drop (> 3 mg/dL/min)
  - Followed by rapid recovery (> 2 mg/dL/min rise)
  - Nadir may be < 54 but total event duration < 30 minutes
  - These are artifact false lows from pressure on sensor
```

---

## 10. Pump Settings Advisor

### Sources
- Walsh, "Pumping Insulin" methodology
- Scheiner, "Think Like a Pancreas" algorithms
- OpenAPS autotune algorithm

### 10.1 IC Ratio Analysis

```
For each meal bolus event:
1. Find pre-meal BG (reading closest to bolus time, within -15 to 0 min)
2. Find 3-hour post-meal BG
3. Calculate actual BG change: post_meal_bg - pre_meal_bg
4. Calculate expected correction: -(bolus_units × ISF) if there was a correction component
5. Calculate carb impact: actual_bg_change + (bolus_units × ISF)
6. If carb_impact / carbs_eaten significantly differs from current IC:
   → This meal's effective IC ≠ current IC setting

Group by time period:
  - Breakfast (06:00–10:00)
  - Lunch (11:00–14:00)  
  - Dinner (17:00–21:00)
  - Snacks (other times)

Safety: suggest changes of no more than 10-20% at a time
```

### 10.2 ISF (Insulin Sensitivity Factor) Analysis

```
Find "correction-only" events:
  - Bolus given without any carb entry within ±2 hours
  - Wait 3-4 hours for full insulin action
  
Actual ISF = (pre_correction_BG - post_correction_BG) / bolus_units

Compare to current ISF setting.
Also validate against 1800 rule: ISF ≈ 1800 / TDD (for rapid-acting)
  Where TDD = Total Daily Dose (average)

Group by time period (ISF often varies by time of day).
```

### 10.3 Basal Rate Analysis

```
Find fasting periods:
  - No carbs for ≥ 4 hours
  - No boluses for ≥ 4 hours (except basal)
  
During fasting, BG should remain stable (~constant):
  - If BG rises → basal too low for that time period
  - If BG drops → basal too high for that time period

Analyze by hourly time blocks.
Track: average BG drift rate (mg/dL/hour) during fasting.

Target: BG change < ±15 mg/dL over 4 fasting hours
```

---

## 11. Daily Aggregate Metrics

### 11.1 Daily Totals

```
For each day:
  total_daily_insulin = sum of all boluses + sum of all basal
  total_daily_bolus = sum of all bolus insulin
  total_daily_basal = sum of all basal insulin
  total_daily_carbs = sum of all carb entries
  bolus_count = count of boluses
  
  basal_bolus_ratio = total_daily_basal / total_daily_insulin
  # Typical target: 40-60% basal
  
  TDD (Total Daily Dose) = total_daily_insulin
```

### 11.2 Event Counts

```
  low_events = count of distinct hypo episodes (BG < 70 for ≥ 15 min)
  high_events = count of distinct hyper episodes (BG > 250 for ≥ 15 min)
  
  # "Distinct" = separated by ≥ 30 minutes of readings outside the threshold
```

---

## 12. Implementation Order & Dependencies

### Phase 1: Core Metrics Engine (No dependencies)

| Priority | Metric | Dependencies | Estimated Effort |
|----------|--------|-------------|-----------------|
| 1 | Glucose Classification (5-zone) | None | 1h |
| 2 | TIR/TBR/TAR | Classification | 1h |
| 3 | Mean, Median, SD, CV | None | 1h |
| 4 | GMI, eA1C | Mean | 0.5h |
| 5 | Sensor Usage % | Timestamps | 0.5h |
| 6 | J-Index | Mean, SD | 0.5h |

### Phase 2: Advanced Variability Metrics

| Priority | Metric | Dependencies | Estimated Effort |
|----------|--------|-------------|-----------------|
| 7 | MAGE | Readings array | 2h |
| 8 | MODD | Timestamped readings | 1.5h |
| 9 | CONGA-n | Timestamped readings | 1.5h |
| 10 | LBGI/HBGI | Readings array | 1h |
| 11 | ADRR | Daily LBGI/HBGI | 1h |
| 12 | GRI | TIR zones | 0.5h |

### Phase 3: Active Insulin/Carb Models

| Priority | Metric | Dependencies | Estimated Effort |
|----------|--------|-------------|-----------------|
| 13 | IOB (oref0 exponential) | Bolus data + insulin profile | 3h |
| 14 | COB (simplified) | Carb entries | 2h |
| 15 | COB (advanced/dynamic) | COB simple + live BG | 4h |

### Phase 4: AGP & Visualization Data

| Priority | Metric | Dependencies | Estimated Effort |
|----------|--------|-------------|-----------------|
| 16 | AGP percentiles | 14-day timestamped data | 2h |
| 17 | Daily aggregates/totals | Bolus + carb + basal data | 1.5h |
| 18 | Event counts (hypo/hyper) | Classified readings | 1h |

### Phase 5: Pattern Detection

| Priority | Metric | Dependencies | Estimated Effort |
|----------|--------|-------------|-----------------|
| 19 | Dawn phenomenon | Timestamped BG + treatments | 2h |
| 20 | Post-meal spike detection | BG + carb/bolus events | 2h |
| 21 | Nocturnal hypo detection | Timestamped BG | 1h |
| 22 | Unannounced meal detection | BG + rate of change + treatments | 2h |
| 23 | Compression low detection | BG + rate of change + time | 1h |

### Phase 6: Pump Settings Advisor

| Priority | Metric | Dependencies | Estimated Effort |
|----------|--------|-------------|-----------------|
| 24 | IC ratio analysis | Meal events + BG + profile | 4h |
| 25 | ISF analysis | Correction events + BG + profile | 3h |
| 26 | Basal rate analysis | Fasting periods + BG + profile | 3h |

---

## 13. Verification Matrix

Every metric must be verified with the following test strategy:

| Test Type | Description |
|-----------|------------|
| **Boundary tests** | Edge cases at range boundaries (e.g., BG=70 is in-range, BG=69 is low) |
| **Known-value tests** | Input known values, verify output matches hand calculation |
| **Empty input** | All functions handle empty/None input gracefully |
| **Single value** | Functions work with a single reading |
| **All-same values** | SD=0, CV=0, MAGE=0 cases |
| **Clinical validation** | Compare against reference implementations (Nightscout, cgmquantify, iglu R package) |

### Key Test Cases (from PRD)

```
# TIR boundaries
calculate_tir([70])  → in_range = 100.0%
calculate_tir([180]) → in_range = 100.0%
calculate_tir([69])  → in_range = 0.0%, low = 100.0%
calculate_tir([181]) → in_range = 0.0%, high = 100.0%
calculate_tir([])    → None

# GMI
calculate_gmi(150) → pytest.approx(6.898, abs=0.001)

# GRI
calculate_gri(0, 0, 0, 0) → 0.0
calculate_gri(2, 5, 10, 3) → 3.0×2 + 2.4×5 + 0.8×10 + 1.6×3 = 26.6

# IOB
iob at t=0 ≈ full dose
iob at t=DIA → approx 0
iob(t=0) > iob(t=60) > iob(t=180)

# COB
cob with no meals → 0
cob with fresh meal → full carbs
cob after absorption_time → 0
```

---

> [!CAUTION]
> **Clinical Disclaimer**: GlucoVision is a data analytics and visualization tool. It does NOT provide medical advice. All pump setting suggestions are informational only and must be reviewed by a qualified endocrinologist before implementation. Never change insulin delivery settings without professional medical guidance.
