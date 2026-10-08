---
phase: 22
slug: ta-tier-2-chart-patterns
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-10-08
---

# Phase 22 — Validation Strategy

> Per-phase validation contract. Full requirement-to-test map lives in `22-RESEARCH.md` § Validation Architecture.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 + syrupy 5.x |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]`, testpaths `engine/tests` |
| **Quick run command** | `uv run pytest engine/tests/test_ta_trendlines.py engine/tests/test_ta_patterns_*.py engine/tests/test_ta_pattern_*.py engine/tests/test_ta_engine_ver.py engine/tests/test_ta_pivots.py -q` |
| **Full suite command** | `uv run pytest -q` |
| **Known pre-existing failures** | 2 in `test_phase9_coverage.py` (unrelated) |

## Sampling Rate

- **After every task commit:** quick run command
- **After every plan wave:** `uv run pytest -q`
- **Before `/gsd-verify-work`:** full suite green, mypy strict + ruff clean on `engine/ta/`, firing report with zero unreviewed flags

## Per-Task Verification Map

| Req | Behavior | Test Type | Automated Command | Status |
|-----|----------|-----------|-------------------|--------|
| TA-08 | Reversal patterns detect/reject | unit | `pytest engine/tests/test_ta_patterns_reversal.py` | ⬜ pending |
| TA-09 | Triangles/flags/pennant, exclusive geometry | unit+generated | `pytest engine/tests/test_ta_patterns_converging.py engine/tests/test_ta_patterns_flags.py` | ⬜ pending |
| TA-10 | Wedges | unit | `pytest engine/tests/test_ta_patterns_converging.py -k wedge` | ⬜ pending |
| TA-11 | Cup ceiling never `high` | property+mutant | `pytest engine/tests/test_ta_patterns_cup.py engine/tests/test_ta_pattern_confidence.py` | ⬜ pending |
| TA-12 | Decomposable confidence | unit | `pytest engine/tests/test_ta_pattern_confidence.py` | ⬜ pending |
| TA-13 | Lifecycle, levels | unit | `pytest engine/tests/test_ta_patterns_lifecycle.py` | ⬜ pending |
| TA-14 | Trendline convention in policy == code | parity+scan | `pytest engine/tests/test_ta_pattern_policy_parity.py engine/tests/test_ta_trendlines.py` | ⬜ pending |
| TA-25 | Fixture matrix coverage | fixture-matrix | `pytest engine/tests/test_ta_patterns_lifecycle.py -k matrix` | ⬜ pending |
| TA-26 | Firing-rate report + IMPLAUSIBLE bite | smoke+bite | `pytest engine/tests/test_ta_pattern_report.py` | ⬜ pending |
| TA-08..14 | Future-invariance, mutants | walk-forward | `pytest engine/tests/test_ta_patterns_walk_forward.py` | ⬜ pending |

## Wave 0 Requirements

- [ ] `engine/tests/ta_fixtures.py` — Tier 2 synthetic builders
- [ ] Measure swing/candidate counts on BBCA/BBRI/CBDK before freezing params
- [ ] Pinning test for replay order (A14)
- [ ] `policy/ta-patterns.md`, `pattern_rules.py`, `pattern_params.py` skeletons + parity test
- [ ] `scripts/ta_pattern_report.py` skeleton + flag-bite test

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Operator sign-off on trendline convention (D-22-01) and thresholds | TA-14, TA-26 | Parameters are design proposals | Review measurements doc; approve or veto families |

## Validation Sign-Off

- [ ] All tasks have automated verify or Wave 0 dependencies
- [ ] No 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
