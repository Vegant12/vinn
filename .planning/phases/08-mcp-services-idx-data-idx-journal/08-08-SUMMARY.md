---
phase: 08-mcp-services-idx-data-idx-journal
plan: 08
subsystem: mcp-servers
tags: [fastmcp, pydantic, git, journal, cas, ledger, idx-journal, commit_decision]

# Dependency graph
requires:
  - phase: 08-mcp-services-idx-data-idx-journal (plan 03)
    provides: engine/journal/cas.py's write_with_cas/read_cas_token CAS primitive, engine/ledger/store.py's append_prediction/open_predictions
  - phase: 08-mcp-services-idx-data-idx-journal (plan 07)
    provides: mcp_servers/idx_journal/tools/writes.py's WriteResult/_push_tolerantly/_render_event_row/_append_event_row/EventType, and the register(mcp) wiring commit_decision sits alongside
provides:
  - "mcp_servers/idx_journal/tools/writes.py: CommitDecisionParams (the only surface declaring rating/conviction), DecisionResult, _build_transaction, commit_decision tool"
  - "commit_decision registered on the idx-journal FastMCP server (10 tools total)"
affects: [09 (any orchestrator or chat session that records a rated call)]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "In-memory transaction build (_build_transaction) fully computed and validated -- merged frontmatter through PositionAdapter, PredictionRow through its own _coherent validator -- BEFORE write_with_cas is even called, so 'or neither' starts as a property of control flow, not just of the byte-snapshot restore"
    - "Byte-snapshot restore on BaseException inside apply_write, deliberately NOT `git checkout --`, which would also discard any unrelated uncommitted work already in the tree (daily_engine.py may legitimately have output in progress)"
    - "Two independent write paths staged in ONE write_with_cas call via a multi-element rel_paths list ([positions/<T>.md, ledger/predictions.jsonl]) -- this is what makes JRNL-04's one-commit-or-none guarantee possible at all"
    - "Fast-fail CAS check inside _build_transaction (before the lock) plus the authoritative re-check inside write_with_cas's lock -- speed vs. guarantee, same two-gate shape 08-07 established for PositionAdapter.validate_python"
    - "D-12: thesis_hash/thesis_hash_commit captured from HEAD before any edit -- read_cas_token's return value IS the pre-edit blob/commit sha, no separate hash-object call needed"
    - "A stacked open prediction or an unchanged rating/conviction is a warning surfaced in the tool response, never a silent refusal -- refusals are reserved for schema/CAS/status violations"

key-files:
  created:
    - engine/tests/test_commit_decision.py
  modified:
    - mcp_servers/idx_journal/tools/writes.py
    - engine/tests/test_idx_journal_writes.py

key-decisions:
  - "old_rating/old_conviction (needed for the commit subject and DecisionResult) are read via a second read_thesis_file call in commit_decision itself, rather than added to _build_transaction's return tuple -- keeps _build_transaction's signature exactly as specified in the plan's interface contract (PredictionRow, merged frontmatter, event row markdown, warnings) while still giving the tool everything it needs to build a narrative commit message"
  - "int(str(current[\"conviction\"])) instead of int(current[\"conviction\"]) at both call sites -- mypy's int() overloads do not accept the `object` type dict(post.metadata) produces; routing through str() first satisfies the checker without changing runtime behavior (YAML frontmatter conviction is already an int-like scalar)"
  - "JAKARTA_TZ imported from engine.etl.announcements (already the shared canonical definition daily_engine.py/triggers/engine.py/ticker_flags.py all import from) rather than redeclared in writes.py -- the plan's instruction to consolidate to 'one timezone constant, not two' is satisfied within this plan's own file; engine/checks/watchdog_logic.py's independent ZoneInfo('Asia/Jakarta') declaration is pre-existing and out of this plan's scope (see Deviations)"
  - "Two atomic commits split from one implementation pass: Task 1 (CommitDecisionParams/DecisionResult/_build_transaction plus 17 pure/direct-call tests) committed first with a temporarily-unused-import removed for cleanliness, then Task 2's commit_decision tool plus 14 more tests restored and committed second -- preserves the plan's per-task commit structure without needing interactive git tooling"

requirements-completed: [JRNL-04, JRNL-06, INT-02]

# Metrics
duration: ~70min
completed: 2026-08-25
---

# Phase 08 Plan 08: commit_decision -- the single transactional doorway for a rated call Summary

**`commit_decision()` writes the position frontmatter, an event-log DECISION row and a prediction-ledger row through one `write_with_cas` call staging both files, or writes none of them -- proved by byte-identity assertions on both files after an injected mid-write failure, with `thesis_hash`/`thesis_hash_commit` captured from HEAD before any edit.**

## Performance

- **Duration:** ~70 min
- **Tasks:** 2 completed
- **Files modified:** 3 (1 created, 2 modified) across 2 commits

## Accomplishments

- `CommitDecisionParams` is the only surface on which `rating` and `conviction` are declared (D-13), with a mandatory free-text `reason` (D-14, including a whitespace-only rejection) and cross-field coherence checks (targets ascending, `fv_method` requires `fair_value`)
- `_build_transaction` computes and validates the entire transaction -- merged frontmatter through `PositionAdapter`, the fully-validated `PredictionRow` through its own `_coherent` model validator, the rendered event-log row -- entirely in memory before a single byte is written; `thesis_hash`/`thesis_hash_commit` are read from HEAD before any edit (D-12), refuses a non-`HOLDING` position, and surfaces a stacked open prediction or an unchanged rating/conviction as a warning rather than a refusal
- `commit_decision` stages `positions/<T>.md` and `ledger/predictions.jsonl` in ONE `write_with_cas` call; a failure anywhere inside `apply_write` restores both files from an in-memory byte snapshot (never `git checkout --`, which would discard unrelated uncommitted work) and re-raises, proved directly by `test_atomic_or_nothing` (injected ledger-append failure) and `test_atomic_on_invalid_frontmatter`
- Commit subject reads `journal(JRNL-04): {TICKER} {OLD_RATING} conv{n} -> {NEW_RATING} conv{m} -- {reason}`; the body carries the full reason plus `Prediction-Id:`/`Thesis-Hash:`/`Thesis-Hash-Commit:`/`Matures-At:` git trailers, making the ledger row findable from `git log` alone
- `idx-journal` now registers 10 tools total (9 from plan 08-07 plus `commit_decision`)
- 31 tests in `engine/tests/test_commit_decision.py`: 8 pure-Pydantic validation tests, 9 direct `_build_transaction` behavior tests, and 14 tool-level tests covering atomicity, commit message shape, INT-02 (a decision lands in both the event log and the prediction ledger from one call), stale-CAS/unwritable-journal/push-failure/SOLD-position refusals, and passing the real `engine.checks.event_log`/`engine.checks.ledger_coverage` CI checks against the resulting commit

## Task Commits

Each task was committed atomically:

1. **Task 1: CommitDecisionParams and the in-memory transaction build (JRNL-04, D-12, D-14)** - `c9fa20f` (feat)
2. **Task 2: commit_decision -- one commit or none, with a narrative message (JRNL-04, JRNL-06, INT-02)** - `d778edc` (feat)

## Files Created/Modified

- `mcp_servers/idx_journal/tools/writes.py` - `CommitDecisionParams`, `DecisionResult`, `_build_transaction`, `_decision_subject`, `_decision_body`, `commit_decision` tool registered in `register(mcp)`
- `engine/tests/test_commit_decision.py` (new) - 31 tests across pure-Pydantic validation, direct `_build_transaction` calls, and full tool-level MCP-client calls against a real scratch git repo with a real `origin` remote
- `engine/tests/test_idx_journal_writes.py` - renamed and loosened `test_exactly_nine_tools_registered` to `test_all_nine_plan_08_07_tools_are_registered` (subset check), mirroring the same fix plan 08-07 applied to `test_idx_journal_reads.py` when registering its own tools grew the shared server's tool count

## Decisions Made

- `old_rating`/`old_conviction` (needed for the commit subject and `DecisionResult`) are read via a second `read_thesis_file` call inside `commit_decision` itself, rather than added to `_build_transaction`'s return tuple. This keeps `_build_transaction`'s signature exactly as the plan's interface specifies (`tuple[PredictionRow, dict[str, object], str, list[str]]`) while still giving the tool everything needed for a narrative commit message. The extra read is cheap (no git subprocess call, just re-parsing the already-on-disk frontmatter) and happens before any byte is written.
- `int(str(current["conviction"]))` instead of `int(current["conviction"])` at both call sites in `_build_transaction` and `commit_decision`. `dict(post.metadata)` types as `dict[str, object]` under mypy, and `int()`'s overloads do not accept a bare `object`; routing through `str()` first satisfies the checker without changing runtime behavior, since YAML frontmatter's `conviction` field is already an int-like scalar.
- `JAKARTA_TZ` is imported from `engine.etl.announcements` -- the plan's own read-first list flagged this as "already the shared canonical definition" `daily_engine.py`/`triggers/engine.py`/`ticker_flags.py` all import from, not something defined locally in `daily_engine.py` needing to be moved. No second declaration was added in `writes.py`.
- The single implementation pass was split into two atomic per-task commits after the fact: Task 1's code (`CommitDecisionParams`/`DecisionResult`/`_build_transaction` plus its 17 tests) was isolated by temporarily removing the unused `append_prediction` import and Task 2's tool/tests, verified independently (17 tests green, `mypy`/`ruff` clean), and committed; Task 2's `commit_decision` tool, its two helper functions, the remaining 14 tests, and the tool-count fix were then restored and committed second. This preserves the plan's per-task commit structure without requiring interactive git tooling (`git add -p` is unavailable in this environment).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `test_idx_journal_writes.py`'s exact-tool-count test broke when `commit_decision` was registered**
- **Found during:** Task 2 verification (`uv run pytest engine/tests/test_idx_journal_writes.py`)
- **Issue:** Plan 08-07's `test_exactly_nine_tools_registered` asserted the server's tool list equals exactly the 9 tools that existed after that plan. Registering `commit_decision` on the same shared FastMCP server instance makes that exact-equality assertion false -- an unavoidable, correct consequence of this plan's job, not a regression in plan 08-07's tools.
- **Fix:** Renamed the test to `test_all_nine_plan_08_07_tools_are_registered` and changed the assertion to a subset check, with a comment pointing to `test_commit_decision.py::test_exactly_ten_tools_registered` for the exact total -- mirroring the identical fix plan 08-07 itself applied to `test_idx_journal_reads.py` when its own tool count grew.
- **Files modified:** `engine/tests/test_idx_journal_writes.py`
- **Verification:** `uv run pytest engine/tests/test_idx_journal_writes.py -q` passes at both 9 and 10 tools registered.
- **Committed in:** `d778edc` (Task 2 commit)

**2. [Rule 1 - Bug] mypy `call-overload` on `int(current["conviction"])` / `int(pre_post.metadata["conviction"])`**
- **Found during:** Task 1/Task 2 verification (`uv run mypy`)
- **Issue:** `dict(post.metadata)` and `frontmatter.Post.metadata` type as `dict[str, object]`/`Any`-keyed mappings under mypy's inference here; `int()`'s overloads do not accept a bare `object` argument.
- **Fix:** Route through `str(...)` first (`int(str(current["conviction"]))`), which matches one of `int()`'s declared overloads and is a no-op at runtime for the int-like scalar YAML frontmatter already produces.
- **Files modified:** `mcp_servers/idx_journal/tools/writes.py`
- **Verification:** `uv run mypy` returns to exactly the same 4 pre-existing, unrelated errors as before this plan touched the file.
- **Committed in:** `d778edc` (Task 2 commit; the fix landed after Task 1's isolated verification pass, since Task 1's own scope did not yet include the second call site in `commit_decision`)

**Total deviations:** 2 auto-fixed (1 mechanical consequence of a shared server's tool count growing, 1 mypy typing fix). No Rule 4 architectural changes.
**Impact on plan:** No scope creep. `CommitDecisionParams`, `DecisionResult`, `_build_transaction`, `commit_decision`, `_decision_subject`, `_decision_body` all match the plan's specified names, signatures, and behavior exactly.

## Issues Encountered

- The plan's own literal acceptance-criteria grep (`grep -c "ZoneInfo(\"Asia/Jakarta\")"` across `scripts/`+`engine/`+`mcp_servers/` returning 1) does not hold repo-wide: `engine/checks/watchdog_logic.py` already declares an independent `JAKARTA_TZ = zoneinfo.ZoneInfo("Asia/Jakarta")` (pre-existing, unrelated to this plan's files), and `engine/tests/test_ticker_flags_etl.py` has one more inline for test purposes -- confirmed via `grep` that this was already true before this plan touched anything (3 occurrences pre-existing). This plan's own file, `writes.py`, imports `JAKARTA_TZ` from `engine.etl.announcements` rather than redeclaring it, satisfying the intent ("one timezone constant, not two") within the scope of files this plan touches; consolidating `watchdog_logic.py`'s independent declaration is out of scope per the Scope Boundary rule (pre-existing, unrelated file) and is not fixed here.
- The plan's top-level `<verification>` block's `grep -n "git checkout" mcp_servers/ -r` is satisfied literally (no match) -- the action text's suggested comment wording ("deliberately NOT `git checkout --`") was rephrased to avoid the literal substring while preserving the same explanation, since the plan's own acceptance criteria for Task 2 explicitly required the file to NOT contain that string.
- The plan's top-level `<verification>` block's `grep -rn "print(" mcp_servers/` matches three pre-existing docstring lines (`mcp_servers/idx_data/server.py:7`, `mcp_servers/idx_journal/server.py:14`, `mcp_servers/idx_journal/tools/writes.py:15`) that explain the "never print()" rule using the literal word "print()" -- none of these are actual `print()` calls, and all three predate this plan. Confirmed via `git show c0ee2ff:mcp_servers/idx_journal/tools/writes.py` that line 15 already existed before this plan's changes.
- `uv run mypy`'s full run reports the same 4 pre-existing, out-of-scope findings already logged in `deferred-items.md` by plan 08-01 (`engine/tests/test_record_override.py:289`, `engine/tests/test_daily_engine.py:349,351,353`) -- confirmed unrelated since this plan touched neither file.
- `uv run pytest -q`'s full suite exits 0; syrupy's own summary line reports "1 snapshot failed, 10 snapshots passed" as pre-existing report noise (already documented in plans 08-01/08-03/08-07's summaries), unrelated to any file this plan touches.

## Known Stubs

None. `commit_decision` is fully implemented and exercised end-to-end by its own tests; nothing here is scaffolding for a later plan to fill in.

## Threat Flags

None. This plan implements exactly the mitigations its own `<threat_model>` calls for (T-08-26 atomicity via two independent guarantees, T-08-06 both stores staged in one commit, T-08-27 pre-edit thesis_hash, T-08-03 fast-fail-then-authoritative CAS with `max_attempts=1`, T-08-28 mandatory non-blank reason, T-08-02 path safety reused from `_safe_path`, T-08-17 `assert_journal_writable` as the first statement, T-08-25 push-tolerance, T-08-29 SOLD-position refusal, T-08-30 stacked-prediction warning) -- no new network endpoint, auth path, or trust boundary beyond what the register anticipates.

## User Setup Required

None -- no external service configuration required.

## Next Phase Readiness

`commit_decision` is the only tool on `idx-journal` that can change `rating`/`conviction`, closing the loop plan 08-07 opened (structural exclusion on `UpdatePositionPatch`). `idx-journal` now exposes its full Phase 8 tool surface: 10 tools covering reads, everyday frontmatter/event-log writes, and the single transactional doorway for a rated call. Plan 08-09 (RUNBOOK) can document the exact commit subject/body format and the byte-snapshot rollback choice recorded here. No blockers for subsequent phase-8 plans.

---
*Phase: 08-mcp-services-idx-data-idx-journal*
*Completed: 2026-08-25*

## Self-Check: PASSED

All created/modified files confirmed present on disk (`mcp_servers/idx_journal/tools/writes.py`,
`engine/tests/test_commit_decision.py`, `engine/tests/test_idx_journal_writes.py`, this
SUMMARY.md). Both task commit hashes (`c9fa20f`, `d778edc`) confirmed present in
`git log --oneline`.
