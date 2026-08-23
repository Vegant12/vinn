---
phase: 07-scheduling-delivery-operations
plan: 05
subsystem: delivery
tags: [notifications, alerter, deliv-01, deliv-02, deliv-03, deliv-04]
dependency-graph:
  requires: [07-02, 07-03]
  provides: [scripts/notify_daily.py, "one macOS push per daily run"]
  affects: [scripts/daily_engine.py]
tech-stack:
  added: []
  patterns:
    - "alerter (vjeantet/tap/alerter) as the only notification tool with a real per-button
       callback -- terminal-notifier 2.0 removed action buttons, osascript never had them"
    - "pure compose() / thin dispatch main() split, mirroring engine/checks pure-function +
       CLI-wrapper shape"
    - "step()-wrapped side effect in scripts/daily_engine.py, identical to every other
       non-first step in that file"
key-files:
  created:
    - scripts/notify_daily.py
    - engine/tests/test_notify_daily.py
  modified:
    - scripts/daily_engine.py
decisions:
  - "compose() derives everything from RunLogRow + an optional brief_path, with zero
     subprocess/clock dependency, so its 8 composition rules are testable without a real
     alerter binary anywhere in CI"
  - "main()'s ack callback is dispatched only on the exact string 'Acknowledge', matching
     ACK_ACTION -- every other alerter result (@TIMEOUT/@CLOSED/@CONTENTCLICKED, empty
     output) is treated as a measurable non-read rather than an error"
metrics:
  duration: "~35min"
  completed: "2026-08-23"
---

# Phase 07 Plan 05: Delivery transport (notify_daily.py) Summary

One macOS notification per trading-day run, composed purely from that day's committed
`ledger/run_log.jsonl` row and dispatched via `alerter` — self-contained on a quiet day, short
with a real Acknowledge button on an action day, and silent on a market holiday.

## What Was Built

**`scripts/notify_daily.py`** — the delivery transport for DELIV-01 through DELIV-04:

- `Notification` (frozen dataclass) with `.argv()` building a list argv for `alerter`, never a
  shell string (T-07-20's mitigation: an error string or ticker list embedded in `message` can
  never be interpreted as shell syntax because `subprocess.run` never sees `shell=True`).
- `compose(row, *, brief_path)` — pure. Implements exactly the composition rules the plan
  specified: `SKIPPED` → `None` (a holiday fires nothing); quiet `OK` day → self-contained
  message, no actions, no `open_url` (DELIV-02); `decisions > 0` or `blocking_gap` on an `OK`
  day → short message (asserted ≤120 chars in tests), `Acknowledge` action, `file://` deep link
  to the brief (DELIV-03); `PARTIAL`/`FAILED` → status in the title, first error truncated to 80
  chars, `Acknowledge` action (OPS-05: a broken run is never quieter than a quiet one).
- `run_alerter` — the one subprocess call site, `check=False` (a nonzero alerter exit is not
  this function's concern; only its stdout matters).
- `main(argv, *, run=None, ack=None)` — reads the day's row out of `ledger/run_log.jsonl`,
  composes its notification, dispatches it, and routes an `"Acknowledge"` result to
  `ack_callback.main` via `from scripts import ack_callback` (namespace-package import,
  confirmed working both under direct script execution and under pytest's
  `importlib.util.spec_from_file_location` loader). A missing `alerter` binary
  (`FileNotFoundError`) prints the `brew install vjeantet/tap/alerter` hint and returns 0 —
  never fails the pipeline (T-07-24).

**`scripts/daily_engine.py`** — one new `step("notify", ...)` call, immediately after the
existing `step("run-log", ...)` call and before `run_date`'s final `return`. Exactly one
dispatch site (`grep -c 'notify_daily.main' scripts/daily_engine.py` == 1), wrapped in the same
`step()` helper as every other non-first step, so a broken notifier is recorded in
`outcome.errors` (prefixed `"notify: "`) but never costs the day its committed brief.

**`engine/tests/test_notify_daily.py`** — 19 tests: 8 covering `compose`'s composition rules
(quiet/action/partial/failed/skipped/blocking-gap/purity), 1 covering `Notification.argv()`'s
list-argv shape, 6 covering `main`'s dispatch (acknowledge routing, non-action sentinels,
zero-invocation on SKIPPED, missing-alerter recovery, missing-row error, no-shell-string static
check), and 2 covering `daily_engine.py`'s wiring (exactly one call per run; a notify failure
does not lose the brief or the run-log row).

## Deviations from Plan

**1. [Rule 3 — blocking issue] `dataclass(frozen=True)` requires the module to be registered
in `sys.modules` before `exec_module`, when loaded via `importlib.util.spec_from_file_location`.**
- **Found during:** Task 1, first test run.
- **Issue:** Python's `dataclasses` module resolves `cls.__module__` through `sys.modules.get(...)`
  during class creation; a module loaded by file path but not yet registered in `sys.modules`
  fails with `AttributeError: 'NoneType' object has no attribute '__dict__'`.
- **Fix:** `sys.modules["notify_daily"] = nd` before `_spec.loader.exec_module(nd)` in the test
  loader, matching the pattern `test_daily_engine_idempotent.py` already uses for the same reason.
- **Files modified:** `engine/tests/test_notify_daily.py`.
- **Commit:** 4a47955

**2. [Rule 1 — bug] Two of the plan's own worked-example docstring comments contained the literal
string `shell=True`, which the plan's own acceptance criterion (`grep -q "shell=True" ... returns
NO match`) and a static test both forbid anywhere in the file.**
- **Found during:** Task 1, `test_main_argv_never_uses_shell_string`.
- **Issue:** The module and function docstrings explained the argv-safety property using the
  literal token `shell=True`, tripping the very check meant to prove it is never invoked that way.
- **Fix:** Reworded both docstrings to say "a shell string" instead of quoting the literal kwarg.
- **Files modified:** `scripts/notify_daily.py`.
- **Commit:** 4a47955

**3. [Rule 1 — bug] `list.append(...) or <value>` lambda idiom fails mypy strict
(`func-returns-value`) and one fixture lacked a return-type annotation, both inside the newly
added `engine/tests/test_notify_daily.py`, which strict mypy checks under `files = ["engine"]`.**
- **Found during:** Task 2, `uv run mypy engine/`.
- **Issue:** `run=lambda argv: calls.append(argv) or "Acknowledge"` is a common but mypy-flagged
  pattern (`list.append` returns `None`, and mypy considers using that return value a likely
  mistake); the `de` pytest fixture returning `importlib.util.module_from_spec(...)` had no
  return-type annotation, requiring a `type: ignore` that then became partially unused after
  other fixes.
- **Fix:** Replaced the lambda-with-`or`-trick with named helper functions (`_run`/`_ack`) that
  append then return explicitly; annotated the `de` fixture `-> types.ModuleType` and removed the
  `type: ignore` comments on both test functions using it.
- **Files modified:** `engine/tests/test_notify_daily.py`.
- **Commit:** ef2b7b4

## Issues Encountered

None beyond the deviations above.

## Deferred Issues

None new. Reconfirmed the three pre-existing, unrelated issues already tracked in
`.planning/phases/07-scheduling-delivery-operations/deferred-items.md` under prior plans (07-01,
07-02): `test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`'s pre-existing
failure, and pre-existing `ruff`/`mypy` findings in files this plan never touched. See the
"07-05" entry added to that file for the exact re-verification.

## Known Stubs

None. `compose`, `Notification`, and `main` are fully wired: `main` reads a real
`ledger/run_log.jsonl` row, `compose` derives a real notification body from it, and the
dispatch path calls the real `run_alerter` / `ack_callback.main` by default (only overridden by
injected fakes in tests).

## Threat Flags

None. All new surface (`run_alerter`'s subprocess call, the `alerter` stdout → ack dispatch,
the notification body's content) is exactly the surface the plan's own `<threat_model>`
(T-07-20 through T-07-24) already covers, and this plan implemented no additional endpoint, auth
path, file access pattern, or schema change beyond what that threat model anticipated.

## Verification

```
uv run pytest engine/tests/test_notify_daily.py engine/tests/test_daily_engine_idempotent.py -q
  -> 26 passed

uv run ruff check scripts/notify_daily.py scripts/daily_engine.py engine/tests/test_notify_daily.py
  -> All checks passed!

uv run mypy scripts/notify_daily.py
  -> Success: no issues found in 1 source file

uv run mypy engine/
  -> 4 pre-existing errors, none in files this plan touched (test_record_override.py,
     test_daily_engine.py) -- engine/tests/test_notify_daily.py contributes zero errors

grep -c 'notify_daily.main' scripts/daily_engine.py   -> 1
grep -n '"run-log"\|"notify"' scripts/daily_engine.py -> run-log at line 379, notify at line 399
```

## Self-Check

- `scripts/notify_daily.py` exists: FOUND
- `engine/tests/test_notify_daily.py` exists: FOUND
- `scripts/daily_engine.py` modified with one `step("notify", ...)` call: FOUND
- Commit `4a47955` present in `git log`: FOUND
- Commit `ef2b7b4` present in `git log`: FOUND

## Self-Check: PASSED
