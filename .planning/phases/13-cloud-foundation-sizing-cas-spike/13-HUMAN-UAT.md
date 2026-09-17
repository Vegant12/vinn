---
status: partial
phase: 13-cloud-foundation-sizing-cas-spike
source: [13-VERIFICATION.md]
started: 2026-09-15T06:20:00+07:00
updated: 2026-09-17T09:15:00+07:00
---

## Current Test

[testing complete]

## Tests

### 1. First real post-flip nightly OK run against Neon
expected: On the next real trading day, `ledger/run_log.jsonl` shows a row with `status=OK` for a run against the now-Neon `IDX_POSTGRES_DSN`, with `duration_s` inside the agreed 900s whole-run ceiling. Today's forced attempt (2026-09-15) hit an unrelated, pre-existing calendar-staleness SKIP before any write occurred, so no post-flip OK run has been observed yet. The underlying wall-clock budget requirement (CLOUD-04) is independently satisfied by direct harness measurements against real Neon writes (warm 2.408s/60s ceiling, cold 5.480s & 5.189s/90s ceiling), so this is not a functional gap — it is a real-world observation the operator should confirm on the next successful run.
result: blocked
blocked_by: other
reason: "Re-checked ledger/run_log.jsonl on 2026-09-17: still no post-flip OK run. Last OK run (2026-09-10, 348s) predates the 2026-09-15 DSN flip. Entries since the flip are SKIPPED (2026-09-15) with no runs logged at all for 2026-09-16 or 2026-09-17. Root cause is unchanged from the original note: engine/etl/calendar.py's trading_days oracle raises CalendarRangeError for any date past the loaded max (stuck at 2026-09-14), by design (unloaded != closed). Something upstream (IHSG index-daily top-up) has not advanced the loaded range past 2026-09-14, so every run since the flip is blocked before it reaches Neon. This is an ETL freshness gap unrelated to the Neon cutover itself, and outside Phase 13's scope."

## Summary

total: 1
passed: 0
issues: 0
pending: 0
skipped: 0
blocked: 1

## Gaps
