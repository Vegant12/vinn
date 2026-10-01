"""engine/tests/test_idx_journal_server_startup.py -- regression guard for the `-m` spawn shape.

Every other idx-journal test drives the server via `import mcp_servers.idx_journal.server` (a
plain module import) or fastmcp's in-process `Client(mcp)`. Neither reproduces the failure mode
that actually matters: `.mcp.json` launches this server as
`uv run --no-sync python -m mcp_servers.idx_journal.server`, and Python's runpy machinery
registers that invocation's module in `sys.modules` under `__main__`, not under its real dotted
path `mcp_servers.idx_journal.server`. A tools submodule that imports something back from
`server.py` (e.g. `from mcp_servers.idx_journal.server import REPO_ROOT`) forces a second,
re-entrant import of `server.py` under its real name, which re-runs `_register_all()` and raises
`AttributeError: partially initialized module ... has no attribute 'register'` before the
process ever reaches `mcp.run()` -- entirely invisible to `python -c "import ..."` and to
`Client(mcp)`, because neither spawns the module as `__main__` via runpy.

This test spawns the real subprocess Claude Code actually launches. It would have failed against
the pre-fix `mcp_servers/idx_journal/tools/reads.py`, which imported `REPO_ROOT` from
`server.py` instead of computing it independently (the fix already applied to `writes.py`).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_dash_m_invocation_starts_cleanly() -> None:
    """`python -m mcp_servers.idx_journal.server` must not crash on import -- the exact
    invocation shape `.mcp.json` uses. Stdin is closed immediately (`input=""`) so the process
    hits EOF on stdio and exits on its own rather than blocking; a clean exit (or at minimum, no
    traceback and no non-zero exit before mcp.run() starts) is what proves the circular import
    is gone."""
    result = subprocess.run(
        [sys.executable, "-m", "mcp_servers.idx_journal.server"],
        input="",
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=30,
    )

    assert "AttributeError" not in result.stderr, result.stderr
    assert "circular import" not in result.stderr, result.stderr
    assert "Traceback" not in result.stderr, result.stderr
    assert result.returncode == 0, (
        f"exit {result.returncode}\nstdout: {result.stdout!r}\nstderr: {result.stderr!r}"
    )


def test_dash_m_invocation_writes_nothing_to_stdout() -> None:
    """CRITICAL invariant restated at the subprocess boundary: stdout is the JSON-RPC stream.
    The existing `import mcp_servers.idx_journal.server` diagnostic proves this for a plain
    import; this proves it for the actual `-m` spawn shape too."""
    result = subprocess.run(
        [sys.executable, "-m", "mcp_servers.idx_journal.server"],
        input="",
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=30,
    )

    assert result.stdout == "", f"`-m` invocation wrote to stdout: {result.stdout!r}"


def test_http_transport_fails_closed_without_pat(tmp_path: Path) -> None:
    """D-06: under http the server must refuse to start without IDX_GITHUB_TOKEN (and, behind it,
    the OAuth/allowlist settings). cwd is an empty tmp dir so no .env can supply them."""
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("IDX_GITHUB", "IDX_MCP", "IDX_JOURNAL"))
    }
    env.update({"IDX_MCP_TRANSPORT": "http", "IDX_EGRESS_LABEL": "test"})
    env["PYTHONPATH"] = str(REPO_ROOT)
    result = subprocess.run(
        [sys.executable, "-c", "import mcp_servers.idx_journal.server"],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=env,
        timeout=60,
    )
    assert result.returncode != 0
    assert "IDX_GITHUB_TOKEN" in result.stderr, result.stderr
