---
phase: 26-mobile-push-delivery
plan: 04
subsystem: delivery
tags: [push, ntfy, telegram, notify, probe]
requires: [26-01]
provides:
  - engine/delivery (PhonePush, send, send_raw, build_ntfy_request, build_telegram_request, load_channel_record, channel_enabled)
  - notify_daily.to_phone, PHONE_PUSH_QUIET_DAYS, phone_send injectable in main
  - scripts/push_probe.py (--channel ntfy|telegram|both)
  - 26-PUSH-CHANNEL-RECORD.md (chosen_channel null)
key-files:
  created: [engine/delivery/__init__.py, engine/delivery/push.py, engine/delivery/record.py, scripts/push_probe.py, engine/tests/test_notify_phone.py, engine/tests/test_push_probe.py, .planning/phases/26-mobile-push-delivery/26-PUSH-CHANNEL-RECORD.md]
  modified: [scripts/notify_daily.py]
key-decisions:
  - "PHONE_PUSH_QUIET_DAYS=False: phone push only on action days and PARTIAL/FAILED (operator confirms in Plan 08)"
  - "Record guard fails closed: production send requires chosen channel with 2 passes on 2 distinct days; send_raw is probe-only, enforced by test"
requirements-completed: [DELIV-05, DELIV-06]
duration: 15min
completed: 2026-10-13
---

# Phase 26 Plan 04: Phone push path and probe tooling Summary

Headline-only phone push (counts, never tickers or error text) wired into notify_daily before the Mac alerter, inert until the D-07 channel record proves a channel; probe CLI bypasses the guard via probe-only `send_raw`.

## Tasks
1. engine.delivery package, record guard, empty record template: 54cd66d
2. to_phone and phone dispatch in notify_daily.main: 93b3048
3. push_probe.py CLI and tests: 7072e53

## Verification
test_push_probe, test_notify_phone, test_notify_daily all pass; ruff clean on touched files.

## Deviations from Plan
- ntfy JSON publish (POST to https://ntfy.sh/ with topic/title/message/click/priority) used from known ntfy API; the docs WebFetch was not re-run, so the header-fallback was not needed or exercised. Verify live in Plan 06 probe.
- `click` is omitted from the ntfy payload when click_url is None (rather than sent as null).
- The `state advance-plan` and `state update-progress` gsd-tools commands do not exist in this install; STATE position was not advanced by them.
- DELIV-06 was marked complete by tooling although only its code half is done; the operator evidence is Plan 06.

## Known Stubs
None. Record file `chosen_channel: null` is intentional until Plan 06.

## Self-Check: PASSED
