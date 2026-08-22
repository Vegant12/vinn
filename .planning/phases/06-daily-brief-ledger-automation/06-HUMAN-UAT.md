---
status: partial
phase: 06-daily-brief-ledger-automation
source: [06-VERIFICATION.md]
started: 2026-08-22T09:00:00Z
updated: 2026-08-22T09:00:00Z
---

## Current Test

[awaiting human testing]

## Tests

### 1. Live end-to-end daily-engine run against the real repo
expected: Running `scripts/daily_engine.py --date <a real trading date>` (non-dry-run) against the real repository writes and commits a single markdown file to `reports/daily/{date}.md`, readable in about thirty seconds, with all seven standing sections rendering real data, and the commit lands in git history.
result: [pending]

### 2. LEDGER-04 grading against a realistic ledger
expected: With a live Postgres seeded with multi-year OHLCV history (not the ~200-day test fixture window), running the daily engine over a date where a real prediction in `ledger/predictions.jsonl` matures grades that prediction (`outcome.graded == 1`, `graded_at`/`outcome_px`/`raw_return`/`bench_return`/`alpha`/`hit` populated) and `reports/scorecard.md`'s "Graded (matured)" count increments.
result: [pending]

## Summary

total: 2
passed: 0
issues: 0
pending: 2
skipped: 0
blocked: 0

## Gaps

(none yet — pending human testing)
