# Phase 8: MCP Services (idx-data, idx-journal) - Research

**Researched:** 2026-08-25
**Domain:** FastMCP 3.x stdio servers (Python) + local git-backed optimistic concurrency
**Confidence:** HIGH for FastMCP mechanics and git CAS mechanics (both empirically verified in this session against a scratch repo and a real subprocess); MEDIUM for DSVC-04 "statelessness" interpretation (a design judgment, not a documented FastMCP feature); LOW-MEDIUM for exact idx-journal tool signature list (Claude's Discretion per CONTEXT.md, blueprint table is stale in one place already).

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Journal write mechanism (supersedes a flagged PROJECT.md decision)**
- **D-01:** `idx-journal` writes via plain local `git` CLI (`subprocess` add/commit/push) on the real working tree — the same mechanism `daily_engine.py` and `scripts/record_override.py` already use. This reverses PROJECT.md's GitHub GraphQL `createCommitOnBranch` decision. No GraphQL API, no second git-write code path, no new token-scoping decision.
- **D-02:** `idx-journal` operates on the **same working tree** `daily_engine.py` already commits to — not a separate clone. Two processes (interactive chat write, scheduled cron commit) can genuinely race on the same tree — exactly the scenario JRNL-02's compare-and-swap has to survive.
- **D-03:** Concurrent writers are serialized with an **advisory file lock (`flock`) around the git write critical section, plus a local HEAD compare-and-swap** (and a per-field prior-blob check, JRNL-03) before committing. No remote CAS via GitHub's API — the race is local. A losing writer re-reads and retries within a bound.
- **D-04:** A local commit stands on its own even if the subsequent `git push` fails — matching `daily_engine.py`'s `_push()` precedent exactly. Push failure is logged/retried, not rolled back.

**Transport & auth**
- **D-05:** Both servers run as **local subprocesses over stdio**, launched by Claude Code via `.mcp.json` — no network exposure, no OAuth, no public deployment.
- **D-06:** DSVC-05's "access is authenticated" requirement is satisfied by the **stdio process boundary itself**. No separate read-only vs. write token split.
- **D-07:** Phase 8 does **not** attempt an early reachability probe for Spike 3 (deferred to Phase 9). Do not reintroduce this as a research recommendation.

**idx-data tool surface**
- **D-08:** **One named, typed tool per DSVC-01 concern** (not grouped/bundled tools). Blueprint §6.1 tool table is the starting signature set — `screen` is explicitly excluded (M6 scope).
- **D-09:** `get_peers` reads **frontmatter `sector`** (from `positions/*.md` and `watchlist/*.md`) in addition to Postgres — there is no sector/peers table in `infra/schema.sql`. Thin peer set scoped to the 7 tracked tickers.
- **D-10:** `get_triggers`/`get_risk` default to the **latest `trigger_run`/`risk_verdict`** for a ticker, with an optional date parameter for a specific historical run.
- **D-11:** Every `idx-data` tool response uses a **shared response envelope** (a common Pydantic base — `as_of`, `source`, `data`, explicit nulls/gaps).

**`commit_decision()` write semantics (JRNL-04)**
- **D-12:** `thesis_hash` / `thesis_hash_commit` on `PredictionRow` reference the **pre-edit HEAD** — the blob sha and commit sha of the position file *as it stood before this call*, computed via `git hash-object` on current content before any write happens.
- **D-13:** JRNL-05 is enforced by **two distinct tools, field-checked at the schema level** — `update_position(fields)` whose Pydantic model structurally excludes `rating`/`conviction`; `commit_decision(rating, conviction, reason, ...)` is the only tool that can touch them.
- **D-14:** `commit_decision()` requires a **mandatory free-text reason** parameter, mirroring OVR-01. `PredictionRow.note` stays optional on the schema.
- **D-15:** Commit messages follow the repo's existing `prefix(REQ-ID): subject` convention — e.g. `journal(JRNL-04): BBCA HOLD conv3 -> SELL conv4 -- T_STOP breached 2026-08-24, ...`.

### Claude's Discretion
- Exact final tool name list and signatures for `idx-data`/`idx-journal` — blueprint §6 gives a starting signature table; DSVC-01/JRNL-01..07 are the binding requirements. Resolve any gap between the two in favor of the requirements.
- `write_analysis_artifact` / `read_analysis_artifacts` — whether these ship as functional-but-empty tools in Phase 8 or are deferred entirely to Phase 9.
- Exact flock file path/scope and retry-bound tuning for D-03.
- Whether `idx-data` and `idx-journal` share a FastMCP process or run as two separate processes (the read/write split itself is not up for debate, only the process topology).

### Deferred Ideas (OUT OF SCOPE)
- **Early Spike 3 reachability probe** — explicitly declined (D-07). Do not recommend it here.
- **Read-only vs. write token split for local auth** — rejected for now (D-06). Revisit only if transport ever moves off stdio.
- **Real sector/peers universe** — `get_peers` (D-09) is deliberately thin. Real dataset is M6 (screener) territory.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DSVC-01 | Read-only tools expose quotes, price history, indicators, financials, announcements, corporate actions, flow, ownership, flags, macro, peers, triggers, and the risk report | Standard Stack / Architecture Patterns — one `@mcp.tool` per concern, verified working end-to-end via in-memory and real stdio subprocess test |
| DSVC-02 | Every response carries its as-of date and source | Code Examples — shared `Envelope[T]` Pydantic base, verified via smoke test returning `as_of`/`source`/`data` |
| DSVC-03 | Tools are named and typed per concern — no general query interface is exposed | Architecture Patterns — no `run_sql`/generic tool; each tool takes typed scalar params, never a free-form filter dict |
| DSVC-04 | The service is stateless and survives cold starts | Architecture Patterns / Common Pitfalls — `lifespan` context holding only a `psycopg_pool.ConnectionPool`; no business-state globals; a fresh subprocess = fresh pool = no cross-session cache |
| DSVC-05 | Access is authenticated | Common Pitfalls — verified: FastMCP's auth machinery (`StaticTokenVerifier`/`JWTVerifier`/`RemoteAuthProvider`) is an HTTP-transport concept; stdio has no FastMCP-level auth config, so D-06's "process boundary is the authentication" is the only mechanism that exists for this transport |
| JRNL-01 | Reads expose position state, policy, and prior analysis artifacts | Architecture Patterns — `get_position`/`list_positions`/`read_policy` map onto `frontmatter_io.read_thesis_file` and `policy/*.md` |
| JRNL-02 | Writes use compare-and-swap against the expected commit | Code Examples — verified against a real scratch repo: `git rev-parse HEAD` before/after, reject on mismatch |
| JRNL-03 | Field-level patches carry the expected prior blob | Code Examples — verified: `git rev-parse HEAD:path` gives the exact same sha as `git hash-object path` on the pre-commit working file |
| JRNL-04 | A single transactional call writes a rating change and its prediction row atomically, or neither | Architecture Patterns — `commit_decision()`: build both writes in memory, validate both, write ledger row + frontmatter + one git commit, or raise before touching disk |
| JRNL-05 | A position update touching rating/conviction outside that transaction is rejected | Architecture Patterns — D-13's two-Pydantic-model split, mirrored in idx-journal's tool signatures |
| JRNL-06 | Commit messages are structured and readable as a narrative of thesis change | Code Examples — `_commit_subject()` pattern from `record_override.py`/`daily_engine.py`, extended per D-15 |
| JRNL-07 | An unreachable journal aborts the pipeline rather than producing unpersistable analysis | Common Pitfalls — this is an INT-02/caller-side contract, not something idx-journal itself implements; noted as an Open Question for planning (applies more to Phase 9's orchestrator) |
| INT-01 | An interactive surface answers ad-hoc questions grounded in stored thesis, live data, and policy limits | Architectural Responsibility Map — idx-data + idx-journal together are the grounding surface; the chat client (Claude Code) is the consumer, out of this phase's build scope |
| INT-02 | A decision reached interactively can be persisted to the event log and prediction ledger | Architecture Patterns — `commit_decision()` writes both `ledger/predictions.jsonl` (via `engine/ledger/store.py` primitives) and the position event log in one commit |
</phase_requirements>

## Summary

This phase has almost no genuine technology-selection risk left — CONTEXT.md already locked the architecture (local git CLI, stdio transport, one-tool-per-concern, pre-edit-HEAD provenance). What remained to de-risk was **whether the two load-bearing mechanisms actually behave the way the design assumes**, since neither has production prior art in this codebase or, per the roadmap's own framing, anywhere else. Both were verified empirically in this session, not just read about.

First, **FastMCP 3.4.7's stdio server mechanics are exactly as simple as the `idx-data`-first ordering in the phase notes implies**: `@mcp.tool` decorated functions returning Pydantic models, a `lifespan` async context manager for holding a `psycopg_pool.ConnectionPool` across calls, and `ctx.lifespan_context[...]` to reach it from inside a tool. This was run end-to-end — both via FastMCP's in-memory `Client` and via a **real spawned subprocess talking JSON-RPC over stdin/stdout**, which is the literal shape `.mcp.json` will produce. CLAUDE.md's warning that "FastMCP 3.x rebuilt the core around Providers/Transforms" is correct but does not change anything for this phase: `Provider` classes exist for *dynamic* tool sets sourced from an external system (e.g., mounting tools discovered from a database schema at runtime); this phase's ~13+7 tools are static and known at authoring time, so the plain `@mcp.tool` decorator — unchanged in spirit since FastMCP 2.x — is the correct and simpler mechanism. Do not reach for `Provider` classes here.

Second, **the git compare-and-swap design the roadmap flagged as "invented, no production prior art" was reproduced against a real scratch repo in this session and behaves exactly as D-01–D-03 assume**: `git hash-object <path>` on an unstaged working-tree file returns the *identical* sha as `git rev-parse HEAD:<path>` would after that exact content is committed — this is what makes D-12's "pre-edit HEAD blob sha, computed before any write" both correct and cheap (no commit needed to know the hash a commit would produce). A simulated race (reader snapshots HEAD+blob sha, a concurrent writer commits, the original writer re-checks) correctly detects both a moved HEAD and a changed blob and would correctly abort. `engine/tests/conftest.py` already ships a `scratch_repo` pytest fixture built for exactly this kind of test — Phase 8's CAS tests should extend it, not build a new one.

Third, **DSVC-04 "stateless, survives cold starts" is a design property to enforce, not a FastMCP feature to configure** — nothing in FastMCP labels a server "stateless." The correct reading for a stdio server that Claude Code spawns fresh per session: (a) no business data lives in Python process memory across tool calls — every fact is re-read from Postgres or git on each call; (b) the *only* thing that persists across calls within one session is infrastructure (a connection pool), held in `lifespan_context`, torn down when the process exits; (c) "survives cold starts" means a brand-new subprocess with an empty pool answers correctly on its very first call, which was verified — the smoke-tested server's first tool call after subprocess spawn succeeded immediately.

**Primary recommendation:** Build `idx-data` first as designed — `@mcp.tool` functions over a `lifespan`-held `psycopg_pool.ConnectionPool`, one shared `Envelope[T]` Pydantic response model, `.mcp.json` stdio entries with `command="uv", args=["run","python","-m","mcp.idx_data.server"]`. Then build `idx-journal`'s CAS layer as a small, independently testable module (`engine/journal/cas.py` or similar) wrapping `git hash-object`/`git rev-parse HEAD[:path]`/`flock`-style locking via the `filelock` package, tested against the existing `scratch_repo` fixture — before wiring it into `commit_decision()`.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Quotes/OHLCV/indicators/financials/flow/ownership/flags/macro read | idx-data (MCP/API tier, local subprocess) | Database (Postgres) | idx-data is a thin typed read layer directly over `infra/schema.sql` tables — no business logic beyond the envelope wrap; Postgres owns persistence |
| Peers lookup | idx-data (MCP/API tier) | Filesystem/git (frontmatter) | D-09: no peers table exists; `get_peers` reads `positions/*.md`/`watchlist/*.md` frontmatter directly, read-only, alongside its Postgres queries |
| Triggers/risk verdict read | idx-data (MCP/API tier) | Database (Postgres) | `trigger_runs`/`triggers`/`risk_verdicts` tables already written by Phase 5; idx-data only reads latest-or-dated rows (D-10) |
| Position/policy read | idx-journal (MCP/API tier) | Filesystem/git | `frontmatter_io.read_thesis_file` is the sanctioned choke point; idx-journal's read tools call into it, never re-implement frontmatter parsing |
| Position/event-log write | idx-journal (MCP/API tier) | Filesystem/git (working tree) | Writes go through `frontmatter_io.write_thesis_file` + `subprocess` git add/commit on the SAME working tree `daily_engine.py` uses (D-02) — no second git-write path |
| Compare-and-swap concurrency control | idx-journal (MCP/API tier) | Filesystem (advisory lock file) | Purely local: `flock`/`filelock` around the write critical section, `git rev-parse HEAD`/`HEAD:path` as the CAS tokens (D-03). No remote coordination — this is process-local orchestration, not a database or browser concern |
| Prediction ledger write | idx-journal (MCP/API tier) | Filesystem (`ledger/predictions.jsonl`) | Reuses `engine/ledger/store.py` primitives (`write_graded_fields`-adjacent append path); one JSONL file is the store, no database table |
| Auth / access control | Process boundary (OS), not a tier | — | D-06: stdio's parent-process spawn relationship *is* the authentication for this milestone. No token, no HTTP layer, so no `RemoteAuthProvider`/`JWTVerifier` involvement (that machinery is for the currently-out-of-scope remote-HTTP path) |
| Chat-surface question answering (INT-01) | Claude Code (client), consuming both MCP servers | idx-data + idx-journal | Out of this phase's build scope — the phase delivers the two servers; the chat client is Claude Code itself, already built |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `fastmcp` | 3.4.7 (verified current on PyPI 2026-08-25; CLAUDE.md pins `>=3.4.5`) | MCP server framework for both `idx-data` and `idx-journal` | De-facto standard Python MCP framework (CLAUDE.md); stdio transport, `@mcp.tool` decorator, `lifespan`, `Context`, and in-memory `Client` testing all verified working in this session against 3.4.7 |
| `psycopg[binary,pool]` | 3.3.4 (already a project dependency per `pyproject.toml`) | Postgres access for idx-data | Already the project's chosen driver (`engine/etl/db.py`); `psycopg_pool.ConnectionPool` is the natural fit for a `lifespan`-held resource |
| `pydantic` | 2.13.4 (already a project dependency) | Shared response envelope, tool I/O schemas, `update_position`/`commit_decision` param models | Already the project's one validation vocabulary (`engine/schema/*.py`); FastMCP itself is Pydantic-v2-native, so tool schemas and project schemas share one type system with zero adapter code |
| `filelock` | 3.32.4 (verified current on PyPI 2026-08-25) | Advisory lock around idx-journal's git write critical section (D-03) | Cross-platform, small, well-maintained; cleaner ergonomics than raw `fcntl.flock` — `FileLock(path, timeout=N)` + `filelock.Timeout` exception maps directly onto "bounded retry loop." Not yet a project dependency; add it in Phase 8's Wave 0. |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `subprocess` (stdlib) | — | All git operations (`hash-object`, `rev-parse`, `add`, `commit`, `push`) | Matches `daily_engine.py`/`record_override.py` precedent exactly — never a git-wrapping library (no `GitPython`, no `pygit2`). This project's existing convention, confirmed by reading both files. |
| `python-frontmatter` + `ruamel.yaml` (already project deps) | 1.3.0 / 0.19.1 | Reading/writing `positions/*.md`/`watchlist/*.md` inside idx-journal's write tools | MUST go through `engine/journal/frontmatter_io.py`'s `read_thesis_file`/`write_thesis_file` — do not reimplement, per canonical_refs |
| `pydantic-settings` (already a project dep) | 2.15.0 | Any new MCP-server config (e.g. flock path, retry bounds) | Extend `engine/config.py`'s `Settings` class with `IDX_`-prefixed fields — do not create a second config mechanism |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `filelock` | stdlib `fcntl.flock` directly | Fewer dependencies, but manual open/lock/unlock bookkeeping and no built-in timeout/retry ergonomics; since this project targets macOS only (no cross-platform need), `fcntl` is viable, but `filelock`'s `Timeout` exception is a strictly better fit for "re-read and retry within a bound" than hand-rolling a `try`/`os.O_NONBLOCK` loop |
| `@mcp.tool` decorator (static registration) | `Provider` class (dynamic registration) | `Provider` is for tool sets discovered at runtime from an external source (e.g. a database-defined tool catalog); this phase's tool list is fixed and known at authoring time (D-08's ~13+7 named tools), so `Provider` adds indirection with no benefit |
| Two separate FastMCP processes (two `.mcp.json` entries) | One process, `main.mount(idx_journal, namespace=...)` | Mounting is real and verified in FastMCP's docs, but it defeats the blueprint's stated reason for the read/write split ("grant a session read-only access when you don't trust it to mutate state") — a mounted single process cannot be selectively disabled per session. Two processes preserve that property; see Open Questions for the final call left to planning. |
| Local `git` CLI via `subprocess` | `GitPython` / `pygit2` | Both are real libraries, but this project has an established, working, tested convention (`daily_engine.py`, `record_override.py`) of shelling out to `git` directly; introducing a library here would be the *first* dependency-mediated git path in the codebase, working against the grain for zero demonstrated benefit |

**Installation:**
```bash
uv add "fastmcp>=3.4.5,<4" "filelock>=3.32,<4"
```

**Version verification:** Checked directly against PyPI JSON API on 2026-08-25:
- `fastmcp`: latest is `3.4.7`, `requires_python: >=3.10` — compatible with the project's `>=3.13,<3.14` pin. [VERIFIED: PyPI registry]
- `filelock`: latest is `3.32.4`, `requires_python: >=3.10`. [VERIFIED: PyPI registry]
- Both installed cleanly into a scratch `uv venv --python 3.13` in this session with no dependency conflicts against `psycopg[binary,pool]` or `pydantic`. [VERIFIED: local install test]

## Architecture Patterns

### System Architecture Diagram

```
Claude Code (chat session)
        │
        │ spawns per-session, per .mcp.json entries
        ▼
┌─────────────────────────┐        ┌──────────────────────────┐
│  idx-data (stdio proc)  │        │ idx-journal (stdio proc) │
│  read-only               │        │ read + gated write        │
│                          │        │                           │
│  @mcp.tool get_quote     │        │ @mcp.tool get_position    │
│  @mcp.tool get_ohlcv     │        │ @mcp.tool list_positions  │
│  @mcp.tool get_indicators│        │ @mcp.tool read_policy     │
│  @mcp.tool get_financials│        │ @mcp.tool update_position │──┐
│  @mcp.tool get_flow      │        │ @mcp.tool commit_decision │  │
│  ... (D-08: one per      │        │ @mcp.tool append_event    │  │
│       DSVC-01 concern)   │        └──────────────┬────────────┘  │
│                          │                       │               │
│  lifespan: holds a       │                       │ CAS check     │
│  psycopg_pool.Connection │                       │ (git rev-parse│
│  Pool, created fresh on  │                       │  HEAD[:path]) │
│  process start (DSVC-04) │                       ▼               │
└───────────┬──────────────┘        ┌──────────────────────────┐  │
            │                       │ flock (filelock) around   │  │
            │ SELECT ... (parameterized,       write critical    │  │
            │ read-only)             section                     │  │
            ▼                       └──────────────┬────────────┘  │
┌─────────────────────────┐                        │               │
│      PostgreSQL          │                        │ git add/commit│
│  ohlcv, flow, indicators,│                        │ (subprocess)  │
│  financials, announce-   │                        ▼               │
│  ments, corporate_actions│        ┌──────────────────────────┐  │
│  ownership, ticker_flags,│        │  working tree (git repo)  │◄─┘
│  macro, trigger_runs,    │        │  positions/*.md            │
│  triggers, risk_verdicts │        │  ledger/predictions.jsonl  │
└─────────────────────────┘        │  (SAME tree daily_engine.py│
            ▲                       │   already commits to, D-02)│
            │                       └──────────────────────────┘
            │ also read by
            │ get_peers (D-09)
┌─────────────────────────┐
│ positions/*.md,          │
│ watchlist/*.md frontmatter│  (sector field only, via
│ (read-only from idx-data) │   frontmatter_io.read_thesis_file)
└─────────────────────────┘
```

A reader can trace INT-01 end to end: Claude Code calls `get_position` (idx-journal) + `get_indicators`/`get_risk_report` (idx-data) to ground an answer, then — if a decision is reached — calls `commit_decision()` on idx-journal, which CAS-checks against the pre-read HEAD/blob, acquires the flock, writes the frontmatter change and the ledger row, and commits both in one git commit (JRNL-04/INT-02).

### Recommended Project Structure
```
mcp/
├── idx_data/
│   ├── __init__.py
│   ├── server.py        # FastMCP() instance, lifespan (pool), __main__ guard, mcp.run()
│   ├── envelope.py       # shared Envelope[T] Pydantic base (D-11) -- as_of/source/data
│   └── tools/             # one module per concern group, or one flat tools.py if small
│       ├── quotes.py       # get_quote, get_ohlcv
│       ├── financials.py    # get_indicators, get_financials
│       ├── corporate.py      # get_announcements, get_corporate_actions
│       ├── flow_ownership.py  # get_flow, get_ownership
│       ├── flags_macro.py      # get_flags, get_macro
│       ├── peers.py             # get_peers (reads frontmatter, D-09)
│       └── triggers_risk.py      # get_daily_triggers/get_triggers, get_risk_report (D-10)
├── idx_journal/
│   ├── __init__.py
│   ├── server.py         # FastMCP() instance, lifespan, __main__ guard
│   ├── cas.py             # git hash-object / rev-parse / flock wrapper -- the CAS primitive
│   └── tools/
│       ├── reads.py         # get_position, list_positions, list_watchlist, read_policy
│       └── writes.py         # update_position, commit_decision, append_event
.mcp.json                  # two stdio entries, project-scoped, committed to git
```

### Pattern 1: `@mcp.tool` + `lifespan` for a stateless-per-call, pooled-per-process server (DSVC-04)
**What:** Register tools as plain decorated functions; hold the one piece of cross-call infrastructure (a connection pool) in a `lifespan` async context manager, reached via `ctx.lifespan_context`.
**When to use:** Every idx-data tool; idx-journal tools that need Postgres (if any — most idx-journal reads are pure git/frontmatter).
**Example (VERIFIED — run end-to-end in this session, both in-memory and as a real stdio subprocess):**
```python
# Source: verified locally against fastmcp==3.4.7; pattern confirmed against
# https://github.com/prefecthq/fastmcp/blob/main/docs/servers/lifespan.mdx (Context7)
from __future__ import annotations
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastmcp import FastMCP, Context
from psycopg_pool import ConnectionPool

from engine.config import get_settings, resolve_dsn  # reuse Phase 3's DSN resolution


@asynccontextmanager
async def lifespan(server: FastMCP) -> AsyncIterator[dict]:
    pool = ConnectionPool(resolve_dsn(get_settings()), min_size=1, max_size=4, open=True)
    try:
        yield {"pool": pool}
    finally:
        pool.close()


mcp = FastMCP("idx-data", lifespan=lifespan)


@mcp.tool
def get_quote(ticker: str, ctx: Context) -> Envelope[QuoteData]:
    """DSVC-01: latest close, change, volume, value, flags for `ticker`."""
    pool = ctx.lifespan_context["pool"]
    with pool.connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT ts, close, volume, value, source, as_of FROM ohlcv "
            "WHERE ticker = %(ticker)s ORDER BY ts DESC LIMIT 1",
            {"ticker": ticker},
        )
        row = cur.fetchone()
    if row is None:
        return Envelope(as_of=None, source="postgres:ohlcv", data=None)
    ts, close, volume, value, source, as_of = row
    return Envelope(
        as_of=as_of.isoformat(), source=source,
        data=QuoteData(ticker=ticker, ts=ts.isoformat(), close=float(close),
                        volume=volume, value=value),
    )


if __name__ == "__main__":
    mcp.run()  # stdio by default -- exactly what .mcp.json will spawn
```
This was smoke-tested (with a stub `pool`) via both `fastmcp.Client(server_instance)` (in-memory transport) and `fastmcp.Client("server.py")` (real subprocess, JSON-RPC over stdin/stdout) — both returned identical structured results, confirming the stdio path Claude Code will actually use behaves the same as the fast in-memory test path used for CI.

### Pattern 2: Shared response envelope (D-11, DSVC-02)
**What:** One generic Pydantic base every tool response is built from, so `as_of`/`source`/explicit-null-data is structural, not a per-tool convention that can be forgotten.
**When to use:** Every `idx-data` tool return type.
**Example:**
```python
# House style confirmed by reading engine/schema/prediction.py, engine/schema/position.py:
# ConfigDict(extra="forbid"), Annotated[...] constraints, no bare dict returns.
from __future__ import annotations
import datetime as dt
from typing import Generic, TypeVar
from pydantic import BaseModel, ConfigDict

T = TypeVar("T")

class Envelope(BaseModel, Generic[T]):
    model_config = ConfigDict(extra="forbid")
    as_of: dt.date | None       # None means "no data for this query" -- explicit, never omitted
    source: str                  # e.g. "postgres:ohlcv", "postgres:indicators", "git:frontmatter"
    data: T | None               # None + as_of=None together mean a genuine gap, not an error
```
This directly generalizes the three-tier gap taxonomy discipline already established in `engine/brief/gaps.py` (STRUCTURAL/DEGRADED/BLOCKING) to the MCP surface: a `data: None` response is the DSVC-equivalent of a gap, and criterion 1 ("null values returned explicitly rather than omitted") is enforced by the type itself — a tool literally cannot return a dict missing the `data` key, because Pydantic validation would reject it.

### Pattern 3: git compare-and-swap primitive (JRNL-02/03, VERIFIED against a scratch repo)
**What:** Before writing, snapshot `git rev-parse HEAD` (commit-level CAS, JRNL-02) and `git rev-parse HEAD:<path>` (field/file-level CAS, JRNL-03). Immediately before committing (inside the flock), re-read both; if either has moved, abort and let the caller retry.
**When to use:** Every idx-journal write tool (`update_position`, `commit_decision`, `append_event`).
**Example (VERIFIED — exact commands run against a real scratch repo in this session, including a simulated race):**
```python
# Source: verified locally, git 2.39.5, macOS. See "Common Pitfalls" for the subtlety
# that made this worth verifying rather than assuming.
import subprocess
from pathlib import Path

def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()

def read_cas_token(repo: Path, rel_path: str) -> tuple[str, str]:
    """Snapshot the CAS tokens a caller must present unchanged at write time.
    head = commit-level (JRNL-02); blob = field/file-level (JRNL-03)."""
    head = git(repo, "rev-parse", "HEAD")
    blob = git(repo, "rev-parse", f"HEAD:{rel_path}")
    return head, blob

def pre_edit_blob_sha(repo: Path, rel_path: str) -> str:
    """D-12: the blob sha content AT THIS PATH WOULD HASH TO, computed from the
    committed blob (identical to git hash-object on the unmodified working file --
    verified byte-identical in this session)."""
    return git(repo, "rev-parse", f"HEAD:{rel_path}")

def cas_check(repo: Path, rel_path: str, expected_head: str, expected_blob: str) -> None:
    """Call this INSIDE the flock, immediately before `git commit`. Raises on conflict."""
    current_head = git(repo, "rev-parse", "HEAD")
    current_blob = git(repo, "rev-parse", f"HEAD:{rel_path}")
    if current_head != expected_head:
        raise CASConflict(f"HEAD moved: expected {expected_head}, now {current_head}")
    if current_blob != expected_blob:
        raise CASConflict(f"{rel_path} changed: expected {expected_blob}, now {current_blob}")
```
**Empirical verification performed in this session:**
```
$ git hash-object positions/BBCA.md          # unstaged working-tree file
1114794e4658a10fd30387bcceaf3d8e7c5b84c3
$ git rev-parse HEAD:positions/BBCA.md        # same file, already committed
1114794e4658a10fd30387bcceaf3d8e7c5b84c3      # IDENTICAL -- confirms D-12's premise
```
A simulated race (reader snapshots tokens → a second writer commits first → original writer re-checks) correctly produced `CAS FAIL: HEAD moved` and `CAS FAIL: blob changed` for both tokens.

### Pattern 4: Bounded retry around the lock + CAS check (D-03)
**What:** `filelock.FileLock(lock_path, timeout=...)` for the advisory lock; a small retry loop (re-read tokens, re-attempt) bounded by a max-attempts count, not by a wall-clock deadline alone — an interactive tool call should fail fast and loudly (matching the phase goal: "fails loudly rather than silently overwriting"), not hang.
```python
from filelock import FileLock, Timeout

LOCK_PATH = REPO_ROOT / ".git" / "idx-journal.lock"  # inside .git/, never committed

def write_with_cas(repo: Path, rel_path: str, expected_head: str, expected_blob: str,
                    apply_write: Callable[[], None], commit_subject: str,
                    max_attempts: int = 3) -> str:
    for attempt in range(max_attempts):
        try:
            with FileLock(str(LOCK_PATH), timeout=5):
                cas_check(repo, rel_path, expected_head, expected_blob)
                apply_write()
                git(repo, "add", rel_path)
                git(repo, "commit", "-m", commit_subject)
                return git(repo, "rev-parse", "--short", "HEAD")
        except Timeout:
            continue  # lock contention, not a CAS conflict -- retry within bound
        except CASConflict:
            if attempt == max_attempts - 1:
                raise
            expected_head, expected_blob = read_cas_token(repo, rel_path)  # re-read, retry
    raise RuntimeError("exhausted retries")
```
Note the lock lives under `.git/`, which is already gitignored by definition (no `.gitignore` entry needed) and colocates the lock with the repository it protects — one lock file per working tree, matching D-02's "same working tree" premise.

### Anti-Patterns to Avoid
- **A generic `run_sql(query: str)` or `query(filters: dict)` tool on idx-data:** Directly forbidden by DSVC-03 ("no general query interface exposed") and D-08. Every tool takes named, typed scalar parameters.
- **Re-implementing frontmatter read/write inside idx-journal's tool modules:** Must call `engine/journal/frontmatter_io.read_thesis_file`/`write_thesis_file`. A second writer is exactly how STATE-05's one-line-diff property gets lost (per that module's own docstring).
- **A single Pydantic model for both `update_position` and `commit_decision` params:** Defeats D-13's "guarantee lives in the type system, not a runtime branch." Two distinct models, one structurally excluding `rating`/`conviction`.
- **Caching query results across tool calls in a module-level dict/global:** Violates DSVC-04's statelessness intent — a stale cached row surviving from an earlier call within the same session would silently disagree with a concurrent `daily_engine.py` write to the same tables/files.
- **Wrapping git operations in a library (`GitPython`/`pygit2`) "for cleanliness":** Breaks from the established, tested, working `subprocess` convention for zero demonstrated benefit; introduces a new dependency and a new failure mode (native extension for `pygit2`) into the one area of the codebase (journal writes) where correctness matters most.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Cross-platform advisory file locking with timeout/retry | A `fcntl.flock` wrapper with manual `O_NONBLOCK`/`errno` handling | `filelock.FileLock(path, timeout=N)` | `filelock` is small, has no heavy dependency tree, and its `Timeout` exception is the exact primitive D-03's bounded retry loop needs. Hand-rolling this for a single-user local system is not hard, but it is unnecessary risk for zero benefit — `filelock` already handles the POSIX/Windows split this project doesn't even need (macOS-only) plus the timeout ergonomics it does need. |
| MCP protocol framing (JSON-RPC over stdio, tool schema generation from type hints) | A hand-rolled stdio JSON-RPC loop | `fastmcp`'s `@mcp.tool` + `mcp.run()` | This is the entire reason FastMCP exists; verified working in this session for exactly the stdio subprocess shape `.mcp.json` will produce. |
| Git blob-sha computation for CAS tokens | Reading file bytes and computing a sha1 of `"blob {len}\0{content}"` manually | `git hash-object <path>` / `git rev-parse HEAD:<path>` | Git's blob hashing has exact framing rules (the `blob {len}\0` header, and content-filter/normalization interactions via `.gitattributes`, which this repo already sets — see `conftest.py`'s `GITATTRIBUTES`). Reimplementing this is a correctness trap; `git hash-object` is guaranteed to match what `git commit` would actually produce because it IS the same code path. |

**Key insight:** Every "don't hand-roll" item here is guarding against the same failure mode: an independently-reimplemented piece of logic (locking, protocol framing, hashing) silently drifting from the semantics of the tool it's supposed to match (the filesystem's actual lock state, the MCP client's actual protocol expectations, git's actual commit behavior). In a phase whose stated goal is "fails loudly rather than silently overwriting," using the load-bearing library/CLI directly — not a reimplementation of it — is the whole point.

## Common Pitfalls

### Pitfall 1: Confusing "the blob this content WOULD hash to" with "the blob currently on disk after someone else's edit"
**What goes wrong:** Computing `git hash-object <path>` at write time (after the caller has already made local edits to apply) instead of at read time (before any edit), then comparing that to the git-committed blob — this compares the wrong two things and produces a CAS check that always appears to conflict (because your OWN pending edit is naturally different from HEAD) or, worse, never conflicts (if computed against the same in-memory buffer at both ends).
**Why it happens:** `git hash-object` takes a path, and it's easy to call it at the wrong point in the write sequence.
**How to avoid:** D-12 is explicit: `thesis_hash`/`thesis_hash_commit` and the CAS `expected_blob` token are captured **once, at read time, before any edit is applied** — via `git rev-parse HEAD:<path>` (reading the currently-committed blob, not the working tree). The working-tree `git hash-object <path>` form is only equivalent to this *before* any local modification has happened; after the caller starts building the patched content in memory, use `rev-parse HEAD:<path>` for the "what's currently true" check, not `hash-object` on a half-edited buffer.
**Warning signs:** A CAS check that fails on literally every write (comparing pre-edit-committed vs. post-edit-in-memory), or one that never fails even under a deliberately induced race in a test.

### Pitfall 2: Doing the CAS check outside the lock
**What goes wrong:** Read-check-then-lock-then-write leaves a window between the check and the lock acquisition where another writer can still land a conflicting commit; the whole point of D-03's combination (lock AND CAS) is that the CAS re-check happens *after* the lock is held, immediately before the commit, so nothing can move HEAD between the check and the write.
**Why it happens:** It's tempting to check-then-lock because that's the "natural" read order, but it reintroduces exactly the TOCTOU race the design exists to close.
**How to avoid:** Acquire the flock first, THEN re-run the CAS check (see Pattern 4 — `cas_check` is called inside the `with FileLock(...)` block, immediately before `git commit`), THEN write.
**Warning signs:** A test with two concurrent writers that both "succeed" and one silently clobbers the other's change — this is the exact failure mode success criterion 3 forbids.

### Pitfall 3: Server-process stdout pollution breaking the stdio protocol
**What goes wrong:** Any `print()`, unstructured logging, or third-party library banner written to stdout inside a stdio-transport MCP server corrupts the JSON-RPC message framing, because the client reads stdout as the protocol stream.
**Why it happens:** Easy to add a debug `print()` while developing, or to import a library that logs to stdout by default.
**How to avoid:** FastMCP itself handles this correctly out of the box — verified in this session: a real `mcp.run()` stdio server prints its startup banner and INFO logs, and the subprocess `Client` still parsed the tool list and tool call results correctly, confirming FastMCP routes its own output to stderr, not stdout. The pitfall is application code (yours) adding a stray `print()` inside a tool function or at module import time — never do that in `mcp/idx_data/` or `mcp/idx_journal/`; use `logging` configured to stderr, or nothing at all.
**Warning signs:** A `.mcp.json`-launched server that Claude Code reports as failing to connect or returning malformed responses, with no error surfaced elsewhere — check for stray stdout writes first.

### Pitfall 4: Treating `psycopg_pool.ConnectionPool` creation as expensive enough to need session-spanning reuse
**What goes wrong:** Trying to keep a pool alive across Claude Code sessions (e.g. writing it to a file, or running idx-data as a long-lived daemon Claude "attaches" to) in a mistaken effort to optimize cold-start latency, which reintroduces exactly the kind of persistent-process state DSVC-04 is designed to avoid (a stale pool holding connections against a Postgres instance that may have restarted, e.g. via `docker compose restart`).
**Why it happens:** "Stateless" is sometimes read as "avoid all overhead," when here it specifically means "avoid business-state staleness," not "avoid infrastructure setup cost."
**How to avoid:** Let each subprocess spawn own its pool via `lifespan`, opened lazily/eagerly at process start and closed at process exit. Pool creation is milliseconds; this is not a real latency problem, and the correctness properties DSVC-04 is protecting (fresh process = no stale cross-session state) matter far more than shaving startup time.
**Warning signs:** Any design that tries to make `mcp/idx_data/server.py` a long-running daemon process rather than something `.mcp.json` spawns per session.

### Pitfall 5: `.mcp.json` project-scoped server approval friction (documented, but out of this phase's scope per D-07)
**What goes wrong:** Claude Code may prompt for approval before using project-scoped `.mcp.json` servers on a fresh clone, per CLAUDE.md §7.2's summary of the docs. This is the exact ambiguity flagged as Spike 3's problem for *scheduled/routine* sessions.
**Why it's listed here (not as a recommendation to fix it now):** This pitfall is genuinely real but belongs to Phase 9 (D-07 explicitly declined an early reachability probe). It's documented here only so the planner does not mistake "interactive Claude Code chat session" (this phase, INT-01/INT-02, a human is present to click approve) for "unattended scheduled routine" (Phase 9, no human present to approve) — they have different exposure to this pitfall. An interactive session can tolerate an approval prompt; a routine cannot.
**Warning signs:** N/A for this phase — noted for context only, not an action item.

## Code Examples

### `.mcp.json` — two stdio server entries (D-05, project-scoped)
```json
{
  "mcpServers": {
    "idx-data": {
      "type": "stdio",
      "command": "uv",
      "args": ["run", "--python", "3.13", "python", "-m", "mcp.idx_data.server"]
    },
    "idx-journal": {
      "type": "stdio",
      "command": "uv",
      "args": ["run", "--python", "3.13", "python", "-m", "mcp.idx_journal.server"]
    }
  }
}
```
`type: "stdio"` with `command`/`args` is the documented shape for a local subprocess server (verified via WebSearch cross-referenced against `code.claude.com/docs/en/mcp` and FastMCP's own `mcp-json-configuration` doc). [CITED: code.claude.com/docs/en/mcp, gofastmcp.com/integrations/mcp-json-configuration]

### `commit_decision()` skeleton (JRNL-04, D-12, D-13, D-14)
```python
# Pattern only -- exact param list is Claude's Discretion per CONTEXT.md.
from uuid import uuid4

class CommitDecisionParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    rating: Rating
    conviction: Annotated[int, Field(ge=1, le=5)]
    reason: Annotated[str, Field(min_length=1)]   # D-14: mandatory free text, no menu
    horizon_days: Annotated[int, Field(ge=1)]
    ref_price: Annotated[float, Field(gt=0)]
    # ... fair_value/stop/targets optional, mirroring PredictionRow

@mcp.tool
def commit_decision(params: CommitDecisionParams, ctx: Context) -> Envelope[CommitResult]:
    repo = REPO_ROOT
    rel_path = f"positions/{params.ticker}.md"
    # D-12: pre-edit HEAD, captured BEFORE any write.
    thesis_hash_commit = git(repo, "rev-parse", "HEAD")
    thesis_hash = git(repo, "rev-parse", f"HEAD:{rel_path}")

    def apply_write() -> None:
        post = read_thesis_file(repo / rel_path)
        post.metadata["rating"] = params.rating
        post.metadata["conviction"] = params.conviction
        write_thesis_file(post, repo / rel_path)
        row = PredictionRow(
            id=uuid4(), ticker=params.ticker, made_at=..., rating=params.rating,
            conviction=params.conviction, thesis_hash=thesis_hash,
            thesis_hash_commit=thesis_hash_commit, note=params.reason, ...,
        )
        append_prediction_row(LEDGER_PATH, row)   # extends engine/ledger/store.py

    subject = (
        f"journal(JRNL-04): {params.ticker} ... -- {params.reason.splitlines()[0]}"
    )
    sha = write_with_cas(repo, rel_path, thesis_hash_commit, thesis_hash,
                          apply_write, subject)
    return Envelope(as_of=dt.date.today(), source="git:commit", data=CommitResult(sha=sha))
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|---------------|--------|
| PROJECT.md's original journal-write design: GitHub GraphQL `createCommitOnBranch` with `expectedHeadOid` as the remote CAS token | Local `git` CLI via `subprocess`, local CAS via `git rev-parse HEAD`/`HEAD:path`, local `flock` (D-01) | Phase 8 CONTEXT.md, 2026-08-25, reversing the flagged `⚠️ Revisit — unproven design` PROJECT.md entry | Removes an entire remote-API dependency, a token-scoping decision, and a network round-trip from every write; the CAS token (`expectedHeadOid`) concept survives, just re-implemented locally |
| FastMCP 2.x tool/resource registration idioms | FastMCP 3.x `Provider`/`Transform` core, with `@mcp.tool` retained as the ergonomic entry point for static tool sets | FastMCP 3.0 (per CLAUDE.md, "Feb 2026") | For this phase specifically: no practical impact — the decorator API this phase needs is unchanged in spirit; only *dynamic* tool sourcing (not needed here) requires the new `Provider` machinery |

**Deprecated/outdated:**
- SSE transport for MCP: deprecated per CLAUDE.md §9 and confirmed still absent from FastMCP's stdio/http-only guidance in the docs fetched this session. Not relevant to this phase (stdio only, per D-05) but worth not reaching for by habit.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|----------------|
| A1 | `psycopg_pool.ConnectionPool` opened inside a `lifespan` context manager is the correct place to hold the pool for idx-data (rather than, e.g., a module-level singleton or per-call `psycopg.connect`) | Architecture Patterns, Pattern 1 | Low — this is a standard FastMCP idiom directly documented and Context7-sourced, but the *specific choice* to use pooling at all (vs. a plain per-call connection, which `daily_engine.py`'s `db.connect()` already does) was not independently re-verified as necessary for this workload's low QPS; a per-call `psycopg.connect()` context manager (mirroring `engine/etl/db.connect`) would also satisfy DSVC-04 and is simpler. Planner should treat pooling as a nice-to-have, not a requirement. |
| A2 | Two separate `.mcp.json` stdio entries (one process each) is preferable to one process mounting both via `main.mount()` | Standard Stack, Alternatives Considered | Low-Medium — this is a reasoned recommendation based on the blueprint's stated rationale for the read/write split, but the actual behavior of selectively disabling one of two mounted-vs-separate servers inside a single Claude Code session was not tested in this session (would require a live `.mcp.json` + Claude Code session, out of reach here). Left as Claude's Discretion per CONTEXT.md; if wrong, the fix is a config change, not a rearchitecture. |
| A3 | `filelock`'s advisory lock semantics (an OS-level lock file under `.git/`) are sufficient to serialize `idx-journal` tool-call writes against `daily_engine.py`'s own git commits, given `daily_engine.py` currently takes NO lock at all | Integration Points (from CONTEXT.md) / Pattern 4 | Medium — CONTEXT.md's own `code_context` section flags this explicitly: "none of them currently lock." If `daily_engine.py`/`record_override.py` are not updated to also acquire the same flock, idx-journal's lock only serializes idx-journal against itself, not against the daily engine's own commit. This is a real gap the plan must address (likely: retrofit the same `filelock` call into `daily_engine.py`'s and `record_override.py`'s commit paths, or accept the race as out of scope with a documented rationale). Flagging this prominently rather than silently assuming it's handled. |

**A3 in particular should be surfaced to the planner as a decision point, not silently resolved by this research.**

## Open Questions (RESOLVED)

All three were resolved during phase planning, not by further research. Each carries a
`RESOLVED:` pointer to the plan whose `<decision_record>` block holds the full reasoning and
the rejected alternative.

1. **Should `daily_engine.py` and `record_override.py` be retrofitted to take the same flock idx-journal introduces?**
   - What we know: CONTEXT.md's `code_context` section already flags that none of the three writers (daily_engine, record_override, and the new idx-journal) currently lock against each other, and that idx-journal's flock "must be shared/compatible with whatever (if anything) those scripts already do to avoid racing the journal."
   - What's unclear: Whether retrofitting the two existing scripts is in Phase 8's scope, or whether the actual collision probability (cron runs after-close; interactive chat sessions are more likely mid-day) makes it low-risk enough to defer with a documented note.
   - Recommendation: Raise this explicitly in planning. At minimum, `commit_decision`'s docstring/design should state the known gap. A cheap partial mitigation: have `daily_engine.py`'s `_persist_run_log`/brief-commit paths also acquire the same `FileLock` — a small, low-risk addition given both already do add/commit via `subprocess`.
   - **RESOLVED: yes — retrofit both.** `daily_engine.py` and `record_override.py` each wrap their existing `subprocess` add/commit block in `with journal_lock(repo_root):` from `engine/journal/cas.py`. Decisive reason: `daily_engine.py` stages `ledger/predictions.jsonl` (graded prediction fields) and `commit_decision()` appends to that exact file, so the collision is real rather than theoretical. The rejected alternative — accept the race with a documented note, on the grounds that cron runs after close — was rejected because it makes correctness depend on operator habits, and a manual `daily_engine.py --date` rerun at any hour is a documented normal operation. See `08-05-PLAN.md` (`<decision_record>`, and its `test_journal_lock_retrofit.py`).

2. **One FastMCP process or two, for idx-data + idx-journal?**
   - What we know: Both are technically supported (separate `.mcp.json` entries vs. `main.mount()`); mounting was verified as a real, documented FastMCP 3.x feature.
   - What's unclear: Whether Claude Code's per-server enable/disable granularity in a given session (the blueprint's stated reason for splitting reads from writes) actually requires separate *processes*, or whether it operates at the tool/server-name level even within one mounted process. This would require a live Claude Code session test, not available in this research pass.
   - Recommendation: Default to two separate `.mcp.json` entries (two `command`/`args` stanzas, two `server.py` files) since it's the more conservative choice that unambiguously preserves the read/write session-scoping property; this is explicitly Claude's Discretion per CONTEXT.md, so the planner should make the call and document it.
   - **RESOLVED: two processes, two `.mcp.json` entries.** Blueprint §6's stated reason for the read/write split — "grant a session read-only access when you don't trust it to mutate state" — cannot survive a single mounted process, which has no per-namespace disable. Two processes cost one extra `.mcp.json` stanza and preserve the property unambiguously. Assumption A2 (not live-tested) stands; if mounting turns out to support per-server disabling, the fix is a config change, not a rearchitecture. See `08-06-PLAN.md` (`<decision_record>`).

3. **Does `write_analysis_artifact`/`read_analysis_artifacts` ship in Phase 8 (empty but functional) or wait for Phase 9?**
   - What we know: CONTEXT.md's `Claude's Discretion` section names this explicitly as unresolved; blueprint §6.2 lists both tools but `analysis/<T>/<date>/<agent>.md` only starts being populated in Phase 9.
   - What's unclear: Whether shipping the read/write tool now (against an empty directory) is useful scaffolding or scope creep.
   - Recommendation: Given JRNL-01 only requires exposing "prior analysis artifacts" (plural, implying they may not exist yet), a minimal `read_analysis_artifacts` returning an empty result honestly (via the `Envelope` null-data convention) satisfies the requirement without needing `write_analysis_artifact` at all in this phase — the write side is genuinely Phase 9's concern (nothing writes there until then). Recommend deferring `write_analysis_artifact` and shipping a thin `read_analysis_artifacts` for completeness.
   - **RESOLVED: ship `read_analysis_artifacts` thin; defer `write_analysis_artifact` to Phase 9.** The read side is in scope by requirement (JRNL-01). Nothing writes to `analysis/<T>/<date>/<agent>.md` until Phase 9's PIPE-18, so a write tool now would have no caller and no test data. Same ruling deferred `get_calibration` (REFL-03/04, v2) and `write_report` (PIPE-17, Phase 9). All three deferrals are recorded in the RUNBOOK known-limits register built by `08-09-PLAN.md`. See `08-06-PLAN.md` (`<decision_record>`).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.13 | Both MCP servers | ✓ | 3.13.9 | — |
| `uv` | Dependency management, `.mcp.json` process launch | ✓ | 0.12.1 | — |
| `git` CLI | idx-journal writes, CAS tokens | ✓ | 2.39.5 (Apple Git) | — |
| PostgreSQL (via Docker Compose) | idx-data reads | ✓ | Docker running, `postgres:18` per `docker-compose.yml` | — |
| `psql` | Manual verification during development | ✓ | present at `/opt/homebrew/bin/psql` | — |
| `fastmcp` | Both MCP servers | ✗ (not yet a `pyproject.toml` dependency) | Latest verified: 3.4.7 | None needed — add via `uv add "fastmcp>=3.4.5,<4"` in Wave 0 |
| `filelock` | idx-journal CAS locking | ✗ (not yet a dependency) | Latest verified: 3.32.4 | None needed — add via `uv add "filelock>=3.32,<4"` in Wave 0, or fall back to stdlib `fcntl.flock` (macOS-only, viable, more boilerplate) |

**Missing dependencies with no fallback:** None — both missing dependencies (`fastmcp`, `filelock`) install cleanly and were verified in this session; no blocker.

**Missing dependencies with fallback:** `filelock` has a viable stdlib fallback (`fcntl.flock`) if ever needed, though there's no reason to prefer it given `filelock`'s ergonomics and clean install.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 (already the project's framework, per `pyproject.toml`) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]`; `engine/tests/conftest.py` already provides `scratch_repo`, `scratch_remote`, `pg_conn` fixtures directly reusable for this phase |
| Quick run command | `uv run pytest engine/tests/test_idx_journal_cas.py -x` (new file) |
| Full suite command | `uv run pytest -q` (add `--run-integration` for the `pg_conn`-marked tests) |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|--------------------|-------------|
| DSVC-01 | Each of the ~13 idx-data tools returns correctly-shaped data for a known fixture ticker | unit (FastMCP in-memory `Client`) | `uv run pytest engine/tests/test_idx_data_tools.py -x` | ❌ Wave 0 |
| DSVC-02 | Every tool response envelope carries non-null `as_of`/`source`, or explicit `data=None` on a gap | unit | `uv run pytest engine/tests/test_idx_data_envelope.py -x` | ❌ Wave 0 |
| DSVC-03 | No tool accepts a free-form query/filter dict; tool signatures are typed scalars only | static/schema check | `uv run pytest engine/tests/test_idx_data_no_general_query.py -x` (inspect `mcp.tools` schemas at import time) | ❌ Wave 0 |
| DSVC-04 | A freshly-constructed server (simulating cold start) answers its first tool call correctly with no prior state | integration (`pg_conn`) | `uv run pytest engine/tests/test_idx_data_cold_start.py -x --run-integration` | ❌ Wave 0 |
| JRNL-02 | Two writers racing on the same position: the second correctly detects the moved HEAD and aborts | integration (`scratch_repo`) | `uv run pytest engine/tests/test_idx_journal_cas.py::test_head_race -x` | ❌ Wave 0 |
| JRNL-03 | A stale field-level read (blob sha mismatch even when HEAD is unchanged by an unrelated file) is rejected | integration (`scratch_repo`) | `uv run pytest engine/tests/test_idx_journal_cas.py::test_blob_race -x` | ❌ Wave 0 |
| JRNL-04 | `commit_decision()` writing fails validation before touching disk leaves both the frontmatter file and the ledger byte-identical (atomicity) | integration (`scratch_repo`) | `uv run pytest engine/tests/test_commit_decision.py::test_atomic_or_nothing -x` | ❌ Wave 0 |
| JRNL-05 | `update_position` rejects a patch containing `rating` or `conviction` at the Pydantic validation layer (no round-trip needed) | unit | `uv run pytest engine/tests/test_update_position_schema.py -x` | ❌ Wave 0 |
| JRNL-06 | Commit message matches the `journal(JRNL-04): ...` convention | unit | `uv run pytest engine/tests/test_commit_decision.py::test_commit_subject -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** the relevant single test file for the task just completed
- **Per wave merge:** `uv run pytest -q --run-integration` (needs `docker compose up -d postgres` and `IDX_POSTGRES_TEST_DSN` set)
- **Phase gate:** Full suite green, including the JRNL-02/JRNL-03 CAS race simulations, before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `engine/tests/test_idx_journal_cas.py` — covers JRNL-02/JRNL-03, reusing `scratch_repo`
- [ ] `engine/tests/test_idx_data_tools.py` + `test_idx_data_envelope.py` — covers DSVC-01/02/03, using FastMCP's in-memory `Client` (no subprocess needed for speed)
- [ ] `engine/tests/test_commit_decision.py` — covers JRNL-04/06, reusing `scratch_repo`
- [ ] `engine/tests/test_update_position_schema.py` — covers JRNL-05, pure Pydantic, no fixtures needed
- [ ] Framework install: `uv add "fastmcp>=3.4.5,<4" "filelock>=3.32,<4" --group dev` (fastmcp's `Client` is needed at test time; confirm whether it should be a runtime or dev-only dependency — it's runtime, since `mcp/idx_data/server.py` imports it directly)
- [ ] No new fixture files needed beyond `conftest.py`'s existing `scratch_repo`/`pg_conn` — this phase does not need a new fixture pattern, which lowers Wave 0 cost noticeably

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-------------------|
| V2 Authentication | Marginal | D-06: stdio process-spawn boundary is the entire authentication story for this milestone; no FastMCP-level auth config exists for stdio transport (verified — FastMCP's `StaticTokenVerifier`/`JWTVerifier`/`RemoteAuthProvider` are HTTP-transport concepts only) |
| V3 Session Management | No | No sessions beyond the OS process lifetime; not applicable to a stdio subprocess |
| V4 Access Control | Yes (structural, not runtime) | Read/write split IS the access control model — enforced by which `.mcp.json` server is enabled in a given session, and by JRNL-05's type-level rejection of rating/conviction changes outside `commit_decision()` |
| V5 Input Validation | Yes | Pydantic models (`ConfigDict(extra="forbid")`, `Annotated[...]` constraints) on every tool parameter — matches the project's existing house style throughout `engine/schema/*.py` |
| V6 Cryptography | No | No secrets handled directly by these servers beyond the existing `IDX_POSTGRES_DSN` (already `SecretStr`-typed in `engine/config.py`) |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|----------------------|
| SQL injection via a ticker/date parameter reaching a raw query string | Tampering | Parameterized queries only — matches `engine/etl/db.py`'s existing discipline (`_IDENT_RE` for identifiers, bound params for values); idx-data tools must follow the same pattern, never f-string a ticker into SQL |
| Path traversal via a caller-supplied ticker string reaching `positions/{ticker}.md` | Tampering / Information Disclosure | Ticker values are already constrained by `Annotated[str, Field(pattern=r"^[A-Z]{4}$")]` throughout `engine/schema/*.py` — idx-journal's tool params must use the identical pattern constraint before ever building a filesystem path from a ticker string |
| A silent overwrite from a lost update (two writers, no CAS) | Tampering | This is the entire subject of JRNL-02/03 — CAS + flock, verified in this research |
| Local lock file left behind after a crashed process, blocking all future writers | Denial of Service (self-inflicted) | `filelock`'s lock files are released automatically when the holding process exits (OS-level `flock(2)` semantics, not a separate lockfile-existence check) — verify this is true of the chosen locking mechanism during implementation (a naive "lockfile exists" check, rather than an OS advisory lock, would NOT self-release on crash) |

## Sources

### Primary (HIGH confidence — Context7 + direct verification)
- Context7 `/prefecthq/fastmcp` — stdio transport (`docs/deployment/running-server.mdx`), tool registration (`docs/getting-started/quickstart.mdx`), Provider class (`docs/python-sdk/fastmcp-server-providers.mdx`, `docs/servers/providers/custom.mdx`), structured output (`docs/servers/tools.mdx`), lifespan (`docs/servers/lifespan.mdx`, `docs/python-sdk/fastmcp-server-context.mdx`), testing (`docs/development/tests.mdx`, `docs/servers/testing.mdx`), composition/mounting (`docs/servers/composition.mdx`), auth-is-HTTP-only (`docs/clients/fastmcp-remote.mdx`, `docs/cli/overview.mdx`)
- Direct local verification in this session: `fastmcp==3.4.7` + `filelock==3.32.4` installed via `uv venv --python 3.13`; a real FastMCP stdio server (`mcp.run()`) exercised via both `fastmcp.Client(server_instance)` (in-memory) and `fastmcp.Client("server.py")` (real subprocess over stdin/stdout) — tool listing and structured Pydantic-model results confirmed identical across both transports
- Direct local verification of git CAS mechanics: `git hash-object <path>` on an unmodified working file produces the byte-identical sha to `git rev-parse HEAD:<path>` after committing that content; a simulated concurrent-writer race correctly triggered both HEAD-moved and blob-changed detection
- PyPI registry JSON API — `fastmcp` latest `3.4.7`, `filelock` latest `3.32.4`, both `requires_python: >=3.10`
- Direct read of project source: `scripts/daily_engine.py`, `scripts/record_override.py`, `engine/journal/frontmatter_io.py`, `engine/schema/prediction.py`, `engine/schema/position.py`, `engine/ledger/store.py`, `engine/brief/gaps.py`, `engine/config.py`, `engine/etl/db.py`, `engine/tests/conftest.py`, `infra/schema.sql`, `docker-compose.yml`, `pyproject.toml`, `IDX_RESEARCH_BLUEPRINT.md` §6

### Secondary (MEDIUM confidence)
- WebSearch cross-referenced against `code.claude.com/docs/en/mcp` and `gofastmcp.com/integrations/mcp-json-configuration` for `.mcp.json` `type: "stdio"`/`command`/`args` schema — not independently re-fetched via WebFetch in this session, taken from WebSearch's aggregated summary of both sources agreeing

### Tertiary (LOW confidence)
- None — every claim in this research is either Context7-sourced, PyPI-verified, directly executed, or read from this project's own source code.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — both new dependencies (`fastmcp`, `filelock`) version-verified against PyPI and install-tested in this session
- Architecture (FastMCP stdio + lifespan pattern): HIGH — run end-to-end, both in-memory and real-subprocess transports
- Architecture (git CAS mechanics): HIGH — reproduced against a real scratch git repo including a simulated race, matching the exact scenario JRNL-02/03 describe
- DSVC-04 statelessness interpretation: MEDIUM — this is a design judgment applied to a system property FastMCP does not itself name or configure; reasoning is sound but not "verified" in the same sense as the mechanical findings above
- Pitfalls: MEDIUM-HIGH — Pitfalls 1-4 derived directly from this session's own empirical testing (i.e., these are pitfalls this research process itself had to navigate correctly); Pitfall 5 is CLAUDE.md-sourced and explicitly scoped out of this phase

**Research date:** 2026-08-25
**Valid until:** ~30 days for the git CAS mechanics (stable, unlikely to change); ~14 days for FastMCP version pins specifically (fast-moving library, CLAUDE.md itself notes 3.0 was a breaking rewrite as recently as "Feb 2026" per its own dating)
