---
phase: 21
slug: ta-tier-1-market-structure-levels
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-10-07
---

# Phase 21 — Validation Strategy

> Per-phase validation contract. Full detail: `21-RESEARCH.md` § Validation Architecture.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 + syrupy 5.x |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]`, testpaths `engine/tests` |
| **Quick run command** | `uv run pytest engine/tests/test_ta_structure.py engine/tests/test_ta_levels.py engine/tests/test_ta_breakouts.py engine/tests/test_ta_alignment.py engine/tests/test_ta_policy_parity.py engine/tests/test_ta_tier1_walk_forward.py engine/tests/test_ta_engine_ver.py engine/tests/test_ta_pivots.py -q` |
| **Full suite command** | `uv run pytest -q` |
| **Estimated runtime** | unmeasured — measure in Wave 0 |

## Sampling Rate

- **After every task commit:** quick run command
- **After every plan wave:** full suite command
- **Before `/gsd-verify-work`:** full suite green (2 known unrelated failures in `test_phase9_coverage.py`), mypy strict + ruff clean on `engine/ta/`
- **Max feedback latency:** measure in Wave 0

## Per-Task Verification Map

Populated by planner from the Phase Requirements → Test Map in RESEARCH.md (TA-02..05, TA-07, plus TA-23 version gate and pipeline wiring).

## Wave 0 Requirements

- [ ] `engine/tests/walk_forward.py` — `assert_events_walk_forward`, `assert_future_invariant`
- [ ] `engine/tests/test_ta_tier1_walk_forward.py` — mutants proven to fail
- [ ] `engine/tests/ta_fixtures.py` — synthetic series builders
- [ ] `engine/ta/params.py`, `rules.py`, `policy/ta-structure.md` skeletons

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Operator sign-off on `[ASSUMED]` rule/parameter values | TA-03, TA-04, TA-05 | Design choices with no external authority | Review `policy/ta-structure.md` parameter table after Wave 0 measurements |

## Validation Sign-Off

- [ ] All tasks have automated verify or Wave 0 dependencies
- [ ] No 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
