---
phase: 23
slug: ta-tier-3-confirmation-signals
status: approved
nyquist_compliant: true
wave_0_complete: true
created: 2026-10-09
---

# Phase 23 — Validation Strategy

> Per-phase validation contract. Full requirement-to-test map lives in `23-RESEARCH.md` § Validation Architecture.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 + syrupy 5.x |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]`, testpaths `engine/tests` |
| **Quick run command** | `uv run pytest engine/tests/test_ta_momentum.py engine/tests/test_ta_volume.py engine/tests/test_ta_divergence.py engine/tests/test_ta_failures.py engine/tests/test_ta_conflicts.py engine/tests/test_ta_confirmation_*.py engine/tests/test_ta_engine_ver.py -q` |
| **Full suite command** | `uv run pytest -q` |
| **Static gates** | `uv run mypy engine/ta` (strict), `uv run ruff check engine/ta engine/tests scripts` |

## Sampling Rate

- **After every task commit:** quick run command
- **After every plan wave:** `uv run pytest -q`
- **Before `/gsd-verify-work`:** full suite green, mypy strict + ruff clean on `engine/ta/`, firing report with zero unreviewed flags, operator sign-off on definitions/thresholds

## Per-Task Verification Map

| Requirement | Behavior | Test Type | Automated Command |
|-------------|----------|-----------|-------------------|
| TA-15 | Volume confirmation reuses vol_ratio/obv/adtv; RSI/MACD/OBV parity with `compute_from_bars` | unit + parity | `pytest engine/tests/test_ta_momentum.py engine/tests/test_ta_volume.py` |
| TA-16 | Divergence on settled swings only; adjacent-candle mutant rejected; walk-forward | unit + walk-forward + mutant | `pytest engine/tests/test_ta_divergence.py engine/tests/test_ta_confirmation_walk_forward.py` |
| TA-17 | Failures linked to Tier 1 zone/structure; Tier 1 statuses unchanged | unit + walk-forward | `pytest engine/tests/test_ta_failures.py` |
| TA-18 | Conflicts named, never resolved; no verdict fields; AST + vocabulary scans | unit + scan | `pytest engine/tests/test_ta_conflicts.py engine/tests/test_ta_confirmation_vocab.py` |
| TA-15..18 | Policy doc == RULES / params parity | parity | `pytest engine/tests/test_ta_confirmation_policy_parity.py` |
| TA-15..18 | `TA_ENGINE_VER` bump with both snapshots regenerated | snapshot gate | `pytest engine/tests/test_ta_engine_ver.py` |
| TA-15..18 | Firing-rate plausibility + bite | smoke + bite | `pytest engine/tests/test_ta_tier3_report.py` |

## Wave 0 Requirements

- [ ] `confirm_params.py`, `confirm_rules.py`, `policy/ta-confirmation.md` skeletons + parity test
- [ ] `engine/ta/types.py` Tier 3 types and vocabulary scan extension
- [ ] `engine/tests/ta_fixtures.py` divergence, volume-profile and failed-breakout builders
- [ ] Measurement run on bbca/bbri/cbdk (raw vs settled swings) before freezing params
- [ ] `scripts/ta_tier3_report.py` skeleton + flag-bite test
- [ ] Pinning test for status replay order

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Instructions |
|----------|-------------|------------|--------------|
| Definitions and thresholds sign-off (divergence confirmed/invalidated, improving momentum, extension metric, exhaustion rule) | TA-15..18 | Definitional choices; thresholds are [ASSUMED] | Operator reviews measurement report and `policy/ta-confirmation.md` |

## Validation Sign-Off

- [ ] All tasks have automated verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-10-09 (plan-checker; Wave 0 covered by plans 23-01, 23-02, 23-09)
