---
phase: 20-ta-foundation-confirmed-pivots-timeframes-test-harness
plan: 02
subsystem: testing
tags: [fixtures, ta, capture-script, holiday-weeks]
requires: []
provides:
  - scripts/capture_ta_fixtures.py (deep 5y fixture export + A2 holiday-week report)
affects: [20-03, 20-09]
tech-stack:
  added: []
  patterns: [all-or-nothing fixture write, bound-parameter read-only SQL]
key-files:
  created:
    - scripts/capture_ta_fixtures.py
    - engine/tests/test_capture_ta_fixtures.py
  modified: []
key-decisions:
  - "All payloads are rendered and size-checked before any file is written, so a NULL adj_factor leaves no partial fixture set"
requirements-completed: [TA-24, TA-06]
duration: 12min
completed: 2026-10-06
---

# Phase 20 Plan 02: TA Fixture Capture Script Summary

A read-only script that exports about 5 years of raw OHLCV, the stored adj_factor and the trading_days oracle for BBCA/BBRI/CBDK. It also reports internal-gap holiday weeks, naming the 2024-W52 and 2025-W22 candidates. It has not been run against the live DB; that is plan 09's credentialed step.

## Tasks

1. Pure helpers (iso_label, resolve_window, internal_gap_weeks, candidate_report, build_payload, render, write_capped) with hermetic tests.
2. DB read path (fetch_rows, latest_by_ticker, capture) and CLI (`--dsn`, `--tickers`, `--out-dir`, `--report-only`) with fake-connection tests.

Both tasks were written together and committed as one commit: af90fce. 14 tests pass and ruff is clean. No `engine/tests/fixtures/ta/` files exist.

## Deviations from Plan

- Tasks 1 and 2 landed in a single commit rather than one commit per task, because the script was written whole. No functional impact.
- The test for internal_gap_weeks initially expected the wrong output order. The spec orders by first day, so the test was corrected, not the code.

## Known Stubs

None.

## Self-Check: PASSED

Both files exist and commit af90fce is present.
