#!/bin/sh
# scripts/run_weekly_push.sh -- DELIV-07. Saturday launchd entry point for the weekend push.
# Invokes .venv/bin/python directly (not `uv run`) so an unattended run never triggers a sync.
set -eu

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

if ! "$REPO_ROOT/.venv/bin/python" -c "import engine" >/dev/null 2>&1; then
    echo "FATAL: .venv is missing the 'engine' package (stale/broken editable install)." >&2
    echo "Fix: run 'uv sync' (or any 'uv run ...' command) in $REPO_ROOT, then re-run this job." >&2
    exit 1
fi

exec "$REPO_ROOT/.venv/bin/python" "$REPO_ROOT/scripts/notify_weekly.py" --repo-root "$REPO_ROOT"
