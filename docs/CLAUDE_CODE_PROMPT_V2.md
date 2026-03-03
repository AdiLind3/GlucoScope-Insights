# 🩸 GlucoVision v2.0 — Claude Code Master Prompt
## A Next-Generation Nightscout Alternative with AI-Powered Glucose Prediction

> **IMPORTANT**: Copy this entire document into Claude Code to bootstrap the project.
> Place your CSV file(s) in a `data/` folder before starting.

---

## CONTEXT

You are building **GlucoVision** — a next-generation, open-source diabetes data intelligence platform that serves as a **Nightscout alternative** with vastly superior analytics, ML-powered glucose prediction, and a beautiful modern UI. The user has Type 1 Diabetes and uses a **Tandem t:slim X2 insulin pump** with a **Dexcom CGM**.

### Target Hardware
- **CPU**: Intel Core i7 (exact gen TBD)
- **RAM**: 16 GB
- **GPU**: None (CPU-only inference)
- This means we can comfortably run ALL ML tiers (Ridge/RF, LSTM, Gluformer-tiny) locally. Budget RAM: ~4GB for ML models, ~2GB for Redis, ~10GB for OS + app.

### What makes this different from Nightscout:
1. **Beautiful, modern UI** — Dark-mode-first design that looks like a premium health app, not a 2014 clinical tool
2. **AI-powered glucose prediction** — 15/60/180 minute forecasting using transformer models (3 models, all predicting glucose, weighted by accuracy)
3. **Meal photo → carb estimation** — Hybrid approach: local YOLOv8-nano + USDA API (free), or cloud GPT-4o-mini ($0.003/photo)
4. **Anomaly detection** — Automatically find root causes of highs/lows and unannounced meals
5. **Pump settings advisor** — Suggest IC ratio, ISF, and basal rate changes from data analysis
6. **Near-real-time dashboard** — Like AndroidAPS main screen but much more beautiful
7. **Cloud-hybrid architecture** — Local processing + Redis caching + Azure for data sync and serverless functions
8. **Redis caching layer** — Dramatically reduce repeated computation and API costs
9. **Rate limiting** — Protect CPU/memory/API budgets with configurable limits
10. **Personal model fine-tuning** — Transfer learning on YOUR glucose data for more accurate predictions
11. **Full PWA** — Installable, offline-capable, push notifications, splash screen
12. **TDD methodology** — Tests written BEFORE implementation for every metric and calculation

---

## STEP 0: DATA DISCOVERY (RUN THIS FIRST!)

Before building anything, understand the data. Run this comprehensive discovery script:

```python
#!/usr/bin/env python3
"""GlucoVision Data Discovery — Run this FIRST to understand CSV contents."""
import pandas as pd
import numpy as np
import json
import sys
from pathlib import Path
from datetime import datetime

def discover():
    csv_files = list(Path('.').glob('**/*.csv'))
    if not csv_files:
        csv_files = list(Path('data').glob('**/*.csv')) if Path('data').exists() else []
    
    print(f"\n{'='*70}")
    print(f"  🩸 GLUCOVISION DATA DISCOVERY ENGINE")
    print(f"  Found {len(csv_files)} CSV file(s)")
    print(f"{'='*70}")
    
    if not csv_files:
        print("\n  ⚠️  No CSV files found! Place your data exports in a 'data/' folder.")
        return
    
    for csv_path in csv_files:
        print(f"\n{'─'*70}")
        print(f"  📄 FILE: {csv_path}")
        print(f"     Size: {csv_path.stat().st_size / 1024:.1f} KB ({csv_path.stat().st_size / 1048576:.2f} MB)")
        
        # Try encodings
        df = None
        for enc in ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252', 'iso-8859-8', 'iso-8859-1']:
            try:
                # Try skipping initial metadata rows (common in Dexcom/Tandem exports)
                for skiprows in [0, 1, 2, 3]:
                    try:
                        test_df = pd.read_csv(csv_path, encoding=enc, low_memory=False, skiprows=skiprows)
                        if len(test_df.columns) > 1:
                            df = test_df
                            if skiprows > 0:
                                print(f"     ℹ️  Skipped {skiprows} metadata row(s)")
                            break
                    except:
                        continue
                if df is not None:
                    print(f"     Encoding: {enc}")
                    break
            except:
                continue
        
        if df is None:
            print(f"     ❌ Could not parse this file")
            continue
        
        print(f"     Rows: {len(df):,}")
        print(f"     Columns: {len(df.columns)}")
        
        # ── Column Analysis ──
        print(f"\n  📊 COLUMN ANALYSIS:")
        print(f"  {'Column':<45} {'Type':<12} {'Non-Null':<10} {'Unique':<8} {'Sample'}")
        print(f"  {'─'*120}")
        for col in df.columns:
            nn = df[col].notna().sum()
            unq = df[col].nunique()
            samp = str(df[col].dropna().head(2).tolist())[:55]
            print(f"  {str(col)[:44]:<45} {str(df[col].dtype):<12} {nn:<10} {unq:<8} {samp}")
        
        # ── Date Detection ──
        print(f"\n  📅 DATE/TIME COLUMNS:")
        date_cols = []
        for col in df.columns:
            if df[col].dtype == 'object' and df[col].notna().any():
                sample = str(df[col].dropna().iloc[0])
                for fmt_name, fmt in [
                    ('ISO-8601', None), ('YYYY-MM-DD HH:MM', '%Y-%m-%d %H:%M:%S'),
                    ('DD/MM/YYYY', '%d/%m/%Y %H:%M'), ('MM/DD/YYYY', '%m/%d/%Y %H:%M:%S'),
                    ('Tandem', '%m/%d/%Y %I:%M %p'), ('Dexcom', '%Y-%m-%dT%H:%M:%S'),
                ]:
                    try:
                        if fmt is None:
                            parsed = pd.to_datetime(df[col].dropna().head(200))
                        else:
                            parsed = pd.to_datetime(df[col].dropna().head(200), format=fmt)
                        date_range = parsed.max() - parsed.min()
                        print(f"  ✅ '{col}' → {fmt_name or 'auto-detected'}")
                        print(f"     Range: {parsed.min()} → {parsed.max()} ({date_range.days} days)")
                        freq = len(parsed) / max(date_range.total_seconds() / 60, 1)
                        print(f"     Avg frequency: ~{1/freq:.1f} min between readings" if freq > 0 else "")
                        date_cols.append(col)
                        break
                    except:
                        continue
        
        # ── Glucose Detection ──
        print(f"\n  🩸 GLUCOSE COLUMNS:")
        for col in df.columns:
            col_lower = str(col).lower()
            if df[col].dtype in ['float64', 'int64', 'Int64']:
                vals = df[col].dropna()
                if len(vals) == 0: continue
                mean_v = vals.mean()
                if 30 < mean_v < 500 or any(kw in col_lower for kw in ['glucose', 'sgv', 'bg', 'cgm', 'sensor']):
                    unit = "mg/dL" if mean_v > 30 else "mmol/L"
                    print(f"  ✅ '{col}' [{unit}] — mean: {mean_v:.1f}, min: {vals.min():.0f}, max: {vals.max():.0f}, readings: {len(vals):,}")
            elif any(kw in col_lower for kw in ['glucose', 'sgv', 'bg', 'cgm', 'sensor']):
                print(f"  🔍 '{col}' (non-numeric, may need parsing) — sample: {df[col].dropna().head(3).tolist()}")
        
        # ── Insulin Detection ──
        print(f"\n  💉 INSULIN COLUMNS:")
        for col in df.columns:
            cl = str(col).lower()
            if any(kw in cl for kw in ['insulin', 'bolus', 'basal', 'dose', 'units', 'injection', 'iob', 'delivery']):
                nn = df[col].notna().sum()
                if nn > 0:
                    try:
                        vals = pd.to_numeric(df[col], errors='coerce').dropna()
                        print(f"  ✅ '{col}' — entries: {nn}, mean: {vals.mean():.2f}, max: {vals.max():.2f}")
                    except:
                        print(f"  ✅ '{col}' — entries: {nn}, sample: {df[col].dropna().head(3).tolist()}")
        
        # ── Carb Detection ──
        print(f"\n  🍞 CARB/MEAL COLUMNS:")
        for col in df.columns:
            cl = str(col).lower()
            if any(kw in cl for kw in ['carb', 'food', 'meal', 'cho', 'nutrition', 'carbohydrate']):
                nn = df[col].notna().sum()
                if nn > 0:
                    print(f"  ✅ '{col}' — entries: {nn}, sample: {df[col].dropna().head(5).tolist()}")
        
        # ── Pump/Device Data ──
        print(f"\n  ⚙️  PUMP/DEVICE COLUMNS:")
        for col in df.columns:
            cl = str(col).lower()
            if any(kw in cl for kw in ['pump', 'device', 'serial', 'model', 'control-iq', 'temp basal',
                                        'suspend', 'reservoir', 'battery', 'alarm', 'event', 'type']):
                nn = df[col].notna().sum()
                if nn > 0:
                    print(f"  ✅ '{col}' — entries: {nn}, unique: {df[col].nunique()}, sample: {df[col].dropna().head(3).tolist()}")
        
        # ── Device Source Detection ──
        print(f"\n  📱 SOURCE DETECTION:")
        all_text = (' '.join(str(c).lower() for c in df.columns) + ' ' +
                    ' '.join(str(v).lower() for v in df.iloc[0].values if pd.notna(v)) if len(df) > 0 else '')
        
        sources = {
            'Tandem t:slim/t:connect': ['tandem', 't:slim', 'tconnect', 't:connect', 'control-iq', 'basal-iq', 'tandem source'],
            'Dexcom Clarity': ['dexcom', 'clarity', 'g6', 'g7', 'transmitter id', 'glucose rate'],
            'FreeStyle Libre': ['libre', 'freestyle', 'abbott', 'librelink', 'libre 2', 'libre 3'],
            'Medtronic': ['medtronic', 'guardian', 'minimed', '670g', '770g', '780g'],
            'Nightscout Export': ['nightscout', 'sgv', 'mbg', 'treatments'],
            'xDrip+': ['xdrip', 'calculated_value', 'filtered_data'],
            'Tidepool': ['tidepool', 'upload', 'deviceTime'],
            'AndroidAPS': ['aaps', 'openaps', 'enacted', 'iob', 'cob'],
        }
        detected = [name for name, kws in sources.items() if any(kw in all_text for kw in kws)]
        if detected:
            for d in detected:
                print(f"  ✅ Detected: {d}")
        else:
            print(f"  ⚠️  Unknown source — will need manual column mapping")
        
        # ── Summary Stats ──
        print(f"\n  📈 QUICK STATS (if glucose data found):")
        for col in df.columns:
            if df[col].dtype in ['float64', 'int64'] and 30 < df[col].dropna().mean() < 500:
                vals = df[col].dropna()
                in_range = ((vals >= 70) & (vals <= 180)).sum()
                below = (vals < 70).sum()
                above = (vals > 180).sum()
                print(f"  Using column '{col}':")
                print(f"    Time in Range (70-180): {in_range/len(vals)*100:.1f}%")
                print(f"    Below Range (<70):      {below/len(vals)*100:.1f}%")
                print(f"    Above Range (>180):     {above/len(vals)*100:.1f}%")
                print(f"    Mean Glucose:           {vals.mean():.0f} mg/dL")
                print(f"    GMI (est. A1C):         {3.31 + 0.02392 * vals.mean():.1f}%")
                print(f"    CV:                     {(vals.std()/vals.mean())*100:.1f}%")
                break
    
    print(f"\n{'='*70}")
    print(f"  Discovery complete. Review the output above and confirm before proceeding.")
    print(f"{'='*70}\n")

if __name__ == '__main__':
    discover()
```

**Run this script, show me ALL the output, and WAIT for my confirmation before proceeding.**

---

## STEP 1: ARCHITECTURE

### System Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                       GLUCOVISION v2.0                               │
├──────────────┬──────────────┬──────────────┬────────────────────────┤
│   Frontend   │   Backend    │   ML Engine  │   Cloud (Azure)        │
│   React/TS   │   FastAPI    │   PyTorch    │   Functions/Blob       │
│   PWA-first  │   + Redis    │   + sklearn  │                        │
├──────────────┼──────────────┼──────────────┼────────────────────────┤
│ Dashboard    │ REST API     │ Gluformer    │ Azure Functions        │
│ AGP Charts   │ WebSocket    │ GluPredKit   │ (serverless fallback)  │
│ Live View    │ Rate Limiter │ LSTM/Ridge   │ Blob Storage           │
│ Meal Camera  │ Redis Cache  │ YOLOv8n Food │ (data backup)          │
│ Pattern View │ tconnectsync │ Anomaly Det. │ CosmosDB/Table         │
│ Settings Adv.│ NS API Compat│ Settings Opt.│ (optional sync)        │
│ Metric Info  │ TDD Tests    │ Fine-Tuning  │                        │
└──────────────┴──────────────┴──────────────┴────────────────────────┘
        │               │                │              │
        └───────────────┴────────┬───────┴──────────────┘
                                 │
             ┌───────────────────┤
             │   Redis (Cache)   │  ← Metrics, predictions, API responses
             │   Port 6379       │  ← Rate limit counters
             └───────────────────┘
                                 │
                    ┌────────────┴──────────┐
                    │  Data Sources          │
                    │  • Tandem t:slim X2    │
                    │  • Dexcom G6/G7 CGM   │
                    │  • Nightscout API      │
                    │  • CSV Uploads         │
                    │  • tconnectsync        │
                    └───────────────────────┘
```

### Data Flow Options (implement BOTH):

**Option A: Direct Integration (Recommended)**
- Use `tconnectsync` library to query Tandem Source (formerly t:connect) undocumented APIs
- Pull basal, bolus, Control-IQ events, and pump profiles directly
- Combine with Dexcom CGM data (via Dexcom Share or xDrip+)
- Store locally in SQLite + sync to Azure Blob Storage

**Option B: Nightscout Bridge**
- Connect to existing Nightscout instance via its REST API
- Pull from `/api/v1/entries.json` (CGM), `/api/v1/treatments.json` (boluses/carbs), `/api/v1/profile.json`
- Provides backward compatibility and easy migration

### Project Structure

```
glucovision/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI + WebSocket server
│   │   ├── config.py                # Clinical constants + settings
│   │   ├── models.py                # Pydantic schemas
│   │   ├── database.py              # SQLite + migration
│   │   ├── routers/
│   │   │   ├── upload.py            # CSV upload & processing
│   │   │   ├── metrics.py           # All diabetes metrics
│   │   │   ├── charts.py            # Chart data endpoints
│   │   │   ├── patterns.py          # Pattern detection
│   │   │   ├── predictions.py       # ML prediction endpoints
│   │   │   ├── live.py              # WebSocket live data
│   │   │   ├── meals.py             # Food photo → carb estimation
│   │   │   ├── settings_advisor.py  # IC/ISF/Basal suggestions
│   │   │   ├── reports.py           # PDF generation
│   │   │   └── nightscout.py        # NS-compatible API layer
│   │   ├── services/
│   │   │   ├── parser.py            # Multi-format CSV parser
│   │   │   ├── metrics.py           # TIR, GMI, CV, MAGE, etc.
│   │   │   ├── agp.py              # AGP computation
│   │   │   ├── patterns.py          # Pattern detection algorithms
│   │   │   ├── anomaly.py           # Anomaly & root cause detection
│   │   │   ├── iob.py              # Insulin-on-Board modeling
│   │   │   ├── cob.py              # Carbs-on-Board modeling
│   │   │   ├── predictions.py       # Glucose prediction ML pipeline
│   │   │   ├── meal_vision.py       # Food photo analysis
│   │   │   ├── settings_optimizer.py # IC/ISF/Basal optimizer
│   │   │   ├── insights.py          # AI insight generator
│   │   │   └── nightscout_sync.py   # Nightscout data sync
│   │   ├── integrations/
│   │   │   ├── tandem.py            # Tandem Source API (via tconnectsync)
│   │   │   ├── dexcom_share.py      # Dexcom Share bridge
│   │   │   └── nightscout_client.py # Nightscout API client
│   │   └── utils/
│   │       ├── glucose.py           # Glucose helper functions
│   │       ├── time_utils.py        # TZ & date helpers
│   │       └── azure.py             # Azure Functions & Blob helpers
│   ├── ml/
│   │   ├── gluformer/               # Gluformer-tiny model wrapper
│   │   ├── glupredkit_adapter.py    # GluPredKit integration
│   │   ├── lstm_predictor.py        # Lightweight LSTM fallback
│   │   ├── ridge_baseline.py        # Ridge regression baseline
│   │   └── ensemble.py             # Ensemble prediction manager
│   ├── requirements.txt
│   └── tests/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── layout/              # Sidebar, Header, Layout
│   │   │   ├── dashboard/           # MetricCards, TIRDonut, Sparklines
│   │   │   ├── live/                # LiveGlucose, IOBBar, COBBar, BasalRate, PredictionBand
│   │   │   ├── charts/              # AGP, Spaghetti, Heatmap, BoxPlot, InsulinTimeline
│   │   │   ├── patterns/            # PatternCard, InsightsList, AnomalyView
│   │   │   ├── predictions/         # PredictionChart, ConfidenceBand, HorizonSelector
│   │   │   ├── meals/               # CameraCapture, CarbEstimate, MealLog
│   │   │   ├── settings/            # SettingsAdvisor, ICEditor, BasalEditor
│   │   │   └── upload/              # DropZone, DataPreview, NightscoutConnect
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx         # Main overview
│   │   │   ├── LiveView.tsx          # Real-time AndroidAPS-style view
│   │   │   ├── AGPReport.tsx         # Clinical AGP report
│   │   │   ├── Patterns.tsx          # Anomalies & patterns
│   │   │   ├── Predictions.tsx       # ML prediction view
│   │   │   ├── DailyView.tsx         # Single-day detail
│   │   │   ├── MealLog.tsx           # Food photo & carb logging
│   │   │   ├── SettingsAdvisor.tsx   # Pump settings recommendations
│   │   │   └── Upload.tsx            # Data import & sync setup
│   │   ├── hooks/, lib/, styles/
│   ├── package.json
│   └── vite.config.ts
├── azure/
│   ├── functions/
│   │   ├── predict/                  # Serverless prediction function
│   │   ├── sync/                     # Data sync function
│   │   └── meal-analyze/             # Food photo analysis function
│   └── infra/                        # Bicep/ARM templates
├── data/                             # User CSV files
├── scripts/
│   └── discover_data.py
└── docker-compose.yml
```

---

## STEP 1B: REDIS CACHING LAYER

Install Redis and use it as the caching backbone for the entire application. This dramatically reduces repeated computation, speeds up page loads, and cuts API costs.

```bash
# Install Redis
sudo apt-get install redis-server
# Start Redis (auto-start on boot)
sudo systemctl enable redis-server
# Python client
pip install redis
```

### What to Cache (and TTL strategy)

```python
# utils/cache.py
import redis
import json
import hashlib
from functools import wraps

r = redis.Redis(host='localhost', port=6379, db=0, decode_responses=True)

# ═══ CACHE TTL STRATEGY ═══
CACHE_TTL = {
    # Static/slow-changing data: cache aggressively
    "metrics_14day":     3600,    # 1 hour — 14-day AGP/TIR recalculated hourly
    "metrics_30day":     7200,    # 2 hours — 30-day summary
    "metrics_90day":     14400,   # 4 hours — 90-day trends
    "agp_report":        3600,    # 1 hour — heavy computation, rarely changes
    "patterns":          1800,    # 30 min — pattern analysis
    "settings_advisor":  3600,    # 1 hour — pump settings suggestions
    
    # Medium-change data: moderate cache
    "daily_metrics":     600,     # 10 min — today's metrics update frequently
    "predictions":       300,     # 5 min — ML predictions refresh every 5 min
    "meal_estimation":   86400,   # 24 hours — same photo = same carbs forever
    
    # Fast-changing data: short or no cache
    "live_glucose":      60,      # 1 min — near-real-time but avoid hammering API
    "iob_cob":           60,      # 1 min — IOB/COB decay curves
    "nightscout_sync":   300,     # 5 min — API pull cooldown
}

def cache_key(prefix: str, **params) -> str:
    """Generate deterministic cache key from prefix + sorted params."""
    param_str = json.dumps(params, sort_keys=True, default=str)
    hash_suffix = hashlib.md5(param_str.encode()).hexdigest()[:12]
    return f"gv:{prefix}:{hash_suffix}"

def cached(prefix: str, ttl_key: str = None, ttl: int = None):
    """Decorator: cache function result in Redis."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            key = cache_key(prefix, args=str(args), kwargs=str(kwargs))
            # Try cache first
            cached_result = r.get(key)
            if cached_result:
                return json.loads(cached_result)
            # Compute and cache
            result = await func(*args, **kwargs)
            expire = ttl or CACHE_TTL.get(ttl_key, 600)
            r.setex(key, expire, json.dumps(result, default=str))
            return result
        return wrapper
    return decorator

def invalidate_pattern(pattern: str):
    """Invalidate all keys matching pattern (e.g., after new data upload)."""
    for key in r.scan_iter(f"gv:{pattern}:*"):
        r.delete(key)

def invalidate_all():
    """Nuclear option: clear all GlucoVision cache (after CSV upload)."""
    for key in r.scan_iter("gv:*"):
        r.delete(key)
```

### Cache Invalidation Triggers
```python
# When new data arrives (CSV upload, tconnectsync, Nightscout sync):
# 1. invalidate_all() — recalculate everything with new data
# 2. Queue background recalculation of heavy metrics (AGP, patterns)

# When user changes date range filter:
# 1. Check if metrics for that range are cached
# 2. If not, compute and cache

# When ML model is retrained:
# 1. invalidate_pattern("predictions")
# 2. invalidate_pattern("settings_advisor")
```

---

## STEP 1C: RATE LIMITING

Protect CPU, memory, and API budgets with configurable rate limits.

```python
# utils/rate_limiter.py
import redis
import time

r = redis.Redis(host='localhost', port=6379, db=1)  # separate DB for rate limits

# ═══ RATE LIMIT CONFIGURATION ═══
RATE_LIMITS = {
    # ML Prediction endpoints — protect CPU
    "predict_glucose":      {"max_requests": 12,  "window_seconds": 60},   # max 12/min (every 5s)
    "predict_ensemble":     {"max_requests": 6,   "window_seconds": 60},   # max 6/min (heavy CPU)
    
    # Meal photo analysis — protect API costs
    "meal_photo_local":     {"max_requests": 20,  "window_seconds": 3600}, # 20/hour (local YOLO)
    "meal_photo_cloud":     {"max_requests": 10,  "window_seconds": 3600}, # 10/hour (~$0.03/hour max)
    
    # Nightscout/Tandem API sync — respect upstream limits
    "nightscout_sync":      {"max_requests": 12,  "window_seconds": 3600}, # 12/hour
    "tandem_sync":          {"max_requests": 12,  "window_seconds": 3600}, # 12/hour
    
    # Settings advisor — heavy computation
    "settings_analysis":    {"max_requests": 4,   "window_seconds": 3600}, # 4/hour
    
    # CSV upload + reprocessing — very heavy
    "csv_upload":           {"max_requests": 3,   "window_seconds": 3600}, # 3/hour
    
    # General API — protect against runaway frontend
    "api_general":          {"max_requests": 120, "window_seconds": 60},   # 120/min = 2/sec
}

class RateLimiter:
    """Sliding window rate limiter using Redis sorted sets."""
    
    def check(self, key: str) -> tuple[bool, dict]:
        """Returns (allowed: bool, info: {remaining, reset_in, limit})"""
        config = RATE_LIMITS.get(key, {"max_requests": 60, "window_seconds": 60})
        redis_key = f"rl:{key}"
        now = time.time()
        window = config["window_seconds"]
        
        pipe = r.pipeline()
        pipe.zremrangebyscore(redis_key, 0, now - window)  # Remove expired
        pipe.zadd(redis_key, {str(now): now})               # Add current
        pipe.zcard(redis_key)                                # Count in window
        pipe.expire(redis_key, window)                       # Auto-cleanup
        _, _, count, _ = pipe.execute()
        
        allowed = count <= config["max_requests"]
        return allowed, {
            "remaining": max(0, config["max_requests"] - count),
            "limit": config["max_requests"],
            "window": window,
            "reset_in": window  # Approximate
        }

# FastAPI middleware:
# @app.middleware("http")
# async def rate_limit_middleware(request, call_next):
#     limiter = RateLimiter()
#     endpoint_key = map_route_to_limit_key(request.url.path)
#     allowed, info = limiter.check(endpoint_key)
#     if not allowed:
#         return JSONResponse(status_code=429, content={
#             "error": "Rate limit exceeded",
#             "retry_after": info["reset_in"],
#             "limit": info["limit"]
#         }, headers={"Retry-After": str(info["reset_in"])})
#     response = await call_next(request)
#     response.headers["X-RateLimit-Remaining"] = str(info["remaining"])
#     return response
```

---

## STEP 1D: TEST-DRIVEN DEVELOPMENT (TDD)

**CRITICAL: Write tests BEFORE implementation for every metric and calculation.**

```python
# tests/test_metrics.py — Write ALL these tests FIRST, then implement to make them pass

import pytest
from services.metrics import MetricsEngine

class TestGlucoseRanges:
    """Test 5-zone glucose classification."""
    
    def test_very_low(self):
        assert MetricsEngine.classify(53) == "very_low"
        assert MetricsEngine.classify(30) == "very_low"
    
    def test_low(self):
        assert MetricsEngine.classify(54) == "low"
        assert MetricsEngine.classify(70) == "low"  # boundary: 54-70 inclusive
    
    def test_in_range(self):
        assert MetricsEngine.classify(71) == "in_range"
        assert MetricsEngine.classify(180) == "in_range"
    
    def test_high(self):
        assert MetricsEngine.classify(181) == "high"
        assert MetricsEngine.classify(250) == "high"
    
    def test_very_high(self):
        assert MetricsEngine.classify(251) == "very_high"

class TestTIR:
    """Time in Range calculations."""
    
    def test_tir_all_in_range(self):
        readings = [100, 120, 140, 160, 170]
        result = MetricsEngine.calculate_tir(readings)
        assert result["in_range"] == 100.0
        assert result["low"] == 0.0
    
    def test_tir_mixed(self):
        readings = [50, 60, 100, 200, 300]  # 1 very_low, 1 low, 1 in_range, 1 high, 1 very_high
        result = MetricsEngine.calculate_tir(readings)
        assert result["in_range"] == 20.0
        assert result["very_low"] == 20.0

class TestGMI:
    """GMI formula: 3.31 + 0.02392 × mean_glucose."""
    
    def test_gmi_normal(self):
        assert abs(MetricsEngine.calculate_gmi(154) - 7.0) < 0.1  # mean 154 ≈ 7.0% GMI
    
    def test_gmi_low(self):
        assert abs(MetricsEngine.calculate_gmi(100) - 5.7) < 0.1

class TestCV:
    """Coefficient of Variation: (SD / Mean) × 100."""
    
    def test_cv_stable(self):
        readings = [150, 152, 148, 151, 149]
        cv = MetricsEngine.calculate_cv(readings)
        assert cv < 36  # stable
    
    def test_cv_unstable(self):
        readings = [50, 300, 60, 280, 55]
        cv = MetricsEngine.calculate_cv(readings)
        assert cv > 36  # unstable

class TestGRI:
    """GRI = (3.0 × VLow%) + (2.4 × Low%) + (1.6 × VHigh%) + (0.8 × High%)."""
    
    def test_gri_perfect(self):
        # All in range → GRI = 0
        assert MetricsEngine.calculate_gri(0, 0, 0, 0) == 0.0
    
    def test_gri_known_values(self):
        # 2% very_low, 5% low, 10% high, 3% very_high
        gri = MetricsEngine.calculate_gri(2, 5, 10, 3)
        expected = (3.0 * 2) + (2.4 * 5) + (0.8 * 10) + (1.6 * 3)
        assert abs(gri - expected) < 0.01

class TestIOB:
    """Insulin on Board using OpenAPS oref0 exponential model."""
    
    def test_iob_at_zero(self):
        # No insulin given → IOB = 0
        assert MetricsEngine.calculate_iob([], 0) == 0.0
    
    def test_iob_decays(self):
        # IOB at t=0 > IOB at t=60min > IOB at t=180min
        boluses = [{"time": 0, "units": 5.0}]
        iob_0 = MetricsEngine.calculate_iob(boluses, 0)
        iob_60 = MetricsEngine.calculate_iob(boluses, 60)
        iob_180 = MetricsEngine.calculate_iob(boluses, 180)
        assert iob_0 > iob_60 > iob_180
    
    def test_iob_fully_absorbed(self):
        # After DIA (300 min for rapid-acting), IOB ≈ 0
        boluses = [{"time": 0, "units": 5.0}]
        iob = MetricsEngine.calculate_iob(boluses, 300)
        assert iob < 0.1

class TestMAGE:
    """Mean Amplitude of Glycemic Excursions."""
    
    def test_mage_flat(self):
        readings = [120] * 100
        assert MetricsEngine.calculate_mage(readings) == 0.0
    
    def test_mage_with_excursions(self):
        # Create known excursions
        readings = [100, 200, 100, 200, 100]  # clear oscillations
        mage = MetricsEngine.calculate_mage(readings)
        assert mage > 0

# ═══ TEST STRUCTURE: Write similar tests for ALL metrics ═══
# TestMODD, TestCONGA, TestLBGI, TestHBGI, TestADRR, TestJIndex
# TestCOB, TestPredictionAccuracy, TestAnomalyDetection
# TestSettingsAdvisor, TestPatternDetection
# Run: pytest tests/ -v --tb=short
```

### Metric Info Button Data
Every metric displayed in the UI must have an ℹ️ info button that shows:
```typescript
// types/MetricInfo.ts
interface MetricInfo {
  name: string;              // "Time in Range (TIR)"
  description: string;       // What this metric measures
  formula: string;           // "Percentage of readings between 70-180 mg/dL"
  target: string;            // "> 70% for T1D (ADA/ISPAD consensus)"
  interpretation: {
    excellent: string;       // "> 80%: Excellent glycemic control"
    good: string;            // "70-80%: Meeting target"
    needs_work: string;      // "< 70%: Discuss with endocrinologist"
  };
  source: string;            // "Battelino et al., Diabetes Care 2019"
  calculation_details: string; // How we compute it, what data is needed
}

// Component: <MetricInfoButton metric={metricInfo} />
// Renders as: small ℹ️ icon next to metric value
// On click: opens modal/popover with full explanation
// Include for EVERY metric: TIR, TBR, TAR, GMI, eA1C, CV, GRI, MAGE, 
// LBGI, HBGI, ADRR, MODD, CONGA, J-Index, IOB, COB, etc.
```

---

## STEP 2: CLINICAL CONSTANTS (SOURCE OF TRUTH)

```python
# config.py — CLINICAL CONSTANTS
# Sources: International Consensus on Time in Range (Battelino et al., 2019)
#          ADA Standards of Care 2025
#          ISPAD Clinical Practice Consensus Guidelines 2024

# ═══ GLUCOSE RANGES (International Consensus) ═══
GLUCOSE_RANGES_MGDL = {
    "very_low":  {"min": 0,   "max": 54,  "color": "#991B1B", "label": "Very Low (Urgent)", "target": "<1%"},
    "low":       {"min": 54,  "max": 70,  "color": "#DC2626", "label": "Low",               "target": "<4%"},
    "target":    {"min": 70,  "max": 180, "color": "#059669", "label": "In Range",           "target": ">70%"},
    "high":      {"min": 180, "max": 250, "color": "#F59E0B", "label": "High",               "target": "<25%"},
    "very_high": {"min": 250, "max": 500, "color": "#EA580C", "label": "Very High (Urgent)", "target": "<5%"},
}

# ═══ METRIC FORMULAS ═══
# GMI(%) = 3.31 + 0.02392 × mean_glucose_mg_dl  (Bergenstal et al., 2018)
# eA1C(%) = (46.7 + mean_glucose_mg_dl) / 28.7   (Nathan et al., 2008 — ADAG)
# CV(%) = (SD / Mean) × 100. Target: <36% = STABLE (Monnier et al.)
# MAGE = Mean of absolute excursions > 1 SD (Service et al.)
# LBGI / HBGI = Low/High Blood Glucose Index (Kovatchev et al.)
# GRI = Glycemia Risk Index (Klonoff et al., 2023) — NEWEST metric combining TBR + TAR

# ═══ INSULIN ACTIVITY CURVES ═══
# Based on Walsh/Driscoll model + OpenAPS oref0 exponential model
INSULIN_PROFILES = {
    "novolog_humalog": {  # NovoRapid / Humalog
        "onset_min": 10, "peak_min": 75, "dia_min": 300,
        "model": "oref0_exponential",  # From OpenAPS
    },
    "fiasp_lyumjev": {  # Ultra-rapid
        "onset_min": 5, "peak_min": 55, "dia_min": 240,
        "model": "oref0_exponential",
    },
    "apidra": {
        "onset_min": 10, "peak_min": 60, "dia_min": 240,
        "model": "oref0_exponential",
    },
}

# ═══ CARB ABSORPTION PROFILES ═══
CARB_PROFILES = {
    "fast":   {"absorption_rate_g_per_min": 0.5, "peak_min": 30, "duration_min": 90},
    "medium": {"absorption_rate_g_per_min": 0.33, "peak_min": 45, "duration_min": 180},
    "slow":   {"absorption_rate_g_per_min": 0.2, "peak_min": 60, "duration_min": 300},
}

# ═══ TANDEM t:slim CONTROL-IQ REFERENCE ═══
CONTROL_IQ = {
    "target_bg": 112.5,  # mg/dL (Control-IQ target midpoint)
    "correction_target": 110,
    "sleep_target": 112.5,
    "exercise_target": 140,  # When exercise mode enabled
    "auto_correction_threshold": 180,
    "auto_bolus_percentage": 0.6,  # 60% of calculated correction
}

# ═══ ALL NIGHTSCOUT METRICS TO REPLICATE ═══
NIGHTSCOUT_METRICS = [
    "TIR", "TBR", "TAR",  # Time in Range family
    "Mean", "Median", "StdDev", "CV",  # Basic stats
    "GMI", "eA1C",  # Estimated A1C
    "Sensor Usage %",  # Data availability
    "Readings Count",  # Total readings
    "Low Events", "High Events",  # Event counts
    "Average Daily Carbs",  # From treatments
    "Average Daily Insulin",  # Total daily dose
    "Basal/Bolus Ratio",  # Basal vs bolus split
]

# ═══ EXTENDED GLUCOVISION METRICS (NEW) ═══
EXTENDED_METRICS = [
    "GRI",  # Glycemia Risk Index (Klonoff 2023)
    "MAGE",  # Mean Amplitude of Glycemic Excursions
    "LBGI", "HBGI",  # Blood Glucose Indices (Kovatchev)
    "ADRR",  # Average Daily Risk Range
    "MODD",  # Mean of Daily Differences
    "CONGA_n",  # Continuous Overlapping Net Glycemic Action
    "J-Index",  # Composite of mean and variability
    "M-Value",  # Deviation from ideal
    "Time in Tight Range (70-140)",  # Stricter range
    "Dawn Phenomenon Score",
    "Post-Meal Spike Score",
    "Nocturnal Hypo Risk Score",
    "Glucose Prediction Accuracy (RMSE)",
    "Settings Optimization Score",
]
```

---

## STEP 3: TANDEM t:slim INTEGRATION

### Option A: Direct via tconnectsync (primary)
```bash
pip install tconnectsync
```

Build a wrapper in `integrations/tandem.py`:
- Connect to Tandem Source API using user's credentials
- Sync: BASAL (basal rate changes, temp basals, suspend/resume), BOLUS (standard, extended, auto-correction from Control-IQ), PUMP_EVENTS (alarms, cartridge changes, site changes), PROFILES (active profile with IC ratios, ISF, basal segments), CGM (if not using separate Dexcom source)
- Store in SQLite with proper timestamps
- Run sync every 5 minutes when in "live mode"
- Environment variables: `TCONNECT_EMAIL`, `TCONNECT_PASSWORD`, `PUMP_SERIAL_NUMBER`, `TIMEZONE_NAME`

### Option B: Nightscout Bridge
```python
# integrations/nightscout_client.py
# Connect to user's existing Nightscout instance
# Endpoints:
#   GET /api/v1/entries/sgv.json?count=288&find[dateString][$gte]=<date>  → CGM data
#   GET /api/v1/treatments.json?count=100&find[created_at][$gte]=<date>   → Boluses, carbs, temp basals
#   GET /api/v1/profile/current                                           → Active profile (IC, ISF, basal)
#   GET /api/v1/devicestatus.json                                         → Pump status, IOB, COB
# Auth: use API_SECRET header as sha1 hash, or JWT token
```

**IMPORTANT**: Implement both options. Let the user choose during onboarding. If they have a running Nightscout, use Option B for quick setup. If they want direct pump access, use Option A.

---

## STEP 4: ML GLUCOSE PREDICTION ENGINE

### IMPORTANT: All 3 models predict THE SAME THING — your future blood glucose.

They answer the same question: "What will my BG be in 15/60/180 minutes?" but use different mathematical approaches with different accuracy/resource tradeoffs. Think of it like 3 weather forecasters — all predicting tomorrow's weather, but using different methods:

| Model | Analogy | Accuracy (RMSE @30m) | RAM | Inference Time |
|-------|---------|---------------------|-----|----------------|
| Ridge + RF | Simple weather rules (if cloudy → rain) | ~18-22 mg/dL | <100 MB | <1 sec |
| LSTM | Pattern memory (past 3 days of weather) | ~15-19 mg/dL | 1-2 GB | 2-5 sec |
| Gluformer | Advanced model + confidence ("70% chance rain") | ~14-17 mg/dL | 2-4 GB | 5-10 sec |

**With your i7 + 16GB RAM, you can run ALL THREE simultaneously.** The ensemble combines them, weighted by recent accuracy.

### Tier 1: Ridge + Random Forest (baseline)
- **Ridge Regression**: Simple linear model using last 12 readings (1 hour) as features. Fast, interpretable.
- **Random Forest**: Ensemble of decision trees with features: recent BG values, BG rate of change, IOB, COB, time of day, day of week.
- **Requirements**: CPU only, <100MB RAM, <1 second inference

### Tier 2: LSTM via GluPredKit
- **LSTM**: 2-layer LSTM with 64 hidden units. Input: last 2 hours of BG + insulin + carbs.
- **GluPredKit integration**: Use the GluPredKit framework for standardized training and evaluation. It already has parsers for Nightscout, OpenAPS, and Tidepool data.
- **Requirements**: CPU, ~1-2GB RAM, ~2-5 seconds inference
- Install: `pip install glupredkit`

### Tier 3: Gluformer-tiny (transformer with uncertainty)
- **Gluformer-tiny**: Transformer-based model from Hugging Face (`njeffrie/Gluformer-tiny`). Uses past CGM values to predict next 60 minutes (12 steps × 5 min).
- **Key advantage**: Outputs BOTH a prediction AND a confidence score (log_var). The wider the confidence band, the less certain the model is — this is critical for medical applications.
- **Requirements**: ~2-4GB RAM for inference (no GPU needed for tiny variant), ~5-10 seconds inference
- Install: `pip install transformers torch`

```python
# Usage example for Gluformer-tiny:
from transformers import AutoModel, AutoConfig
from datetime import timedelta, datetime

model = AutoModel.from_pretrained('njeffrie/Gluformer-tiny', trust_remote_code=True)
config = AutoConfig.from_pretrained('njeffrie/Gluformer-tiny', trust_remote_code=True)

# input_glucose: list of recent BG values (5-min intervals)
# timestamps: corresponding datetime objects
pred, log_var = model(subject_id=0, timestamps=timestamps, input_glucose=input_glucose)
# pred: predicted future BG values (5-min steps)
# log_var: uncertainty (confidence) for each prediction — UNIQUE to Gluformer
```

### Personal Fine-Tuning (Transfer Learning on YOUR Data)

**This is a game-changer.** Pre-trained models learn general patterns from large public datasets. But YOUR glucose response is unique — your dawn phenomenon timing, your post-meal spikes, your insulin sensitivity curve. Fine-tuning adapts the model specifically to YOU.

```python
# services/personal_training.py

class PersonalModelTrainer:
    """Fine-tune ML models on user's own CGM data for better predictions."""
    
    def __init__(self):
        self.min_days_for_training = 14   # Need at least 2 weeks of data
        self.retrain_interval_days = 7     # Retrain weekly with new data
        self.max_training_time_sec = 300   # Cap training at 5 min (CPU-friendly)
    
    def prepare_personal_dataset(self, user_data):
        """
        From user's CGM + insulin + carb history, create training pairs:
        Input: [BG(t-120min) ... BG(t), IOB(t), COB(t), hour, day_of_week]
        Target: [BG(t+15), BG(t+30), BG(t+60), BG(t+180)]
        """
    
    def fine_tune_lstm(self, base_model, personal_data):
        """
        1. Load pre-trained LSTM (trained on Ohio T1DM / public datasets via GluPredKit)
        2. Freeze early layers, unfreeze last 2 layers
        3. Train on YOUR data with low learning rate (1e-4) for 20-50 epochs
        4. Validate on most recent 3 days (time-series walk-forward validation)
        5. Save personal model to models/personal_lstm.pt
        """
    
    def fine_tune_ridge(self, personal_data):
        """
        Simplest: retrain Ridge entirely on your data (fast, <1 sec).
        Add personal features: your typical BG at this hour, your avg post-meal spike.
        """
    
    def evaluate_improvement(self, base_rmse, personal_rmse):
        """
        Compare pre-trained vs fine-tuned RMSE on your data.
        Expected improvement: 15-30% reduction in RMSE after 2+ weeks of data.
        Show this to user: "Personal model is 22% more accurate for you!"
        """
    
    def schedule_retraining(self):
        """
        Background task: retrain every 7 days with latest data.
        Use Redis to track last training date.
        Rate-limited: max 1 training per day (CPU protection).
        """
```

### Ensemble Strategy (with caching + rate limiting)
```python
# services/predictions.py
# 1. Check Redis cache for recent prediction (TTL: 5 min)
# 2. If cache miss, run all available models (rate limited: max 12/min)
# 3. Weight predictions by recent accuracy (exponential moving avg of RMSE)
# 4. If personal model exists, give it higher weight (1.5x)
# 5. Show confidence band = weighted uncertainty from all models
# 6. Cache result in Redis for 5 minutes
# 7. For display: show 15-min, 60-min, and 180-min predictions with confidence
# 8. Color-code predictions: green if staying in range, yellow/red if predicted high/low
```

### Azure Serverless Option
For users who can't run models locally, deploy Tier 2/3 as Azure Functions:
```python
# azure/functions/predict/
# - Receives last 2 hours of BG data as JSON
# - Runs prediction model
# - Returns predictions + confidence
# - Cold start ~5s, warm <1s
# - Cost: ~$0.20/month for typical usage (Consumption plan, 1M free executions/month)
# - Rate limited server-side too (Azure Function throttling)
```

---

## STEP 5: ANOMALY DETECTION & ROOT CAUSE ANALYSIS

```python
# services/anomaly.py

class AnomalyDetector:
    """Detect anomalous glucose behaviors and identify root causes."""
    
    def detect_unannounced_meals(self, glucose, insulin, carbs):
        """
        Detect meals that weren't logged.
        Logic: Rapid glucose rise (>2 mg/dL/min for >15 min) without:
          - A carb entry in the previous 30 min
          - A correction bolus that could explain the rise
        Flag as "Possible unannounced meal" with estimated carb amount.
        Estimate carbs using: carbs ≈ (peak - baseline) / ISF × IC_ratio
        """
    
    def root_cause_analysis(self, event):
        """
        For each hyper/hypo event, identify likely causes:
        
        HYPERGLYCEMIA causes to check:
        1. Missed/late bolus (carbs without insulin within ±30 min)
        2. Insufficient bolus (IC ratio too high for that meal)
        3. Insulin stacking rebound (over-correction → low → rebound high)
        4. Site degradation (increasing basals + highs over 2-3 days)
        5. Stress/illness (unexplained persistent highs)
        6. Dawn phenomenon (4-8 AM rise without food)
        7. Control-IQ auto-correction insufficient
        
        HYPOGLYCEMIA causes to check:
        1. Too much insulin for carbs (IC ratio too aggressive)
        2. Insulin stacking (multiple corrections within DIA window)
        3. Exercise without carb/basal adjustment
        4. ISF too aggressive (correction brought BG too low)
        5. Basal too high (lows during fasting/sleep periods)
        6. Delayed meal absorption (insulin peaked before carbs)
        7. Compression low (check if during sleep hours, rapid drop + recovery)
        """
    
    def detect_patterns(self):
        """All Nightscout patterns PLUS:
        - Site change impact (performance degradation over 3-day site life)
        - Control-IQ intervention frequency (how often is CIQ saving you?)
        - Weekday vs weekend pattern differences
        - Seasonal trends
        - Menstrual cycle correlation (if tracked)
        """
```

---

## STEP 6: MEAL PHOTO → CARB ESTIMATION (Hybrid Approach)

### Why NOT the open-source repos you found:
- **food-scan-benchmarks** (January-ai): Benchmarking tool, not a production model. No inference pipeline.
- **See-Sense** (Azizsin7): Requires ~20GB + 8GB RAM — too heavy for a local server on your hardware.
- **food_volume_estimation** (AlexGraikos): From 2019, outdated dependencies, no carb estimation (only volume).

### Recommended: 2-Tier Hybrid System

#### Tier 1: LOCAL — YOLOv8-nano + USDA FoodData API (FREE, private, fast)
- **YOLOv8-nano**: ~6MB model, <50ms inference on i7 CPU. Detects food items in image.
- **USDA FoodData Central API**: Free government database (api.nal.usda.gov). Look up carb content per food item. Free API key: 1000 requests/hour.
- **Edamam Nutrition API** (backup): Free tier: 100 requests/day, detailed nutrition data.
- **Process**: Photo → YOLOv8n detects food items → USDA API gets carbs per item → sum up
- **Cost**: $0 (completely free)
- **Accuracy**: Good for common foods, weaker for mixed/complex dishes
- **RAM**: ~200MB total

```python
# services/meal_vision_local.py
from ultralytics import YOLO
import httpx

class LocalFoodEstimator:
    """Free, local, private meal carb estimation."""
    
    def __init__(self):
        # YOLOv8-nano: 6MB, trained on COCO (80 classes including food)
        # For better food detection: fine-tune on food datasets (Open Images V6 food subset)
        self.model = YOLO('yolov8n.pt')  # Auto-downloads ~6MB
        self.usda_api_key = os.getenv('USDA_API_KEY', 'DEMO_KEY')
        self.usda_base = "https://api.nal.usda.gov/fdc/v1"
    
    async def detect_food(self, image_path: str) -> list[dict]:
        """Detect food items using YOLOv8-nano."""
        results = self.model(image_path, conf=0.3)
        foods = []
        for r in results:
            for box in r.boxes:
                cls_name = r.names[int(box.cls)]
                if cls_name in FOOD_CLASSES:  # Filter to food-related classes
                    foods.append({
                        "name": cls_name,
                        "confidence": float(box.conf),
                        "bbox": box.xyxy.tolist()
                    })
        return foods
    
    async def lookup_carbs(self, food_name: str) -> dict:
        """Look up carb content from USDA FoodData Central (FREE)."""
        # Search for food
        async with httpx.AsyncClient() as client:
            search = await client.get(f"{self.usda_base}/foods/search", params={
                "api_key": self.usda_api_key,
                "query": food_name,
                "pageSize": 1
            })
            data = search.json()
            if data.get("foods"):
                food = data["foods"][0]
                carbs = next((n["value"] for n in food.get("foodNutrients", []) 
                             if "carbohydrate" in n.get("nutrientName", "").lower()), 0)
                return {"name": food_name, "carbs_per_100g": carbs, "source": "USDA"}
        return {"name": food_name, "carbs_per_100g": 0, "source": "not_found"}
    
    async def estimate_carbs(self, image_path: str) -> dict:
        """Full pipeline: detect → lookup → estimate."""
        foods = await self.detect_food(image_path)
        results = []
        for food in foods:
            nutrition = await self.lookup_carbs(food["name"])
            # Estimate portion: use bounding box area relative to plate
            estimated_grams = self._estimate_portion_grams(food["bbox"])
            carbs = nutrition["carbs_per_100g"] * estimated_grams / 100
            results.append({**food, **nutrition, "estimated_grams": estimated_grams, "carbs_g": carbs})
        return {
            "foods": results,
            "total_carbs_g": sum(f["carbs_g"] for f in results),
            "confidence": "medium",
            "method": "local_yolo_usda"
        }
```

#### Tier 2: CLOUD — GPT-4o-mini Vision (cheap, more accurate for complex dishes)
- **Cost**: ~$0.003 per photo (20k tokens × $0.15/M tokens)
- **At 10 photos/day**: ~$0.90/month
- **Accuracy**: Best available — handles mixed dishes, Israeli food, complex presentations
- **Rate limited**: Max 10 cloud analyses per hour (configurable)

```python
# services/meal_vision_cloud.py
import openai  # GPT-4o-mini (cheapest vision model)

async def estimate_carbs_cloud(image_base64: str) -> dict:
    """Cloud-based carb estimation using GPT-4o-mini ($0.003/photo)."""
    client = openai.AsyncOpenAI()
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}", "detail": "low"}},
                {"type": "text", "text": """You are a diabetes nutrition expert. Analyze this meal photo.
                For each food item: identify it, estimate portion size, estimate carbohydrates in grams.
                Return ONLY JSON: {"foods": [{"name": str, "portion": str, "carbs_g": float}], "total_carbs_g": float, "confidence": "low|medium|high"}
                Be conservative — for diabetes, slightly overestimating carbs is safer."""}
            ]
        }],
        max_tokens=500,
        temperature=0.1
    )
    return json.loads(response.choices[0].message.content)
```

#### Smart Routing: Local First, Cloud Fallback
```python
# services/meal_vision.py
async def estimate_carbs(image_base64: str, prefer_cloud: bool = False) -> dict:
    """
    Strategy:
    1. Always try LOCAL first (free, fast, private)
    2. If local confidence < "medium" OR user prefers cloud → use GPT-4o-mini
    3. Cache results in Redis (same photo hash → same carbs, TTL: 24h)
    4. Rate limit cloud calls: max 10/hour
    """
    # Check cache first
    image_hash = hashlib.md5(image_base64.encode()[:1000]).hexdigest()
    cached = redis_client.get(f"gv:meal:{image_hash}")
    if cached:
        return json.loads(cached)
    
    if not prefer_cloud:
        local_result = await local_estimator.estimate_carbs(image_base64)
        if local_result["confidence"] in ["medium", "high"]:
            redis_client.setex(f"gv:meal:{image_hash}", 86400, json.dumps(local_result))
            return local_result
    
    # Cloud fallback (rate limited)
    if rate_limiter.check("meal_photo_cloud"):
        cloud_result = await estimate_carbs_cloud(image_base64)
        cloud_result["method"] = "cloud_gpt4o_mini"
        redis_client.setex(f"gv:meal:{image_hash}", 86400, json.dumps(cloud_result))
        return cloud_result
    
    return local_result  # Return local if rate limited
```

#### Azure Function Deployment (serverless option)
```python
# Deploy Tier 2 as Azure Function for users who want serverless:
# - HTTP trigger accepts base64 image
# - Calls GPT-4o-mini (via Azure OpenAI or direct)
# - Cost: $0.003/photo API + ~$0.00001 Function execution (negligible)
# - Azure Consumption Plan: 1M free executions/month
# - Total monthly cost for 300 photos: ~$0.90 API + ~$0.00 compute = ~$0.90
```

---

## STEP 7: PUMP SETTINGS ADVISOR

```python
# services/settings_optimizer.py

class SettingsOptimizer:
    """Analyze data to suggest IC, ISF, and basal rate changes.
    
    Based on: 
    - John Walsh's "Pumping Insulin" methodology
    - Gary Scheiner's "Think Like a Pancreas" algorithms
    - OpenAPS autotune algorithm (open source)
    """
    
    def analyze_basal_rates(self, data, current_profile):
        """
        Find fasting periods (no carbs/boluses for 4+ hours).
        If BG drifts up → basal too low for that time block.
        If BG drifts down → basal too high.
        Suggest hourly basal rate adjustments.
        Reference: OpenAPS autotune methodology.
        """
    
    def analyze_ic_ratio(self, data, current_ic):
        """
        For each meal bolus:
        1. Find pre-meal BG
        2. Find 3-hour post-meal BG
        3. If post-meal BG significantly higher → IC needs to be lower (more insulin/carb)
        4. If post-meal BG significantly lower → IC needs to be higher (less insulin/carb)
        Group by time of day (breakfast IC often different from dinner IC).
        """
    
    def analyze_isf(self, data, current_isf):
        """
        Find correction-only boluses (no carbs within 2 hours).
        Calculate actual BG drop per unit of insulin.
        Compare to current ISF setting.
        Group by time of day.
        The 1800 rule: ISF ≈ 1800 / TDD (for rapid-acting insulin)
        """
    
    def generate_recommendations(self):
        """
        Output: {
            "basal": [{"hour": 0, "current": 0.8, "suggested": 0.9, "confidence": "high", "evidence": "BG rose avg 25 mg/dL during 5 fasting nights"}],
            "ic": [{"period": "breakfast", "current": "1:8", "suggested": "1:6", "confidence": "medium", "evidence": "Post-breakfast avg BG 220, suggesting more insulin needed"}],
            "isf": [{"period": "daytime", "current": 40, "suggested": 35, "confidence": "high", "evidence": "Corrections brought BG down 35 mg/dL per unit on average"}],
            "warnings": ["Never change more than 10-20% at a time", "Consult your endocrinologist before making changes"]
        }
        """
```

---

## STEP 8: LIVE VIEW (AndroidAPS-style but beautiful)

Build a real-time dashboard at `/live` that shows:

```
┌────────────────────────────────────────────────────┐
│  ┌──────────────────────────────────────────────┐  │
│  │                                              │  │
│  │     142 mg/dL  ↗ +2.3                       │  │
│  │     ████████████████████████████████▒▒▒▒     │  │
│  │     ← 3 hours ────── NOW ── 60min pred →     │  │
│  │     (green band = target, blue = prediction)  │  │
│  │                                              │  │
│  └──────────────────────────────────────────────┘  │
│                                                    │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────┐ │
│  │ IOB      │ │ COB      │ │ Basal    │ │ Pred │ │
│  │ 2.4 U    │ │ 15g      │ │ 0.85 U/h │ │ 155  │ │
│  │ ▁▃▅▇█▇▅▃│ │ ▇▅▃▁     │ │ ──═══──  │ │ @60m │ │
│  └──────────┘ └──────────┘ └──────────┘ └──────┘ │
│                                                    │
│  Last bolus: 4.2U @ 12:30  │  Last carbs: 45g     │
│  Control-IQ: Auto-correction active                │
│  Sensor: Dexcom G6 • 4d 12h remaining             │
└────────────────────────────────────────────────────┘
```

**Implementation**:
- Use WebSocket connection for <5 second updates
- Pull from Tandem Source API or Nightscout API every 1-5 minutes
- Animate glucose value transitions
- Show prediction band extending 60 min into the future
- Mini IOB decay curve (animated)
- Mini COB absorption curve
- Basal rate bar with temp basal indicators
- Color the entire background card border based on current glucose zone

---

## STEP 9: ALL METRICS (Nightscout parity + extensions)

Build EVERY metric from Nightscout reports, including:

### Nightscout Parity (must match exactly):
- TIR/TBR/TAR with 5-zone breakdown
- GMI and estimated A1C
- Mean, Median, StdDev, CV
- Sensor usage percentage
- Reading count
- Daily totals: insulin, carbs, boluses
- Basal/Bolus ratio
- AGP Report (14-day standard)
- Daily statistics
- Distribution chart
- Percentile chart
- Weekly success (days with TIR >70%)
- Calibrations
- Treatments (bolus/carb timeline)

### Extended GlucoVision Metrics:
- **GRI** (Glycemia Risk Index) — newest composite metric (Klonoff 2023)
- **MAGE** — Mean Amplitude of Glycemic Excursions
- **LBGI/HBGI** — Blood Glucose Risk Indices
- **ADRR** — Average Daily Risk Range  
- **MODD** — Mean of Daily Differences (day-to-day variability)
- **CONGA** — Continuous Overlapping Net Glycemic Action
- **Time in Tight Range** (70-140 mg/dL) — stricter metric
- **Hypo/Hyper event duration and recovery time**
- **Control-IQ intervention report** — how often does CIQ auto-correct and auto-suspend
- **Site performance degradation** — does BG worsen over 3-day infusion set life
- **Prediction accuracy tracking** — how well are our models doing

---

## STEP 10: AZURE CLOUD INTEGRATION

```python
# utils/azure.py
# Use Azure for:
# 1. Blob Storage — backup all data, store ML models
# 2. Azure Functions — serverless prediction + meal photo analysis
# 3. Table Storage or CosmosDB — optional cloud database for multi-device sync

# Minimal setup (Blob Storage only):
# pip install azure-storage-blob
# AZURE_STORAGE_CONNECTION_STRING in .env

# Advanced setup (Functions):
# az login
# func init glucovision-functions --python
# func new --name predict --template "HTTP trigger"
# func azure functionapp publish glucovision-app
```

---

## STEP 11: PROGRESSIVE WEB APP (FULL PWA — Not Just Responsive)

Build a **true PWA** that feels like a native app. Reference: Starbucks PWA (99.84% smaller than iOS app, 2x daily active users), Pinterest PWA (60% more engagement), Spotify PWA.

### PWA Manifest (manifest.json)
```json
{
  "name": "GlucoVision — Diabetes Intelligence",
  "short_name": "GlucoVision",
  "description": "AI-powered glucose monitoring, prediction & pump optimization",
  "start_url": "/",
  "display": "standalone",
  "orientation": "portrait",
  "background_color": "#0A0A0F",
  "theme_color": "#1A73E8",
  "icons": [
    { "src": "/icons/gv-192.png", "sizes": "192x192", "type": "image/png" },
    { "src": "/icons/gv-512.png", "sizes": "512x512", "type": "image/png" },
    { "src": "/icons/gv-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable" }
  ],
  "screenshots": [
    { "src": "/screenshots/dashboard.png", "sizes": "1280x720", "type": "image/png", "form_factor": "wide" },
    { "src": "/screenshots/mobile.png", "sizes": "750x1334", "type": "image/png", "form_factor": "narrow" }
  ],
  "categories": ["health", "medical"],
  "shortcuts": [
    { "name": "Live View", "url": "/live", "icons": [{ "src": "/icons/live.png", "sizes": "96x96" }] },
    { "name": "Log Meal", "url": "/meals/new", "icons": [{ "src": "/icons/meal.png", "sizes": "96x96" }] }
  ]
}
```

### Service Worker (Offline Support)
```javascript
// sw.js — Cache strategies:
// 1. App Shell (HTML/CSS/JS): Cache-first → always loads instantly
// 2. API data: Network-first, fallback to cache → shows last known data when offline
// 3. Images: Cache-first with expiry → meal photos cached locally
// 4. ML predictions: Network-only → never show stale predictions

// Offline indicator: show banner "Offline — showing last synced data"
// Background sync: queue meal logs + carb entries, sync when back online
```

### Mobile-First Design
```
┌─────────────────────────────┐
│  GlucoVision   [≡]  [📷]   │  ← Sticky header: hamburger + quick meal photo
│─────────────────────────────│
│                             │
│      142 mg/dL  ↗           │  ← Hero: current BG (giant font)
│      +2.3 mg/dL/min         │
│                             │
│  ████████████████████▒▒▒▒   │  ← Glucose trace + prediction
│  3h ago      NOW    +60m    │
│                             │
│  ┌─────┐ ┌─────┐ ┌─────┐   │
│  │ IOB │ │ COB │ │ Pred│   │  ← Info cards (tap for details)
│  │2.4U │ │ 15g │ │ 155 │   │
│  └─────┘ └─────┘ └─────┘   │
│                             │
│  TIR: 78% [ℹ️]  GMI: 6.8%  │  ← Metrics with info buttons
│  CV: 32% [ℹ️]   GRI: 12    │
│                             │
│─────────────────────────────│
│  🏠   📊   📷   ⚙️   👤   │  ← Bottom tab navigation (always visible)
│ Home Chart Meal Settings Me │
└─────────────────────────────┘
```

### Touch & Gesture Support
- **Swipe left/right**: Navigate between days on Daily View
- **Pinch to zoom**: Zoom into glucose charts for detail
- **Pull to refresh**: Sync latest data from pump/CGM
- **Long press on metric**: Show metric info modal (formula, target, interpretation)
- **Tap meal photo button**: Opens camera directly via `navigator.mediaDevices.getUserMedia`
- **All tap targets**: Minimum 44×44px (WCAG/Apple HIG)

### Push Notifications (via Service Worker)
```javascript
// Configurable alerts:
// - Predicted low in 30 minutes (BG forecast < 70)
// - Predicted high in 60 minutes (BG forecast > 250)
// - Weekly summary ready
// - Settings advisor has new recommendations
// User controls notification frequency and thresholds
```

### Offline Data Strategy
```python
# What works offline:
# - View cached glucose history (last 7 days)
# - View cached metrics and charts
# - Log meals manually (queued for sync)
# - View cached predictions (marked as potentially stale)
# What requires network:
# - New predictions from ML models
# - Cloud meal photo analysis (local YOLO still works offline!)
# - Tandem/Nightscout sync
# - Azure backup
```

---

## DESIGN PRINCIPLES

1. **Dark mode first** — OLED-friendly blacks (#0A0A0F) with vivid glucose trace colors
2. **Glucose trace is sacred** — The glucose line is always the hero. Use green (#10B981) for in-range, red (#EF4444) for low, amber (#F59E0B) for high
3. **Animate everything** — Smooth transitions between glucose readings, animated IOB decay, prediction band that "breathes"
4. **Medical-grade accuracy** — Every formula must match published clinical standards. Reference the paper/guideline for each metric.
5. **Progressive disclosure** — Overview first, drill down to details on click
6. **Accessibility** — Color-blind friendly palette, screen reader labels, high contrast mode
7. **Local-first** — Health data stays on device by default. Cloud sync is opt-in.
8. **⚠️ Always show disclaimer** — "This is not medical advice. Consult your endocrinologist before changing pump settings."

---

## BUILD ORDER

**Methodology: TDD (Test-Driven Development) — write tests FIRST, then implement.**

1. ✅ Run data discovery script
2. ✅ Build CSV parser + SQLite storage (session 1 - 2026-03-02)
   - discover_data.py: converted all print() to logging, split into single-responsibility helpers
   - src/database/connection.py: init_db(), get_connection() with rollback, 3-table schema
   - src/services/parser.py: parse_tandem_csv() splits Tandem 3-section CSV into cgm/bg/bolus DataFrames
   - import_csv.py: fixed import paths (src.*), fixed sys.path, imports 14,431 CGM + 348 BG + 647 bolus rows
   - tests/unit/test_parser.py + test_database.py: 33 tests, all green
3. Set up Redis server + write cache utility + rate limiter
4. **Write metric tests** (test_metrics.py) — ALL metric formulas tested before coding
5. Build ALL metrics engine — make tests pass one by one (Nightscout parity first, then extensions)
6. Add metric info data (MetricInfo interface with formula, target, interpretation, source)
7. Build FastAPI backend with REST + WebSocket + Redis cache middleware + rate limiting
8. Build React frontend: Dashboard with metric cards + TIR donut + ℹ️ info buttons
9. Build AGP chart + Spaghetti plot
10. Build Live View (AndroidAPS-style)
11. ✅ Integrate tconnectsync for Tandem pump data (Session 2 - via TandemAdapter & NightscoutAdapter)
12. **Write prediction tests** → Implement prediction engine (Ridge → LSTM → Gluformer)
13. Implement personal fine-tuning (transfer learning on user's data after 14+ days)
14. Build anomaly detection + root cause analysis
15. Build meal photo estimation (local YOLOv8n + USDA first, then cloud GPT-4o-mini fallback)
16. Build settings advisor (IC/ISF/Basal suggestions)
17. Build pattern detection + insights
18. Build heatmap calendar + box plots + advanced charts
19. Add Azure integration (blob storage + functions)
20. Build full PWA (manifest, service worker, offline support, push notifications)
21. PDF report generation
22. Final testing: run full test suite, ensure all metrics match clinical standards

**Next: step 3 — Redis caching layer + rate limiter.**

---

*GlucoVision v2.0 — Built with ❤️ for the T1D community*
*"We Are Not Waiting"*

---

## ⚠️ V2.1 ADDENDUM — MUST READ: GLUCOVISION_V2.1_ADDENDUM.md

The following changes are documented in the addendum file and MUST be applied:

### Critical Additions (v2.1)
1. **Redis Caching** — 3-tier cache (hot/warm/cold), cache invalidation on data change, `@cached` decorator for all expensive operations
2. **Hardware Profile** — Target: Intel i7 / 16GB RAM. Max ~7GB for all ML models. Max 1 concurrent ML inference (Redis lock).
3. **ML Model Clarification** — All 3 models predict the SAME thing (future BG) but with different approaches. Ridge=static patterns, LSTM=temporal sequences, Gluformer=long-range attention. Ensemble combines them weighted by recent accuracy.
4. **Personal Fine-Tuning** — Ridge retrains nightly (10s), LSTM weekly (5-10min), Gluformer monthly (15-30min) on YOUR data. Auto-retrain via APScheduler.
5. **Rate Limiting** — slowapi + Redis. ML: 10/min, meals: 5/min, upload: 3/min, retrain: 1/hour
6. **Meal Vision: Hybrid** — Tier 1: Moondream2 local (free, 2GB). Tier 2: Claude/GPT-4o mini API ($0.003-0.01/photo). YOLO+USDA as lightweight option.
7. **Full PWA** — Service worker (offline-first), Web Push notifications (hypo/hyper alerts), share target, shortcuts, manifest with maskable icons, View Transitions API
8. **Metric Info Buttons** — Every metric card has ℹ️ → bottom sheet with formula, good range, why it matters, source citation
9. **TDD** — Write ALL tests BEFORE implementation. pytest with coverage. Tests define behavior, implementation makes them pass.

### Updated Build Order
For each phase: (1) Write tests → (2) Run tests (all fail) → (3) Implement → (4) Run tests (all pass) → (5) Refactor

### Updated Total: ~226 hours across 12 weeks
