---
phase: 05-trigger-risk-engine
plan: 07
subsystem: risk
tags: [pydantic, decimal, risk-limits, grandfathering, liquidity-gate]

# Dependency graph
requires:
  - phase: 05-trigger-risk-engine plan 01
    provides: RiskVerdictRow schema (engine/schema/risk_verdict.py) and its _coherent invariants
  - phase: 05-trigger-risk-engine plan 02
    provides: grandfather_for/load_grandfathered (engine/risk/grandfather.py), position_value_idr/PortfolioValue (engine/risk/portfolio.py), RISK_RULESET_VER (engine/risk/version.py)
provides:
  - engine/risk/limits.py -- every IPS.md Position Sizing/Liquidity constant, blueprint 7.3 defaults deliberately absent
  - engine/risk/book.py -- TickerRisk/BookSnapshot input contract for the five risk checks
  - engine/risk/checks.py -- check_single_position, check_sector, check_top5_concentration, check_liquidity, check_ticker_flag, run_checks
affects: [05-08 (correlated-cluster check plugs into book.clusters/run_checks), 05-06 (orchestrator populates BookSnapshot), phase 6/7 (daily brief renders RiskVerdictRow)]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Pure per-date check functions over a frozen BookSnapshot -- no I/O, mirrors engine/etl/auto_rejection.py::classify_limit_hit"
    - "Fail-closed-first branch ordering: check_liquidity and check_ticker_flag test the null/unknown-provenance/missing-row condition before any arithmetic or flag inspection, returning BLOCK immediately"
    - "PASS-is-recorded: every check emits one row per subject unconditionally, matching RISK-06's 'a missing row is never a pass'"

key-files:
  created:
    - engine/risk/limits.py
    - engine/risk/book.py
    - engine/risk/checks.py
    - engine/tests/test_risk_checks.py
  modified: []

key-decisions:
  - "FlagsSnapshot defined locally in engine/risk/book.py rather than imported from engine.triggers.context -- sibling wave-2 plan 05-04 authors that module concurrently in a separate worktree and it does not exist in this isolated worktree at execution time (see Deviations)"
  - "position.position_cap_pct read directly, never re-derived from conviction (05-RESEARCH Pattern 6) -- a defensive cap_coupling_ok sanity check flags but never blocks on a mismatch"
  - "check_top5_concentration never returns BLOCK, only PASS/WARN -- matches IPS.md's own Position Sizing table, which marks this row 'Warn' while the other three say 'Block increase'"

patterns-established:
  - "Pattern: RiskVerdictRow always constructed via the pydantic model (never a raw dict), so plan 05-01's _coherent validator runs on every row produced anywhere in the risk plane"

requirements-completed: [RISK-01, RISK-02, RISK-03, RISK-04, RISK-06]

# Metrics
duration: ~20min
completed: 2026-08-17
---

# Phase 05 Plan 07: Risk Checks (Position, Sector, Top-5, Liquidity, Ticker Flag) Summary

**Five pure risk-check functions over a BookSnapshot plus run_checks, each emitting a schema-validated PASS/WARN/BLOCK RiskVerdictRow per subject on every evaluated date -- fail-closed liquidity/flag gates, IPS.md-only thresholds, grandfathering wired to the real BBCA/BBRI/Financials breaches.**

## Performance

- **Duration:** ~20 min
- **Started:** 2026-08-17T13:05:00Z (approx)
- **Completed:** 2026-08-17T13:23:39Z
- **Tasks:** 3
- **Files modified:** 4 (all newly created)

## Accomplishments
- `engine/risk/limits.py` transcribes every IPS.md Position Sizing / Liquidity constant with a per-line source comment; blueprint §7.3's 8%/4%/30%/55% defaults appear nowhere (acceptance grep asserts 0 matches)
- `engine/risk/checks.py` implements all five deterministic checks plus `run_checks`, the RISK-06 assembler, with the `correlated_cluster` slot left open for plan 05-08 (`check_correlated_cluster` placeholder, called only when `book.clusters is not None`)
- The real three-position book's grandfathered breaches verify exactly against `policy/IPS.md`'s own recorded figures: BBCA 28.7%/WARN, BBRI 42.2%/WARN, Financials sector 70.9%/WARN, top-5 80.5%/PASS
- Liquidity gate fails closed on four distinct conditions (null, unknown-provenance, non-positive adtv) before any arithmetic touches the value, verified with a literal one-rupiah-either-side boundary test against the real BBCA weight
- 39 tests, 0 failures, no database required

## Task Commits

Each task was committed atomically:

1. **Task 1: IPS limit constants, BookSnapshot contract, single-position/sector checks** - `0fb264e` (feat)
2. **Task 2: top-5 concentration, fail-closed liquidity gate, ticker-flag block** - `e13e5a8` (feat)
3. **Task 3: run_checks assembler, RISK-06 PASS-is-recorded guarantee** - `4b1e39d` (feat)

**Plan metadata:** (this commit) `docs(05-07): complete risk-checks plan`

## Files Created/Modified
- `engine/risk/limits.py` - Every IPS.md Position Sizing/Liquidity constant (SECTOR_CAP_PCT=50, TOP5_CAP_PCT=90, LIQUIDITY_MULTIPLE=20/DIVISOR=100, TOP5_BREACH_VERDICT="WARN"), with the blueprint-defaults-not-used rationale quoted verbatim in the module docstring
- `engine/risk/book.py` - `TickerRisk`/`BookSnapshot` dataclasses; a local `FlagsSnapshot` copy (see Deviations)
- `engine/risk/checks.py` (434 lines) - `check_single_position`, `check_sector`, `check_top5_concentration`, `check_liquidity`, `check_ticker_flag`, `check_correlated_cluster` (placeholder), `run_checks`, `CHECK_ORDER`
- `engine/tests/test_risk_checks.py` (39 tests) - Builder helpers (`_position`, `_flags`, `_ticker_risk`, `_book`, `_real_book`) plus full coverage of every check's PASS/WARN/BLOCK paths, fail-closed conditions, and the assembler's schema/version/grandfathered invariants

## Decisions Made
- Read `position_cap_pct`/`current_weight_pct` directly rather than re-deriving the cap from conviction, per 05-RESEARCH Pattern 6 -- avoids a second source of truth that could drift from IPS.md
- `check_top5_concentration` never returns BLOCK -- IPS.md's own table marks this row's action-on-breach as "Warn", distinct from the other three "Block increase" rows; documented in a code comment so a future reader does not "normalise" it to BLOCK
- Liquidity's fail-closed branch is structured to return before any Decimal arithmetic touches `adtv20_idr`, per the threat model's T-05-33 disposition

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `FlagsSnapshot` defined locally in `engine/risk/book.py` instead of imported from `engine.triggers.context`**
- **Found during:** Task 1 (read_first step -- `engine/triggers/context.py`)
- **Issue:** The plan's `<interfaces>` context block instructs importing `FlagsSnapshot` from `engine.triggers.context` ("reused, not duplicated"). That module is authored by sibling wave-2 plan 05-04, which runs concurrently in a separate, isolated git worktree (both plans are wave 2, `depends_on: [01, 02]` only -- not on each other). `engine/triggers/context.py` does not exist anywhere in this worktree's filesystem or git history at execution time, so the import is impossible here; without it, `engine/risk/book.py` cannot compile and no test in this plan can run.
- **Fix:** Defined a field-for-field copy of `FlagsSnapshot` (`ts`, `uma`, `suspended`, `special_notation`, `full_call_auction`, `listing_board`, `limit_hit`) directly in `engine/risk/book.py`, transcribed exactly from plan 05-04-PLAN.md's own interface definition (verified by reading that plan file). The module docstring documents this as a deliberate, temporary duplication forced by worktree isolation and names the follow-up: once both wave-2 branches land on shared history, delete the local class and import `engine.triggers.context.FlagsSnapshot` instead. No file this plan's `files_modified` list does not name (`engine/triggers/context.py`) was created or touched, so no merge conflict is introduced against plan 05-04's branch.
- **Files modified:** `engine/risk/book.py` (within `files_modified` scope)
- **Verification:** `uv run pytest engine/tests/test_risk_checks.py -q` (39 passed), `uv run mypy engine/` (clean)
- **Committed in:** `0fb264e` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 blocking)
**Impact on plan:** Necessary to make the plan's own files compile and test inside worktree isolation; the design intent ("one definition serves both engines") is preserved as a documented follow-up rather than abandoned. No scope creep -- only `engine/risk/book.py` (already in this plan's `files_modified`) was touched.

## Issues Encountered
None beyond the FlagsSnapshot cross-plan dependency documented above.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- `run_checks(book)` is ready for plan 05-06's orchestrator to call once it can populate a `BookSnapshot` from real `positions/*.md` + `indicators` + `ticker_flags` data
- Plan 05-08's `check_correlated_cluster` has a clear seam: implement the function in `engine/risk/correlation.py`, wire it into `checks.py`'s `_CHECK_FUNCS`-adjacent dispatch (currently a dedicated branch in `run_checks`), and `book.clusters` starts arriving as non-`None`
- **Follow-up for whoever merges wave 2's branches:** once `engine/triggers/context.py` (plan 05-04) lands, delete the local `FlagsSnapshot` in `engine/risk/book.py` and import the canonical one instead -- both are currently field-identical, so this is a mechanical no-op change plus a re-run of this plan's test suite

## Known Stubs
- `engine/risk/book.py`'s `FlagsSnapshot` is a temporary local duplicate of `engine.triggers.context.FlagsSnapshot` (plan 05-04), not a functional stub -- no behavior is faked, but see "Next Phase Readiness" for the required post-merge cleanup.

---
*Phase: 05-trigger-risk-engine*
*Completed: 2026-08-17*

## Self-Check: PASSED

- FOUND: engine/risk/limits.py
- FOUND: engine/risk/book.py
- FOUND: engine/risk/checks.py
- FOUND: engine/tests/test_risk_checks.py
- FOUND: .planning/phases/05-trigger-risk-engine/05-07-SUMMARY.md
- FOUND commit: 0fb264e
- FOUND commit: e13e5a8
- FOUND commit: 4b1e39d
