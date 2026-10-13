---
phase: 26-mobile-push-delivery
plan: 05
subsystem: delivery
tags: [push, weekly, launchd, pydantic]
requires: [26-04]
provides:
  - scripts/notify_weekly.py (WeeklyPushInput, compose_weekly, main)
  - scripts/run_weekly_push.sh
  - launchd/com.idxresearch.weeklypush.plist (Saturday 08:05, not installed)
key-files:
  created: [scripts/notify_weekly.py, scripts/run_weekly_push.sh, launchd/com.idxresearch.weeklypush.plist, engine/tests/test_notify_weekly.py]
key-decisions:
  - "Phase 27 contract is reports/weekly/push-input.json (frozen, extra=forbid pydantic model); absent/malformed/stale/send-failure all return 0"
  - "Weekly push uses the guarded send only; test forbids send_raw"
requirements-completed: []
duration: 10min
completed: 2026-10-13
---

# Phase 26 Plan 05: Weekend push transport Summary

Combined digest+screener weekend push over a typed Phase 27 input contract, silent on quiet weeks, with a Saturday 08:05 launchd template and wrapper (installation deferred to Plan 08).

## Tasks
1. notify_weekly.py + tests: b61d81a
2. Saturday plist and wrapper: 2c41404

## Verification
test_notify_weekly and test_push_probe pass (37 tests); ruff clean; plutil -lint OK.

## Deviations from Plan
- [Rule 1] The first plist comment contained a literal `--`, invalid XML comment content that plutil tolerated but Python plistlib rejected; reworded.
- DELIV-07 deliberately NOT marked complete: live operator evidence is pending (Plan 08).
- The `state advance-plan`/`update-progress` gsd-tools commands do not exist in this install (as noted in 26-04); STATE position not advanced by them.

## Known gaps (accepted)
Quiet week indistinguishable from broken job until Phase 27 weekly watchdog; Saturday fire is late on next wake because pmset wakes weekdays only.

## Known Stubs
None.

## Self-Check: PASSED
