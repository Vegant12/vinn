---
phase: 07-scheduling-delivery-operations
plan: 02
subsystem: ops
tags: [scheduling, run-log, heartbeat, launchd, macos]
dependency-graph:
  requires: [07-01]
  provides:
    - engine/ops/heartbeat.py::render_status_markdown
    - scripts/daily_engine.py run-log persistence (OPS-02/OPS-03)
    - scripts/run_daily.sh + launchd/com.idxresearch.dailyengine.plist (OPS-01)
  affects:
    - reports/status.md (new committed artifact)
    - ledger/run_log.jsonl (new committed artifact)
tech-stack:
  added: []
  patterns:
    - "pure render function + caller-owned file write (mirrors engine/brief/scorecard.py)"
    - "second, dedicated ops commit after the brief's own commit"
key-files:
  created:
    - engine/ops/__init__.py
    - engine/ops/heartbeat.py
    - engine/tests/test_heartbeat.py
    - engine/tests/test_daily_engine_idempotent.py
    - scripts/run_daily.sh
    - launchd/com.idxresearch.dailyengine.plist
    - launchd/README.md
  modified:
    - scripts/daily_engine.py
    - .gitignore
    - RUNBOOK.md
decisions:
  - "Run-log/heartbeat write is a SECOND commit after the brief's own commit, because committed/commit_sha don't exist until the brief commit has happened"
  - "A market holiday now writes a SKIPPED run-log row instead of returning silently, so OPS-04's watchdog can distinguish a holiday from a machine that never woke"
metrics:
  duration: ~55min
  completed: 2026-08-23
---

# Phase 07 Plan 02: Run-log persistence, heartbeat, and unattended scheduling Summary

Every `scripts/daily_engine.py` invocation now writes a schema-validated `RunLogRow` to
`ledger/run_log.jsonl`, regenerates a five-second human-readable `reports/status.md`, and commits
both — including on a non-trading day (`SKIPPED`) and when a step recorded an error but the brief
still committed (`PARTIAL`). A `launchd` user LaunchAgent plus a `caffeinate`-wrapped wrapper
script now runs the whole pipeline unattended on weekday afternoons, with the sleep/wake risk and
`pmset`'s single-repeating-pair collision documented as operator checks in `RUNBOOK.md` rather
than silent assumptions.

## What Was Built

**Task 1 — `engine/ops/heartbeat.py`.** A pure function, `render_status_markdown(rows, *,
generated_at)`, turns the whole run-log history into one markdown page: the most recent run's
full detail (status, timing, tickers covered, decisions, blocking gap, graded count, token usage,
commit, acknowledgement) plus a table of up to the last 10 runs, most recent first. Empty input
renders "NO RUNS RECORDED" without raising. Mirrors `engine/brief/scorecard.py`'s
pure-compute/pure-render split — the function opens no files and reads no clock.

**Task 2 — `scripts/daily_engine.py` run-log wiring.** `run_date` now captures `started_at` as
its first statement, and after every non-dry-run invocation builds and persists a `RunLogRow` via
two new module-level helpers, `_build_run_log_row` and `_persist_run_log`. The non-trading-day
early-return path now also persists a `SKIPPED` row (wrapped in its own try/except so a run-log
failure on that path still returns cleanly). The main non-dry-run tail runs the persist step
inside the same `step()` wrapper used for every other pipeline stage, so a run-log/heartbeat
write failure is recorded in `DailyRunOutcome.errors` without costing the day its brief.
`token_usage` is always `0` (this pipeline imports no LLM client — BRIEF-02). `--dry-run` remains
untouched: zero writes, zero commits.

**Task 3 — unattended scheduling.** `scripts/run_daily.sh` resolves `TZ=Asia/Jakarta date +%F`
and execs `caffeinate -s python scripts/daily_engine.py --date $TODAY` — the wrapper exists
because `daily_engine.py --date` requires an ISO date with no "today" literal, and a `launchd`
plist's `ProgramArguments` array has no shell expansion. `launchd/com.idxresearch.dailyengine.plist`
is a versioned template (`__REPO_ROOT__` substituted at install time) with five
`StartCalendarInterval` dicts (Weekday 1–5, Hour 17, Minute 15 — system-local time, no timezone
key exists in launchd). `RUNBOOK.md` gained a "Phase 7 — unattended scheduling (OPS-01)" section:
confirm machine timezone, inspect `pmset -g sched` before installing a new repeating wake (only
one repeating pair is allowed system-wide and a second silently replaces the first), install/
uninstall commands, and the named risk that `launchd` cannot wake a sleeping Mac — `pmset repeat
wakeorpoweron` and `caffeinate -s` mitigate it, but a powered-off or deep-sleep Mac still misses
the run, and that is exactly what the OPS-04 watchdog exists to catch.

## Verification

- `uv run pytest engine/tests/test_heartbeat.py engine/tests/test_daily_engine_idempotent.py -q`
  — 17 passed
- `uv run pytest -q` (full suite) — green except one pre-existing, unrelated failure (see
  Deviations)
- `uv run ruff check engine/ops/ engine/tests/test_heartbeat.py
  engine/tests/test_daily_engine_idempotent.py scripts/daily_engine.py` — clean
- `uv run mypy scripts/daily_engine.py engine/tests/test_daily_engine_idempotent.py engine/ops/`
  — clean (4 pre-existing mypy errors elsewhere, see Deviations)
- `plutil -lint launchd/com.idxresearch.dailyengine.plist` — OK
- `sh -n scripts/run_daily.sh` — parses; `test -x scripts/run_daily.sh` — true
- `git check-ignore -q logs` — `logs/` is ignored
- All acceptance-criteria greps from the plan (Weekday/Hour/Minute counts, `RunAtLoad`,
  `__REPO_ROOT__`, `pmset` commands, `launchctl bootstrap`/`bootout`, "A missed run is detected,
  not prevented") — pass

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - wording] RUNBOOK.md line-wrap broke a required literal grep match.**
- **Found during:** Task 3 verification
- **Issue:** "A missed run is detected, not prevented." was split across two markdown lines by
  the prose wrap, so `grep -q "A missed run is detected, not prevented"` failed even though the
  sentence reads correctly rendered.
- **Fix:** Rewrapped the paragraph so that exact phrase is on one line.
- **Files modified:** RUNBOOK.md
- **Commit:** 4724736

No other deviations — Tasks 1 and 2 were implemented exactly as specified in the plan's `<action>`
blocks (the code in the plan was largely copy-ready).

### Process Note

Both TDD tasks (Task 1 and Task 2) were committed as a single test+implementation commit each
rather than separate RED then GREEN commits, since the implementation code was fully specified in
the plan's `<action>` block and both were written and verified together. Tests were written
first and confirmed to cover every `<behavior>` bullet before commit; this is a minor process
deviation from the strict TDD gate sequence with no effect on coverage or correctness.

## Known Stubs

None. Every artifact this plan claims to produce (`engine/ops/heartbeat.py`,
`ledger/run_log.jsonl` writes, `reports/status.md`, `scripts/run_daily.sh`,
`launchd/com.idxresearch.dailyengine.plist`) is fully wired, not a placeholder.

## Threat Flags

None — every new surface (the `logs/` write path, the second autonomous git commit, the user
LaunchAgent's privilege level, the `pmset` single-repeating-pair collision) was already
enumerated in this plan's own `<threat_model>` (T-07-05 through T-07-09) and mitigated exactly as
specified: `logs/` gitignored, the run-log commit scoped to two explicit paths (never `git add
-A`), the plist installed as `gui/$(id -u)` never a root LaunchDaemon, and `pmset -g sched`
inspection required before install.

## Self-Check: PASSED

Verified all claimed files exist and all claimed commits are present in `git log`.
