---
phase: 23-ta-tier-3-confirmation-signals
reviewed: 2026-10-10T00:00:00Z
depth: standard
files_reviewed: 14
files_reviewed_list:
  - engine/compute/version.py
  - engine/ta/confirm_params.py
  - engine/ta/confirm_rules.py
  - engine/ta/confirmation.py
  - engine/ta/conflicts.py
  - engine/ta/divergence.py
  - engine/ta/evidence.py
  - engine/ta/failures.py
  - engine/ta/momentum.py
  - engine/ta/patterns.py
  - engine/ta/types.py
  - engine/ta/volume.py
  - policy/ta-confirmation.md
  - scripts/ta_tier3_report.py
findings:
  critical: 0
  warning: 2
  info: 4
  total: 6
status: issues_found
---

# Phase 23: Code Review Report

**Reviewed:** 2026-10-10
**Depth:** standard
**Files Reviewed:** 14
**Status:** issues_found

## Summary

Tier 3 code is well structured: pure functions, call-time parameter reads, causal replay, closed vocabularies, and consistency checks in dataclass `__post_init__`. No security issues. One code/policy mismatch (VOL-06) and one unenforced policy invariant (CFL-04) were found, plus minor quality items.

## Warnings

### WR-01: VOL-06 `contracting` implementation contradicts the approved rule

**File:** `engine/ta/volume.py:240`
**Issue:** Rule VOL-06 and D-23-08 (approved 2026-10-10) say a window is contracting when the whole-window mean is at most `CONTRACTION_VOL_RATIO_MAX` and the second-half mean is at most the first-half mean. The code tests `second <= cp.CONTRACTION_VOL_RATIO_MAX` instead of `mean <= ...`. These differ whenever the first half is heavy (e.g. halves 1.6/0.7 give mean 1.15, not contracting by policy, but the code returns True), so output diverges from the signed-off rule and from the firing-rate measurements' intent. `mean` is computed but never used in the decision.
**Fix:**
```python
if mean is not None and first is not None and second is not None:
    contracting = mean <= cp.CONTRACTION_VOL_RATIO_MAX and second <= first  # VOL-06
```
If the second-half form is actually intended, change the policy text, rule, and D-23-08 instead, then bump TA_ENGINE_VER (either way this changes output).

### WR-02: CFL-04 invariant "never above BREAKOUT_VOL_RATIO_MIN" is not enforced

**File:** `engine/ta/conflicts.py:104`, `engine/ta/confirm_params.py:69`
**Issue:** The CFL-04 rule states `WEAK_VOLUME_CONFLICT_RATIO_MAX` is never above `params.BREAKOUT_VOL_RATIO_MIN`, but nothing checks it. The report's sensitivity grid even patches it to 1.5 (the old threshold), which would produce a weak-volume conflict on a breakout that VOL-01 grades "adequate", contradicting the documented ladder. Only a parity test (if any) guards it.
**Fix:** Add a module-level assertion or test, e.g. in `confirm_params.py` or the parity test: `assert WEAK_VOLUME_CONFLICT_RATIO_MAX <= params.BREAKOUT_VOL_RATIO_MIN`. For the grid, label the 1.5 row as an out-of-contract historical comparison (it already is in a comment) or skip rows violating the invariant.

## Info

### IN-01: Unused computation / shadowed loop variable in report

**File:** `scripts/ta_tier3_report.py:478-486`
**Issue:** Inside `for d in sample_dates(...)`, the generator `any(d.live for d in cs.divergences)` reuses `d` for a divergence. Scoped to the generator so it is correct, but easy to misread.
**Fix:** Rename to `dv`.

### IN-02: Duplicate empty-state literals

**File:** `engine/ta/confirmation.py:41-42`, `engine/ta/momentum.py:101`, `engine/ta/volume.py:292`
**Issue:** The empty `MomentumState(None, None, None, None, 0, 0, None, None)` and `VolumeSet(None, None, (), (), None, (), ())` are repeated in three places; adding a field requires editing all.
**Fix:** Define `EMPTY_MOMENTUM` / `EMPTY_VOLUME` constants in `engine/ta/types.py`.

### IN-03: Unbounded KeyError on `index_of[fact.detected_on]`

**File:** `engine/ta/divergence.py:135`
**Issue:** `_resolve` assumes `settled_on` is always a bar `closed_on` date for the timeframe. If a swing's `settled_on` ever falls on a non-bar date (e.g. a weekly/monthly mismatch), this raises a bare KeyError that aborts all of evidence computation. Other modules raise descriptive ValueErrors in the same situation.
**Fix:** Raise `ValueError(f"divergence: detected_on {fact.detected_on} not in tf_bars")` or skip the fact.

### IN-04: Magic numbers in report script

**File:** `scripts/ta_tier3_report.py:51-59, 67`
**Issue:** `WINDOW`, step constants and the sentinel `1300` ("live forever") are bare literals; `1300` only means something relative to daily history length.
**Fix:** Name the sentinel (`LIVE_FOREVER_BARS`) and derive it from the fixture length.

---

_Reviewed: 2026-10-10_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
