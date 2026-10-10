---
phase: 23-ta-tier-3-confirmation-signals
plan: 12
subsystem: ta-confirmation
tags: [conflicts, gap-closure, CFL-04, CFL-05]
requires: [23-11]
provides:
  - CFL-04 developing-only with Tier 3 floor WEAK_VOLUME_CONFLICT_RATIO_MAX = 1.0
  - CFL-05 live window FAILED_MOVE_LIVE_BARS (10/4/3) plus close-back-beyond check
  - TA_ENGINE_VER 1.4.1
key-files:
  modified:
    - engine/ta/conflicts.py
    - engine/ta/confirm_params.py
    - engine/ta/confirm_rules.py
    - policy/ta-confirmation.md
    - engine/compute/version.py
    - engine/tests/__snapshots__/test_ta_engine_ver.ambr
    - engine/tests/test_ta_conflicts.py
    - engine/tests/test_ta_confirmation_policy_parity.py
    - engine/tests/test_ta_tier3_report.py
decisions:
  - "D-23-19 (ASSUMED): weak-volume conflict lives only while Tier 1 status is developing"
  - "D-23-20 (ASSUMED): Tier 3 floor WEAK_VOLUME_CONFLICT_RATIO_MAX = 1.0, strict below; BREAKOUT_VOL_RATIO_MIN stays 1.5"
  - "D-23-21 (ASSUMED): failed-move conflict lives 10/4/3 bars and ends when close is back beyond the edge"
metrics:
  completed: 2026-10-10
  tasks: 2
---

# Phase 23 Plan 12: Live conflicts (CFL-04 / CFL-05) Summary

Conflict carry-over via CONFLICT_RECENT_BARS and the borrowed Tier 1 weak-volume threshold are gone. CFL-04 lists only developing Tier 1 breakouts whose trigger vol_ratio is below Tier 3's own floor (1.0); CFL-05 lists a failed move only inside FAILED_MOVE_LIVE_BARS while the close is still at or inside the failed edge. Shipped as TA_ENGINE_VER 1.4.1; Tier 1/2 untouched.

## Commits

- 55bfdbe test(23-12): failing tests (RED)
- 0124a33 feat(23-12): live CFL-04/CFL-05, floor, 1.4.1 (GREEN)

## Before (1.3.0, commit 1371770) / after (1.4.1)

| 1.3.0 flag | Before | After | Flagged after |
|------------|--------|-------|---------------|
| any conflict BBCA daily | 84% | 44% | no |
| any conflict BBCA weekly | 68% | 28% | no |
| any conflict BBCA monthly | 62% | 20% | no |
| any conflict BBRI daily | 90% | 52% | no |
| any conflict BBRI monthly | 68% | 52% | no |
| any conflict CBDK daily | 88% | 52% | no |
| breakout/breakdown vs weak volume (11 rows, 32-58%) | 32-58% | max 24% (BBRI monthly breakdown); BBRI daily 8% / 12%, CBDK daily 4% / 12%, BBCA daily 2% / 2% | no |
| bearish_structure_vs_failed_breakdown BBCA daily | 42% | 22% | no |

New flags not in the 1.3.0 list: none. Total IMPLAUSIBLE count: 16 (after 23-11) -> 0 ("Flags: none").

xfail marker removed: `test_committed_fixtures_have_no_unreviewed_flags` is now a normal passing test (the fixtures produce no unaccepted flag).

## Remaining flags for 23-14

None. The thresholds were not tuned after measurement. The three decisions D-23-19..21 and four parameter rows (FAILED_MOVE_LIVE_BARS_DAILY/WEEKLY/MONTHLY, WEAK_VOLUME_CONFLICT_RATIO_MAX) are ASSUMED and need operator re-sign-off in 23-14.

## Verification

- Tier 1/2 payload dump byte-identical before/after (cmp).
- Quick suite (conflicts, confirmation, parity, vocab, walk-forward, volume, engine-ver, evidence, tier3 report) green; mypy engine/ta clean; ruff clean on changed files (pre-existing errors in unrelated files untouched).
- No CONFLICT_RECENT_BARS left in engine/ta or the policy parameter table; params.py, volume.py, breakouts.py untouched; BREAKOUT_VOL_RATIO_MIN still 1.5 (invariant test).
- Snapshot regenerated, `test_ta_change_without_version_bump_is_caught.1` entry deleted per procedure.
- Parity: 47 parameters, D-23-01..21, CFL 8 / 31 rules.

## Deviations from Plan

- Minor: the mandated long docstrings carry `# noqa: E501`, and a `# noqa: SIM300` on the frozen-value assertion, to keep ruff clean. No functional deviations.

## Self-Check: PASSED

Commits 55bfdbe and 0124a33 exist; all listed files modified.
