---
phase: 23-ta-tier-3-confirmation-signals
verified: 2026-10-10T00:00:00Z
status: human_needed
score: 4/4 must-haves verified
overrides_applied: 0
re_verification:
  previous_status: none
human_verification:
  - test: "Re-stamp live Neon ta_pivots to TA_ENGINE_VER 1.4.1 (23-14 Task 3, deferred)"
    expected: "`uv run python -m engine.ta.store` stamps ta_engine_ver=1.4.1 for BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA; `uv run python -m engine.ta.evidence --tickers BBCA` returns confirmation objects with boolean `live` on divergences and no StalePivotsError; `uv run pytest engine/tests/test_ta_store.py engine/tests/test_ta_evidence.py --run-integration -q` passes"
    why_human: "Needs Neon credentials and an explicit operator go-ahead for a credentialed write; not run in this environment."
---

# Phase 23: TA Tier 3 Confirmation Signals Verification Report

**Phase Goal:** Volume, divergence, failure and conflict evidence that qualifies what Tiers 1-2 detected, exposed as structured evidence and never resolved into a directional verdict.
**Verified:** 2026-10-10
**Status:** human_needed
**Re-verification:** No (initial verification, after gap-closure plans 23-11..23-14)

## Goal Achievement

### Observable Truths

| # | Truth (ROADMAP SC) | Status | Evidence |
|---|---|---|---|
| 1 | Volume confirmation covers breakouts, breakdowns, patterns, trend, climax and contraction, reusing existing vol_ma20 / vol_ratio / obv / adtv20_idr | VERIFIED | `engine/ta/volume.py` (302 lines) implements all six, with contraction in `_contraction` reading `ind.vol_ratio` from existing indicators. Rules VOL-01..06 in `confirm_rules.py`. `test_ta_volume.py` passes. WR-01 is a deviation in one sub-rule, see below. |
| 2 | Bullish/bearish RSI and MACD divergence over confirmed swing points, never adjacent candles, walk-forward passes | VERIFIED | `engine/ta/divergence.py` (198 lines), DIV-01 (settled swings only, min span bars), DIV-08 liveness added in 23-11. `test_ta_divergence.py` and `test_ta_confirmation_walk_forward.py` pass. |
| 3 | Failed breakouts/breakdowns detected and linked to the level and structure state they failed against | VERIFIED | `engine/ta/failures.py` (81 lines), tests in `test_ta_failures.py` pass. CFL-05 failed-move liveness added in 23-12. |
| 4 | Momentum-versus-structure conflicts exposed as named structured evidence, never resolved to a verdict | VERIFIED | `engine/ta/conflicts.py` (117 lines) truth table and `confirmation.py` assembler. Vocabulary and no-verdict scan test `test_ta_confirmation_vocab.py` passes. `test_ta_conflicts.py` passes. |

**Score:** 4/4 truths verified

### Required Artifacts

| Artifact | Status | Details |
|---|---|---|
| engine/ta/volume.py, divergence.py, failures.py, conflicts.py, confirmation.py, momentum.py | VERIFIED | Present, substantive, wired through `engine/ta/evidence.py` |
| engine/ta/confirm_params.py, confirm_rules.py, policy/ta-confirmation.md | VERIFIED | Parity test (`test_ta_confirmation_policy_parity.py`) passes; policy shows APPROVED statuses |
| engine/compute/version.py | VERIFIED | `TA_ENGINE_VER = "1.4.1"` |
| 23-TIER3-MEASUREMENTS.md, scripts/ta_tier3_report.py | VERIFIED | Present; Flags section "none" at 1.4.1 per 23-14 summary |

### Key Link Verification

Tier 3 modules are assembled by `confirmation.py` and exposed through `evidence.py` (tested by `test_ta_evidence.py`, non-integration). Failures link to Tier 1 level and structure. Status: WIRED.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Conflicts, divergence, volume, failures tests | `uv run pytest engine/tests/test_ta_{conflicts,divergence,volume,failures}.py -q` | all pass | PASS |
| Full `test_ta_*.py` set | `uv run pytest engine/tests/test_ta_*.py -q` | exit 0 (the "1 snapshot failed" line is the intentional engine_ver bite-test snapshot) | PASS |
| Full engine/tests excluding the known Phase 2 test | `uv run pytest engine/tests --deselect ...test_main_resume_skips_already_ok_dates` | exit 0 | PASS |

### Requirements Coverage

| Requirement | Source Plan | Status | Evidence |
|---|---|---|---|
| TA-15 | 23-01, 23-06, 23-14 (requirements-completed) | SATISFIED | volume.py, VOL rules |
| TA-16 | 23-05, 23-11, 23-14 | SATISFIED | divergence.py |
| TA-17 | 23-04, 23-12, 23-14 | SATISFIED | failures.py |
| TA-18 | 23-07, 23-12, 23-14 | SATISFIED | conflicts.py, AST/vocab scans |

No orphaned requirements: REQUIREMENTS.md maps only TA-15..18 to Phase 23. Note: the traceability table at REQUIREMENTS.md line 178 still says "Pending" although the checkboxes at lines 51-54 are ticked. This is a documentation inconsistency for the orchestrator to update.

### Anti-Patterns / Review Findings

| File | Finding | Severity | Impact on goal |
|---|---|---|---|
| engine/ta/volume.py:240 (WR-01) | Confirmed. Code sets `contracting = second <= first and second <= CONTRACTION_VOL_RATIO_MAX`, but approved rule VOL-06 and D-23-08 say whole-window **mean** <= CONTRACTION_VOL_RATIO_MAX. The `mean` value is computed and reported but not used in the decision. | Warning | Does not block the goal. Contraction evidence is still produced as structured evidence, reusing vol_ratio. It is a code-vs-signed-off-rule mismatch that makes `contracting` more permissive when the first half is heavy. Fix is one line, or change the rule and D-23-08. Either choice changes output and requires a TA_ENGINE_VER bump and re-measurement. Recommend a follow-up. |
| engine/ta/conflicts.py:104, confirm_params.py:69 (WR-02) | Confirmed by inspection. Nothing enforces `WEAK_VOLUME_CONFLICT_RATIO_MAX <= BREAKOUT_VOL_RATIO_MIN`. The current value 1.0 satisfies it. | Warning | Latent invariant only. The goal is not affected at the shipped values. Suggest adding an assertion or parity test. |
| Info IN-01..IN-04 | Naming, duplicate literals, bare KeyError, magic numbers | Info | None |

No blocker anti-patterns, no stubs.

### Pre-existing unrelated failure

`engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates` (Phase 2). Not related to Phase 23, not counted.

### Human Verification Required

1. **Live Neon ta_pivots re-stamp to 1.4.1** (23-14 Task 3, deferred). Run the three commands in the frontmatter. Per 23-14 summary this is version hygiene, since pivot content is unchanged by Tier 3, but it was not done and is not verifiable here. Until it is done, live ta_pivots are at 1.2.1.

### Gaps Summary

No goal-blocking gaps. All four success criteria are implemented, tested and operator-approved (approve-all, 2026-10-10). Status is human_needed solely because of the deferred live Neon re-stamp. WR-01 and WR-02 are non-blocking warnings recommended for follow-up.

---

_Verified: 2026-10-10_
_Verifier: Claude (gsd-verifier)_
