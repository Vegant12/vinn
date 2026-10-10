---
phase: 23-ta-tier-3-confirmation-signals
plan: 10
subsystem: ta-confirmation
tags: [operator-gate, policy, validation, regression-test]
requires: [23-09]
provides:
  - partial operator sign-off recorded in policy/ta-confirmation.md
  - zero-unreviewed-flags regression test (strict xfail until gap closure)
affects: [policy/ta-confirmation.md, 23-VALIDATION.md, engine/tests/test_ta_tier3_report.py]
key-files:
  modified:
    - policy/ta-confirmation.md
    - engine/tests/test_ta_tier3_report.py
    - .planning/phases/23-ta-tier-3-confirmation-signals/23-VALIDATION.md
decisions:
  - "Operator chose veto-rule: persistence/definition rules behind the flags are to change via gap closure; no flags accepted"
metrics:
  completed: 2026-10-10
  tasks: "1 checkpoint resolved, 1 done (veto-rule branch), 1 deferred"
---

# Phase 23 Plan 10: Operator gate (veto-rule) Summary

Operator vetoed the divergence persistence, conflict carry-over and weak-volume rules behind the Tier 3 flags; the sign-off is recorded as partial, the unreviewed-flags regression test is in place (strict xfail), and the phase stays open for `/gsd-plan-phase 23 --gaps`.

Status: plan checkpoint RESOLVED; phase 23 NOT complete.

## Task 1: Operator decision (checkpoint:decision)

Operator answer, verbatim: the operator selected the option "veto-rule (Recommended)" for the question "How do you want to resolve the Phase 23 operator checkpoint (plan 23-10, task 1)?". The option text they chose read: "Change the persistence/definition rules behind the flags (e.g. confirmed divergences listed forever, CONFLICT_RECENT_BARS carry-over, weak-volume threshold). Routes to /gsd-plan-phase 23 --gaps; the phase stays open."

No finer-grained "ID -> wanted behaviour" lines were given; none are invented. Vetoed areas:
- Vetoed: divergence persistence (confirmed divergences remain listed/active indefinitely; DIV-06, DIV-07, D-23-02, D-23-17)
- Vetoed: conflict carry-over via CONFLICT_RECENT_BARS (CFL-04, CFL-05, D-23-12)
- Vetoed: weak-volume conflict threshold (CFL-04, BREAKOUT_VOL_RATIO_MIN via D-23-04)

Flags accepted by name: none. The 24 IMPLAUSIBLE flags in 23-TIER3-MEASUREMENTS.md ## Flags are NOT accepted.

## Task 2: Sign-off recorded (veto-rule branch) - commit 8c44197

- No engine code or rule text changed, no TA_ENGINE_VER bump (`git diff --stat -- engine/ta/ engine/compute/` empty).
- policy/ta-confirmation.md: 19 parameter rows APPROVED (FIXED rows unchanged); 20 left ASSUMED. Decisions APPROVED 2026-10-10: D-23-05..09, D-23-13..16. Left ASSUMED (conservative; touched or possibly touched by a veto): all DIV_* params, MAX_DIVERGENCES_REPORTED, CONFLICT_RECENT_BARS_*, MOMENTUM_SLOPE_BARS_*, EXTENSION_SMA200_PCT (inputs to the any-conflict flags), and D-23-01, 02, 03, 04, 10, 11, 12, 17. `## Operator sign-off` appended.
- engine/tests/test_ta_tier3_report.py: added `unreviewed_flags`, `test_unreviewed_flags_bite_on_every_conflict_fake` (passes), and `test_committed_fixtures_have_no_unreviewed_flags` marked `xfail(strict=True, reason="pending 23 gap closure")` because the committed fixtures produce the unaccepted flags of the vetoed rules. It will XPASS-fail (strict) as soon as gap closure clears the flags, forcing removal of the marker.
- 23-VALIDATION.md: status partial, `nyquist_compliant: false`, manual-only row ticked as partial, verification map statuses filled, Approval: partial 2026-10-10.
- Verification: `uv run pytest engine/tests/test_ta_confirmation_policy_parity.py engine/tests/test_ta_tier3_report.py engine/tests/test_ta_engine_ver.py -q` passes (1 xfail expected); ruff clean on the test file.

## Task 3: Live ta_pivots re-stamp - DEFERRED

Deferred by the operator's routing to gap closure (the version will change again if rules change). Neon was not touched. Live ta_pivots still carry TA_ENGINE_VER 1.2.1; no pivot row counts recorded. Re-stamp (`python -m engine.ta.store`, then `python -m engine.ta.evidence --tickers BBCA`) to be done after gap closure.

## Gaps for closure

`/gsd-plan-phase 23 --gaps` is required. Evidence from 23-TIER3-MEASUREMENTS.md ## Flags:

1. Divergence persistence: divergences active on up to 100% of sampled dates (BBCA daily rsi and macd 100%, BBRI daily macd 100%, BBRI weekly macd 100%, CBDK daily rsi 84%, BBRI daily rsi 56%) against DIVERGENCE_ACTIVE_SHARE_MAX 0.40. Also drives bearish_structure_vs_bullish_rsi_divergence at 42% (BBCA daily).
2. Conflict carry-over: any-conflict active 84-90% of sampled dates on daily (BBCA 84%, CBDK 88%, BBRI 90%) and 62-68% on weekly/monthly, against ANY_CONFLICT_ACTIVE_SHARE_MAX 0.60; bearish_structure_vs_failed_breakdown 42% (BBCA daily).
3. Weak-volume threshold: breakout/breakdown-vs-weak-volume conflicts active 32-58% of sampled dates (BBCA daily 32%, BBRI daily 32% and 52%, CBDK daily 58%, weekly/monthly 32-42%) against CONFLICT_ACTIVE_SHARE_MAX 0.30.
4. Deferred Task 3 (live re-stamp) after any resulting TA_ENGINE_VER bump.

After closure: remove the xfail marker, re-review/accept flags, set `nyquist_compliant: true`.

## Deviations from Plan

- Rule 3: worktree base was not 83bf81a at start; hard-reset to it per the worktree check. No other deviations.
- `git diff --stat` of STATE.md / ROADMAP.md: none (not updated per instruction).

## Self-Check: PASSED

Commit 8c44197 exists; modified files present; engine/ta and engine/compute unchanged.
