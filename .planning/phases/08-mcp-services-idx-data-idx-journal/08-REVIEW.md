---
phase: 08-mcp-services-idx-data-idx-journal
reviewed: 2026-08-25T11:53:06Z
depth: standard
files_reviewed: 47
files_reviewed_list:
  - .env.example
  - .github/workflows/ci.yml
  - .mcp.json
  - RUNBOOK.md
  - docker-compose.yml
  - engine/config.py
  - engine/journal/cas.py
  - engine/ledger/store.py
  - engine/schema/override.py
  - engine/tests/test_brief_render.py
  - engine/tests/test_commit_decision.py
  - engine/tests/test_daily_engine.py
  - engine/tests/test_daily_engine_idempotent.py
  - engine/tests/test_idx_data_cold_start.py
  - engine/tests/test_idx_data_envelope.py
  - engine/tests/test_idx_data_no_general_query.py
  - engine/tests/test_idx_data_peers.py
  - engine/tests/test_idx_data_tools.py
  - engine/tests/test_idx_journal_cas.py
  - engine/tests/test_idx_journal_reads.py
  - engine/tests/test_idx_journal_writes.py
  - engine/tests/test_journal_health.py
  - engine/tests/test_journal_lock_retrofit.py
  - engine/tests/test_ledger_store.py
  - engine/tests/test_phase8_coverage.py
  - engine/tests/test_record_override.py
  - engine/tests/test_repo_layout.py
  - engine/tests/test_scorecard.py
  - engine/tests/test_settings.py
  - engine/tests/test_update_position_schema.py
  - mcp_servers/__init__.py
  - mcp_servers/envelope.py
  - mcp_servers/idx_data/__init__.py
  - mcp_servers/idx_data/db.py
  - mcp_servers/idx_data/server.py
  - mcp_servers/idx_data/tools/__init__.py
  - mcp_servers/idx_data/tools/corporate.py
  - mcp_servers/idx_data/tools/market.py
  - mcp_servers/idx_data/tools/peers.py
  - mcp_servers/idx_data/tools/triggers_risk.py
  - mcp_servers/idx_journal/__init__.py
  - mcp_servers/idx_journal/health.py
  - mcp_servers/idx_journal/server.py
  - mcp_servers/idx_journal/tools/__init__.py
  - mcp_servers/idx_journal/tools/reads.py
  - mcp_servers/idx_journal/tools/writes.py
  - pyproject.toml
  - scripts/daily_engine.py
  - scripts/record_override.py
  - uv.lock
findings:
  critical: 0
  warning: 3
  info: 2
  total: 5
status: issues_found
---

# Phase 08: Code Review Report

**Reviewed:** 2026-08-25T11:53:06Z
**Depth:** standard
**Files Reviewed:** 47 (uv.lock is a generated lockfile, scanned but not reviewed as source)
**Status:** issues_found

## Summary

This phase ships two FastMCP servers (`idx-data`, read-only over Postgres; `idx-journal`,
read/write over git) plus the compare-and-swap/lock primitive in `engine/journal/cas.py` and the
daily orchestrator/override scripts that share it. The codebase is unusually well-documented:
every non-obvious design decision (D-xx) is justified inline, accepted risks are recorded rather
than hidden, and the CI workflow enforces the phase's own durable guarantees (`DSVC-03/04`,
`JRNL-02..07`) with dedicated gates. No SQL injection, path traversal, hardcoded secrets, or
authentication-bypass issues were found — every SQL statement is a fixed literal with bound
`%(name)s` parameters, every caller-influenced path is built from a `^[A-Z]{4}$`-constrained
`Ticker` type or a fixed dict and re-checked with `is_relative_to`, and stdio process-spawn is the
documented (and reasonable, for this single-user, locally-spawned deployment) authentication
boundary.

The issues found are correctness bugs in response metadata (a `truncated` flag that can report a
false positive) and two robustness gaps where malformed input data could raise an unhandled
exception instead of a clean, typed error. None of these touch the write-path atomicity
guarantees (JRNL-02/03/04), which are carefully built and already have dedicated race-simulation
tests.

## Warnings

### WR-01: `truncated` flag reports false positives on four idx-data series tools

**File:** `mcp_servers/idx_data/tools/corporate.py:131` (`get_financials`), `:176`
(`get_announcements`), `:223` (`get_corporate_actions`); `mcp_servers/idx_data/tools/market.py:525`
(`get_flow`)

**Issue:** These four tools compute `truncated` as `len(rows) >= limit` (or, for `get_flow`,
`len(rows) >= MAX_SERIES_ROWS and days >= MAX_SERIES_ROWS`), where the SQL query itself is bound
by `LIMIT %(limit)s`. Because the query can never return more than `limit` rows, `len(rows)` can
never exceed `limit` — so this condition is equivalent to `len(rows) == limit`. That is true both
when there is genuinely more data beyond the window (a real truncation) **and** when the requested
window happens to contain exactly `limit` matching rows and nothing more. The tool cannot tell
these two cases apart because it never asks for `limit + 1` rows.

Contrast this with `get_ohlcv` (`market.py:301-311`) and `get_index` (`market.py:634-650`), which
correctly query `LIMIT %(limit)s` with `limit = MAX_SERIES_ROWS + 1` and then check
`len(rows) > MAX_SERIES_ROWS` before slicing back down to `MAX_SERIES_ROWS` — the correct pattern,
already present twice in the same file.

Practical impact: a caller (including an LLM agent reading `Envelope.data.truncated`) can be told
`truncated: true` for a ticker whose entire history was actually returned, and may spend an
unnecessary follow-up call trying to "page" past a boundary that does not exist. The existing test
`test_get_flow_clamps_days_and_reports_truncated`
(`engine/tests/test_idx_data_tools.py:590-602`) only exercises the true-positive case (510 rows
inserted, 500 requested) and does not cover the false-positive case (exactly `limit` rows), so the
bug is not currently caught by CI.

**Fix:** Fetch one extra row and check `>`, matching `get_ohlcv`/`get_index`:
```python
# corporate.py::get_financials, illustrative
fetch_limit = min(periods * 4, MAX_SERIES_ROWS) + 1
rows = fetch_all(ctx, "... LIMIT %(limit)s", {..., "limit": fetch_limit})
...
truncated = len(rows) > MAX_SERIES_ROWS  # or > requested limit, after re-deriving it
kept = rows[:MAX_SERIES_ROWS]
```
Apply the same `limit + 1` / `> limit` pattern to `get_announcements`, `get_corporate_actions`,
and `get_flow`, and add a regression test asserting `truncated is False` when the row count
exactly equals the requested limit/window.

### WR-02: `get_peers` can crash on any malformed sibling frontmatter file

**File:** `mcp_servers/idx_data/tools/peers.py:74-101`

**Issue:** `_load_entries()` deliberately does **not** validate frontmatter through
`PositionAdapter`/`WatchlistAdapter` (by design, per the module docstring: "a schema failure on an
unrelated field must not take out a read-only lookup"). However, `get_peers()` then directly
indexes `metadata["sector"]`, `metadata["name"]`, `metadata["status"]`, and
`metadata["last_reviewed"]` (lines 76-77, 88, 90, 95-99) with no `.get()`/default, for **every**
entry in `positions/*.md` ∪ `watchlist/*.md`, not just the queried ticker. If any single sibling
file is missing one of these keys (e.g. a `sector` field that was accidentally omitted or is still
`None`), `get_peers(ticker=...)` raises an unhandled `KeyError` for every ticker's peer lookup, not
just the malformed one — directly contradicting the stated intent that "a schema failure on an
unrelated field must not take out a read-only lookup."

In practice `STATE-04`/`STATE-09` CI schema gates (`validate_positions`/`validate_watchlist`)
reduce the odds of this landing on `main`, but this tool intentionally reads without going through
that same validation, so it has no independent guarantee at call time (e.g. a file edited but not
yet re-validated, or a future field made optional in the schema but still assumed present here).

**Fix:** Use `.get()` with an explicit skip/None-safe default for every field read from a
*sibling* entry (only the values shown to the caller, `PeerEntry`, need to be present), and treat
a sibling with a missing `sector` as simply not matching rather than crashing the whole call:
```python
for entry_ticker, metadata, origin in entries:
    if entry_ticker == ticker:
        continue
    sector_val = metadata.get("sector")
    if sector_val is None or str(sector_val).strip().lower() != subject_sector:
        continue
    ...
    status=str(metadata.get("status", "")),
```

### WR-03: `commit_decision` can raise a raw `KeyError` instead of a `ToolError` on malformed frontmatter

**File:** `mcp_servers/idx_journal/tools/writes.py:366-368`

**Issue:** `_build_transaction()` reads `current["rating"]`, `current["conviction"]`, and
`current["security_id"]` by direct indexing, before the `status == "HOLDING"` check (line 370) and
before any `PositionAdapter` validation is run on the pre-edit state. Every other failure path in
this module (missing file, CAS conflict, invalid merged frontmatter, invalid patch) is surfaced as
a typed `ToolError`/`CASConflict` with an actionable message; a `positions/<T>.md` file missing one
of these three fields instead raises a bare `KeyError`, which propagates as an unhandled exception
rather than the module's otherwise-consistent error vocabulary. Since `commit_decision` is the
*only* tool that may set rating/conviction (JRNL-05), and its docstring promises "or writes none of
them," a clean, typed refusal here is what the rest of the file's error handling implies should
happen.

CI's `validate_positions` schema gate makes this unlikely in the committed tree, but this code
path runs against whatever is on disk at call time — including a file mid-edit by another
process/tool call, not only what is committed.

**Fix:** Guard the three lookups explicitly and raise `ToolError` with the same phrasing style used
elsewhere in this module:
```python
for field in ("rating", "conviction", "security_id"):
    if field not in current:
        raise ToolError(f"{rel_path} is missing required field {field!r}; cannot commit a decision")
old_rating = str(current["rating"])
old_conviction = int(str(current["conviction"]))
security_id = UUID(str(current["security_id"]))
```

## Info

### IN-01: `append_event`'s `report_path` pattern does not actually block `..` traversal sequences

**File:** `mcp_servers/idx_journal/tools/writes.py:593`

**Issue:** The docstring for `append_event` states `report_path`'s regex "constrains it to a
markdown path under reports/ so a caller-supplied string cannot escape into a traversal
(T-08-02)." The actual pattern, `r"^reports/[A-Za-z0-9/._-]+\.md$"`, allows `.` and `/` as
ordinary characters, so a string like `reports/../../etc/passwd.md` matches it (starts with
`reports/`, every remaining character is in the allowed class, ends in `.md`). This is not
currently exploitable — `report_path` is stored purely as a display string in the rendered event
row (`_render_event_row`) and is never used to open, read, or write a file — but the code comment
overstates what the regex itself guarantees, which could mislead a future change that starts
dereferencing this field.

**Fix:** Either tighten the regex to disallow `..` segments (e.g. reject any path segment equal to
`..`), or soften the comment to say the field is traversal-*safe* only because it is display-only
and never dereferenced, not because the pattern itself blocks `..`.

### IN-02: `record_override.py`'s duplicate check has no error handling for a corrupt ledger line

**File:** `scripts/record_override.py:121-137`

**Issue:** `is_duplicate()` calls `json.loads(line)` on every non-blank line of
`ledger/overrides.jsonl` with no `try`/`except`. Unlike `engine/ledger/store.py::read_predictions`
(which raises a typed `LedgerFormatError` naming the file and line number for exactly this
situation), a single malformed line here would raise an unhandled `json.JSONDecodeError` with no
file/line context, aborting the whole `record_override.py` run — including the append that would
otherwise have already happened, since `is_duplicate` runs before `append_entry`.

**Fix:** Wrap the `json.loads` call and re-raise with the file path and line number, or catch and
skip with a printed warning, consistent with how `read_predictions` handles the analogous case for
the prediction ledger.

---

_Reviewed: 2026-08-25T11:53:06Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
