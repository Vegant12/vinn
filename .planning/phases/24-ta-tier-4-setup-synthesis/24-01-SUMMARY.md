---
phase: 24-ta-tier-4-setup-synthesis
plan: 01
subsystem: ta-compute
tags: [ta, tier4, policy, types, vocab-scan]
requires: []
provides:
  - "policy/ta-setups.md: 33 Tier 4 rules, SETUP_LIVE_BARS, 7 scenario templates, D-24-01..17"
  - "engine/ta/synth_rules.py, engine/ta/synth_params.py"
  - "Tier 4 output types in engine/ta/types.py"
affects: [24-02..24-10]
tech-stack:
  added: []
  patterns: ["policy/registry/params parity tests", "closed-Literal types with __post_init__ invariants"]
key-files:
  created:
    - engine/ta/synth_rules.py
    - engine/ta/synth_params.py
    - policy/ta-setups.md
    - engine/tests/test_ta_synth_policy_parity.py
    - engine/tests/test_ta_synth_vocab.py
  modified:
    - engine/ta/types.py
    - engine/tests/test_ta_types.py
    - engine/tests/test_ta_confirmation_vocab.py
key-decisions:
  - "D-24-15 recorded: composite technical evidence score deliberately not shipped"
  - "TAEvidence.synthesis not added here (plan 24-07, with TA_ENGINE_VER bump)"
requirements-completed: [TA-19, TA-20, TA-21, TA-22]
duration: ~25min
completed: 2026-10-11
---

# Phase 24 Plan 01: Tier 4 contracts Summary

Tier 4 rule registry (33 rules, 7 scenario templates, one parameter SETUP_LIVE_BARS), the human-authoritative policy doc with D-24-01..17, frozen output types with invariants, and parity plus vocabulary tests.

## Tasks
1. Rules, templates, params, policy, parity test: a836e46
2. Types, type tests, Tier 4 vocab scan, CFL-01 scanner extension: 42fd042

The registry and policy were generated from one source file so rule text is byte-identical; the parity test verifies it and has bite tests.

## Deviations from Plan
None in substance. `uv run pytest -k ta_` over the whole suite exceeds the shell timeout, so verification ran the targeted TA files (types, synth vocab, synth parity, Tier 1-3 parity, evidence, confirmation vocab, engine_ver), all passing; mypy strict and ruff clean on the touched files. Pre-existing ruff E501 errors in unrelated files (e.g. test_verify_cloud_run_scripts.py) were left alone.

## Known Stubs
None.

## Self-Check: PASSED
Files exist; commits a836e46 and 42fd042 present. STATE.md and ROADMAP.md untouched.
