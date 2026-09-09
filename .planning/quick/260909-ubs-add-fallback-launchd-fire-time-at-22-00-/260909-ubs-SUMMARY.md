---
phase: quick-260909-ubs
plan: 01
subsystem: ops-scheduling
tags: [launchd, ops-04, ops-01, daily_engine, watchdog, idempotency]
requires: []
provides:
  - "run_date skip_if_complete guard (scripts/daily_engine.py)"
  - "22:00 WIB fallback launchd fire (launchd/com.idxresearch.dailyengine.plist)"
  - "watchdog cutoff realigned to 23:20 WIB (.github/workflows/daily-watchdog.yml)"
affects:
  - scripts/daily_engine.py
  - engine/tests/test_daily_engine_idempotent.py
  - launchd/com.idxresearch.dailyengine.plist
  - .github/workflows/daily-watchdog.yml
  - engine/checks/watchdog_logic.py
  - RUNBOOK.md
tech-stack:
  added: []
  patterns:
    - "narrow scheduling-shape guard resolved by a pure function + CLI escape hatch (--force), mirroring _resolve_ingest"
key-files:
  created: []
  modified:
    - scripts/daily_engine.py
    - engine/tests/test_daily_engine_idempotent.py
    - launchd/com.idxresearch.dailyengine.plist
    - .github/workflows/daily-watchdog.yml
    - engine/checks/watchdog_logic.py
    - RUNBOOK.md
decisions:
  - "Add a second 22:00 WIB fallback fire instead of guessing a fourth fixed time -- three real observations (17:15 x2, then 20:00) each showed the IHSG chart unpublished at whatever hour was chosen"
  - "Build run_date's skip_if_complete guard as a prerequisite, not optional -- without it a second same-day fire would re-commit, re-notify (DELIV-01 violation), and re-spend LLM tokens on an already-OK day"
  - "Watchdog cutoff moves to 20 16 * * 1-5 (23:20 WIB), 80 minutes behind the LATER fire, not the earlier one"
metrics:
  duration: "~45min"
  completed: "2026-09-09"
---

# Quick Task 260909-ubs: Add 22:00 WIB fallback launchd fire Summary

Added a `run_date` early-exit guard (`skip_if_complete`) that makes a repeat same-day launchd
fire safe, then added a second 22:00 WIB fallback fire alongside the existing 20:00 WIB primary,
realigned the OPS-04 watchdog cutoff behind it, reinstalled the live agent, and updated
RUNBOOK.md throughout.

## 1. Investigation result (headline finding)

`run_date` had **no already-done guard** before this task. Read end to end
(`scripts/daily_engine.py` lines 607-983 at plan time), its only early exits were `dry_run`, the
calendar trading-day gate, and `_commit_brief`'s `git diff --cached --quiet` check. Nothing read
`ledger/run_log.jsonl` to ask "has this date already completed?" before doing work.

Consequences of adding a second same-day fire WITHOUT a guard, each verified against the code
before the fix:

- **A second brief commit, not a no-op.** `engine/brief/render.py:67` emits
  `generated_at: {inputs.generated_at.isoformat(...)}` into the brief frontmatter, resolved from
  `dt.datetime.now(JAKARTA_TZ)` on the production path (no explicit `generated_at` is passed by
  `run_daily.sh`). Two fires two hours apart write byte-different files, so
  `git diff --cached --quiet` (`scripts/daily_engine.py`, `_commit_brief`) returns non-zero and a
  SECOND `brief(BRIEF-01)` commit lands for the same date.
- **A second notification -- a DELIV-01 violation.** `run_date` called `notify_daily.main`
  unconditionally (subject to the `notify` flag only). `notify_daily.compose` returns `None`
  **only** for a `SKIPPED` row; an OK/ACTION row re-composes and re-fires the desktop banner.
- **The second banner's Acknowledge button would raise.**
  `engine/ledger/run_log_store.py::write_ack` raises when `row.ack_at is not None`. An operator
  who acknowledged the 20:00 banner and then clicked Acknowledge on a 22:00 banner would hit that
  raise.
- **Real token spend, twice.** `_llm_analysis_step`'s only gate is "no unmuted triggers", not
  "already analysed today" -- a re-run on a day with fired triggers would re-dispatch analyst
  subprocesses.

**The guard was therefore added, not skipped.** `run_date` gains a keyword-only
`skip_if_complete: bool = False` parameter. Its trigger condition and four deliberate
restrictions:

1. **Trigger:** when True and `day`'s `ledger/run_log.jsonl` row already has `status == "OK"`.
2. **No writes.** Returns `_empty_outcome(...)` immediately -- before the `if ingest:` pre-gate,
   so no network call, no commit, no `_persist_run_log` call (which would otherwise upsert a
   SKIPPED row over the real OK row and destroy the record OPS-04 reads).
3. **OK-only.** SKIPPED, PARTIAL and FAILED rows fall through and re-run in full -- that retry IS
   the entire point of the 22:00 fallback fire; 2026-09-09's row is SKIPPED, and a guard that
   refused to retry it would defeat the whole task.
4. **Fails OPEN.** If `read_run_log` raises, the guard proceeds with the full run rather than
   skipping the day (`watchdog_logic.py` already fails CLOSED on a corrupt log and alerts; a
   guard that ALSO refused to run would turn one alert into a silently missing brief).
5. **`--force`** is the explicit CLI escape hatch, resolved via `_resolve_skip_if_complete`
   independently of `--ingest`.

Tests added in `engine/tests/test_daily_engine_idempotent.py` prove: an OK re-run makes no
commit, sends no notification, and never reaches `_data_step_ihsg`, leaving the existing run-log
row byte-identical; SKIPPED/PARTIAL/FAILED re-runs proceed in full and notify; the default
(`skip_if_complete=False`) leaves every pre-existing caller's behaviour unchanged.

## 2. What tonight tests

The 22:00 WIB fire on 2026-09-09 is the **first real exercise of both the fallback and the
guard**. Two expected outcomes:

- **An OK row replaces the 20:00 SKIPPED row** -- the chart published between 20:00 and 22:00,
  consistent with the ~21:47 WIB manual-availability observation that motivated this task.
- **A second SKIPPED row** -- the chart is still unpublished at 22:00. If this happens, the
  publish window extends past 21:47 on at least some days, and the next lever is a third fire or
  an early-morning next-day run, **not another single-time guess** (that pattern has already
  failed three times: 17:15 x2, then 20:00).

## 3. Unclosed residual risk (stated plainly)

The Mac can idle-sleep between the 20:00 run finishing and the 22:00 fire. `pmset repeat` allows
exactly **one** system-wide repeating wake pair, already spent on the 19:55 wake for the 20:00
primary fire -- a second ~21:55 wake cannot be added alongside it. `caffeinate -s` inside
`run_daily.sh` only covers each invocation's own duration, not the gap between the two. **If the
Mac sleeps in that window, `launchd` defers the 22:00 fire to the next wake -- 19:55 the
FOLLOWING day -- by which point `run_daily.sh` computes a different `$TODAY`, so the fallback
silently does not happen for today.** This is not closable within this task's scope.

Operator mitigation, stated in RUNBOOK.md's Phase 7 step 4 and the Phase 7 known-limits table:
keep the Mac on mains power with automatic sleep disabled from 19:55 through 22:00. OPS-04
detects the resulting absence either way, but does not prevent it.

## 4. Watchdog realignment (required consequence)

Leaving the cron at 21:20 WIB (`20 14 * * 1-5`) would have false-alerted on exactly the days the
fallback rescues -- the cutoff would fire 40 minutes BEFORE the 22:00 fallback even ran. Moved to
`20 16 * * 1-5` (23:20 WIB), 80 minutes behind the LATER of the two daily fires, matching the
existing off-the-hour-boundary reasoning (07-RESEARCH.md Pitfall 4). `watchdog_logic.py`'s
`today_wib` docstring updated to name 23:20 WIB / 16:20 UTC; its logic (`watchdog_decision`,
`today_wib`) is byte-identical apart from that one docstring line.

## 5. No operator action outstanding this time

`pmset -g sched` already reports:

```
Repeating power events:
  wakepoweron at 7:55PM weekdays only
```

This stays correct because the wake time tracks the **earliest** fire (20:00 WIB), which is
unchanged. **No `sudo pmset` command was run** -- the operator does not need to do anything for
this task. Stated explicitly so the operator does not re-run `sudo pmset` unnecessarily.

## 6. Verified evidence

**`launchctl print gui/501/com.idxresearch.dailyengine`** (after reinstall) shows ten
`calendarinterval` descriptors:

```
Weekday 1: Hour 20, Hour 22
Weekday 2: Hour 20, Hour 22
Weekday 3: Hour 20, Hour 22
Weekday 4: Hour 20, Hour 22
Weekday 5: Hour 20, Hour 22
```

All ten carry `"Minute" => 0` explicitly. `grep -q "__"` on the installed file found no
unsubstituted token; the `EnvironmentVariables` PATH begins with
`/Users/hovegant/.local/bin` (a real `uv` directory, confirmed via `which uv` before the `sed`).
`pmset -g sched` still reports `wakepoweron at 7:55PM weekdays only`. The agent was **NOT**
kickstarted -- tonight's 22:00 fire is the first real test.

**`grep -n "17:15" RUNBOOK.md` residue (Task 2 item D8):** two occurrences survive, both inside
the Phase 11 "A late IHSG chart publication looks like a market holiday" known-limit bullet:

```
470:  SKIPPED row at the then-current 17:15 WIB fire time because `index_daily` had no row for
474:  data fault. As a result the schedule was moved from 17:15 to 20:00 WIB -- and on 2026-09-09
```

These are **kept intentionally**, per the plan's own item D5 instruction to "keep the two-night
17:15 evidence intact" while extending it with the third (2026-09-09) data point. This is the
"survivors" case the plan's item D8 anticipated ("If any survive, report them in the SUMMARY
rather than silently rewriting prose outside this scope"), reported here rather than deleted. A
third occurrence, in the old Phase 7 step 3 "provisional first estimate" paragraph, was
deliberately replaced with the two-fire description as instructed and no longer contains "17:15".

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed a pre-existing XML-comment syntax bug in `launchd/com.idxresearch.dailyengine.plist`**

- **Found during:** Task 2, running the plan's own verification command
  (`plistlib.load(open('launchd/com.idxresearch.dailyengine.plist','rb'))`).
- **Issue:** The versioned plist's header `<!-- ... -->` comment contained literal `--`
  (double-hyphen) sequences throughout (e.g. `"...target -- exit 78..."`), which is invalid
  inside an XML comment per the XML 1.0 spec. Python's `plistlib` (backed by `expat`) refuses to
  parse this and raises `ExpatError: not well-formed (invalid token)`. Confirmed this predates
  this task by checking out `HEAD`'s version of the file and reproducing the same error --
  `launchd`'s own parser (`CFPropertyList`) is apparently more tolerant, since the file has been
  installed and running in production since quick task 260904-d60, but the plan's own automated
  verification for Task 2 depends on `plistlib` succeeding.
- **Fix:** Replaced every ` -- ` sequence inside the comment body with an em dash (`—`),
  preserving the exact wording and meaning everywhere, including the untouched 2026-09-02
  PATH-bug paragraph (the required substring `17:15:08 against a 17:15:00 target` survives
  verbatim; only its trailing ` -- the scheduler...` connector became ` — the scheduler...`).
- **Files modified:** `launchd/com.idxresearch.dailyengine.plist`
- **Commit:** `86db5c9`

**2. [Rule 3 - Blocking] Fixed the plan's Task 2 watchdog-cron verify snippet's `d[True]` key assumption**

- **Found during:** Task 2, running the plan's own `ruamel.yaml` verification snippet.
- **Issue:** The plan's verify command asserts `d[True]['schedule'][0]['cron']`, assuming
  `ruamel.yaml`'s `typ='safe'` loader coerces the bare YAML key `on:` to the Python boolean
  `True` (YAML 1.1 behaviour). The installed `ruamel.yaml` version in this project's `.venv`
  keeps `on` as the string key `'on'` instead, so `d[True]` raises `KeyError: True`.
  `.github/workflows/daily-watchdog.yml` itself is unmodified in this regard (still a bare
  `on:` key, matching every other workflow in this repo) -- this is purely a verify-script
  version mismatch, not a defect in the workflow file.
- **Fix:** Re-ran the same assertions against `d['on']` instead of `d[True]`; all three
  assertions (`cron == "20 16 * * 1-5"`, `permissions == {"contents": "read"}`, the
  `watchdog_logic` module string) pass. No file was changed for this fix -- it is purely a
  verification-command note.
- **Files modified:** none (verification-only).
- **Commit:** n/a

No other deviations. Every other task action matched the plan as written.

## Known Stubs

None.

## Threat Flags

None -- every threat register entry in the plan (T-ubs-01 through T-ubs-09) was addressed as
specified; no new network endpoint, auth path, file-access pattern, or schema change at a trust
boundary was introduced beyond what the plan's threat model already covers.

## Self-Check

- `scripts/daily_engine.py` contains `skip_if_complete` and `_resolve_skip_if_complete`: FOUND
- `engine/tests/test_daily_engine_idempotent.py` contains `skip_if_complete`: FOUND
- `launchd/com.idxresearch.dailyengine.plist` parses with 10 `StartCalendarInterval` entries: FOUND
- `.github/workflows/daily-watchdog.yml` cron is `20 16 * * 1-5`: FOUND
- `engine/checks/watchdog_logic.py` docstring names 23:20 WIB / 16:20 UTC: FOUND
- `RUNBOOK.md` contains `23:20`, `21:47`, `skip_if_complete`, `--force`, `19:55:00`: FOUND
- Commit `3570a22` (Task 1) exists in `git log`: FOUND
- Commit `86db5c9` (Task 2) exists in `git log`: FOUND
- `~/Library/LaunchAgents/com.idxresearch.dailyengine.plist` installed with 10 intervals (5x
  Hour=20, 5x Hour=22), no unsubstituted token, agent loaded via `launchctl print`: FOUND
- `pmset -g sched` reports `wakepoweron at 7:55PM weekdays only`, unchanged: FOUND

## Self-Check: PASSED
