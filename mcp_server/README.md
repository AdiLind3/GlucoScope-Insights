# GlucoVision MCP Server

Lets a Claude session query your glucose data in natural language — "what's my
sugar doing right now", "how was my time-in-range this month", "did I have a
dawn phenomenon this week" — by exposing the local GlucoVision backend as MCP
tools.

It does **not** talk to Nightscout directly. GlucoVision's backend already
syncs from Nightscout (and/or Tandem) into SQLite every 5-10 minutes and
computes all the clinical metrics, IOB/COB, patterns, and predictions — this
server just wraps that existing REST API (`src/api/main.py`) so the numbers
Claude sees always match the dashboard.

```
Nightscout  --sync-->  GlucoVision backend (FastAPI, localhost:8000)
                              |
                              |  REST API
                              v
                   GlucoVision MCP server  <--stdio-->  Claude
```

## Tools

| Tool | Wraps | Use for |
|---|---|---|
| `glucovision_get_current_glucose` | `GET /api/v1/glucose/current` | "what's my sugar right now" |
| `glucovision_get_glucose_history` | `GET /api/v1/glucose/history` | trend over the last N hours |
| `glucovision_get_daily_stats` | `GET /api/v1/glucose/daily-stats` | mean/min/max for one day |
| `glucovision_get_day_detail` | `GET /api/v1/glucose/day/{date}` | full timeline around a spike/low |
| `glucovision_get_live_status` | `GET /api/v1/live/status` | current IOB/COB/basal |
| `glucovision_get_metrics_summary` | `GET /api/v1/metrics/summary` | GMI, TIR, GRI, CV, MAGE, ... |
| `glucovision_get_agp` | `GET /api/v1/metrics/agp` | ambulatory glucose profile |
| `glucovision_get_patterns` | `GET /api/v1/metrics/patterns` | dawn phenomenon, nocturnal hypo, unannounced meals |
| `glucovision_get_prediction` | `GET /api/v1/predictions/next-hour` | "where is my sugar heading" |
| `glucovision_get_prediction_accuracy` | `GET /api/v1/predictions/accuracy` | model RMSE/MAE/MARD/Clarke |
| `glucovision_get_recent_meals` | `GET /api/v1/meals/` | last 7 days of logged meals |
| `glucovision_sync_nightscout` | `POST /api/v1/sync/nightscout` | force a refresh (not read-only) |

## Setup (local)

1. **Start the GlucoVision backend first** — the MCP server is just a client of it:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000
   ```

   Make sure `NIGHTSCOUT_URL` / `NIGHTSCOUT_API_SECRET` are set in `.env` (see
   the repo root `README.md`) and that at least one sync has run, otherwise
   the tools will return "no data available".

2. **Install the MCP server's dependencies** (separate from the backend's, so
   it can be installed without pulling in torch/scikit-learn/etc.):

   ```powershell
   pip install -r mcp_server\requirements.txt
   ```

3. **Register it with Claude Code or Claude Desktop.**

   Claude Code (from the repo root):

   ```powershell
   claude mcp add glucovision -- python -m mcp_server.server
   ```

   Claude Desktop (`claude_desktop_config.json`):

   ```json
   {
     "mcpServers": {
       "glucovision": {
         "command": "python",
         "args": ["-m", "mcp_server.server"],
         "cwd": "C:\\path\\to\\GlucoScope-Insights"
       }
     }
   }
   ```

4. Restart Claude Code / Claude Desktop and ask something like *"what's my
   glucose doing right now and is there any insulin on board?"*.

### Configuration

The server reads these from `.env` (or the process environment) via
`mcp_server/settings.py`:

| Variable | Default | Purpose |
|---|---|---|
| `GLUCOVISION_API_URL` | `http://localhost:8000` | Base URL of the running backend |
| `GLUCOVISION_API_TIMEOUT_SECONDS` | `15` | Per-request timeout |

You only need to change `GLUCOVISION_API_URL` once you move the backend off
`localhost` (see below).

## Running the backend on Azure instead of your machine

Once this works locally, the same MCP server works unmodified against a
backend hosted elsewhere — it only needs a reachable HTTPS URL:

1. Deploy `src/api/main.py` to a small Azure Container App or an
   always-on App Service plan (the existing `azure-sync/` Function already
   handles the Nightscout polling on a schedule — this would run the FastAPI
   app itself, continuously).
2. Put the app behind HTTPS with a real hostname and require an API key or
   JWT (the backend already ships with `python-jose`/JWT support) so the
   Nightscout data isn't reachable by anyone who finds the URL.
3. Point this MCP server at it: set `GLUCOVISION_API_URL=https://your-app.azurecontainerapps.io`
   in your local `.env`, or wherever the MCP server itself runs.

Get the local stdio setup working end-to-end first — it's the fastest way to
verify the tool descriptions and data are actually useful before paying for a
VM/Container App to keep it running 24/7.

## Testing

```powershell
pip install -r requirements-dev.txt -r mcp_server\requirements.txt
pytest tests/unit/test_mcp_client.py tests/unit/test_mcp_server.py -v
```

These tests mock all HTTP calls (via `httpx.MockTransport`) — no running
backend or Nightscout instance required.
