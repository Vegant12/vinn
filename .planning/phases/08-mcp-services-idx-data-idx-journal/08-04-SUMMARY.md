---
phase: 08-mcp-services-idx-data-idx-journal
plan: 04
subsystem: mcp
tags: [fastmcp, postgres, frontmatter, ast-gate, cold-start, idx-data]

# Dependency graph
requires:
  - phase: 08-02
    provides: "mcp_servers/idx_data/server.py bootstrap, db.py fetch_one/fetch_all,
      tools/market.py's register(mcp) pattern and payload-model style"
provides:
  - "mcp_servers/idx_data/tools/corporate.py: get_financials, get_announcements,
    get_corporate_actions"
  - "mcp_servers/idx_data/tools/peers.py: get_peers reading frontmatter sector (D-09)"
  - "mcp_servers/idx_data/tools/triggers_risk.py: get_triggers, get_risk_report (D-10)"
  - "idx-data now registers exactly 14 named, typed tools -- every DSVC-01 concern covered"
  - "engine/tests/test_idx_data_no_general_query.py: DSVC-03 static gate, runs in the
    default pytest suite, fails on any general-query-shaped tool"
  - "engine/tests/test_idx_data_cold_start.py: DSVC-04 cold-start proof, a fresh server's
    first call is correct and a second fresh server sees a concurrent write"
affects: [08-06, 08-09]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "get_peers reads git frontmatter directly (read_thesis_file), never validates
      through PositionAdapter/WatchlistAdapter -- a schema failure on an unrelated field
      must not take out a read-only lookup"
    - "Schema/tool-list introspection uses `await mcp.list_tools()` called directly on the
      FastMCP server object, not `fastmcp.Client(mcp)` -- the Client path always triggers
      the server's lifespan (opens the connection pool via Settings), which requires the
      unrelated required `egress_label` setting even for a schema-only listing"
    - "A test that needs no Postgres is marked per-function (`@pytest.mark.integration`
      on only the DB-touching tests), never via a file-level `pytestmark`, whenever the
      same file must also carry unmarked, no-DB tests"
    - "get_peers' own tests set disposable env vars (IDX_EGRESS_LABEL, a fake unreachable
      IDX_POSTGRES_DSN) via monkeypatch rather than using pg_conn -- psycopg_pool's
      ConnectionPool(open=True) never blocks or raises against an unreachable DSN as long
      as .connection() is never called, which get_peers never does"

key-files:
  created:
    - mcp_servers/idx_data/tools/corporate.py
    - mcp_servers/idx_data/tools/peers.py
    - mcp_servers/idx_data/tools/triggers_risk.py
    - engine/tests/test_idx_data_peers.py
    - engine/tests/test_idx_data_no_general_query.py
    - engine/tests/test_idx_data_cold_start.py
  modified:
    - mcp_servers/idx_data/server.py
    - engine/tests/test_idx_data_tools.py

key-decisions:
  - "get_peers tests live in a NEW file (test_idx_data_peers.py), not appended to
    test_idx_data_tools.py -- that file carries a module-level `pytestmark =
    pytest.mark.integration` and the plan explicitly requires get_peers' tests to run
    unmarked in the default suite; pytest has no per-function un-marking mechanism, so
    splitting the file was the only way to satisfy the plan's own stated requirement."
  - "get_peers' tests still need Settings to construct (egress_label is required with no
    default) even though get_peers touches no Postgres, because entering any FastMCP
    Client session runs the server's lifespan unconditionally. Fixed by monkeypatching
    IDX_EGRESS_LABEL and a syntactically-valid-but-unreachable IDX_POSTGRES_DSN, verified
    empirically to open in ~0.02s with the connection error going only to stderr."
  - "test_idx_data_no_general_query.py introspects tools via direct `mcp.list_tools()`
    rather than the plan's literal `fastmcp.Client(mcp)` suggestion, for the identical
    reason -- Client(mcp) always trips the lifespan/Settings requirement, which would
    make this file need a live environment it explicitly must not need (it has to run in
    CI's plain `uv run pytest -q` job, which sets no IDX_* variable at all)."
  - "test_idx_data_cold_start.py marks only its two Postgres-backed tests with
    `@pytest.mark.integration` at the function level, not the whole file, so
    test_no_module_level_result_cache and the import/stdout smoke test still run in the
    default suite per the plan's explicit requirement for the smoke test."

patterns-established:
  - "Materiality-filter-dropped docstring sentence (get_financials, get_announcements)
    matches CONTEXT.md's Claude's Discretion resolution verbatim, wrapped across
    docstring lines the same way market.py's existing quoted sentences already are."

requirements-completed: [DSVC-01, DSVC-03, DSVC-04]

# Metrics
duration: ~25min
completed: 2026-08-25
---

# Phase 08 Plan 04: idx-data financials/announcements/CA, peers, triggers/risk, and the DSVC-03/04 gates Summary

**Completed idx-data's tool surface to exactly 14 named, typed tools (financials, announcements, corporate actions, peers, triggers, risk report added to the existing 8 market-data tools) and shipped a static no-general-query CI gate plus a cold-start/concurrent-write proof.**

## Performance

- **Duration:** ~25 min
- **Tasks:** 3 completed (Task 1 and Task 2 both TDD RED->GREEN; Task 3 is test-only, no production code)
- **Files modified:** 8 (6 created, 2 modified) across 5 commits

## Accomplishments
- `mcp_servers/idx_data/tools/corporate.py`: `get_financials` (period/statement filtering, `unmapped_tags` surfaced never dropped per DATA-12), `get_announcements` (newest-first with attachment URLs), `get_corporate_actions` (ratio stays a structured `ratio_old_shares`/`ratio_new_shares` integer pair per DATA-05, `subscription_price` non-null only for RIGHTS) -- all three clamp to `MAX_SERIES_ROWS`, return the explicit gap envelope on a miss, and drop blueprint §6.1's materiality filter with the exact sentence CONTEXT.md's Claude's Discretion calls for
- `mcp_servers/idx_data/tools/peers.py`: `get_peers` derives a peer set from frontmatter `sector` across BOTH `positions/*.md` and `watchlist/*.md`, tags each peer with its origin directory, excludes the subject ticker, and carries the exact D-09 `scope_note` string
- `mcp_servers/idx_data/tools/triggers_risk.py`: `get_triggers` (renamed from blueprint's `get_daily_triggers`; optional ticker filter, optional date, run-level counts stay whole-run even when ticker-filtered, `quiet=True` distinguishes "ran and found nothing" from the gap envelope's "never ran") and `get_risk_report` (latest-or-dated, includes PASS rows per RISK-06, `blocks`/`warns`/`passes` tallies)
- `idx-data` now registers exactly 14 tools: `get_announcements, get_corporate_actions, get_financials, get_flags, get_flow, get_index, get_indicators, get_macro, get_ohlcv, get_ownership, get_peers, get_quote, get_risk_report, get_triggers`
- `engine/tests/test_idx_data_no_general_query.py`: 6 tests, unmarked, in the default suite -- no forbidden tool/param names, no untyped `{"type": "object"}` parameter, every tool's output schema carries `as_of`/`source`/`data`, no SQL-mutation token or f-string-constructed SQL anywhere under `mcp_servers/idx_data/`, and the exact 14-name tool list is asserted so a 15th tool added without updating this test fails CI
- `engine/tests/test_idx_data_cold_start.py`: a fresh, `importlib.reload()`'d server's very first `get_quote` call returns the seeded row correctly; a second fresh server started after a concurrent `ohlcv` INSERT returns the NEW row (no stale cache); an AST walk over every module under `mcp_servers/` finds no module-level cache-shaped mutable; importing `mcp_servers.idx_data.server` as a subprocess produces empty stdout (Pitfall 3 -- a stray `print()` would silently corrupt the JSON-RPC stream)
- 61 total integration tests plus 11 no-DB tests all pass; `uv run pytest -q` (default suite, zero env vars, no Postgres) exits 0

## Task Commits

Each task was committed atomically, Tasks 1 and 2 following the RED->GREEN TDD gate; Task 3 is test-only (no production code to pair a feat commit with):

1. **Task 1: get_financials, get_announcements, get_corporate_actions** - `b8b4593` (test, RED) -> `6b2542f` (feat, GREEN)
2. **Task 2: get_peers, get_triggers, get_risk_report** - `760aaa5` (test, RED) -> `ce21d2a` (feat, GREEN)
3. **Task 3: DSVC-03 gate + DSVC-04 cold-start proof** - `04665ee` (test; no feat pairing -- this task adds zero production code, only assertions over the already-implemented 14-tool surface)

**Plan metadata:** this SUMMARY commit (made by the executor after this file)

_TDD gate sequence verified in git log: `test(...)` before `feat(...)` for both Task 1 and Task 2, each RED commit confirmed failing (`Unknown tool: '...'`) by temporarily stashing the corresponding implementation files before committing the test, then restoring and re-running for GREEN._

## Files Created/Modified
- `mcp_servers/idx_data/tools/corporate.py` - 3 tools, 7 payload models, bound-parameter SQL only
- `mcp_servers/idx_data/tools/peers.py` - `get_peers`, `PeerEntry`/`PeerSet` models, frontmatter glob-and-match
- `mcp_servers/idx_data/tools/triggers_risk.py` - `get_triggers`/`get_risk_report`, 4 payload models
- `mcp_servers/idx_data/server.py` - `_register_all` now imports and registers all four tool modules (market, corporate, peers, triggers_risk)
- `engine/tests/test_idx_data_tools.py` - +18 tests (10 financials/announcements/CA, 8 triggers/risk), plus insert helpers for `financials`/`announcements`/`corporate_actions`/`trigger_runs`/`triggers`/`risk_verdicts`
- `engine/tests/test_idx_data_peers.py` (new) - 5 unmarked get_peers tests, `no_db_settings` fixture, tmp_path frontmatter fixture writer
- `engine/tests/test_idx_data_no_general_query.py` (new) - 6 unmarked DSVC-03 gate tests
- `engine/tests/test_idx_data_cold_start.py` (new) - 4 tests (2 integration-marked, 2 unmarked) for DSVC-04

## Decisions Made
- Split `get_peers`' tests into a new file rather than appending to `test_idx_data_tools.py`, because that file's module-level `pytestmark = pytest.mark.integration` cannot be selectively removed per-function in pytest, and the plan is explicit that these tests must run unmarked (see key-decisions above for full reasoning).
- Introspect tool schemas via `await mcp.list_tools()` directly on the FastMCP object rather than the plan's literal `fastmcp.Client(mcp)` suggestion, in both the DSVC-03 gate and (implicitly, by not needing it) the cold-start file's non-DB tests -- empirically verified that `Client(mcp)` always triggers the lifespan (which requires the unrelated required `Settings.egress_label`), while `mcp.list_tools()` needs no environment at all. Same JSON Schema content is available either way; only the FastMCP `Tool` attribute names differ (`.parameters`/`.output_schema` vs. the MCP wire names `inputSchema`/`outputSchema`).
- `get_peers`' own behavioral tests (not just the schema gate) still need `Client(mcp)` to actually call the tool, so they satisfy `Settings.egress_label`/`postgres_dsn` via monkeypatched disposable values (a fake, syntactically valid, unreachable DSN) rather than `pg_conn` -- verified this opens in ~0.02s with no blocking, because `get_peers` never calls `.connection()`.
- Cold-start test file marks its two Postgres-dependent tests individually with `@pytest.mark.integration` rather than a file-level `pytestmark`, so the plan's explicit "NOT marked integration" requirement for the stdout-smoke-test and the module-cache-AST-walk test is satisfiable in the same file.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `.env` did not exist in this worktree**
- **Found during:** pre-task setup, before running any test
- **Issue:** Fresh git worktree; `.env` is gitignored and per-worktree, so `IDX_POSTGRES_DSN`/`IDX_POSTGRES_TEST_DSN`/`IDX_EGRESS_LABEL` were unset, blocking every integration test.
- **Fix:** Copied the existing `.env` from the main repo checkout (same running `docker compose` Postgres container's credentials), `chmod 600`. Same precedent as 08-02-SUMMARY.md, 04-03/04/05/06-SUMMARY.md.
- **Files modified:** `.env` (gitignored, not committed)
- **Commit:** N/A (not a tracked file)

**2. [Rule 1 - Bug] Materiality-sentence formatting used `sec6.1` instead of `§6.1`**
- **Found during:** Task 1 acceptance-criteria self-check
- **Issue:** First draft of the required verbatim materiality sentence used the ASCII substitute `sec6.1` rather than the `§` character the plan's quoted text actually specifies.
- **Fix:** Corrected both occurrences (`get_financials`, `get_announcements`) to use `§6.1`, matching `market.py`'s existing precedent for the same symbol.
- **Files modified:** `mcp_servers/idx_data/tools/corporate.py`
- **Commit:** `6b2542f`

**3. [Rule 3 - Blocking] `fastmcp.Client(mcp)` cannot be used for schema-only introspection in this codebase without a live environment**
- **Found during:** Task 3 implementation, before writing any assertions
- **Issue:** The plan's action text for `test_idx_data_no_general_query.py` says to list tools "through `fastmcp.Client(mcp)` in-memory (no Postgres needed -- schema generation does not touch the pool)". Empirically verified (with zero env vars and no `.env` file in cwd) that entering a `Client(mcp)` session -- even only to call `list_tools()`, never a tool -- unconditionally runs `mcp_servers/idx_data/server.py`'s `lifespan`, which calls `open_pool()` -> `resolve_dsn()` -> `get_settings()`, and `Settings.egress_label` is a REQUIRED field with no default (`engine/config.py`). This raises `pydantic_core.ValidationError` before any tool or schema is even touched -- which would make this DSVC-03 gate fail in exactly the CI job it must run in (the plain `uv run pytest -q` job sets no `IDX_*` variable at all).
- **Fix:** Introspect via `await mcp.list_tools()` called directly on the FastMCP server object instead. Verified this returns all 14 tools with zero environment variables set and never touches `lifespan_context`/Settings/the pool. Same JSON Schema content; attribute names are `.parameters`/`.output_schema` on FastMCP's `Tool` object rather than the MCP wire names `inputSchema`/`outputSchema`.
- **Files modified:** `engine/tests/test_idx_data_no_general_query.py`
- **Commit:** `04665ee`

**4. [Rule 3 - Blocking] `get_peers`' own tests need Settings even though `get_peers` touches no Postgres**
- **Found during:** Task 2 implementation, writing `test_idx_data_peers.py`
- **Issue:** Same root cause as deviation 3, but for an actual tool *call* (not just schema listing) via `Client(mcp)`: `get_peers` never touches Postgres, but the shared server's `lifespan` still opens a pool on every session, requiring `egress_label` to be set.
- **Fix:** Added a `no_db_settings` fixture that monkeypatches `IDX_EGRESS_LABEL` and a syntactically-valid-but-unreachable `IDX_POSTGRES_DSN`, then clears `get_settings`'s cache. Verified empirically that `ConnectionPool(open=True)` against an unreachable DSN opens in ~0.02s without blocking or raising (the connection error goes only to stderr, never stdout, and is never surfaced because `get_peers` never calls `.connection()`).
- **Files modified:** `engine/tests/test_idx_data_peers.py`
- **Commit:** `760aaa5` (test), unchanged in `ce21d2a` (feat)

**5. [Rule 1 - Bug] Ruff lint findings on first-draft test code**
- **Found during:** Task 1/2 verification (`uv run ruff check`)
- **Issue:** `datetime.timezone.utc` instead of the `datetime.UTC` alias (UP017); import-sort ordering in `peers.py`.
- **Fix:** `uv run ruff check --fix` on both files; re-ran the full test suite to confirm no behavior change.
- **Files modified:** `engine/tests/test_idx_data_tools.py`, `mcp_servers/idx_data/tools/peers.py`
- **Commit:** `6b2542f`, `ce21d2a`

---

**Total deviations:** 5 (1 environment setup, 4 auto-fixed correctness/CI-environment findings -- all Rule 1/Rule 3, all resolved without weakening any plan-specified behavior or acceptance criterion; deviations 3 and 4 are the same underlying discovery applied to two different test files)
**Impact on plan:** No scope creep. Deviations 3 and 4 are corrections to the plan's own literal suggestion of `fastmcp.Client(mcp)` for schema-only/no-DB scenarios -- the plan's stated *intent* ("no Postgres needed") is fully honored; only the specific API call needed adjusting to actually achieve it in this codebase, where a required-but-unrelated `egress_label` setting sits behind the same code path as the connection pool.

## Issues Encountered

**`anyio.run()` does not forward keyword arguments to the target coroutine function.** First draft of `test_idx_data_cold_start.py` called `anyio.run(_call_tool, mcp, "get_quote", ticker="BBCA")`, which raised `TypeError: run() got an unexpected keyword argument 'ticker'` -- `anyio.run` only accepts positional args for the wrapped function. Resolved by using the same `call_tool(mcp_server, name, **kwargs)` -> inner `async def _run()` -> `anyio.run(_run)` closure pattern already established in `test_idx_data_tools.py` and `test_idx_data_peers.py`, rather than inventing a new calling convention.

## Known Stubs

None. Every tool queries real tables/frontmatter and returns real data or an explicit gap; no hardcoded empty values, placeholder text, or unwired data sources were introduced.

## Threat Flags

None beyond what the plan's own `<threat_model>` already specifies (T-08-01 SQL injection, T-08-02 path traversal via `get_peers`, T-08-08 DoS via unbounded series, T-08-13 general-query-interface elevation, T-08-14 read-only-server-acquiring-a-write-path, T-08-15 stale-cache information disclosure, T-08-16 JSON-RPC framing corruption) -- all seven mitigations are implemented and exercised by this plan's tests exactly as specified: bound `%(name)s` parameters everywhere in `corporate.py`/`triggers_risk.py`, `get_peers` never builds a path from its `ticker` parameter, `MAX_SERIES_ROWS` clamping with `truncated` flags, the DSVC-03 static gate, the "no write token" grep, the AST module-cache walk plus the concurrent-write proof, and the subprocess stdout-emptiness assertion.

## User Setup Required

None - no external service configuration required. The disposable `idx_test` database and `docker compose` Postgres container (already running from prior phase work on `127.0.0.1:5433`) were reused; this plan's integration tests only needed `IDX_POSTGRES_TEST_DSN` set in the local, gitignored `.env`.

## Next Phase Readiness

- `mcp_servers.idx_data.server.mcp` now registers exactly 14 tools; DSVC-01 (all enumerated concerns), DSVC-03 (CI-enforced no-general-query gate), and DSVC-04 (cold-start + concurrent-write proof) are all satisfied for `idx-data`.
- `.mcp.json` still declares only the `idx-data` stdio entry (from 08-02); plan 08-06 adds `idx-journal`'s entry to the same file.
- The `register(mcp: FastMCP) -> None` per-tool-module pattern, the fetch-then-gap-envelope shape, and the `no_db_settings`/per-function-`@pytest.mark.integration` testing patterns established here (for tools whose tests don't need a live Postgres, but whose server-wide lifespan still requires Settings) are available precedent for `idx-journal`'s own tests in later plans.
- Plan 08-09 asserts the final combined tool count across both servers -- `idx-data`'s count (14) is now stable and explicit (`test_tool_count_is_explicit`).
- No blockers for 08-06/08-09.

---
*Phase: 08-mcp-services-idx-data-idx-journal*
*Completed: 2026-08-25*

## Self-Check: PASSED

All created files verified present on disk (`mcp_servers/idx_data/tools/corporate.py`,
`mcp_servers/idx_data/tools/peers.py`, `mcp_servers/idx_data/tools/triggers_risk.py`,
`engine/tests/test_idx_data_peers.py`, `engine/tests/test_idx_data_no_general_query.py`,
`engine/tests/test_idx_data_cold_start.py`, this SUMMARY.md). All 5 task commits
(`b8b4593`, `6b2542f`, `760aaa5`, `ce21d2a`, `04665ee`) confirmed present in `git log --oneline`.
