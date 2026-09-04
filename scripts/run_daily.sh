#!/bin/sh
# scripts/run_daily.sh -- OPS-01. The launchd entry point.
#
# Why this file exists (07-RESEARCH.md Pitfall 3): launchd's ProgramArguments are static strings
# baked into the plist; there is no shell expansion inside a plist array, and
# scripts/daily_engine.py's --date requires an ISO YYYY-MM-DD (dt.date.fromisoformat), with no
# "today" literal. Resolving the date here keeps Phase 6's tested CLI untouched.
#
# caffeinate -s prevents an idle system sleep from truncating the run itself. It does NOT wake a
# sleeping Mac -- that is `sudo pmset repeat wakeorpoweron MTWRF 19:55:00`, see RUNBOOK.md.
set -eu

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

TODAY="$(TZ=Asia/Jakarta date +%F)"

# 07-OPS-RECORD.md "Observed integrations": .venv/bin/python is invoked directly (not via
# `uv run`) so an unattended run never triggers uv's project sync. If .venv drifts out of
# sync with pyproject.toml (e.g. after a .venv rebuild), `engine` silently stops being
# importable and the run fails deep inside daily_engine.py with a bare ModuleNotFoundError.
# Fail loudly here instead, with the actual fix.
if ! "$REPO_ROOT/.venv/bin/python" -c "import engine" >/dev/null 2>&1; then
    echo "FATAL: .venv is missing the 'engine' package (stale/broken editable install)." >&2
    echo "Fix: run 'uv sync' (or any 'uv run ...' command) in $REPO_ROOT, then re-run this job." >&2
    exit 1
fi

exec /usr/bin/caffeinate -s "$REPO_ROOT/.venv/bin/python" \
    "$REPO_ROOT/scripts/daily_engine.py" --date "$TODAY"
