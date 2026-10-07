---
phase: 21-ta-tier-1-market-structure-levels
plan: 10
status: complete-with-gaps
completed: 2026-10-07
---

# 21-10 Summary: operator sign-off and live re-stamp

## Task 1: operator decision
Option chosen: `veto-rule: BRK-01` (via AskUserQuestion). Wanted behaviour: trigger de-bounce, one trigger per zone per crossing instead of every re-cross.

## Task 2: applied
- policy/ta-structure.md: 24 of 28 parameters APPROVED, decisions D-21-01..16 APPROVED except D-21-04; "Operator sign-off" section added. Rule lines untouched (parity test requires byte-identical rule text).
- Still ASSUMED: D-21-04, BREAKOUT_VOL_RATIO_MIN, BREAKOUT_DIST_ATR_MIN, FOLLOW_THROUGH_BARS, RETEST_WINDOW_BARS (calibration depends on the BRK-01 trigger set).
- 21-VALIDATION.md: nyquist_compliant and wave_0_complete true; Approval: partial 2026-10-07.
- No code change, no TA_ENGINE_VER bump (stays 1.1.0). Commit fe65b66.

## Task 3: live re-stamp (operator-run)
`python -m engine.ta.store`, all rows ta_engine_ver=1.1.0, as_of=2026-09-10:

| Ticker | Rows (daily/weekly/monthly) | 20-09 count |
|--------|-----------------------------|-------------|
| BBCA | 318 (242/63/13) | 318 |
| BBRI | 355 (273/66/16) | 355 |
| CBDK | 115 (92/18/5) | 115 |
| PANI | 358 (285/61/12) | 358 |
| PTRO | 345 (264/66/15) | 345 |
| AMMN | 220 (177/36/7) | 220 |
| RAJA | 349 (274/61/14) | 349 |

Evidence CLI: operator pasted the tail of the JSON for one ticker (header not captured, so the ticker and ta_engine_ver field are unconfirmed). Structure complete, bounds respected, no StalePivotsError visible. Operator chart sanity check not recorded.

## Gaps for closure
- BRK-01 trigger de-bounce (vetoed rule). Evidence: 32-43% of daily bars trigger; two breakdown triggers on one bar against different zones (live output, 2026-09-10).
- Review after the fix: CLUSTER_WIDTH_ATR (median zone width sits at the single-source floor, almost no real clusters); the four BREAKOUT_*/window parameters; D-21-04.
- Observation, not a gap: monthly structure lags because no BOS fires in a sideways trend (D-21-02), so a close below the prior low went unrecorded until the trend turned bearish.
- 3 integration tests in test_ta_evidence.py still skipped (no IDX_POSTGRES_TEST_DSN).
