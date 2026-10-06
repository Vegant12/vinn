---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
verified: 2026-10-06T00:00:00Z
status: passed
score: 4/4 must-haves verified
overrides_applied: 0
---

# Phase 20 Verification Report

**Phase Goal:** Settle and prove pivot confirmation semantics, higher-timeframe derivation, and versioning plus walk-forward test discipline.
**Status:** passed. **Re-verification:** No.

## Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Pivots carry formation_date and confirmed_date; consumers key off confirmed_date | VERIFIED | `engine/ta/pivots.py`, `ta_pivots` DDL in `infra/schema.sql`; `pivots_as_of` in `engine/ta/store.py` filters `confirmed_date <= as_of` only |
| 2 | Walk-forward harness passes; leaky mutants fail it | VERIFIED | `engine/tests/walk_forward.py`, `test_ta_walk_forward.py`; `pytest -k "ta_ or walk"` run passed (skips are integration-gated). One "snapshot failed" line in the summary is the intentional gate-bite test, not a failure |
| 3 | Weekly/monthly from daily adjusted OHLCV, partial bars excluded, holiday-week correct | VERIFIED | `engine/ta/timeframes.py`, `test_ta_timeframes.py` oracle goldens; ca-replay CI step covers weekly/monthly |
| 4 | TA_ENGINE_VER stamps output; test fails on calc change without bump | VERIFIED | `engine/compute/version.py`, `test_ta_engine_ver.py` two-snapshot gate (snapshots committed) |

## Requirements Coverage

| Req | Status | Evidence |
|-----|--------|----------|
| TA-01 | SATISFIED | Truth 1 |
| TA-06 | SATISFIED | Truth 3 (the earlier premature mark by 20-02 is now backed by 20-03/05 code) |
| TA-23 | SATISFIED | Truth 4 |
| TA-24 | SATISFIED | Truth 2 |

No orphaned requirements. REQUIREMENTS.md checkboxes are already `[x]`, but the traceability table (line 175) still says "Pending". The orchestrator should update it.

## Review Findings (advisory, not blocking)

- **WR-01:** An explicit `--as-of` later than the latest loaded ohlcv can emit a "closed" bar from incomplete data. The CLI default is safe. Recommend capping `as_of` at the latest ohlcv date. It does not leak future information, so it does not affect the criteria.
- **WR-02:** The leading-period drop uses the first weekday rather than the first trading day, so a first period starting on a holiday is discarded. This is conservative and not covered by the right-truncating harness. Recommend a follow-up fix before Phase 21 relies on early-history pivots.

## Anti-patterns

Only the info-level items IN-01 to IN-04 from the review. No blockers.

## Human Verification

None outstanding. The 20-09 operator checkpoints are already done: A1 was approved, live fixtures captured, and `ta_pivots` applied on Neon.

## Gaps

None. WR-01 and WR-02 are recommended hardening.

_Verifier: Claude (gsd-verifier)_
