#!/bin/sh
# scripts/run_push_probe.sh -- Phase 26 D-07 channel test. The launchd entry point for the
# TEMPORARY push probe job. Sends one probe to BOTH ntfy and Telegram; the sent_at JSON lines on
# stdout (launchd out-log) are the timing evidence recorded in 26-PUSH-CHANNEL-RECORD.md.
set -eu

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

# Same guard as run_daily.sh: .venv/bin/python is invoked directly, so fail loudly if the
# editable install of `engine` has drifted.
if ! "$REPO_ROOT/.venv/bin/python" -c "import engine" >/dev/null 2>&1; then
    echo "FATAL: .venv is missing the 'engine' package (stale/broken editable install)." >&2
    echo "Fix: run 'uv sync' (or any 'uv run ...' command) in $REPO_ROOT, then re-run this job." >&2
    exit 1
fi

exec "$REPO_ROOT/.venv/bin/python" "$REPO_ROOT/scripts/push_probe.py" --channel both
