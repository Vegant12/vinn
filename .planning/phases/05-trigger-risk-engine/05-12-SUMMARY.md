---
phase: 05-trigger-risk-engine
plan: 12
subsystem: policy
tags: [operator-checkpoint, calibration, trigger-thresholds, risk-thresholds]

requires:
  - phase: 05-trigger-risk-engine
    provides: "05-10's D-04 calibration record and 05-11's CI permanence, both read as the basis for this sign-off"
provides:
  - "Operator sign-off recorded in 05-CALIBRATION.md, approving the calibrated thresholds as-is"
affects: [phase-06, phase-07, phase-09]

tech-stack:
  added: []
  patterns: []

key-files:
  created: []
  modified:
    - .planning/phases/05-trigger-risk-engine/05-CALIBRATION.md

key-decisions:
  - "Operator approved FLOOR_PERCENTILE=0.90, deepening_tolerance_pp=5.0, and the four inactive rules (T_COMMODITY, T_ZONE_IN, T_STOP, T_TARGET) as-is — no threshold changes, no position-level changes requested"
  - "Operator acknowledged and accepted the 68.25% quiet-day rate remaining below the TRIG-06 80% floor — the gate stays an honest xfail(strict=True) rather than forced green; this blocks Phase 9 (LLM tier) per STATE.md but not Phases 6-7"

patterns-established: []

requirements-completed: [TRIG-04, TRIG-06, RISK-04]

duration: 15min
completed: 2026-08-20
---

# Phase 05 Plan 12: Operator Sign-off Summary

**Operator reviewed and approved Phase 5's calibrated trigger/risk thresholds and the three discretionary judgement calls as-is; the sub-80% quiet-day rate is recorded as a known, accepted limitation rather than a blocker for Phases 6-7.**

## Performance

- **Duration:** ~15 min
- **Tasks:** 1/1 (blocking human-verify checkpoint)
- **Files modified:** 1

## Accomplishments

- Presented the operator with the calibration record's headline number (68.25% quiet-day rate, below
  the 80% TRIG-06 floor) and the three discretionary judgement calls (`FLOOR_PERCENTILE`,
  `deepening_tolerance_pp`, and the set of currently-inactive rules).
- Operator approved all three as calibrated — no code or policy changes were requested.
- Appended an `## Operator sign-off` section to `05-CALIBRATION.md` recording the date, decision,
  `TRIGGER_RULESET_VER` (1.1.0) in force, the quiet-day rate, and each judgement call's accepted value.
- Ran the acceptance checks that do not require a live database: `engine.checks.ruleset_lock` (exit
  0), `engine.checks.validate_positions` (exit 0, 3/3 HOLDING positions valid), and the full
  `uv run pytest -q` suite (clean except one pre-existing, environment-local failure unrelated to
  Phase 5 — see Deviations).

## Deviations

- **Live-DB verification steps not run.** Docker was unavailable in this session's environment, so
  the plan's `<how-to-verify>` steps requiring a running Postgres (`engine.triggers.engine
  --dry-run`, `engine.risk.engine --dry-run`, `test_trigger_replay.py --run-integration`) could not
  be executed. The sign-off is based on the already-committed 05-CALIBRATION.md replay record from
  plan 05-10, not a fresh run. Noted explicitly in the sign-off section's "Verification note" so
  this is auditable, not silently assumed. No code change was requested, so no re-run of the replay
  gate was required by the plan's own action text (re-runs are only mandated for `change:` responses).
- **Pre-existing, unrelated test failure observed during the post-merge test gate for Wave 7 (05-11),
  carried forward as context here:** `test_settings.py::test_postgres_and_raw_data_settings_default_safely`
  fails locally because the operator's own `.env` sets a real `IDX_POSTGRES_DSN`, which the test
  expects to be absent. This predates and is unrelated to Phase 5's own work (test last touched in
  Phase 2/3); not fixed as part of this plan since it's outside `05-12`'s `files_modified` scope.

## Requirements Completed

- **TRIG-04** — the per-ticker floor thresholds (`FLOOR_PERCENTILE`) reviewed and approved by the
  operator, with their measured basis (percentile move sizes per ticker) shown before approval.
- **TRIG-06** — the quiet-day rate and its shortfall against the 80% floor shown to and acknowledged
  by the operator before Phase 6 begins rendering trigger output daily.
- **RISK-04** — the grandfathered-breach deepening tolerance (`deepening_tolerance_pp`) reviewed and
  approved by the operator as a policy call, not a technical one.

## Next Steps

- Phase 05 (trigger-risk-engine) is now fully complete — all 12 plans have summaries.
- Phase 9 (LLM tier) is gated on TRIG-06 clearing 80%, which it currently does not. Revisit when a
  position gains `buy_zone`/`stop`/`targets` values, commodity data lands (DATA-15), or the book
  grows past three positions — any of which the calibration record identifies as likely to move the
  rate.
