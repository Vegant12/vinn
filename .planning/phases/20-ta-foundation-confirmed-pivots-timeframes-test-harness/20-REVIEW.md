---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
reviewed: 2026-10-06T00:00:00Z
depth: standard
files_reviewed: 12
files_reviewed_list:
  - engine/ta/pivots.py
  - engine/ta/store.py
  - engine/ta/timeframes.py
  - engine/ta/types.py
  - engine/tests/walk_forward.py
  - engine/tests/test_ta_engine_ver.py
  - engine/tests/test_ta_store.py
  - engine/tests/ta_fixtures.py
  - scripts/capture_ta_fixtures.py
  - infra/schema.sql
  - .github/workflows/ci.yml
  - engine/compute/version.py
findings:
  critical: 0
  warning: 2
  info: 4
  total: 6
status: issues_found
---

# Phase 20: Code Review Report

**Reviewed:** 2026-10-06
**Depth:** standard
**Files Reviewed:** 12 (test_ta_pivots, test_ta_timeframes, test_ta_timeframes_ca_replay, test_ta_walk_forward, __init__.py, conftest.py were in scope but only skimmed via diff; not read in full)
**Status:** issues_found

## Summary

Core logic (confirmed-date pivots, closed-period weekly/monthly aggregation, per-ticker replace-in-transaction write path, walk-forward harness) is sound. SQL is fully parameterised, tickers are regex-validated, and no look-ahead leak was found. Findings are edge cases around the A1 closed-period assumption and defensive coding.

## Warnings

### WR-01: A1 close rule can emit a "closed" weekly/monthly bar from partially ingested data

**File:** `engine/ta/timeframes.py:52-60,127-131`
**Issue:** A period is treated as closed when `period_close_date <= as_of`, independent of whether the daily bars for the final days are present. If `as_of` is passed explicitly (CLI `--as-of`, or any caller) as a Friday/month-end while ohlcv for that ticker is not yet loaded for that day (ETL lag, or a ticker whose latest bar is earlier), the weekly/monthly bar is built from an incomplete period and persisted as final. The pivot rows are then stamped `confirmed_date` on that basis and are only corrected on the next full replace. The CLI default (latest ohlcv date) avoids this, the explicit `--as-of` path does not.
**Fix:** In `compute_ta_pivots`/`to_timeframe`, require that the last bar of a period is not earlier than the last trading day of that period per the oracle when the oracle covers it, or cap `as_of` at `latest_ohlcv_date(conn, ticker)` in `compute_ta_pivots`:
```python
latest = latest_ohlcv_date(conn, ticker)
if latest is not None:
    as_of = min(as_of, latest)
```

### WR-02: Leading-period drop discards a valid first period when its first weekday is a holiday

**File:** `engine/ta/timeframes.py:124`
**Issue:** `groups[0][1][0].ts > period_first_weekday(...)` is true when the window genuinely starts at the beginning of the period but the first Mon-Fri weekday was a holiday (e.g. 1 Jan, a Monday holiday). That full period is dropped, shifting every downstream pivot's index and possibly its `confirmed_date`, and it differs between a full-history run and a truncated run only if the truncation point changes the first bar (the harness truncates only on the right, so it does not catch this).
**Fix:** When `trading_days` is available, compare against the first oracle trading day of the period rather than the first weekday; fall back to the weekday rule only without an oracle.

## Info

### IN-01: `assert` used for runtime invariant

**File:** `engine/ta/pivots.py:93`
**Issue:** Column-set check is stripped under `python -O`. Use an explicit `raise ValueError`.

### IN-02: `main` swallows all exceptions to a single print line

**File:** `engine/ta/store.py:184-186`
**Issue:** Broad `except Exception` prints only `str(exc)`, losing the traceback for unexpected failures (documented/intentional per noqa). Consider `traceback.print_exc()` to stderr, and print errors to stderr rather than stdout.

### IN-03: Holiday-shortened weeks confirm pivots a day late

**File:** `engine/ta/timeframes.py:52-60`
**Issue:** With a Friday holiday, `closed_on` is Friday although the last trade was Thursday, so the pivot is not visible to as-of Thursday consumers. This is conservative (no leakage) and is the documented A1 assumption, noted only so the 20-09 decision stays visible.

### IN-04: Fixture capture duplicates cap check

**File:** `scripts/capture_ta_fixtures.py:207-209,128-131`
**Issue:** The size cap is checked in `capture` and again in `write_capped`; the first loop is redundant except that it prevents partial writes across tickers, which is a reasonable intent. Add a comment saying so, or drop one check.

---

_Reviewed: 2026-10-06_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
