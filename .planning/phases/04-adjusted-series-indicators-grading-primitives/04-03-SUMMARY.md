---
phase: 04-adjusted-series-indicators-grading-primitives
plan: 03
subsystem: database
tags: [pydantic, psycopg, postgres, corporate-actions, terp, rights-issue, etl]

# Dependency graph
requires:
  - phase: 04-01
    provides: "infra/schema.sql corporate_actions.subscription_price column + CHECK constraint, already applied to the live database"
provides:
  - "CorporateAction.subscription_price field, RIGHTS-only by construction (Pydantic model_validator)"
  - "Both real pre-retention rights issues (BBRI 2021-09-08, PANI 2022-08-09) carrying a cited, TERP-cross-checked subscription price in ledger/manual_corporate_actions.jsonl"
  - "scripts/manual_ca_entry.py prompting for subscription price on RIGHTS entries"
  - "engine.etl.corporate_actions.import_manual_ledger -- the first code path that moves ledger/manual_corporate_actions.jsonl into Postgres, idempotent, no ad-hoc SQL"
  - "corporate_actions table live at 39 rows / 2 RIGHTS rows (was 37 / 0)"
affects: [04-02, 04-04, 04-05, 04-06, 04-07]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "New RIGHTS-only field on CorporateAction mirrors cash_amount/DIVIDEND exactly: Annotated[Decimal, Field(gt=0)] | None, plus a symmetric pair of model_validator checks (requires-for / forbidden-elsewhere)"
    - "Ledger schema-backfill carve-out: append-only governs facts, not fields -- a later-added required column is backfilled onto existing rows in one dedicated commit with provenance appended to evidence, not a superseding row"
    - "import_manual_ledger(conn, path=None) reuses _action_row/_for_db/_upsert_actions verbatim -- validate-then-reuse-existing-write-path, no new SQL text"

key-files:
  created: []
  modified:
    - engine/schema/corporate_action.py
    - engine/tests/test_corporate_action_schema.py
    - scripts/manual_ca_entry.py
    - engine/tests/test_manual_ca_entry.py
    - ledger/manual_corporate_actions.jsonl
    - ledger/README.md
    - engine/etl/corporate_actions.py
    - engine/tests/test_corporate_actions_etl.py

key-decisions:
  - "Removed the announcement cross-check's auto-write path for RIGHTS (_resolve_rights_announcement) -- ca_ratio.py never extracts a subscription price, so this path could never satisfy the new schema requirement and would raise an uncaught ValidationError mid-ETL-run; every RIGHTS candidate it finds is now queued to PENDING_MANUAL_PATH with the resolved ratio carried as a hint"
  - "BBRI/PANI subscription prices sourced from secondary reporting (Stockbit Snips, bisnis.com), explicitly flagged as NOT the primary prospectus, with this project's own ohlcv cum-date close used to cross-check the TERP arithmetic before trusting the figure"
  - "Created the idx_test integration-test database (RUNBOOK.md's documented procedure) since it did not yet exist on this host, and added IDX_POSTGRES_TEST_DSN to .env so the pg_conn-backed integration suite could run"

requirements-completed: [DATA-06, DATA-07]

# Metrics
duration: ~35min
completed: 2026-08-17
---

# Phase 04 Plan 03: Rights-Issue Subscription Price -- Schema, Backfill, and Postgres Import Summary

**Added `CorporateAction.subscription_price` (RIGHTS-only), backfilled BBRI/PANI's real rights issues with cited, TERP-cross-checked prices, and built the first code path (`import_manual_ledger`) that actually moves the manual ledger into Postgres -- `corporate_actions` went from 37 rows/0 RIGHTS to 39 rows/2 RIGHTS, live-verified.**

## Performance

- **Duration:** ~35 min
- **Started:** 2026-08-17T11:42:00+07:00 (approx, based on first commit timing)
- **Completed:** 2026-08-17T11:52:00+07:00
- **Tasks:** 3
- **Files modified:** 8

## Accomplishments
- `CorporateAction` now requires `subscription_price` for RIGHTS and forbids it everywhere else, with `action_id()` left byte-identical so no existing `corporate_actions` row is orphaned
- Both real pre-retention rights issues (BBRI 2021-09-08, PANI 2022-08-09) now carry a cited subscription price (Rp3,400 / Rp500) with an explicit "NOT the primary prospectus" caveat and this project's own TERP arithmetic cross-check recorded in `evidence`
- `scripts/manual_ca_entry.py` prompts for the subscription price on RIGHTS entries only, and a blank answer surfaces the schema's `ValidationError` and returns 1 without writing
- `engine.etl.corporate_actions.import_manual_ledger` exists, is idempotent (`ON CONFLICT (id) DO UPDATE` via the existing `db.upsert_many` path, no ad-hoc SQL), validates every line with the 1-based line number on failure, and has actually been run against the live database: `corporate_actions` now holds 39 rows (was 37), 2 of them RIGHTS with non-null `subscription_price` (was 0)

## Task Commits

Each task was committed atomically:

1. **Task 1: CorporateAction.subscription_price, RIGHTS-only** - `ae6442d` (feat)
2. **Task 2: Backfill the two real subscription prices and teach the CLI to ask** - `95cf059` (data)
3. **Task 3: Import the manual ledger into Postgres, idempotently** - `945a482` (feat)

**Plan metadata:** (this commit, docs: complete plan)

## Files Created/Modified
- `engine/schema/corporate_action.py` - `subscription_price` field + RIGHTS-only coherence rule
- `engine/tests/test_corporate_action_schema.py` - `_rights_kwargs` builder + 7 new tests (1 positive, 5 negative, 1 action_id-stability)
- `engine/etl/corporate_actions.py` - `subscription_price` added to `CA_COLUMNS`; `MANUAL_LEDGER_PATH` + `import_manual_ledger`; `--import-manual-ledger` CLI flag; `_resolve_rights_announcement` auto-write path removed (Rule 1 fix, see Deviations)
- `engine/tests/test_corporate_actions_etl.py` - 1 updated test (queue-only behavior) + 7 new `import_manual_ledger` tests (3 offline, 4 `@pytest.mark.integration`)
- `scripts/manual_ca_entry.py` - prompts for `subscription_price` on RIGHTS only
- `engine/tests/test_manual_ca_entry.py` - all RIGHTS-entry answer lists updated for the new prompt; 3 new tests per the plan's `<behavior>` bullets
- `ledger/manual_corporate_actions.jsonl` - both rows backfilled with `subscription_price` and provenance appended to `evidence`, original text preserved verbatim
- `ledger/README.md` - documents the schema-backfill carve-out and points at `import_manual_ledger` instead of the unfulfilled Phase 3 promise

## Decisions Made
- **Removed the automated RIGHTS auto-write path** in `_resolve_rights_announcement` (Rule 1 auto-fix, not in the original plan) -- `ca_ratio.py` extracts only a share ratio from disclosure text, never a price, so this path could never construct a schema-valid RIGHTS `CorporateAction` after Task 1's change and would otherwise crash `run_for_ticker` with an uncaught `ValidationError`. Every rights-shaped announcement this cross-check finds is now queued to `PENDING_MANUAL_PATH` (with the resolved ratio, if any, carried along as a hint), same disposition as an unresolved one.
- **Subscription prices sourced from secondary reporting**, not the primary prospectus (unavailable through this project's Cloudflare-gated access). Both `evidence` entries say so explicitly and carry the exact source URL, plus a TERP arithmetic cross-check against this project's own ingested `ohlcv` cum-date close, so a later correction has both a citation and a sanity check to compare against.
- **Created `idx_test`** on the shared `idx-postgres` container and added `IDX_POSTGRES_TEST_DSN` to a local, gitignored `.env` so the `pg_conn`-backed integration tests (RUNBOOK.md's documented procedure) could actually run in this worktree -- this database did not exist on the host before this plan.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `_resolve_rights_announcement` would have raised an uncaught `ValidationError` after Task 1**
- **Found during:** Task 1 (running the full offline test suite after adding the RIGHTS-only `subscription_price` requirement)
- **Issue:** `engine/etl/corporate_actions.py`'s announcement cross-check auto-writes a RIGHTS `CorporateAction` whenever `ca_ratio.resolve()` confidently resolves a share ratio. `ca_ratio.py` has no mechanism to extract a subscription price from disclosure text at all. Once RIGHTS required `subscription_price`, this path would validate-and-crash on every resolved rights announcement instead of degrading gracefully -- a behavior contradicting the module's own stated design philosophy ("never guessed... computing without error is strictly worse").
- **Fix:** Removed the auto-write branch entirely. The function now always queues to `PENDING_MANUAL_PATH`, carrying the resolved ratio (if any) as `resolved_ratio` alongside the existing `candidates` list, with an explicit `reason` field. `scripts/manual_ca_entry.py` remains the only path that can supply a subscription price.
- **Files modified:** `engine/etl/corporate_actions.py`, `engine/tests/test_corporate_actions_etl.py` (renamed/rewrote `test_resolvable_rights_announcement_upserts_one_rights_action` to `test_resolvable_rights_announcement_queues_pending_with_resolved_ratio`)
- **Verification:** `uv run pytest engine/tests/test_corporate_actions_etl.py -q` green; full offline suite green
- **Committed in:** `ae6442d` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - bug, uncaught exception introduced by the schema change)
**Impact on plan:** Necessary correctness fix directly caused by Task 1's own change; no scope creep. The plan's Task 1 anticipated the ledger-row red state but not this second, independent code path that also constructs RIGHTS records.

## Issues Encountered
- `test_settings.py::test_postgres_and_raw_data_settings_default_safely` fails whenever `IDX_POSTGRES_TEST_DSN`/`IDX_POSTGRES_DSN` are present in the environment (via `.env` or exported) -- this is a pre-existing, documented artifact (see `03-06-SUMMARY.md`'s identical note), not a regression from this plan. Confirmed the full offline suite (`uv run pytest -q`) is 100% green with `.env` absent and no DB env vars set.
- `.env` does not exist in a fresh worktree (gitignored) and `engine/config.py` resolves it relative to cwd, so the live-DB verification steps required copying the operator's own `.env` from the parent repo into this worktree for the session and creating the `idx_test` database, which did not yet exist on the shared `idx-postgres` container. Neither the copied `.env` nor the new database is part of any commit.

## User Setup Required

None - no external service configuration required. (The `idx_test` database created during verification lives only in the shared local Postgres container, not in any commit; the operator's own `.env` already had the primary `IDX_POSTGRES_DSN` configured from prior phases.)

## Next Phase Readiness
- `corporate_actions` now has both real RIGHTS rows with subscription prices live in Postgres -- plan 04's adjustment-series engine and plan 07's IND-05 replay gate can now compute a real TERP-based `adj_factor` across both ex-dates instead of the silently-wrong `1.0` this plan's objective identified as the phase's central risk.
- No blockers for 04-04 onward. `import_manual_ledger` is a small, reusable idempotent import that any future manual-ledger backfill (a third pre-retention rights issue, say) can call unchanged.

---
*Phase: 04-adjusted-series-indicators-grading-primitives*
*Completed: 2026-08-17*

## Self-Check: PASSED

All 8 modified/created source files verified present on disk. All 3 task commits
(`ae6442d`, `95cf059`, `945a482`) confirmed present in `git log`.
