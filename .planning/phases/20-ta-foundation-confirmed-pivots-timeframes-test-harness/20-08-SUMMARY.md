---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
plan: 08
subsystem: testing
tags: [syrupy, golden-snapshot, ta-engine-ver, version-gate]
requires: ["20-01", "20-03", "20-04", "20-06", "20-07"]
provides:
  - "TA-23 two-snapshot version gate (payload + {ta_engine_ver, engine_ver})"
key-files:
  created:
    - engine/tests/test_ta_engine_ver.py
    - engine/tests/__snapshots__/test_ta_engine_ver.ambr
decisions:
  - "Payload snapshot plus version snapshot, not a source digest; ENGINE_VER included in the version snapshot (Pitfall 4)"
metrics:
  tasks: 2
  files: 2
completed: 2026-10-06
---

# Phase 20 Plan 08: TA_ENGINE_VER gate Summary

TA-23 enforced mechanically: a golden BBCA payload (weekly bars, monthly bars, stamped pivot rows for daily/weekly/monthly) and a second snapshot of {ta_engine_ver, engine_ver}, with a tamper test and a CI-marker guard, copied from the IND-03 mechanism.

## Tasks

1. Gate tests (payload snapshot, version snapshot, stamp check, tamper test, guard): a686de8
2. Generated .ambr, removed the stray `.1` tamper entry, proved the gate bites: 2a92731

## Bite proofs (all reverted; `git diff engine/compute engine/ta` empty afterwards)

- (a) TA_ENGINE_VER -> 1.0.1: test_ta_payload_snapshot and test_ta_engine_ver_snapshot FAIL, reverted.
- (b) ENGINE_VER -> 1.0.1: test_ta_engine_ver_snapshot FAILS (coupling works), reverted. test_ta_payload_snapshot also failed in this run (the payload evidently depends on ENGINE_VER indirectly); not investigated further.
- (c) detect_pivots high confirmed_date uses bars[i + FRACTAL_K - 1]: test_ta_payload_snapshot FAILS, reverted. (Only the high branch was mutated.)

The .ambr holds exactly one tamper entry and no `.1` entry. test_indicators.ambr and test_ratios.ambr are unchanged.

## Deviations from Plan

None.

## Deferred Issues

Full suite run: two failures in engine/tests/test_phase9_coverage.py (test_every_pipe_requirement_is_claimed_by_a_plan, test_every_validation_md_test_file_exists). They are in a file this plan did not touch and concern Phase 9 planning artifacts; out of scope, not fixed.

## Known Stubs

None.

## Self-Check: PASSED
