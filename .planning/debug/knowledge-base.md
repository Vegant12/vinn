# GSD Debug Knowledge Base

Resolved debug sessions. Used by `gsd-debugger` to surface known-pattern hypotheses at the start of new investigations.

---

## idx-journal-circular-import — idx-journal MCP server crashes on startup under `python -m` invocation due to circular import

- **Date:** 2026-08-25
- **Error patterns:** AttributeError, partially initialized module, circular import, has no attribute 'register', python -m invocation, runpy, __main__, re-entrant import, REPO_ROOT, _register_all, mcp_servers.idx_journal.server, mcp_servers.idx_journal.tools.reads
- **Root cause:** `mcp_servers/idx_journal/tools/reads.py` imported `REPO_ROOT` from `mcp_servers.idx_journal.server` (`from mcp_servers.idx_journal.server import REPO_ROOT`). When the process is launched via `python -m mcp_servers.idx_journal.server` (exactly how `.mcp.json` spawns it), Python's runpy registers the running module in `sys.modules` as `__main__`, not as `mcp_servers.idx_journal.server`. reads.py's import-from-server therefore cannot find a cached module under the real dotted name and triggers a second, re-entrant import of server.py, which re-runs `_register_all()` and reaches `reads.register(mcp)` before the first, still-mid-import execution of reads.py has finished defining `register` — raising `AttributeError: partially initialized module ... has no attribute 'register'`. `writes.py` had already hit and fixed this identical failure mode (documented in an in-repo comment); `reads.py` was never given the same fix.
- **Fix:** Removed the `from mcp_servers.idx_journal.server import REPO_ROOT` import in reads.py and replaced it with an independently computed `REPO_ROOT = Path(__file__).resolve().parents[3]`, matching the pattern already used in writes.py. This removes the only import edge pointing from a tools submodule back into server.py during server.py's own module-level execution. Also added a regression test that spawns the server as a real subprocess via `-m` (no existing test exercised that invocation shape).
- **Files changed:** mcp_servers/idx_journal/tools/reads.py, engine/tests/test_idx_journal_server_startup.py (new)
---
