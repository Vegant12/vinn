---
phase: 22
slug: ta-tier-2-chart-patterns
status: partial
nyquist_compliant: true
wave_0_complete: true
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
| TA-08 | Reversal patterns detect/reject | unit | `pytest engine/tests/test_ta_patterns_reversal.py` | ✅ green |
| TA-09 | Triangles/flags/pennant, exclusive geometry | unit+generated | `pytest engine/tests/test_ta_patterns_converging.py engine/tests/test_ta_patterns_flags.py` | ✅ green |
| TA-10 | Wedges | unit | `pytest engine/tests/test_ta_patterns_converging.py -k wedge` | ✅ green |
| TA-11 | Cup ceiling never `high` | property+mutant | `pytest engine/tests/test_ta_patterns_cup.py engine/tests/test_ta_pattern_confidence.py` | ✅ green |
| TA-12 | Decomposable confidence | unit | `pytest engine/tests/test_ta_pattern_confidence.py` | ✅ green |
| TA-13 | Lifecycle, levels | unit | `pytest engine/tests/test_ta_patterns_lifecycle.py` | ✅ green |
| TA-14 | Trendline convention in policy == code | parity+scan | `pytest engine/tests/test_ta_pattern_policy_parity.py engine/tests/test_ta_trendlines.py` | ✅ green |
| TA-25 | Fixture matrix coverage | fixture-matrix | `pytest engine/tests/test_ta_patterns_lifecycle.py -k matrix` | ✅ green |
| TA-26 | Firing-rate report + IMPLAUSIBLE bite | smoke+bite | `pytest engine/tests/test_ta_pattern_report.py` | ✅ green |
| TA-08..14 | Future-invariance, mutants | walk-forward | `pytest engine/tests/test_ta_patterns_walk_forward.py` | ✅ green |

## Wave 0 Requirements

- [x] `engine/tests/ta_fixtures.py` — Tier 2 synthetic builders
- [x] Measure swing/candidate counts on BBCA/BBRI/CBDK before freezing params
- [x] Pinning test for replay order (A14)
- [x] `policy/ta-patterns.md`, `pattern_rules.py`, `pattern_params.py` skeletons + parity test
- [x] `scripts/ta_pattern_report.py` skeleton + flag-bite test

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Operator sign-off on trendline convention (D-22-01) and thresholds | TA-14, TA-26 | Parameters are design proposals | Review measurements doc; approve or veto families. Signed off 2026-10-08 by operator, option change-values (SWING_MIN_ATR_CONVERGING 2.0 -> 3.0 pending in 22-16) |

## Validation Sign-Off

- [x] All tasks have automated verify or Wave 0 dependencies
- [x] No 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** partial 2026-10-08: SWING_MIN_ATR_CONVERGING change and 6 IMPLAUSIBLE flags pending plan 22-16; live Neon re-stamp (22-15 Task 3) pending operator
