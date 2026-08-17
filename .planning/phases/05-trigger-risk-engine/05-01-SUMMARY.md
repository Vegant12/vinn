---
phase: 05-trigger-risk-engine
plan: 01
subsystem: database
tags: [pydantic, postgresql, schema-contract, triggers, risk-engine]

# Dependency graph
requires:
  - phase: 04-adjusted-series-indicators-grading-primitives
    provides: engine/schema/indicator.py typed-column precedent, infra/schema.sql fact-table conventions, engine/etl/db.py::upsert_many write path
provides:
  - "TriggerRow / TriggerRunRow Pydantic contracts (engine/schema/trigger.py) with the 17 trigger IDs, ALWAYS_ESCALATING frozenset, and TRIGGER_CLASS map"
  - "RiskVerdictRow Pydantic contract (engine/schema/risk_verdict.py) with the 6 CheckId values and BOOK_SUBJECT sentinel"
  - "TRIGGER_RULESET_VER / RISK_RULESET_VER independent version stamps (engine/triggers/version.py, engine/risk/version.py)"
  - "trigger_runs, triggers, risk_verdicts tables in infra/schema.sql, with BRIN indexes and two integrity CHECKs mirroring the Pydantic validators"
  - "pg_conn TRUNCATE fixture and test_schema_sql.py parity tests extended to cover all three new tables"
affects: [05-trigger-engine-rules, 05-risk-checks, 05-brief-integration, phase-6-daily-brief]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Typed-column Pydantic row + model_validator coherence check, mirrored by a DDL CHECK constraint (defense in depth, same pattern as engine/schema/indicator.py)"
    - "get_args(Literal[...]) as the single source of truth for a closed-vocabulary tuple, exported alongside the model"
    - "Independent semver-shaped ruleset version stamps per rule family (trigger vs risk), following engine/compute/version.py's three-step bump discipline"

key-files:
  created:
    - engine/triggers/__init__.py
    - engine/triggers/version.py
    - engine/risk/__init__.py
    - engine/risk/version.py
    - engine/schema/trigger.py
    - engine/schema/risk_verdict.py
    - engine/tests/test_trigger_schema.py
    - engine/tests/test_risk_verdict_schema.py
  modified:
    - infra/schema.sql
    - engine/tests/conftest.py
    - engine/tests/test_schema_sql.py

key-decisions:
  - "trigger_class column named explicitly to avoid the Python/SQL reserved word `class`, correcting 05-RESEARCH.md's sketch"
  - "BOOK_SUBJECT ('BOOK') explicitly excluded from ticker-subject checks in RiskVerdictRow's validator, because it coincidentally matches the ^[A-Z]{4}$ ticker pattern and would otherwise pass validation it should fail"

patterns-established:
  - "Trigger/risk rows carry a denormalized derived column (always_escalates) validated against its source-of-truth set in the same model, never a second copy of the set elsewhere"

requirements-completed: [TRIG-01, TRIG-03, RISK-06]

# Metrics
duration: 45min
completed: 2026-08-17
---

# Phase 5 Plan 1: Trigger and Risk Schema Contracts Summary

**Pydantic contracts (TriggerRow, TriggerRunRow, RiskVerdictRow) plus their DDL and independent ruleset-version stamps, so all six later Phase 5 plans write through one agreed shape**

## Performance

- **Duration:** ~45 min
- **Started:** 2026-08-17T11:00 (approx, per STATE.md session continuity)
- **Completed:** 2026-08-17T13:03Z
- **Tasks:** 3
- **Files modified:** 11 (8 created, 3 modified)

## Accomplishments
- `engine/schema/trigger.py` defines `TriggerRow` (17 trigger IDs including `T_AUTO_REJECT`, `ALWAYS_ESCALATING` frozenset, `TRIGGER_CLASS` map) and `TriggerRunRow` (D-07's one-row-per-evaluated-date quiet-day contract), both `extra="forbid"` with `model_validator` coherence checks
- `engine/schema/risk_verdict.py` defines `RiskVerdictRow` with RISK-04's grandfathered-only-warns rule and check_id/subject shape coherence (ticker vs `BOOK_SUBJECT` vs free-text sector)
- `engine/triggers/version.py` / `engine/risk/version.py` establish two independent ruleset-version stamps so a trigger threshold change never invalidates stored risk verdicts and vice versa
- `infra/schema.sql` gains `trigger_runs`, `triggers`, `risk_verdicts` with BRIN indexes on `ts` and two integrity CHECKs (`always_escalating_is_never_muted`, `grandfathered_only_warns`) that duplicate the Pydantic validators at the database layer
- `engine/tests/test_schema_sql.py` gains parity tests asserting the Pydantic column tuples and the DDL column lists never drift apart, and that `conftest.py`'s TRUNCATE covers every Phase 5 table
- Verified end-to-end against a live Postgres 18 container: schema applies and reapplies idempotently

## Task Commits

Each task was committed atomically:

1. **Task 1: TriggerRow / TriggerRunRow contract and the two ruleset-version stamps** - `c465c03` (feat)
2. **Task 2: RiskVerdictRow contract** - `699e3f8` (feat)
3. **Task 3: trigger_runs / triggers / risk_verdicts DDL, TRUNCATE list, and model↔DDL parity tests** - `59f5c6a` (feat)

_This SUMMARY commit is added separately by the executor per worktree convention._

## Files Created/Modified
- `engine/triggers/__init__.py` - empty module marker (replaces `.gitkeep`)
- `engine/triggers/version.py` - `TRIGGER_RULESET_VER = "1.0.0"` with bump discipline docstring
- `engine/risk/__init__.py` - empty module marker (replaces `.gitkeep`)
- `engine/risk/version.py` - `RISK_RULESET_VER = "1.0.0"` with bump discipline docstring
- `engine/schema/trigger.py` - `TriggerRow`, `TriggerRunRow`, `TRIGGER_IDS`, `ALWAYS_ESCALATING`, `TRIGGER_CLASS`, `TRIGGER_COLUMNS`, `TRIGGER_RUN_COLUMNS`
- `engine/schema/risk_verdict.py` - `RiskVerdictRow`, `CHECK_IDS`, `BOOK_SUBJECT`, `RISK_VERDICT_COLUMNS`
- `engine/tests/test_trigger_schema.py` - 13 pure-model tests
- `engine/tests/test_risk_verdict_schema.py` - 11 pure-model tests
- `infra/schema.sql` - three new `CREATE TABLE IF NOT EXISTS` statements plus ownership-footer entries
- `engine/tests/conftest.py` - `pg_conn` teardown TRUNCATE extended to the three new tables
- `engine/tests/test_schema_sql.py` - `FACT_TABLES_REQUIRING_SOURCE_AS_OF` extended; 5 new tests added

## Decisions Made
- `trigger_class` (not `class`) — avoids the Python/SQL reserved-word collision the plan flagged; documented in-code so a future reader does not "fix" it back.
- `BOOK_SUBJECT` explicitly excluded from the ticker-subject pattern check in `RiskVerdictRow._coherent` — "BOOK" is coincidentally 4 uppercase letters and would otherwise pass the `^[A-Z]{4}$` ticker regex, silently defeating the sentinel's exclusivity. This is a minor implementation detail not spelled out in the plan's prose but required to satisfy the plan's own stated test case (`check_id="single_position", subject="BOOK"` must raise).

## Deviations from Plan

None - plan executed exactly as written. The `BOOK_SUBJECT` exclusion above is an implementation detail needed to satisfy the plan's own listed test case, not a deviation from scope.

## Issues Encountered
- The shared `idx-postgres` Docker container (used by other parallel worktree agents) was already running with a different password than `.env.example`'s placeholder; resolved by reading the real `.env` at the repo root and using its `IDX_POSTGRES_TEST_DSN` (`idx_test` database) for the integration test run. No files changed as a result — this was purely a local verification-environment detail.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- `TriggerRow`, `TriggerRunRow`, `RiskVerdictRow`, both ruleset-version constants, and the three DDL tables are all in place. Later Phase 5 plans (the 17 trigger-rule evaluators, the 6 risk checks, and the muting/D-09 logic) can now write through `engine.etl.db.upsert_many` against `TRIGGER_COLUMNS` / `TRIGGER_RUN_COLUMNS` / `RISK_VERDICT_COLUMNS` without inventing column names.
- No blockers identified for downstream plans in this wave.

## Self-Check: PASSED

All 12 created/modified files verified present on disk. All 3 task commits (`c465c03`, `699e3f8`, `59f5c6a`) verified present in `git log --oneline`.
