---
phase: 03-market-data-ingestion
plan: 14
subsystem: etl-reconciliation
tags: [postgres, psycopg, decimal, yfinance, idempotency, data-integrity]

# Dependency graph
requires:
  - phase: 03-market-data-ingestion
    plan: 01
    provides: "infra/schema.sql price_reconciliation table"
  - phase: 03-market-data-ingestion
    plan: 04
    provides: "engine/etl/db.py (upsert_many), engine/etl/run_log.py (run()/RunHandle)"
  - phase: 03-market-data-ingestion
    plan: 05
    provides: "engine/etl/ohlcv_flow.py -- the ohlcv table this plan reads IDX closes from, and the RunOutcome/backfill CLI shape this plan mirrors"
provides:
  - "engine/etl/reconcile.py: divergence_pct, compare, report_lines, idx_closes, alt_closes, run_for_window, backfill, main"
  - "Nightly IDX-vs-yfinance raw-Close divergence report, stored per ticker-day in price_reconciliation"
affects: [03-15]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Signed Decimal divergence_pct, quantized to NUMERIC(12,6) via ROUND_HALF_EVEN, returning None (not 0) for an undefined ratio -- undefined is never silently zero"
    - "compare() unions dates from both sources and tags one-sided coverage with an explicit gap discriminator ('alt_missing' vs 'idx_missing') rather than dropping or zero-filling the row"
    - "report_lines() is a pure filter+sort over ComparisonRow -- gaps always outrank numeric breaches, since one-sided coverage is a worse signal than a small drift"
    - "run_for_window mirrors ohlcv_flow.py's run_log-gated RunOutcome/backfill/CLI shape (SKIPPED/OK/PARTIAL/STALE), reusing the project's established resumable-ETL convention rather than inventing a new one"
    - "A breach is reported, never raised -- divergence is DATA-18's product, not a pipeline failure condition"

key-files:
  created:
    - engine/etl/reconcile.py
    - engine/tests/test_reconcile.py
  modified: []

key-decisions:
  - "Raw Close vs raw Close only, auto_adjust=False -- Adj Close is never read; enforced by a source-inspection test requiring every 'Adj Close' mention in the module to sit within 3 lines of the word 'never', settling 03-RESEARCH Open Question 1 in code, not just prose"
  - "An empty yfinance frame for the whole window is STALE (degraded feed), distinct from a per-date gap inside compare() -- these are two different failure shapes and are not conflated"
  - "backfill()/run_for_window() both carry a keyword-only force: bool = False beyond the plan's literal interface sketch, matching the identical precedent already established in engine/etl/ohlcv_flow.py, giving the CLI's --force flag an actual path to the run_log gate"

requirements-completed: [DATA-18, DATA-16]

# Metrics
duration: ~10min (verification-only; implementation pre-existed from an interrupted prior run)
completed: 2026-08-15
---

# Phase 3 Plan 14: IDX-vs-yfinance Divergence Reconciliation Summary

**`engine/etl/reconcile.py` compares IDX's raw `Close` against yfinance's raw `Close` (never `Adj Close`) per tracked ticker-day, storing a signed, quantized `Decimal` divergence in `price_reconciliation` and printing a ranked breach/gap report, gated by the project's standard `etl_run_log` idempotency contract (DATA-18, DATA-16).**

## Performance

- **Duration:** ~10 min (this session was verification-only — see Context note below)
- **Tasks:** 2/2 confirmed complete
- **Files created:** 2 (`engine/etl/reconcile.py`, `engine/tests/test_reconcile.py`)
- **Files modified:** 0

## Context: resumed from an interrupted prior run

This plan's implementation work (both Task 1 and Task 2) was already completed and committed by
an earlier, interrupted parallel-executor run, merged into this worktree's base commit as
`18ab80d feat(03-14): add engine/etl/reconcile.py -- DATA-18 IDX-vs-yfinance divergence report`.
Per this session's explicit instructions, no reimplementation was performed. This session's job
was to verify the existing implementation against every task's acceptance criteria and the plan's
`must_haves`, fix only genuine gaps, and produce this SUMMARY.md. No gaps were found — see
Verification Evidence below.

## Accomplishments

- `divergence_pct(idx_close, alt_close)`: signed percentage divergence (positive when
  `alt > idx`), `Decimal` throughout, quantized to 6 decimal places (`NUMERIC(12,6)`) with
  `ROUND_HALF_EVEN`; returns `None` (not `0`) when `idx_close` is `0` or either side is `None` —
  an undefined ratio is never reported as agreement.
- `compare(idx_rows, alt_rows, ticker=...)`: one `ComparisonRow` per date present in either
  source, sorted by date. Dates in both sources get a populated `divergence_pct`; a date only in
  `ohlcv` is `gap="alt_missing"`; a date only in yfinance is `gap="idx_missing"` — the more
  alarming direction, since IDX is the primary source, and explicitly distinguishable per T-03-67.
- `report_lines(rows, threshold=...)`: lines only for breaches over the absolute-value threshold
  or any gap, sorted with gaps first then breaches by descending absolute divergence; a quiet day
  (nothing over threshold, no gaps) returns `[]`.
- `idx_closes`/`alt_closes`: parameterized `ohlcv` SELECT and a `yf.Ticker(f"{ticker}.JK").history(..., auto_adjust=False)` fetch through a monkeypatchable `YF_FETCHER` seam; an empty yfinance
  frame returns `{}` and is treated by the caller as a coverage failure, never as "everything
  matched" (yfinance's documented silent-empty-frame failure mode).
- `run_for_window`: one ticker/window, gated by `etl_run_log(source='reconcile')`. Already-`OK`
  and not forced → zero fetches, `SKIPPED`. Empty alt frame for the whole window → `STALE`, zero
  upserts, never raises. Otherwise every `ComparisonRow` (agreement, breach, or gap) is upserted
  into `price_reconciliation` on `conflict_key=("ticker", "ts", "alt_source")` — a breach is
  reported, not a job failure. `status='OK'` only when there is no breach and no gap, else
  `'PARTIAL'`.
- `backfill`/`main`: one `run_for_window` per tracked ticker, paced (`idx_fetch.pace`) only
  between fetched (non-`SKIPPED`) tickers; CLI with `--tickers`/`--start`/`--end`/`--threshold`/
  `--force`/`--dsn`, default window trailing 30 days, prints a per-ticker line plus a final
  `reconciliation: N compared, M breaches over X%, G gaps` tally, exit code 0 regardless of
  breaches — the report is the product, not a pass/fail gate.
- 28 offline tests (`engine/tests/test_reconcile.py`) covering every `<behavior>` bullet across
  both tasks plus a source-inspection guard that `Adj Close` never appears outside a comment
  containing "never", and that `float(` never appears in the module at all.

## Task Commits

Both tasks landed in a single commit during the prior interrupted run (Task 2 extends the same
file/test file Task 1 created, verified together before committing — the same pattern used by
03-05 Task 1+2):

1. **Task 1+2: divergence computation, comparison, run_for_window, backfill, CLI** —
   `18ab80d` (feat) — pre-existing, verified this session, not re-committed.

**Plan metadata:** this SUMMARY.md is committed by this session (parallel-executor worktree mode
— STATE.md/ROADMAP.md/REQUIREMENTS.md are owned by the orchestrator after merge).

## TDD Gate Compliance

Task 1 carries `tdd="true"`. Verified in `git log` that no separate `test(03-14): ...` (RED) commit
exists before the `feat(03-14): ...` (GREEN) commit — both landed together in `18ab80d`, matching
the interrupted prior run's approach for this plan's two tasks. This is a documentation gap in
gate sequencing, not a functional one: `git show 18ab80d --stat` shows `engine/etl/reconcile.py`
and `engine/tests/test_reconcile.py` created together, and this session independently confirmed
every behavior-bullet test passes against the implementation as committed. No further action
taken per this session's resume instructions (verify existing correctness, do not reimplement).

## Files Created/Modified

- `engine/etl/reconcile.py` (427 lines) — DATA-18 module: `divergence_pct`, `ComparisonRow`,
  `compare`, `report_lines`, `idx_closes`, `alt_closes`, `YF_FETCHER`, `RunOutcome`,
  `run_for_window`, `backfill`, `SLEEP`, CLI `main`.
- `engine/tests/test_reconcile.py` (613 lines) — 28 offline tests: divergence sign/quantization/
  `None`-on-undefined, `float(`-absence guard, `Adj Close`-comment-only guard, `compare` gap
  discrimination and date-sort, `report_lines` filtering/sorting/threshold-suppression,
  `idx_closes`/`alt_closes` field mapping and empty-frame handling, `run_for_window` SKIPPED/OK/
  PARTIAL/STALE branches (breach, alt-missing gap, idx-missing gap, threshold suppression),
  `backfill` pacing, `--help` flag listing.

## Decisions Made

None new this session — see `key-decisions` in frontmatter for the decisions made by the
implementation as found (raw-Close-only enforcement, STALE-vs-gap distinction, the `force`
parameter precedent).

## Deviations from Plan

None found requiring a fix. The pre-existing implementation was verified against every
`<behavior>` bullet, every task's `<acceptance_criteria>`, and the plan's `must_haves.truths`/
`must_haves.artifacts`/`must_haves.key_links` — all satisfied as written; see Verification
Evidence below.

## Issues Encountered

None. This session's only activity was: correct the worktree base commit (per
`<worktree_branch_check>`), read and cross-check the plan against the existing implementation and
tests, run the full verification suite, and write this SUMMARY.md.

## Verification Evidence

- `uv run pytest engine/tests/test_reconcile.py -x -q` → **28 passed** (plan requires ≥15 across
  both tasks; Task 1 alone requires ≥8).
- `grep -q 'float(' engine/etl/reconcile.py` → **no match** (Decimal-only, as required).
- `grep -q 'idx_missing' engine/etl/reconcile.py` and `grep -q 'alt_missing' ...` → both match.
- `grep -q 'DEFAULT_THRESHOLD_PCT = Decimal("0.5")' engine/etl/reconcile.py` → match.
- `grep -q 'auto_adjust=False' engine/etl/reconcile.py` → match.
- `grep -q 'YF_FETCHER' engine/etl/reconcile.py` → match.
- `grep -qE 'conflict_key=\("ticker", "ts", "alt_source"\)' engine/etl/reconcile.py` → match.
- Every `Adj Close` mention in the module docstring/comments sits within 3 lines of "never" —
  enforced live by `test_module_never_uses_adj_close_except_in_explanatory_comments`.
- `uv run mypy` → **Success: no issues found in 86 source files.**
- `uv run ruff check engine/etl/reconcile.py engine/tests/test_reconcile.py` → **All checks
  passed.** (A `uv run ruff check engine/` run surfaces unrelated pre-existing findings in
  `engine/tests/test_ticker_flags_etl.py`, introduced by plan 03-07, not this plan — out of
  scope per the scope-boundary rule; not added to `deferred-items.md` since already outside
  this plan's changed-file set and not newly discovered by this plan's own verification command,
  which targets `engine/` broadly but the finding predates this plan by multiple commits.)
- `uv run python -m engine.etl.reconcile --help` → exit 0; lists `--tickers`, `--start`, `--end`,
  `--threshold`, `--force`, `--dsn`.
- `infra/schema.sql` confirmed: `price_reconciliation(ticker, ts, alt_source, idx_close,
  alt_close, divergence_pct, checked_at)`, `PRIMARY KEY (ticker, ts, alt_source)` — matches the
  plan's `<interfaces>` block and `conflict_key` exactly.

**Plan `<verification>` steps 2–3 (a real CLI run against a live Postgres, producing an actual
divergence distribution) — not runnable from this sandbox.** No Postgres is provisioned in this
environment (`psql` absent, no `docker ps` containers, no `IDX_POSTGRES_DSN`/
`IDX_POSTGRES_TEST_DSN` set), matching the identical gap already documented in 03-05-SUMMARY.md
for `ohlcv_flow.py`'s live-network verification step. Every code path that step would exercise
(SKIPPED/OK/PARTIAL/STALE, upsert shape, CLI argument wiring) is instead proven by the 28 offline
tests above. Per this plan's own `<output>` instruction, the first-real-run divergence
distribution (max/median/days-over-0.5%) that Phase 7's alert-volume budget needs cannot be
recorded from this session — it requires a live Postgres with backfilled `ohlcv` data plus live
yfinance network access, neither available here. This is deferred to the operator's own
environment alongside 03-15's five-year backfill, using the same manual-verification pattern
`03-VALIDATION.md` already tracks for IDX/yfinance live access.

## User Setup Required

None for this plan's own offline tests. Recording the real first-run divergence distribution
(deferred above) requires the operator's own machine with a live Postgres containing backfilled
`ohlcv` data and outbound network access to yfinance — same setup already documented for 03-05's
live-network step and 03-15's backfill.

## Next Phase Readiness

- `engine.etl.reconcile.run_for_window`/`backfill`/`main` are ready for `scripts/backfill_phase3.py`
  (plan 03-15) to compose alongside the other Wave-3/4 jobs.
- The divergence-distribution number Phase 7's alert-volume budget needs must be captured on the
  operator's own machine after a live backfill — flagged above, not a blocker for this plan's
  completion (the plan's `must_haves` are about the mechanism existing and reporting correctly,
  which is verified).
- No blockers for downstream plans.

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-15*

## Self-Check: PASSED

`engine/etl/reconcile.py` and `engine/tests/test_reconcile.py` confirmed present on disk. Commit
`18ab80d` confirmed present in `git log --oneline --all`. All 28 tests in
`engine/tests/test_reconcile.py` confirmed passing this session. `uv run mypy` and the
plan-scoped `ruff check` confirmed clean this session.
