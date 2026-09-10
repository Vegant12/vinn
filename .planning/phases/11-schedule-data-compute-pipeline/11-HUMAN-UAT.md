---
status: partial
phase: 11-schedule-data-compute-pipeline
source: [11-VERIFICATION.md]
started: 2026-09-10T14:35:00.000Z
updated: 2026-09-10T14:35:00.000Z
---

## Current Test

[awaiting human testing]

## Tests

### 1. Observe a live quiet-day notification (DELIV-02)
expected: On a real trading day with no fired triggers and no blocking gap, the scheduled run produces a notification titled "IDX Brief <date> — no change" with a self-contained message (tickers covered, "No triggers, no risk breaches. Nothing to do.", plus a graded-predictions count if any), no action buttons, requiring no tap or Acknowledge click. This has never actually fired live — 2026-09-10 (the one fully successful chain observed this phase) was an action day with 4 decisions. Do not simulate this by fabricating a quiet-day run_log row; it must be a genuine quiet trading day observed through the real schedule.
result: [pending]

### 2. Confirm the notification deep-link visibly opens the brief (DELIV-03)
expected: On an action day, clicking the notification's Acknowledge button should cause the corresponding `reports/daily/<date>.md` file to visibly open (e.g. in the default markdown viewer or editor), via `notify_daily.py`'s `open(1)` call. This executed mechanically on 2026-09-10 (the ack landed, which only happens after the same code path that calls `opener()`), but no one independently confirmed a window actually opened and displayed the brief.
result: [pending]

## Summary

total: 2
passed: 0
issues: 0
pending: 2
skipped: 0
blocked: 0

## Gaps
