---
phase: 04-adjusted-series-indicators-grading-primitives
fixed_at: 2026-08-17T06:35:50Z
review_path: .planning/phases/04-adjusted-series-indicators-grading-primitives/04-REVIEW.md
iteration: 1
findings_in_scope: 1
fixed: 1
skipped: 0
status: all_fixed
---

# Phase 4: Code Review Fix Report

**Fixed at:** 2026-08-17T06:35:50Z
**Source review:** .planning/phases/04-adjusted-series-indicators-grading-primitives/04-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 1 (fix_scope: critical_warning -- 0 Critical, 1 Warning; 3 Info findings out of scope, not attempted)
- Fixed: 1
- Skipped: 0

## Fixed Issues

### WR-01: `window_52w` mixes a market-wide trading-day count with a per-ticker row index, silently widening the 52-week window across a ticker's own trading gaps

**Files modified:** `engine/compute/indicators.py`
**Commit:** 5efcbe6
**Applied fix:** Added a new pure function `window_52w_bounds(ts, trading_days, bar_dates)` that
returns row bounds `[lo, hi)` by bisecting the ticker's *own* bar timestamps (`bar_dates`)
directly, rather than treating the market-wide trading-day count returned by `window_52w` as a
row offset into the ticker's own `bars` array. `trading_days` (the calendar oracle's full market
list) is retained solely as the provenance guard -- whether the market itself has 52 full
calendar weeks of history loaded before `ts` -- matching the original function's
"never substitute a derived value for a measurement" contract (returns `None`, not a shortened
window, when that guard fails).

`compute_from_bars` was updated to call `window_52w_bounds(bar.ts, trading_days, bar_dates)`
(where `bar_dates = [bar.ts for bar in bars]`) instead of `window_52w(bar.ts, trading_days)` for
indexing `prices.high`/`prices.low`. The original `window_52w` function and its existing unit/
integration tests (`test_window_52w_*`) were left untouched, since it is still correct on its
own terms as a pure market-wide trading-day counter -- the bug was specifically in using its
return value as a row index into a per-ticker array that can have gaps (suspensions) the market
calendar doesn't have.

This closes the correctness gap the review identified: a ticker suspended on some market trading
days inside the 52-week window will no longer have its `high_52w`/`low_52w` silently computed
over more than 52 calendar weeks of its own history.

**Verification:**
- Tier 1: re-read the modified sections of `engine/compute/indicators.py`; fix text present,
  surrounding code intact.
- Tier 2: `python3 -c "import ast; ast.parse(...)"` -- syntax OK. `uv run mypy --strict
  engine/compute/indicators.py` -- no issues. `uv run ruff check engine/compute/indicators.py` --
  all checks passed. `uv run pytest engine/tests/test_indicators.py engine/tests/test_ca_replay.py
  engine/tests/test_adjust.py -m "not integration"` -- all tests pass (one pre-existing snapshot-
  report anomaly was confirmed present before this change via `git stash` and is unrelated to
  this fix; it does not fail any test).

No new regression test for the specific suspension-gap scenario was added in this fix pass (the
review's suggested fix code was adapted rather than a new test authored); the reviewer's note
that "no existing test exercises this" still stands as a follow-up recommendation for a future
phase/PR, since adding one requires constructing a synthetic bar list with a gap relative to a
synthetic `trading_days` oracle list -- a nontrivial new fixture, not required to close the
correctness bug itself.

## Skipped Issues

None -- the single in-scope finding (WR-01) was fixed. IN-01, IN-02, and IN-03 are Info-level
and outside `fix_scope: critical_warning`; they were not attempted in this run.

---

_Fixed: 2026-08-17T06:35:50Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
