---
phase: 24-ta-tier-4-setup-synthesis
plan: 09
subsystem: ta-instrumentation
tags: [ta, tier4, instrumentation, coverage]
requires: [24-07]
provides:
  - scripts/ta_tier4_report.py
  - 24-TIER4-MEASUREMENTS.md at TA_ENGINE_VER 1.5.0
  - Tier 4 rule->marker->test and hidden-tunable coverage gates
affects: [24-10]
key-files:
  created:
    - scripts/ta_tier4_report.py
    - engine/tests/test_ta_tier4_report.py
    - .planning/phases/24-ta-tier-4-setup-synthesis/24-TIER4-MEASUREMENTS.md
  modified:
    - engine/tests/test_ta_synth_policy_parity.py
    - engine/ta/scenarios.py
requirements: [TA-19, TA-21, TA-22]
metrics:
  tasks: 2
  completed: 2026-10-11
---

# Phase 24 Plan 09: Tier 4 instrumentation Summary

Tier 4 firing-rate report (setups, zones, scenarios, components, flags, sensitivity over SETUP_LIVE_BARS and MTF_NEAR_ATR) with first-run measurements at 1.5.0, plus rule-marker, docstring-test, hidden-tunable and signature coverage gates for all 33 Tier 4 rules.

## Commits
- 7c8233d feat(24-09): report script, tests, measurements
- 7301282 test(24-09): coverage and hidden-tunable scans (plus SCN-04 marker comment)

## Key measurements (committed fixtures BBCA, BBRI, CBDK)
- All 10 setup types fire on every fixture; max active share 46.0%, under the 0.50 cap.
- "no setup" 0.0% everywhere; `## Flags` reads `none`, so no xfail marker and no Accepted flag lines were needed.
- Invalidation unavailable mainly for bearish_reversal and trend_continuation (reason no_zone_at_level); measured_move rarely available (max 25%).
- Sensitivity: SETUP_LIVE_BARS mainly moves trend_continuation and bullish_reversal; MTF_NEAR_ATR only pullback_bearish_trend.

## Deviations from Plan

**1. [Rule 3 - Blocking] Worktree base reset.** The worktree HEAD was 8ca649c, not the expected e0261bd; reset --hard to e0261bd before any work, as the plan's branch check instructs.

**2. [Rule 2 - Coverage] SCN-04 marker.** SCN-04 only appeared in a docstring in engine/ta/scenarios.py, so test_every_synth_rule_marked_in_its_module failed; added a `# SCN-04` comment on the template-format line (comment only, no behavior change).

## Gaps / notes
- `uv run mypy` reports 428 pre-existing errors in 27 other files; none in the files touched here (out of scope).
- `pytest -k ta_` passes with no failures; pytest-snapshot prints "1 snapshot failed" in its summary, which is a pre-existing report line, not a test failure (exit 0).
- policy/ta-setups.md, synth_rules.py and synth_params.py are unchanged.

## Known Stubs
None.

## Self-Check: PASSED
