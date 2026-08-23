# launchd/

This directory holds the source-of-truth template for the daily engine's scheduled job:
`com.idxresearch.dailyengine.plist`.

`launchd` itself never reads this directory -- it only looks at `~/Library/LaunchAgents/`.
Installing the job means substituting the literal `__REPO_ROOT__` token in the template with this
repo's real absolute path and copying the result into `~/Library/LaunchAgents/`. Installation and
removal commands, plus the wake-schedule (`pmset`) procedure this job depends on, live in
`RUNBOOK.md` under "Phase 7 -- unattended scheduling (OPS-01)" -- not here.
