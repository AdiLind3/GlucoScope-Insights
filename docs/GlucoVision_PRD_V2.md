# GlucoVision v2.0 - Product Requirements Document

**A Next-Generation Nightscout Alternative with AI-Powered Glucose Prediction & Pump Settings Optimization**

- **Version:** 2.1 (v2.0 + Addendum merged)
- **Date:** March 2026
- **Target Device:** Tandem t:slim X2 + Dexcom G6/G7 CGM
- **Architecture:** React + FastAPI + PyTorch + Azure Cloud + Redis
- **ML Models:** Gluformer-tiny, GluPredKit (LSTM), Ridge/RF baseline + Personal Fine-Tuning
- **Hardware Target:** Intel i7 / 16GB RAM (CPU-only inference)
- **Status:** Planning - Ready for Implementation

---

## Table of Contents

1. Executive Summary
2. Clinical Framework (Source of Truth)
3. Data Integration Architecture
4. ML Glucose Prediction Engine
5. Anomaly Detection & Root Cause Analysis
6. Meal Photo Carb Estimation & Settings Advisor
7. Live Dashboard & Real-Time Features
8. Complete Metrics Specification
9. Implementation Roadmap
10. Technical Architecture
11. Infrastructure: Redis, Rate Limiting & Hardware Profile
12. Test-Driven Development

---

## 1. Executive Summary

GlucoVision v2.0 is a comprehensive diabetes data intelligence platform designed to replace and surpass Nightscout as the primary tool for Type 1 Diabetes (T1D) management. While Nightscout pioneered remote CGM monitoring, its visualization capabilities, analytics depth, and user experience have not kept pace with modern expectations.

GlucoVision addresses this gap with six transformative capabilities:

| # | Capability | Description |
|---|---|---|
| 1 | AI Glucose Prediction | 15/60/180 minute forecasting using Gluformer transformer, LSTM, and ensemble models with uncertainty quantification |
| 2 | Meal Photo -> Carbs | Take a photo of food on mobile, get AI-estimated carb count instantly via Claude/GPT-4 Vision |
| 3 | Anomaly Detection | Identify root causes of highs/lows, detect unannounced meals, find pattern anomalies automatically |
| 4 | Settings Advisor | Analyze data to suggest IC ratio, ISF, and basal rate changes based on Pumping Insulin + OpenAPS autotune methodology |
| 5 | Live Dashboard | AndroidAPS-style real-time view (BG + IOB + COB + basal + predictions) with beautiful modern design |
| 6 | Cloud-Hybrid | Local-first processing with optional Azure cloud for data backup, serverless ML inference, and multi-device sync |

---

## 2. Clinical Framework (Source of Truth)

All metrics and calculations follow published clinical standards.

### 2.1 Glucose Ranges - International Consensus on TIR

Source: Battelino et al., "Clinical Targets for Continuous Glucose Monitoring Data Interpretation," Diabetes Care 2019; ADA Standards of Care 2025.

| Zone | Range (mg/dL) | Target | Color Code | Clinical Significance |
|---|---|---|---|---|
| Very Low (Urgent) | < 54 | < 1% | #991B1B - Dark Red | Severe hypoglycemia risk |
| Low | 54-70 | < 4% | #DC2626 - Red | Hypoglycemia |
| In Range (Target) | 70-180 | > 70% | #059669 - Green | Optimal glycemic control |
| High | 180-250 | < 25% | #F59E0B - Amber | Hyperglycemia |
| Very High (Urgent) | > 250 | < 5% | #EA580C - Orange | Severe hyperglycemia risk |

### 2.2 Core Metric Formulas

| Metric | Formula | Source |
|---|---|---|
| GMI (%) | 3.31 + 0.02392 x mean_glucose_mg/dL | Bergenstal et al., 2018 |
| eA1C (%) | (46.7 + mean_glucose) / 28.7 | Nathan et al., ADAG 2008 |
| CV (%) | (SD / Mean) x 100; Target < 36% | Monnier et al. |
| MAGE | Mean of \|excursions\| > 1 SD | Service et al., 1970 |
| GRI | (3.0 x VLow%) + (2.4 x Low%) + (1.6 x VHigh%) + (0.8 x High%) | Klonoff et al., 2023 |
| LBGI | Mean of rl(BG)^2 where rl = max(0, 1.509 x (ln(BG)^1.084 - 5.381)) | Kovatchev et al., 2006 |
| HBGI | Mean of rh(BG)^2 where rh = max(0, 1.509 x (ln(BG)^1.084 - 5.381)) | Kovatchev et al., 2006 |
| ADRR | Mean of daily (max LBGI + max HBGI) | Kovatchev et al., 2006 |
| MODD | Mean \|BG(t) - BG(t-24h)\| for matching times | Molnar et al., 1972 |
| CONGA-n | SD of (BG(t) - BG(t-n_hours)) | McDonnell et al., 2005 |
| J-Index | 0.001 x (Mean + SD)^2 | Wojcicki, 1995 |
| IOB | Sum of insulin_dose x activity(t), oref0 exponential model | OpenAPS oref0 (Walsh/Driscoll) |
| COB | Sum of carbs x (1 - absorbed(t)), multi-rate absorption | OpenAPS oref0 |

### 2.3 Insulin Activity Profiles

Based on OpenAPS oref0 exponential model (Walsh/Driscoll pharmacokinetic data).

| Insulin Type | Onset | Peak | DIA | Examples |
|---|---|---|---|---|
| Rapid-Acting | 10 min | 75 min | 300 min (5h) | NovoRapid, Humalog |
| Ultra-Rapid | 5 min | 55 min | 240 min (4h) | Fiasp, Lyumjev |

### 2.4 Pattern Classification Reference

| Pattern | Detection Criteria | Statistical Test |
|---|---|---|
| Dawn Phenomenon | BG rise 4-8 AM > 30 mg/dL on > 50% of days, without food intake | Paired t-test |
| Post-Meal Spike | Peak BG > 180 within 2h of meal, rise > 50 mg/dL from pre-meal | Per-meal analysis |
| Nocturnal Hypo | BG < 70 between 00:00-06:00 on > 2 nights per 14 days | Frequency analysis |
| Insulin Stacking | Correction bolus given within DIA of previous bolus, IOB > 50% of correction | IOB overlap calc |
| Rebound Hyperglycemia | BG < 70 followed by BG > 250 within 4 hours (Somogyi effect) | Sequence analysis |
| Unannounced Meal | BG rise > 2 mg/dL/min for >15 min without carb entry or correction bolus | Rate of change |
| Site Degradation | Progressive BG increase over 2-3 day infusion set life with increasing basals | Trend regression |

---

## 3. Data Integration Architecture

### 3.1 Tandem t:slim X2 Integration via tconnectsync

Primary data source. Uses the `tconnectsync` open-source library (by jwoglom) to query Tandem Source (formerly t:connect) undocumented APIs.

- Runs as a background sync process every 5 minutes
- Data synced: Basal (segments + temp basals + suspends), Bolus (standard + extended + auto-correction), Control-IQ events (auto-suspend, auto-correction, sleep/exercise mode), Profiles (IC ratios, ISF, basal segments per time block), CGM readings from pump (optional fallback)

### 3.2 Nightscout Bridge (Alternative)

Connects via Nightscout REST API v1 endpoints:
- `/api/v1/entries.json` - CGM data as SGV
- `/api/v1/treatments.json` - boluses, carbs, temp basals, notes
- `/api/v1/profile/current` - active pump profile
- `/api/v1/devicestatus.json` - pump status, IOB, COB

### 3.3 CSV Upload (Universal Fallback)

Supports direct CSV uploads from: Tandem t:connect/Source exports, Dexcom Clarity exports, FreeStyle Libre/LibreLink exports, xDrip+ exports, Nightscout data exports, Tidepool exports, and generic CSV with manual column mapping.

---

## 4. ML Glucose Prediction Engine

GlucoVision implements a tiered prediction system that adapts to available hardware.

### 4.1 Model Comparison & Hardware Requirements

| Model | Framework | RAM | GPU | RMSE @30m | Notes |
|---|---|---|---|---|---|
| Ridge + RF | scikit-learn | < 100 MB | Not needed | ~18-22 | Tier 1: runs on ANY laptop. Best baseline. |
| LSTM (GluPredKit) | PyTorch / TF | 1-2 GB | Optional | ~15-19 | Tier 2: needs 8GB+ RAM. Transfer learning from public datasets. |
| Gluformer-tiny | HuggingFace | 2-4 GB | Not needed | ~14-17 | Tier 3: Transformer with uncertainty. From njeffrie/Gluformer-tiny. |
| Azure Function | Serverless | Cloud | Cloud | Same | Deploy any model as serverless function. ~$0.20/month. |

### 4.2 Ensemble Strategy

All available models run in parallel. Predictions are weighted by recent accuracy (exponential moving average of RMSE over last 7 days). The ensemble outputs a central prediction plus confidence bands derived from model disagreement and Gluformer uncertainty (log_var).

Predictions shown at 15-minute, 60-minute, and 180-minute horizons with color-coded risk zones.

### 4.3 Open-Source Ecosystem Integration

- **GluPredKit** (replicahealth/GluPredKit): Published in JOSS 2024. Standardized BG prediction pipeline with built-in parsers for Nightscout, OpenAPS, Tidepool, and Ohio T1DM datasets. Includes Ridge, Random Forest, and LSTM model implementations.
- **Gluformer** (mrsergazinov/gluformer): Transformer-based model with uncertainty quantification. The Gluformer-tiny variant on HuggingFace runs on CPU with 2-4GB RAM.
- Additional references: GlucoBench (curated CGM datasets), ReplayBG (digital twin simulator), CGMformer (foundation model pretrained on 58,847 subjects), AttenGluco (multimodal transformer).

### 4.4 What Makes Each Model Different (v2.1)

The three models are NOT redundant - each uses a fundamentally different approach, and their errors are uncorrelated. Combining them (ensemble) produces better predictions than any single model.

| | Ridge + Random Forest | LSTM (GluPredKit) | Gluformer-tiny |
|---|---|---|---|
| Learning approach | Statistical correlations between features at a single point in time | Sequential patterns - how the trajectory of glucose over time predicts the future | Attention-based - weighs all past readings simultaneously, finding long-range dependencies |
| Input | Feature vector: current BG, BG delta, IOB, COB, time of day, day of week | Time series: last 2-4 hours of BG values (~24-48 readings) | Time series: last 4-8 hours of BG values + timestamps |
| Best horizon | 15 min (short extrapolation) | 30-60 min (momentum and trends) | 60-180 min (complex patterns) |
| Unique output | Feature importance (which factor matters most right now) | Hidden state (captures current glucose "momentum") | Uncertainty estimate (log_var) - confidence score |
| Training speed (i7) | ~10 seconds | ~5-10 minutes | ~15-30 minutes |
| Inference speed | < 0.5s | 1-2s | 2-3s |

**User-facing display:** Show ONE prediction line (ensemble) with a confidence band (shaded area). Optionally show individual model predictions in an expandable "model details" section.

```python
def ensemble_predict(ridge_pred, lstm_pred, gluformer_pred, recent_rmse: dict):
    # Weight by inverse of recent RMSE squared - more accurate models get more influence
    weights = {m: 1.0 / (rmse ** 2) for m, rmse in recent_rmse.items()}
    total_w = sum(weights.values())
    prediction = (
        weights["ridge"] * ridge_pred +
        weights["lstm"] * lstm_pred +
        weights["gluformer"] * gluformer_pred
    ) / total_w
    model_std = np.std([ridge_pred, lstm_pred, gluformer_pred])
    gluformer_std = np.exp(gluformer_log_var / 2)
    confidence_band = max(model_std, gluformer_std) * 1.96  # 95% CI
    return prediction, confidence_band
```

### 4.5 Personal Fine-Tuning (v2.1)

All models improve when trained on YOUR personal CGM data. Data stays on your machine.

**Retrain schedule:**

| Model | Schedule | Data needed | Time on i7 |
|---|---|---|---|
| Ridge + RF | Every night at 3 AM | 30 days (~2000 readings min) | ~10 seconds |
| LSTM | Every Sunday at 3 AM | 90 days (~5000 readings min) | ~5-10 minutes |
| Gluformer-tiny | 1st of each month at 3 AM | 90 days (~10000 readings min) | ~15-30 minutes |

**Expected accuracy improvement over time:**

| Timeframe | RMSE Improvement vs Generic |
|---|---|
| Day 1 (no personal data) | Baseline |
| After 7 days | ~10% better |
| After 30 days | ~15-20% better |
| After 90 days | ~20-30% better |

Implementation uses `APScheduler` (`AsyncIOScheduler`). LSTM uses transfer learning (lr=0.0001 to avoid catastrophic forgetting). Gluformer fine-tunes only final attention layers + prediction head. After each retrain, evaluate on last 48h holdout and update ensemble weights automatically.

---

## 5. Anomaly Detection & Root Cause Analysis

### 5.1 Unannounced Meal Detection

Detects rapid glucose rises (> 2 mg/dL/min sustained for > 15 minutes) that lack a corresponding carb entry within a 30-minute window.

Estimates missing carbs: `estimated_carbs = (peak_BG - baseline_BG) / ISF x IC_ratio`

### 5.2 Root Cause Analysis Engine

**Hyperglycemia Root Causes:**

| Cause | Detection Logic |
|---|---|
| Missed/Late Bolus | Carb entry found without insulin bolus within +/-30 minutes |
| Insufficient Bolus | Post-meal BG > 180 despite bolus; IC ratio may be too high for that meal |
| Insulin Stacking | Rebound Hypo event (< 70) followed by hyper (> 250) within 4 hours - Somogyi effect |
| Site Degradation | Progressive BG increase over 2-3 day infusion set life with increasing basal needs |
| Dawn Phenomenon | Consistent 4-8 AM BG rise > 30 mg/dL without food intake on > 50% of days |
| Control-IQ Insufficient | Auto-correction boluses delivered but BG remains > 250 for > 2 hours |

**Hypoglycemia Root Causes:**

| Cause | Detection Logic |
|---|---|
| Over-bolusing | Post-meal BG < 70; IC ratio too aggressive for carbs consumed |
| Insulin Stacking | Multiple correction boluses within DIA window, total IOB exceeds correction need |
| ISF Too Aggressive | Correction bolus brings BG below 70; actual BG drop/unit > current ISF setting |
| Basal Too High | BG drifts below 70 during fasting periods (no carbs/boluses for 4+ hours) |
| Exercise-Related | BG drop > 50 mg/dL within 2 hours without insulin bolus |
| Compression Low | During sleep hours, rapid BG drop + rapid recovery suggesting sensor compression artifact |

---

## 6. Meal Photo Carb Estimation & Settings Advisor

### 6.1 Meal Photo -> Carb Estimation (v2.1 Revised)

Hybrid approach with three tiers based on connectivity and accuracy preference:

**Tier 1 - Local/Free (Moondream2 + USDA Database)**
- Model: `vikhyatk/moondream2` from HuggingFace (1.8B params, ~2GB RAM)
- Workflow: Photo -> Moondream2 identifies foods -> Look up in USDA FoodData Central (~500MB, downloadable) -> Sum carbs
- Accuracy: ~70-80% for common foods | Speed: 3-5s on i7 | Cost: Free, unlimited
- Best for: Offline use, no API dependency

**Tier 2 - Cloud/Accurate (Claude Sonnet or GPT-4o mini Vision)**
- Workflow: Photo -> Base64 encode -> API -> Structured JSON with foods, portions, carbs
- Accuracy: ~85-95% for common foods | Speed: 1-3s | Cost: GPT-4o mini ~$0.003/photo, Claude Sonnet ~$0.01/photo
- Prompt: identify each food item, estimate portions using plate as ~10 inch reference, return `{"items": [...], "total_carbs_g": N, "confidence": "high/medium/low"}`. Conservative estimates preferred (slightly overestimate for insulin safety).

**Tier 3 - Lightweight Alternative (YOLOv8-nano + USDA API)**
- YOLOv8-nano (6MB) fine-tuned on Food-101 (101 categories) + USDA FoodData Central API (free, unlimited)
- Accuracy: ~60-70% | Cost: Free

**Monthly cost at typical usage (Tier 2 cloud):**

| Usage | Total/Month |
|---|---|
| 5 photos/day (150/month) | ~$0.50 |
| 10 photos/day (300/month) | ~$1.00 |
| 20 photos/day (600/month) | ~$2.00 |

**User flow:**
1. Tap "Log Meal" -> camera opens or gallery picker
2. Show "Analyzing..." with skeleton loader
3. If offline or user prefers local -> Moondream2 (Tier 1)
4. If online and user prefers accuracy -> Cloud API (Tier 2)
5. Show detected foods with editable carb counts
6. User confirms/adjusts -> logs meal with total carbs + original photo

### 6.2 Pump Settings Advisor

Based on: Walsh's "Pumping Insulin," Scheiner's "Think Like a Pancreas," and the OpenAPS autotune algorithm.

| Setting | Analysis Method | Output |
|---|---|---|
| IC Ratio | For each meal bolus: compare pre-meal BG to 3-hour post-meal BG. Group by time of day. | Suggested IC per meal period with confidence and evidence |
| ISF | Find correction-only boluses (no carbs +/-2h). Calculate actual BG drop per unit. Compare to current ISF. Validate against 1800 rule (1800/TDD). | Suggested ISF per time block with actual vs expected correction data |
| Basal Rates | Find fasting periods (no carbs/boluses for 4+ hours). Track BG drift direction and magnitude. | Hourly basal rate suggestions with drift evidence and fasting period count |

> **Safety Warning:** Never change more than 10-20% at a time. Always consult your endocrinologist before making pump setting changes. GlucoVision provides suggestions, not medical advice.

---

## 7. Live Dashboard & Real-Time Features

### 7.1 AndroidAPS-Style Live View

A real-time dashboard inspired by the AndroidAPS main screen with modern design:
- Current glucose value with large typography, trend arrow, rate of change
- 3-hour history trace extending into a 60-minute prediction band with confidence interval
- IOB with animated decay curve
- COB with absorption progress
- Current basal rate with temp basal indicators
- Glucose prediction at 15/60 min
- Data updates via WebSocket with < 5 second latency
- Background card border color reflects current glucose zone

### 7.2 Mobile-First Design & Full PWA (v2.1)

- Single-column layout on mobile with bottom tab navigation
- Touch-friendly controls with minimum 44px tap targets
- Camera access for meal photos via `navigator.mediaDevices.getUserMedia`
- PWA with full service worker, manifest, push notifications, and share target

**Service worker strategy:**
- Static assets: Cache-first (pre-cached on install)
- API GET requests: Network-first with offline fallback to cache
- API POST requests: Not cached

**Push notifications for glucose alerts:**
- BG < 70 for > 10 minutes (hypo alert)
- BG > 250 for > 30 minutes (hyper alert)
- Predicted hypo in < 45 minutes
- No CGM data for > 20 minutes (sensor alert)

**PWA manifest features:**
- Shortcuts: Live View, Log Meal, Dashboard
- Share target: Accepts shared meal photos directly from camera roll
- Display: standalone, portrait-primary, dark theme (#0A0A0F)
- Maskable icons for Android adaptive icons

**Mobile UX enhancements:**
- View Transitions API for smooth page transitions
- Pull-to-refresh on live view to force data sync
- Haptic feedback (`navigator.vibrate(50)`) on meal photo capture and bolus log
- Swipe left/right on daily view to change dates
- Bottom sheet modals for metric info, meal details, settings suggestions
- Skeleton screens while data loads (shaped like actual content)
- Optimistic UI: show meal log immediately, sync to backend in background

### 7.3 Azure Cloud Integration

| Service | Purpose |
|---|---|
| Azure Blob Storage | Automatic backup of all diabetes data. Encrypted at rest. Multi-device sync. |
| Azure Functions | Serverless ML inference (glucose prediction + meal photo analysis). ~$0.20/month. |
| Azure Table Storage | Lightweight NoSQL for device sync metadata and user settings. |
| CosmosDB (Optional) | Full cloud database for cloud-first architecture. MongoDB-compatible API. |

---

## 8. Complete Metrics Specification

### 8.1 Nightscout Parity Metrics (Must Match Exactly)

| Metric | Implementation Notes |
|---|---|
| TIR / TBR / TAR (5-zone) | Percentage of readings in each of 5 zones. Match Nightscout "Distribution" report exactly. |
| GMI and eA1C | GMI = 3.31 + 0.02392 x mean_glucose. eA1C = (46.7 + mean) / 28.7. Show both with confidence interval. |
| Mean, Median, StdDev, CV | Standard statistical measures. CV target < 36% = stable. Highlight if unstable. |
| Sensor Usage % | Percentage of time with valid CGM readings. Flag if < 70% (metrics unreliable). |
| Daily Totals | Total daily insulin (basal + bolus), total daily carbs, bolus count per day. |
| Basal/Bolus Ratio | Typical target 40-60% basal. Show ratio trend over time. |
| AGP Report (14-day) | Ambulatory Glucose Profile: median + IQR + p10/p90 bands by time of day. Clinical standard format. |
| Treatments Timeline | Bolus and carb events on glucose trace. Icons for different bolus types. |

### 8.2 Extended GlucoVision Metrics (NEW)

| Metric | Description |
|---|---|
| GRI (Glycemia Risk Index) | Newest composite metric (Klonoff 2023). Combines TBR + TAR into single risk score 0-100. |
| MAGE | Mean Amplitude of Glycemic Excursions. Measures excursion severity (Service 1970). |
| LBGI / HBGI / ADRR | Blood Glucose Risk Indices and Average Daily Risk Range (Kovatchev 2006). |
| MODD | Mean of Daily Differences. Day-to-day variability measure (Molnar 1972). |
| Time in Tight Range | 70-140 mg/dL - stricter target advocated by some endocrinologists. |
| Control-IQ Report | Auto-correction frequency, auto-suspend events, CIQ intervention success rate. |
| Site Performance | Does BG worsen over 3-day infusion set life? Performance degradation trend. |
| Prediction Accuracy | Real-time RMSE tracking of ML models vs actual glucose readings. |
| Settings Score | Composite score of how well current IC/ISF/Basal settings match observed data. |

### 8.3 Metric Info Buttons (v2.1)

Every metric card includes an info icon button. Tapping it opens a bottom sheet (mobile) or side panel (desktop) with:
- Metric name, abbreviation, and plain-English description
- Your current value with color indicator (green/amber/red vs target)
- Formula with variable explanations
- "What's good" range visual bar
- Clinical significance note
- Citable source (paper + year)

**TypeScript interface:**
```typescript
interface MetricInfo {
  name: string;
  abbreviation: string;
  description: string;
  formula: string;
  formula_explanation: string;
  good_range: { label: string; min?: number; max?: number; color: "green" | "amber" | "red" };
  why_it_matters: string;
  source: string;
  source_year: number;
}
```

Implemented for all 30+ metrics including: TIR, GMI, CV, GRI, MAGE, LBGI, HBGI, ADRR, MODD, CONGA, J-Index, Time in Tight Range, Sensor Usage, Basal/Bolus Ratio, Prediction Accuracy RMSE, Settings Score, Control-IQ Intervention Rate, Site Performance.

---

## 9. Implementation Roadmap

| Phase | Timeline | Hours (v2.1) | Key Deliverables |
|---|---|---|---|
| Phase 1 | Week 1-2 | ~34 hours | Data discovery, CSV parser, SQLite, Tandem tconnectsync integration, Nightscout bridge, React+FastAPI scaffold, **Redis setup, cache service, rate limiter middleware** |
| Phase 2 | Week 3-4 | ~46 hours | **TDD: write ALL metric tests first**, all Nightscout metrics + extended metrics (GRI, MAGE, LBGI), IOB/COB models, AGP engine, dashboard with charts, Control-IQ analysis, **metric info database + info button component** |
| Phase 3 | Week 5-6 | ~44 hours | Ridge/RF baseline, LSTM via GluPredKit, Gluformer-tiny transformer, ensemble predictions, anomaly detection + root cause analysis, Azure Functions, **hardware profile config, ML concurrency queue, personal fine-tuning pipeline, auto-retrain scheduler** |
| Phase 4 | Week 7-8 | ~42 hours | Live AndroidAPS-style view with WebSocket, meal logging, Azure Blob sync, **Moondream2 local vision, hybrid cloud/local meal estimation, full PWA (service worker, manifest, push notifications, share target)** |
| Phase 5 | Week 9-10 | ~32 hours | IC/ISF/Basal settings advisor (autotune methodology), pattern detection engine, AI insight generator, settings advisor UI, **TDD for settings analysis** |
| Phase 6 | Week 11-12 | ~28 hours | Heatmap calendar, box plots, PDF report for endocrinologist, dark/light theme, onboarding wizard, testing + documentation, **View Transitions API, skeleton screens, haptic feedback, install prompt** |

**Total estimated effort:** ~226 hours across 12 weeks (+40h from v2.0 due to Redis, TDD, fine-tuning, full PWA).

### 9.1 Build Order Within Each Phase (TDD)

For each phase:
1. Write tests for all features in that phase (they should all FAIL - red)
2. Implement the features
3. Run tests - they should all PASS (green)
4. Refactor if needed, re-run tests

---

## 10. Technical Architecture

| Layer | Technology | Rationale |
|---|---|---|
| Frontend | React 18, TypeScript, Vite | Modern SPA with hot reload. TypeScript for safety with medical calculations. |
| Styling | Tailwind CSS + shadcn/ui | Utility-first CSS. shadcn provides accessible, customizable components. |
| Charts | Recharts + D3.js | Recharts for standard charts, D3 for AGP/custom visualizations. |
| Backend | Python FastAPI | Async, fast, auto-generated OpenAPI docs. Native WebSocket support. |
| Database | SQLite (local) | Zero-config, file-based. Health data stays on device by default. |
| Data Processing | Pandas, NumPy, SciPy | Industry standard for time-series analysis and statistical computing. |
| ML: Classical | scikit-learn | Ridge, Random Forest, feature engineering. Lightweight, fast. |
| ML: Deep Learning | PyTorch, HuggingFace | LSTM training + Gluformer-tiny inference. Optional GPU acceleration. |
| ML: Framework | GluPredKit | Standardized BG prediction pipeline. Built-in Nightscout/OpenAPS parsers. |
| Vision AI | Claude API / GPT-4o | Best accuracy for food recognition + carb estimation from photos. |
| Pump Integration | tconnectsync | Open-source Tandem Source -> Nightscout sync tool (jwoglom). |
| Cloud | Azure (Blob, Functions, Table) | Enterprise-grade cloud. Functions for serverless ML. Blob for backup. |
| Real-time | WebSocket | Sub-5-second updates for live dashboard view. |
| Caching | Redis 7 (Docker) | Three-tier cache: hot (5min), warm (1h), cold (24h). 256MB capped. |
| Rate Limiting | slowapi + Redis | Per-endpoint limits, ML inference queue (max 1 concurrent). |
| Scheduling | APScheduler | Nightly/weekly/monthly model retraining at 3 AM. |
| Local Vision | Moondream2 (~2GB) | Free offline meal photo carb estimation. |

---

## 11. Infrastructure: Redis, Rate Limiting & Hardware Profile (v2.1)

### 11.1 Redis Caching - Three Tiers

Setup: `docker run -d --name glucovision-redis -p 6379:6379 redis:7-alpine --maxmemory 256mb --maxmemory-policy allkeys-lru`

Add to `requirements.txt`: `redis>=5.0.0`

| Tier | TTL | Contents | Key Pattern |
|---|---|---|---|
| Hot | 5 min | Live BG value, current IOB, current COB, trend arrow | `live:{metric}` |
| Warm | 1 hour | Dashboard metrics (TIR, GMI, CV), AGP data, chart data | `metrics:{period}:{metric_name}` |
| Cold | 24 hours | Parsed CSV data (by file hash), ML predictions, settings analysis | `parsed:{file_sha256}`, `pred:{model}:{horizon}:{date}` |

**Cache invalidation rules:**
1. New data upload -> invalidate all `metrics:*` keys overlapping the uploaded date range
2. New sync from Tandem/Nightscout -> invalidate `live:*` and affected `metrics:*`
3. Model retrain -> invalidate all `pred:{model}:*` keys
4. Settings change -> invalidate `analysis:settings:*`
5. Manual: `/api/cache/clear` endpoint for full flush

**Expected performance gains:**

| Operation | Without Cache | With Cache (hit) | Speedup |
|---|---|---|---|
| CSV parse (100K rows) | 2-5 sec | < 50 ms | 40-100x |
| TIR + all basic metrics | 500-800 ms | < 30 ms | 15-25x |
| AGP computation (14 days) | 1-3 sec | < 50 ms | 20-60x |
| ML prediction (ensemble) | 5-10 sec | < 50 ms | 100-200x |
| Dashboard load (all widgets) | 3-8 sec | < 200 ms | 15-40x |

### 11.2 Rate Limiting (slowapi)

| Endpoint Category | Rate Limit | Reason |
|---|---|---|
| `GET /api/live/*` | 60/min | WebSocket preferred, HTTP fallback generous |
| `GET /api/metrics/*` | 30/min | Cached, fast |
| `POST /api/upload` | 3/min | CPU-heavy CSV parsing |
| `POST /api/predict` | 10/min | ML inference, 1 concurrent max |
| `POST /api/meals/photo` | 5/min | API costs if using cloud vision |
| `GET /api/settings-advisor/*` | 5/min | Heavy analysis |
| `POST /api/cache/clear` | 1/min | Prevent abuse |
| `POST /api/retrain` | 1/hour | Very CPU intensive |

Uses Redis DB 1 for rate limit counters. ML inference protected by a Redis lock (max 1 concurrent, 30s TTL auto-release). If inference is running, return last cached prediction rather than queuing.

### 11.3 Hardware Profile (Intel i7 / 16GB RAM)

| Component | RAM Allocation | Notes |
|---|---|---|
| FastAPI backend | ~200 MB | Async, low CPU |
| Redis | 256 MB (capped) | Negligible CPU |
| SQLite | ~100 MB | I/O bound |
| Ridge + RF model | ~100 MB | < 0.5s inference, loaded at startup |
| LSTM model | ~1.5 GB | Lazy-loaded on first request |
| Gluformer-tiny | ~2.5 GB | Lazy-loaded on first request |
| Moondream2 (local vision) | ~2 GB | Lazy-loaded |
| React dev server / browser | ~500 MB | |
| **Total peak** | **~7.2 GB** | **Leaves ~8.8 GB free** |

**ML concurrency rules:**
- Max 1 ML inference at a time (Redis lock)
- Load Ridge/RF on startup (small). Lazy-load LSTM and Gluformer on first prediction request, keep in memory after.
- Training jobs run only during idle periods. Use `nice -n 19` for CPU scheduling on Linux.

---

## 12. Test-Driven Development (v2.1)

### 12.1 Philosophy

Write ALL metric tests BEFORE implementing the metrics. Tests define expected behavior. Implementation makes them pass.

Run: `pytest -v --tb=short --cov=app --cov-report=term-missing`

Add to `requirements.txt`:
```
pytest>=8.0
pytest-asyncio>=0.23
pytest-cov>=5.0
httpx>=0.27
```

### 12.2 Test File Structure

```
tests/
├── test_metrics_basic.py          # TIR, TBR, TAR, Mean, Median, SD, CV, sensor usage
├── test_metrics_advanced.py       # GMI, GRI, MAGE, LBGI, HBGI, ADRR, MODD, CONGA, J-Index
├── test_iob_cob.py                # IOB and COB calculations (oref0 model)
├── test_predictions.py            # ML model outputs, ensemble logic
├── test_anomaly_detection.py      # Unannounced meals, root cause analysis
├── test_settings_advisor.py       # IC, ISF, basal recommendations
├── test_parser.py                 # CSV parsing for all formats (Dexcom, Tandem, Libre)
├── test_cache.py                  # Redis caching behavior and invalidation
├── test_rate_limiter.py           # Rate limiting behavior
├── test_api_endpoints.py          # FastAPI integration tests
└── conftest.py                    # Shared fixtures (sample data generators)
```

### 12.3 Key Test Cases Reference

**TIR boundary tests (critical):**
- `calculate_tir([70])` must return `100.0` (70 is IN range)
- `calculate_tir([180])` must return `100.0` (180 is IN range)
- `calculate_tir([69])` must return `0.0` (69 is OUT of range)
- `calculate_tir([181])` must return `0.0` (181 is OUT of range)
- `calculate_tir([])` must return `None`

**GMI formula test:**
- `calculate_gmi(150)` must return `pytest.approx(6.898, abs=0.001)` [3.31 + 0.02392 x 150]

**GRI formula test:**
- All in range -> `calculate_gri(zones)` must return `0.0`
- `very_low=100` -> must return `300.0` (3.0 x 100)

**IOB tests:**
- No boluses -> `0.0`
- Bolus just given -> `pytest.approx(full_dose, rel=0.05)`
- Bolus > DIA ago -> `pytest.approx(0.0, abs=0.01)`

**COB tests:**
- No meals -> `0.0`
- Meal just eaten -> `pytest.approx(full_carbs, rel=0.05)`
- Meal > absorption time ago -> `pytest.approx(0.0, abs=1)`

---

## Project Structure (from PRD)

```
glucovision/
├── frontend/                    # React 18 + TypeScript + Vite
│   ├── src/
│   │   ├── components/
│   │   │   ├── MetricInfoButton.tsx  # Info icon -> bottom sheet with formula + source
│   │   │   └── ...
│   │   ├── data/
│   │   │   └── metricInfo.ts    # MetricInfo database for all 30+ metrics
│   │   ├── pages/               # Dashboard, Live, History, Settings, Meals
│   │   ├── hooks/
│   │   └── lib/
│   ├── public/
│   │   ├── manifest.json        # Full PWA manifest (shortcuts, share target)
│   │   ├── sw.js                # Service worker (cache-first assets, network-first API)
│   │   └── icons/               # 72/96/128/192/512 + maskable
│   └── index.html
├── src/                         # FastAPI backend (app/)
│   ├── api/
│   │   ├── routes/              # glucose, predictions, meals, settings, cache
│   │   └── main.py
│   ├── middleware/
│   │   └── rate_limiter.py      # slowapi + Redis rate limiting
│   ├── models/                  # Pydantic + SQLAlchemy models
│   ├── services/
│   │   ├── cache.py             # Redis CacheService + @cached decorator
│   │   ├── csv_parser.py        # Dexcom, Tandem, Libre, xDrip CSV formats
│   │   ├── tconnectsync.py      # Tandem Source API integration
│   │   ├── metrics/             # GMI, GRI, MAGE, IOB/COB, AGP etc.
│   │   ├── ml/
│   │   │   ├── ridge_rf.py      # Ridge + Random Forest (loads at startup)
│   │   │   ├── lstm.py          # GluPredKit LSTM (lazy-loaded)
│   │   │   ├── gluformer.py     # Gluformer-tiny (lazy-loaded)
│   │   │   ├── ensemble.py      # Weighted ensemble + confidence bands
│   │   │   └── auto_retrain.py  # APScheduler nightly/weekly/monthly retraining
│   │   ├── vision/
│   │   │   ├── moondream.py     # Local Moondream2 meal photo analysis
│   │   │   └── cloud_vision.py  # Claude/GPT-4o vision API fallback
│   │   ├── anomaly/             # Pattern detection, root cause analysis
│   │   └── settings_advisor.py  # IC/ISF/Basal autotune methodology
│   ├── database/                # SQLite + SQLAlchemy ORM
│   └── config.py                # Hardware profile, feature flags
├── tests/
│   ├── test_metrics_basic.py
│   ├── test_metrics_advanced.py
│   ├── test_iob_cob.py
│   ├── test_predictions.py
│   ├── test_anomaly_detection.py
│   ├── test_settings_advisor.py
│   ├── test_parser.py
│   ├── test_cache.py
│   ├── test_rate_limiter.py
│   ├── test_api_endpoints.py
│   └── conftest.py
├── docs/
│   ├── GlucoVision_PRD_V2.md    # This file (v2.0 + v2.1 merged)
│   └── setup_docs/
├── requirements.txt
├── requirements-dev.txt
└── .claude/
    └── CLAUDE.md
```

---

> **IMPORTANT DISCLAIMER**
>
> GlucoVision is a data analytics and visualization tool. It does NOT provide medical advice.
> All pump setting suggestions are informational only and must be reviewed by a qualified
> endocrinologist before implementation. Never change insulin delivery settings without
> professional medical guidance. This software is provided as-is, without warranty.

---

*GlucoVision v2.0 - Built for the T1D community - "We Are Not Waiting"*
