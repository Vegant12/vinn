---
phase: quick-260903-ejy
plan: 01
subsystem: ops/launchd
tags: [launchd, pre-commit, uv, ops-01, ops-02, gov-02]
dependency-graph:
  requires: []
  provides:
    - "launchd plist template with __UV_BIN_DIR__ token resolving uv for pre-commit hooks"
    - "RUNBOOK Phase 7 install command deriving uv dir from a live shell command"
  affects:
    - "scripts/daily_engine.py's automated git commit path (fixed indirectly, file itself untouched)"
tech-stack:
  added: []
  patterns:
    - "launchd EnvironmentVariables dict + install-time sed token substitution (extends existing __REPO_ROOT__/__LOG_DIR__ convention to a third token, __UV_BIN_DIR__)"
key-files:
  created: []
  modified:
    - launchd/com.idxresearch.dailyengine.plist
    - launchd/README.md
    - RUNBOOK.md
decisions:
  - "uv bin directory is derived at install time via `dirname \"$(which uv)\"`, never hand-typed, to keep the versioned template machine-agnostic (per threat T-Q03)"
  - "PATH ordering places __UV_BIN_DIR__ first (accepted risk T-Q01: single-user machine, no new capability granted)"
  - "Rejected --no-verify and rejected hardcoding an absolute uv path into .pre-commit-config.yaml's entry -- both explicitly out of scope per the plan's threat model (T-Q04, T-Q05)"
metrics:
  duration: "~25 minutes"
  completed: "2026-09-03"
---

# Quick Task 260903-ejy: Fix launchd PATH so `uv` resolves in scheduled pre-commit hooks Summary

Added a third install-time token (`__UV_BIN_DIR__`) to the launchd plist template so the
job's `EnvironmentVariables.PATH` includes the directory containing `uv`, fixing a silent
failure where every automated `git commit` from `scripts/daily_engine.py` exited 1 under
launchd's minimal default `PATH` (`/usr/bin:/bin:/usr/sbin:/sbin`), leaving the run-log row
and `reports/status.md` heartbeat written to disk but never committed or pushed.

## What Was Built

**Task 1 — `launchd/com.idxresearch.dailyengine.plist` + `launchd/README.md`**
Added an `EnvironmentVariables` dict (placed right after `ProgramArguments`, before
`StartCalendarInterval`) with:

```xml
<key>EnvironmentVariables</key>
<dict>
    <key>PATH</key>
    <string>__UV_BIN_DIR__:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
</dict>
```

Extended the header comment to explain the third token — why it exists (bare `uv` in five
`.pre-commit-config.yaml` hooks + launchd's minimal default PATH), the failure mode when
missing, how it was found (2026-09-02 overnight fire, root-caused 2026-09-03), and the
existing constraint that a plist does no shell expansion so `$HOME`/`~`/`$(...)` cannot be
written directly. `launchd/README.md`'s stale "substituting the literal `__REPO_ROOT__`
token" sentence (already out of date since `__LOG_DIR__` shipped later and was never added)
was corrected to name all three tokens with a one-line gloss each, keeping RUNBOOK.md as the
single home for actual install commands.

**Task 2 — `RUNBOOK.md` Phase 7 section**
Added a third `-e` substitution to the Phase 7 "Install" `sed` command, deriving the value
from `dirname "$(which uv)"` (never a literal path):

```bash
sed -e "s|__REPO_ROOT__|$(pwd)|g" \
    -e "s|__LOG_DIR__|$HOME/Library/Logs/idxresearch|g" \
    -e "s|__UV_BIN_DIR__|$(dirname "$(which uv)")|g" \
  launchd/com.idxresearch.dailyengine.plist > ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist
```

Added prose documenting why the substitution exists, that `which -a uv` on this machine
resolves both `~/.local/bin` and `/opt/homebrew/bin` (so `dirname "$(which uv)"` stays
correct across machines), and a caveat: if `which uv` finds nothing the token substitutes to
an empty string, producing a leading `:` in PATH (read as "current directory" by POSIX) —
sanity-check with `grep -A2 EnvironmentVariables ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist`
before bootstrapping.

Added a row to the "Known limits (Phase 7)" table naming this failure mode, its cause,
symptom, and fix. Extended the OPS-04 alert-response row to name a third failure case
(commit itself rejected by a pre-commit hook, so nothing is even committed locally),
pointing the operator at `tail -50 daily_engine.err.log` plus `git status --porcelain`
(dirty `reports/status.md` / `ledger/run_log.jsonl` with no matching commit is the tell).

**Task 3 — reinstall + live reproduction (real system side effect, no repo file changes)**
Ran from the actual repo root (confirmed via `pwd` before every command, per the environment
note — no worktree was used). Bootout of the currently-loaded agent (`runs = 9`,
`last exit code = 1`), reinstall using the exact RUNBOOK command from Task 2, bootstrap, then
re-ran the original failure repro under the corrected PATH.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking issue] Task 3's Step 2 repro command needed a substitute staged file**
- **Found during:** Task 3, Step 2
- **Issue:** The plan's repro command stages `launchd/com.idxresearch.dailyengine.plist` on
  the assumption it is still uncommitted at Task 3 time. Because this executor runs Task 1's
  commit before reaching Task 3 (sequential, per-task commits), the file was already
  byte-identical to HEAD by Step 2 — `git add` staged nothing, and every pre-commit hook
  (including GOV-02) reported `(no files to check)Skipped`, which the plan itself flags as a
  false pass.
- **Fix:** Appended a single harmless trailing blank line to the plist as a temporary,
  throwaway staged change (not committed), ran the exact `env -i` repro against it, then
  fully discarded the change afterward with `git restore --staged` followed by
  `git checkout --` (not just unstaging — the working-tree edit itself was also reverted).
  Verified after: `git diff --quiet HEAD -- launchd/com.idxresearch.dailyengine.plist`
  passes, i.e. the file is byte-identical to the Task 1 commit.
- **Files modified:** none (temporary, fully reverted)
- **Commit:** none (no commit was made or needed for this fix — it only affected the local
  working tree transiently during the repro)

None of the plan's off-limits files (`.pre-commit-config.yaml`, `scripts/daily_engine.py`)
were touched, and no architectural changes were needed.

## Before/After Evidence (Task 3, decisive check)

**Baseline (reproduced 2026-09-03, from the plan's own objective, re-confirmed live before
this fix at the top of Task 3 via `launchctl print`):**

```
gui/501/com.idxresearch.dailyengine = {
    ...
    default environment = {
        PATH => /usr/bin:/bin:/usr/sbin:/sbin
    }
    environment = {
        XPC_SERVICE_NAME => com.idxresearch.dailyengine
    }
    ...
}
```

```
GOV-02 repo hygiene (extensions + size).......................................Failed
- hook id: repo-hygiene
- exit code: 1

Executable `uv` not found
```

**After (Task 3, this fix installed and live-verified):**

`launchctl print gui/501/com.idxresearch.dailyengine` now shows:

```
default environment = {
    PATH => /usr/bin:/bin:/usr/sbin:/sbin
}
environment = {
    PATH => /Users/hovegant/.local/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
    XPC_SERVICE_NAME => com.idxresearch.dailyengine
}
```

The original `env -i` reproduction, run under the corrected PATH
(`PATH="$(dirname "$(which uv)"):/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"`), now reports:

```
check for added large files...................................................Passed
fix end of files..............................................................Failed
- hook id: end-of-file-fixer
- exit code: 1
- files were modified by this hook

Fixing launchd/com.idxresearch.dailyengine.plist

trim trailing whitespace......................................................Passed
check for merge conflicts.....................................................Passed
mixed line ending.............................................................Passed
Detect hardcoded secrets......................................................Passed
GOV-02 repo hygiene (extensions + size).......................................Passed
```

The `end-of-file-fixer` "Failed" line is expected and unrelated to this bug — it fired
because the substitute staged file (Deviation 1, above) deliberately had an extra trailing
blank line; the hook correctly auto-fixed it. The result was fully discarded afterward and
did not touch the committed file. The decisive line — **`GOV-02 repo hygiene (extensions +
size)...Passed`** — is present, and **"Executable `uv` not found" appears nowhere** in the
output. `scripts/daily_engine.py` still contains no `--no-verify`. The git index was left
exactly as found (`git status --short` shows only pre-existing, unrelated modifications that
predate this task).

Step 3's optional `launchctl kickstart -p ...` (immediate real pipeline fire) was **skipped**
— Steps 1–2 already prove the PATH-resolution fix, and kickstart would trigger a full
production run for today's date with a real commit/push. The end-to-end scheduled path
(actual launchd-fired `daily_engine.py` run) was not exercised in this task; only the PATH
resolution mechanism was.

## Out of Scope, Flagged Per Plan's Notes

`.planning/phases/11-schedule-data-compute-pipeline/11-04-PLAN.md` (in flight, no SUMMARY
yet) has a drift-check in its Task 2 checkpoint that substitutes only two tokens
(`__REPO_ROOT__`, `__LOG_DIR__`). After this change it will report the unsubstituted
`__UV_BIN_DIR__` line in the template as a mismatch versus the installed copy — a false
alarm, since the instruction that follows it (reinstall with RUNBOOK commands) is
self-healing. The 11-04 executor should add the third substitution to that `diff` command.
Not edited here, per the plan's explicit instruction not to touch 11-04-PLAN.md.

Also noted (pre-existing, not introduced here): that same plan's `__LOG_DIR__` value uses
`idx-research` (hyphenated) while RUNBOOK.md and the live install both use `idxresearch`
(no hyphen).

## Self-Check: PASSED

- FOUND: launchd/com.idxresearch.dailyengine.plist (EnvironmentVariables + __UV_BIN_DIR__ present, plutil -lint OK)
- FOUND: launchd/README.md (all three tokens named)
- FOUND: RUNBOOK.md (third sed substitution, Known limits row, OPS-04 row extension)
- FOUND commit: 1c1e52c (Task 1)
- FOUND commit: 1bec549 (Task 2)
- Task 3 produced a real system-level side effect (installed
  `~/Library/LaunchAgents/com.idxresearch.dailyengine.plist`), not a repo commit — verified live via
  `launchctl print`, not via git log.
- Git index confirmed clean of task-related staged/unstaged changes after Task 3.
