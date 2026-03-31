# GlucoVision - Project Standards (Claude Code Context)

## What We Are Building

GlucoVision v2.0 is a Nightscout alternative for T1D management.
Six capabilities: glucose prediction (ML ensemble), meal photo carb estimation (Moondream2/Claude Vision),
anomaly detection, settings advisor (IC/ISF/basal autotune), live AndroidAPS-style dashboard, cloud-hybrid sync.

PRD ground truth: `docs/GlucoVision_PRD_V2.md`

---

## Technology Stack

- **Backend**: Python 3.13, FastAPI (async)
- **Database**: SQLite (local-first, zero-config). Health data stays on device.
- **Caching**: Redis (3-tier: 5s live, 60s metrics, 3600s history)
- **ML**: scikit-learn (Ridge+RF Tier 1) + PyTorch LSTM via GluPredKit (Tier 2) + Gluformer-tiny HuggingFace (Tier 3)
- **Frontend**: React PWA (service worker, offline, push notifications)
- **Cloud**: Azure Blob (optional backup, NOT required for local use)
- **Rate limiting**: slowapi
- **Auth**: JWT (python-jose)
- **OS/Shell**: Windows 11, PowerShell
- **Testing**: pytest + pytest-asyncio, TDD required

---

## Implementation Phases (PRD)

| Phase | Weeks | Focus |
|-------|-------|-------|
| 1 | 1-2 | Data ingestion, CSV parser, SQLite, tconnectsync, Nightscout bridge, FastAPI+React scaffold, Redis |
| 2 | 3-4 | TDD metrics first, all glucose metrics (GMI, TIR, GRI, MAGE...), IOB/COB, AGP, dashboard |
| 3 | 5-6 | Ridge/RF + LSTM + Gluformer-tiny, ensemble, anomaly detection, Azure Functions, fine-tuning |
| 4 | 7-8 | Live WebSocket view, meal logging, Moondream2, full PWA |
| 5 | 9-10 | Settings advisor (autotune methodology), pattern detection, AI insights |
| 6 | 11-12 | Heatmap, PDF reports, dark/light theme, onboarding, polish |

---

## Project Structure

```
glucovision/
├── src/
│   ├── api/
│   │   ├── routes/          # glucose.py, meals.py, predictions.py, users.py
│   │   ├── middleware.py    # CORS, rate limiting (slowapi), logging
│   │   └── main.py          # FastAPI app
│   ├── services/
│   │   ├── glucose_predictor.py   # ML ensemble (Ridge+RF+LSTM+Gluformer)
│   │   ├── carb_estimator.py      # Moondream2 + Claude Vision hybrid
│   │   ├── anomaly_detector.py    # Pattern detection engine
│   │   ├── data_integrator.py     # tconnectsync + Nightscout bridge
│   │   ├── metrics.py             # GMI, TIR, GRI, MAGE, IOB, COB, etc.
│   │   └── notification.py        # Alert system
│   ├── database/
│   │   ├── models.py        # SQLAlchemy ORM (SQLite)
│   │   ├── connection.py    # DB session management
│   │   └── migrations/      # Alembic migrations
│   ├── cache/
│   │   └── redis_client.py  # Redis 3-tier caching
│   ├── config/
│   │   ├── settings.py      # pydantic-settings config
│   │   ├── logging_config.py
│   │   └── constants.py     # Glucose ranges, clinical thresholds
│   └── utils/
│       ├── validators.py
│       └── helpers.py
├── tests/
│   ├── unit/
│   ├── integration/
│   └── conftest.py
├── docs/
│   └── GlucoVision_PRD_V2.md  # Ground truth
├── .claude/
│   └── CLAUDE.md            # This file
├── .gemini/
│   ├── PROJECT_CONTEXT.md   # PRD summary for Gemini reviews
│   └── reviews/             # Saved review history
├── requirements.txt
├── requirements-dev.txt
├── .env.example
└── .gitignore
```

---

## Code Standards

- **Python**: 3.13, PEP 8, black (100 char line length), isort
- **Type hints**: Required on ALL functions and methods
- **Logging**: Use `logging` module everywhere. Never use `print()`.
- **Function size**: Keep under 30 lines (single responsibility)
- **Error handling**: Explicit try/except with logging, never silent failures
- **Async**: Use async/await for all I/O (FastAPI endpoints, DB queries, HTTP calls)
- **Config**: Use `pydantic-settings` with `.env` file, never hardcode values
- **Emoji** Do not use emoji 

## Documentation

### Docstrings
Keep them short and human. Only add if function purpose isn't obvious. prefer better method naming instead of explain it with comment

```python
# Good - obvious, no docstring needed
def get_user_email(user_id: int) -> str:
    return db.query(user_id).email

# Good - complex logic, brief explanation
def calculate_priority_score(email: dict) -> float:
    """Score based on sender reputation, urgency keywords, and recency."""
    ...

# Bad - too verbose, LLM-style
def send_email(to: str, subject: str) -> bool:
    """
    Send an email to a recipient with the specified subject line.

    This function takes a recipient email address and a subject line as input,
    validates the email format, constructs an email message, and sends it
    through the configured SMTP server with proper error handling and logging.

    Args:
        to: The recipient's email address in valid email format
        subject: The subject line text for the email message

    Returns:
        Boolean indicating success (True) or failure (False) of the send operation

    Raises:
        ValueError: If email format is invalid
        SMTPException: If email sending fails
    """
    ...
```

## Dependencies

**Before installing:**
```bash
# Verify you're in venv
python -c "import sys; print('venv active' if hasattr(sys, 'real_prefix') or sys.base_prefix != sys.prefix else 'NOT in venv')"

# Or check for venv indicator in prompt:
(.venv) PS C:\...  # Good
PS C:\...          # Bad - activate first
```

**Install:**
```bash
pip install -r requirements.txt
```

### Glucose Clinical Constants (do not change without PRD reference)

```python
GLUCOSE_VERY_LOW = 54       # mg/dL - severe hypoglycemia threshold
GLUCOSE_LOW = 70            # mg/dL - hypoglycemia threshold
GLUCOSE_HIGH = 180          # mg/dL - hyperglycemia threshold
GLUCOSE_VERY_HIGH = 250     # mg/dL - severe hyperglycemia threshold
```

---

## Testing (TDD Required)

- Write ALL tests BEFORE implementing each phase (PRD requirement)
- Minimum 80% overall coverage, 90% for new features, 100% for glucose calculations
- Run before every commit: `pytest tests/ -v --cov=src --cov-report=term-missing`
- Do not commit - just suggest how to commit with logical order of commits and give a short commit message
- **One assert per test.** If two things must be verified, write two tests.
  - Do NOT use trivially-true assertions (`count >= 0`, `row is not None` before indexing)
  - Split tests when asserting two distinct behaviors (e.g., "scheduled" stored, "temp" stored = 2 tests)
- After major changes (5+ files), stop and suggest a commit message before continuing
- Suggest small, logical commits of 3-4 files each (not one massive commit)

```powershell
# Activate venv first
.\.venv\Scripts\Activate.ps1

# Run all tests
pytest tests/ -v --cov=src

# Run specific suite
pytest tests/unit/ -v
pytest tests/integration/ -v

# Type check
mypy src/ --ignore-missing-imports
```

---

## Key Do's and Don'ts

Do:
- Always activate venv before any Python work
- Use `logging` not `print`
- Add type hints to every function
- Keep SQLite as the primary database (never swap to PostgreSQL)
- Use PyTorch for ML (not TensorFlow)
- Validate all user input at API boundaries
- Use `pathlib.Path` for file paths (cross-platform)

Do not:
- Use `print()` for any output (use logging)
- Hardcode secrets, API keys, or paths in source code
- Use PostgreSQL - SQLite is the intentional database choice
- Use TensorFlow - PyTorch is the framework
- Skip type hints
- Commit untested code
- Over-engineer for hypothetical future needs

---

## Session Log (docs/PROGRESS.md)

At the END of every session, update `docs/PROGRESS.md` with:
- Session date
- Phase being worked on
- Bullet list of what was implemented / fixed
- List of files created or modified
- What to do next session

This file is the human-readable project journal. Keep entries concise (10-20 lines max per session).

---

## Common Commands

```powershell
# Setup
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

# Run dev server
uvicorn src.api.main:app --reload --reload-dir src --host 0.0.0.0 --port 8000

# Tests
pytest tests/ -v --cov=src

# Format + lint
black src/ tests/
mypy src/ --ignore-missing-imports
pylint src/

# Code review (after implementing a section)
# /gemini-review
```

---

**Version**: v2.1 (March 2026) | **Python**: 3.13 | **DB**: SQLite | **ML**: PyTorch
