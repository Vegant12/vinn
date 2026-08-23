---
phase: 07-scheduling-delivery-operations
plan: 04
subsystem: infra
tags: [github-actions, watchdog, dead-mans-switch, run-log, pydantic]

requires:
  - phase: 07-scheduling-delivery-operations
    provides: "plan 01's RunLogRow schema, run_log_store.read_run_log, and alert_gate.alert_reasons"
provides:
  - "engine/checks/watchdog_logic.py: pure watchdog_decision() + thin main() CLI"
  - ".github/workflows/daily-watchdog.yml: scheduled, secret-free, read-only external dead-man's switch"
affects: [phase-07-plan-06]

tech-stack:
  added: []
  patterns:
    - "GitHub Actions dead-man's switch: schedule: trigger + a thin uv-run CLI wrapping a pure, unit-tested decision function -- the YAML never contains business logic"
    - "Fail-closed CLI: a caught RunLogFormatError becomes a problem string, never a silent pass"

key-files:
  created:
    - engine/checks/watchdog_logic.py
    - engine/tests/test_watchdog_logic.py
    - .github/workflows/daily-watchdog.yml
  modified: []

key-decisions:
  - "watchdog_decision() delegates entirely to alert_gate.alert_reasons -- no second definition of D-07's alert conditions"
  - "18:35 WIB / 11:35 UTC cron, 80 minutes after the 17:15 WIB launchd trigger and off the hour boundary, to absorb GitHub schedule: jitter without false absence alerts"
  - "No issues: write, no secrets.*, no PAT -- the failing job itself is the alert"

requirements-completed: [OPS-04, OPS-05, OPS-06]

duration: 25min
completed: 2026-08-23
---

# Phase 07 Plan 04: External Dead-Man's Switch Summary

**A scheduled, secret-free GitHub Actions workflow that fails when today's run is missing, partial, failed, or hit a blocking data gap, by calling a pure unit-tested `watchdog_decision()` function.**

## Performance

- **Duration:** 25 min
- **Tasks:** 2
- **Files modified:** 3 (all created)

## Accomplishments
- `engine/checks/watchdog_logic.py` provides `watchdog_decision()` (pure), `today_wib()` (WIB calendar-date resolution), and `main()` (fail-closed CLI), mirroring `ruleset_lock.py`'s pure-function + `::error title=` shape.
- 13 unit tests cover OK/SKIPPED/PARTIAL/FAILED/blocking-gap/DEGRADED-only days, the two-problem FAILED+blocking_gap case, WIB date resolution across a UTC-midnight boundary, and the corrupt-log fail-closed path (`test_unparseable_log_fails_closed`).
- `.github/workflows/daily-watchdog.yml` runs Mon-Fri at 11:35 UTC (18:35 WIB), holds `contents: read` only, needs no PAT or secret, and invokes `uv run python -m engine.checks.watchdog_logic` exactly as `ci.yml` invokes `ruleset_lock`.

## Task Commits

1. **Task 1: engine/checks/watchdog_logic.py — the fail-closed decision core** - `cff9592` (feat)
2. **Task 2: .github/workflows/daily-watchdog.yml — the scheduled external switch** - `3784a4e` (feat)

**Plan metadata:** (this commit)

## Files Created/Modified
- `engine/checks/watchdog_logic.py` - `watchdog_decision()`, `today_wib()`, `main()` CLI
- `engine/tests/test_watchdog_logic.py` - 13 unit tests including the two explicitly required cases
- `.github/workflows/daily-watchdog.yml` - scheduled, read-only, secret-free workflow

## Decisions Made
- Followed the plan's exact module/workflow shape. The plan's own YAML-parse verify snippet (`d[True]['schedule']`) assumes PyYAML 1.1's `on:` -> boolean-`True`-key coercion; `ruamel.yaml`'s safe loader (the project's actual dependency) keeps `on` as the string key. Verified the workflow parses correctly using `d['on']` instead — this is a verify-script quirk in the plan text, not a defect in the shipped YAML. No file changes were needed; the workflow itself is correct GitHub Actions YAML.

## Deviations from Plan

None affecting shipped files - plan executed exactly as written. One test-script adjustment (see Decisions Made) was needed only to run the plan's own suggested verification command against `ruamel.yaml` rather than PyYAML.

## Issues Encountered
- `uv run pytest -q` (whole suite) has one pre-existing failure in `engine/tests/test_spike_idx_access.py` (already logged in `deferred-items.md` by plan 07-01) and `uv run ruff check engine/` has 6 pre-existing findings in Phase 6 test files (`test_brief_render.py`, `test_scorecard.py`) — none touch this plan's files. Logged to `.planning/phases/07-scheduling-delivery-operations/deferred-items.md` per the scope-boundary rule; `ruff check` and `mypy` are clean on all three files this plan created.

## User Setup Required
None - no external service configuration required. The workflow needs no secret. After merge, `gh workflow run daily-watchdog` via `workflow_dispatch` can exercise it on demand (end-to-end operator confirmation is plan 06's job).

## Next Phase Readiness
`engine.checks.watchdog_logic` and `.github/workflows/daily-watchdog.yml` are ready for plan 06's end-to-end operator verification pass. No blockers.

---
*Phase: 07-scheduling-delivery-operations*
*Completed: 2026-08-23*

## Self-Check: PASSED

All created files confirmed present on disk; commits `cff9592` and `3784a4e` confirmed in `git log`.
