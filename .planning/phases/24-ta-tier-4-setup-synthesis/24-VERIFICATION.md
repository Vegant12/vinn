---
phase: 24-ta-tier-4-setup-synthesis
verified: 2026-10-11T00:00:00Z
status: human_needed
score: 4/4 must-haves verified
overrides_applied: 0
human_verification:
  - test: "Run `uv run python -m engine.ta.store` against production Postgres to re-stamp ta_pivots at TA_ENGINE_VER 1.5.0, then run the evidence CLI for a watchlist ticker."
    expected: "No StalePivotsError; evidence output includes a populated `synthesis` block (3 scenarios, 8 components, setups)."
    why_human: "Writes to production Postgres. The operator deliberately deferred it and gave no re-stamp choice."
---

# Phase 24: TA Tier 4 Setup Synthesis Verification Report

**Phase Goal:** Technical setups, scenarios and zones composed purely from lower-tier deterministic evidence, with the composite score gated behind its documentation condition rather than shipped by default.
**Status:** human_needed (all code-level truths verified; one operator-run production step is pending)
**Re-verification:** No, initial verification

## Observable Truths

| # | Truth (ROADMAP SC) | Status | Evidence |
|---|---|---|---|
| 1 | Setups synthesise from lower-tier evidence using a documented taxonomy, each traceable to Tier 1-3 evidence | VERIFIED | `engine/ta/setups.py` (279 lines, ten setup types) and `synth_evidence.py` (references plus `resolve_evidence`). Taxonomy documented in `policy/ta-setups.md` (D-24-09, D-24-12) and `synth_rules.py`. `test_ta_setups.py`, `test_ta_synth_evidence.py`, `test_ta_synthesis.py` and `test_ta_synth_policy_parity.py` pass. |
| 2 | Scenarios are condition -> implication; no BUY/SELL/HOLD or valuation language | VERIFIED | `scenarios.py` uses fixed `SCENARIO_TEMPLATES`. Types enforce three scenarios in bullish/neutral/bearish order. `test_ta_synth_vocab.py` walks emitted strings and enums, and passes. |
| 3 | Entry, target and invalidation are zones, never orders or sizes | VERIFIED | `synth_zones.py` reuses Tier 1 zone bounds. Unavailable zones carry reason codes. The ratio is descriptive only (D-24-08). `test_ta_synth_zones.py` and the vocab test pass. |
| 4 | Composite ships only if documented; otherwise decomposed sub-scores, recorded as deliberate | VERIFIED | `components.py` gives eight components and no composite. `types.py` forbids composite and weight fields. CMP-01 and D-24-15 in `policy/ta-setups.md` record "deliberately not shipped" as APPROVED 2026-10-11. |

**Score:** 4/4

## Required Artifacts and Wiring

| Artifact | Status | Details |
|---|---|---|
| `engine/ta/{synth_rules,synth_params,synth_evidence,synth_zones,setups,scenarios,components,synthesis}.py` | VERIFIED | All exist and are substantive. |
| `TAEvidence.synthesis` wiring | WIRED | `evidence.py:108` calls `synthesize(per_tf, alignment, bar_dates=daily_dates)`. |
| `TA_ENGINE_VER` | VERIFIED | `engine/compute/version.py:105` = "1.5.0" (bump enforced by test per plan 24-07). |
| `policy/ta-setups.md` | VERIFIED | D-24-01..17 marked APPROVED. |
| `scripts/ta_tier4_report.py` and `24-TIER4-MEASUREMENTS.md` | EXIST | Measurement run and operator sign-off recorded. |

**Spot-check:** `pytest` over the 12 Tier 4 test files (components, scenarios, setups, synth_*, synthesis) passed with no failures. The data-flow trace is covered by real-fixture traceability tests, not a live DB.

## Requirements Coverage

| Requirement | Status | Evidence |
|---|---|---|
| TA-19 | SATISFIED | Truth 1. |
| TA-20 | SATISFIED | Truth 2. |
| TA-21 | SATISFIED | Truth 3. |
| TA-22 | SATISFIED | Truth 4, composite deliberately not shipped. |

All four IDs appear in REQUIREMENTS.md (marked Complete, mapped to Phase 24). No orphaned requirements were found.

## Anti-Patterns and Review Findings

`24-REVIEW.md` reports 0 critical, 3 warnings and 5 info. None were fixed after sign-off.

- **WR-01:** the measured_move target is not checked to lie beyond the close.
- **WR-02:** a Tier 4 `ValueError` or `assert` can abort Tier 1-3 evidence for a ticker.
- **WR-03:** the zone distance ratio is `None` for `range_bound` and contested-entry pullbacks.

These are edge cases that the spec permits. They do not block any must-have, so I classed them as warnings and not gaps. Fixing WR-01 or WR-02 would need a version bump or spec amendment, so they are best handled in a follow-up. WR-03 is also a Phase 25 consumer trap, because a `None` ratio reads like missing data.

## Deferred Re-stamp: Gap or Human-Needed?

I judge it **human-needed, not a gap**. Reasons:
- It is an operational step on production Postgres, not a missing capability. The code and `engine.ta.store` entrypoint exist.
- The operator knowingly deferred it, and the SUMMARY documents the exact command.
- Phase 24 requirements concern synthesis logic, which tests verify offline. Synthesis is on-demand and nothing is persisted (D-21-01).

The effect is that live evidence runs may raise `StalePivotsError` until the re-stamp is run. Phase 25 depends on this, so it should be done before Phase 25 relies on live synthesis.

Note: ROADMAP.md still shows the 24-10 plan unchecked (`[ ]`), although the SUMMARY says complete. This is a tracking inconsistency. It is probably tied to the pending re-stamp, and the orchestrator should reconcile it.

## Human Verification Required

1. **Re-stamp ta_pivots and smoke-test live synthesis.** Run `uv run python -m engine.ta.store`, then the evidence CLI for one ticker. Expected: no StalePivotsError and a populated `synthesis` block. Why human: it writes to production Postgres.

---
_Verified: 2026-10-11_
_Verifier: Claude (gsd-verifier)_
