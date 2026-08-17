---
phase: 05-trigger-risk-engine
plan: 08
subsystem: risk-engine
tags: [postgres, corr, psycopg, pydantic, risk-verdicts, correlation]

# Dependency graph
requires:
  - phase: 05-trigger-risk-engine (plan 05-07)
    provides: engine/risk/{book,checks,limits,grandfather,portfolio,version}.py -- BookSnapshot,
      TickerRisk, the four non-correlation risk checks, run_checks' CHECK_ORDER assembler, and
      the check_correlated_cluster placeholder this plan replaces
provides:
  - engine/risk/correlation.py -- pair_correlations (Postgres corr() over close * adj_factor)
    and clusters_from_pairs (pure, mutual- not transitive-correlation cluster detection)
  - engine/risk/checks.py::check_correlated_cluster -- RISK-05's verdict function
  - engine/risk/engine.py -- build_book/evaluate_date/write_date orchestrator plus a CLI,
    the module that turns a date into a complete, persisted risk_verdicts row set
affects: [05-09, 05-10, 05-11, 05-12, 06-daily-brief]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "DB-shell-around-pure-compute split for SQL-backed correlation (correlated_clusters
      thinly wraps pair_correlations + the pure clusters_from_pairs), mirroring
      engine/compute/indicators.py's compute_indicators/compute_from_bars split"
    - "Composite-key DELETE-then-upsert via unnest() over two parallel bound arrays, for a
      write_date that must leave a table holding exactly one run's output for a date"
    - "psycopg.types.json.Jsonb(...) wrap required for any dict written to a JSONB column
      through db.upsert_many -- a bare dict is not adaptable"

key-files:
  created:
    - engine/risk/correlation.py
    - engine/risk/engine.py
    - engine/tests/test_risk_correlation.py
    - engine/tests/test_risk_engine.py
    - engine/tests/fixtures/risk_correlation/{bbca,bbri,cbdk}.json
  modified:
    - engine/risk/limits.py
    - engine/risk/checks.py
    - engine/tests/test_risk_checks.py

key-decisions:
  - "load_holdings implemented locally in engine/risk/engine.py rather than importing
    engine/triggers/positions.py -- that module belongs to plan 05-06 (wave 4), which has
    not executed yet at this plan's wave (3); duplicating the small HOLDING-only-from-git
    helper keeps this plan self-contained within its declared file scope rather than
    reaching into a sibling plan's not-yet-created file."
  - "write_date's DELETE is a single parameterized statement keyed on the (check_id,
    subject) composite via unnest() over two parallel arrays, not independent
    check_id = ANY(...) AND subject = ANY(...) predicates -- the latter (the plan's own
    literal SQL sketch) would incorrectly spare a stale row whose check_id and subject each
    individually appear somewhere in the run's output but never together as a pair."
  - "Correlation fixture built from the live dev Postgres (last 130 trading days through
    2026-08-14) rather than the exact 2026-08-17 date in 05-RESEARCH.md, since the ingested
    range stops at 2026-08-14; the integration test tolerates a 0.02 delta against the
    researched figures and documents why."

requirements-completed: [RISK-01, RISK-02, RISK-03, RISK-04, RISK-05, RISK-06]

duration: 55min
completed: 2026-08-17
---

# Phase 05 Plan 08: Correlated-Cluster Check and Risk Orchestrator Summary

**Postgres-native pair correlation over the corporate-action-adjusted series feeding a
mutual-correlation cluster detector, plus the risk engine orchestrator (`build_book` /
`evaluate_date` / `write_date`) that turns a date into a complete, persisted `risk_verdicts`
row set with an idempotent composite-key rerun invariant.**

## Performance

- **Duration:** ~55 min
- **Completed:** 2026-08-17
- **Tasks:** 3 (all `type="auto"`)
- **Files modified:** 8 (5 created, 3 modified) + 3 fixture files

## Accomplishments
- `engine/risk/correlation.py`: `pair_correlations` runs Postgres's own `corr()` aggregate
  over `close * adj_factor` (never raw `close`), with a dedicated precondition query that
  raises `AdjustmentError` naming the ticker/date before the correlation query ever runs if
  any row has a NULL `adj_factor` -- so a truncated series can never produce a clean-looking
  wrong answer.
- `clusters_from_pairs` is pure and requires MUTUAL correlation (every pair in a candidate
  group above threshold), not transitive chains -- proven by a dedicated offline test for the
  A-B/B-C-but-not-A-C trap -- and returns only maximal clusters.
- `check_correlated_cluster` (RISK-05) replaces plan 05-07's placeholder: PASS when
  `book.clusters == ()` (measured, no cluster), WARN (never BLOCK) when one or more clusters
  are found, matching blueprint 7.3's Warn-only action for this row.
- `engine/risk/engine.py`'s `build_book` sources `adtv20_idr`/`adtv20_source` from
  `indicators` and flags from `ticker_flags` (never `position.adtv20_idr`), and resolves
  `clusters` to `()` (arithmetically impossible with <3 holdings), a measured tuple, or `None`
  (correlation disabled or an `AdjustmentError` occurred) -- so `run_checks` never fabricates
  a PASS for an unmeasured correlation.
- `write_date` deletes exactly the `(check_id, subject)` pairs stale for the date (via
  `unnest()` over two parallel arrays, not independent `ANY()` predicates) before upserting,
  proven idempotent and proven to drop a sold position's rows by live-Postgres integration
  tests.
- Verified live against the operator's own development database:
  `uv run python -m engine.risk.engine --date 2026-07-31 --dry-run` →
  `2026-07-31 rows=13 pass=10 warn=3 block=0` -- exactly the "two position WARNs, one sector
  WARN" the grandfather table predicts, with a written `correlated_cluster` PASS row.

## Task Commits

Each task was committed atomically:

1. **Task 1: Pair correlation over the adjusted series and connected-component cluster
   detection** - `a27745e` (feat)
2. **Task 2: check_correlated_cluster and the risk orchestrator** - `018ef1d` (feat)
3. **Task 3: Live-Postgres risk orchestration and idempotency tests** - `065bc1c` (test)

_Note: this plan ran in a parallel worktree; the metadata commit (SUMMARY.md,
REQUIREMENTS.md) is a separate commit made by this same agent per the worktree protocol,
not the orchestrator's later merge._

## Files Created/Modified
- `engine/risk/correlation.py` - `PairCorrelation`, `pair_correlations`, `clusters_from_pairs`, `correlated_clusters`
- `engine/risk/limits.py` - `CORRELATION_THRESHOLD`/`CORRELATION_WINDOW_DAYS`/`CORRELATION_MIN_CLUSTER`
- `engine/risk/checks.py` - `check_correlated_cluster` (real implementation, replaces the plan-05-07 placeholder)
- `engine/risk/engine.py` - `load_holdings`, `build_book`, `evaluate_date`, `write_date`, CLI (`--date`/`--start`/`--end`/`--dry-run`)
- `engine/tests/test_risk_correlation.py` - 8 offline + 4 integration tests
- `engine/tests/test_risk_engine.py` - 11 integration tests (idempotency, fail-closed, sold-position cleanup, grandfather policy)
- `engine/tests/test_risk_checks.py` - two tests updated (placeholder's `NotImplementedError` assertion replaced with real PASS/WARN assertions)
- `engine/tests/fixtures/risk_correlation/{bbca,bbri,cbdk}.json` - real ohlcv rows exported from the live dev Postgres, ≤130 rows each, all under 41 KB

## Decisions Made
- `load_holdings` implemented locally in `engine/risk/engine.py` rather than depending on
  `engine/triggers/positions.py` (plan 05-06, a later wave that has not executed yet) --
  keeps this plan self-contained within its declared file scope.
- `write_date`'s DELETE uses `unnest()` over two parallel bound arrays keyed on the
  `(check_id, subject)` composite pair, correcting the plan's own literal SQL sketch (two
  independent `ANY()` predicates), which would have spared stale rows whose check_id and
  subject individually matched something in the run's output without matching as a pair.
- The correlation fixture's export date is 2026-08-14 (the ingested range's actual latest
  date), not 2026-08-17 as in 05-RESEARCH.md's live demonstration; the integration test's
  0.02 tolerance and its own docstring explain why re-verifying the same query against a
  one-day-later snapshot is still the correct proof.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `load_holdings` does not exist yet anywhere in the codebase**
- **Found during:** Task 2 (`engine/risk/engine.py`)
- **Issue:** The plan's `<interfaces>` and read_first both reference `load_holdings` /
  `engine/triggers/positions.py` / `engine/triggers/engine.py` as if already built. None of
  the three exist -- they belong to plan 05-06, which is wave 4 (this plan is wave 3, and
  its own `depends_on` is only `[07]`).
- **Fix:** Implemented `load_holdings(glob=DEFAULT_HOLDINGS_GLOB)` directly in
  `engine/risk/engine.py`, matching 05-PATTERNS.md's documented shape exactly (read via
  `engine.journal.frontmatter_io.read_thesis_file`, filter to `PositionHolding`), rather than
  creating `engine/triggers/positions.py` (out of this plan's declared file scope and would
  risk colliding with plan 05-06's own deliverable).
- **Files modified:** `engine/risk/engine.py`
- **Verification:** `engine/tests/test_risk_engine.py`'s 11 integration tests all call
  `load_holdings` against real `tmp_path` position files and pass.
- **Committed in:** `018ef1d` (Task 2 commit)

**2. [Rule 1 - Bug] `Path.glob` rejects an absolute pattern on CPython 3.13**
- **Found during:** Task 3 (writing `engine/tests/test_risk_engine.py`, first integration
  run)
- **Issue:** `Path().glob(glob)` raised `NotImplementedError: Non-relative patterns are
  unsupported` the moment a test passed an absolute `tmp_path`-rooted glob -- CPython 3.13
  changed `Path.glob`'s handling of absolute patterns relative to a relative `Path()`.
- **Fix:** `load_holdings` now splits an absolute `glob` into its parent directory and final
  relative component (`pattern.parent.glob(pattern.name)`) before globbing; a relative glob
  still resolves against the current working directory as before.
- **Files modified:** `engine/risk/engine.py`
- **Verification:** All 11 `test_risk_engine.py` integration tests pass, several of which
  pass an absolute `tmp_path`-rooted glob.
- **Committed in:** `018ef1d` (Task 2 commit)

**3. [Rule 1 - Bug] A bare Python `dict` is not adaptable to a JSONB placeholder**
- **Found during:** Task 3 (first live-Postgres `write_date` call)
- **Issue:** `db.upsert_many` passed `RiskVerdictRow.model_dump()`'s `evidence` field (a
  plain `dict`) straight to `cursor.executemany`; psycopg raised
  `ProgrammingError: cannot adapt type 'dict' using placeholder '%s'` -- `engine/risk/engine.py`
  was the first module in this plan's scope to actually write a JSONB-carrying row through
  `db.upsert_many` against real Postgres (offline unit tests never touch the database).
- **Fix:** `write_date` wraps `evidence` with `psycopg.types.json.Jsonb(...)` before handing
  rows to `db.upsert_many`, the same explicit-wrap idiom already used by
  `engine/etl/run_log.py`'s `detail` column.
- **Files modified:** `engine/risk/engine.py`
- **Verification:** All 11 `test_risk_engine.py` integration tests pass, including assertions
  that read `evidence` back out of the JSONB column.
- **Committed in:** `018ef1d` (Task 2 commit)

**4. [Rule 1 - Bug] Two `test_risk_checks.py` tests asserted the plan-05-07 placeholder's
`NotImplementedError`**
- **Found during:** Task 2, after replacing the placeholder
- **Issue:** `test_check_correlated_cluster_raises_not_implemented` and
  `test_run_checks_calls_correlated_cluster_when_clusters_measured` (both written by plan
  05-07 to lock in the placeholder's contract) now fail once `check_correlated_cluster` has a
  real implementation -- they test removed behavior, not a regression.
- **Fix:** Replaced both with assertions on the real PASS/WARN behavior (`clusters=()` → PASS;
  a non-empty cluster tuple → WARN with the cluster echoed in `evidence`).
- **Files modified:** `engine/tests/test_risk_checks.py`
- **Verification:** `uv run pytest engine/tests/test_risk_checks.py -q` — all 42 tests pass.
- **Committed in:** `018ef1d` (Task 2 commit)

**5. [Rule 1 - Bug] `SIM108` ruff finding on the CLI's dry-run/write branch**
- **Found during:** Task 2, `uv run ruff check`
- **Issue:** An `if`/`else` block assigning `rows` was flagged in favor of a ternary.
- **Fix:** Collapsed to a ternary expression.
- **Files modified:** `engine/risk/engine.py`
- **Verification:** `uv run ruff check engine/` exits clean.
- **Committed in:** `018ef1d` (Task 2 commit)

---

**Total deviations:** 5 auto-fixed (1 blocking dependency, 4 bugs)
**Impact on plan:** All five were necessary for the orchestrator to actually run against live
Postgres and for the test suite to stay internally consistent after the placeholder was
replaced. No scope creep -- `engine/triggers/positions.py` (plan 05-06's own file) was
deliberately NOT created.

## Issues Encountered
- The correlation fixture could not be captured at the exact 2026-08-17 date 05-RESEARCH.md
  used for its live demonstration, because the operator's live database's `ohlcv` ingestion
  for BBCA/BBRI/CBDK stops at 2026-08-14. Resolved by exporting the fixture at 2026-08-14
  (re-verified live against the same query, producing 0.7224/0.4917/0.4873 -- within 0.001 of
  the researched figures) and documenting the tolerance rationale in the test file rather than
  treating the one-day difference as a discrepancy.
- `docker exec idx-postgres psql ... > file.json` commands were flagged by the worktree's
  command-complexity guard when written as shell loops; resolved by writing single-ticker
  commands and a small Python fixture-assembly script instead of a `for` loop.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- RISK-01 through RISK-06 are all complete; `engine/risk/engine.py`'s CLI is ready for
  Phase 6's daily-brief job to call (`write_date`) or Phase 9's calibration work to call
  (`evaluate_date` with `--dry-run`).
- The current three-position book (BBCA/BBRI/CBDK) has been verified live to produce no
  correlated cluster (BBCA/BBRI at 0.72, the pair to watch as the book grows past 3
  Financials-sector names).
- `engine/triggers/positions.py` does not yet exist; when plan 05-06 executes, its own
  `load_holdings` will duplicate the small helper this plan added locally to
  `engine/risk/engine.py` -- a future consolidation (not blocking) could have
  `engine/risk/engine.py` import from `engine/triggers/positions.py` once that module exists,
  but the two implementations are behaviorally identical today so there is no drift risk in
  the meantime.

---
*Phase: 05-trigger-risk-engine*
*Completed: 2026-08-17*

## Self-Check: PASSED

All 11 files listed under "Files Created/Modified" confirmed present on disk; all three
task commits (`a27745e`, `018ef1d`, `065bc1c`) confirmed present in `git log`.
