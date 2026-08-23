---
phase: 07-scheduling-delivery-operations
plan: 01
subsystem: run-log / operational alerting
tags: [ops-02, ops-03, ops-05, ops-06, deliv-04, pydantic, ledger]
dependency-graph:
  requires: []
  provides:
    - engine/schema/run_log.py::RunLogRow
    - engine/schema/run_log.py::run_status
    - engine/ledger/run_log_store.py::read_run_log
    - engine/ledger/run_log_store.py::upsert_run_row
    - engine/ledger/run_log_store.py::write_ack
    - engine/checks/alert_gate.py::alert_reasons
  affects:
    - scripts/daily_engine.py (plan 04, future writer of run_log rows)
    - scripts/ack_callback.py (plan 04, future ack patcher)
    - engine/checks/watchdog_logic.py (plan 04, future consumer of alert_reasons)
tech-stack:
  added: []
  patterns:
    - "Pydantic BaseModel with extra=\"forbid\" + @model_validator(mode=\"after\") named _coherent, mirroring engine/schema/override.py"
    - "Un-frozen ConfigDict for a model with one mutate-once field, mirroring engine/schema/prediction.py"
    - "JSONL read/write with trailing-newline/blank-line/bad-JSON discipline, mirroring engine/ledger/store.py"
    - "Validate-first-write-second mutation guard so a refused patch leaves the file byte-identical"
    - "Pure function returning list[str] problems, mirroring engine/checks/ruleset_lock.py::verify_current"
key-files:
  created:
    - engine/schema/run_log.py
    - engine/ledger/run_log_store.py
    - engine/checks/alert_gate.py
    - engine/tests/test_run_log_schema.py
    - engine/tests/test_run_log_store.py
    - engine/tests/test_alert_gate.py
  modified:
    - ledger/README.md
decisions:
  - "RunLogRow is not frozen=True (mirrors PredictionRow) because ack_at is a single mutate-once field, not a fully immutable row"
  - "run_status() treats a no-op rerun (skipped=False, committed=False, errors=()) as OK, not FAILED -- a rerun that changed nothing is a clean no-op"
  - "alert_reasons treats a stale row for a different date the same as no row at all -- a stale row is not evidence today ran"
metrics:
  duration: "~35 minutes"
  completed: "2026-08-23"
---

# Phase 7 Plan 01: Run Log Schema, Store and Alert Gate Summary

Wave-0 foundation for Phase 7: `RunLogRow` (OPS-02's structured run record), its single
read/upsert/ack-patch path over `ledger/run_log.jsonl` (OPS-03 idempotency, DELIV-04 mutation
guard), and the pure `alert_reasons` D-07 gate that anchors alert volume to {no-run,
partial/failed, blocking-gap} and nothing else (OPS-06).

## What Was Built

### Task 1: `engine/schema/run_log.py`

`RunLogRow` (Pydantic v2, `extra="forbid"`, no `frozen=True`) records every OPS-02 fact: status,
timing (tz-aware `started_at`/`finished_at`/`ack_at`), tickers covered, decisions, token usage,
commit info and errors. Its `_coherent` validator enforces:

- timestamps must be tz-aware (Asia/Jakarta) before any ordering comparison runs (naive
  comparisons raise `TypeError` in Python, not `ValueError`, so the tz check is deliberately
  first in the validator)
- `finished_at >= started_at`
- a `PARTIAL`/`FAILED` row must carry at least one error string (OPS-05)
- `SKIPPED` requires a non-blank `skip_reason`; any other status forbids it
- `ack_at >= finished_at` when set (DELIV-04)

`run_status(*, skipped, committed, errors)` derives `SKIPPED`/`FAILED`/`PARTIAL`/`OK` from
`DailyRunOutcome`'s own fields, per the plan's verbatim derivation table -- including the
edge case that a no-op rerun (nothing skipped, nothing committed, no errors) is `OK`, not a
failure.

16 tests in `engine/tests/test_run_log_schema.py` cover the round-trip, every validator branch,
and every `run_status()` combination named in the plan's `<behavior>` block.

### Task 2: `engine/ledger/run_log_store.py`

Single read/write/patch path for `ledger/run_log.jsonl`, structurally copied from
`engine/ledger/store.py`:

- `read_run_log`: empty tuple for a missing file; `RunLogFormatError` naming the line number for
  a missing/duplicate trailing newline, a blank interior line, invalid JSON, or a schema
  violation.
- `upsert_run_row`: OPS-03's one-row-per-date guarantee. Replaces an existing row for the same
  `date`, carrying forward its `ack_at` if the incoming row's `ack_at` is `None`; otherwise
  inserts and re-sorts ascending by `date`. Returns `"appended"` or `"replaced"`.
- `write_ack`: validate-first-write-second, mirroring `write_graded_fields`. Refuses any patch
  key other than `ack_at`, any date with no existing row, or any row already carrying a non-null
  `ack_at` -- and in every refusal case the file on disk is left byte-identical (asserted in
  tests via `path.read_bytes()` captured before the failing call).

`ledger/README.md` gained a new `## \`run_log.jsonl\`` section (inserted before the existing
`## \`thesis_hash\`` section) stating the four facts required by the plan: JSONL/LF/UTF-8/sorted
format, `daily_engine.py` as sole writer, the `ack_at`-only mutate-once carve-out (vs.
`overrides.jsonl`'s no-mutation rule), and OPS-03's one-row-per-date guarantee.

14 tests in `engine/tests/test_run_log_store.py` cover every case in the plan's `<behavior>`
block, using `tmp_path` fixtures throughout.

### Task 3: `engine/checks/alert_gate.py`

`alert_reasons(row: RunLogRow | None, *, day: date) -> list[str]`, a pure function mirroring
`engine/checks/ruleset_lock.py::verify_current`'s "return list[str] problems" shape. Fires on
exactly three conditions and no others:

1. no row for `day` (or a row whose `date` differs from `day`, treated identically -- a stale
   row is not evidence today ran) -> `"OPS-04: no run_log row for ... did not run"`
2. `status in ("PARTIAL", "FAILED")` -> names the status and joins `row.errors`
3. `row.blocking_gap` -> `"BRIEF-09: ... hit a BLOCKING data gap"`

These two conditions are independent, not either/or -- a `FAILED` row with `blocking_gap=True`
returns two reasons. `SKIPPED` and `OK`-with-no-blocking-gap both return `[]`. The docstring
states explicitly that STRUCTURAL and DEGRADED gap tiers never reach this function (D-08: no new
tuning knob).

9 tests in `engine/tests/test_alert_gate.py`, including the plan-mandated
`test_degraded_only_day_does_not_alert`.

## Verification

- `uv run pytest engine/tests/test_run_log_schema.py engine/tests/test_run_log_store.py engine/tests/test_alert_gate.py -q` -- 39 passed
- `uv run ruff check engine/schema/run_log.py engine/ledger/run_log_store.py engine/checks/alert_gate.py engine/tests/test_run_log_schema.py engine/tests/test_run_log_store.py engine/tests/test_alert_gate.py` -- clean
- `uv run mypy engine/schema/run_log.py engine/ledger/run_log_store.py engine/checks/alert_gate.py` -- clean (strict mode)
- `uv run pytest -q` (full suite) -- all pre-existing tests still pass except one pre-existing, unrelated failure (see Deviations)
- `git status --porcelain ledger/run_log.jsonl` -- empty; the data file is NOT created by this plan, only schema/store/documented contract, as required

## Deviations from Plan

None in the three tasks' own code -- implemented as specified.

**One ordering fix during Task 1 TDD (not a deviation from spec, a bug caught by RED):** the
plan's validator pseudocode checks `finished_at < started_at` before the tz-awareness checks.
Comparing a naive and an aware `datetime` raises `TypeError`, not the intended `ValueError`, so
the tz-awareness checks were moved to run first in `_coherent`. This preserves every stated
validation message and behavior; it only fixes the internal ordering so a naive `started_at`
correctly raises `ValidationError` rather than crashing with an unrelated `TypeError`. Caught by
`test_naive_started_at_rejected` during RED, fixed before GREEN. [Rule 1 - Bug]

**Out-of-scope, deferred:** `engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`
fails in this environment. It is unrelated to any file this plan touches (IDX Cloudflare
spike-access resume logic) and was not investigated further per the scope boundary rule. Logged
in `.planning/phases/07-scheduling-delivery-operations/deferred-items.md`.

## Known Stubs

None. All three modules are fully implemented, pure, and exercised by passing tests. No UI or
downstream consumer wiring is in scope for this plan -- `scripts/daily_engine.py`,
`scripts/ack_callback.py` and `engine/checks/watchdog_logic.py` are explicitly plan 04's job per
the plan's own `<action>` note ("Do NOT add a `main()` here").

## Threat Flags

None. The plan's own `<threat_model>` block already covers every trust boundary and surface these
three files introduce (tampering on read/write, repudiation via `_coherent`, and the accepted
information-disclosure risk on `errors` strings); no new surface was added beyond what the plan
anticipated.

## Self-Check: PASSED

- `engine/schema/run_log.py` -- FOUND
- `engine/ledger/run_log_store.py` -- FOUND
- `engine/checks/alert_gate.py` -- FOUND
- `engine/tests/test_run_log_schema.py` -- FOUND
- `engine/tests/test_run_log_store.py` -- FOUND
- `engine/tests/test_alert_gate.py` -- FOUND
- `ledger/README.md` -- FOUND (modified, `run_log.jsonl` section present)
- commit `cdedddb` (Task 1) -- FOUND
- commit `1a1c7f9` (Task 2) -- FOUND
- commit `289beda` (Task 3) -- FOUND
