---
status: resolved
trigger: "idx-journal MCP server crashes on startup when spawned exactly as .mcp.json launches it"
created: 2026-08-25
updated: 2026-08-25
---

# Debug Session: idx-journal-circular-import

## Symptoms

**Expected behavior:** `uv run --no-sync python -m mcp_servers.idx_journal.server` starts the
idx-journal MCP server cleanly over stdio, exactly as `.mcp.json` invokes it
(`"args": ["run", "--no-sync", "python", "-m", "mcp_servers.idx_journal.server"]`), so Claude
Code can connect to it and list its 10 tools (JRNL-01..07 read/write surface).

**Actual behavior:** The process crashes on import, before `mcp.run()` is ever reached. No MCP
connection is possible. This is why, in the current live Claude Code session, `idx-journal`'s
tools never appeared in the deferred-tool list at all, while `idx-data`'s 14 tools did (its
server has no equivalent bug).

**Error messages:**
```
Traceback (most recent call last):
  File "<frozen runpy>", line 198, in _run_module_as_main
  File "<frozen runpy>", line 88, in _run_code
  File ".../mcp_servers/idx_journal/server.py", line 34, in <module>
    _register_all()
  File ".../mcp_servers/idx_journal/server.py", line 28, in _register_all
    from mcp_servers.idx_journal.tools import reads, writes
  File ".../mcp_servers/idx_journal/tools/reads.py", line 51, in <module>
    from mcp_servers.idx_journal.server import REPO_ROOT
  File ".../mcp_servers/idx_journal/server.py", line 34, in <module>
    _register_all()
  File ".../mcp_servers/idx_journal/server.py", line 30, in _register_all
    reads.register(mcp)
AttributeError: partially initialized module 'mcp_servers.idx_journal.tools.reads' from
'.../mcp_servers/idx_journal/tools/reads.py' has no attribute 'register' (most likely due to a
circular import)
```

**Timeline:** Reproduced today (2026-08-25) while conducting the Phase 8 plan 08-09 Task 3 live
operator MCP verification checkpoint. `mcp_servers/idx_journal/server.py` and
`mcp_servers/idx_journal/tools/reads.py` are byte-identical between `main` and worktree
`agent-a6bd2ed8bddc0bb9c` (confirmed via `diff`), so this is a pre-existing defect already on
`main` (shipped as part of an earlier 08-0x plan — `writes.py`'s commit_decision work is already
merged per git log), not something introduced by the in-progress 08-09 work. Unknown exactly
which commit introduced it; `reads.py` (JRNL-01 read tools) predates `writes.py` (JRNL-04/06
write tools per commit history), so `writes.py`'s author likely discovered this failure mode
while building on top of an already-broken `reads.py` import, and fixed it locally in
`writes.py` only, without going back to fix `reads.py`.

**Reproduction (100% reliable, confirmed twice on main and once on the worktree):**
```bash
cd <repo root>
uv run --no-sync python -m mcp_servers.idx_journal.server < /dev/null
# crashes immediately with the AttributeError above
```
Contrast with the RUNBOOK's existing stdout-purity diagnostic, which does NOT reproduce it:
```bash
uv run --no-sync python -c "import mcp_servers.idx_journal.server"
# exits 0, prints nothing -- this is why the existing diagnostic missed the bug
```

## Current Focus

hypothesis: |
  `mcp_servers/idx_journal/tools/reads.py:51` does
  `from mcp_servers.idx_journal.server import REPO_ROOT`. Because Claude Code (via `.mcp.json`)
  launches the server with `python -m mcp_servers.idx_journal.server`, Python's runpy machinery
  registers the running module in `sys.modules` under the name `__main__`, NOT under its real
  dotted path `mcp_servers.idx_journal.server`. When `server.py`'s top-level `_register_all()`
  call does `from mcp_servers.idx_journal.tools import reads, writes`, and `reads.py` in turn
  does `from mcp_servers.idx_journal.server import REPO_ROOT`, Python finds no cached module
  under that dotted name and imports `server.py` a second time from scratch under its real name
  -- which re-executes `_register_all()` recursively, reaching `reads.register(mcp)` before the
  first (still-mid-import) execution of `reads.py` has finished defining `register`.

  This exact failure mode is already documented and solved in the sibling module:
  `mcp_servers/idx_journal/tools/writes.py` lines 40-51 have a comment explicitly describing
  this circular-import AttributeError ("not a hypothetical one, reproduced while building this
  module") and the fix: compute `REPO_ROOT` independently
  (`REPO_ROOT = Path(__file__).resolve().parents[3]`) instead of importing it from `server.py`.
  `reads.py` was never given the same fix.

  `mcp_servers/idx_data/server.py` has no equivalent bug because none of its tool submodules
  (`corporate`, `market`, `peers`, `triggers_risk`) import anything back from `server.py`.

test: |
  Apply the same fix `writes.py` already uses: in `reads.py`, replace
  `from mcp_servers.idx_journal.server import REPO_ROOT` with a self-contained
  `REPO_ROOT = Path(__file__).resolve().parents[3]` (reads.py is a sibling of writes.py, same
  directory depth, so the same `parents[3]` gives the identical value -- confirm this explicitly
  rather than assuming). Then re-run the exact reproduction command:
  `uv run --no-sync python -m mcp_servers.idx_journal.server < /dev/null` and confirm it no
  longer crashes (process starts and blocks waiting on stdio, or exits 0 with EOF on stdin --
  either is fine, just no traceback). Also re-run the full existing idx-journal test suite
  (`test_idx_journal_reads.py`, `test_idx_journal_writes.py`, `test_idx_journal_cas.py`,
  `test_journal_health.py`, `test_journal_lock_retrofit.py`) to confirm nothing that relied on
  the old import path breaks, and add a regression test that actually spawns the server via
  `python -m mcp_servers.idx_journal.server` as a subprocess (or via fastmcp's stdio transport
  test client) so this class of bug can never regress silently again -- no existing test in the
  suite exercises the `-m` invocation shape, which is exactly why this shipped unnoticed.

expecting: |
  Server starts cleanly under `-m` invocation with no traceback; all existing idx-journal tests
  continue to pass; a new regression test that spawns via `-m` (or equivalent real subprocess
  transport) passes and would have failed against the current buggy `reads.py`.

next_action: "None -- human confirmed via /mcp in a live Claude Code session that idx-journal now
  shows '✔ connected · 10 tools' (idx-data unchanged at '✔ connected · 14 tools').
  Archiving session."

reasoning_checkpoint:
  hypothesis: |
    reads.py:51 `from mcp_servers.idx_journal.server import REPO_ROOT` causes a re-entrant
    import of server.py under its real dotted name when the process is launched via
    `python -m mcp_servers.idx_journal.server` (runpy registers that invocation as `__main__`,
    not as `mcp_servers.idx_journal.server`), because `_register_all()` is re-run before the
    first, still-mid-import execution of reads.py has finished defining `register`.
  confirming_evidence:
    - "Direct reproduction: `uv run --no-sync python -m mcp_servers.idx_journal.server < /dev/null`
      raised exactly the predicted AttributeError with the exact traceback shape (server.py:34
      -> _register_all -> reads.py:51 -> server.py:34 again -> reads.register not yet defined)."
    - "writes.py lines 40-51 contain an in-repo comment describing this identical failure mode,
      already fixed there by computing REPO_ROOT independently -- direct evidence this exact
      mechanism was previously diagnosed and solved for the sibling module."
    - "`python -c \"import mcp_servers.idx_journal.server\"` (plain import, no -m) does NOT
      reproduce the crash -- consistent with the hypothesis, since only runpy's -m invocation
      registers the module as __main__ and triggers the double-import path."
  falsification_test: |
    Apply the same REPO_ROOT self-containment fix to reads.py and re-run the exact -m
    reproduction command. If it still crashes with the same AttributeError, the hypothesis is
    wrong (or incomplete). It did not: post-fix, the process starts cleanly with no traceback.
  fix_rationale: |
    Removes the only import edge that points from a tools submodule back to server.py during
    server.py's own module-level execution, which is the structural root cause (not a symptom
    patch like adding sys.modules aliasing or reordering imports). Confirmed the value is
    identical: reads.py and writes.py are siblings in the same tools/ directory, so
    Path(__file__).resolve().parents[3] resolves to the same REPO_ROOT in both, and to the same
    value server.py computes via parents[2] from one directory up.
  blind_spots: |
    Did not test the fix under the exact `.mcp.json`-driven Claude Code connection (only the
    equivalent subprocess command) -- that is the pending human-verify checkpoint. Did not audit
    every other module under mcp_servers/ for the same back-import pattern beyond reads.py/
    writes.py/idx_data's four tool submodules (already checked and confirmed clean per the
    original hypothesis note).
tdd_checkpoint: null

## Evidence

- timestamp: 2026-08-25
  action: "Ran `uv run --no-sync python -m mcp_servers.idx_journal.server < /dev/null` on main"
  result: "Crashed with AttributeError circular-import traceback shown above"
- timestamp: 2026-08-25
  action: "Ran the same command in worktree agent-a6bd2ed8bddc0bb9c"
  result: "Identical crash, identical traceback"
- timestamp: 2026-08-25
  action: "diff mcp_servers/idx_journal/server.py between main and worktree"
  result: "No differences -- confirms this is not new/introduced-by-08-09 code"
- timestamp: 2026-08-25
  action: "Ran `uv run --no-sync python -c \"import mcp_servers.idx_journal.server\"` (the
    RUNBOOK's documented stdout-purity diagnostic)"
  result: "Exit 0, no output, no crash -- confirms the existing diagnostic does not catch this
    failure mode since it doesn't trigger the __main__ double-registration path"
- timestamp: 2026-08-25
  action: "Read mcp_servers/idx_journal/tools/writes.py lines 35-51"
  result: "Found an explicit comment documenting this exact bug and its fix, already applied
    only to writes.py, not to reads.py"
- timestamp: 2026-08-25
  action: "grep for `python -m mcp_servers.idx_journal` / subprocess spawning across
    engine/tests/test_idx_journal_*.py"
  result: "No matches -- every test imports server.py or drives tools via fastmcp's in-process
    Client; none spawn the server as a real subprocess via -m, so this bug is invisible to the
    existing automated suite"
- timestamp: 2026-08-25
  action: "Verified reads.py and writes.py are siblings at identical directory depth
    (mcp_servers/idx_journal/tools/) before applying the fix, so parents[3] gives the same
    REPO_ROOT value in both -- not assumed, explicitly checked via Read on both files"
  result: "Confirmed identical depth; writes.py's own comment claim of 'one directory deeper
    here' is imprecise phrasing but the actual parents[3] index and resulting value match"
- timestamp: 2026-08-25
  action: "Applied fix: replaced `from mcp_servers.idx_journal.server import REPO_ROOT` in
    reads.py with `REPO_ROOT = Path(__file__).resolve().parents[3]`, plus an explanatory comment
    matching writes.py's, and updated the module docstring's REPO_ROOT provenance note"
  result: "mcp_servers/idx_journal/tools/reads.py modified"
- timestamp: 2026-08-25
  action: "Re-ran `uv run --no-sync python -m mcp_servers.idx_journal.server < /dev/null` post-fix"
  result: "Exit 0, no traceback -- FastMCP banner printed, server reports 'Starting MCP server
    idx-journal with transport stdio', then exits cleanly on stdin EOF. Bug no longer reproduces."
- timestamp: 2026-08-25
  action: "Checked stdout/stderr separation of the post-fix -m invocation (stdout captured to
    file, stderr to a separate file)"
  result: "stdout: 0 bytes. stderr: 1840 bytes (banner + log line). Confirms the fix did not
    introduce any new stdout-purity violation of the JSON-RPC stream."
- timestamp: 2026-08-25
  action: "Ran full existing idx-journal suite: test_idx_journal_reads.py,
    test_idx_journal_writes.py, test_idx_journal_cas.py, test_journal_health.py,
    test_journal_lock_retrofit.py"
  result: "66 passed, 2 skipped (pre-existing skips, unrelated to this fix). No regressions."
- timestamp: 2026-08-25
  action: "Wrote engine/tests/test_idx_journal_server_startup.py with two tests: a real subprocess
    spawn via `python -m mcp_servers.idx_journal.server` asserting no AttributeError/Traceback
    and exit 0, and a stdout-purity assertion on that same spawn"
  result: "New regression test file created"
- timestamp: 2026-08-25
  action: "Ran new test against the fix (git stash NOT applied) -- green run"
  result: "2 passed"
- timestamp: 2026-08-25
  action: "TDD proof: `git stash` (reverting reads.py to the pre-fix import) then ran the new
    test file, then `git stash pop` to restore the fix"
  result: "test_dash_m_invocation_starts_cleanly FAILED with the exact predicted AttributeError
    traceback against pre-fix code (1 failed, 1 passed); after stash pop, fix and new test file
    both restored intact. Proves the new test actually detects this bug class rather than being
    a vacuous assertion."
- timestamp: 2026-08-25
  action: "Re-ran full idx-journal suite plus the new startup test file after stash pop restore"
  result: "68 passed, 2 skipped -- confirms nothing was lost in the stash/pop round-trip"
- timestamp: 2026-08-25
  action: "Ran ruff check and mypy on mcp_servers/idx_journal/tools/reads.py and the new test file"
  result: "ruff: All checks passed. mypy: Success: no issues found in 1 source file."

## Eliminated

(none -- root cause was located with high confidence from direct reproduction and an in-repo
comment describing the identical prior occurrence before this continuation session started; no
alternative hypotheses were needed. The TDD red/green round-trip above serves as the falsification
test proper: reverting the fix reproduces the exact original failure, confirming the fix -- not
some other change -- is what makes the crash go away.)

## Resolution

root_cause: |
  mcp_servers/idx_journal/tools/reads.py line 51 imported `REPO_ROOT` from
  mcp_servers.idx_journal.server (`from mcp_servers.idx_journal.server import REPO_ROOT`).
  server.py's module-level `_register_all()` imports `reads` and `writes` as part of its own
  top-level execution. When the process is launched via
  `python -m mcp_servers.idx_journal.server` (exactly how .mcp.json spawns it), Python's runpy
  registers the running module in sys.modules as `__main__`, not as
  `mcp_servers.idx_journal.server`. reads.py's import-from-server therefore cannot find a cached
  module under the real dotted name and triggers a second, re-entrant import of server.py, which
  re-runs `_register_all()` and reaches `reads.register(mcp)` before the first, still-mid-import
  execution of reads.py has finished defining `register` -- raising
  `AttributeError: partially initialized module ... has no attribute 'register'`. writes.py had
  already hit and fixed this identical failure mode (documented in an in-repo comment at
  writes.py:40-51); reads.py was never given the same fix, leaving it broken on `main` prior to
  this session, unrelated to the in-progress Phase 8 plan 08-09 work.
fix: |
  Removed the `from mcp_servers.idx_journal.server import REPO_ROOT` import in reads.py and
  replaced it with an independently computed `REPO_ROOT = Path(__file__).resolve().parents[3]`,
  matching the pattern already used in writes.py (same directory depth, confirmed identical
  resulting value). Added an explanatory comment mirroring writes.py's, and updated the module
  docstring's REPO_ROOT provenance reference. This removes the only import edge pointing from a
  tools submodule back into server.py during server.py's own module-level execution, which is
  the structural root cause of the re-entrant import.
verification: |
  1) Direct reproduction command (`uv run --no-sync python -m mcp_servers.idx_journal.server <
  /dev/null`) no longer crashes -- exits 0 with no traceback, FastMCP banner + startup log on
  stderr, 0 bytes on stdout (JSON-RPC purity preserved). 2) Full existing idx-journal suite (66
  tests across 5 files) passes with zero regressions. 3) New regression test
  (engine/tests/test_idx_journal_server_startup.py, 2 tests) added that spawns the real `-m`
  subprocess; proven via git stash/pop to fail against the pre-fix code with the exact original
  traceback and pass against the fix, closing the coverage gap that let this ship unnoticed. 4)
  ruff and mypy clean on all changed/new files. 5) Human-verified: operator ran `/mcp` in a live
  Claude Code session and confirmed idx-journal now shows "✔ connected · 10 tools" (idx-data
  unchanged at "✔ connected · 14 tools"), matching the original production symptom description
  exactly and closing the loop beyond the equivalent subprocess reproduction used above.
files_changed:
  - mcp_servers/idx_journal/tools/reads.py
  - engine/tests/test_idx_journal_server_startup.py (new)
