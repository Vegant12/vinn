---
phase: 23-ta-tier-3-confirmation-signals
plan: 08
subsystem: ta
tags: [ta, tier3, confirmation, version-bump, walk-forward]
requires: ["23-07"]
provides:
  - TimeframeEvidence.confirmation populated per timeframe by compute_ta_evidence
  - TA_ENGINE_VER 1.3.0
affects: [23-09, 23-10]
key-files:
  modified:
    - engine/ta/types.py
    - engine/ta/evidence.py
    - engine/compute/version.py
    - engine/tests/test_ta_engine_ver.py
    - engine/tests/__snapshots__/test_ta_engine_ver.ambr
    - engine/tests/test_ta_types.py
    - engine/tests/test_ta_evidence.py
    - engine/tests/test_ta_pattern_report.py
  created:
    - engine/tests/test_ta_confirmation_walk_forward.py
decisions:
  - "pattern_analysis runs once per timeframe; its pattern_set and ctx feed both patterns and confirmation (detect_patterns call count == 3, tested)"
metrics:
  tasks: 2
  completed: 2026-10-09
---

# Phase 23 Plan 08: Tier 3 in evidence, TA_ENGINE_VER 1.3.0 Summary

Tier 3 confirmation (momentum, volume, divergences, failures, conflicts) is now part of
compute_ta_evidence for daily, weekly and monthly under TA_ENGINE_VER 1.3.0, with both
snapshots regenerated in the same commit and proven future-invariant.

## Commits
- 0fb514d feat(23-08): evidence wiring, TimeframeEvidence.confirmation, version bump 1.2.1 -> 1.3.0, snapshots
- aee47ed test(23-08): whole-set walk-forward, capped lists, assembler leak mutant, non-vacuity

## Snapshot review
`git diff -U0 HEAD~1 -- test_ta_engine_ver.ambr | grep '^-[^-]' | grep -vc 1.2.1` = 0: every removed
line contains 1.2.1 (version strings). The stale `test_ta_change_without_version_bump_is_caught.1`
entry created by --snapshot-update was deleted (one entry remains). Tier 1/2 content unchanged.

## Pre-existing snapshot failures (before this plan, at base b31bdb7)
"2 snapshots failed. 18 passed" is the baseline and is unchanged after the plan. They are the two
intentional tamper tests, whose syrupy summary reports a failed comparison while the Python test
passes: `test_ta_engine_ver.py::test_ta_change_without_version_bump_is_caught` and the IND-03
counterpart `test_indicators.py::test_formula_change_without_version_bump_is_caught` (the second was
isolated to test_indicators.py, which has exactly 1 failed snapshot; test name inferred from the
documented IND-03 pairing). Neither was regenerated or altered.

## Tests added
- test_ta_types: confirmation defaults to None (11/12-arg constructions), 13th arg accepted
- test_ta_evidence: confirmation per timeframe, bounded lists, detect_patterns called 3 times
- test_ta_confirmation_walk_forward (5 test functions, 18 cases, ~15 s): future invariance
  (spike/crash; replay step 5, deep step 25), DIV-07 and FAIL-04 capped-list walk-forward,
  assembler leak mutant (rejected; positive control passes), non-vacuity (divergences, failures,
  conflicts all non-empty on real tickers)
- test_ta_pattern_report now follows the TA_ENGINE_VER constant

## Deviations
None to behaviour. Minor: `# noqa: E501` on the one-line confirmation_evidence call so the plan's
grep pattern matches; ruff import-order fixed. Pre-existing ruff E501 in version.py (1.1.1 comment)
and other test files left alone (out of scope). Final full suite: only the 2 baseline snapshot
failures. mypy clean on touched source files.

## Self-Check: PASSED
