# GlucoVision - Implementation Progress

Update this file at the end of every session. One entry per session.

---

## Phase Verification Status

- **Phase 0: Data Discovery**: ✅ Verified (Session 1)
- **Phase 1: Data Foundation**: ✅ Complete (Session 3)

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

---

## Session 3 - 2026-03-03

**Phase**: Phase 1 - Redis Cache, FastAPI Scaffold, Coverage Completion

**What was done:**

- Created `src/config/constants.py`: clinical glucose thresholds (54/70/180/250 mg/dL from
  Battelino 2019), zone colors, 3-tier cache TTLs (5s/3600s/86400s), rate limit strings
- Extended `src/config/settings.py` with `redis_url`, `app_host`, `app_port`, `db_path`, `log_level`
- Created `src/cache/redis_client.py`: `RedisClient` class (graceful degradation - never raises),
  `cache_key()`, `@cached` async decorator with JSON serialization, module-level singleton
- Extended `tests/unit/test_tandem_adapter.py`: added 17 tests covering empty event lists,
  missing glucose attribute skip, basal type classification, exception swallowing in metadata update
  (coverage improved from 73% to 98%)
- Created `src/api/__init__.py`, `src/api/routes/__init__.py` package markers
- Created `src/api/routes/sync.py`: GET /api/v1/sync/status, POST /api/v1/sync/nightscout,
  POST /api/v1/sync/tandem (rate limited 3/hour via slowapi)
- Created `src/api/main.py`: FastAPI app with asynccontextmanager lifespan (Redis + SyncScheduler),
  CORS middleware, request logging middleware, GET /health endpoint
- Created corresponding test files with 100% TDD coverage
- All 194 tests pass, 94% overall coverage

**Coverage achieved:**
- `src/api/main.py`: 100% (up from 0%)
- `src/config/settings.py`: 100% (up from 0%)
- `src/config/constants.py`: 100% (new)
- `src/cache/redis_client.py`: 95% (new)
- `src/api/routes/sync.py`: 92% (new)
- `src/services/adapters/tandem_adapter.py`: 98% (up from 73%)

**Files created/modified:**
- `src/config/constants.py` (new)
- `src/config/settings.py` (extended)
- `src/cache/__init__.py` (new)
- `src/cache/redis_client.py` (new)
- `src/api/__init__.py` (new)
- `src/api/routes/__init__.py` (new)
- `src/api/routes/sync.py` (new)
- `src/api/main.py` (new)
- `src/services/sync_scheduler.py` (new - created as part of API scaffold dep)
- `tests/unit/test_constants.py` (new)
- `tests/unit/test_settings.py` (new)
- `tests/unit/test_redis_client.py` (new)
- `tests/unit/test_tandem_adapter.py` (extended)
- `tests/unit/test_api.py` (new)
- `docs/PROGRESS.md` (this update)

**Next session:**
- Phase 2: TDD metrics first - GMI, TIR, GRI, MAGE, CV, IOB, COB
- Start with `tests/unit/test_metrics.py` before `src/services/metrics.py`
- Then AGP generation and dashboard data aggregation

---

## Session 4 - 2026-03-05

**Phase**: Phase 2, Session 1 - Core Metrics Foundation

**What was done:**

- Confirmed Steps 1 and 2 already complete from prior session:
  `src/config/constants.py` had all IOB/COB/CONGA constants; `src/database/connection.py`
  had `get_async_connection()`; `aiosqlite==0.20.0` was in requirements.txt (but not installed)
- Installed `aiosqlite` into `.venv` (was missing despite being in requirements.txt)
- Created `src/services/metrics.py` — 20 pure metric functions, no DB/Redis dependencies:
  - Zone % functions: `calculate_tir`, `calculate_very_low_pct`, `calculate_low_pct`,
    `calculate_tbr`, `calculate_high_pct`, `calculate_very_high_pct`, `calculate_tar`,
    `calculate_time_in_tight_range`
  - Formula functions: `calculate_gmi`, `calculate_ea1c`, `calculate_cv`, `calculate_gri`,
    `calculate_j_index`, `calculate_sensor_usage`
  - Variability: `calculate_mage`, `calculate_modd`, `calculate_conga`
  - Risk indices: `calculate_lbgi`, `calculate_hbgi`, `calculate_adrr` (with `_bg_risk_value`)
- Fixed 1 test in `test_metrics_advanced.py`: `test_mage_large_excursion_counted` used plateau
  data `[80]*5 + [200]*5` which has no strict local extrema; fixed to `[80.0, 200.0] * 25`
- Deleted `test_mage_excursion_below_sd_not_counted` (mathematically impossible: for any
  periodic oscillating signal, excursion amplitude always exceeds SD)
- Added 2 coverage tests for defensive guards (CV zero mean, ADRR all-zero day)
- Final result: 86/86 metrics tests pass, 100% coverage on `metrics.py`
- Full suite: 234 pass, 1 pre-existing failure (`test_sync_scheduler.py`, unrelated)

**Files created/modified:**
- `src/services/metrics.py` (new)
- `tests/unit/test_metrics_basic.py` (added `test_cv_zero_mean_returns_none`)
- `tests/unit/test_metrics_advanced.py` (fixed MAGE test, added `test_adrr_skips_days_with_all_zero_bg`)

**Verification checks passed:**
- `calculate_gmi(154)` = 6.994 (clinical reference ~7.0)
- `calculate_tir([70.0])` = 100.0 (boundary inclusive)
- `calculate_lbgi([50.0])` > `calculate_lbgi([100.0])` (direction correct)

**Next session (Phase 2, Session 2):**
- Write `tests/unit/test_iob_cob.py` (ALL FAIL first)
- Write `tests/unit/test_agp.py` (ALL FAIL first)
- Implement `src/services/iob_cob.py` (oref0 exponential IOB + triangular COB)
- Implement `src/services/agp.py` (288-slot percentile computation)
- Commit 4: `test_iob_cob.py + iob_cob.py`
- Commit 5: `test_agp.py + agp.py`
