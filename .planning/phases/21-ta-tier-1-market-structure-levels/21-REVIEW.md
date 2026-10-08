---
phase: 21-ta-tier-1-market-structure-levels
reviewed: 2026-10-08T00:00:00Z
depth: standard
files_reviewed: 14
files_reviewed_list:
  - engine/ta/alignment.py
  - engine/ta/breakouts.py
  - engine/ta/evidence.py
  - engine/ta/indicators.py
  - engine/ta/levels.py
  - engine/ta/params.py
  - engine/ta/pivots.py
  - engine/ta/rules.py
  - engine/ta/store.py
  - engine/ta/structure.py
  - engine/ta/timeframes.py
  - engine/ta/types.py
  - engine/compute/version.py
  - scripts/ta_tier1_report.py
findings:
  critical: 0
  warning: 2
  info: 5
  total: 7
status: issues_found
---

# Phase 21: Code Review Report

**Reviewed:** 2026-10-08
**Depth:** standard
**Files Reviewed:** 14
**Status:** issues_found

## Summary

The Tier 1 TA code is well structured and the as-of discipline is sound. I checked the BRK-01/09/10 logic, the BOS/CHoCH replay, zone clustering, the MTF alignment rules, and the SQL in `store.py`. They match `rules.py`, and the SQL is parameterised with the ticker validated by regex. `db.connect` defaults to `autocommit=True`, so `conn.transaction()` in `write_ta_pivots` commits for real. I found no security issues or crash-level bugs. There are two edge-case warnings and a few maintainability notes.

## Warnings

### WR-01: Silent mis-disclosure of `provisional` when as_of is past the loaded trading calendar

**File:** `engine/ta/store.py:58-61` (consumed at `engine/ta/evidence.py:128`, `engine/ta/alignment.py:44-47`)
**Issue:** `_oracle_days` clamps the oracle at `hi`, the last loaded calendar day. When `as_of > hi`, `timeframe_state` counts `sessions_since_bar_close` against a truncated list. It can report 0 sessions and `provisional=False` for a weekly or monthly bar when sessions have actually passed. The evidence then understates staleness, which is exactly what MTF-01 exists to disclose. It fails quietly.
**Fix:** Fail loudly in the I/O shell, or flag the evidence:
```python
lo, hi = calendar.loaded_range(conn)
if as_of > hi:
    raise ValueError(f"as_of {as_of} is beyond the loaded trading calendar (ends {hi})")
```

### WR-02: Inconsistent validation exceptions for as_of

**File:** `engine/ta/alignment.py:37-38` vs `engine/ta/store.py:53-55`
**Issue:** A datetime `as_of` raises `ValueError` in `timeframe_state` but `TypeError` in `_validate_as_of`. Callers who catch one will miss the other. In `main()` both are caught by the broad `except Exception`, so the CLI is unaffected. The inconsistency matters for library callers and tests that assert on the exception type.
**Fix:** Reuse `_validate_as_of`, or pick one exception type (`TypeError`) for both.

## Info

### IN-01: Hard-coded duplicates of params constants in indicators.py

**File:** `engine/ta/indicators.py:19-23`
**Issue:** The comment says "plan 21-01's params module is same-wave", but `params.py` now exists. `_ATR_PERIOD`, `_VOLUME_MA_PERIOD` and `_SMA_LONG_PERIOD` are duplicated and only guarded by a parity test. The comment is stale.
**Fix:** Import from `engine.ta.params` and drop the comment, or update it to say the duplication is deliberate because these must match `compute_from_bars`.

### IN-02: `assert` used for a runtime data-shape check

**File:** `engine/ta/pivots.py:99`
**Issue:** The column-set check is removed under `python -O`.
**Fix:** `if any(set(r) != set(TA_PIVOT_COLUMNS) for r in rows): raise ValueError(...)`.

### IN-03: Leading-period rule drops a legitimate first period after a holiday Monday

**File:** `engine/ta/timeframes.py:124`
**Issue:** The first group is dropped when its first bar is later than the Mon-Fri first weekday. If a ticker's history begins in a week whose Monday was an exchange holiday, a complete period is discarded. This is conservative, so output stays causal, but it is slightly lossy. Using the oracle's first trading day of the period would be more accurate.
**Fix:** Compare against the first trading day of the period from `trading_days` when available.

### IN-04: `type: ignore` on tag append

**File:** `engine/ta/levels.py:121`
**Issue:** The tag tuple is untyped, so the ignore masks a real type. Annotate the tuple as `tuple[ZoneSource, Sequence[Decimal | None]]` and drop the ignore.

### IN-05: Report output is not deterministic and per-date alignment recompute is quadratic

**File:** `scripts/ta_tier1_report.py:166, 144`
**Issue:** `dt.date.today()` in the header makes the committed measurement file differ on every run. Re-filtering `bars` and recomputing full evidence per sampled date is slow, but performance is out of scope. Consider an optional `--generated` argument, or take the date from the last fixture bar.

---

_Reviewed: 2026-10-08_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
