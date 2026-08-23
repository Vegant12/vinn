#!/bin/sh
# scripts/run_daily.sh -- OPS-01. The launchd entry point.
#
# Why this file exists (07-RESEARCH.md Pitfall 3): launchd's ProgramArguments are static strings
# baked into the plist; there is no shell expansion inside a plist array, and
# scripts/daily_engine.py's --date requires an ISO YYYY-MM-DD (dt.date.fromisoformat), with no
# "today" literal. Resolving the date here keeps Phase 6's tested CLI untouched.
#
# caffeinate -s prevents an idle system sleep from truncating the run itself. It does NOT wake a
# sleeping Mac -- that is `sudo pmset repeat wakeorpoweron MTWRF 17:10:00`, see RUNBOOK.md.
set -eu

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

TODAY="$(TZ=Asia/Jakarta date +%F)"

exec /usr/bin/caffeinate -s "$REPO_ROOT/.venv/bin/python" \
    "$REPO_ROOT/scripts/daily_engine.py" --date "$TODAY"
