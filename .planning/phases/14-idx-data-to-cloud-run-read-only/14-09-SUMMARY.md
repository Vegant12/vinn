---
phase: 14-idx-data-to-cloud-run-read-only
plan: 09
subsystem: ops/cloud-run-availability-proof
tags: [CLOUD-07, precondition-gate, blocked]
requires:
  - 14-08 (idx-data OAuth-gated Cloud Run deployment)
provides:
  - "CLOUD-07 precondition-gate evaluation (BLOCKED, no ingress change made)"
affects:
  - RUNBOOK.md (no changes made in this run)
tech-stack:
  added: []
  patterns: []
key-files:
  created: []
  modified: []
decisions:
  - "Precondition gate for CLOUD-07's live-outage proof FAILED on both required conditions; per the plan's own written instructions, Task 1 stopped at step 1 without inducing the outage, without writing the RUNBOOK why-note, and without any file changes."
metrics:
  duration: "~10 minutes (gate evaluation only)"
  completed: 2026-09-28
---

# Phase 14 Plan 09: CLOUD-07 Live Outage Proof — Precondition Gate Summary

**One-liner:** Task 1's precondition gate for the induced-outage proof of CLOUD-07 failed on both required conditions (baseline run_log not OK, ihsg debug session unresolved) — execution stopped before any ingress change or file modification, per the plan's explicit "do NOT change ingress" instruction.

## What Happened

This plan (14-09) exists to prove CLOUD-07 (the daily pipeline's independence from Cloud Run
availability) live, by making the deployed `idx-data` Cloud Run service unreachable from the
internet for one full overnight launchd window and confirming `daily_engine.py` still writes a
normal `status=OK` row to `ledger/run_log.jsonl`.

Task 1's action step 1 is an explicit precondition gate that must PASS before any ingress change
is made. This run evaluated the gate with fresh reads and it FAILED.

### Precondition Gate Evaluation

**Condition (a): most recent weekday row in `ledger/run_log.jsonl` has `status: OK`**

FAILED. `ledger/run_log.jsonl` currently has 11 rows. The most recent row is:

```json
{"date":"2026-09-22","status":"FAILED","errors":["calendar: 2026-09-22 is outside the loaded range 2021-12-01..2026-09-16"]}
```

2026-09-22 is a Tuesday (weekday). The three most recent weekday rows before it are also FAILED
for the same reason (2026-09-21, 2026-09-18), and the rows before those are SKIPPED with the same
underlying `calendar: ... is outside the loaded range` error surfaced in `errors[0]`. No row newer
than 2026-09-22 exists in the ledger as of this run (2026-09-28).

**Condition (b): `.planning/debug/ihsg-topup-skips-refetch.md` is resolved, OR at least one OK row
exists dated after that session's last `updated:` date**

FAILED. The debug session's frontmatter (freshly read) is:

```yaml
status: awaiting_human_verify
updated: 2026-09-24T00:00:00+07:00
```

It has not been moved to `.planning/debug/resolved/` (confirmed: that directory has no
`ihsg-topup-skips-refetch.md` entry) and its frontmatter `status` is not `resolved`. No run_log
row of any status exists dated after 2026-09-22 — i.e. no OK row exists after the session's
2026-09-24 `updated:` date either (the ledger has nothing past 2026-09-22 at all).

The debug session's own "Reopened 2026-09-24" note explains why: an earlier fix (commit
`661ca3d`, "skip only when `_has_bar` is true") was correct and verified in isolation, but
production kept FAILING on 09-18, 09-21, 09-22 with the loaded calendar range stuck at
2026-09-16, because a second, independent root cause in a shared module was found live against
Neon and idx.co.id. That second defect is still open (`awaiting_human_verify`), and the ledger's
most recent row confirms it is still failing as of the last recorded run.

### Gate Result: FAILED

Both (a) and (b) failed. Per Task 1 step 1's exact instructions: **"If the gate FAILS, do NOT
change ingress."** and **"Do not attempt to fix the pipeline in this plan."**

Execution stopped at step 1. Steps 2 (why-note), 3 (timing check), and 4 (induce the outage) were
**not executed**. No `RUNBOOK.md` changes were made. No `scripts/deploy_cloud_run.py ingress
idx-data internal` command was run. The live production `idx-data` Cloud Run service was left
completely untouched — its ingress setting was neither read nor modified in this run, consistent
with never touching a component this plan has no permission to change while the gate is failing.

## Deviations from Plan

None — the plan's Task 1 step 1 precondition-gate logic was followed exactly as written,
including its explicit instruction not to attempt a pipeline fix and not to change ingress on
gate failure.

## Checkpoint Returned

This plan returns `checkpoint:decision`, per Task 1 step 1's required wording, adapted with the
live evidence gathered above:

> **CLOUD-07 blocked:** the baseline pipeline is not producing OK rows (2026-09-22: FAILED,
> "calendar: 2026-09-22 is outside the loaded range 2021-12-01..2026-09-16"). Options:
> (a) resolve the ihsg debug session (`.planning/debug/ihsg-topup-skips-refetch.md`,
> currently `status: awaiting_human_verify`) first, then resume this plan;
> (b) defer CLOUD-07 and mark the phase partially verified.

No further action was taken by this executor. Tasks 2 and 3 of 14-09-PLAN.md were not reached.

## Known Stubs

None — no code was written in this run.

## Threat Flags

None — no new surface introduced; this run made zero file or infrastructure changes.

## Self-Check: PASSED

- `.planning/debug/ihsg-topup-skips-refetch.md` — FOUND, frontmatter confirmed `status:
  awaiting_human_verify`, `updated: 2026-09-24T00:00:00+07:00`
- `.planning/debug/resolved/` — checked, no `ihsg-topup-skips-refetch.md` present
- `ledger/run_log.jsonl` last row — FOUND, `date: 2026-09-22`, `status: FAILED`
- `git status --short` — clean; no files created or modified in this run
- No commits were made in this run (there is nothing to commit — Task 1 stopped before any file
  change)
