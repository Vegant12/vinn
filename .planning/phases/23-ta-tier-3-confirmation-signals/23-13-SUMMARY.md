---
phase: 23-ta-tier-3-confirmation-signals
plan: 13
subsystem: ta-confirmation
tags: [measurements, gap-closure, sensitivity]
requires: [23-12]
provides:
  - Report with reported-vs-live divergence shares
  - Sensitivity grid over DIV_CONFIRMED_LIVE_BARS_DAILY, FAILED_MOVE_LIVE_BARS_DAILY, WEAK_VOLUME_CONFLICT_RATIO_MAX
  - 23-TIER3-MEASUREMENTS.md regenerated at TA_ENGINE_VER 1.4.1 with before/after notes for all 24 baseline flags
key-files:
  modified:
    - scripts/ta_tier3_report.py
    - engine/tests/test_ta_tier3_report.py
    - .planning/phases/23-ta-tier-3-confirmation-signals/23-TIER3-MEASUREMENTS.md
decisions:
  - "No engine, policy or cap change; no version bump (TA_ENGINE_VER stays 1.4.1)"
requirements-completed: [TA-15, TA-16, TA-17, TA-18]
metrics:
  completed: 2026-10-10
  tasks: 2
---

# Phase 23 Plan 13: Gap-closure measurements Summary

Measurement tooling now separates divergence facts from live divergences and sweeps the three gap-closure parameters, including the value that reproduces each vetoed 1.3.0 behaviour. Measurements regenerated at 1.4.1 with `--sensitivity`.

## Commits

- d7f508c test(23-13): failing tests (RED)
- 8cc4fe4 feat(23-13): reported-vs-live columns and extended grid (GREEN)
- docs(23-13): measurements at 1.4.1 (see git log)

## Results

- All 24 baseline flags cleared at 1.4.1; new flags: none; `## Flags` = "none".
- Divergence facts unchanged (e.g. BBCA daily macd reported 100.0%, live 0.0%); only the live share fell.
- Grid (daily, pooled): DIV_CONFIRMED_LIVE_BARS_DAILY 1300 gives divergence live share 96.7% against 16.7% at current 10; FAILED_MOVE_LIVE_BARS_DAILY 20 gives failed-move share 40.0% vs 30.0% at 10; WEAK_VOLUME_CONFLICT_RATIO_MAX 1.5 equals 1.0 on daily (23.3%), 0.8 gives 13.3%.
- xfail marker: already removed by 23-12; test passes as normal. Nothing for 23-14 to accept by name.

## Deviations

- Minor: fixed an E501 in a new test line (split into `cols` tuple). Pre-existing ruff error in scripts/daily_engine.py left alone (out of scope).

## Verification

`uv run pytest engine/tests/test_ta_tier3_report.py -q` green (18); mypy clean on the script; caps unchanged; no diff in engine/ta, engine/compute, policy.

## Self-Check: PASSED
