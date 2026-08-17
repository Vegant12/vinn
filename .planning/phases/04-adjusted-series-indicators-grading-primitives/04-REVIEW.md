---
phase: 04-adjusted-series-indicators-grading-primitives
reviewed: 2026-08-17T00:00:00Z
depth: standard
files_reviewed: 32
files_reviewed_list:
  - .github/workflows/ci.yml
  - RUNBOOK.md
  - engine/compute/__init__.py
  - engine/compute/adjust.py
  - engine/compute/grader.py
  - engine/compute/indicators.py
  - engine/compute/lot_tick.py
  - engine/compute/version.py
  - engine/etl/corporate_actions.py
  - engine/schema/corporate_action.py
  - engine/schema/indicator.py
  - engine/tests/__snapshots__/test_indicators.ambr
  - engine/tests/conftest.py
  - engine/tests/fixtures/ca_replay/bbri_2021_09_08.json
  - engine/tests/fixtures/ca_replay/pani_2022_08_09.json
  - engine/tests/fixtures/indicators_bbca_2024_01.json
  - engine/tests/test_adjust.py
  - engine/tests/test_ca_replay.py
  - engine/tests/test_corporate_action_schema.py
  - engine/tests/test_corporate_actions_etl.py
  - engine/tests/test_grader.py
  - engine/tests/test_indicator_schema.py
  - engine/tests/test_indicators.py
  - engine/tests/test_lot_tick.py
  - engine/tests/test_manual_ca_entry.py
  - engine/tests/test_schema_sql.py
  - infra/schema.sql
  - ledger/README.md
  - ledger/manual_corporate_actions.jsonl
  - pyproject.toml
  - scripts/manual_ca_entry.py
  - uv.lock
findings:
  critical: 0
  warning: 1
  info: 3
  total: 4
status: issues_found
---

# Phase 4: Code Review Report

**Reviewed:** 2026-08-17
**Depth:** standard
**Files Reviewed:** 32
**Status:** issues_found

## Summary

Phase 4 implements the corporate-action adjustment pipeline (`engine/compute/adjust.py`),
the indicator compute layer (`engine/compute/indicators.py`), the grading primitive
(`engine/compute/grader.py`), lot/tick helpers (`engine/compute/lot_tick.py`), and the
manual/automated corporate-action ETL (`engine/etl/corporate_actions.py`), plus the schema,
SQL, CI, and test surface that supports them.

Overall the code is disciplined: all database access is parameterized (no SQL injection
surface), no hardcoded secrets or dangerous calls (`eval`, `exec`, `shell=True`) appear
anywhere in scope, arithmetic is deliberately `Decimal`-only in the money-adjacent module
(`adjust.py`) with explicit source-inspection guards enforcing it, and the corporate-action
replay gate (`test_ca_replay.py`) is a genuinely strong regression backstop with a documented
negative control. No critical security or correctness defects were found.

One real correctness edge case was found in the 52-week high/low window computation
(`indicators.py`), documented below as a Warning, plus three Info-level maintainability
observations. None of these block the phase; the Warning is worth tracking because it silently
produces a wider-than-52-week high/low window for a ticker with a genuine trading gap
(suspension), which the codebase's own `adjust.py` docstring acknowledges can happen but which
`indicators.py`'s window logic does not account for.

## Warnings

### WR-01: `window_52w` mixes a market-wide trading-day count with a per-ticker row index, silently widening the 52-week window across a ticker's own trading gaps

**File:** `engine/compute/indicators.py:175-207` (window_52w), `engine/compute/indicators.py:272-278` (usage in `compute_from_bars`)

**Issue:** `window_52w(ts, trading_days)` returns the count of trading days across the
**entire market** (via `calendar.trading_days_between`, sourced from `index_daily`/IHSG,
loaded once per ticker run in `compute_indicators`) within the 52 calendar weeks ending
`ts`. `compute_from_bars` then uses that count directly as a **row offset** into this
ticker's own `bars` array:

```python
if window_n is not None and i - window_n + 1 >= 0:
    start_idx = i - window_n + 1
    high_52w_val = _dec(float(prices.high[start_idx : i + 1].max()), PRICE_QUANT)
    low_52w_val = _dec(float(prices.low[start_idx : i + 1].min()), PRICE_QUANT)
```

This is only correct if the ticker has exactly one bar for every market trading day inside
that 52-week span. The codebase itself documents that this is not always true:
`adjust.py::cum_close_before`'s docstring states plainly that "a suspended ticker has no
bar" (`engine/compute/adjust.py:203-209`), and `ticker_flags.suspended` exists specifically
to track this state. If a tracked ticker was suspended (or otherwise missing bars) on some
market trading days inside the 52-week window, `window_n` (a market-wide count) will exceed
the number of rows this ticker actually has covering that same calendar span, so
`start_idx` under-shoots and the resulting `high_52w`/`low_52w` is computed over MORE than
52 calendar weeks of this ticker's own history — silently, with no signal that the window
was widened. This is exactly the class of failure IND-02's "no derived value silently
substituted for a measurement" rule targets, but for the window's date range rather than
the value itself.

No existing test exercises this: every indicators test that builds `trading_days` derives
it directly from the same bar list (`_trading_days_for(bars)`) or seeds `index_daily` with
the identical date list used for `ohlcv` (`_seed_full_ticker`, `_seed_index_daily` in
`test_indicators.py`), so `trading_days` and the ticker's own bar dates are always
1:1 in the test suite — the gap scenario is never constructed.

**Fix:** Derive the 52-week window from the ticker's own bar timestamps directly (date-range
bisection on `[bar.ts for bar in bars]`) rather than row-counting a market-wide trading-day
tally, e.g.:

```python
def window_52w_bounds(ts: dt.date, bar_dates: Sequence[dt.date]) -> tuple[int, int] | None:
    """Row bounds [lo, hi) into THIS ticker's own bar_dates for the 52 calendar weeks
    ending ts -- immune to gaps in this ticker's own history vs. the market calendar."""
    span_start = ts - dt.timedelta(days=WINDOW_52W_CALENDAR_DAYS - 1)
    if not bar_dates or span_start < bar_dates[0]:
        return None
    lo = bisect_left(bar_dates, span_start)
    hi = bisect_right(bar_dates, ts)
    return lo, hi
```

and use `hi - lo >= <full oracle-derived window_n at this ts>` (or simply require
`bar_dates[lo] >= market span_start` and accept whatever rows actually exist) as the
None/partial-year guard, instead of assuming row-count equality between two different
series.

## Info

### IN-01: `cross_check` does not consult already-recorded `corporate_actions` rows, so a `--force` rerun re-queues manual-entry prompts for a rights issue already resolved via the manual ledger

**File:** `engine/etl/corporate_actions.py:258-281` (`cross_check`), `engine/etl/corporate_actions.py:513-527` (`run_for_ticker` usage)

**Issue:** `cross_check` only compares yfinance-derived `SPLIT`/`REVERSE_SPLIT` actions
against the announcement feed; it never queries the `corporate_actions` table for an
existing `RIGHTS` row (e.g. one imported from `ledger/manual_corporate_actions.jsonl` via
`import_manual_ledger`) covering the same `ex_date`. Under normal operation this is masked
by `run_log` gating (`skip_if_done=not force`), but a `--force` rerun of the same
`(ticker, start, end)` window will re-detect the rights-shaped announcement as "unmatched"
and re-queue a `PENDING_MANUAL_PATH` entry and print another "MANUAL ENTRY REQUIRED" line
for an action the operator has already resolved.

**Fix:** In `run_for_ticker`, before calling `_resolve_rights_announcement` on an unmatched
row, check whether `corporate_actions` already has a `RIGHTS` row for `(ticker, ex_date)`
(within `MATCH_WINDOW_DAYS`) and skip queuing if so.

### IN-02: `_download_attachment` builds a filesystem path from an unvalidated announcement id

**File:** `engine/etl/corporate_actions.py:347-386`

**Issue:** `path = raw_dir / f"ca_{ann_id}.pdf"` where `ann_id = row.get("id")` comes
straight from the `announcements` table with no format check in this function. Elsewhere
in the schema comment (`infra/schema.sql:71`), `announcements.id` is documented as
`sha256(url + title)`, which is safe, but that invariant is enforced by a different module
(the announcements ETL, out of this phase's scope) and not re-validated here. A malformed
or unexpectedly-shaped `id` (e.g. containing `../`) would not be caught before being used
in a path join.

**Fix:** Validate `ann_id` matches `^[0-9a-f]{64}$` (or whatever the real id format is)
before building the path, or use `Path(raw_dir, f"ca_{ann_id}.pdf").resolve()` with an
explicit `is_relative_to(raw_dir)` check, mirroring the defense-in-depth already applied to
`MAX_ATTACHMENT_BYTES`.

### IN-03: `_resolve_rights_announcement`'s `CorporateAction | None` return type is now always `None` — dead branch left in the type signature

**File:** `engine/etl/corporate_actions.py:389-455`

**Issue:** The function's own docstring states plainly: "`action` is always `None` and
`queued` is always `True`" — Phase 4's `subscription_price` requirement removed the
auto-write path entirely, but the signature (`tuple[CorporateAction | None, bool]`) and
the caller (`run_for_ticker`'s `if action is not None:` branch at line 521) still carry the
dead branch. This is documented and intentional per the docstring, but it is a bit of
misleading dead code for a future reader who does not read the docstring closely — the type
alone suggests both outcomes are still reachable.

**Fix:** Either simplify the return type to just `bool` (drop the `Optional[CorporateAction]`
that can never be non-None) or add a `# pragma: no cover` / assertion noting the branch is
structurally unreachable, so a future edit that re-enables auto-write is forced to touch
this function's contract deliberately.

---

_Reviewed: 2026-08-17_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
