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

## indicators-golden-snapshot-failure — syrupy's terminal tally reports "1 snapshot failed" on a fully green `test_indicators.py` run

- **Date:** 2026-08-17
- **Error patterns:** 1 snapshot failed, snapshots passed, syrupy, test_formula_change_without_version_bump_is_caught, SnapshotAssertion, golden-file, IND-03
- **Root cause:** `test_formula_change_without_version_bump_is_caught` (engine/tests/test_indicators.py:979-1002) deliberately performs a second `snapshot` comparison (`assert tampered != snapshot`) against a snapshot name with no committed `.ambr` entry, to prove the golden-file guard rejects an unversioned formula perturbation. syrupy's `SnapshotAssertion.__eq__` returns `False` without raising or writing when the entry is absent, so the Python `!=` assert passes (test is green) — but syrupy still tallies that snapshot() call as "failed" in its own terminal summary, independent of the pytest pass/fail outcome. All 41 non-skipped tests pass; `-rf` lists zero failures. This is IND-03's drift-detection mechanism working exactly as designed, not a regression.
- **Fix:** No code fix — a UAT/test-runner interpretation gap. Read pytest's own pass/fail accounting (`X passed, Y skipped`, confirmed via `-rf`), not syrupy's separate snapshot-report tally line, which by this test's explicit design always shows "1 snapshot failed" on a fully healthy run.
- **Files changed:** None (documentation-only resolution; see `.planning/debug/indicators-golden-snapshot-failure.md` for full verification trail).
---
