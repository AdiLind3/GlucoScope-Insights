# Azure Function: Tandem Source -> Nightscout Sync

**Date:** 2026-03-21
**Status:** Approved

---

## Problem

tconnectsync sends one HTTP/1.1 request per record (no batch API). A full-day sync
takes 5-15 minutes, which exceeds the Azure Functions Consumption Plan 10-minute
timeout. Solution: always sync the last 4-6 hours (configurable), keeping each
execution under 2 minutes while still patching any recent gaps.

---

## Architecture

```
Azure Timer (*/15 min)
      |
azure-sync/function_app.py
      |
TandemSourceApi (tconnectsync) --> tdcservices.tandemdiabetes.com
      |
NightscoutApi (tconnectsync)   --> <your-app>.herokuapp.com
```

The function is isolated in `azure-sync/` — a separate deployment root — so it
carries its own minimal `requirements.txt` (< 10 MB deployed) instead of the full
GlucoVision ML stack (torch, sklearn, etc. would be GB).

---

## Project Structure

```
azure-sync/               <- Azure Functions deployment root
    function_app.py       <- timer trigger, sync logic
    requirements.txt      <- azure-functions, tconnectsync, setuptools==68.0.0
    host.json             <- retry: 2x with 1-min delay, log level: Information
    local.settings.json   <- local dev secrets (.gitignored)
    .funcignore           <- exclude tests, docs, __pycache__
```

Root-level scaffold files (`function_app.py`, `host.json`, `local.settings.json`)
created by the VS Code extension are moved into `azure-sync/` and deleted from root.

---

## Function Behaviour

- **Schedule:** `0 */15 * * * *` (every 15 minutes)
- **Lookback window:** `SYNC_HOURS_BACK` env var, default `6` (hours)
- **On past-due timer:** log a warning, proceed with sync (do not skip)
- **On Tandem API error:** log exception, raise to trigger Azure retry policy
- **On Nightscout push error:** log per-record failure, continue remaining records,
  raise at end if any failures occurred

---

## Environment Variables (Azure App Settings)

These are tconnectsync's own env var names, read directly from `os.environ` by `tconnectsync/secret.py`.

| Variable | Description |
|---|---|
| `TCONNECT_EMAIL` | Tandem Source login email |
| `TCONNECT_PASSWORD` | Tandem Source password |
| `TCONNECT_REGION` | `EU` (Israel / Europe / Middle East) or `US` (Americas). Accepted values: `EU`, `US`. Invalid values cause tconnectsync to call `sys.exit(1)`. |
| `NS_URL` | `https://<app>.herokuapp.com` — no trailing slash |
| `NS_SECRET` | Nightscout API secret (plain text, not hashed) |
| `TIMEZONE_NAME` | Pump's local timezone, e.g. `Asia/Jerusalem` |
| `CACHE_CREDENTIALS` | Must be `false` — Azure Functions has no persistent filesystem |
| `SYNC_HOURS_BACK` | Hours of lookback window (default: `6`) — custom var read by `function_app.py` only |

---

## host.json Config

```json
{
  "version": "2.0",
  "logging": { "logLevel": { "default": "Information" } },
  "retry": {
    "strategy": "fixedDelay",
    "maxRetryCount": 2,
    "delayInterval": "00:01:00"
  }
}
```

---

## .gitignore Additions

```
# Azure Functions local settings (contains secrets)
local.settings.json
azure-sync/local.settings.json
```

---

## Deployment

```powershell
# Install tooling (once)
winget install Microsoft.AzureCLI
npm install -g azure-functions-core-tools@4 --unsafe-perm true

# Provision (once, in Azure Portal or CLI)
az group create --name glucovision-rg --location westeurope
az storage account create --name glucovisionstorage --resource-group glucovision-rg --sku Standard_LRS
az functionapp create --name glucovision-tsconnect --resource-group glucovision-rg \
    --storage-account glucovisionstorage --consumption-plan-location westeurope \
    --runtime python --runtime-version 3.11 --functions-version 4
    # NOTE: Azure Functions v4 supports Python up to 3.11 at time of writing.
    # Python 3.13 is not available on the Consumption plan. This is a deliberate
    # exception to the project's Python 3.13 standard for this deployment only.

# Set secrets (use tconnectsync's own env var names, read directly from os.environ)
az functionapp config appsettings set --name glucovision-tsconnect `
    --resource-group glucovision-rg `
    --settings `
        TCONNECT_EMAIL="..." `
        TCONNECT_PASSWORD="..." `
        TCONNECT_REGION="EU" `
        NS_URL="https://your-app.herokuapp.com" `
        NS_SECRET="..." `
        TIMEZONE_NAME="Asia/Jerusalem" `
        CACHE_CREDENTIALS="false" `
        SYNC_HOURS_BACK="6"

# Deploy (from azure-sync/ subfolder)
cd azure-sync
func azure functionapp publish glucovision-tsconnect

# Monitor
func azure functionapp logstream glucovision-tsconnect
```

---

## Out of Scope

- Syncing into local GlucoVision SQLite (Azure cannot reach a local SQLite file)
- Backfill of data older than 6 hours (handled by existing `/api/v1/sync/backfill` endpoint)
- Key Vault integration (App Settings is sufficient for personal use)
