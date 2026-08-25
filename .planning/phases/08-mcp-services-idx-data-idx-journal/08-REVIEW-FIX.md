---
phase: 08-mcp-services-idx-data-idx-journal
fixed_at: 2026-08-25T12:36:18Z
review_path: .planning/phases/08-mcp-services-idx-data-idx-journal/08-REVIEW.md
iteration: 1
findings_in_scope: 3
fixed: 3
skipped: 0
status: all_fixed
---

# Phase 08: Code Review Fix Report

**Fixed at:** 2026-08-25T12:36:18Z
**Source review:** .planning/phases/08-mcp-services-idx-data-idx-journal/08-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 3 (fix_scope: critical_warning -- CR-* and WR-* only; IN-01/IN-02 out of scope)
- Fixed: 3
- Skipped: 0

## Fixed Issues

### WR-01: `truncated` flag reports false positives on four idx-data series tools

**Files modified:** `mcp_servers/idx_data/tools/corporate.py`, `mcp_servers/idx_data/tools/market.py`, `engine/tests/test_idx_data_tools.py`
**Commit:** 4e6c04d
**Applied fix:** Changed `get_financials`, `get_announcements`, and `get_corporate_actions`
(`corporate.py`) and `get_flow` (`market.py`) to fetch `limit + 1` rows via SQL `LIMIT`, then
compute `truncated = len(rows) > limit` and slice back down to `limit` before building the
response -- the same pattern already used correctly by `get_ohlcv`/`get_index`. Added four
regression tests (`test_get_flow_exact_limit_row_count_is_not_truncated`,
`test_get_financials_exact_limit_row_count_is_not_truncated`,
`test_get_announcements_exact_limit_row_count_is_not_truncated`,
`test_get_corporate_actions_exact_limit_row_count_is_not_truncated`) asserting
`truncated is False` when the available row count exactly equals the requested limit/window.
Verified against a live Postgres test database (`--run-integration`): all 51 tests in
`test_idx_data_tools.py` pass (47 pre-existing + 4 new).

### WR-02: `get_peers` can crash on any malformed sibling frontmatter file

**Files modified:** `mcp_servers/idx_data/tools/peers.py`, `engine/tests/test_idx_data_peers.py`
**Commit:** 3492ca0
**Applied fix:** Replaced direct `metadata["sector"]` / `["name"]` / `["status"]` /
`["last_reviewed"]` indexing in `get_peers()` with `.get()`-based, None-safe lookups. A sibling
entry missing `sector` (or missing `name`/`last_reviewed`, the other fields `PeerEntry` requires)
is now excluded as a non-match instead of raising `KeyError` for every ticker's peer lookup. The
subject ticker's own missing-`sector` case now falls through to the existing gap envelope rather
than crashing. Added regression test
`test_get_peers_malformed_sibling_frontmatter_is_skipped_not_fatal`, which writes a sibling
`positions/BROKEN.md` with no `sector` key and asserts `get_peers` still returns the correct
peer set for a well-formed ticker, excluding the broken sibling. All 6 tests in
`test_idx_data_peers.py` pass (5 pre-existing + 1 new); no live Postgres required for this file.

### WR-03: `commit_decision` can raise a raw `KeyError` instead of a `ToolError` on malformed frontmatter

**Files modified:** `mcp_servers/idx_journal/tools/writes.py`, `engine/tests/test_commit_decision.py`
**Commit:** eab5289
**Applied fix:** In `_build_transaction()`, added an explicit guard immediately after reading
`current = dict(post.metadata)` that checks `rating`, `conviction`, and `security_id` are present
and raises `ToolError(f"{rel_path} is missing required field {field!r}; cannot commit a decision")`
before any of the three fields are read by direct indexing -- matching the module's existing
typed-error vocabulary (`ToolError`/`CASConflict`) used for every other refusal path. Added
regression test `test_build_transaction_missing_rating_field_raises_tool_error`, which strips the
`rating:` line from a seeded position file, commits the corruption, and asserts `_build_transaction`
raises `ToolError` (not `KeyError`) mentioning the missing field. All 32 tests in
`test_commit_decision.py` pass (31 pre-existing + 1 new); the related
`test_idx_journal_writes.py` (24 tests) also verified passing, unaffected by this change.

## Skipped Issues

None -- all in-scope findings (WR-01, WR-02, WR-03) were fixed. IN-01 and IN-02 were not
attempted: `fix_scope` for this run is `critical_warning`, which excludes Info-level findings.

---

_Fixed: 2026-08-25T12:36:18Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
