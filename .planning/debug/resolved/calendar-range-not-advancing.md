---
status: resolved
trigger: |
  During Phase 13 UAT verification (2026-09-17), confirmed that engine/etl/calendar.py's
  trading_days oracle has not advanced past 2026-09-14 in the (now-Neon) database. Every
  nightly run since the 2026-09-15 DSN flip has hit CalendarRangeError and been logged as
  SKIPPED in ledger/run_log.jsonl (see 2026-09-15 entry; no runs logged at all for
  2026-09-16 or 2026-09-17). is_trading_day() refuses to distinguish "market closed" from
  "not yet ingested" for dates past the loaded max, by design.
created: 2026-09-17T09:20:00+07:00
updated: 2026-09-17T09:35:00+07:00
---

# Debug Session: calendar-range-not-advancing

## Symptoms

- **Expected**: The nightly launchd pipeline (20:00/22:00 WIB fires, per RUNBOOK) runs
  `engine/daily_engine.py`, which should top up `trading_days`/`index_daily` with the
  latest IHSG bar before doing anything else, so `loaded_range()`'s max advances by one
  trading day per successful run. A post-2026-09-15 run should write status=OK to
  `ledger/run_log.jsonl` against the Neon DSN, with the calendar range covering that date.
- **Actual**: `loaded_range()`'s max is stuck at 2026-09-14. The forced 2026-09-15 run hit
  `CalendarRangeError` and logged SKIPPED before any write occurred. No run_log rows exist
  at all for 2026-09-16 or 2026-09-17 (neither OK nor SKIPPED nor FAILED) — suggesting the
  scheduled launchd fire may not even be executing, not just failing inside the pipeline.
- **Error message**: `CalendarRangeError: {date} is outside the loaded range
  2021-12-01..2026-09-14` (raised by `_check_in_range` in engine/etl/calendar.py).
- **Timeline**: Last confirmed OK run 2026-09-10 (348.4s, pre-flip, local DSN). Neon DSN
  flip landed 2026-09-15 ~12:07 WIB (Phase 13-06). The 2026-09-15 forced attempt (12:14
  WIB) was already past the launchd fire windows and hit the range error. Unknown whether
  2026-09-15's normally-scheduled 20:00/22:00 WIB fires ran at all — no rows in run_log for
  that evening either. 2026-09-16 and 2026-09-17 have zero run_log rows.
- **Reproduction**: Run `engine/daily_engine.py` (or wait for the launchd fire) on a date
  past 2026-09-14; observe SKIPPED status with the CalendarRangeError message, or observe
  no run_log row being written at all for a given evening.

## Current Focus

hypothesis: CONFIRMED — installed launchd agent (~/Library/LaunchAgents/com.idxresearch.dailyengine.plist)
  hard-codes the pre-rename absolute repo path (.../GitHub/idx-research/...) for
  WorkingDirectory and the run_daily.sh argument. The repo directory was physically renamed
  to .../GitHub/VINN on 2026-09-15, so every scheduled launchd fire since then fails at
  posix_spawn (chdir into a nonexistent WorkingDirectory) before /bin/sh or daily_engine.py
  ever executes — no log lines written, no run_log rows written, calendar never topped up.
test: none further needed — direct evidence obtained via `launchctl print`, log file
  mtimes, and filesystem inspection.
expecting: n/a
next_action: DONE — confirmed 2026-09-18 by checking a genuine unattended fire. Session
  resolved; see Resolution's final update.
reasoning_checkpoint:
  hypothesis: "The installed launchd plist still references the pre-rename absolute path
    '.../GitHub/idx-research/...' (WorkingDirectory + ProgramArguments script path). That
    directory no longer exists (repo is now at '.../GitHub/VINN'), so every scheduled fire
    since the 2026-09-15 rename fails at launchd's posix_spawn stage (nonexistent
    WorkingDirectory -> chdir failure) before the script or Python process ever starts.
    This — not a Neon/DSN issue, not a calendar.py logic bug — is why no run_log rows exist
    for 2026-09-16/17 and why the calendar oracle never advanced past 2026-09-14."
  confirming_evidence:
    - "`launchctl print gui/501/com.idxresearch.dailyengine` shows `last exit code = 78:
      EX_CONFIG` and `runs = 2` (it has fired and failed each time since reload), with
      WorkingDirectory and ProgramArguments both reading
      '/Volumes/Samsung SSD 990 EVO Plus Media 1/Documents/GitHub/idx-research/...'"
    - "`ls` of .../GitHub/ shows only 'VINN' exists; 'idx-research' is absent. `git log`
      shows commit 451e646 'rename project from IDX Research System / idx-research to
      VINN' (quick-260912-eoi); the VINN directory's own mtime is 2026-09-15 12:18, i.e.
      the physical filesystem rename landed same-day as the Neon DSN flip (~12:07 WIB)."
    - "The installed plist file's own mtime is 2026-09-10 21:11 — predates both the rename
      commit (~09-12) and the physical directory rename (09-15) — proving it was never
      regenerated/reinstalled after the rename."
    - "daily_engine.out.log / daily_engine.err.log under ~/Library/Logs/idxresearch/ have
      no entries after 2026-09-11 22:00, consistent with the job never reaching the point
      where /bin/sh (and therefore Python) executes and could write output."
    - "Manually invoking `/bin/sh <old-idx-research-path>/scripts/run_daily.sh` from a shell
      reproduces 'No such file or directory' — the old path is genuinely gone, not a
      transient mount issue."
  falsification_test: "If the installed plist's WorkingDirectory/ProgramArguments already
    pointed at the current VINN path, or if daily_engine.err.log showed fresh entries after
    09-15 with a different failure (e.g. DSN auth error), this hypothesis would be false.
    Neither is the case — both were checked directly."
  fix_rationale: "The fix must make launchd's persistent, on-disk agent definition agree
    with the repo's current physical location — regenerating the installed plist from the
    versioned template via the RUNBOOK's documented sed substitution (which reads $(pwd) at
    install time) is the root-cause fix, not a workaround. It also correctly re-picks up
    __UV_BIN_DIR__ and __LOG_DIR__, which are independently correct as of the 09-10 install
    but should be re-verified during reinstall regardless."
  blind_spots: "Have not yet re-run the actual pipeline post-fix to confirm the calendar
    top-up step itself succeeds against the Neon DSN (a separate, already-flipped
    configuration) — that is deferred to verification. Also have not confirmed whether any
    *other* installed LaunchAgents/cron entries reference the old path (out of scope for
    this symptom but worth a quick grep during fix application)."
tdd_checkpoint: null

## Evidence

- timestamp: 2026-09-17T09:25:00+07:00
  checked: launchctl list | grep -i dailyengine; launchctl print
    gui/501/com.idxresearch.dailyengine
  found: Job is loaded (present in launchctl list, status column shows last exit code 78)
    but `state = not running`, `runs = 2`, `last exit code = 78: EX_CONFIG`.
    WorkingDirectory and ProgramArguments both resolve to
    "/Volumes/Samsung SSD 990 EVO Plus Media 1/Documents/GitHub/idx-research/..."
  implication: The launchd agent IS firing on schedule but failing to even spawn the
    script — this happens at the OS process-launch level, before any application code
    (daily_engine.py, calendar.py) runs.

- timestamp: 2026-09-17T09:27:00+07:00
  checked: ls "/Volumes/Samsung SSD 990 EVO Plus Media 1/Documents/GitHub/" for both
    "idx-research" and "VINN"; git log --oneline --all | grep -i rename
  found: Only "VINN" exists on disk (mtime 2026-09-15 12:18:27). "idx-research" does not
    exist. Commit 451e646 "docs(quick-260912-eoi): rename project from IDX Research
    System / idx-research to VINN" is in history.
  implication: The repo was renamed both in docs/config (~09-12) and physically on disk
    (~09-15, same day as the Neon DSN flip mentioned in the trigger). Any absolute path
    baked in before 09-15 pointing at ".../idx-research/..." is now dangling.

- timestamp: 2026-09-17T09:28:00+07:00
  checked: stat -f "%Sm %N" on the installed plist
    (~/Library/LaunchAgents/com.idxresearch.dailyengine.plist) vs the VINN directory
  found: Installed plist mtime = 2026-09-10 21:11:52, i.e. before both the rename commit
    and the physical directory rename.
  implication: The plist was installed once on 09-10 and never regenerated/reinstalled
    since — it still carries the stale pre-rename __REPO_ROOT__ substitution.

- timestamp: 2026-09-17T09:29:00+07:00
  checked: tail of ~/Library/Logs/idxresearch/daily_engine.out.log and .err.log
  found: Last entries are from 2026-09-10/09-11 (the last genuine OK run and a subsequent
    partial run). No entries at all for any date from 09-12 onward, including the 09-15,
    09-16, 09-17 window this session is investigating.
  implication: Consistent with the job never reaching the point of executing /bin/sh (and
    therefore never reaching Python) since before the rename — corroborates the exit-78
    posix_spawn failure theory rather than an in-script failure (an in-script failure
    would still produce log output).

- timestamp: 2026-09-17T09:30:00+07:00
  checked: `/bin/sh "<old idx-research path>/scripts/run_daily.sh"` run manually from a
    shell
  found: "No such file or directory", exit 127 (shell-level; launchd's own posix_spawn
    chdir-into-WorkingDirectory failure reports as exit 78 instead, per `launchctl print`)
  implication: Confirms the old path is genuinely gone from the filesystem, not a
    transient external-volume mount hiccup — the dangling path is the root cause of the
    spawn failure, matching launchd's own EX_CONFIG report.

## Eliminated

- hypothesis: CalendarRangeError / calendar.py's is_trading_day() range-check logic is
    itself buggy (e.g. off-by-one, wrong oracle query) and that is why the range hasn't
    advanced.
  evidence: The forced 2026-09-15 12:14 WIB run that hit CalendarRangeError was a manual,
    one-off invocation — by that point the automated nightly top-up had already been
    silently failing (via the stale-path launchd spawn failure) since before the rename,
    so there was nothing to advance the calendar oracle regardless of calendar.py's
    correctness. No evidence found that calendar.py's range logic itself misbehaves; the
    CalendarRangeError is the expected/designed behavior for genuinely stale data.
  timestamp: 2026-09-17T09:31:00+07:00

- hypothesis: Post-flip Neon DSN/connection issue is preventing the top-up step from
    writing to the database (i.e. the pipeline runs but fails to persist).
  evidence: No run_log rows AND no fresh log file entries at all since before the rename —
    if the pipeline had reached the DB-connection stage, daily_engine.err.log would show a
    connection traceback (as it does for the pre-rename 2026-09-02 Postgres-port-5433
    incident already logged). The complete absence of any output since 09-11 indicates the
    process never got that far; the failure is upstream, at the OS spawn level.
  timestamp: 2026-09-17T09:31:30+07:00

## Resolution

root_cause: The repo was renamed on disk from ".../GitHub/idx-research" to
  ".../GitHub/VINN" on 2026-09-15 (same day as the Neon DSN flip), but the launchd agent
  installed at ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist was last generated
  on 2026-09-10 and still hard-codes the pre-rename absolute path for both
  WorkingDirectory and the run_daily.sh ProgramArguments entry. Since that directory no
  longer exists, every scheduled 20:00/22:00 WIB fire since the rename fails at launchd's
  own posix_spawn stage (exit 78, EX_CONFIG) before /bin/sh or daily_engine.py ever runs —
  so no logs are written, no run_log rows are written, and the trading_days/index_daily
  top-up that would advance loaded_range()'s max never executes. This is a stale
  installed-artifact bug, not a defect in engine/etl/calendar.py or the Neon DSN flip
  itself.
fix: Regenerated ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist from the
  versioned template (launchd/com.idxresearch.dailyengine.plist) using RUNBOOK.md's
  documented sed install command, run from inside the current VINN checkout so
  __REPO_ROOT__ resolves to the correct post-rename path. Confirmed the resulting diff
  touched only the four idx-research -> VINN occurrences (WorkingDirectory, the
  run_daily.sh argument, and two comment mentions) and left __LOG_DIR__/__UV_BIN_DIR__/PATH
  unchanged from the already-correct 2026-09-10 values. Reloaded the job with `launchctl
  bootout` + `launchctl bootstrap` against the regenerated plist. No repo source files
  needed changes — engine/etl/calendar.py's range-check logic was never the problem (see
  Eliminated).
verification: "launchctl print" after reinstall shows WorkingDirectory and
  ProgramArguments now resolve to the current ".../GitHub/VINN" path. A real
  `launchctl kickstart -p` fire (not a manual script invocation, so it exercises the exact
  same posix_spawn path the scheduled 20:00/22:00 WIB triggers use) completed with `last
  exit code = 1` (an application-level "SKIPPED, market not yet closed" exit, not the
  prior `78: EX_CONFIG` spawn failure). Fresh evidence of a genuine end-to-end run:
  (1) a new line appended to daily_engine.out.log: "2026-09-17 skipped: ... has no
  index_daily row after the ihsg top-up ... market did not trade, or the IHSG chart had
  not published at run time" — this is CORRECT behavior for a 09:09 WIB manual fire on a
  date whose market session had not yet closed, not a recurrence of the bug;
  (2) no fresh connection-refused traceback appeared in daily_engine.err.log (all
  Connection-refused tracebacks visible are pre-existing, from before 2026-09-11) —
  confirms the Neon DSN connection succeeds post-flip;
  (3) a new row appended to ledger/run_log.jsonl for date 2026-09-17, whose embedded error
  message reads "calendar: 2026-09-17 is outside the loaded range
  2021-12-01..2026-09-16" — proving loaded_range()'s max advanced from the previously
  stuck 2026-09-14 to 2026-09-16 as a direct result of this run's IHSG top-up step;
  (4) the run-log row was committed and pushed automatically as commit 6801d8b
  "ops(OPS-02): 2026-09-17 run SKIPPED", confirming the __UV_BIN_DIR__ PATH substitution
  (needed for the pre-commit hooks' bare `uv` invocation) still resolves correctly after
  reinstall. Remaining gap: this verifies the fix via a manual kickstart equivalent to a
  real fire; final confirmation is the next genuinely unattended 20:00/22:00 WIB
  scheduled fire completing without operator intervention (checkpoint below).

  **2026-09-18 update — confirmed via genuine unattended fire.** Checked
  ledger/run_log.jsonl the next morning: a new row exists for date 2026-09-17,
  started_at 2026-09-17T22:00:43+07:00 — the real scheduled 22:00 WIB launchd fire, not a
  manual kickstart (no operator action taken between the 09:29 kickstart and this check).
  `launchctl print` shows `runs = 3`, `last exit code = 1` (was `78: EX_CONFIG` originally,
  now the same application-level exit as the verified kickstart). daily_engine.out.log has
  three "2026-09-17 skipped: ... has no index_daily row after the ihsg top-up" lines (the
  09:29 kickstart plus the 20:00 and 22:00 WIB fires), confirming the launchd job now fires
  and executes correctly at every scheduled window, not just once. The stale-path bug is
  fully fixed and confirmed. Only the pre-2026-09-11 "idx-research" path tracebacks remain
  in daily_engine.err.log — historical noise from before the rename, left untouched.

  **New, separate finding (not part of this session's scope):** both of tonight's
  unattended fires failed to push their run-log commit — daily_engine.err.log shows two
  fresh "2026-09-17: failed to persist/push run-log row: git push origin main returned
  non-zero exit status 128" lines, while this morning's *interactive* kickstart pushed
  fine (commit 6801d8b). The run_log.jsonl row for 2026-09-17 itself shows
  `"committed":false,"commit_sha":null`. Remote is HTTPS
  (github.com/Vegant12/vinn.git) with credential.helper=osxkeychain; the leading
  hypothesis is a macOS Keychain ACL that only grants silent access to processes launched
  interactively (Terminal), not to a LaunchAgent-spawned process, causing `git push` to
  fail non-interactively (exit 128, "terminal prompts disabled") when no cached
  credential is handed over. Not investigated further here — flagged as a new debug
  target if the operator wants it root-caused.
files_changed: []
