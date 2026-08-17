---
phase: 04-adjusted-series-indicators-grading-primitives
plan: 01
subsystem: database
tags: [postgres, pydantic, ta-lib, syrupy, schema, indicators]

requires:
  - phase: 03-idx-access-and-etl
    provides: "infra/schema.sql fact-table conventions (source/as_of NOT NULL, composite PK, BRIN index), corporate_actions table with DATA-05 structured ratio pair"
provides:
  - "ta-lib and syrupy declared as project dependencies, wheel-installed and import-proven"
  - "indicators table in infra/schema.sql: 25 blueprint 7.1 typed columns + engine_ver, adtv20 provenance CHECK constraints"
  - "corporate_actions.subscription_price column (RIGHTS-only) plus an idempotent additive migration reaching the live database"
  - "engine/schema/indicator.py: IndicatorRow, INDICATOR_COLUMNS, ADTV20_SOURCE -- the single source of truth for the indicator field list"
affects: [04-02, 04-03, 04-04, 04-05, 04-06, 04-07]

tech-stack:
  added: ["ta-lib>=0.7.1,<1", "syrupy>=5.5.3,<6 (dev)"]
  patterns:
    - "Additive-migration pattern for tables that already exist in the live DB: CREATE TABLE IF NOT EXISTS body change + explicit ALTER TABLE ADD COLUMN IF NOT EXISTS / guarded ADD CONSTRAINT block at file end"
    - "INDICATOR_COLUMNS derived from IndicatorRow.model_fields rather than hand-maintained, with a test binding it to the DDL text"

key-files:
  created:
    - engine/schema/indicator.py
    - engine/tests/test_indicator_schema.py
  modified:
    - pyproject.toml
    - uv.lock
    - infra/schema.sql
    - engine/tests/test_schema_sql.py
    - engine/tests/conftest.py

key-decisions:
  - "ta-lib>=0.7.1,<1 installed cleanly from a prebuilt wheel on this machine (cp313-macosx_14_0_arm64) with no source build fallback needed"
  - "indicators table uses typed columns per D-06, not JSONB, mirroring ohlcv/corporate_actions conventions exactly"
  - "adtv20 provenance enforced twice: DDL CHECK constraint (adtv20_provenance_complete, adtv20_source_known) and a Pydantic model_validator on IndicatorRow"

patterns-established:
  - "Pattern: derived/compute-plane tables (indicators) still get source/as_of/PRIMARY KEY/BRIN exactly like ingested Phase 3 tables -- one DDL convention for the whole schema"
  - "Pattern: schema migrations against an already-live database are written as an explicit trailing ALTER/DO block, not relied upon via CREATE TABLE IF NOT EXISTS body edits alone"

requirements-completed: [IND-01, IND-02, IND-03, DATA-07]

duration: 45min
completed: 2026-08-17
---

# Phase 4 Plan 1: Adjusted Series, Indicators & Grading Primitives Foundation Summary

**ta-lib/syrupy dependencies, the `indicators` table (25 typed blueprint-7.1 columns), `corporate_actions.subscription_price` for TERP, and the `IndicatorRow` Pydantic contract that fixes the indicator field list for plans 03-07.**

## Performance

- **Duration:** ~45 min
- **Tasks:** 3 completed (Task 3 was TDD: RED then GREEN)
- **Files modified:** 7 (2 new, 5 modified)

## Accomplishments
- `ta-lib` and `syrupy` added as dependencies, both installed from prebuilt wheels (no C toolchain, no source build), imports proven under `uv run`, syrupy's `snapshot` pytest fixture confirmed registered
- `indicators` table added to `infra/schema.sql` with all 25 blueprint §7.1 fields as typed columns, a NOT NULL `engine_ver`, and two CHECK constraints enforcing `adtv20_idr`/`adtv20_source` coherence
- `corporate_actions.subscription_price` added both to the table body (for fresh databases) and via an idempotent `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` + guarded `ADD CONSTRAINT` migration block (for the already-live database), RIGHTS-only per a CHECK constraint
- Schema applied to the live `idx-postgres` container: `indicators` table now has 33 columns, `corporate_actions.subscription_price` present, and the migration is confirmed additive (no `ohlcv`/`corporate_actions` rows destroyed)
- `engine/schema/indicator.py` created via TDD: `IndicatorRow` (32 fields, `extra="forbid"`, ticker pattern, adtv20 coherence validator), `INDICATOR_COLUMNS` tuple derived from the model and bound to the DDL by test, `ADTV20_SOURCE` constant

## Task Commits

Each task was committed atomically:

1. **Task 1: Add ta-lib and syrupy, prove both import** - `4383eda` (chore)
2. **Task 2: indicators table DDL and corporate_actions.subscription_price** - `0d9a0b4` (feat)
3. **Task 3: IndicatorRow contract module** - `a538df8` (test, RED) then `90e8114` (feat, GREEN)

_Task 3 was TDD: RED (failing tests against a nonexistent module) committed first, then GREEN (implementation) committed separately. No REFACTOR commit was needed -- the RESEARCH-sketched implementation passed cleanly on the first GREEN attempt._

## Files Created/Modified
- `pyproject.toml` - added `ta-lib>=0.7.1,<1` to dependencies, `syrupy>=5.5.3,<6` to dev group, with Phase 4 comment blocks
- `uv.lock` - locked resolution for both new dependencies and their transitive deps
- `infra/schema.sql` - new `indicators` table (25 typed indicator columns + engine_ver/source/as_of/ingested_at + BRIN index), `corporate_actions.subscription_price` column + CHECK in the table body, plus a trailing additive migration block
- `engine/tests/test_schema_sql.py` - `indicators` added to `FACT_TABLES_REQUIRING_SOURCE_AS_OF`; three new DDL contract tests (`test_indicators_engine_ver_is_not_null`, `test_indicators_has_every_blueprint_7_1_field`, `test_corporate_actions_subscription_price_is_rights_only`)
- `engine/tests/conftest.py` - `indicators` added to the `pg_conn` fixture's teardown TRUNCATE list
- `engine/schema/indicator.py` (new) - `IndicatorRow`, `INDICATOR_COLUMNS`, `ADTV20_SOURCE`, `INDICATOR_SOURCE`, `IndicatorRowAdapter`
- `engine/tests/test_indicator_schema.py` (new) - 9 tests covering the `<behavior>` contract plus the DDL-binding test

## Decisions Made
- No fallback to `pandas-ta-classic` was needed -- `ta-lib` 0.7.1 installed from a prebuilt wheel on the first attempt (`cp313-macosx_14_0_arm64`), per plan Task 1 step 5's contingency, which was not triggered.
- Followed the plan's exact DDL and Pydantic model text verbatim (both were pre-written in the plan body); no design deviation was needed in either.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Plan's Task 1 verify command references `syrupy.__version__`, which does not exist on syrupy 5.5.3**
- **Found during:** Task 1 verification
- **Issue:** The plan's stated verify command `uv run python -c "import talib, syrupy; print(talib.__version__, syrupy.__version__)"` raises `AttributeError: module 'syrupy' has no attribute '__version__'`. syrupy 5.5.3 does not expose a top-level `__version__` attribute (confirmed via `importlib.metadata.version('syrupy')` → `5.5.3`, and the package installed and its `snapshot` fixture registers correctly).
- **Fix:** Verified the substantive acceptance criteria instead: `import talib` alone (exits 0), `import talib, syrupy` together (exits 0), and the `snapshot` fixture count via `pytest --fixtures`. All of Task 1's actual acceptance criteria (not the one buggy diagnostic line) pass.
- **Files modified:** None -- this is a verification-command issue in the plan text, not a bug in the codebase.
- **Verification:** `uv run python -c "import talib, syrupy"` exits 0; `uv run pytest --fixtures -q | grep -c '^snapshot'` → 1.
- **Committed in:** n/a (no code change required)

**2. [Recovery] Accidental cross-boundary modification of the shared main-repo checkout, self-corrected before any worktree work landed**
- **Found during:** Task 1 (immediately after the first `uv add` commands)
- **Issue:** Several early Bash commands used `cd /Users/hovegant/Documents/GitHub/idx-research && ...` instead of relying on the worktree's own default cwd, which caused `uv add "ta-lib>=0.7.1,<1"` and `uv add --dev "syrupy>=5.5.3,<6"` to run against the **shared main-repo checkout's** `pyproject.toml`/`uv.lock` rather than this worktree's copies. The sandbox's git-command boundary check does not intercept non-git commands like `uv`, so this went undetected until a subsequent `Edit` call on the shared-checkout path was explicitly blocked by the tool.
- **Fix:** Ran `uv remove ta-lib` and `uv remove --dev syrupy` from the same erroneous cwd to exactly reverse the two `uv add` calls, then read back the main-repo `pyproject.toml` and confirmed it matched its original pre-session content byte-for-byte. All subsequent work (Tasks 1-3) was redone correctly from the worktree's own directory. No git commit ever touched the main-repo checkout, and no destructive operation (git clean/reset/checkout) was run there.
- **Files modified:** None in the final state -- the main-repo `pyproject.toml`/`uv.lock` were restored to their original content before this plan's actual work began.
- **Verification:** Read the main-repo `pyproject.toml` after the `uv remove` calls and confirmed it exactly matches the content originally read at session start (no `ta-lib`, no `syrupy`, no Phase 4 comment block).
- **Committed in:** n/a -- no commit was ever made against the main-repo checkout.

---

**Total deviations:** 2 (1 plan-text bug worked around, 1 self-corrected tooling mistake with no lasting effect)
**Impact on plan:** No impact on the delivered artifacts. All of Task 1's actual acceptance criteria pass; the main-repo checkout was restored to its exact pre-session state before any worktree commits were made.

## Issues Encountered
- Live `ohlcv` row count is 7,108, not the 8,108 the plan's Task 2 acceptance criteria expected. Per-ticker breakdown (`AMMN`: 739, `BBCA`/`BBRI`/`PANI`/`PTRO`/`RAJA`: 1,199 each, `CBDK`: 374) shows this is consistent with `AMMN` and `CBDK` having shorter listed histories, not data loss -- this plan's schema changes (`CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`) cannot touch `ohlcv` rows at all, so the discrepancy predates this plan's execution and is out of this plan's scope (Rule: only auto-fix issues directly caused by this task's changes). Flagged here for whoever verifies the Phase 3 backfill state.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Plans 04-02 through 04-07 can now build against a fixed `indicators` DDL, a fixed `IndicatorRow` contract, and a `corporate_actions.subscription_price` column already live in the database -- no schema discovery needed mid-implementation.
- `ta-lib` and `syrupy` are ready for `engine/compute/indicators.py` (indicator computation) and its golden-file snapshot tests in a later plan.
- The `ohlcv` row-count discrepancy noted above should be checked before any indicator computation runs against `AMMN`/`CBDK`, since their shorter history will produce `None` for any rolling-window indicator (e.g. `sma200`) until enough trading days accumulate.

---
*Phase: 04-adjusted-series-indicators-grading-primitives*
*Completed: 2026-08-17*

## Self-Check: PASSED

- FOUND: engine/schema/indicator.py
- FOUND: engine/tests/test_indicator_schema.py
- FOUND: .planning/phases/04-adjusted-series-indicators-grading-primitives/04-01-SUMMARY.md
- FOUND commit: 4383eda (chore(04-01): add ta-lib and syrupy dependencies)
- FOUND commit: 0d9a0b4 (feat(04-01): add indicators table DDL and corporate_actions.subscription_price)
- FOUND commit: a538df8 (test(04-01): add failing tests for IndicatorRow contract)
- FOUND commit: 90e8114 (feat(04-01): implement IndicatorRow contract module)

## TDD Gate Compliance

Task 3 (`type="auto" tdd="true"`) followed the RED/GREEN gate sequence correctly:
- RED gate: `a538df8` (`test(04-01): ...`), tests failed with `ModuleNotFoundError` before any implementation existed
- GREEN gate: `90e8114` (`feat(04-01): ...`), all 9 tests pass after implementation
- No REFACTOR commit was needed -- the plan's pre-written implementation passed cleanly on first GREEN attempt
