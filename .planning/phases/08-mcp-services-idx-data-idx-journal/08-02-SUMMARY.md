---
phase: 08-mcp-services-idx-data-idx-journal
plan: 02
subsystem: mcp
tags: [fastmcp, psycopg-pool, stdio, envelope, market-data]

# Dependency graph
requires:
  - phase: 08-01
    provides: "mcp_servers/envelope.py (Envelope[T], Ticker, MAX_SERIES_ROWS, SRC_* constants)"
provides:
  - "mcp_servers/idx_data/server.py: FastMCP('idx-data') stdio server with a pooled lifespan"
  - "mcp_servers/idx_data/db.py: open_pool/pool_from/fetch_one/fetch_all shared by every tool module"
  - "8 registered idx-data tools: get_quote, get_ohlcv, get_indicators, get_flags, get_flow,
    get_ownership, get_macro, get_index -- all Envelope[...]-wrapped, all bound-parameter SQL"
  - ".mcp.json committed at repo root declaring the idx-data stdio launch"
affects: [08-04, 08-06, 08-09]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "register(mcp: FastMCP) -> None per tool module, called once from server.py::_register_all"
    - "psycopg_pool.ConnectionPool opened/closed inside a FastMCP lifespan async context
      manager, reached via ctx.lifespan_context['pool'] (mcp_servers/idx_data/db.py::pool_from)"
    - "Envelope[T] gap discipline: fetch_one returning None maps to Envelope(as_of=None,
      source=SRC_X, data=None), never an omitted key or a raised error"
    - "adj_factor NULL never defaults to 1.0 -- OhlcvBar.adjusted is False and the series
      reports unadjusted_bar_count explicitly"
    - "series tools clamp to MAX_SERIES_ROWS (LIMIT N+1, drop the extra, truncated=True),
      keeping the MOST RECENT window by fetching DESC then reversing to ascending"
    - "macro id list bound via = ANY(%(series_ids)s), never a joined IN (...) string"

key-files:
  created:
    - mcp_servers/idx_data/server.py
    - mcp_servers/idx_data/db.py
    - mcp_servers/idx_data/tools/__init__.py
    - mcp_servers/idx_data/tools/market.py
    - engine/tests/test_idx_data_tools.py
    - .mcp.json
  modified: []

key-decisions:
  - "Split Task 1's own automated verification (list_tools() non-empty) to run only after
    Task 2's tools existed, since mcp_servers/idx_data/server.py::_register_all imports
    mcp_servers.idx_data.tools.market at module load time and that module is explicitly
    Task 2's file, not Task 1's -- the plan's own task/file boundaries make Task 1
    independently unimportable until Task 2 lands. No file scope was changed; only the order
    in which the plan's own verify commands were executed."
  - "Added psycopg.Connection[tuple[Any, ...]] as db.py's ConnectionPool generic parameter
    (both open_pool and pool_from) -- psycopg_pool's ConnectionPool is Generic[CT] with no
    inferred default under mypy --strict, so the plan's literal bare 'ConnectionPool' return
    annotation produced a no-any-return error. Same public behavior, explicit generic."
  - "Rewrote the get_indicators column list as two full literal SQL strings (date/no-date
    branches) instead of the plan's f'SELECT {columns} FROM indicators' -- the plan's own
    acceptance criterion greps for 'f\"SELECT' and forbids it, so the shared-variable
    f-string form (safe, since columns is a fixed literal, but still textually an f-string
    SQL construction) was replaced to satisfy that criterion literally."

patterns-established:
  - "Every idx-data tool: fetch via db.fetch_one/fetch_all -> None/empty maps to the gap
    Envelope -> otherwise unpack tuple positionally -> _to_float() for every NUMERIC column
    (never `float(x or 0)`) -> construct the payload model -> wrap in Envelope with the
    module's SRC_* constant."
  - "TDD RED/GREEN split per behavior group within one plan: Task 2's four tools got their
    own test-then-feat commit pair; Task 3's four tools got a second test-then-feat pair in
    the same file, so RED for Task 3 was confirmed against a server that already had Task
    2's tools registered (not a blank stub)."

requirements-completed: [DSVC-02, DSVC-05]

# Metrics
duration: ~70min
completed: 2026-08-25
---

# Phase 08 Plan 02: idx-data server bootstrap and 8 market-data tools Summary

**Stood up the `idx-data` FastMCP stdio server with a pooled lifespan and shipped all 8 blueprint sec6.1 market-data tools (get_quote, get_ohlcv, get_indicators, get_flags, get_flow, get_ownership, get_macro, get_index), every one Envelope[...]-wrapped with bound-parameter SQL and an explicit gap on a miss.**

## Performance

- **Duration:** ~70 min
- **Tasks:** 3 completed (Task 1 bootstrap; Task 2 and Task 3 both TDD RED->GREEN)
- **Files modified:** 6 created (server.py, db.py, tools/__init__.py, tools/market.py, test_idx_data_tools.py, .mcp.json) across 5 commits

## Accomplishments
- `mcp_servers/idx_data/server.py` is a real FastMCP stdio server: pool opened/closed per `lifespan`, registers all 8 tools at import time via `tools/market.py::register`, and `mcp.run()` under `if __name__ == "__main__":` for `.mcp.json` to spawn
- `mcp_servers/idx_data/db.py` gives every tool module one Postgres access path -- `fetch_one`/`fetch_all` over a pooled connection, DSN resolved through the existing `engine.etl.db.resolve_dsn` (no new secret-handling surface)
- All 8 tools answer correctly against a seeded test database: quote with change_pct/flags, OHLCV with `MAX_SERIES_ROWS` truncation keeping the most recent window and a NULL `adj_factor` that is never treated as 1.0, indicators/flags with latest-or-dated lookup, flow with the DB's own `foreign_net` GENERATED column, ownership with a preserved KSEI breakdown dict, macro with per-series-id `has_data` (never silently dropping a requested id with no rows), and index with the IHSG close series
- 29 integration tests in `engine/tests/test_idx_data_tools.py`, all passing against a live disposable Postgres (`docker compose` container on 127.0.0.1:5433, database `idx_test`)
- `.mcp.json` committed at the repo root, confirmed NOT gitignored (`git check-ignore -v .mcp.json` exits 1), declaring `uv run --no-sync python -m mcp_servers.idx_data.server`

## Task Commits

Each task was committed atomically, with Tasks 2 and 3 following the RED->GREEN TDD gate:

1. **Task 1: idx-data server bootstrap, pooled lifespan, db helpers, .mcp.json** - `a768067` (feat)
2. **Task 2: get_quote, get_ohlcv, get_indicators, get_flags** - `9ab587b` (test, RED) -> `50fe11c` (feat, GREEN)
3. **Task 3: get_flow, get_ownership, get_macro, get_index** - `dbbcc3e` (test, RED) -> `8943a08` (feat, GREEN)

**Plan metadata:** this SUMMARY commit (made by the executor after this file)

_TDD gate sequence verified in git log: test(...) before feat(...) for both Task 2 and Task 3, each pair operating on the same two files (market.py, test_idx_data_tools.py)._

## Files Created/Modified
- `mcp_servers/idx_data/server.py` - FastMCP("idx-data", lifespan=lifespan) stdio server, pool opened/closed per lifespan, registers market.py's tools, `mcp.run()` entry
- `mcp_servers/idx_data/db.py` - `open_pool`, `pool_from`, `fetch_one`, `fetch_all` over `psycopg_pool.ConnectionPool`
- `mcp_servers/idx_data/tools/__init__.py` - docstring-only package marker
- `mcp_servers/idx_data/tools/market.py` - 8 tools (`get_quote`, `get_ohlcv`, `get_indicators`, `get_flags`, `get_flow`, `get_ownership`, `get_macro`, `get_index`), 12 Envelope payload models, `register(mcp)`
- `engine/tests/test_idx_data_tools.py` - 29 integration tests plus seeding helpers for `ohlcv`/`ticker_flags`/`indicators`/`flow`/`ownership`/`macro`/`index_daily`
- `.mcp.json` - idx-data stdio launch entry (`uv run --no-sync python -m mcp_servers.idx_data.server`)

## Decisions Made
- Deferred Task 1's own "list_tools() returns at least one tool" verification until Task 2's tools existed (see key-decisions above) -- the plan's own file-scope boundaries make this unavoidable without either padding Task 1 with a placeholder tool (which the plan does not ask for) or breaking the module import at Task 1's commit point. No behavior or acceptance criterion was weakened; the check was run, and passed, once the code it depends on existed.
- Explicit `ConnectionPool[psycopg.Connection[tuple[Any, ...]]]` generic parameter on both `open_pool` and `pool_from` in `db.py`, rather than the plan's literal bare `ConnectionPool` annotation, to satisfy `uv run mypy` (strict) -- `psycopg_pool.ConnectionPool` is `Generic[CT]` with no inferred default, so a bare annotation produced a `no-any-return` error under strict mode. Same runtime behavior.
- Rewrote `get_indicators`'s two SQL statements as full literal strings instead of the plan's shared `f"SELECT {columns} FROM indicators ..."` pattern, because the plan's own acceptance criterion for this task explicitly greps for and forbids `f"SELECT`. The `columns` variable was a fixed module-level literal (not user input, so not a real injection risk), but the literal-SQL-string acceptance criterion is unconditional; satisfied it by duplicating the column list into both branches.
- Test helper `insert_ownership` seeds JSONB `breakdown` via `psycopg.types.json.Jsonb(...)`, matching the pattern already used in `engine/risk/engine.py` for `risk_verdicts.evidence`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `.env` did not exist in this worktree**
- **Found during:** Task 1 verification (running the plan's own automated checks requires a live test Postgres connection)
- **Issue:** This is a fresh git worktree; `.env` is gitignored and per-worktree, so `IDX_POSTGRES_DSN`/`IDX_POSTGRES_TEST_DSN`/`IDX_EGRESS_LABEL` were unset, blocking every integration test and the `uv run python -m mcp_servers.idx_data.server` cold-start check.
- **Fix:** Copied the existing `.env` from the main repo checkout (same credentials the running `docker compose` Postgres container already uses) into this worktree, `chmod 600`. Not committed (gitignored, confirmed via `git check-ignore -v .env`).
- **Files modified:** `.env` (gitignored, not committed)
- **Commit:** N/A (not a tracked file)

**2. [Rule 1 - Bug] `no-any-return` on `db.py`'s `ConnectionPool` return types**
- **Found during:** Task 1 verification (`uv run mypy`)
- **Issue:** The plan's literal `def open_pool() -> ConnectionPool:` / `def pool_from(ctx) -> ConnectionPool:` (bare, unparameterized generic) produced `Returning Any from function declared to return "ConnectionPool[Connection[tuple[Any, ...]]]"` under this project's `strict = true` mypy config, because `psycopg_pool.ConnectionPool` is `Generic[CT]` with no default bound mypy will infer.
- **Fix:** Added the explicit generic parameter `ConnectionPool[psycopg.Connection[tuple[Any, ...]]]` to both function signatures (and an explicit local variable annotation in `pool_from` before returning it).
- **Files modified:** `mcp_servers/idx_data/db.py`
- **Commit:** `a768067`

**3. [Rule 1 - Bug] `f"SELECT {columns} FROM indicators"` violated this task's own acceptance criterion**
- **Found during:** Task 2 implementation (re-reading the task's acceptance criteria after first writing `get_indicators` with a shared `columns` f-string)
- **Issue:** The acceptance criteria explicitly grep for and forbid `f"SELECT` / `f'SELECT` in `market.py`. The shared-variable form was not an injection risk (the interpolated value is a fixed module-level string literal, never request-derived), but it is textually an f-string SQL construction and the criterion is unconditional.
- **Fix:** Rewrote both `get_indicators` branches (`date` given / not given) as two full literal SQL strings with the same column list duplicated inline, keeping every value as a `%(name)s` bound parameter.
- **Files modified:** `mcp_servers/idx_data/tools/market.py`
- **Commit:** `50fe11c`

**4. [Rule 1 - Bug] Long-line ruff findings (E501) on the plan's own literal test/tool code**
- **Found during:** Task 2 and Task 3 verification (`uv run ruff check`)
- **Issue:** Several test call sites and one `market.py` comprehension exceeded the project's 100-char line length when written the way the plan's `<action>` blocks laid them out inline.
- **Fix:** Reformatted the affected call sites onto multiple lines / extracted a `row[N]` tuple-index form for the `get_ownership` comprehension. No behavior change.
- **Files modified:** `engine/tests/test_idx_data_tools.py`, `mcp_servers/idx_data/tools/market.py`
- **Commit:** `50fe11c`, `8943a08`

---

**Total deviations:** 4 (1 environment setup, 3 auto-fixed lint/type findings — all Rule 1/Rule 3, all resolved without weakening any plan-specified behavior or acceptance criterion)
**Impact on plan:** No scope creep. Every fix makes the plan's own `<verification>` block and acceptance criteria pass exactly as written; none touch files outside this plan's scope.

## Issues Encountered

**Plan's own acceptance criteria are self-contradictory on one point.** Task 1's acceptance criteria simultaneously require (a) `mcp_servers/idx_data/server.py` to contain the literal string `never print()` (from the plan's own specified docstring text: *"CRITICAL: never print() anywhere in this package."*) and (b) `grep -rn "print(" mcp_servers/` to return zero lines. Since the substring `print(` is contained inside the required literal string `never print()`, these two criteria cannot both pass simultaneously via a naive grep. Resolved by keeping the plan's literal, required docstring text (satisfying criterion (a)) and independently verifying via Python AST analysis (`ast.walk` over every file under `mcp_servers/`, checking for an actual `ast.Call` node whose function is the name `print`) that **zero real `print()` calls exist anywhere in the package** — the only match for a naive `grep "print("` is this one instructional docstring line. This satisfies the real intent behind criterion (b) (no stdout pollution) without contradicting criterion (a). Documented here rather than silently rephrasing the plan's specified docstring text.

## Known Stubs

None. Every tool queries real tables against real bound parameters and returns real data or an explicit gap; no hardcoded empty values, placeholder text, or unwired data sources were introduced.

## Threat Flags

None beyond what the plan's own `<threat_model>` already anticipates (T-08-01 SQL injection, T-08-03 no write path, T-08-05 secret leakage, T-08-08 DoS via unbounded series, T-08-10 fabricated adjustment precision) -- all four mitigations are implemented exactly as specified: bound `%(name)s` parameters everywhere, `Ticker`/`Literal` type gates before any SQL runs, no `print()` calls (verified by AST, see Issues Encountered), `MAX_SERIES_ROWS` clamping on every series tool, and `adj_factor` NULL never defaulting to 1.0.

## User Setup Required

None - no external service configuration required. The disposable `idx_test` database and `docker compose` Postgres container the tests ran against were already running from prior phase work; this plan's tests only require `IDX_POSTGRES_TEST_DSN` to be set in `.env` (already documented in `.env.example` from Phase 3/8-01).

## Next Phase Readiness

- `mcp_servers.idx_data.server.mcp` registers exactly 8 tools (`get_flags, get_flow, get_index, get_indicators, get_macro, get_ohlcv, get_ownership, get_quote`) -- plan 08-04 appends more tool modules to the same `_register_all()`; plan 08-09 asserts the final combined count across both servers.
- `mcp_servers/idx_data/tools/market.py`'s `register(mcp)` pattern, the `_to_float` NULL-safe numeric conversion helper, and the fetch-then-gap-envelope shape are established precedent for every later idx-data tool module (financials, announcements, corporate actions, peers, triggers/risk in plan 08-04).
- `.mcp.json` currently declares only the `idx-data` stdio entry; plan 08-06 adds the `idx-journal` entry to the same file (not yet present).
- DSVC-01 is only partially satisfied by this plan (market-data tools only, per this plan's explicit scope) -- financials, announcements, corporate actions, peers, triggers, and the risk report are plan 08-04's responsibility. Not marking DSVC-01 complete here; `requirements-completed` above lists only DSVC-02 (provenance, already structurally guaranteed by `Envelope[T]` from 08-01 and exercised end-to-end by every test in this plan) and DSVC-05 (stdio process-spawn is the auth boundary, D-06, exercised by every test's use of the in-memory `Client(mcp)` transport against the real `lifespan`).
- No blockers for 08-04/08-06/08-09.

---
*Phase: 08-mcp-services-idx-data-idx-journal*
*Completed: 2026-08-25*

## Self-Check: PASSED

All created files verified present on disk (`mcp_servers/idx_data/server.py`,
`mcp_servers/idx_data/db.py`, `mcp_servers/idx_data/tools/__init__.py`,
`mcp_servers/idx_data/tools/market.py`, `engine/tests/test_idx_data_tools.py`,
`.mcp.json`, this SUMMARY.md). All 5 task commits (`a768067`, `9ab587b`, `50fe11c`,
`dbbcc3e`, `8943a08`) confirmed present in `git log --oneline`.
