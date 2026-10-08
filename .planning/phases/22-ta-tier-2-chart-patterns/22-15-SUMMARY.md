---
phase: 22-ta-tier-2-chart-patterns
plan: 15
status: complete
requirements-completed: [TA-26, TA-14]
---

# Plan 22-15 Summary: Operator gate

## Task 1 decision (operator reply, verbatim)

"change-values (Recommended)": approve the rules, treat the IMPLAUSIBLE flags as a wrong threshold, raise SWING_MIN_ATR_CONVERGING from 2.0 toward 3.0. The orchestrator took the target as 3.0 (the value named in the option text); 22-16 must confirm that value against the re-measured flags.

No flags were accepted by name. All six IMPLAUSIBLE flags (BBCA daily descending_triangle 32.4%, BBCA daily any 59.2%, BBRI daily falling_wedge 13.6%, BBRI weekly falling_wedge 14.3%, CBDK daily falling_wedge 23.2%, CBDK daily any 53.2%) are routed to 22-16.

## Task 2

`policy/ta-patterns.md`: 67 parameter rows APPROVED, SWING_MIN_ATR_CONVERGING back to ASSUMED pending the change, all decisions APPROVED, `## Operator sign-off` appended with the pending value change and the flag list. 22-VALIDATION.md signed as partial. No engine code changed, no version bump. Parity test green.

## Task 3: live Neon re-stamp

DEFERRED by the operator (IDX_POSTGRES_DSN not set in the executor shell). Outstanding: `uv run python -m engine.ta.store` (expect ta_engine_ver on every ticker, counts vs 21-12: BBCA 318, BBRI 355, CBDK 115, PANI 358, PTRO 345, AMMN 220, RAJA 349) and `uv run python -m engine.ta.evidence --tickers BBCA` (patterns object per timeframe). Best run once after 22-16's version bump.

## Gaps for closure

Apply SWING_MIN_ATR_CONVERGING change in 22-16 with TA_ENGINE_VER patch bump, snapshots, and re-review of flags.
