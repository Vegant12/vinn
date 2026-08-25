---
phase: 07-scheduling-delivery-operations
plan: 06
subsystem: ops
tags: [launchd, alerter, github-actions, ops-01, ops-04, deliv-04, checkpoint]
dependency-graph:
  requires: [07-02, 07-03, 07-04, 07-05]
  provides: ["observed evidence for launchd/pmset/alerter/GitHub Actions", "07-OPS-RECORD.md", "RUNBOOK.md alert-response procedures"]
  affects: [launchd/com.idxresearch.dailyengine.plist, scripts/notify_daily.py, scripts/run_daily.sh]
tech-stack:
  added: []
  patterns:
    - "launchd stdout/stderr must live on the boot volume when the repo is on an external drive -- posix_spawn refuses StandardOutPath/StandardErrorPath there even for a trusted binary"
    - "ProgramArguments should name the interpreter (/bin/sh) explicitly rather than relying on the script's own shebang, for a clearer launchd trust boundary"
    - "run_daily.sh self-checks `import engine` before exec, since it bypasses uv run's auto-sync by calling .venv/bin/python directly"
    - "alerter (vjeantet/tap, 26.5) is a Swift rewrite taking only double-dash long flags and exposing no click-to-open/URL flag -- the operator-visible 'tap to open' behavior has to be implemented by the caller (open(1) on Acknowledge), not delegated to alerter"
key-files:
  created:
    - .planning/phases/07-scheduling-delivery-operations/07-OPS-RECORD.md
  modified:
    - launchd/com.idxresearch.dailyengine.plist
    - RUNBOOK.md
    - scripts/notify_daily.py
    - scripts/run_daily.sh
    - engine/tests/test_notify_daily.py
    - engine/tests/test_daily_engine.py
    - engine/tests/test_daily_engine_idempotent.py
    - engine/tests/test_settings.py
decisions:
  - "Task 1's environment evidence (A1/A3, alerter, macOS version) was already committed (7fda565) from a prior session -- verified against its own acceptance criteria rather than redone"
  - "The Acknowledge-button check needed a synthetic RunLogRow (no real run had ever completed on this machine) -- constructed via the real engine.ledger.run_log_store.upsert_run_row API, not hand-written JSON, and explicitly documented as synthetic in 07-OPS-RECORD.md rather than presented as production data"
  - "main was pushed to GitHub for the first time during this plan (31 commits, including all of Phase 7) so daily-watchdog.yml could even be dispatched -- repo visibility (private) was confirmed first"
  - "Sleep/wake (check 5, optional) was not attempted by operator choice; recorded honestly as NOT ATTEMPTED rather than inferred, per the plan's explicit instruction not to mark checkpoint items complete on inference"
metrics:
  duration: "~3h (spans a paused/resumed session)"
  completed: "2026-08-25"
---

# Phase 07 Plan 06: Close the phase on observed evidence, not assumption — Summary

The four OS-level integrations that no unit test can exercise (`launchd` firing, `pmset` waking,
the `alerter` Acknowledge button, the GitHub Actions watchdog alert) were run for real on the
operator's machine. Three of the four passed only after real bugs found during the observation
were fixed; the fourth (sleep/wake) was skipped by operator choice. The checkpoint did exactly
what it was designed to do — surface failures that "everything is unit-tested" would have hidden.

## What Was Built

**`.planning/phases/07-scheduling-delivery-operations/07-OPS-RECORD.md`** — the observed-evidence
record: environment assumptions (Task 1, pre-existing), and a five-row "Observed integrations"
table covering launchd install, launchd firing, the Acknowledge button, the watchdog dispatch, and
sleep/wake, each with the actual failure encountered, root cause, and fix (or "not attempted").

**`RUNBOOK.md`** — three new sections directly after the existing Phase 7 scheduling section:
`## Phase 7 — alert response (OPS-04/05/06)` (the three D-07 conditions quoted verbatim from
`engine/checks/alert_gate.py`, so the two cannot drift apart), `## Phase 7 — what a normal week
looks like (OPS-06)` (the alert-fatigue tripwire), and `### Known limits (Phase 7)`. Also updated
the existing install instructions (step 3, step 6) for the external-volume log-path fix below.

**`launchd/com.idxresearch.dailyengine.plist`** — `ProgramArguments` now names `/bin/sh`
explicitly rather than the script path; `StandardOutPath`/`StandardErrorPath` use a new
`__LOG_DIR__` template token substituted to `$HOME/Library/Logs/idxresearch` at install time,
instead of `__REPO_ROOT__/logs`.

**`scripts/run_daily.sh`** — a defensive `import engine` check before `exec`, failing loudly with
the fix (`uv sync`) instead of a bare `ModuleNotFoundError` traceback.

**`scripts/notify_daily.py`** — `Notification.argv()` now emits double-dash flags (`--title`,
`--message`, `--actions`, `--timeout`) and never emits an `--open`/`-open` flag (the installed
`alerter` has neither); `main()` gained an injectable `opener` parameter (default: `open(1)` via
`subprocess.run`) invoked when the operator clicks Acknowledge and `open_url` is set.

**Test fixes**: `engine/tests/test_notify_daily.py` (double-dash assertions, two new tests for the
`opener` behavior); `engine/tests/test_daily_engine.py` and `test_daily_engine_idempotent.py`
(both now mock `notify_daily.main` in their shared fixture, closing a real hang); `test_settings.py`
(`_env_file=None` so the "defaults" test stops reading the real repo `.env`).

## Real Bugs Found and Fixed (the point of this checkpoint)

1. **Stale, root-owned duplicate LaunchAgent plist** at `/Library/LaunchAgents/` (wrong volume
   path, missing the trailing ` 1`) was shadowing the correct `~/Library/LaunchAgents/` copy —
   removed with the operator's `sudo`, correct copy re-bootstrapped.
2. **`launchd` refuses `StandardOutPath`/`StandardErrorPath` on this external SSD** —
   `posix_spawn` fails with exit 78 (`EX_CONFIG`, "Operation not permitted") even for `/bin/sh`,
   confirmed via isolated `/bin/echo` tests. Fixed by moving logs to the boot volume.
3. **`.venv`'s editable `engine` install was stale** — `run_daily.sh` invokes `.venv/bin/python`
   directly (bypassing `uv run`'s auto-sync), so it silently broke with `ModuleNotFoundError`.
4. **`Notification.argv()` used single-dash flags** the installed `alerter` (26.5, a Swift
   rewrite) rejects outright, per `alerter --help`. No notification was ever actually displayed.
5. **`alerter` has no `--open`/URL flag at all** — DELIV-03's "tap to open" had no mechanism to
   hang off; reworked so `main()` opens the brief itself via `open(1)` on Acknowledge.
6. **The full test suite hung indefinitely** once `alerter` was actually installed —
   `test_daily_engine.py`/`test_daily_engine_idempotent.py` never mocked `notify_daily.main`, so
   every action-day test call blocked on a real, unattended Acknowledge button.
7. **`main` had never been pushed to GitHub** — `daily-watchdog.yml` existed only locally (31
   commits ahead of `origin/main`), so `gh workflow list`/`gh workflow run` couldn't see it at all.
8. (Pre-existing, unrelated) `test_settings.py::test_postgres_and_raw_data_settings_default_safely`
   read the real repo `.env`'s `IDX_POSTGRES_DSN` instead of testing bare defaults.

## Observed Outcomes (see 07-OPS-RECORD.md for full detail)

| Check | Result |
|---|---|
| 1. Install the schedule | PASS (Task 1, pre-existing) |
| 2. `launchd` fires the pipeline | PASS after fixes 1–3; blocked only by a known, accepted Phase 3 data-staleness gap (Postgres loaded through 2026-07-31) |
| 3. Acknowledge button | PASS after fixes 4–5, using a synthetic run-log row (documented as such) |
| 4. Watchdog dispatch + forced failure + GitHub notification | PASS — dispatched run failed for a real reason (no run yet for the current WIB day), local forced check matched the expected `::error title=watchdog::` output, operator confirmed a real GitHub notification arrived |
| 5. Sleep/wake | NOT ATTEMPTED (operator choice) — the watchdog is the verified real safety net for a missed run, not `pmset repeat` |

## Deviations from Plan

**1. [Rule 1 — bug] Task 2's `<how-to-verify>` assumed a real run-log row would exist to test
Acknowledge against; none did (nothing had completed successfully on this machine).**
- **Found during:** Task 2, check 3.
- **Fix:** Constructed a synthetic `RunLogRow` via the real schema/store API, with the operator's
  explicit sign-off, and documented it clearly as synthetic rather than a real production run.
- **Files modified:** `ledger/run_log.jsonl` (data, not code).

**2. [Rule 3 — blocking issue] `daily-watchdog.yml` could not be dispatched at all — `main` had
never been pushed to GitHub.**
- **Found during:** Task 2, check 4.
- **Fix:** Confirmed repo visibility (private) first, then pushed `main` (31 commits) with the
  operator's explicit sign-off.
- **Files modified:** none (git history operation).

**3. [Rule 1 — bug] `Notification.argv()`'s single-dash flags and reliance on a nonexistent
`alerter --open` flag were both latent bugs invisible to every existing unit test, since those
tests inject a fake `run`/`ack` callable and never invoke the real binary.**
- **Found during:** Task 2, check 3 (direct `alerter --help` inspection after the notification
  failed to display).
- **Fix:** Double-dash flags; `open_url` handled by a new injectable `opener` parameter in
  `main()`, defaulting to `open(1)`.
- **Files modified:** `scripts/notify_daily.py`, `engine/tests/test_notify_daily.py`.

**4. [Rule 1 — bug] The full test suite would hang indefinitely (or spam real notifications)
whenever both Postgres and `alerter` were available locally, because two integration/idempotency
test files never mocked `notify_daily.main`.**
- **Found during:** running `uv run pytest -q` as part of Task 3's verification, after `alerter`
  was installed (Task 1) and Postgres was started (to unblock check 2).
- **Fix:** Mocked `notify_daily.main` in both files' shared fixtures (`daily_repo`, `patched`).
- **Files modified:** `engine/tests/test_daily_engine.py`, `engine/tests/test_daily_engine_idempotent.py`.

**5. [Rule 1 — bug, pre-existing/unrelated] `test_settings.py`'s "defaults" test read the real
`.env` file instead of testing bare `Settings()` defaults.**
- **Found during:** the same full-suite run above.
- **Fix:** `Settings(_env_file=None, ...)`.
- **Files modified:** `engine/tests/test_settings.py`.

## Issues Encountered

The `launchd` external-volume `EX_CONFIG` failure (deviation/bug #2 above) took the most
diagnosis: three isolated test LaunchAgents (`com.idxresearch.testisolate`) were used to bisect
the failure to `StandardOutPath`/`StandardErrorPath` specifically, ruling out the executed
program's trust level and the `WorkingDirectory` location as causes. All test-isolate artifacts
were removed after use.

## Deferred Issues

- The Phase 3 market-data staleness gap (loaded through 2026-07-31) is out of Phase 7 scope and
  is tracked as an open item in `07-OPS-RECORD.md`, not fixed here.
- Sleep/wake (check 5) remains unexercised; recorded honestly rather than assumed.
- Pre-existing, unrelated mypy findings in `engine/tests/test_daily_engine.py:329-333` and
  `engine/tests/test_record_override.py:275` (confirmed via `git blame` to predate this plan)
  were left untouched.

## Known Stubs

None.

## Threat Flags

None beyond what 07-06-PLAN.md's own threat model already covers (T-07-25..28) — this plan
implemented no new endpoint, auth path, or schema change; it exercised and repaired existing
surface.

## Verification

```
uv run pytest -q
  -> full suite green (1 pre-confirmed syrupy false-positive line, not a real failure)

uv run ruff check scripts/notify_daily.py engine/tests/test_notify_daily.py
  engine/tests/test_daily_engine.py engine/tests/test_daily_engine_idempotent.py
  engine/tests/test_settings.py
  -> All checks passed!

uv run mypy scripts/notify_daily.py engine/
  -> 4 pre-existing errors, none in files this plan touched (confirmed via git blame,
     predate this plan)

which alerter && alerter -help | grep -- "-actions"        -> present, --actions supported
launchctl print gui/$(id -u)/com.idxresearch.dailyengine   -> loaded, 5 calendar intervals
pmset -g sched                                              -> repeating wake at 17:10 weekdays
gh run list --workflow daily-watchdog --limit 3             -> has executed (completed/failure,
                                                                 for the honest reason recorded above)
grep -q "Known limits (Phase 7)" RUNBOOK.md                 -> found
grep -c "^| " <Observed integrations section>               -> 6 (header + 5 rows)
```

## Self-Check

- `.planning/phases/07-scheduling-delivery-operations/07-OPS-RECORD.md` contains "launchd": FOUND
- `RUNBOOK.md` contains "Phase 7 — alert response": FOUND
- `RUNBOOK.md` contains "Known limits (Phase 7)": FOUND
- `RUNBOOK.md` links to `engine/checks/alert_gate.py`'s three D-07 conditions: FOUND
- Commit `1807823` (fix: three real bugs) present in `git log`: FOUND
- Commit `378d831` (docs: check-4 evidence) present in `git log`: FOUND
- Commit `e127bb6` (docs: check-5 not attempted) present in `git log`: FOUND
- Commit `700a343` (docs: RUNBOOK alert-response sections) present in `git log`: FOUND
- `daily-watchdog` present in `gh workflow list`: FOUND

## Self-Check: PASSED
