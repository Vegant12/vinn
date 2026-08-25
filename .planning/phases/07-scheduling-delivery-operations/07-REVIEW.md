---
phase: 07-scheduling-delivery-operations
reviewed: 2026-08-25T00:00:00Z
depth: standard
files_reviewed: 26
files_reviewed_list:
  - .github/workflows/daily-watchdog.yml
  - .gitignore
  - RUNBOOK.md
  - engine/checks/alert_gate.py
  - engine/checks/watchdog_logic.py
  - engine/ledger/run_log_store.py
  - engine/ops/__init__.py
  - engine/ops/heartbeat.py
  - engine/schema/run_log.py
  - engine/tests/test_ack_callback.py
  - engine/tests/test_alert_gate.py
  - engine/tests/test_daily_engine.py
  - engine/tests/test_daily_engine_idempotent.py
  - engine/tests/test_heartbeat.py
  - engine/tests/test_notify_daily.py
  - engine/tests/test_run_log_schema.py
  - engine/tests/test_run_log_store.py
  - engine/tests/test_settings.py
  - engine/tests/test_watchdog_logic.py
  - launchd/README.md
  - launchd/com.idxresearch.dailyengine.plist
  - ledger/README.md
  - scripts/ack_callback.py
  - scripts/daily_engine.py
  - scripts/notify_daily.py
  - scripts/run_daily.sh
findings:
  critical: 1
  warning: 3
  info: 2
  total: 6
status: issues_found
---

# Phase 7: Code Review Report

**Reviewed:** 2026-08-25T00:00:00Z
**Depth:** standard
**Files Reviewed:** 26
**Status:** issues_found

## Summary

Phase 7's scheduling/delivery/operations surface (`launchd`, the daily-watchdog Action,
`scripts/daily_engine.py`, `scripts/notify_daily.py`, `scripts/ack_callback.py`,
`engine/checks/{alert_gate,watchdog_logic}.py`, `engine/ledger/run_log_store.py`,
`engine/ops/heartbeat.py`, `engine/schema/run_log.py`) is well-tested (unit + integration) and
internally consistent — `alert_gate.py`'s three conditions match `RUNBOOK.md`'s alert-response
table verbatim, the run-log JSONL discipline mirrors `ledger/predictions.jsonl`'s established
conventions, and every mutation path (`upsert_run_row`, `write_ack`) is validate-first-write-second
as documented.

One finding is load-bearing enough to call out as Critical: **nothing in this codebase performs
`git push`.** `scripts/daily_engine.py` and `scripts/ack_callback.py` both make local commits only.
The OPS-04 dead-man's switch (`.github/workflows/daily-watchdog.yml`) runs `actions/checkout` against
the **remote** GitHub repository and reads `ledger/run_log.jsonl` from that checkout — it can only
ever see commits that have actually reached `origin`. As written, a completely healthy local run on
the operator's Mac is indistinguishable, from the watchdog's point of view, from a Mac that never
woke up: both leave the remote's `run_log.jsonl` unchanged, and the watchdog fires "OPS-04: no
run_log row" either way. `RUNBOOK.md`'s own "what a normal week looks like" section (five green
`daily-watchdog` runs) is only achievable if something pushes daily, and nothing in the reviewed
files does.

The remaining findings are three Warnings (a `--repo-root` argument that silently isn't forwarded to
the acknowledgement callback, a notification step that can block the pipeline for up to an hour per
date during a documented multi-date backfill, and a non-atomic write+commit sequence in the ack
callback) and two Info items (an unguarded CLI date parse, and a swallowed non-zero return code).

## Critical Issues

### CR-01: No step in the automation pipeline ever pushes to the remote — OPS-04's watchdog cannot see what it is supposed to watch

**File:** `scripts/daily_engine.py:337-368` (brief commit), `scripts/daily_engine.py:132-166`
(`_persist_run_log`'s ops commit), `scripts/ack_callback.py:64-76` (`commit_ack`),
`.github/workflows/daily-watchdog.yml:30-36` (checkout + read of the remote's `run_log.jsonl`)

**Issue:** `run_date()` in `scripts/daily_engine.py` makes a local `git commit` for the brief
(lines 343-368) and a second local commit for the run-log/heartbeat (`_persist_run_log`, lines
154-165). `scripts/ack_callback.py::commit_ack` (lines 64-76) makes a third kind of local commit
for `ack_at`. None of the three ever calls `git push`. A repo-wide search confirms the only
`git push` invocations anywhere in the codebase live in `.github/workflows/ci.yml` (CI's own
checkout semantics) and comments/docs that use "push" to mean the macOS *notification* push
(`DELIV-01: exactly one push per run` refers to `notify_daily.main`, not `git push` — see
`scripts/daily_engine.py:393`).

Meanwhile `.github/workflows/daily-watchdog.yml` runs `actions/checkout@v7` (line 30) — which
clones the **remote** default branch — and then runs `watchdog_logic.main()` against whatever
`ledger/run_log.jsonl` exists in that checkout. `engine/checks/watchdog_logic.py` and
`engine/ledger/run_log_store.py` have no network awareness at all; they only ever see what is on
disk in the workflow's checkout, i.e. what has already reached `origin`.

The consequence: as implemented, the local commits `daily_engine.py` and `ack_callback.py` make on
the operator's Mac never reach GitHub on their own. Every daily-watchdog run 80 minutes later would
see a `ledger/run_log.jsonl` that does not yet contain today's row (or contains a stale `ack_at`),
and would raise `OPS-04: no run_log row for <date>` regardless of whether the pipeline actually ran
cleanly — the exact false-negative/false-positive class of bug a dead-man's switch exists to avoid.
This also silently breaks DELIV-04 (`ack_callback.py`'s commit never becomes visible upstream) and
contradicts `RUNBOOK.md`'s own "what a normal week looks like" claim of "five green `daily-watchdog`
runs."

Corroborating evidence this is a gap rather than an intentional manual step: `engine/config.py`'s
`ssh_key_path`/`IDX_SSH_KEY_PATH` setting (documented in `RUNBOOK.md`'s OPS-08 settings table)
exists specifically for key-based git operations, but no code path in this phase's file set ever
uses it to push.

**Fix:** Add an explicit, failure-tolerant push step after each commit point, e.g. in
`scripts/daily_engine.py`:

```python
def _push(repo_root: Path, *, branch: str = "main") -> None:
    subprocess.run(
        ["git", "push", "origin", branch],
        cwd=repo_root, check=True, capture_output=True, text=True,
    )
```

Call it (wrapped in `step()`, like every other non-first stage) once after the brief commit and
once after `_persist_run_log`'s ops commit, and add the equivalent call at the end of
`scripts/ack_callback.py::main` after `commit_ack`. A push failure should still be recorded loudly
(it is precisely the condition that makes OPS-04 unreliable), for example by making `errors`
include `"push: <reason>"` and considering surfacing it as its own alert condition in
`engine/checks/alert_gate.py`, since a run that committed but never pushed is operationally
identical to a run that never happened, from the watchdog's perspective.

## Warnings

### WR-01: `notify_daily.py` doesn't forward `--repo-root` to the acknowledgement callback

**File:** `scripts/notify_daily.py:191`
**Issue:** `main()` reads `repo_root: Path = args.repo_root` (line 157) and uses it consistently
for `store` and `brief_path`, but the Acknowledge dispatch only calls:

```python
acker(["--date", day.isoformat()])
```

`_default_ack` (lines 116-119) forwards this argv straight into `ack_callback.main`, whose
`--repo-root` defaults to `Path(__file__).resolve().parents[1]` — i.e. the *installed location* of
`ack_callback.py`, not the `--repo-root` that was passed to `notify_daily.py`. In production, both
scripts live under the same repo's `scripts/` directory and `daily_engine.py` always passes its own
`REPO_ROOT`, so the two currently resolve to the same path and the bug is latent. But `--repo-root`
is a first-class, documented CLI parameter of `notify_daily.py` (used throughout its own test suite
with `tmp_path` scratch repos); the moment it is ever invoked with a non-default value, a real
"Acknowledge" click would write the ack commit to the wrong repository/file instead of the one the
notification was composed from.

**Fix:**

```python
acker(["--date", day.isoformat(), "--repo-root", str(repo_root)])
```

### WR-02: The blocking desktop notification can stall a multi-date backfill run for hours

**File:** `scripts/daily_engine.py:393-401` (notify step), `scripts/notify_daily.py:35` (`ACK_TIMEOUT_S = 3600`), `scripts/notify_daily.py:109-113` (`run_alerter`)

**Issue:** `run_date()`'s final step calls `notify_daily.main(...)` synchronously:

```python
step(
    "notify",
    lambda: notify_daily.main(["--date", day.isoformat(), "--repo-root", str(repo_root)]),
)
```

For any ACTION/PARTIAL/FAILED-day notification, `Notification.argv()` (notify_daily.py:49-63)
appends `--actions ...,--timeout 3600`, and `alerter` blocks for up to that hour waiting for a
click before `subprocess.run` (notify_daily.py:109-113) returns. `RunLogRow` code itself
acknowledges this: the `daily_repo`/`patched` fixtures in `engine/tests/test_daily_engine.py` and
`engine/tests/test_daily_engine_idempotent.py` explicitly monkeypatch `notify_daily.main` away,
with a comment noting an unmocked action-day row "confirmed by hanging the full suite."

`scripts/daily_engine.py::main()` iterates every date in a `--start`/`--end` range sequentially
(`RUNBOOK.md`'s documented "Backfill a range of briefs" workflow), calling `run_date` — and
therefore the blocking notify step — once per date, with no way to skip it for a range. A backfill
spanning several trading days that includes even one action/error day will stall the whole
invocation for up to an hour per such date, waiting on a desktop click that may not be physically
possible to give ten times in a row.

**Fix:** Suppress or make non-blocking the notify step when more than one date is being processed
(e.g. gate on `len(dates) > 1` in `main()`, or add a `--no-notify` flag threaded through
`run_date`), or drop the `--timeout`/`--actions` flags (and therefore the block) for any invocation
outside the single-date daily-schedule path.

### WR-03: `ack_callback.py`'s write and its commit are not atomic — a commit failure produces a stuck, un-retriable acknowledgment

**File:** `scripts/ack_callback.py:110-158` (`main`), `scripts/ack_callback.py:64-76` (`commit_ack`)
**Issue:** `main()` calls `acknowledge()` (which mutates `ledger/run_log.jsonl` on disk via
`run_log_store.write_ack`) and only afterward calls `commit_ack()`:

```python
try:
    acknowledge(store, day=day, ack_at=ack_at)
except (KeyError, ValueError, RunLogFormatError) as exc:
    print(str(exc), file=sys.stderr)
    return 1

if not args.no_commit:
    commit_ack(repo_root=repo_root, store=store, day=day, ack_at=ack_at)
```

`commit_ack` runs `git commit` with `check=True` and no surrounding `try/except`; if it raises
(e.g. a pre-commit hook rejects the commit, or git errors for any reason), the exception propagates
out of `main()` uncaught — an unhandled traceback rather than the clean `return 1` used for every
other failure path in this function. Worse, the file on disk has *already* been mutated by
`acknowledge()` before the commit was attempted, and `write_ack`'s own guard
(`row.ack_at is not None -> "already acknowledged"`, `engine/ledger/run_log_store.py:123-127`)
means a retry of `ack_callback.py --date <day>` after such a failure refuses to re-stamp — the
repository is left with an uncommitted, effectively stuck acknowledgment with no supported recovery
path other than manual git surgery.

**Fix:** Either wrap `commit_ack` in a `try/except` that reverts the on-disk mutation (e.g.
`git checkout -- <store>` or restoring the pre-mutation bytes) before returning a clean error code,
or make the guard tolerant of "mutated but uncommitted" state (e.g. check `git status --porcelain
<store>` before refusing to re-stamp when the working tree already carries the exact same `ack_at`
that was about to be written).

## Info

### IN-01: `watchdog_logic.main()` does not guard against a malformed CLI date argument

**File:** `engine/checks/watchdog_logic.py:39`
**Issue:** `day = dt.date.fromisoformat(argv[0]) if argv else today_wib()` raises an unhandled
`ValueError` (raw traceback) if `argv[0]` is not a valid ISO date, inconsistent with the rest of
this module's deliberate fail-closed-with-a-clear-message style (e.g. the `RunLogFormatError`
handling three lines below). Low practical risk since the workflow invokes this module with no
arguments (`.github/workflows/daily-watchdog.yml:36`), but the `[YYYY-MM-DD]` CLI form is
documented in the module's own docstring as a supported manual invocation.
**Fix:** Wrap the parse in a `try/except ValueError` and print a `::error title=watchdog::` line
naming the bad input, returning 1, matching the pattern already used for `RunLogFormatError`.

### IN-02: The `notify` step's non-zero return code is silently discarded

**File:** `scripts/daily_engine.py:248-253` (`step`), `scripts/daily_engine.py:398-401` (notify call)
**Issue:** `step()` only records a failure in `errors` when the wrapped callable *raises*:

```python
def step(name: str, fn: Callable[[], T]) -> T | None:
    try:
        return fn()
    except Exception as exc:
        errors.append(f"{name}: {exc}")
        return None
```

`notify_daily.main()` communicates some failures via return code rather than exception (e.g. "no
run-log row for `<date>`" or "could not read run log", both `return 1` in
`scripts/notify_daily.py`), and `step("notify", lambda: notify_daily.main([...]))`'s return value is
never inspected, so these failure modes never appear in `DailyRunOutcome.errors` or the persisted
`RunLogRow.errors`. In practice this specific return path is currently unreachable (the row notify
looks up was just written by the preceding run-log step), so this is a latent inconsistency rather
than an observed bug today.
**Fix:** Check the returned exit code and append to `errors` when non-zero, e.g.
`if step("notify", ...) != 0: errors.append("notify: non-zero exit")`, for symmetry with every other
step's error-visibility guarantee.

---

_Reviewed: 2026-08-25T00:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
