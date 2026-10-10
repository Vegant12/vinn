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

| Requirement | Behavior | Test Type | Automated Command | Status |
|-------------|----------|-----------|-------------------|--------|
| TA-15 | Volume confirmation reuses vol_ratio/obv/adtv; RSI/MACD/OBV parity with `compute_from_bars` | unit + parity | `pytest engine/tests/test_ta_momentum.py engine/tests/test_ta_volume.py` | green (23-01..23-09) |
| TA-16 | Divergence on settled swings only; adjacent-candle mutant rejected; walk-forward | unit + walk-forward + mutant | `pytest engine/tests/test_ta_divergence.py engine/tests/test_ta_confirmation_walk_forward.py` | green (23-01..23-09) |
| TA-17 | Failures linked to Tier 1 zone/structure; Tier 1 statuses unchanged | unit + walk-forward | `pytest engine/tests/test_ta_failures.py` | green (23-01..23-09) |
| TA-18 | Conflicts named, never resolved; no verdict fields; AST + vocabulary scans | unit + scan | `pytest engine/tests/test_ta_conflicts.py engine/tests/test_ta_confirmation_vocab.py` | green (23-01..23-09) |
| TA-16 | DIV-08 liveness | unit | `pytest engine/tests/test_ta_divergence.py -k div08` | green (23-14) |
| TA-18 | CFL-04/CFL-05 live conflicts and Tier 3 weak-volume floor | unit | `pytest engine/tests/test_ta_conflicts.py` | green (23-14) |
| TA-15..18 | Policy doc == RULES / params parity | parity | `pytest engine/tests/test_ta_confirmation_policy_parity.py` | green (23-10, with partial APPROVED/ASSUMED statuses) |
| TA-15..18 | `TA_ENGINE_VER` bump with both snapshots regenerated | snapshot gate | `pytest engine/tests/test_ta_engine_ver.py` | green (23-10) |
| TA-15..18 | Firing-rate plausibility + bite | smoke + bite | `pytest engine/tests/test_ta_tier3_report.py` | green (23-14: zero IMPLAUSIBLE flags at 1.4.1, no xfail) |

## Wave 0 Requirements

- [x] `confirm_params.py`, `confirm_rules.py`, `policy/ta-confirmation.md` skeletons + parity test
- [x] `engine/ta/types.py` Tier 3 types and vocabulary scan extension
- [x] `engine/tests/ta_fixtures.py` divergence, volume-profile and failed-breakout builders
- [x] Measurement run on bbca/bbri/cbdk (raw vs settled swings) before freezing params
- [x] `scripts/ta_tier3_report.py` skeleton + flag-bite test
- [x] Pinning test for status replay order

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Instructions |
|----------|-------------|------------|--------------|
| Definitions and thresholds sign-off (divergence confirmed/invalidated, improving momentum, extension metric, exhaustion rule) | TA-15..18 | Definitional choices; thresholds are [ASSUMED] | Operator reviews measurement report and `policy/ta-confirmation.md`. PARTIAL: signed off by operator 2026-10-10, option veto-rule; divergence persistence, conflict carry-over (CONFLICT_RECENT_BARS) and weak-volume threshold vetoed, routed to `/gsd-plan-phase 23 --gaps` |
| RE-REVIEW: 2026-10-10, option approve-all (23-14) | TA-15..18 | Gap-closure rules D-23-18..21 | Operator approved all rules and values as measured; vetoes resolved; no flags |

## Validation Sign-Off

- [x] All tasks have automated verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-10-10 (approve-all)
