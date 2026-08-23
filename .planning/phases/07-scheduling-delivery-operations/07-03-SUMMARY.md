---
phase: 07-scheduling-delivery-operations
plan: 03
subsystem: delivery-ack
tags: [deliv-04, run-log, cli, mutation-guard]
dependency-graph:
  requires:
    - engine/schema/run_log.py (RunLogRow, plan 07-01)
    - engine/ledger/run_log_store.py (write_ack/read_run_log, plan 07-01)
  provides:
    - scripts/ack_callback.py (acknowledge, main, commit_ack)
  affects:
    - scripts/notify_daily.py (plan 07-05 wires the Acknowledge button to this script)
tech-stack:
  added: []
  patterns:
    - "argparse-based CLI with an injectable now callable (record_override.py's read-parameter
       shape, applied to a clock instead of a stdin reader)"
    - "read-only pre-check that re-runs a Pydantic model_validator before delegating the actual
       mutation to the store's validate-first-write-second guard"
key-files:
  created:
    - scripts/ack_callback.py
    - engine/tests/test_ack_callback.py
  modified: []
decisions:
  - "write_ack's model_copy(update=...) does not re-run RunLogRow's validators (Pydantic v2
     model_copy never validates), so acknowledge() adds a read-only pre-check that re-validates
     the candidate row before delegating to write_ack -- restores the naive-ack_at and
     ack_at-before-finished_at refusals the plan's <behavior> section requires, without adding a
     second write path."
metrics:
  duration: ~35min
  completed: 2026-08-23
---

# Phase 07 Plan 03: DELIV-04 Acknowledgement Callback Summary

Built `scripts/ack_callback.py`, the write side of DELIV-04: a non-interactive CLI that stamps
`ack_at` on a run-log row and commits the one-line diff, callable from a macOS notification click
with no terminal attached.

## What Was Built

**`scripts/ack_callback.py`**
- `acknowledge(path, *, day, ack_at)` -- delegates the mutation allow-list, already-acked guard,
  and validate-first-write-second guarantee to `run_log_store.write_ack`. Adds one read-only
  pre-check (see Deviations) that re-runs `RunLogRow`'s coherence validator on the candidate row
  before any write occurs.
- `main(argv, *, now=None)` -- `--date` (ISO date), `--repo-root`, `--no-commit`, `--list`
  (prints the last 10 run-log rows, writes nothing), `--at` (explicit ISO-8601 timestamp,
  refuses a naive value rather than silently localising it). Return codes: `0` success, `1`
  refusal (unknown date / already acked / malformed log), `2` usage error (bad date, bad `--at`,
  `--list`+`--date` together, neither flag). Never reads stdin.
- `commit_ack` / `git` -- mirrors `scripts/record_override.py`'s subprocess-wrapper shape exactly;
  stages `ledger/run_log.jsonl` by relative path, never `git add -A`.

**`engine/tests/test_ack_callback.py`** -- 16 tests: the ack_at-only patch and its four refusal
paths (each asserting the file is byte-identical on disk), the CLI's success/refusal/usage-error
paths, the one-line `git diff --numstat` assertion, the `--list` output shape, and both `--at`
paths.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `write_ack`'s `model_copy(update=...)` does not re-validate the patched row**

- **Found during:** Task 1, while implementing the plan's literal one-line `acknowledge()` body.
- **Issue:** The plan's `<behavior>` section requires `acknowledge` to raise on a naive `ack_at`
  and on an `ack_at` earlier than `finished_at`, citing "the schema validator rejects it." But
  `run_log_store.write_ack` patches rows via `RunLogRow.model_copy(update=...)`, and Pydantic v2's
  `model_copy` deliberately does not re-run `model_validator`s. Left as the plan's literal
  one-liner, both refusal paths would silently pass through to disk instead of raising.
- **Fix:** `acknowledge()` reads the current rows, and if a row exists for the target date,
  constructs the candidate patched row and calls `RunLogRow.model_validate(candidate.model_dump(
  mode="json"))` as a read-only pre-check -- this re-triggers `_coherent`'s tz-awareness and
  `ack_at >= finished_at` checks before `write_ack` is ever invoked. No second write path is
  added; `write_ack` remains the only code path that opens the file for writing. `ValidationError`
  is a `ValueError` subclass, so the existing `except (KeyError, ValueError, RunLogFormatError)`
  in `main` catches it without change.
- **Files modified:** `scripts/ack_callback.py`
- **Commit:** `bbd2fe0`

### None Other

Everything else was implemented exactly as specified in the plan.

## Known Stubs

None -- no hardcoded empty values or placeholder text; the script has no data source to stub,
it patches a real file.

## Verification

- `uv run pytest engine/tests/test_ack_callback.py -q` -- 16 passed
- `uv run pytest -q` (full suite) -- green except one pre-existing, unrelated failure
  (`engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`, already
  logged in `deferred-items.md` by a sibling plan's executor; not touched, out of this plan's
  file scope)
- `uv run mypy scripts/ack_callback.py` -- clean, no `type: ignore`
- `uv run ruff check scripts/ack_callback.py engine/tests/test_ack_callback.py` -- clean
- All plan acceptance-criteria greps pass (verified individually for both tasks)

## Self-Check: PASSED

- FOUND: scripts/ack_callback.py
- FOUND: engine/tests/test_ack_callback.py
- FOUND commit bbd2fe0 in `git log --oneline --all`
- FOUND commit 5b58b28 in `git log --oneline --all`
