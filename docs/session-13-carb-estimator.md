# Session 13 - Carb Estimator Implementation

**Date:** 2026-03-29
**Branch:** `feat/carb-estimator` (not yet merged to main)
**Phase:** Phase 4 — Meal photo AI carb estimation

---

## What Was Built

A complete two-tier AI carb estimation pipeline: snap a meal photo, get a per-item food breakdown with gram weights and carb counts, edit if needed, and log. The logged meal feeds directly into COB (carbs on board) tracking for bolus calculations.

---

## Architecture

```
Browser (camera) -> base64 JPEG
        |
        v
POST /api/v1/meals/analyze
        |
        +-- Tier 1 (offline, no cloud keys)
        |     Moondream2 (local vision model, HuggingFace)
        |     -> food names + gram estimates
        |     -> USDA FDC API lookup (carbs/100g, Redis-cached 24h)
        |     -> carbs_g = grams * carbs_per_100g / 100
        |
        +-- Tier 2 (cloud, GEMINI_API_KEY set)
              Gemini flash (gemini-3.1-flash-lite-preview)
              -> structured JSON: name, grams, carbs_per_100g, carbs_g per item
              -> uses plate (~25 cm) as size reference for portion estimation

Confirmed items -> POST /api/v1/meals/  -> meal_logs SQLite table
Past meals      -> GET  /api/v1/meals/  -> last 7 days
```

---

## Tier Routing

| `MEAL_ESTIMATION_TIER` | `GEMINI_API_KEY` set? | Result |
|---|---|---|
| `auto` (default) | yes | Tier 2 (Gemini) |
| `auto` | no | Tier 1 (Moondream2 + USDA) |
| `tier1` | any | Tier 1 always |
| `tier2` | yes | Tier 2 always |
| `tier2` | no | `ValueError` (400 response) |

---

## Setup

### Minimal (no API keys — Tier 1 offline mode)

```env
MEAL_ESTIMATION_TIER=auto
```

On first analyze request, Moondream2 downloads from HuggingFace (~1.8 GB). Subsequent requests use the cached model. USDA lookups fall back to a hardcoded table of 20 common foods.

### Full Tier 1 (USDA live lookup)

```env
MEAL_ESTIMATION_TIER=auto
USDA_API_KEY=your-usda-fdc-key
```

Get a free key at https://fdc.nal.usda.gov/api-guide.html (no account required, just register email).

### Full Tier 2 (Gemini cloud, best accuracy)

```env
MEAL_ESTIMATION_TIER=auto
GEMINI_API_KEY=your-gemini-api-key
```

Get a key at https://aistudio.google.com/app/apikey (free tier available).

---

## API Endpoints

### POST /api/v1/meals/analyze

Analyze a meal photo. Returns detected food items with carb estimates.

**Request:**
```json
{
  "photo_b64": "<base64-encoded JPEG, with or without data: prefix>"
}
```

**Response:**
```json
{
  "items": [
    {
      "name": "rice",
      "grams": 150.0,
      "carbs_per_100g": 28.7,
      "carbs_g": 43.1
    }
  ],
  "total_carbs_g": 43.1,
  "confidence": "medium",
  "source": "tier1_moondream"
}
```

`source` is `"tier1_moondream"` or `"tier2_gemini"`.
`confidence` is `"high"`, `"medium"`, or `"low"`.

**Test with PowerShell:**
```powershell
$b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes("test_meal.jpg"))
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/meals/analyze" `
  -Method POST -ContentType "application/json" `
  -Body "{`"photo_b64`": `"$b64`"}"
```

---

### POST /api/v1/meals/

Save a confirmed meal log entry.

**Request:**
```json
{
  "total_carbs_g": 43.1,
  "foods": [
    {
      "name": "rice",
      "carbs": 43.1,
      "grams": 150.0,
      "carbs_per_100g": 28.7,
      "source": "ai"
    }
  ],
  "notes": "lunch",
  "photo_data": "<optional base64 JPEG>"
}
```

**Response:**
```json
{
  "id": 1,
  "logged_at": "2026-03-29T12:00:00+00:00",
  "total_carbs_g": 43.1,
  "source": "manual",
  "confidence": null,
  "foods": [...],
  "notes": "lunch"
}
```

---

### GET /api/v1/meals/

List meal log entries from the last 7 days, newest first.

**Response:** array of meal log objects (same shape as POST response)

---

## Frontend Flow

1. Open Meal Logger page
2. Tap "Take a photo of your meal" — browser camera opens
3. Tap "Capture" — photo sent to `/analyze`
4. Three pulsing skeleton rows show while AI runs
5. Detected foods appear in the editor:
   - AI items show an amber "AI" badge
   - AI items have a "Portion: ___g" input — changing it recalculates carbs live
   - Manual items can be added with the food name + carbs fields at the bottom
6. Tap "Retake" to discard and try again
7. Tap "Log Meal" — saves to backend, clears state, shows "Meal logged." banner
8. Tier source (e.g. `tier1_moondream`) shown below photo after analysis

---

## File Map

### New backend files

| File | Purpose |
|---|---|
| `src/services/usda_client.py` | USDA FDC API lookup, Redis caching, hardcoded fallback |
| `src/services/carb_estimator.py` | Tier 1 (Moondream2 + USDA) and Tier 2 (Gemini) orchestrator |
| `src/api/routes/meals.py` | Three endpoints: analyze, save, list |
| `tests/unit/test_usda_client.py` | 11 tests: cache hit/miss, fallback, API error handling |
| `tests/unit/test_carb_estimator.py` | 12 tests: tier routing, carb math, moondream singleton |
| `tests/integration/test_meals_routes.py` | 10 integration tests: routes, DB round-trips, date filters |

### Modified backend files

| File | Change |
|---|---|
| `src/database/connection.py` | Added `meal_logs` table + `idx_meal_logs_logged_at` index |
| `src/config/settings.py` | Added `gemini_api_key`, `usda_api_key`, `meal_estimation_tier` |
| `src/api/main.py` | Registered meals router; added `settings` to `app.state` |
| `requirements.txt` | Added `google-genai>=0.8.0`, `moondream` |

### New frontend files

| File | Purpose |
|---|---|
| `frontend/src/types/meals.ts` | `FoodItem`, `CarbEstimateOut`, `MealLogIn` interfaces |
| `frontend/src/hooks/useMealEstimation.ts` | Hook: calls `/analyze`, maps response to `FoodItem[]` |

### Modified frontend files

| File | Change |
|---|---|
| `frontend/src/features/meals/CarbEditor.tsx` | Grams input for AI items, live carb recalc, AI badge |
| `frontend/src/pages/MealLoggerPage.tsx` | Full AI flow: capture -> skeleton -> edit -> log |

---

## Key Implementation Details

### Moondream2 singleton (thread-safe)
```python
_moondream_cache: tuple | None = None
_moondream_lock = threading.Lock()

def _run_moondream(image_bytes: bytes) -> list[dict]:
    global _moondream_cache
    if _moondream_cache is None:
        with _moondream_lock:
            if _moondream_cache is None:
                _moondream_cache = _load_moondream()
    # ... use model
```
Double-checked locking prevents duplicate ~1.8 GB model loads under concurrent requests.

### Gemini async wrapper
```python
def _call_gemini(api_key: str, image_bytes: bytes) -> dict:
    # synchronous — intended for asyncio.to_thread
    from google import genai
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(...)
    return json.loads(response.text)

async def estimate_tier2(image_bytes: bytes, api_key: str) -> CarbEstimateResult:
    data = await asyncio.to_thread(_call_gemini, api_key, image_bytes)
```
`google-genai` SDK is synchronous; `asyncio.to_thread` keeps the FastAPI event loop unblocked.

### USDA carb math
```python
carbs_g = round(grams * carbs_per_100g / 100, 1)
```
`nutrientId == 1005` is USDA's identifier for total carbohydrates.

### Frontend grams → carbs recalc
```typescript
function updateGrams(index: number, grams: number) {
  const item = items[index]
  const carbs = item.carbs_per_100g != null
    ? Math.round((grams * item.carbs_per_100g) / 100 * 10) / 10
    : item.carbs
  onChange(items.map((f, i) => i === index ? { ...f, grams, carbs } : f))
}
```

---

## Test Results

- **589 tests pass**, 2 skipped
- Zero regressions (confirmed by two independent full-suite runs)
- TypeScript: `npx tsc --noEmit` exits clean on the feature branch
- Pre-existing build warnings in `IBCChart.tsx`, `AccuracyTab.tsx`, `BottomNav.tsx` (unused imports) were present on `main` before this session — not introduced here

---

## Next Steps

1. Merge `feat/carb-estimator` into `main`
2. Fix pre-existing TypeScript build warnings (unused imports in 3 files)
3. Verify Moondream2 first-load on target hardware (i7/16GB, CPU-only)
4. Phase 4 remaining: WebSocket live glucose dashboard, PWA service worker
5. Phase 5: Settings advisor (IC/ISF/basal autotune)
