# GlucoVision v2.1 — Addendum to PRD & Claude Code Prompt

> **This document supplements CLAUDE_CODE_PROMPT_V2.md and GlucoVision_PRD_V2.docx.**
> Apply these changes ON TOP of the existing v2.0 specifications.

---

## ADD-1: Redis Caching Layer

### Overview
Add Redis as a caching layer to eliminate redundant CSV parsing, metric recalculation, and ML inference. Reduces response times from seconds to milliseconds for repeated requests.

### Setup
```bash
# Docker (recommended)
docker run -d --name glucovision-redis -p 6379:6379 redis:7-alpine --maxmemory 256mb --maxmemory-policy allkeys-lru

# Or install locally
sudo apt install redis-server
```

Add to `requirements.txt`: `redis>=5.0.0`

### Cache Architecture — Three Tiers

| Tier | TTL | Contents | Key Pattern |
|------|-----|----------|-------------|
| **Hot** | 5 min | Live BG value, current IOB, current COB, trend arrow | `live:{metric}` |
| **Warm** | 1 hour | Dashboard metrics (TIR, GMI, CV, etc.), AGP data, chart data | `metrics:{period}:{metric_name}` |
| **Cold** | 24 hours | Parsed CSV data (by file hash), ML predictions, settings analysis | `parsed:{file_sha256}`, `pred:{model}:{horizon}:{date}` |

### Cache Key Strategy
- **CSV uploads:** SHA256 hash of file content → same file = instant response
- **Metrics:** `metrics:{start_date}:{end_date}:{metric_name}` → same date range = cached
- **Predictions:** `pred:{model}:{horizon_min}:{timestamp}` → same prediction window = cached
- **Live data:** `live:glucose:latest`, `live:iob`, `live:cob` → short TTL, always fresh

### Cache Invalidation Rules
1. New data upload → invalidate all `metrics:*` keys that overlap the uploaded date range
2. New sync from Tandem/Nightscout → invalidate `live:*` and affected `metrics:*`
3. Model retrain → invalidate all `pred:{model}:*` keys
4. Settings change → invalidate `analysis:settings:*`
5. Manual: provide `/api/cache/clear` endpoint for full flush

### Implementation

```python
# backend/app/services/cache.py
import redis
import json
import hashlib
from functools import wraps
from typing import Optional

class CacheService:
    def __init__(self, url: str = "redis://localhost:6379"):
        self.r = redis.from_url(url, decode_responses=True)
    
    def get(self, key: str) -> Optional[dict]:
        val = self.r.get(key)
        return json.loads(val) if val else None
    
    def set(self, key: str, value, ttl: int = 3600):
        self.r.setex(key, ttl, json.dumps(value, default=str))
    
    def invalidate_pattern(self, pattern: str):
        """Delete all keys matching pattern, e.g. 'metrics:*'"""
        cursor = 0
        while True:
            cursor, keys = self.r.scan(cursor, match=pattern, count=100)
            if keys:
                self.r.delete(*keys)
            if cursor == 0:
                break
    
    def file_hash(self, content: bytes) -> str:
        return hashlib.sha256(content).hexdigest()[:16]

cache = CacheService()

# Decorator for automatic caching
def cached(prefix: str, ttl: int = 3600):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Build cache key from function args
            key_data = f"{prefix}:{str(args)}:{str(sorted(kwargs.items()))}"
            key = f"{prefix}:{hashlib.md5(key_data.encode()).hexdigest()[:12]}"
            
            hit = cache.get(key)
            if hit is not None:
                return hit
            
            result = await func(*args, **kwargs)
            cache.set(key, result, ttl)
            return result
        return wrapper
    return decorator
```

### Usage in Endpoints

```python
# Upload endpoint — cache parsed data
@router.post("/upload")
async def upload_csv(file: UploadFile):
    content = await file.read()
    file_hash = cache.file_hash(content)
    
    cached_data = cache.get(f"parsed:{file_hash}")
    if cached_data:
        return {"message": "Data loaded from cache", "data": cached_data}
    
    parsed = parse_csv(content)
    cache.set(f"parsed:{file_hash}", parsed, ttl=86400)  # 24h
    cache.invalidate_pattern("metrics:*")  # invalidate computed metrics
    return {"message": "Data parsed and cached", "data": parsed}

# Metrics endpoint — cache computed results  
@cached("metrics:tir", ttl=3600)
async def calculate_tir(start_date: str, end_date: str):
    readings = await get_readings(start_date, end_date)
    return compute_tir(readings)
```

### Expected Performance Gains

| Operation | Without Cache | With Cache (hit) | Speedup |
|-----------|--------------|------------------|---------|
| CSV parse (100K rows) | 2-5 sec | < 50 ms | 40-100x |
| TIR + all basic metrics | 500-800 ms | < 30 ms | 15-25x |
| AGP computation (14 days) | 1-3 sec | < 50 ms | 20-60x |
| ML prediction (ensemble) | 5-10 sec | < 50 ms | 100-200x |
| Dashboard load (all widgets) | 3-8 sec | < 200 ms | 15-40x |

---

## ADD-2: Hardware Profile — Intel i7 / 16GB RAM

### System Resource Budget

| Component | RAM Allocation | CPU Notes |
|-----------|---------------|-----------|
| FastAPI backend | ~200 MB | Async, low CPU |
| Redis | 256 MB (capped) | Negligible CPU |
| SQLite | ~100 MB | I/O bound |
| Ridge + RF model | ~100 MB | < 0.5s inference |
| LSTM model (loaded) | ~1.5 GB | 1-2s inference |
| Gluformer-tiny (loaded) | ~2.5 GB | 2-3s inference |
| Moondream2 (meal vision, if local) | ~2 GB | 3-5s inference |
| React dev server / browser | ~500 MB | — |
| **Total peak** | **~7.2 GB** | **Leaves ~8.8 GB free** |

### ML Concurrency Rules
- **Max 1 ML inference at a time** — use Redis-based lock
- **Queue system:** If prediction requested while another is running, return last cached result
- **Model loading:** Load Ridge/RF on startup (tiny). Lazy-load LSTM and Gluformer on first prediction request. Keep loaded in memory after first use.
- **Training jobs:** Run retraining ONLY during idle periods (no active predictions). Use `nice -n 19` for CPU scheduling.

### Config

```python
# backend/app/config.py
HARDWARE_PROFILE = {
    "cpu": "i7",
    "ram_gb": 16,
    "gpu": None,  # CPU-only inference
    "max_concurrent_ml": 1,
    "ml_timeout_seconds": 30,
    "max_model_ram_gb": 7,  # Leave 9 GB for system + browser
    "enable_gluformer": True,   # True for 16GB
    "enable_lstm": True,        # True for 16GB
    "enable_local_vision": True, # Moondream2 for offline meal photos
}
```

---

## ADD-3: ML Prediction Models — Clarification

### All Three Models Predict the SAME Thing: Future Blood Glucose
They are NOT redundant — each uses a fundamentally different approach, and their errors are uncorrelated. Combining them (ensemble) produces more accurate predictions than any single model.

### What Makes Each Model Different

| | Ridge + Random Forest | LSTM (GluPredKit) | Gluformer-tiny |
|---|---|---|---|
| **Learning approach** | Statistical correlations between features at a single point in time | Sequential patterns — how the *trajectory* of glucose over time predicts the future | Attention-based — weighs all past readings simultaneously, finding long-range dependencies |
| **Input** | Feature vector: current BG, BG delta, IOB, COB, time of day, day of week | Time series: last 2-4 hours of BG values (sequence of ~24-48 readings) | Time series: last 4-8 hours of BG values + timestamps |
| **Best horizon** | 15 min (short extrapolation) | 30-60 min (momentum & trends) | 60-180 min (complex patterns, e.g., "this breakfast pattern leads to afternoon crash") |
| **Unique output** | Feature importance (which factor matters most right now) | Hidden state (captures current glucose "momentum") | **Uncertainty estimate** (log_var) — tells you HOW CONFIDENT it is |
| **Analogy** | Looking at a snapshot and guessing what happens next | Watching a video clip and predicting the next scene | Reading the entire day's story and predicting the ending |
| **Training speed (your i7)** | ~10 seconds | ~5-10 minutes | ~15-30 minutes |
| **Inference speed** | < 0.5s | 1-2s | 2-3s |

### Ensemble Combination Strategy

```python
# Weighted average based on recent accuracy
# Each model's weight = 1 / (recent_rmse ^ 2)
# Models that have been more accurate recently get more influence

def ensemble_predict(ridge_pred, lstm_pred, gluformer_pred, recent_rmse: dict):
    weights = {m: 1.0 / (rmse ** 2) for m, rmse in recent_rmse.items()}
    total_w = sum(weights.values())
    
    prediction = (
        weights["ridge"] * ridge_pred +
        weights["lstm"] * lstm_pred +
        weights["gluformer"] * gluformer_pred
    ) / total_w
    
    # Confidence band from Gluformer uncertainty + model disagreement
    model_std = np.std([ridge_pred, lstm_pred, gluformer_pred])
    gluformer_std = np.exp(gluformer_log_var / 2)
    confidence_band = max(model_std, gluformer_std) * 1.96  # 95% CI
    
    return prediction, confidence_band
```

### User-Facing Display
Show ONE prediction line (ensemble) with a confidence band (shaded area). Don't show 3 separate lines — that's confusing. Optionally, in a "model details" expandable section, show individual model predictions and their recent RMSE scores.

---

## ADD-4: Personal Fine-Tuning (Training on YOUR Data)

### Overview
All models improve significantly when trained/fine-tuned on YOUR personal CGM data. This is a major advantage of running locally — your data never leaves your machine.

### Per-Model Personalization

**Ridge + Random Forest (retrain nightly)**
- Trains FROM SCRATCH on your last 30 days of data
- Features: BG, BG delta (5/15/30 min), IOB, COB, time of day, day of week, hours since last meal, hours since last bolus
- Takes ~10 seconds on your i7
- No pre-trained weights needed — learns YOUR patterns directly
- Schedule: Every night at 3 AM (via APScheduler)

**LSTM (retrain weekly)**
- Transfer learning: starts from weights pre-trained on public datasets (Ohio T1DM, OpenAPS donated data pool)
- Fine-tunes on YOUR last 30-90 days of data
- Adapts to your insulin sensitivity, carb ratios, exercise patterns, dawn phenomenon
- Takes ~5-10 minutes on i7 CPU
- Schedule: Every Sunday at 3 AM
- Learning rate: 0.0001 (10x lower than initial training to avoid catastrophic forgetting)

**Gluformer-tiny (retrain monthly)**
- Loads pre-trained HuggingFace weights (trained on general T1D population)
- Freezes early layers (general glucose dynamics) — only fine-tunes final attention layers + prediction head
- YOUR data teaches it your personal response patterns
- Takes ~15-30 minutes on i7 CPU
- Schedule: 1st of each month at 3 AM
- Uses LoRA-style fine-tuning if available to reduce memory

### Auto-Retrain Pipeline

```python
# backend/app/services/auto_retrain.py
from apscheduler.schedulers.asyncio import AsyncIOScheduler

scheduler = AsyncIOScheduler()

@scheduler.scheduled_job('cron', hour=3, minute=0)  # Every night
async def retrain_ridge():
    data = await load_personal_data(days=30)
    if len(data) < 1000:  # Need minimum data
        return
    ridge_model.fit(data.features, data.targets)
    evaluate_and_update_weights(ridge_model, "ridge")
    cache.invalidate_pattern("pred:ridge:*")

@scheduler.scheduled_job('cron', day_of_week='sun', hour=3)  # Weekly
async def retrain_lstm():
    data = await load_personal_data(days=90)
    if len(data) < 5000:
        return
    lstm_model.fine_tune(data, epochs=50, lr=1e-4, batch_size=32)
    evaluate_and_update_weights(lstm_model, "lstm")
    cache.invalidate_pattern("pred:lstm:*")

@scheduler.scheduled_job('cron', day=1, hour=3)  # Monthly
async def retrain_gluformer():
    data = await load_personal_data(days=90)
    if len(data) < 10000:
        return
    gluformer.fine_tune_last_layers(data, epochs=20, lr=5e-5)
    evaluate_and_update_weights(gluformer, "gluformer")
    cache.invalidate_pattern("pred:gluformer:*")

async def evaluate_and_update_weights(model, name: str):
    """Evaluate on last 48h holdout and update ensemble weights"""
    holdout = await load_personal_data(days=2)
    rmse = model.evaluate(holdout)
    await save_model_rmse(name, rmse)
    # Ensemble weights auto-update based on stored RMSE values
```

### Minimum Data Requirements

| Model | Minimum to Train | Optimal | Notes |
|-------|-----------------|---------|-------|
| Ridge + RF | 7 days (~2000 readings) | 30 days | Works with less data but less accurate |
| LSTM | 14 days (~4000 readings) | 90 days | Transfer learning helps with less data |
| Gluformer | 30 days (~8000 readings) | 90+ days | Pre-trained weights carry most of the weight |

### Accuracy Improvement Timeline (Expected)

| Timeframe | RMSE Improvement vs Generic | Notes |
|-----------|---------------------------|-------|
| Day 1 (no personal data) | Baseline | Pre-trained weights only |
| After 7 days | ~10% better | Ridge learns your basics |
| After 30 days | ~15-20% better | LSTM fine-tuned, Ridge solid |
| After 90 days | ~20-30% better | All models personalized, ensemble optimal |

---

## ADD-5: Rate Limiting

### Implementation

```python
# backend/app/middleware/rate_limiter.py
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri="redis://localhost:6379/1",  # Use Redis DB 1 for rate limits
    default_limits=["60/minute"]
)
```

### Per-Endpoint Limits

| Endpoint Category | Rate Limit | Reason |
|-------------------|-----------|--------|
| `GET /api/live/*` | 60/min | WebSocket preferred, HTTP fallback generous |
| `GET /api/metrics/*` | 30/min | Cached, fast |
| `POST /api/upload` | 3/min | CPU-heavy CSV parsing |
| `POST /api/predict` | 10/min | ML inference, 1 concurrent max |
| `POST /api/meals/photo` | 5/min | API costs if using cloud vision |
| `GET /api/settings-advisor/*` | 5/min | Heavy analysis |
| `POST /api/cache/clear` | 1/min | Prevent abuse |
| `POST /api/retrain` | 1/hour | Very CPU intensive |

### ML Inference Queue (Redis-based)

```python
# Only 1 ML inference at a time to protect CPU
import redis

ML_LOCK_KEY = "ml:inference:lock"
ML_LOCK_TTL = 30  # seconds — auto-release if inference crashes

async def run_prediction_with_lock(model, input_data):
    lock = cache.r.lock(ML_LOCK_KEY, timeout=ML_LOCK_TTL)
    
    if not lock.acquire(blocking=False):
        # Another inference running — return last cached prediction
        cached = cache.get(f"pred:ensemble:latest")
        if cached:
            return {**cached, "from_cache": True}
        # If no cache, wait (blocking with timeout)
        lock.acquire(blocking=True, blocking_timeout=10)
    
    try:
        result = await model.predict(input_data)
        cache.set(f"pred:ensemble:latest", result, ttl=300)
        return result
    finally:
        lock.release()
```

### Azure Function Rate Limits (if using serverless)
```json
// host.json
{
  "extensions": {
    "http": {
      "maxConcurrentRequests": 2,
      "maxOutstandingRequests": 5
    }
  }
}
```

---

## ADD-6: Meal Photo Carb Estimation — Revised Approach

### Open-Source Analysis (Repos Reviewed)

| Repository | Verdict | Issue |
|------------|---------|-------|
| january-ai/food-scan-benchmarks | ❌ Benchmark suite only | Not a deployable model, just evaluation code |
| Azizsin7/See-Sense | ❌ Thesis prototype | Not production-ready, limited food database |
| AlexGraikos/food_volume_estimation | ❌ Too old (2020) | 20GB+ models, outdated architecture |

### Recommended: Hybrid Local + Cloud Approach

**Tier 1 — Local/Free (Moondream2 + USDA Database)**
- Model: `vikhyatk/moondream2` from HuggingFace (1.8B params, ~2GB RAM)
- Workflow: Photo → Moondream2 identifies foods ("grilled chicken breast, ~6oz, rice, ~1 cup, steamed broccoli") → Look up each item in USDA FoodData Central database (downloadable, ~500MB JSON) → Sum carbs
- Accuracy: ~70-80% for common foods
- Speed: 3-5 seconds on your i7
- Cost: **Free, unlimited**
- Best for: Quick estimates, offline use, no API dependency

**Tier 2 — Cloud/Accurate (Claude Sonnet or GPT-4o mini Vision)**
- Workflow: Photo → Base64 encode → Send to API with prompt → Get structured JSON with foods, portions, carbs
- Prompt template:
```
Analyze this meal photo. For each food item, estimate:
1. Food name
2. Estimated portion size (use plate as ~10" reference)
3. Estimated carbohydrates in grams

Return JSON: {"items": [{"food": "...", "portion": "...", "carbs_g": N}], "total_carbs_g": N, "confidence": "high/medium/low"}

Be conservative — slightly overestimate carbs for insulin dosing safety.
```
- Accuracy: ~85-95% for common foods
- Speed: 1-3 seconds
- Cost per photo: GPT-4o mini = ~$0.003, Claude Sonnet = ~$0.01

**Tier 3 — YOLO + Nutrition API (lightweight alternative)**
- Model: YOLOv8-nano (6MB) for food detection/classification
- Fine-tune on Food-101 dataset (101 food categories)
- Nutrition lookup: Edamam API (free: 100 calls/day) or USDA FoodData Central API (free, unlimited)
- Accuracy: ~60-70% (limited to 101 categories)
- Cost: Free if using USDA API

### Azure Function Cost for Cloud Vision

| Usage | Compute Cost | API Cost (GPT-4o mini) | Total/Month |
|-------|-------------|----------------------|-------------|
| 5 photos/day (150/month) | < $0.05 | ~$0.45 | **~$0.50** |
| 10 photos/day (300/month) | < $0.10 | ~$0.90 | **~$1.00** |
| 20 photos/day (600/month) | < $0.15 | ~$1.80 | **~$2.00** |

### User Flow
1. User taps "Log Meal" → camera opens (or pick from gallery)
2. Photo captured → show "Analyzing..." with skeleton loader
3. If offline or user preference = local → Moondream2
4. If online and user preference = accurate → Cloud API
5. Show results: list of detected foods with editable carb counts
6. User confirms/adjusts → logs meal with total carbs + original photo

---

## ADD-7: Progressive Web App — Full Implementation

### Go Beyond Basic PWA

Reference: Examples like Starbucks PWA, Pinterest PWA, Spotify PWA from the onilab.com article.

### Service Worker Strategy

```javascript
// sw.js — Stale-While-Revalidate for API, Cache-First for assets
const CACHE_NAME = 'glucovision-v2';
const STATIC_ASSETS = [
  '/', '/index.html', '/manifest.json',
  '/icons/icon-192.png', '/icons/icon-512.png',
  // All JS/CSS chunks
];

// Install: pre-cache all static assets
self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(CACHE_NAME).then(c => c.addAll(STATIC_ASSETS))
  );
});

// Fetch strategy
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  
  if (url.pathname.startsWith('/api/')) {
    // API: Network-first, fallback to cache
    e.respondWith(
      fetch(e.request)
        .then(r => {
          // Cache successful API responses (except POST)
          if (e.request.method === 'GET') {
            const clone = r.clone();
            caches.open('api-cache').then(c => c.put(e.request, clone));
          }
          return r;
        })
        .catch(() => caches.match(e.request))  // Offline fallback
    );
  } else {
    // Static: Cache-first
    e.respondWith(
      caches.match(e.request).then(r => r || fetch(e.request))
    );
  }
});
```

### Push Notifications

```javascript
// Glucose alerts via Web Push API
// Backend sends push when:
// - BG < 70 for > 10 minutes (hypo alert)
// - BG > 250 for > 30 minutes (hyper alert)  
// - Predicted hypo in < 45 minutes
// - No CGM data for > 20 minutes (sensor alert)

// User configures alert thresholds in settings
```

### Full manifest.json

```json
{
  "name": "GlucoVision — Diabetes Intelligence",
  "short_name": "GlucoVision",
  "description": "AI-powered glucose prediction and diabetes analytics",
  "start_url": "/",
  "display": "standalone",
  "orientation": "portrait-primary",
  "theme_color": "#0A0A0F",
  "background_color": "#0A0A0F",
  "categories": ["health", "medical", "lifestyle"],
  "icons": [
    { "src": "/icons/icon-72.png", "sizes": "72x72", "type": "image/png" },
    { "src": "/icons/icon-96.png", "sizes": "96x96", "type": "image/png" },
    { "src": "/icons/icon-128.png", "sizes": "128x128", "type": "image/png" },
    { "src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png" },
    { "src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png" },
    { "src": "/icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable" }
  ],
  "shortcuts": [
    {
      "name": "Live View",
      "short_name": "Live",
      "url": "/live",
      "icons": [{ "src": "/icons/shortcut-live.png", "sizes": "96x96" }]
    },
    {
      "name": "Log Meal",
      "short_name": "Meal",
      "url": "/meals/new",
      "icons": [{ "src": "/icons/shortcut-meal.png", "sizes": "96x96" }]
    },
    {
      "name": "Dashboard",
      "short_name": "Dashboard",
      "url": "/dashboard",
      "icons": [{ "src": "/icons/shortcut-dashboard.png", "sizes": "96x96" }]
    }
  ],
  "share_target": {
    "action": "/meals/share",
    "method": "POST",
    "enctype": "multipart/form-data",
    "params": {
      "files": [{ "name": "photo", "accept": ["image/jpeg", "image/png", "image/webp"] }]
    }
  },
  "screenshots": [
    { "src": "/screenshots/live.png", "sizes": "1080x1920", "type": "image/png", "form_factor": "narrow", "label": "Live glucose view" },
    { "src": "/screenshots/dashboard.png", "sizes": "1080x1920", "type": "image/png", "form_factor": "narrow", "label": "Dashboard overview" }
  ]
}
```

### Mobile-Specific UX Features
- **View Transitions API:** Smooth animated transitions between pages (not just route changes)
- **Pull-to-refresh:** On live view, pull down to force data sync
- **Haptic feedback:** `navigator.vibrate(50)` on meal photo capture, bolus log confirmation
- **Swipe navigation:** Swipe left/right on daily view to change dates (via touch event handlers)
- **Bottom sheet modals:** Metric info, meal details, settings suggestions — slide up from bottom
- **Skeleton screens:** Show loading skeletons shaped like the actual content while data loads
- **Optimistic UI:** Show meal log immediately, sync to backend in background

---

## ADD-8: Metric Info Buttons

### Component Design

Every metric card includes an ℹ️ icon button in the top-right corner. Tapping it opens a bottom sheet (mobile) or side panel (desktop) with:

```typescript
// frontend/src/types/MetricInfo.ts
interface MetricInfo {
  name: string;
  abbreviation: string;
  description: string;         // Plain English, 1-2 sentences
  formula: string;             // LaTeX or code notation
  formula_explanation: string; // What each variable means
  good_range: {
    label: string;             // e.g., "> 70%"
    min?: number;
    max?: number;
    color: "green" | "amber" | "red";
  };
  why_it_matters: string;      // Clinical significance
  source: string;              // Paper citation
  source_year: number;
}
```

### Metric Info Database

```typescript
// frontend/src/data/metricInfo.ts
export const METRIC_INFO: Record<string, MetricInfo> = {
  tir: {
    name: "Time In Range",
    abbreviation: "TIR",
    description: "Percentage of CGM readings between 70-180 mg/dL — the primary measure of glycemic control.",
    formula: "(readings_in_range / total_readings) × 100",
    formula_explanation: "readings_in_range = number of CGM values ≥ 70 and ≤ 180 mg/dL",
    good_range: { label: "> 70%", min: 70, color: "green" },
    why_it_matters: "Each 5% increase in TIR is associated with clinically meaningful improvements in HbA1c. TIR > 70% correlates with HbA1c < 7%.",
    source: "Battelino et al., Clinical Targets for CGM Data Interpretation, Diabetes Care 2019",
    source_year: 2019
  },
  gmi: {
    name: "Glucose Management Indicator",
    abbreviation: "GMI",
    description: "Estimated HbA1c based on average CGM glucose. Replaced the older 'eA1C' terminology.",
    formula: "GMI = 3.31 + 0.02392 × mean_glucose_mg_dl",
    formula_explanation: "mean_glucose_mg_dl = arithmetic mean of all CGM readings in mg/dL",
    good_range: { label: "< 7.0%", max: 7.0, color: "green" },
    why_it_matters: "Provides a lab-free estimate of A1C. Note: GMI can differ from lab A1C by ±0.5% due to individual hemoglobin glycation rates.",
    source: "Bergenstal et al., Glucose Management Indicator, Diabetes Care 2018",
    source_year: 2018
  },
  cv: {
    name: "Coefficient of Variation",
    abbreviation: "CV",
    description: "Measures glucose variability as a percentage. Lower is more stable.",
    formula: "CV = (standard_deviation / mean) × 100",
    formula_explanation: "SD and mean calculated from all CGM readings in the period",
    good_range: { label: "< 36%", max: 36, color: "green" },
    why_it_matters: "CV < 36% indicates stable glucose. CV ≥ 36% is associated with increased hypoglycemia risk regardless of mean glucose.",
    source: "Monnier et al., Diabetes Care 2003; Danne et al., Diabetes Care 2017",
    source_year: 2017
  },
  gri: {
    name: "Glycemia Risk Index",
    abbreviation: "GRI",
    description: "The newest composite metric combining time below and above range into a single 0-100 risk score.",
    formula: "GRI = (3.0 × VLow%) + (2.4 × Low%) + (1.6 × VHigh%) + (0.8 × High%)",
    formula_explanation: "VLow = % < 54, Low = % 54-70, High = % 180-250, VHigh = % > 250",
    good_range: { label: "< 20", max: 20, color: "green" },
    why_it_matters: "Single number that captures overall glycemic risk. Weights hypoglycemia more heavily than hyperglycemia (matching clinical severity). Easier to track over time than 5 separate TIR zones.",
    source: "Klonoff et al., J Diabetes Sci Technol 2023",
    source_year: 2023
  },
  mage: {
    name: "Mean Amplitude of Glycemic Excursions",
    abbreviation: "MAGE",
    description: "Average size of significant glucose swings (excursions greater than 1 standard deviation).",
    formula: "MAGE = mean(|excursions| where |excursion| > 1 SD)",
    formula_explanation: "Identify peaks and nadirs, calculate excursions, keep only those > 1 SD of all readings",
    good_range: { label: "< 60 mg/dL", max: 60, color: "green" },
    why_it_matters: "Captures the amplitude of glucose swings independent of mean glucose. High MAGE indicates dangerous rollercoaster patterns even if average BG looks normal.",
    source: "Service et al., Diabetes 1970",
    source_year: 1970
  },
  // ... similar entries for ALL 30+ metrics:
  // lbgi, hbgi, adrr, modd, conga, j_index, m_value,
  // time_in_tight_range, dawn_phenomenon_score, 
  // post_meal_spike_score, nocturnal_hypo_risk,
  // prediction_accuracy_rmse, settings_optimization_score,
  // control_iq_intervention_rate, site_performance,
  // sensor_usage, basal_bolus_ratio, total_daily_insulin,
  // total_daily_carbs, mean_glucose, median_glucose, std_dev
};
```

### UI Component

```tsx
// frontend/src/components/MetricInfoButton.tsx
// Renders ℹ️ button → opens bottom sheet with:
// - Metric name + abbreviation
// - Description (plain English)
// - Your current value + color indicator (green/amber/red)
// - Formula with explanation
// - "What's good" range visual bar
// - "Why it matters" clinical note  
// - Source citation (linkable)

// Mobile: slides up as bottom sheet (60% screen height)
// Desktop: opens as side panel or tooltip popover
```

---

## ADD-9: Test-Driven Development (TDD)

### Philosophy
Write ALL metric tests BEFORE implementing the metrics. Tests define the expected behavior. Implementation makes them pass.

### Test Structure

```
tests/
├── test_metrics_basic.py          # TIR, TBR, TAR, Mean, Median, SD, CV
├── test_metrics_advanced.py       # GMI, GRI, MAGE, LBGI, HBGI, ADRR, MODD, CONGA, J-Index
├── test_iob_cob.py               # Insulin-on-board, carbs-on-board calculations
├── test_predictions.py            # ML model outputs, ensemble logic
├── test_anomaly_detection.py      # Unannounced meals, root cause analysis
├── test_settings_advisor.py       # IC, ISF, basal recommendations
├── test_parser.py                 # CSV parsing for all formats
├── test_cache.py                  # Redis caching behavior
├── test_rate_limiter.py           # Rate limiting behavior
├── test_api_endpoints.py          # FastAPI endpoint integration tests
└── conftest.py                    # Shared fixtures (sample data generators)
```

### Sample Test File (Write FIRST)

```python
# tests/test_metrics_basic.py
import pytest
import numpy as np

# These functions don't exist yet — tests define what they SHOULD do
from app.services.metrics import (
    calculate_tir, calculate_tbr, calculate_tar,
    calculate_mean, calculate_median, calculate_std,
    calculate_cv, calculate_sensor_usage
)

# ── Fixtures ──
@pytest.fixture
def normal_readings():
    """Typical T1D day: mostly in range with some excursions"""
    return [110, 120, 135, 150, 165, 180, 195, 175, 140, 100, 85, 70, 
            95, 110, 130, 160, 200, 220, 185, 150, 120, 105, 95, 88]

@pytest.fixture
def perfect_readings():
    """All in range"""
    return [100, 110, 120, 130, 140, 150, 160, 170, 175, 100]

@pytest.fixture
def all_low_readings():
    return [40, 45, 50, 55, 60, 65]

@pytest.fixture
def empty_readings():
    return []

# ── TIR Tests ──
class TestTIR:
    def test_basic_calculation(self, normal_readings):
        tir = calculate_tir(normal_readings, low=70, high=180)
        # Count manually: 110,120,135,150,165,180,175,140,100,85,70,95,110,130,160,185,150,120,105,95,88
        # In range (70-180): 110,120,135,150,165,180,175,140,100,85,70,95,110,130,160,150,120,105,95,88 = 20
        # Out: 195, 200, 220 = 3 above, 0 below... wait let me recount
        # 70 ≤ x ≤ 180: 110✓ 120✓ 135✓ 150✓ 165✓ 180✓ 195✗ 175✓ 140✓ 100✓ 85✓ 70✓ 95✓ 110✓ 130✓ 160✓ 200✗ 220✗ 185✗ 150✓ 120✓ 105✓ 95✓ 88✓
        # 20 in range / 24 total = 83.33%
        assert tir == pytest.approx(83.33, rel=0.01)
    
    def test_all_in_range(self, perfect_readings):
        assert calculate_tir(perfect_readings) == 100.0
    
    def test_none_in_range(self, all_low_readings):
        assert calculate_tir(all_low_readings) == 0.0
    
    def test_empty_returns_none(self, empty_readings):
        assert calculate_tir(empty_readings) is None
    
    def test_single_reading_in_range(self):
        assert calculate_tir([120]) == 100.0
    
    def test_single_reading_out_of_range(self):
        assert calculate_tir([250]) == 0.0
    
    def test_boundary_low_inclusive(self):
        """70 is IN range"""
        assert calculate_tir([70]) == 100.0
    
    def test_boundary_high_inclusive(self):
        """180 is IN range"""
        assert calculate_tir([180]) == 100.0
    
    def test_just_below_low(self):
        """69 is OUT of range"""
        assert calculate_tir([69]) == 0.0
    
    def test_just_above_high(self):
        """181 is OUT of range"""
        assert calculate_tir([181]) == 0.0

# ── GMI Tests ──
class TestGMI:
    def test_formula(self):
        """GMI = 3.31 + 0.02392 × mean_glucose"""
        from app.services.metrics import calculate_gmi
        assert calculate_gmi(150) == pytest.approx(6.898, abs=0.001)
    
    def test_low_glucose(self):
        assert calculate_gmi(100) == pytest.approx(5.702, abs=0.001)
    
    def test_high_glucose(self):
        assert calculate_gmi(200) == pytest.approx(8.094, abs=0.001)
    
    def test_returns_none_for_no_data(self):
        assert calculate_gmi(None) is None

# ── CV Tests ──
class TestCV:
    def test_stable(self):
        """Low variability → CV < 36%"""
        from app.services.metrics import calculate_cv
        readings = [100, 105, 110, 95, 100, 102, 98]
        assert calculate_cv(readings) < 36
    
    def test_unstable(self):
        """Wild swings → CV >= 36%"""
        readings = [50, 200, 60, 250, 70, 300]
        assert calculate_cv(readings) >= 36
    
    def test_zero_mean(self):
        """All zeros should return None (div by zero)"""
        assert calculate_cv([0, 0, 0]) is None
    
    def test_no_variation(self):
        """All same value → CV = 0"""
        assert calculate_cv([100, 100, 100]) == 0.0

# ── GRI Tests ──
class TestGRI:
    def test_formula(self):
        """GRI = 3.0×VLow% + 2.4×Low% + 1.6×VHigh% + 0.8×High%"""
        from app.services.metrics import calculate_gri
        # Perfect control: all in range
        zones = {"very_low": 0, "low": 0, "in_range": 100, "high": 0, "very_high": 0}
        assert calculate_gri(zones) == 0.0
    
    def test_worst_case_hypo(self):
        zones = {"very_low": 100, "low": 0, "in_range": 0, "high": 0, "very_high": 0}
        assert calculate_gri(zones) == 300.0  # 3.0 × 100
    
    def test_mixed(self):
        zones = {"very_low": 2, "low": 5, "in_range": 68, "high": 20, "very_high": 5}
        expected = 3.0*2 + 2.4*5 + 1.6*5 + 0.8*20  # 6+12+8+16 = 42
        assert calculate_gri(zones) == pytest.approx(expected)

# ── Sensor Usage Tests ──
class TestSensorUsage:
    def test_full_coverage(self):
        """288 readings in 24h (every 5 min) = 100%"""
        from app.services.metrics import calculate_sensor_usage
        readings_count = 288
        hours = 24
        assert calculate_sensor_usage(readings_count, hours) == 100.0
    
    def test_half_coverage(self):
        assert calculate_sensor_usage(144, 24) == 50.0
    
    def test_flag_below_70(self):
        """Should flag if < 70% — metrics are unreliable"""
        usage = calculate_sensor_usage(180, 24)  # 62.5%
        assert usage < 70  # this should trigger a warning in the UI

# tests/test_metrics_advanced.py
class TestMAGE:
    def test_flat_glucose(self):
        """No excursions → MAGE = 0 or near 0"""
        from app.services.metrics import calculate_mage
        readings = [100] * 100
        assert calculate_mage(readings) == pytest.approx(0, abs=1)
    
    def test_single_large_excursion(self):
        readings = [100]*20 + [200]*20 + [100]*20
        mage = calculate_mage(readings)
        assert mage > 50  # Should detect the 100-point excursion

class TestLBGI_HBGI:
    def test_lbgi_all_in_range(self):
        """Normal readings → low LBGI"""
        from app.services.metrics import calculate_lbgi
        readings = [120, 130, 140, 150, 110]
        assert calculate_lbgi(readings) < 2.5  # Low risk
    
    def test_hbgi_all_high(self):
        """All high readings → high HBGI"""
        from app.services.metrics import calculate_hbgi
        readings = [250, 280, 300, 270, 260]
        assert calculate_hbgi(readings) > 9  # High risk

class TestMODD:
    def test_identical_days(self):
        """Same pattern every day → MODD = 0"""
        from app.services.metrics import calculate_modd
        day = [100, 120, 140, 160, 140, 120]
        two_days = day + day  # timestamps 24h apart for matching values
        # Need timestamps for this - MODD compares same time across days
        assert calculate_modd(two_days, interval_min=240) == pytest.approx(0, abs=1)

# tests/test_iob_cob.py
class TestIOB:
    def test_no_insulin(self):
        """No boluses → IOB = 0"""
        from app.services.metrics import calculate_iob
        assert calculate_iob(boluses=[], current_time=100) == 0.0
    
    def test_immediate_bolus(self):
        """Bolus just given → IOB = full dose"""
        iob = calculate_iob(
            boluses=[{"units": 5.0, "time": 0}],
            current_time=0,
            dia_minutes=300
        )
        assert iob == pytest.approx(5.0, rel=0.05)
    
    def test_expired_bolus(self):
        """Bolus given > DIA ago → IOB = 0"""
        iob = calculate_iob(
            boluses=[{"units": 5.0, "time": 0}],
            current_time=400,  # 400 min > 300 min DIA
            dia_minutes=300
        )
        assert iob == pytest.approx(0.0, abs=0.01)
    
    def test_half_life(self):
        """At peak time, ~40-60% of insulin should remain"""
        iob = calculate_iob(
            boluses=[{"units": 10.0, "time": 0}],
            current_time=75,  # peak time for rapid-acting
            dia_minutes=300
        )
        assert 4.0 <= iob <= 7.0  # roughly 40-70% remaining at peak

class TestCOB:
    def test_no_carbs(self):
        from app.services.metrics import calculate_cob
        assert calculate_cob(meals=[], current_time=100) == 0.0
    
    def test_immediate_meal(self):
        """Meal just eaten → COB = full carbs"""
        cob = calculate_cob(
            meals=[{"carbs_g": 60, "time": 0}],
            current_time=0
        )
        assert cob == pytest.approx(60.0, rel=0.05)
    
    def test_fully_absorbed(self):
        """Meal eaten > absorption time ago → COB = 0"""
        cob = calculate_cob(
            meals=[{"carbs_g": 60, "time": 0, "absorption": "medium"}],
            current_time=240  # 4 hours > 3h medium absorption
        )
        assert cob == pytest.approx(0.0, abs=1)
```

### Build Order (Updated for TDD)

For each phase:
1. **Write tests** for all features in that phase
2. **Run tests** — they should ALL FAIL (red)
3. **Implement** the features
4. **Run tests** — they should ALL PASS (green)
5. **Refactor** if needed, re-run tests

Add to `requirements.txt`:
```
pytest>=8.0
pytest-asyncio>=0.23
pytest-cov>=5.0
httpx>=0.27  # for FastAPI test client
```

Run: `pytest -v --tb=short --cov=app --cov-report=term-missing`

---

## ADD-10: Updated Roadmap Changes

### New Components Added to Each Phase

| Phase | New Additions |
|-------|--------------|
| Phase 1 (Data Foundation) | + Redis setup + cache service + rate limiter middleware |
| Phase 2 (Core Analytics) | + TDD: write ALL metric tests first + metric info database + info button component |
| Phase 3 (ML Prediction) | + Hardware profile config + ML concurrency queue + personal fine-tuning pipeline + auto-retrain scheduler |
| Phase 4 (Live + Meals) | + Moondream2 local vision + hybrid cloud/local meal estimation + full PWA (service worker, manifest, push notifications, share target) |
| Phase 5 (Settings Advisor) | + TDD for settings analysis |
| Phase 6 (Polish) | + View Transitions API + skeleton screens + haptic feedback + install prompt |

### Updated Hour Estimates

| Phase | Old Hours | New Hours | Delta |
|-------|-----------|-----------|-------|
| Phase 1 | 28h | 34h | +6h (Redis + rate limiting) |
| Phase 2 | 38h | 46h | +8h (TDD + metric info) |
| Phase 3 | 34h | 44h | +10h (fine-tuning + retrain pipeline) |
| Phase 4 | 32h | 42h | +10h (Moondream2 + full PWA) |
| Phase 5 | 30h | 32h | +2h (TDD) |
| Phase 6 | 24h | 28h | +4h (PWA polish) |
| **Total** | **~186h** | **~226h** | **+40h** |
