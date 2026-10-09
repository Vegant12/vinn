---
phase: 23-ta-tier-3-confirmation-signals
plan: 09
subsystem: ta-instrumentation
tags: [measurement, firing-rate, sensitivity, parity, tier3]
requires: [23-01, 23-08]
provides:
  - scripts/ta_tier3_report.py (build_report, build_anchor_comparison, build_distributions, build_sensitivity, render, main)
  - 23-TIER3-MEASUREMENTS.md first-run measurements for the 23-10 operator gate
  - Tier 3 rule -> marker -> test coverage and hidden-tunable scans
affects: [23-10]
key-files:
  created:
    - scripts/ta_tier3_report.py
    - engine/tests/test_ta_tier3_report.py
    - .planning/phases/23-ta-tier-3-confirmation-signals/23-TIER3-MEASUREMENTS.md
  modified:
    - engine/tests/test_ta_confirmation_policy_parity.py
    - engine/ta/momentum.py
    - engine/ta/volume.py
    - engine/ta/conflicts.py
requirements-completed: [TA-15, TA-16, TA-17, TA-18]
duration: ~1h
completed: 2026-10-09
---

# Phase 23 Plan 09: Tier 3 measurements and coverage scans Summary

A Tier 3 firing-rate report (IMPLAUSIBLE flags that provably bite, settled-vs-raw anchor comparison, distributions, sensitivity grid) was run over the BBCA/BBRI/CBDK deep fixtures and committed for the operator gate, plus four rule-traceability and hidden-tunable scans.

## Commits
- 86530a7 feat: report library, caps mirrored to policy, 13 tests (bite, silent, sensitivity restore, CLI)
- 79c3693 test: four Tier 3 parity scans, four missing rule markers
- 1371770 docs: 23-TIER3-MEASUREMENTS.md (also extends the sensitivity grid columns)

## Measurement outcome (reported, not tuned)
24 IMPLAUSIBLE flags on the first run; no threshold or policy file was changed.
- Divergence active share: 100% on BBCA daily rsi and macd, BBRI daily macd, BBRI weekly macd; 84% CBDK daily rsi; 56% BBRI daily rsi. Likely definitional: "detected or confirmed" in the last-4 reported set, and confirmed is terminal, so a confirmed divergence stays listed (BBCA daily rsi at the last date is 0/2/1/0 detected/confirmed/invalidated/expired against only 8 full-history facts). This persistence was not isolated by a dedicated measurement.
- Any-conflict: 84-90% daily, 62-68% weekly (BBCA, BBRI), 62-68% monthly (BBCA, BBRI) against a 60% cap. Pooled grid: no value brings daily or weekly under 60%.
- Weak-volume conflicts fire 32-58% on many ticker/timeframe pairs; the governing threshold (BREAKOUT_VOL_RATIO_MIN) is Tier 1/2 and not in the grid.
- No climax or failure flag fired. Failure share 57-80% and Tier 1 trigger counts look high (BBCA daily 212 triggers over 1141 bars); that is Tier 1 behaviour, flagged only as an observation.
- Open Q1: settled anchors yield fewer divergences than raw pivots (daily rsi 11 vs 19, macd 8 vs 22 pooled); only BBRI daily has settled pairs above DIV_MAX_SPAN_BARS (6.8% of 44).
- All 12 conflict names fired at least once.

## Deviations from Plan
1. [Rule 3 - budget premise] `test_real_report_runs_under_budget` runs at `step=25` instead of the default step. Measured: the default step on the three deep fixtures takes about 220 s (compute_ta_evidence is about 1.4 s per call on a 5-year fixture, not 0.15-0.3 s as the plan assumed), so the plan's 120 s budget fails at the default step. At step 25 it takes about 60 s. The CLI default (step 5) is unchanged.
2. [Rule 2 - report coverage] The sensitivity grid in the plan would have shown identical rows for EXHAUST_VOL_RATIO_MIN, CONTRACTION_VOL_RATIO_MAX and EXTENSION_SMA200_PCT (first run confirmed this). Added extension-conflict share, contracting share and distinct climax date columns to `build_sensitivity`.
3. [Rule 1 - Task 3] Four rules lacked a `# RULE-ID` marker in their owning module: MOM-03, MOM-04 (momentum.py), VOL-03 (volume.py), CFL-08 (conflicts.py). Added comment-only markers (no behavior change). The MOM-03 marker wording avoids the substring "vol_ma", which test_mom03_no_volume_ratio_recompute forbids in the module.
4. Task 2's CLI and its two tests (`test_main_writes_report`, budget) were included in the Task 1 commit because the report library and CLI share one file; Task 2's commit contains the measurement document.
5. Pinned public signatures all matched the shipped code; no rename or note needed. Every rule already opened a test docstring.

## Verification
- test_ta_tier3_report.py 13 passed; test_ta_confirmation_policy_parity.py, test_ta_pattern_policy_parity.py, test_ta_policy_parity.py pass; mypy and ruff clean on the script and touched tests/modules.
- test_ta_engine_ver.py still shows the pre-existing "1 snapshot failed" tamper test; unrelated.
- Acceptance: IMPLAUSIBLE count 5, mirrored-cap comments 5, forbidden client strings 0, 9 required headings, TA_ENGINE_VER 1.3.0 present, confirm_params.py and policy unchanged.

## Known Stubs
None.

## Self-Check: PASSED
