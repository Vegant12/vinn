---
phase: 22-ta-tier-2-chart-patterns
plan: 05
status: complete
requirements-completed: [TA-14]
---

# Plan 22-05 Summary: Foundation sign-off

Operator decision (quoted verbatim): "approve-foundation (Recommended)"

- Marked APPROVED in `policy/ta-patterns.md` (2026-10-08): six foundation parameters (SWING_MIN_ATR_REVERSAL, SWING_MIN_ATR_CONVERGING, TRENDLINE_TOL_ATR, FLAT_SLOPE_ATR_PER_BAR, MIN_SLOPE_ATR_PER_BAR, CONVERGENCE_MIN) and decisions D-22-01, D-22-02, D-22-03, D-22-06, D-22-07, D-22-16.
- Added the `## Foundation sign-off` section. No value changes, no code changes, no vetoes, no TA_ENGINE_VER bump (still 1.1.1).
- Verification: parity, swings, trendlines, confidence and report tests pass.
- Note for 22-15: monthly reversal-scale swings are sparse at 3.0 ATR (BBCA monthly 2, BBRI 1, CBDK 0).
