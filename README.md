# GlucoVision

An AI-powered diabetes management platform for Type 1 diabetics.
GlucoVision bridges your pump's cloud data (Tandem t:slim X2 and Nightscout) to a local
analytics and ML engine — delivering clinical-grade metrics, real-time glucose predictions,
and a meal-photo carb estimator through a React PWA.

> **Note on data:** CGM and pump data originates on external services (Tandem's cloud and your
> Nightscout instance). GlucoVision pulls this data into a local SQLite database via an
> Azure Function on a 5-10 minute cron schedule, where all analytics and ML inference run
> on your own hardware. Your raw sensor data still flows through those upstream services
> before it reaches GlucoVision.

---

## What It Does

An Azure Function polls Tandem and Nightscout on a cron schedule (every 5-10 minutes),
writes new readings into a local SQLite database, then triggers the analytics and prediction
pipeline. The result: a near-real-time view of your glucose trend, upcoming prediction,
IOB/COB state, and automated treatment context — all computed locally from your own CGM history.

---

## Screenshots

### Live Dashboard

![Live Dashboard](docs/screenshots/live-dashboard.jpg)

### Prediction Accuracy — Before vs. After Fine-Tuning

![Prediction Accuracy](docs/screenshots/accuracy-tab.jpg)

### Metrics Summary

![Metrics Summary](docs/screenshots/metrics-summary.jpg)

### AGP Chart

![AGP Chart](docs/screenshots/agp-chart.jpg)

### Risk Chart

![Risk Chart](docs/screenshots/risk-chart.jpg)

### Day-by-Day History

![History Day Detail](docs/screenshots/history-day-detail.jpg)

### Meal Logger

![Meal Logger](docs/screenshots/log-meal.jpg)

### Insights

![Insights](docs/screenshots/insights.jpg)

---

## Features

### Real-Time Data Sync (Azure Functions)

An Azure Function deployed with a 5-10 minute cron trigger handles the full ingestion pipeline:

1. Polls Tandem's cloud API via `tconnectsync` and/or your Nightscout instance
2. Writes new CGM readings, bolus events, and basal history into local SQLite
3. Invalidates the relevant Redis cache keys so the next API request returns fresh data
4. The predictor retrains nightly from the accumulated CGM history

This gives you a near-real-time glucose view without running a persistent background process
on your local machine — the sync happens in the cloud, the analytics happen locally.

### Data Ingestion

- **Tandem t:slim X2 direct sync** via `tconnectsync` — CGM readings, bolus events, and basal history
- **Nightscout bridge** — bidirectional adapter that reads from any Nightscout instance and
  reconciles readings against local data; detects gaps and duplicate sources automatically
- **CSV import** — offline fallback: parses Tandem's three-section daily-timeline export
  (EGV / BG / Bolus in a single file) with full timezone correction
- **Data auditor** — automated daily audit that checks for coverage gaps, source conflicts,
  and data integrity; writes a summary to `daily_data_audit`

### Glucose Analytics Engine

All metrics computed from CGM data stored in local SQLite, with clinical reference ranges
surfaced in the dashboard.

| Metric | Description | Clinical Reference |
|---|---|---|
| GMI | Glucose Management Indicator — estimated HbA1c proxy from mean glucose | Bergenstal et al., *Diabetes Care* 2018 |
| eA1C | Estimated A1c from mean glucose | Nathan et al., *Diabetes Care* 2008 |
| TIR | Time In Range 70-180 mg/dL — target ≥70% | Battelino et al. ATTD/ADA consensus, *Diabetes Care* 2019 |
| TBR | Time Below Range <70 mg/dL — target <4% | Battelino et al. ATTD/ADA consensus, *Diabetes Care* 2019 |
| TAR | Time Above Range >180 mg/dL — target <25% | Battelino et al. ATTD/ADA consensus, *Diabetes Care* 2019 |
| GRI | Glucose Risk Index — composite hypo + hyper risk score | Klonoff et al., *J Diabetes Sci Technol* 2022 |
| CV | Coefficient of Variation — target <36% | Rodbard, *Diabetes Technol Ther* 2018; ATTD consensus |
| MAGE | Mean Amplitude of Glycemic Excursions | Service et al., *Diabetes* 1970 |
| MODD | Mean of Daily Differences — day-to-day reproducibility | Molnar et al., *Lancet* 1972 |
| CONGA | Continuous Overall Net Glycemic Action | McDonnell et al., *Diabetes Technol Ther* 2005 |
| LBGI / HBGI | Low/High Blood Glucose Index | Kovatchev et al., *Diabetes Care* 1997 |
| ADRR | Average Daily Risk Range | Kovatchev et al., *Diabetes Care* 2006 |
| J-Index | Combined mean glucose and variability score | Wojcicki, *Horm Metab Res* 1995 |
| IOB | Insulin On Board — oref0 exponential decay model | OpenAPS/oref0 algorithm (Dana Lewis et al.) |
| COB | Carbs On Board — linear decay from meal logs | APS community standard |
| AGP | Ambulatory Glucose Profile — p10/p25/p75/p90 percentile bands | Danne et al., *Diabetes Care* 2017 |

### Pattern Detection

Five automated detectors run against your CGM history:

- **Dawn phenomenon** — pre-breakfast glucose rise without bolus activity
- **Post-meal spike** — excursion magnitude and peak timing after logged meals
- **Nocturnal hypoglycemia** — overnight lows with trend slope analysis
- **Infusion site degradation** — rising resistance pattern across a site's lifetime
- **Unannounced meal** — carb absorption signature without a corresponding meal log entry

### ML Glucose Prediction Engine

A three-tier ensemble blends classical ML with a transformer, trained and fine-tuned on
your own CGM history. The prediction feeds directly into the treatment context shown in
the dashboard alongside current IOB and COB.

**Tier 1 — Ridge + Random Forest**
- 10-feature vector: current glucose, four velocity deltas, acceleration, cyclical time-of-day
- Four separate models per horizon: 15 min, 30 min, 60 min, 180 min
- Trains at startup from your full CGM history; retrains nightly via APScheduler

**Tier 2 — Gluformer-tiny (Transformer)**
- Based on `njeffrie/Gluformer-tiny` (HuggingFace) — a compact transformer pre-trained on
  large-scale population CGM datasets
- Returns 12 x 5-minute step predictions with log-variance uncertainty estimates
- Swappable checkpoint: set `GLUFORMER_LOCAL_PATH` to load your fine-tuned weights

**Ensemble**
- Blends both models with disagreement-aware confidence bands:
  `band = max(disagreement, gluformer_std) * 1.96`
- Graceful fallback to Ridge+RF if the transformer has not loaded yet
- Prediction accuracy tracked per model version: RMSE, MAE, MARD, Clarke Error Grid (zones A-E)

**Personal fine-tuning pipeline**
- Export 80/20 train/val CSVs from your SQLite history with `scripts/export_for_training.py`
- Fine-tune in Google Colab, download the checkpoint, activate via `.env` — no code changes required
- The accuracy tab shows a before/after comparison by model version

### Meal Photo Carb Estimator

Take a photo of your meal and get an estimated carb count in seconds.
Two tiers are available depending on whether you want fully offline operation or higher accuracy:

- **Tier 1 (offline, no API key):** a local vision model identifies food items and looks up
  carbs/100g from the USDA FoodData Central API (or a built-in fallback table)
- **Tier 2 (cloud, higher accuracy):** Gemini flash analyzes the image with a plate-size
  reference for portion estimation and returns a structured breakdown per item

Detected items appear as an editable list — adjust gram weights and carbs recompute live
before logging the meal. All meals feed into the COB tracker.

**Configuration:**

```env
MEAL_ESTIMATION_TIER=auto        # auto | tier1 | tier2
# auto: uses tier2 if GEMINI_API_KEY is set, otherwise falls back to tier1

GEMINI_API_KEY=your-gemini-key   # enables tier2
USDA_API_KEY=your-usda-fdc-key   # improves tier1 lookup accuracy (free at fdc.nal.usda.gov)
```

### Live Dashboard (React PWA)

- **Ambient glow** — dual-layer breathing animation, color-coded by glucose zone
- **Glucose hero** — large zone-colored reading with animated trend arrow and live/stale indicator
- **Prediction overlay** — dashed violet line on the trace chart, data-driven from the ensemble
- **IOB / COB chips** — available in the trace hover tooltip alongside predicted glucose
- **Time picker** — 3h / 6h / 12h / 24h trace window
- **Sync button** — one-tap sync with live spinner and toast

### MCP Server (Claude Integration)

A local MCP server wraps the backend's REST API as tools so a Claude session
can answer free-form questions about your glucose data — "what's my sugar
right now", "how was my time-in-range this month", "did I have a dawn
phenomenon this week" — using the exact same synced Nightscout/Tandem data
and computed metrics as the dashboard. See [`mcp_server/README.md`](mcp_server/README.md)
for setup (local stdio, plus notes on pointing it at a backend hosted on
Azure once local works).

### History & Metrics Pages

- **Day detail view** — four synchronized panels: glucose dots + bolus markers, carbs bars,
  basal step chart, IOB area curve
- **Date navigator** — step through days with arrow keys or date picker
- **AGP chart** — stacked percentile bands over a 24-hour median line
- **TIR donut** — pie chart with zone percentages and legend
- **Summary metrics tab** — all 16+ metrics with clinical reference ranges
- **Accuracy tab** — RMSE bars, MARD gauges, Clarke zone bars, model version comparison

---

## Installation

### Prerequisites

- Python 3.13
- Node.js 20+
- Redis (local or via Docker)
- Git

### Clone and set up the backend

```powershell
git clone https://github.com/your-org/glucovision.git
cd glucovision

py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Configure environment

```powershell
copy .env.example .env
```

Minimum required in `.env`:

```env
# Nightscout instance
NIGHTSCOUT_URL=https://your-nightscout-site.example.com
NIGHTSCOUT_API_SECRET=your_api_secret

# OR Tandem direct sync
TANDEM_EMAIL=your@email.com
TANDEM_PASSWORD=yourpassword
TANDEM_REGION=US          # or EU
TANDEM_TIMEZONE=America/New_York
```

Optional:

```env
GEMINI_API_KEY=your-gemini-api-key
USDA_API_KEY=your-usda-fdc-api-key
GLUFORMER_LOCAL_PATH=models/gluformer-finetuned   # fine-tuned checkpoint
```

### Start Redis

```powershell
docker compose up -d
```

### Import historical data

```powershell
# From Tandem CSV export (File > Export Data in t:connect)
python import_csv.py path\to\your\tandem-export.csv

# Or sync from Nightscout / tconnectsync
python -m src.services.sync_scheduler
```

### Run the backend

```powershell
uvicorn src.api.main:app --reload --reload-dir src --host 0.0.0.0 --port 8000
```

The predictor trains automatically from your CGM history on startup.
Gluformer-tiny downloads from HuggingFace on the first prediction request (~500MB).

### Run the frontend

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

---

## Fine-Tuning the Glucose Predictor on Your Own Data

The Gluformer-tiny base model is pre-trained on population CGM data. Fine-tuning on your
personal records teaches the model your individual glucose response patterns and meaningfully
improves prediction accuracy.

**Step 1 — Export your data**

```powershell
python scripts/export_for_training.py
# Writes: exports/train.csv  exports/val.csv  (80/20 chronological split)
```

**Step 2 — Fine-tune in Google Colab**

Upload `train.csv` and `val.csv` to a Colab notebook, run the Gluformer training loop,
and download the resulting checkpoint directory.

**Step 3 — Activate the checkpoint**

```env
GLUFORMER_LOCAL_PATH=models/gluformer-finetuned
```

```powershell
# Place checkpoint files in the directory, then restart
uvicorn src.api.main:app --reload --reload-dir src --host 0.0.0.0 --port 8000
```

The accuracy tab shows a before/after comparison by model version (RMSE, MARD, Clarke zones).

---

## API Reference

Base URL: `http://localhost:8000/api/v1`

| Method | Endpoint | Description |
|---|---|---|
| GET | `/glucose/current` | Latest CGM reading with trend and rate of change |
| GET | `/glucose/history` | CGM history (configurable window) |
| GET | `/glucose/daily-stats` | Per-day summary statistics |
| GET | `/glucose/day/{date}` | Full day detail: CGM + bolus + basal events |
| GET | `/glucose/day/{date}/iob` | IOB curve for a specific day |
| GET | `/metrics/summary` | All metrics for a given lookback window |
| GET | `/metrics/agp` | AGP percentile bands |
| GET | `/metrics/patterns` | Detected patterns |
| GET | `/metrics/daily-totals` | Per-day insulin and carb totals |
| GET | `/live/status` | Current BG, IOB, COB, basal rate |
| GET | `/live/iob-curve` | IOB decay curve for the active insulin stack |
| GET | `/predictions/next-hour` | Ensemble prediction (p15/p30/p60/p180 + 5-min steps) |
| GET | `/predictions/accuracy` | Per-model RMSE, MAE, MARD, Clarke zones |
| POST | `/meals/analyze` | Analyze a meal photo (base64 JPEG) |
| POST | `/meals/` | Save a confirmed meal log |
| GET | `/meals/` | Last 7 days of meal logs |
| POST | `/sync/nightscout` | Trigger Nightscout sync |

Interactive docs: `http://localhost:8000/docs`

---

## Running Tests

```powershell
.\.venv\Scripts\Activate.ps1

pytest tests/ -v --cov=src --cov-report=term-missing
pytest tests/unit/ -v
pytest tests/integration/ -v
mypy src/ --ignore-missing-imports
```

589+ tests across unit and integration layers. TDD applied throughout — tests written
before every implementation.

---

## Tech Stack

### Backend

| Component | Technology |
|---|---|
| Language | Python 3.13 |
| Web framework | FastAPI (async, OpenAPI auto-docs) |
| Database | SQLite via aiosqlite + SQLAlchemy 2.0 |
| Caching | Redis 7 — 5s live, 30s predictions, 60s metrics, 3600s history |
| Rate limiting | slowapi |
| Auth | JWT via python-jose, Argon2id (argon2-cffi) |
| Scheduling | APScheduler — nightly model retrain, sync jobs |
| HTTP clients | httpx + aiohttp — Nightscout bridge, USDA FDC |
| Config | pydantic-settings + .env |

### Machine Learning

| Component | Technology |
|---|---|
| Tier 1 predictor | scikit-learn Ridge regression + Random Forest |
| Tier 2 predictor | PyTorch — Gluformer-tiny (HuggingFace `transformers`) |
| Ensemble | Disagreement-weighted blending with log-variance confidence bands |
| Fine-tuning | Personal CGM export pipeline, Colab-compatible |
| Carb estimation | Moondream2 (local) + Gemini flash (cloud) |
| Nutrition data | USDA FoodData Central API |
| Pattern detection | Rule-based + statistical detectors |

### Frontend

| Component | Technology |
|---|---|
| Framework | React 18 + TypeScript |
| Build tool | Vite |
| Styling | Tailwind CSS |
| Charts | Recharts |
| State | Zustand |
| Data fetching | React Query |
| PWA | Vite PWA plugin, service worker |

### Infrastructure

| Component | Technology |
|---|---|
| Real-time sync | Azure Functions — cron trigger every 5-10 minutes |
| Cloud backup | Azure Blob Storage (optional) |
| Dev containers | Docker Compose — Redis 7, RedisInsight (port 5540), SQLite-Web (port 8888) |
| CI | pytest + mypy + black + isort |

---

## Credits

### tconnectsync

[tconnectsync](https://github.com/jwoglom/tconnectsync) by **Tim Gunn (@jwoglom)** is the backbone
of this project's data pipeline. Without it, pulling CGM and pump history from Tandem's servers
would have required months of reverse engineering. GlucoVision builds directly on top of it for
automated, reliable ingestion from Tandem t:slim X2 pumps. If you find this project useful,
please star tconnectsync — it made this possible.

### Gluformer

The transformer-based prediction engine is built on
[Gluformer-tiny](https://huggingface.co/njeffrie/Gluformer-tiny) by **Noam Jeffries**, a compact
transformer pre-trained on large-scale population CGM datasets. GlucoVision loads it as the base
model and fine-tunes it on the user's personal CGM history to learn individual glucose response
patterns. The original Gluformer architecture introduced transformer attention to the CGM
prediction domain and demonstrated meaningful accuracy gains over classical regression approaches.

### Moondream2

Offline meal photo analysis is powered by
[Moondream2](https://huggingface.co/vikhyatk/moondream2) by **Vikhyat Korrapati**, an efficient
vision-language model that runs on CPU without any network call.

### USDA FoodData Central

Carbohydrate lookup uses the [USDA FoodData Central API](https://fdc.nal.usda.gov/), a free
public nutrition database maintained by the U.S. Department of Agriculture.

---

## License

MIT License. See [LICENSE](LICENSE).

---

> This software is for informational purposes only and is not a medical device.
> Always consult your healthcare provider before making changes to insulin dosing.
