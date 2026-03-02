# GlucoVision v2.0 - Project Context for Code Review

This file is included in every /gemini-review call so Gemini understands the project
without reading the full 300-page PRD. Ground truth: docs/GlucoVision_PRD_V2.md.

---

## What We Are Building

GlucoVision is an AI-powered T1D (Type 1 Diabetes) management platform - a Nightscout
alternative with ML glucose prediction, meal carb estimation from photos, anomaly detection,
and a pump settings advisor.

Target user: T1D patient with Tandem t:slim X2 + Dexcom G6/G7 CGM.
Target hardware: Intel i7 / 16GB RAM, Windows, CPU-only inference (no GPU).

---

## Stack Decisions (Final, Do Not Second-Guess)

| Component | Choice | Reason |
|-----------|--------|--------|
| Language | Python 3.13 | Latest stable |
| Backend | FastAPI (async) | Performance, type safety |
| Database | SQLite (local-first) | Zero-config, health data stays on device |
| Caching | Redis | 3-tier: 5s live data, 60s metrics, 3600s history |
| ML Tier 1 | Ridge + Random Forest (scikit-learn) | Startup ready, < 100MB RAM |
| ML Tier 2 | LSTM via GluPredKit (PyTorch) | 1-2GB RAM, better accuracy |
| ML Tier 3 | Gluformer-tiny (HuggingFace/PyTorch) | 2-4GB RAM, uncertainty estimates |
| Frontend | React PWA (service worker, offline) | Mobile + desktop |
| Cloud | Azure Blob (optional backup only) | User can opt in |
| Rate limiting | slowapi | Protects API from abuse |
| Auth | JWT (python-jose) | Stateless, works offline |
| Meal vision | Moondream2 (local) + Claude Vision (cloud) | Hybrid: free + accurate |

SQLite is intentional and final. Do NOT suggest switching to PostgreSQL.
PyTorch is intentional and final. Do NOT suggest switching to TensorFlow.

---

## Clinical Constants (Source: ADA/Battelino 2019)

```python
GLUCOSE_VERY_LOW = 54    # mg/dL  - severe hypoglycemia (target: < 1% time)
GLUCOSE_LOW = 70         # mg/dL  - hypoglycemia (target: < 4% time)
GLUCOSE_HIGH = 180       # mg/dL  - hyperglycemia (target: < 25% time)
GLUCOSE_VERY_HIGH = 250  # mg/dL  - severe hyperglycemia (target: < 5% time)
IN_RANGE_TARGET = 70     # % time - clinical target (TIR > 70%)
```

These are medical constants. Any value different from these is a bug.

Key formulas:
- GMI (%) = 3.31 + 0.02392 x mean_glucose_mg_dL
- CV (%) = (SD / Mean) x 100, target < 36%
- GRI = (3.0 x VLow%) + (2.4 x Low%) + (1.6 x VHigh%) + (0.8 x High%)
- IOB: exponential decay model (OpenAPS oref0), DIA = 300 min for rapid-acting

---

## Implementation Phases

| Phase | Focus | Key Deliverables |
|-------|-------|-----------------|
| 1 | Data Foundation | SQLite models, CSV parser (Dexcom/Tandem), tconnectsync, Nightscout bridge, FastAPI scaffold, Redis cache service |
| 2 | Metrics Engine | TDD first: GMI, TIR, GRI, MAGE, LBGI, HBGI, IOB, COB, AGP, dashboard charts |
| 3 | ML + Anomaly | Ridge+RF, LSTM, Gluformer-tiny, ensemble, anomaly detection, fine-tuning scheduler |
| 4 | Live Dashboard | WebSocket live view, meal logging, Moondream2, full PWA |
| 5 | Settings Advisor | IC/ISF/basal autotune, pattern detection, AI insights |
| 6 | Polish + Reports | Heatmap calendar, PDF for endocrinologist, themes, onboarding |

Total: ~226 hours over 12 weeks. Current phase: see session intent in the Gemini prompt.

---

## Code Standards (Mandatory)

- Type hints on every function and method
- logging module everywhere, never print()
- PEP 8, black formatter (100 char line length)
- Functions under 30 lines (single responsibility)
- Async/await for all I/O operations
- Input validation at API boundaries only
- pydantic-settings for config, .env for secrets
- UTF-8 encoding always

---

## TDD Requirement

Write tests BEFORE implementation for every phase. This is non-negotiable per PRD.
Coverage targets: 80% overall, 90% new features, 100% glucose calculations.

When reviewing: check if tests exist for all new functions. Flag as CRITICAL if
glucose calculation functions lack 100% test coverage.

---

## Data Sources

- Tandem t:slim X2: via tconnectsync (background sync every 5 min)
- Dexcom G6/G7: via CGM readings in Tandem data or direct CSV
- Nightscout: REST API bridge (entries, treatments, profile, devicestatus)
- CSV upload: Tandem, Dexcom Clarity, FreeStyle Libre, xDrip+, Tidepool

---

## What Gemini Should Focus On for This Project

1. Medical correctness: glucose constants, formula implementations, clinical thresholds
2. Data integrity: no data loss, proper timestamp handling (UTC storage, local display)
3. SQLite-specific patterns: WAL mode, connection pooling with aiosqlite
4. ML model interfaces: consistent predict() signatures across Ridge/LSTM/Gluformer
5. Redis caching: correct TTL per tier, cache invalidation on new data
6. Security: no hardcoded secrets, validate all CGM data inputs
7. TDD compliance: tests must precede or accompany implementation
