---
phase: 24-ta-tier-4-setup-synthesis
verified: 2026-10-12T00:00:00Z
status: passed
score: 4/4 must-haves verified
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 4/4
  gaps_closed:
    - "Live ta_pivots re-stamp (now at 1.6.0, 7 tickers, operator-run, recorded in 24-HUMAN-UAT.md tests 1 and 2)"
    - "Review WR-01 (measured_move beyond close and distinct from next_level), WR-02 (bar_dates_mismatch degrades to unavailable synthesis), WR-03 (zone_distance_ratio_reason) via plans 24-11..24-13, approved as D-24-18"
  gaps_remaining: []
  regressions: []
---

# Phase 24: TA Tier 4 Setup Synthesis Verification Report

**Phase Goal:** Technical setups, scenarios and zones composed purely from lower-tier deterministic evidence, with the composite score gated behind its documentation condition rather than shipped by default.
**Verified:** 2026-10-12
**Status:** passed
**Re-verification:** Yes, after gap closure plans 24-11..24-15

## Observable Truths

| # | Truth (ROADMAP SC) | Status | Evidence |
|---|---|---|---|
| 1 | Setups synthesise from lower-tier evidence using a documented taxonomy, each traceable to Tier 1-3 evidence | VERIFIED | `engine/ta/setups.py`, `synth_evidence.py` (references and resolver), `synth_rules.py`; taxonomy in `policy/ta-setups.md` (D-24-01..18); parity and traceability tests pass. |
| 2 | Scenarios are condition -> implication; no BUY/SELL/HOLD or valuation language | VERIFIED | `scenarios.py` emits only fixed `SCENARIO_TEMPLATES` text (SCN-04). The only buy/sell/hold mentions in source are prohibitions. The vocabulary walk test passes. |
| 3 | Entry/target/invalidation are zones, never orders or sizes | VERIFIED | `synth_zones.py` uses Tier 1 zone bounds. ZON-07 now rejects measured_move zones not beyond the close or equal to next_level. ZON-09 gives `zone_distance_ratio_reason` (including `close_inside_invalidation_zone`). The ratio is descriptive only. |
| 4 | Composite ships only if documented; otherwise decomposed sub-scores, recorded as deliberate | VERIFIED | Eight components and no composite. `types.py` forbids composite and weight fields. CMP-01 and D-24-15 record the deliberate non-ship. |

**Score:** 4/4

## Gap-Closure Checks (24-11..24-15)

| Item | Status | Evidence |
|---|---|---|
| `TA_ENGINE_VER` = 1.6.0 | VERIFIED | `engine/compute/version.py:106`; snapshots in `test_ta_engine_ver.ambr` updated. |
| `bar_dates_mismatch` (WR-02) | VERIFIED | Present in `synthesis.py`, `synth_rules.py`, `types.py`, covered in `test_ta_synthesis.py`. |
| `zone_distance_ratio_reason` (WR-03) | VERIFIED | Present in `synth_zones.py`, `types.py`, `synth_rules.py`, covered in zone tests and `test_ta_tier4_report.py`. |
| D-24-18 approved | VERIFIED | `policy/ta-setups.md` line 96 `[APPROVED 2026-10-12]`; sign-off 24-14 with no accepted flags. |
| Live re-stamp at 1.6.0 | VERIFIED (operator-attested) | `policy/ta-setups.md` line 139 and `24-HUMAN-UAT.md` test 2: 7 tickers at 1.6.0, BBCA synthesis available with 4 setups, 3 scenarios, 8 components. |

## Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Tier 4 and version tests | `uv run pytest engine/tests -k "synth or setups or scenarios or components or tier4 or engine_ver or ta_types"` | 315 passed, 3 skipped | PASS |

The "1 snapshot failed" line is the known pre-existing syrupy baseline artifact, not a test failure.

## Requirements Coverage

| Requirement | Description | Status | Evidence |
|---|---|---|---|
| TA-19 | Setups synthesised from lower-tier evidence with documented taxonomy | SATISFIED | Truth 1 |
| TA-20 | Scenarios as condition -> implication, no BUY/SELL | SATISFIED | Truth 2 |
| TA-21 | Zones, not single values, never orders | SATISFIED | Truth 3 |
| TA-22 | Composite only if documented, else decomposed sub-scores | SATISFIED | Truth 4 |

No orphaned requirements: REQUIREMENTS.md maps only TA-19..TA-22 to Phase 24, and all are marked Complete.

## Anti-Patterns

None blocking. 24-REVIEW.md is clean (info only). Repo-wide mypy and ruff errors pre-exist and are not attributed to this phase.

## Human Verification Required

None outstanding. The prior production re-stamp items are completed and recorded as passed in 24-HUMAN-UAT.md (2 of 2 passed, 0 pending).

## Gaps Summary

No gaps. All four success criteria are met, the review warnings are closed under an approved decision, and the live 1.6.0 re-stamp is complete.

---

_Verified: 2026-10-12_
_Verifier: Claude (gsd-verifier)_
