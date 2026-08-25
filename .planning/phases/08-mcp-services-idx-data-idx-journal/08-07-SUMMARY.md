---
phase: 08-mcp-services-idx-data-idx-journal
plan: 07
subsystem: mcp-servers
tags: [fastmcp, pydantic, git, journal, cas, idx-journal]

# Dependency graph
requires:
  - phase: 08-mcp-services-idx-data-idx-journal (plan 03)
    provides: engine/journal/cas.py's write_with_cas/journal_lock/read_cas_token CAS primitive
  - phase: 08-mcp-services-idx-data-idx-journal (plan 06)
    provides: mcp_servers/idx_journal/server.py's FastMCP instance, REPO_ROOT, _register_all wiring, and the 7 read tools update_position/append_event sit alongside
provides:
  - "mcp_servers/idx_journal/tools/writes.py: UpdatePositionPatch (JRNL-05's structural guarantee), update_position tool, append_event tool, WriteResult, the shared _push_tolerantly commit path"
  - "update_position and append_event registered on the idx-journal FastMCP server (9 tools total)"
  - "the WriteResult envelope shape (committed/sha/pushed/changed_fields/note/new_cas_head/new_cas_blob) plan 08-08's commit_decision reuses"
affects: [08-08 (commit_decision, same writes.py module), 09 (any orchestrator that calls update_position/append_event)]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Two-gate PositionAdapter.validate_python: once before taking the journal lock (fast-fail), once inside apply_write() immediately before the write (the real guarantee)"
    - "max_attempts=1 on every write_with_cas call in this module: a CAS conflict must be re-read and retried by the caller via get_position, never silently reapplied"
    - "String-slicing-only document mutation (frontmatter fields mutated in place on post.metadata; event log rows inserted via splitlines(keepends=True) offset arithmetic) -- never re-rendering the whole document, to preserve STATE-05's one-line-diff property and STATE-07's byte-for-byte prior-row preservation"
    - "A module's own REPO_ROOT computed independently via Path(__file__).resolve().parents[N] instead of imported from server.py, when a test needs to import that module before server.py's _register_all() has run (breaks a real, reproduced circular import)"

key-files:
  created:
    - mcp_servers/idx_journal/tools/writes.py
    - engine/tests/test_update_position_schema.py
    - engine/tests/test_idx_journal_writes.py
  modified:
    - mcp_servers/idx_journal/server.py
    - mcp_servers/idx_journal/tools/__init__.py
    - engine/tests/test_idx_journal_reads.py

key-decisions:
  - "writes.py computes REPO_ROOT independently (Path(__file__).resolve().parents[3]) rather than importing it from server.py, to avoid a circular import reproduced when a pure-Pydantic test imports mcp_servers.idx_journal.tools.writes as its very first import of the package"
  - "Commit subject for update_position uses journal(STATE-02), not journal(JRNL-05): the artifact changed is a position thesis file (STATE-02), matching how brief(BRIEF-01)/ovr(OVR-01) name the requirement the artifact serves rather than the requirement that motivated the tool"
  - "PositionAdapter.validate_python runs twice deliberately (pre-lock fast-fail, in-lock real gate) rather than once via a shared helper, so the acceptance criterion's literal grep for the validation call is satisfiable and the two distinct purposes stay visible in the code"

requirements-completed: [JRNL-05, JRNL-06]

duration: 45min
completed: 2026-08-25
---

# Phase 08 Plan 07: idx-journal write tools -- update_position and append_event Summary

**Two CAS-guarded write tools (update_position, append_event) added to the idx-journal FastMCP server, with rating/conviction structurally excluded from the patch model so an unlogged rated call is a type error, not a runtime check.**

## Performance

- **Duration:** ~45 min
- **Started:** 2026-08-25 (session start)
- **Completed:** 2026-08-25T13:25:11+07:00
- **Tasks:** 3
- **Files modified:** 6 (3 created, 3 modified)

## Accomplishments
- `UpdatePositionPatch` proves JRNL-05 in the type system: `rating`/`conviction` (plus 10 other immutable/transactional fields: `ticker`, `security_id`, `first_covered`, `status`, `adtv20_idr`, and the five STATE-11 exit fields) are simply absent from the model, and `ConfigDict(extra="forbid")` turns any attempt to pass them into a `ValidationError` before a single line of tool code runs
- `update_position` patches a holding's frontmatter through `engine.journal.cas.write_with_cas` with `max_attempts=1`, validating the merged result against `PositionAdapter` twice (fast-fail before the lock, real gate inside it), producing a one-line git diff per changed field and a narrative `journal(STATE-02): {ticker} update {fields} -- {reason}` commit
- `append_event` appends exactly one row to a holding's `## Event log` table via string-slicing (never re-rendering the document), passes the real `engine.checks.event_log.main()` STATE-07 CI check against its own commit, escapes pipes/newlines in the note, and constrains `report_path` to `^reports/[A-Za-z0-9/._-]+\.md$`
- Both tools share `_push_tolerantly` (D-04: local commit stands even when `git push` fails, reported via `pushed=False` rather than swallowed) and refuse loudly (via `assert_journal_writable` first, `CASConflict`/`JournalLockUnavailable` translated to `ToolError`) rather than silently overwriting a concurrent edit or a broken journal
- idx-journal now registers 9 tools total (7 reads + `update_position` + `append_event`)

## Task Commits

Each task was committed atomically:

1. **Task 1: UpdatePositionPatch -- JRNL-05's guarantee in the type system (D-13)** - `8affbbd` (feat)
2. **Task 2: update_position -- CAS-guarded frontmatter patch with a narrative commit** - `278e891` (feat)
3. **Task 3: append_event -- an append-only event log row (STATE-07, JRNL-06, INT-02)** - `3563cca` (feat)

## Files Created/Modified
- `mcp_servers/idx_journal/tools/writes.py` - `UpdatePositionPatch`, `WriteResult`, `_push_tolerantly`, `_update_subject`, `_merge_error`, `_cas_error_to_tool_error`, `EventType`, `_render_event_row`, `_append_event_row`, `_event_subject`, `register(mcp)` wiring `update_position` and `append_event`
- `mcp_servers/idx_journal/server.py` - `_register_all()` now also calls `writes.register(mcp)`
- `mcp_servers/idx_journal/tools/__init__.py` - docstring updated to reflect `writes.py`'s two landed tools
- `engine/tests/test_update_position_schema.py` - pure-Pydantic JRNL-05 proof: structural field-absence assertions, table-driven `ValidationError` coverage for all 12 excluded fields, empty-patch/targets/buy_zone/fv_updated coherence checks
- `engine/tests/test_idx_journal_writes.py` - CAS-guard, one-line-diff, invalid-merge, missing-file, unwritable-journal, lock-timeout, no-change, push-failure coverage for `update_position`; append-only order-preserving-superset, pipe/newline escaping, missing-section, stale-CAS, numstat, traversal-rejection, and real `event_log.main()` CI coverage for `append_event`; tool-count assertion covers all 9 registered tools
- `engine/tests/test_idx_journal_reads.py` - tool-count assertion loosened from an exact 7-tool list to a subset check, since the server now also carries write tools (unavoidable consequence of this plan's registration change, not a regression in plan 08-06's own read surface)

## Decisions Made
- `writes.py` computes `REPO_ROOT` independently (`Path(__file__).resolve().parents[3]`) instead of importing it from `server.py`. Reproduced the alternative failing first: `engine/tests/test_update_position_schema.py` imports `mcp_servers.idx_journal.tools.writes` directly (by design -- it is a pure-Pydantic test with zero MCP/server involvement) as the very first import of the package, which starts executing `writes.py`; if `writes.py` then imported `server.py`, `server.py`'s `_register_all()` would try to import `writes` again while it is still mid-import (its own `register` function not yet defined) -- a genuine `AttributeError`, not a hypothetical one. Computing the identical value independently removes the dependency entirely.
- Commit subject for `update_position` uses `journal(STATE-02):`, not `journal(JRNL-05):` -- the artifact the commit changes is a position thesis file (STATE-02), matching how `brief(BRIEF-01)` and `ovr(OVR-01)` name the requirement the artifact serves rather than the requirement that motivated building the tool.
- `PositionAdapter.validate_python` is called twice inline (pre-lock fast-fail gate, in-lock real gate) rather than factored into one shared helper called twice -- keeps both call sites textually visible (an acceptance criterion checks for this literally) and keeps the two purposes (speed vs. guarantee) distinct in the code, per the plan's explicit note that "the early one is for fast failure, the late one is the real guarantee."

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Circular import between writes.py and server.py**
- **Found during:** Task 1 verification (`uv run pytest engine/tests/test_update_position_schema.py`)
- **Issue:** `writes.py` originally imported `REPO_ROOT` from `mcp_servers.idx_journal.server`. Because `server.py`'s `_register_all()` (called at server module import time) imports `writes` and calls `writes.register(mcp)`, importing `writes.py` directly as the very first entry point into the package (exactly what the pure-schema test does) triggered a real circular-import `AttributeError`: `writes` was still mid-import (its `register` function not yet defined) when `_register_all()` tried to import it a second time.
- **Fix:** `writes.py` now computes `REPO_ROOT` independently via `Path(__file__).resolve().parents[3]` (same value, one directory deeper than `server.py`'s `parents[2]`), removing the module-level dependency on `server.py` entirely. Verified both modules resolve to the identical real repo root.
- **Files modified:** `mcp_servers/idx_journal/tools/writes.py`
- **Verification:** `uv run pytest engine/tests/test_update_position_schema.py -q` passes; `mcp_servers.idx_journal.tools.writes.REPO_ROOT == mcp_servers.idx_journal.server.REPO_ROOT` confirmed via a one-off interpreter check.
- **Committed in:** `8affbbd` (Task 1 commit)

**2. [Rule 1 - Bug] `event_log.show()`/`event_log.main()` run `git` in the process cwd, not the repo path**
- **Found during:** Task 3 verification (`test_append_event_adds_one_row_and_preserves_order` initially failed with empty old/new row lists)
- **Issue:** `engine/checks/event_log.py`'s `show()` and `main()` call `subprocess.run(["git", ...])` without a `cwd=` argument, so they operate on whatever directory the test process happens to be in, not the scratch repo fixture. This is pre-existing behavior in `event_log.py` (mirrored by the existing precedent in `test_event_log.py`, which already uses `monkeypatch.chdir(scratch_repo)`), not something introduced by this plan.
- **Fix:** Added `monkeypatch.chdir(journal_repo)` to the two tests in `test_idx_journal_writes.py` that call `event_log.show()`/`event_log.main()`, matching the existing precedent in `test_event_log.py`.
- **Files modified:** `engine/tests/test_idx_journal_writes.py`
- **Verification:** Both tests pass.
- **Committed in:** `3563cca` (Task 3 commit)

**3. [Rule 1 - Bug] `test_idx_journal_reads.py`'s exact-tool-count test broke when write tools were registered**
- **Found during:** Task 2 verification (`uv run pytest engine/tests/test_idx_journal_reads.py`)
- **Issue:** Plan 08-06's `test_exactly_seven_read_tools_are_registered` asserted the server's tool list equals exactly the 7 read tools. Registering `update_position` (Task 2) and later `append_event` (Task 3) on the same shared FastMCP server instance makes that exact-equality assertion false -- an unavoidable, correct consequence of this plan's job, not a regression in the read tools themselves.
- **Fix:** Renamed the test to `test_all_seven_read_tools_are_registered` and changed the assertion to a subset check (`{...}.issubset(names)`), with a comment pointing to `test_idx_journal_writes.py::test_exactly_nine_tools_registered` for the exact total.
- **Files modified:** `engine/tests/test_idx_journal_reads.py`
- **Verification:** `uv run pytest engine/tests/test_idx_journal_reads.py -q` passes at every stage (7, 8, then 9 tools registered).
- **Committed in:** `278e891` (Task 2 commit)

**4. [Rule 1 - Bug] mypy `arg-type`/`call-arg` errors from dynamically-keyed test constructor calls**
- **Found during:** Task 1 verification (`uv run mypy`)
- **Issue:** `test_update_position_schema.py`'s table-driven test originally called `UpdatePositionPatch(**{field_name: value})`, which mypy cannot statically type-check against the heterogeneous `EXCLUDED_FIELDS` table (each value's type only matches its own field, not `UpdatePositionPatch`'s declared signature) -- correctly flagged, since these are deliberately invalid calls.
- **Fix:** Switched every deliberately-invalid construction in that test file to `UpdatePositionPatch.model_validate({...})`, which accepts `Any` and sidesteps the constructor's static keyword-argument signature entirely (semantically appropriate too: these tests are proving a raw dict fails validation, not exercising a typed call site).
- **Files modified:** `engine/tests/test_update_position_schema.py`
- **Verification:** `uv run mypy` exits with only the 4 pre-existing, unrelated findings documented below.
- **Committed in:** `8affbbd` (Task 1 commit)

---

**Total deviations:** 4 auto-fixed (2 bugs in new code, 1 pre-existing-tool-in-shared-server consequence, 1 mypy typing fix in test code)
**Impact on plan:** All four were necessary for correctness (circular import would have broken the very test the plan's Task 1 acceptance criteria require) or were mechanical consequences of successfully wiring two new tools onto a server three prior plans already share. No scope creep.

## Issues Encountered

`uv run mypy` reports 4 pre-existing, out-of-scope findings unrelated to this plan's files (`engine/tests/test_record_override.py:289` `attr-defined`; `engine/tests/test_daily_engine.py:349,351,353` `index`). These were already logged to `deferred-items.md` during plan 08-01 and confirmed unrelated here too (`git status --short` shows this plan touched none of those files). Per the executor's scope boundary, not fixed. `uv run pytest -q` reports `1 snapshot failed. 10 snapshots passed.` from syrupy's own summary line (exit code 0, no `F` markers) -- pre-existing snapshot-report noise unrelated to any file this plan touches (already noted in plan 08-01's SUMMARY.md).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

`writes.py` now exists with `UpdatePositionPatch` and the `WriteResult` envelope shape plan 08-08's `commit_decision()` will reuse directly. `commit_decision()` is the only tool in the module permitted to declare `rating`/`conviction` -- Task 1's structural exclusion on `UpdatePositionPatch` is what makes that boundary credible. No blockers for 08-08.

---
*Phase: 08-mcp-services-idx-data-idx-journal*
*Completed: 2026-08-25*

## Self-Check: PASSED

All created files confirmed present (`mcp_servers/idx_journal/tools/writes.py`,
`engine/tests/test_update_position_schema.py`, `engine/tests/test_idx_journal_writes.py`, this
SUMMARY.md) and all three task commit hashes (`8affbbd`, `278e891`, `3563cca`) confirmed present
in `git log --oneline --all`.
