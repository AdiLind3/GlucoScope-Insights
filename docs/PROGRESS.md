# GlucoVision - Implementation Progress

Update this file at the end of every session. One entry per session.

---

## Phase Verification Status

- **Phase 0: Data Discovery**: ✅ Verified (Session 1)
- **Phase 1: Data Foundation**: ⚠️ In Progress (Adapters/DB Done, API/Cache Pending)

---

## Session 1 - 2026-03-02

**Phase**: Phase 1 - Data Ingestion

**What was done:**

- Ported `discover_data.py` and `import_csv.py` from a prior project and fixed both:
  - `discover_data.py`: replaced all `print()` calls with `logging`, split into single-responsibility
    helper functions, added type hints.
  - `import_csv.py`: fixed import paths from `glucovision.backend.app.*` to `src.*`,
    removed incorrect `sys.path` manipulation (script is at project root).
- Created `src/database/connection.py`:
  - `DEFAULT_DB_PATH` constant
  - `init_db()` - creates `cgm_readings`, `pump_bg_events`, `bolus_events` tables (idempotent)
  - `get_connection()` - context manager with auto-commit and rollback on exception
- Created `src/services/parser.py`:
  - `parse_tandem_csv()` - parses Tandem t:slim daily-timeline CSV (3-section format:
    EGV / BG / Bolus) into three normalised DataFrames with clean column names
- Created `tests/conftest.py`: fixture data defined as module-level constants (CGM_ROWS,
  BG_ROWS, BOLUS_ROWS) so test assertions reference constants, not hardcoded values
- Created `tests/unit/test_parser.py` and `tests/unit/test_database.py`: 33 tests, all green
- Created Python 3.13 venv at `.venv/`
- Ran smoke test: imported real Tandem CSVs (2 files, different date ranges):
  - 14,431 unique CGM readings
  - 348 BG events
  - 647 bolus events

**Files created/modified:**
- `src/__init__.py`, `src/database/__init__.py`, `src/services/__init__.py`
- `src/database/connection.py` (new)
- `src/services/parser.py` (new)
- `tests/__init__.py`, `tests/unit/__init__.py`
- `tests/conftest.py` (new)
- `tests/unit/test_parser.py` (new)
- `tests/unit/test_database.py` (new)
- `discover_data.py` (fixed)
- `import_csv.py` (fixed)

**Next session:**
- Phase 1 continued: Redis caching layer + rate limiter (build order step 3)
- Then: metric tests TDD (step 4) -> metrics engine (step 5)

---

## Session 2 - 2026-03-03

**Phase**: Phase 1 - Data Source Abstraction + tconnectsync + Nightscout Bridge

**What was done:**

- Designed and implemented `DataSourceAdapter` ABC + `SyncResult` dataclass as shared interface
  for all data sources (current: CSV, Tandem, Nightscout; extensible for future sources)
- Created `TandemAdapter`: primary path via tconnectsync `ControlIQApi`, fallback to internal
  `TandemHttpClient` (httpx-based) when tconnectsync is unavailable or fails
- Created `NightscoutAdapter`: httpx REST client against Nightscout API v1, SHA1 auth header,
  stores CGM, bolus, basal, and pump profile data
- Created `CsvAdapter`: wraps existing `parse_tandem_csv()` into the adapter interface
- Extended SQLite schema with 4 new tables: `basal_events`, `control_iq_events`,
  `pump_profiles`, `sync_metadata`
- Created `SyncSettings` (pydantic-settings) in `src/config/settings.py`
- Added optional integration test for live Nightscout testing (auto-skips when .env absent)
- Configured `pytest.ini` with `asyncio_mode = auto`
- Fixed Python 3.13 deprecation: replaced all `datetime.utcnow()` with `datetime.now(timezone.utc)`
- Updated pinned versions: httpx 0.28.1, pytest-asyncio 1.3.0, pytest-cov 7.0.0
- 90 tests pass (33 original + 57 new), 82% overall coverage

**Files created/modified:**
- `src/database/connection.py` (extended: 4 new tables)
- `src/config/__init__.py` (new)
- `src/config/settings.py` (new)
- `src/services/data_source_base.py` (new)
- `src/services/adapters/__init__.py` (new)
- `src/services/adapters/csv_adapter.py` (new)
- `src/services/adapters/nightscout_adapter.py` (new)
- `src/services/adapters/tandem_adapter.py` (new)
- `tests/conftest.py` (extended: NS + Tandem fixture data)
- `tests/unit/test_data_source_base.py` (new)
- `tests/unit/test_csv_adapter.py` (new)
- `tests/unit/test_nightscout_adapter.py` (new)
- `tests/unit/test_tandem_adapter.py` (new)
- `tests/integration/__init__.py` (new)
- `tests/integration/test_nightscout_live.py` (new)
- `pytest.ini` (new)
- `.env.example` (extended: Tandem + Nightscout placeholders)
- `requirements.txt` (httpx bumped to 0.28.1)
- `requirements-dev.txt` (pytest-asyncio 1.3.0, pytest-cov 7.0.0)

**Next session:**
- Improve tandem_adapter.py coverage from 73% to 90%+ (TandemHttpClient paths)
- Add settings.py tests (currently 0% coverage)
- Phase 1: FastAPI scaffold + Redis caching layer
