---
phase: 21-ta-tier-1-market-structure-levels
fixed_at: 2026-10-08T00:00:00Z
review_path: .planning/phases/21-ta-tier-1-market-structure-levels/21-REVIEW.md
iteration: 1
findings_in_scope: 7
fixed: 6
skipped: 1
status: partial
---

# Phase 21: Code Review Fix Report

**Fixed at:** 2026-10-08
**Source review:** .planning/phases/21-ta-tier-1-market-structure-levels/21-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 7
- Fixed: 6
- Skipped: 1

TA suite (`uv run pytest engine/tests -k ta_`) passes after every fix (the "1 snapshot failed" line is the pre-existing deliberate expected-failure snapshot, identical on the unmodified tree). No TA output moved, so no TA_ENGINE_VER bump. ruff and mypy clean on all touched files.

## Fixed Issues

### WR-01: as_of past the loaded trading calendar
**Files modified:** `engine/ta/store.py`
**Commit:** 5b21f9c
**Applied fix:** `_oracle_days` raises ValueError when as_of > loaded calendar end. Caller check: `scripts/daily_engine.py` gates the run on `calendar.is_trading_day`, which already raises CalendarRangeError past the calendar end, so the daily pipeline cannot reach `write_ta_pivots` with as_of beyond it. The store CLI defaults as_of to the latest ohlcv date and its per-ticker broad except reports the error. Requires human verification (logic change); DB-backed tests are skipped locally.

### WR-02: Inconsistent as_of validation exceptions
**Files modified:** `engine/ta/alignment.py`, `engine/tests/test_ta_alignment.py`
**Commit:** a090ed8
**Applied fix:** `timeframe_state` now raises TypeError for a datetime as_of, matching `_validate_as_of`; the test was updated.

### IN-01: Duplicated params constants in indicators.py
**Files modified:** `engine/ta/indicators.py`
**Commit:** 9bd9213
**Applied fix:** `_ATR_PERIOD` etc. now alias `params.*`; stale comment removed (names kept, so the parity test still holds).

### IN-02: assert for runtime check
**Files modified:** `engine/ta/pivots.py`
**Commit:** c84b43f
**Applied fix:** replaced with an explicit ValueError.

### IN-04: type: ignore on tag append
**Files modified:** `engine/ta/levels.py`
**Commit:** 5991cd6
**Applied fix:** annotated the tag tuple as `tuple[tuple[ZoneSource, Sequence[Decimal | None]], ...]`; ignore removed.

### IN-05: Non-deterministic report header
**Files modified:** `scripts/ta_tier1_report.py`
**Commit:** ead4feb
**Applied fix:** the "Generated:" date is now the last fixture bar date instead of `date.today()`. `21-TIER1-MEASUREMENTS.md` was not regenerated or touched; its header line will change on the next regeneration only.

## Skipped Issues

### IN-03: Leading-period rule drops a legitimate first period after a holiday Monday
**File:** `engine/ta/timeframes.py:124`
**Reason:** Fixing it changes which bars are produced, so it moves TA output. It would need a TA_ENGINE_VER bump and snapshot update, and the review calls the current behavior conservative and causal. This is a behavioral decision for the operator, not a safe automated refactor.
**Original issue:** The first group is dropped when its first bar is later than the Mon-Fri first weekday, discarding a complete period after a holiday Monday.

---

_Fixed: 2026-10-08_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
