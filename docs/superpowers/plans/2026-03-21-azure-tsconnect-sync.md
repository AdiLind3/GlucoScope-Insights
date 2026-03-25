# Azure tconnectsync Timer Function Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy an Azure Functions timer that syncs the last 6 hours of Tandem pump data to Nightscout every 15 minutes.

**Architecture:** A Python Azure Function App living in `azure-sync/` (isolated from the main GlucoVision ML stack). A single timer-triggered function calls tconnectsync's Python API directly to pull from Tandem Source and push to Nightscout on Heroku.

**Tech Stack:** Azure Functions v4, Python 3.11, tconnectsync, azure-functions SDK, Azure CLI, Azure Functions Core Tools v4.

---

## File Map

| File | Action | Purpose |
|---|---|---|
| `azure-sync/function_app.py` | Move + rewrite (was at root) | Timer trigger + sync logic |
| `azure-sync/requirements.txt` | Create | Minimal deps: azure-functions, tconnectsync, setuptools==68.0.0 |
| `azure-sync/host.json` | Move + update (was at root) | Retry config: 2x with 1-min delay |
| `azure-sync/local.settings.json` | Move + fill (was at root) | Local dev secrets (gitignored) |
| `azure-sync/.funcignore` | Create | Exclude __pycache__, tests, docs from deployment |
| `.gitignore` | Modify | Add local.settings.json pattern |

---

## Task 1: Create azure-sync/ directory and move scaffold files

The VS Code Azure Functions extension placed scaffold files in the project root.
These must live in their own subfolder so Azure only deploys the function's minimal
deps — not GlucoVision's full ML stack (torch, sklearn = several GB).

**Files:**
- Create: `azure-sync/` directory
- Move: `function_app.py` → `azure-sync/function_app.py`
- Move: `host.json` → `azure-sync/host.json`
- Move: `local.settings.json` → `azure-sync/local.settings.json`
- Delete: root-level `function_app.py`, `host.json`, `local.settings.json`
- Modify: `.gitignore`

- [ ] **Step 1: Create the azure-sync directory**

```powershell
New-Item -ItemType Directory -Path azure-sync
```

- [ ] **Step 2: Move the scaffold files**

```powershell
Move-Item function_app.py azure-sync\function_app.py
Move-Item host.json azure-sync\host.json
Move-Item local.settings.json azure-sync\local.settings.json
```

- [ ] **Step 3: Add local.settings.json to .gitignore**

Open `.gitignore` and add these lines under the `# Azure` section:

```
# Azure Functions local secrets (never commit)
azure-sync/local.settings.json
local.settings.json
```

- [ ] **Step 4: Verify the root is clean**

```powershell
ls *.json
ls function_app.py
```

Expected: both commands return "no files found" (no json or py files at root that belong to Functions).

- [ ] **Step 5: Commit**

```bash
git add azure-sync/ .gitignore
git rm function_app.py host.json local.settings.json 2>/dev/null || true
git commit -m "chore: move azure functions scaffold to azure-sync/ subfolder"
```

---

## Task 2: Create azure-sync/requirements.txt

Azure deploys from `azure-sync/` and installs its `requirements.txt`. It must only
contain what the function needs — NOT the full GlucoVision requirements.txt.

**Files:**
- Create: `azure-sync/requirements.txt`

- [ ] **Step 1: Create the file**

```
# azure-sync/requirements.txt
# Azure Functions timer trigger: Tandem Source -> Nightscout sync
# Python 3.11 (Azure Functions v4 max supported version)

azure-functions
tconnectsync
setuptools==68.0.0
```

`setuptools==68.0.0` is required because tconnectsync imports `pkg_resources`
at load time, which is part of setuptools.

- [ ] **Step 2: Commit**

```bash
git add azure-sync/requirements.txt
git commit -m "chore: add azure-sync requirements (tconnectsync only)"
```

---

## Task 3: Create azure-sync/.funcignore

Prevents Azure from packaging unneeded files into the deployment zip.

**Files:**
- Create: `azure-sync/.funcignore`

- [ ] **Step 1: Create the file**

```
# azure-sync/.funcignore
__pycache__
*.pyc
.git
.gitignore
local.settings.json
```

- [ ] **Step 2: Commit**

```bash
git add azure-sync/.funcignore
git commit -m "chore: add .funcignore to keep deployment package small"
```

---

## Task 4: Write azure-sync/host.json

Configures Azure's retry policy (2 retries, 1-minute delay) and log level.

**Files:**
- Modify: `azure-sync/host.json`

- [ ] **Step 1: Replace the content of azure-sync/host.json**

```json
{
  "version": "2.0",
  "logging": {
    "logLevel": {
      "default": "Information"
    }
  },
  "retry": {
    "strategy": "fixedDelay",
    "maxRetryCount": 2,
    "delayInterval": "00:01:00"
  }
}
```

- [ ] **Step 2: Commit**

```bash
git add azure-sync/host.json
git commit -m "chore: configure azure function retry policy and log level"
```

---

## Task 5: Implement azure-sync/function_app.py

This is the main sync logic. It uses tconnectsync's Python API directly
(not `tconnectsync.main()` which calls `sys.exit()` at the end).

**Important:** tconnectsync's `secret.py` reads `os.environ` at import time.
Azure App Settings are injected into `os.environ` automatically, so the env vars
are available when the function runs. `CACHE_CREDENTIALS=false` must be set to
prevent tconnectsync from trying to write a credentials cache to Azure's read-only
filesystem.

**Files:**
- Rewrite: `azure-sync/function_app.py`

- [ ] **Step 1: Replace function_app.py with the full implementation**

```python
# -*- coding: utf-8 -*-
import datetime
import logging
import os

import azure.functions as func

app = func.FunctionApp()

logger = logging.getLogger(__name__)


@app.timer_trigger(
    schedule="0 */15 * * * *",
    arg_name="timer",
    run_on_startup=False,
    use_monitor=False,
)
def tsconnect(timer: func.TimerRequest) -> None:
    if timer.past_due:
        logger.warning("Timer is past due, proceeding with sync anyway")

    hours_back = int(os.environ.get("SYNC_HOURS_BACK", "6"))
    time_end = datetime.datetime.now()
    time_start = time_end - datetime.timedelta(hours=hours_back)

    logger.info(
        "Starting Tandem -> Nightscout sync: %s to %s (%d hours)",
        time_start.isoformat(),
        time_end.isoformat(),
        hours_back,
    )

    # Import after Azure App Settings are loaded into os.environ.
    # tconnectsync.secret reads os.environ at import time.
    from tconnectsync import (  # type: ignore[import]
        NightscoutApi,
        TConnectApi,
        TandemSourceChooseDevice,
        TandemSourceProcessTimeRange,
    )
    from tconnectsync import secret  # type: ignore[import]

    # Tandem Source does not require a pump serial number for device selection.
    secret.PUMP_SERIAL_NUMBER = None

    tconnect = TConnectApi(
        os.environ["TCONNECT_EMAIL"],
        os.environ["TCONNECT_PASSWORD"],
        os.environ.get("TCONNECT_REGION", "EU"),
    )

    nightscout = NightscoutApi(
        os.environ["NS_URL"],
        os.environ["NS_SECRET"],
    )

    device = TandemSourceChooseDevice(secret, tconnect).choose()
    added, _ = TandemSourceProcessTimeRange(
        tconnect,
        nightscout,
        device,
        pretend=False,
        secret=secret,
    ).process(time_start, time_end)

    logger.info("Sync complete: %d events pushed to Nightscout", added)
```

- [ ] **Step 2: Commit**

```bash
git add azure-sync/function_app.py
git commit -m "feat(azure): implement tandem->nightscout timer sync function"
```

---

## Task 6: Fill in azure-sync/local.settings.json for local testing

This file is gitignored. It holds secrets for running the function locally
with `func start`. Never commit it.

**Files:**
- Modify: `azure-sync/local.settings.json`

- [ ] **Step 1: Open azure-sync/local.settings.json and fill in your values**

```json
{
  "IsEncrypted": false,
  "Values": {
    "AzureWebJobsStorage": "UseDevelopmentStorage=true",
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "TCONNECT_EMAIL": "your-tandem-email@example.com",
    "TCONNECT_PASSWORD": "your-tandem-password",
    "TCONNECT_REGION": "EU",
    "NS_URL": "https://your-app.herokuapp.com",
    "NS_SECRET": "your-nightscout-api-secret",
    "TIMEZONE_NAME": "Asia/Jerusalem",
    "CACHE_CREDENTIALS": "false",
    "SYNC_HOURS_BACK": "6"
  }
}
```

Replace every placeholder with your real values.
`TIMEZONE_NAME` is the timezone your pump is set to (Israel = `Asia/Jerusalem`).

- [ ] **Step 2: Verify the file is gitignored**

```bash
git status azure-sync/local.settings.json
```

Expected: the file does NOT appear in git status (it is ignored).
If it appears, recheck `.gitignore`.

---

## Task 7: Install Azure tooling and test locally

- [ ] **Step 1: Install Azure CLI**

```powershell
winget install Microsoft.AzureCLI
```

After install, close and reopen PowerShell, then verify:
```powershell
az --version
```
Expected: prints `azure-cli 2.x.x`

- [ ] **Step 2: Install Azure Functions Core Tools v4**

```powershell
npm install -g azure-functions-core-tools@4 --unsafe-perm true
```

Verify:
```powershell
func --version
```
Expected: prints `4.x.x`

- [ ] **Step 3: Create a Python 3.11 venv inside azure-sync/**

Azure Functions runs Python 3.11. Create a matching local venv so Core Tools
uses the same version, and dependency issues surface before deployment.

```powershell
cd azure-sync
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Add the venv to .gitignore if not already covered:
```
azure-sync/.venv/
```

- [ ] **Step 4: Run the function locally**

From inside `azure-sync/` with the venv active:

```powershell
func start
```

Expected output (no errors):
```
Functions:
    tsconnect: timerTrigger
```

The timer fires every 15 minutes. To trigger it immediately without waiting:
Open `azure-sync/function_app.py` and temporarily change `run_on_startup=False`
to `run_on_startup=True`, save, and `func start` will fire once immediately.
Revert after testing.

Expected log lines:
```
Starting Tandem -> Nightscout sync: ...
Sync complete: N events pushed to Nightscout
```

---

## Task 8: Provision Azure resources (one-time)

Run these from PowerShell. Replace `<your-name>` with a short unique identifier
(used in the globally-unique storage account name, lowercase letters/numbers only,
max 24 chars).

- [ ] **Step 1: Log in to Azure**

```powershell
az login
```

A browser window opens. Log in with your Azure student account.

- [ ] **Step 2: Create resource group**

```powershell
az group create --name glucovision-rg --location westeurope
```

Expected: JSON output with `"provisioningState": "Succeeded"`

- [ ] **Step 3: Create storage account**

Storage is required by Azure Functions. The name must be globally unique,
lowercase letters and numbers only, max 24 characters.
Pick a short suffix, e.g. your initials: `glucovisionai`.

```powershell
az storage account create `
    --name glucovisionai `
    --resource-group glucovision-rg `
    --sku Standard_LRS `
    --location westeurope
```

Expected: JSON output with `"provisioningState": "Succeeded"`

- [ ] **Step 4: Create the Function App**

```powershell
az functionapp create `
    --name glucovision-tsconnect `
    --resource-group glucovision-rg `
    --storage-account glucovisionai `
    --consumption-plan-location westeurope `
    --runtime python `
    --runtime-version 3.11 `
    --functions-version 4
```

Note: Python 3.11 is the highest version supported by Azure Functions v4
Consumption plan. This is a deliberate exception to the project's Python 3.13 standard.

Expected: JSON output with the Function App details.

- [ ] **Step 5: Set App Settings (secrets)**

Replace every placeholder value:

```powershell
az functionapp config appsettings set `
    --name glucovision-tsconnect `
    --resource-group glucovision-rg `
    --settings `
        TCONNECT_EMAIL="your-email@example.com" `
        TCONNECT_PASSWORD="your-tandem-password" `
        TCONNECT_REGION="EU" `
        NS_URL="https://your-app.herokuapp.com" `
        NS_SECRET="your-nightscout-api-secret" `
        TIMEZONE_NAME="Asia/Jerusalem" `
        CACHE_CREDENTIALS="false" `
        SYNC_HOURS_BACK="6"
```

Expected: JSON list of all app settings including the ones you just set.

---

## Task 9: Deploy and verify

- [ ] **Step 1: Deploy from azure-sync/**

```powershell
cd azure-sync
func azure functionapp publish glucovision-tsconnect
```

Expected output:
```
Getting site publishing info...
Preparing archive...
Uploading ...
Deployment successful.
```

- [ ] **Step 2: Stream live logs to verify the first run**

```powershell
func azure functionapp logstream glucovision-tsconnect
```

Wait up to 15 minutes for the first scheduled run. You should see:
```
Starting Tandem -> Nightscout sync: ...
Sync complete: N events pushed to Nightscout
```

- [ ] **Step 3: Verify data arrived in Nightscout**

Open your Nightscout URL and check that recent bolus/basal/CGM entries appear
with timestamps from the last 6 hours.

- [ ] **Step 4: Commit final state**

```bash
git add azure-sync/
git commit -m "feat(azure): complete azure tsconnect function deployment"
```

---

## Troubleshooting

**"sys.exit(1): Unable to read secrets"**
tconnectsync's `secret.py` exits if required env vars are missing.
Check that all 6 App Settings are set: `TCONNECT_EMAIL`, `TCONNECT_PASSWORD`,
`TCONNECT_REGION`, `NS_URL`, `NS_SECRET`, `TIMEZONE_NAME`.

**"CACHE_CREDENTIALS path not writable"**
Ensure `CACHE_CREDENTIALS=false` is set. Without it, tconnectsync tries to
write a credential cache to the Azure filesystem which is read-only.

**"No device found" from ChooseDevice**
Your pump is not synced to Tandem Source cloud. Open the Tandem Source app on
your phone and ensure Bluetooth connection is active.

**"HTTP 401 from Nightscout"**
Check that `NS_SECRET` matches the Nightscout `API_SECRET` exactly (plain text,
not hashed). Also check `NS_URL` has no trailing slash.
