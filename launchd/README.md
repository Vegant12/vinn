# launchd/

This directory holds the source-of-truth template for the daily engine's scheduled job:
`com.idxresearch.dailyengine.plist`.

`launchd` itself never reads this directory -- it only looks at `~/Library/LaunchAgents/`.
Installing the job means substituting three literal tokens in the template with machine-specific
values and copying the result into `~/Library/LaunchAgents/`:

- `__REPO_ROOT__` -- this repo's real absolute path.
- `__LOG_DIR__` -- the boot-volume directory launchd writes stdout/stderr to.
- `__UV_BIN_DIR__` -- the directory containing this machine's `uv` executable, so the local
  pre-commit hooks (which shell out to a bare `uv`) can resolve it under launchd's minimal
  default `PATH`.

Installation and removal commands, plus the wake-schedule (`pmset`) procedure this job depends
on, live in `RUNBOOK.md` under "Phase 7 -- unattended scheduling (OPS-01)" -- not here.
