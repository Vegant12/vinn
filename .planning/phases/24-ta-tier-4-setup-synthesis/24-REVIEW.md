---
phase: 24-ta-tier-4-setup-synthesis
reviewed: 2026-10-12T00:00:00Z
depth: standard
files_reviewed: 15
files_reviewed_list:
  - engine/compute/version.py
  - engine/ta/setups.py
  - engine/ta/synth_evidence.py
  - engine/ta/synth_rules.py
  - engine/ta/synth_zones.py
  - engine/ta/synthesis.py
  - engine/ta/types.py
  - engine/tests/test_ta_setups.py
  - engine/tests/test_ta_synth_policy_parity.py
  - engine/tests/test_ta_synth_zones.py
  - engine/tests/test_ta_synthesis.py
  - engine/tests/test_ta_tier4_report.py
  - engine/tests/test_ta_types.py
  - policy/ta-setups.md
  - scripts/ta_tier4_report.py
findings:
  critical: 0
  warning: 0
  info: 2
  total: 2
status: issues_found
---

# Phase 24: Code Review Report (re-review of gap closure 24-11..24-13)

**Reviewed:** 2026-10-12
**Depth:** standard
**Files Reviewed:** 15
**Status:** issues_found (info only)

## Summary

Prior WR-01, WR-02 and WR-03 are fixed correctly and completely. The related tests pass.

- **WR-01 (measured_move):** `target_zones` now compares the projection zone with the close. An up side needs `price_low > close` and a down side needs `price_high < close`, which is the same strict, wholly-beyond rule `nearest_above` and `nearest_below` use. A zone that contains the close gives `projection_not_beyond_price`. A zone equal to the available next_level zone, compared by `refs`, gives `projection_zone_is_next_level`. `_close` cannot raise here because `synthesize` has already rejected a missing close. The down-side case works.
- **WR-02 (bar_dates mismatch):** `synthesize` returns an unavailable set with reason `bar_dates_mismatch`. `SynthesisSet.__post_init__` now requires every scenario reason to equal the set reason and accepts only `SYNTHESIS_UNAVAILABLE_REASONS`. The bare asserts in `activations` and `live_patterns` are replaced by explicit code. `bar_dates_match` returns False for empty `bar_dates`, so that case does not raise either.
- **WR-03 (zone_distance_ratio_reason):** `distance_ratio` and `distance_ratio_reason` take the same branches in the same order (no_invalidation, zero distance, then no available target). The `Setup._check_ratio_reason` invariant is consistent with the producer. It enforces exactly one of ratio and reason, and rejects a ratio with a zero invalidation distance. It also requires `no_invalidation` if and only if the invalidation zone is unavailable, and it ties the reason to the first target zone's reason. `target_zones` always has at least one entry, so `target_zones[0]` is safe. The `zone_distance_ratio:*` counter is added to the report script without disturbing the ratio itself.
- **Policy parity:** SYN-01, ZON-07 and ZON-09 in `synth_rules.py` match `policy/ta-setups.md`, and the parity test passes. The version string, D-24-18 and the sensitivity notes are consistent with TA_ENGINE_VER 1.6.0.

No bugs, regressions or security issues found in the changed code.

## Info

### IN-01: dt.date.min fallback in the live_patterns sort key

**File:** `engine/ta/synth_evidence.py:112`
**Issue:** `p.confirmed_on or dt.date.min` replaces the assert. It is unreachable, because the list is already filtered on `confirmed_on`. If the filter ever changed, a pattern with no confirmation date would sort last without any error. That is a silent failure, not a loud one.
**Fix:** Optional. Make the filter and the key share one narrowed value, for example by building `(on, p)` pairs in the comprehension, so no fallback is needed.

### IN-02: ZON-09 rule text is hard to parse

**File:** `engine/ta/synth_rules.py:27` and `policy/ta-setups.md` (ZON-09)
**Issue:** The phrase "gives the first of no_invalidation ..., close_inside_invalidation_zone ..., and the reason of the first target zone ..." has a nested "which is the case for ..." clause in the middle. It matches the code, but a reader can mistake the range_bound and pullback remark for a separate condition. The text must stay byte-identical in both files, so any rewording needs a re-approval.
**Fix:** If the rule is reopened, split it into an ordered list of three conditions. This is not worth a re-sign-off on its own.

---

_Reviewed: 2026-10-12_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_

## Resolution of the prior review (24-14, kept from the first 24-REVIEW.md; full original in git at 7b2f6d1)


- WR-01 -> fixed in 24-12 (ZON-07 guard: projection_not_beyond_price, projection_zone_is_next_level).
- WR-02 -> fixed in 24-11 (bar_dates_mismatch unavailable synthesis; explicit close guard; no-assert scan).
- WR-03 -> fixed in 24-12 (zone_distance_ratio_reason, close_inside_invalidation_zone, Known limitations).

Shipped at TA_ENGINE_VER 1.6.0; operator sign-off 24-14 (2026-10-12, option approve-all). Info items remain open.
