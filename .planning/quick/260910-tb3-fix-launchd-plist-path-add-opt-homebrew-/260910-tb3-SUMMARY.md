---
phase: quick-260910-tb3
plan: 01
subsystem: ops
tags: [launchd, path, alerter, notify_daily, ops-01, deliv-01]
dependency-graph:
  requires: [quick-260903-ejy]
  provides: [alerter-resolvable-under-launchd]
  affects: [launchd/com.idxresearch.dailyengine.plist, RUNBOOK.md, DELIV-01 notification path]
tech-stack:
  added: []
  patterns: [launchd EnvironmentVariables PATH literal-path append (vs. install-time token)]
key-files:
  created: []
  modified:
    - launchd/com.idxresearch.dailyengine.plist
    - RUNBOOK.md
decisions:
  - "/opt/homebrew/bin appended after __UV_BIN_DIR__ as a literal path (not a new install-time token), since it is the same absolute path on every install of this Mac -- unlike __UV_BIN_DIR__, which varies by which uv install the operator's shell resolves"
  - "Documented as a second instance of the 260903-ejy root cause, not a new bug class, in both the plist header and both RUNBOOK known-limits sections"
metrics:
  duration: "~25min"
  completed: "2026-09-10"
---

# Quick Task 260910-tb3: Fix launchd plist PATH -- add /opt/homebrew/bin for alerter Summary

**One-liner:** Appended `/opt/homebrew/bin` to the launchd plist's `EnvironmentVariables` PATH (second instance of the `260903-ejy` root cause), documented the alerter-not-found failure mode in RUNBOOK's Phase 11 and Phase 7 known-limits sections, and reinstalled the live agent -- `alerter` now resolves by bare name under the corrected PATH.

## What Was Built

Task 1 changed one line in the versioned plist template's `EnvironmentVariables` PATH string,
from `__UV_BIN_DIR__:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin` to
`__UV_BIN_DIR__:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin`, and extended
the header comment with a new paragraph naming the 2026-09-10 observation, the exact
`daily_engine.err.log` line, and framing the change as a second instance of the same
launchd-minimal-PATH root cause the `__UV_BIN_DIR__` token was added for in `260903-ejy` --
not a new bug class.

Task 2 added three RUNBOOK.md edits: a new bullet in `### Known limits (Phase 11)` describing
the alerter failure mode's symptom triple (err.log line, null `ack_at`, no banner), why it is
easy to miss (the run still records `OK` and commits -- `notify_daily.py` swallows the
`FileNotFoundError` by design, T-07-24), and the fix; a new row in the `### Known limits
(Phase 7)` table placed directly after the existing `__UV_BIN_DIR__` row so the two instances
of the same root cause read together; and an extension to the `__UV_BIN_DIR__` install-block
paragraph stating the broader bare-name-Homebrew-executable contract and noting that, unlike
`__UV_BIN_DIR__`, `/opt/homebrew/bin` is a literal path so the three-token `sed` install
command is unchanged.

Task 3 reinstalled the live local agent for real: booted out the previously-loaded agent
(which genuinely was loaded, confirmed by `launchctl print` before bootout), reinstalled via
RUNBOOK's own three-token `sed` + `bootstrap` command, and proved the fix with the decisive
`env -i` check.

## Verbatim Evidence (per plan's `<output>` spec)

**Whether the pre-existing agent was loaded at bootout time:** Yes. `launchctl print
gui/501/com.idxresearch.dailyengine` immediately before `bootout` showed `state = not running`
but a fully populated, loaded agent entry (program, arguments, working directory, stdout/stderr
paths, the stale `environment.PATH => /Users/hovegant/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin`
without `/opt/homebrew/bin`, and all ten `StartCalendarInterval` triggers). `launchctl bootout`
exited 0.

**Full resolved PATH string from `launchctl print` after reinstall:**
```
PATH => /Users/hovegant/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
```
`__UV_BIN_DIR__` resolved to `/Users/hovegant/.local/bin` (non-empty, first position, no leading
`:`); `/opt/homebrew/bin` sits immediately after it, exactly as specified. All ten
`StartCalendarInterval` event triggers (Weekday 1-5 x Hour 20 and Hour 22) are present in the
reinstalled agent.

**Output of the `env -i ... which alerter` check, corrected PATH:**
```
$ env -i PATH="/Users/hovegant/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" HOME="$HOME" which alerter
/opt/homebrew/bin/alerter
(exit_code=0)
```

**Contrast check, old PATH (without `/opt/homebrew/bin`) -- reproduces the 2026-09-10 failure:**
```
$ env -i PATH="/Users/hovegant/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" HOME="$HOME" which alerter
(no output, exit_code=1)
```

**The DELIV-01 notification has NOT been re-fired.** No `launchctl kickstart` was run and
`scripts/notify_daily.py` was not invoked. A human click on the Acknowledge banner remains
outstanding before Phase 11 plan `11-04` Task 2's observation is complete -- that re-fire is a
deliberate follow-up left to the orchestrator, per this task's explicit constraint.

## Deviations from Plan

### Auto-fixed Issues

None -- plan executed exactly as written for Tasks 1 and 2.

### Notes (not a deviation requiring a fix -- no repo files involved)

**Task 3's own `<verify>` one-liner has a latent bug, unrelated to this task's changes.** The
command
```bash
launchctl print gui/$(id -u)/com.idxresearch.dailyengine 2>/dev/null | grep -q '/opt/homebrew/bin' && env -i PATH="$(launchctl print gui/$(id -u)/com.idxresearch.dailyengine | sed -n 's/.*PATH => //p' | head -1 | tr -d ' ')" HOME="$HOME" which alerter | grep -qx '/opt/homebrew/bin/alerter' && echo PASS
```
extracts the PATH value with `sed -n 's/.*PATH => //p' | head -1`, but `launchctl print` emits
**two** `PATH =>` lines -- `default environment` (`/usr/bin:/bin:/usr/sbin:/sbin`, always
minimal) followed by `environment` (the actual resolved PATH with the fix). `head -1` picks the
wrong (default/minimal) line, so the composed `env -i` check inside this one-liner tests the
unfixed PATH and the overall command exits non-zero. Substituting `tail -1` for `head -1` in the
same pipeline (verified manually) passes. This is a bug in the plan's verify string itself, not
in `launchd/com.idxresearch.dailyengine.plist`, `RUNBOOK.md`, or the live agent -- Task 3 touches
no repo files, so there is nothing to fix inline under Rules 1-3. The task's actual `<action>`
Steps 3 and 4 (reproduced verbatim above) are the authoritative decisive verification and both
pass. Flagging this for the plan's own follow-up rather than silently working around it.

### Auth Gates

None.

## Known Stubs

None -- no application code was touched by this task.

## Threat Flags

None -- this task only appended absolute, system-standard directory entries to an existing PATH
string and added documentation; no new network endpoint, auth path, file-access pattern, or
schema change was introduced. The threat register's T-tb3-01 (elevation of privilege via a
leading `:` / relative PATH entry) was explicitly checked and ruled out in Step 2 of Task 3.

## Self-Check

- `launchd/com.idxresearch.dailyengine.plist` contains
  `<string>__UV_BIN_DIR__:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>` -- confirmed via grep, PASS
- `plutil -lint launchd/com.idxresearch.dailyengine.plist` -- OK
- `git diff --name-only launchd/` -- exactly one file
- RUNBOOK.md verification script (P11 alerter/ack_at/errlog, P7 alerter/homebrew/date, install
  paragraph alerter) -- PASS
- Commits `81bd398` and `d304202` exist in `git log --oneline -3` -- confirmed
- Live agent reinstalled: `launchctl print gui/501/com.idxresearch.dailyengine` PATH contains
  `/opt/homebrew/bin` -- confirmed
- `env -i PATH="<corrected>" HOME="$HOME" which alerter` prints `/opt/homebrew/bin/alerter` --
  confirmed
- No `launchctl kickstart` run, `scripts/notify_daily.py` not invoked, `ledger/run_log.jsonl`
  unchanged (`git status --short` shows no diff on it) -- confirmed

## Self-Check: PASSED
