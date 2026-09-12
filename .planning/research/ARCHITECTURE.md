# Architecture Research — v2.0 Integration

**Domain:** Subsequent-milestone integration design against a shipped, running system (VINN v1.0) — not greenfield
**Researched:** 2026-09-12
**Confidence:** HIGH on everything traced to real file paths and read code; MEDIUM on Neon/Cloud Run operational specifics not yet spiked; the split-brain analysis in particular is derived directly from reading `scripts/daily_engine.py`, `mcp_servers/idx_journal/tools/writes.py` and `engine/journal/cas.py` side by side, not inferred from docs

## Executive Verdict

| # | Question | Verdict |
|---|---|---|
| 1 | Where does the TA layer belong | New sibling package `engine/ta/`, not `engine/compute/` — mirrors the existing `engine/risk/`, `engine/triggers/` shape (one small pure module per concern, strict one-directional tier dependency, its own `TA_ENGINE_VER`) |
| 2 | Storage | New Postgres tables (`ta_structure`, `ta_levels`, `ta_patterns`, `ta_setups`, `ohlcv_resampled`), materialized daily for the dispatched book, materialized weekly for the full universe — never computed-on-read at MCP-tool-call time |
| 3 | Multi-timeframe | New sibling table, resample-on-write from the ADJUSTED daily series, built from calendar-oracle trading days only, `is_partial` flagged explicitly |
| 4 | Split-brain | **Real, concretely demonstrated, not hypothetical** — `scripts/daily_engine.py` bypasses `engine/journal/cas.py`'s CAS machinery entirely today (it only reuses the lock) and must be brought onto the same CAS discipline as `idx-journal`, or the migration reintroduces the exact "last write wins" failure the CAS design exists to prevent |
| 5 | CAS redesign | One `JournalBackend` abstraction (local-clone and GraphQL implementations) is correct; the Mac should move onto the same abstraction too, not keep its bespoke subprocess-git path |
| 6 | A2 integration | Two new bundled tools (`get_technical_setup`, `get_technical_levels`), not four raw Tier1-4 tools — matches the existing `get_indicators` bundling precedent and the 25k-token MCP output ceiling |
| 7 | Screener | New entry point `scripts/screener.py`, not a mode of `daily_engine.py`; reuses `engine/analysis/dispatch.py` but needs a new dispatch-plan shape since a screener candidate has no `TriggerRow`; needs a NEW universe-wide ETL scope that does not exist today (`universe/tracked.yml` has 7 tickers, not 963) |
| 8 | Concentration-cap removal | Touches 3 risk-check functions, 2 schema modules, 1 whole module (`grandfather.py`), 2 policy files, and at least 6 test files — mapped concretely below |

---

## System Overview

### Current (v1.0) topology — one filesystem, one lock, two callers

```
┌───────────────────────────────── Operator's Mac (single machine) ─────────────────────────────┐
│                                                                                                  │
│  launchd (20:00 / 22:00 WIB)                                                                    │
│      │                                                                                           │
│      ▼                                                                                           │
│  scripts/daily_engine.py::run_date()                                                             │
│      │  ETL (ohlcv_flow, ticker_flags, announcements, reconcile, adjust, indicators)              │
│      │  triggers.write_date / risk.write_date → Postgres (LOCAL)                                  │
│      │  _llm_analysis_step → spawns `claude -p` subprocesses (A2/A4/A5/R3)                        │
│      │        each subprocess talks to idx-data + idx-journal over LOCAL STDIO                    │
│      │  _commit_brief / _persist_run_log / _write_graded                                          │
│      │        raw `subprocess.run(["git","add"/"commit"])` INSIDE journal_lock                    │
│      │        (does NOT call engine.journal.cas.write_with_cas — see Split-Brain below)           │
│      ▼                                                                                            │
│  ONE git working tree at REPO_ROOT, ONE `.git/idx-journal.lock` (fcntl.flock)                     │
│      ▲                                                                                             │
│      │  mcp_servers/idx_journal/*  (stdio subprocess, spawned per Claude Code session)             │
│      │        writes.py: update_position/append_event/commit_decision/write_analysis_artifact      │
│      │        ALL call engine.journal.cas.write_with_cas against THIS SAME REPO_ROOT                │
│      │                                                                                              │
│      └── git push origin main ──────────────────────────────────────────────────────► GitHub      │
│                                                                                                     │
│  mcp_servers/idx_data/*  (stdio subprocess) → LOCAL Postgres                                        │
└─────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Every writer today shares one filesystem and one advisory lock. The CAS check in
`engine/journal/cas.py::write_with_cas` (re-verify HEAD/blob *inside* the lock, immediately before
commit) is only ever exercised between `idx-journal`'s own tools racing each other or racing
`daily_engine.py`'s use of the *lock alone* — it has never had to reason about a writer with no
local clone at all.

### v2.0 topology — two machines, two write mechanisms, one ref

```
┌─── Operator's Mac (ETL + daily orchestrator; residential egress, stays here) ───┐
│  launchd → scripts/daily_engine.py::run_date()                                  │
│      ETL (unchanged) → LOCAL Postgres?  NO — writes to Neon over the internet    │
│      _commit_brief / _persist_run_log / _write_graded                            │
│          still raw subprocess git commit + push against a LOCAL clone            │
│          still only the flock, NOT write_with_cas                                │
└───────────────────────────────────────┬──────────────────────────────────────────┘
                                         │  git push origin main (network, can fail/lag)
                                         ▼
                                    GitHub origin/main  ◄────────────────┐
                                         ▲                               │
                                         │ createCommitOnBranch          │  read (Contents API)
                                         │ (expectedHeadOid)              │
┌─── Google Cloud Run (always-on surface for Claude mobile/desktop) ────┴──────────┐
│  idx-journal (stateless, NO disk, NO local clone)                                 │
│      writes.py tools → NEW GraphQL JournalBackend (no filelock possible/relevant) │
│  idx-data (stateless) ──────────────────────────────────► Neon Postgres           │
└────────────────────────────────────────────────────────────────────────────────────┘
```

Two independent writer identities now exist against the **same** `origin/main` ref, with **two
different concurrency primitives that cannot see each other**: the Mac's `fcntl.flock` (visible
only to processes on the Mac) and Cloud Run's `expectedHeadOid` GraphQL CAS (visible only to
GitHub, and only exercised by callers who use it). See **Split-Brain Analysis** below — this is
not a diagram-level concern, it is a concrete bug waiting in `scripts/daily_engine.py` as it
stands today.

---

## Component Responsibilities — New vs Modified

### New components

| Component | Responsibility | Depends on |
|---|---|---|
| `engine/ta/timeframe.py` | Resample adjusted daily bars into weekly/monthly bars, calendar-oracle-aware, partial-bar flagged | `engine.compute.adjust`, `engine.etl.calendar` |
| `engine/ta/structure.py` | HH/HL/LH/LL sequencing, trend classification, BOS, CHoCH, consolidation/breakout/breakdown/retest | `engine.compute.indicators.fractal_pivots`, `engine/ta/timeframe.py` |
| `engine/ta/levels.py` | Support/resistance zone clustering from pivots + 52w hi/lo + SMA200 + prior breakout levels | `engine/ta/structure.py`, `engine.compute.indicators` |
| `engine/ta/breakouts.py` | Breakout/breakdown quality classification (developing/confirmed/weak/failed) | `engine/ta/structure.py`, `engine/ta/levels.py`, `engine.compute.indicators` (vol_ratio) |
| `engine/ta/patterns.py` | Deterministic chart-pattern detection (Tier 2, all 13 named patterns) with explicit validation criteria | `engine/ta/structure.py`, `engine/ta/levels.py` |
| `engine/ta/confirmation.py` | Volume confirmation, RSI/MACD divergence over pivots, failed-breakout detection, momentum/structure conflicts | `engine.compute.indicators`, `engine/ta/structure.py`, `engine/ta/patterns.py` |
| `engine/ta/setups.py` | Tier 4 synthesis: setup taxonomy, scenarios, entry/target/invalidation zones, decomposable evidence score | ALL of the above — last in the tier graph by construction |
| `engine/ta/version.py` | `TA_ENGINE_VER` — a THIRD version stamp, sibling to `ENGINE_VER`/`RATIO_ENGINE_VER`, for the same reason those two are already separate (a pattern-rule tweak must not force re-snapshotting price indicators, and vice versa) | — |
| `infra/schema.sql` additions | `ohlcv_resampled`, `ta_structure`, `ta_levels`, `ta_patterns`, `ta_setups` tables | — |
| `mcp_servers/idx_data/tools/technical.py` | `get_technical_setup`, `get_technical_levels` tools | `engine/ta/*` tables |
| `engine/journal/backend.py` (or similar) | `JournalBackend` protocol + `LocalCloneBackend` + `GraphQLBackend` implementations | replaces the filesystem-only assumptions in `engine/journal/cas.py` |
| `engine/screener/rank.py` | Deterministic universe ranking over `ta_setups` + `indicators.adtv20_idr` + `fundamental_ratios` | `engine/ta/setups.py`, `engine/risk/limits.py`-style constants in a new `policy/screener.md` |
| `scripts/screener.py` | New weekly entry point, own cron, own run-log, `nothing_qualified` circuit breaker | `engine/screener/rank.py`, `engine/analysis/dispatch.py` |
| `mcp_servers/idx_journal/tools/writes.py::add_watchlist_entry` | New write tool — CREATES a `watchlist/<TICKER>.md`, which no existing tool does | new existence-based CAS semantics (see below) |
| `engine/analysis/reflection.py` (or an `R4`/reflection agent definition under `.claude/agents/`) | Reads thesis diffs + override log + R3 artifacts, writes `policy/lessons.md` | git history only — no DB, no TA engine dependency |
| `policy/screener.md` | Rubric — placeholder name already reserved in `engine/tests/test_policy_docs.py::RUBRIC_FILES` | — |

### Modified components

| Component | Change | Reason |
|---|---|---|
| `engine/journal/cas.py` | `write_with_cas`'s `apply_write: Callable[[], None]` contract (mutates files on disk) cannot survive for a backend with no filesystem — becomes a thin wrapper over `JournalBackend.commit(files, expected_head, message)` | Cloud Run has no disk (confirmed: `mcp_servers/idx_journal/server.py` docstring already says "this server holds NO database connection"; it currently DOES hold a git clone, which is exactly what goes away) |
| `mcp_servers/idx_journal/tools/writes.py` | Every tool (`update_position`, `append_event`, `commit_decision`, `write_analysis_artifact`) currently builds new content via an `apply_write()` closure that calls `read_thesis_file`/`write_thesis_file` against a path on disk — must be refactored to build content as bytes/strings FIRST (mostly already true for `commit_decision`'s `_build_transaction`), then hand it to `JournalBackend.commit()` | No working tree to mutate in the GraphQL backend |
| `engine/journal/frontmatter_io.py` | `read_thesis_file`/`write_thesis_file` — verify/extend to operate on in-memory content, not just `Path` | needed by the above |
| `scripts/daily_engine.py::_commit_brief`, `_persist_run_log`, `_write_graded` | Currently raw `subprocess.run(["git","add"/"commit"])` inside `journal_lock` — must move onto the SAME `JournalBackend`/CAS path `idx-journal` uses (or at minimum gain a fetch-and-fast-forward-check immediately before commit) | **This is the split-brain fix — see below. Concretely verified: these three functions never call `engine.journal.cas.write_with_cas` today.** |
| `scripts/record_override.py` | Same class of fix as above (greps show it shares the commit-path pattern) | same reason |
| `mcp_servers/idx_data/server.py` | stdio → streamable HTTP; process-spawn-boundary-as-auth (D-06 in the module docstring) no longer applies — needs `RemoteAuthProvider`/OAuth or a static bearer verifier | Cloud Run requires HTTP transport, not stdio |
| `engine/risk/checks.py` | Delete `check_single_position`, `check_sector`, `check_top5_concentration`; shrink `CHECK_ORDER`/`_CHECK_FUNCS` | v2.0 concentration-cap removal |
| `engine/risk/limits.py` | Delete `SINGLE_POSITION_CAP_PCT`, `CONVICTION_LOW_CAP_PCT`, `CONVICTION_LOW_THRESHOLD`, `SECTOR_CAP_PCT`, `TOP5_CAP_PCT`, `TOP5_COUNT`, `TOP5_BREACH_VERDICT` | same |
| `engine/risk/grandfather.py` | Entire module retires | same — no check calls `grandfather_for` once RISK-01/04 are gone |
| `engine/schema/grandfathered.py` | Entire module retires alongside it | same |
| `engine/risk/engine.py` | `build_book`'s `grandfathered` parameter and plumbing removed; `BookSnapshot.grandfathered` field removed | same |
| `engine/risk/version.py` | `RISK_RULESET_VER` bump — mandatory, per the module's own versioning discipline | fewer check_ids emitted is a change in verdict-set output |
| `engine/schema/risk_verdict.py` | `CheckId` Literal narrows from 6 values to 3 | same |
| `policy/IPS.md` | `## Position Sizing` and `## Grandfathered Breaches` sections rewritten with the removal reasoning on record, not deleted silently (the v2.0 Key Decision's own text requires this) | same |
| `policy/grandfathered_breaches.yml` | Retired/archived | same |
| `.claude/agents/a2.md` | Tool list gains `mcp__idx-data__get_technical_setup`(, `get_technical_levels`); "call in this order" line gains a step | A2 needs to consume the new TA evidence |
| `scripts/daily_engine.py::DATA_STEPS` | New `("ta", _data_step_ta)` entry after `("indicators", ...)` | daily TA materialization for the dispatched book |

### Explicitly NOT changed (verified, not assumed)

- `engine/brief/render.py::_section_risk` — loops over whatever `check_id`s are present, sorted generically. **No code change needed** when the three concentration checks stop being emitted; confirmed by reading the function (it has no hardcoded reference to `single_position`/`sector`/`top5_concentration`).
- `engine/triggers/engine.py`, `engine/triggers/rules.py` — the trigger engine is untouched by the risk-cap removal (they are separate rule sets); untouched by the TA engine too, unless a future phase decides a trigger rule should read `ta_setups` (out of scope here — the TA spec's own Tier 3 §9 "failed breakout" language deliberately says "this should connect naturally with the market-structure and level engines," which is evidence extraction, not a new trigger).
- `mcp_servers/idx_data/db.py`'s connection-pool shape — Cloud Run's stateless-HTTP FastMCP pattern is additive to the existing lifespan/pool pattern already in `server.py`, not a rewrite of it.

---

## Architectural Patterns

### Pattern 1: Tier-layered pure compute with a DB shell (already the house style — extend it, don't replace it)

**What:** `engine/compute/indicators.py` already splits into `compute_from_bars` (pure, no I/O,
golden-tested) and `compute_indicators`/`write_indicators` (thin DB shell). `engine/ta/*` should
repeat this exactly, once per tier module: a pure `*_from_bars`/`*_from_context` function taking
already-loaded bars/indicator-rows/lower-tier outputs, and a thin shell that loads from Postgres
and writes back.

**When to use:** Every new `engine/ta/*.py` module.

**Why this avoids circular dependencies:** Tier N's pure function takes Tier (N-1)'s *typed output*
as a plain argument (a dataclass or list of dicts), never re-derives it and never imports a sibling
Tier-N module. `engine/ta/setups.py` (Tier 4) imports `engine/ta/structure.py`,
`engine/ta/levels.py`, `engine/ta/breakouts.py`, `engine/ta/patterns.py`, `engine/ta/confirmation.py`
— never the reverse. Enforce this with a simple import-direction test (mirrors the existing
`engine/tests/test_repo_layout.py` idiom) rather than trusting convention alone.

**Example (shape, not literal code):**
```python
# engine/ta/structure.py
@dataclass(frozen=True)
class StructureContext:
    bars: Sequence[AdjustedBar]
    pivot_high: np.ndarray
    pivot_low: np.ndarray
    timeframe: Timeframe

def structure_from_context(ctx: StructureContext) -> list[StructureRow]: ...  # PURE

# engine/ta/setups.py (Tier 4)
from engine.ta.structure import StructureRow
from engine.ta.levels import LevelZone
from engine.ta.patterns import PatternMatch
def synthesize_setup(
    structure: StructureRow, levels: Sequence[LevelZone], patterns: Sequence[PatternMatch], ...
) -> SetupRow: ...  # PURE — composes typed outputs, never recomputes them
```

### Pattern 2: Materialize once, serve many — the same table IS the cache

**What:** VINN has no cache layer anywhere (Redis, in-memory memoization) and should not gain one
for this milestone. `indicators` is already "compute once (daily job), read many times (MCP tools,
triggers, risk)"; `ta_structure`/`ta_levels`/`ta_patterns`/`ta_setups` should be the same shape:
one row per `(ticker, ts, timeframe)`, `engine_ver`-stamped, upserted via `db.upsert_many`, read by
MCP tools with zero recomputation at call time.

**When to use:** Every TA output that both the daily A2 path and the weekly screener path need.

**Trade-off:** This is what makes the 3-ticker-daily vs 963-ticker-weekly cardinality difference a
**write-side** cost problem, not a **read-side** one. The daily job computes TA for ~6-10 dispatched
tickers; the weekly screener computes it for the full universe. Both write to the same tables;
neither ever triggers a live computation from an MCP tool call.

### Pattern 3: Resample-on-write, never resample-on-read

**What:** Weekly/monthly OHLCV bars are computed once (in the daily or a dedicated batch step) from
the ADJUSTED daily series and stored in a new `ohlcv_resampled(ticker, ts, timeframe, ...)` table —
never resampled inside an MCP tool handler or inside `engine/ta/structure.py` on every call.

**When to use:** Any time a weekly/monthly bar is needed by more than one downstream consumer
(structure, levels, patterns, confirmation all need the SAME weekly bars — computing them
independently in each module would both duplicate logic and risk three slightly different
resampling implementations drifting apart).

**Correctness traps this pattern must close** (see also the dedicated Multi-Timeframe section
below): partial in-progress final bar, ISO-week boundaries against a market with multi-day
Lebaran closures, and building weekly/monthly bars from the RAW series instead of the adjusted one
(which would create a fake gap across a rights issue landing mid-week).

### Pattern 4: One JournalBackend, two implementations, one caller contract

**What:** `write_with_cas`'s current five-parameter shape (`repo: Path`, `rel_paths`, `apply_write:
Callable[[], None]`, ...) assumes a working tree. Replace with a `JournalBackend` protocol:

```python
class FileChange(NamedTuple):
    path: str
    content: bytes | None  # None = delete

class JournalBackend(Protocol):
    def read_head(self, cas_path: str) -> tuple[str, str]: ...      # (head_sha, blob_sha)
    def commit(
        self, changes: Sequence[FileChange], *, expected_head: str, message: str
    ) -> str | None: ...                                            # short sha, or None (no-op)

class LocalCloneBackend:      # Mac: git subprocess + flock, same primitives as today
    ...

class GraphQLBackend:          # Cloud Run: createCommitOnBranch(expectedHeadOid)
    ...
```

Every caller in `mcp_servers/idx_journal/tools/writes.py` changes from "mutate files, then commit"
to "render new content as bytes, then call `backend.commit(...)`" — a real refactor, not a
config flag, because `apply_write()` today literally calls `write_thesis_file(post, abs_path)`
against a real path.

**When to use:** This is the mandatory shape for the idx-journal CAS redesign. **The Mac should
also use it** (see Split-Brain Analysis) rather than keeping `scripts/daily_engine.py`'s bespoke
subprocess-git commit path, specifically because a `LocalCloneBackend` that also re-validates
against `origin/main` before committing is what actually closes the split-brain gap — the flock
alone does not, once a second, remote writer exists.

---

## Multi-Timeframe: Derivation and Correctness Traps

**Derivation:** Resample-on-write into a new `ohlcv_resampled(ticker, ts, timeframe, open, high,
low, close, volume, value, frequency, is_partial, source, as_of)` table — a **sibling** table to
`ohlcv`, not an extra column added to `ohlcv`'s existing `(ticker, ts)` primary key. `ohlcv` is read
by `adjust.py`, `indicators.py`, `reconcile.py`, `engine/risk/correlation.py` and more; widening its
PK to include `timeframe` is a far larger blast radius than a new table, for no benefit (nothing
currently reads `ohlcv` expecting anything but daily rows).

**Build weekly/monthly bars from the ADJUSTED series** (`engine.compute.adjust.adjusted_bars`),
never the raw one — the same `adj_factor` that already prevents a stock split from creating a fake
gap in daily indicators must prevent the same fake gap from appearing at week/month granularity.
There is no separate weekly adjustment step; this is single-source-of-truth by construction, not an
extra mechanism.

**Aggregation, from calendar-oracle trading days only:**
- `open` = first adjusted daily open in the period actually traded (never assume 5 daily bars per
  week — see below)
- `high`/`low` = max/min across the period's actual bars
- `close` = last adjusted daily close
- `volume`/`value`/`frequency` = sum across the period (turnover and trade count are additive; this
  matches `adtv20_idr`'s own existing "never treat turnover as anything but IDX-reported and
  additive" discipline in `engine/compute/indicators.py`)

**Correctness traps, concretely:**

1. **Partial final bar.** The current (still-forming) week or month must carry `is_partial: True`.
   Treating it as complete would let a single Monday session's range masquerade as the whole week's
   high/low, corrupting every structure/pattern/level computation that reads it. Golden-test a
   fixture generated "as of a Wednesday."
2. **Week-boundary alignment against a non-continuous calendar.** Indonesia's Lebaran closure can
   span most or all of an ISO calendar week. A week with zero trading days must be skipped entirely
   (no empty bar); a week with 1-2 trading days is still a valid, if thin, weekly bar — never
   padded up to a "normal" 5-bar week. This is the same discipline `engine/compute/indicators.py`'s
   own docstring already states for daily rolling windows ("NEVER reindex or forward-fill... onto a
   continuous daily calendar") — multi-timeframe resampling is the same rule at a different grain,
   and should reuse `engine/etl/calendar.py`'s oracle rather than day-of-week arithmetic.
3. **Corporate-action consistency across timeframes.** Already closed by building weekly/monthly
   from the same `adj_factor`-adjusted series — call this out explicitly in the golden-test suite
   (a rights issue landing mid-week is a mandatory fixture) rather than assuming it falls out for
   free.
4. **A stale/short warm-up at higher timeframes.** `sma200` at the WEEKLY grain needs 200 WEEKLY
   bars (roughly 4 years), which is close to VINN's entire backfill depth — expect `None` weekly
   SMA200 for a meaningful warm-up period on every ticker, and treat that as correct (matching the
   existing `_warmup_start`/None-not-a-shortened-window discipline in `indicators.py`), not a bug to
   paper over.

---

## Split-Brain Analysis (the highest-risk integration question)

### What is actually true today, read directly from the code

`scripts/daily_engine.py`'s `_commit_brief`, `_persist_run_log`, and `_write_graded` each:
1. acquire `engine.journal.cas.journal_lock(repo_root)`,
2. run raw `subprocess.run(["git","add",...])` / `["git","commit","-m",...]`,
3. release the lock, then separately call `_push` (`git push origin main`) **outside** the lock.

None of these three call `engine.journal.cas.write_with_cas`. They reuse **only the lock**, not the
CAS check (`cas_check` re-verifying HEAD/blob immediately before commit). This works in v1.0 purely
because every writer — `daily_engine.py` and every `idx-journal` MCP tool — is a process on the same
Mac, sharing the same `.git/idx-journal.lock`, and `_push`'s failure mode is explicitly tolerant:
*"a push failure must not cost the day its local brief/commits"* (verbatim from `_push`'s
docstring) — i.e., a local commit is allowed to stand even when the push that would reconcile it
with `origin/main` fails.

### Why v2.0's topology turns this into a real bug, not a latent one

Once `idx-journal` moves to Cloud Run and is redesigned around GraphQL `createCommitOnBranch` +
`expectedHeadOid`, its CAS check is against **`origin/main`, as GitHub sees it** — it has no way to
know about a commit sitting in the Mac's local clone that has not yet been pushed. Concretely:

1. The Mac's `daily_engine.py` commits locally (lock held, no CAS re-check against `origin/main` at
   all — it never checks anything beyond "did I hold the lock").
2. The Mac's push has not yet succeeded (network latency is normal; `_push` explicitly tolerates
   outright failure).
3. In that window, Cloud Run's `idx-journal` receives a `commit_decision`/`update_position` call.
   Its `expectedHeadOid` is checked against `origin/main`'s current (still-stale, pre-Mac-push)
   HEAD — which is VALID from GitHub's point of view, because the Mac's newer commit hasn't landed
   there yet. The GraphQL commit succeeds.
4. The Mac's queued push now either (a) fails outright as a non-fast-forward push — the Mac's local
   history has silently diverged from `origin/main`, and per `_push`'s own documented contract this
   is tolerated, not corrected — or (b) if the Mac's push races through first, Cloud Run's
   `expectedHeadOid` check would instead have failed and been correctly rejected. **Which of these
   happens is a pure timing accident**, and outcome (a) leaves the Mac's local repo permanently
   diverged from the authoritative remote, with every subsequent Mac commit built on top of the
   wrong parent.

This is not a diagram-level worry — it is the direct, provable consequence of `daily_engine.py`
never having needed a real CAS check before, because it always owned the only clone that mattered.

### The one shared file that makes this concrete rather than abstract

`ledger/predictions.jsonl` is written by **three** call sites today: `idx-journal`'s
`commit_decision`, `idx-journal`'s (nonexistent-yet, but structurally similar) grading path, and
`daily_engine.py`'s `_write_graded` (`store.write_graded_fields`, which does a full read-modify-
write of the whole file). `_write_graded`'s own docstring already names the risk *within the single-
machine world*: "unlocked it can overwrite a concurrent, already-committed `commit_decision()`
append with a stale snapshot." Post-migration, the **lock stops being sufficient even for that
same-machine race description**, because a `commit_decision()` call landing via Cloud Run's GraphQL
path never touches the Mac's flock at all — there is no shared primitive left protecting this file.

### Recommendation

**Collapse to one write mechanism.** Two options, in order of recommendation:

1. **(Recommended, in-scope for v2.0) Bring `daily_engine.py` and `record_override.py` onto the same
   `JournalBackend`/CAS discipline `idx-journal` uses**, using the `LocalCloneBackend` variant (see
   Pattern 4). Concretely: before every commit, `LocalCloneBackend` does `git fetch origin main` and
   refuses to commit unless the Mac's local HEAD is (or can be fast-forwarded to) `origin/main`'s
   HEAD — i.e., the Mac's local clone stops trusting its own last-known state and re-validates
   against the remote ref immediately before every write, exactly the discipline GraphQL's
   `expectedHeadOid` already provides for free. A push failure becomes a **hard stop that leaves the
   commit un-landed and retried next run**, not a "local commit stands, diverges" outcome. This is a
   contained, mechanical change to three functions in `daily_engine.py`, one in `record_override.py`,
   and the introduction of `engine/journal/backend.py`'s `LocalCloneBackend` — no change to
   `idx-journal`'s redesign is required for this to work.
2. **(Architecturally cleaner, larger effort, defer past v2.0 unless (1) proves insufficient) The
   Mac stops doing local `git commit` entirely and calls the same GraphQL `GraphQLBackend` Cloud Run
   uses.** This fully unifies the write path (one mechanism, not two coordinated ones) at the cost of
   making every Mac commit dependent on GitHub reachability and losing the "local commit survives a
   temporarily unreachable network" resilience `daily_engine.py` currently has for free. Name this as
   the longer-term target, not a v2.0 requirement.

Either way, the CAS authority shifts conceptually from **"the Mac's local clone"** to **"`origin/
main` as GitHub sees it"** — the Mac's clone becomes a cache that must re-validate before every
write, the same discipline this project already applies one level up ("git is authoritative,
Postgres is not").

---

## Journal CAS Interface Redesign

`engine/journal/cas.py`'s current public surface (`read_cas_token`, `pre_edit_blob_sha`,
`cas_check`, `journal_lock`, `write_with_cas`) is entirely coupled to a `Path` working tree via
`subprocess.run(["git", ...], cwd=repo)`. To support both a Mac-local implementation and a Cloud-
Run GraphQL implementation behind the same contract:

- Extract a `JournalBackend` Protocol (see Pattern 4) with `read_head(cas_path) -> (head, blob)` and
  `commit(changes: Sequence[FileChange], expected_head, message) -> sha | None`.
- Every caller in `mcp_servers/idx_journal/tools/writes.py` must stop mutating files via
  `write_thesis_file(post, abs_path)` inside an `apply_write()` closure and instead **render the new
  file content as bytes first**, then pass it to `backend.commit(...)`. `commit_decision`'s
  `_build_transaction` already does most of this (it builds `merged` dict + `event_row` string
  before any write happens) — `update_position` and `append_event` need the same treatment.
  `write_analysis_artifact` is the simplest case (whole-file overwrite, no merge).
- `engine/journal/frontmatter_io.py`'s `read_thesis_file`/`write_thesis_file` need to be checked (and
  likely extended) to operate on in-memory content, not only a `Path` — a `GraphQLBackend` has no
  filesystem to read from before it can build a patched frontmatter blob; the read side must fetch
  current content via GitHub's Contents/GraphQL read API and hand it through the same
  `frontmatter_io` parsing logic.
- **One abstraction, not two divergent code paths** — the whole point of "no dual-write" is that the
  same validation and rendering logic runs identically regardless of where the bytes land. The Mac
  should use `LocalCloneBackend` (extended with the fetch-and-fast-forward-check from the Split-Brain
  section); Cloud Run uses `GraphQLBackend`. Both implement the same two-method Protocol.
- Existing tests to extend, not rewrite from scratch: `engine/tests/test_idx_journal_cas.py`,
  `test_journal_lock_retrofit.py`, `test_no_force_push.py` — all currently assume a real local
  scratch repo; keep them as the `LocalCloneBackend` test suite and add a parallel suite against a
  throwaway GitHub repo (or a mocked GraphQL transport) for `GraphQLBackend`.

---

## A2 Integration

**Two new tools, not four, and not one monolith:**

1. `get_technical_setup(ticker, date, timeframe)` — the Tier 4 synthesis payload: structure summary,
   a handful of nearest levels (already clustered, not the raw list), active *confirmed* patterns,
   key confirmation/divergence flags, named conflicts, and the decomposable evidence score. This
   mirrors how `get_indicators` already bundles ~25 fields into one `IndicatorSnapshot` rather than
   one tool per indicator — the same bundling instinct applies here.
2. `get_technical_levels(ticker, timeframe)` — the full zone list (type, price_low/high, strength,
   touch_count, last_tested, distance_from_price), separate because it is naturally a many-row
   response the setup payload should not carry by default; called only when a finding needs to cite
   a specific zone.

**Why not `get_structure`/`get_patterns` as their own raw tools:** those are Tier 1/2 *intermediate*
outputs already folded into `get_technical_setup`'s payload, per the TA spec's own example shape
(`setup: {evidence: {structure, pattern, resistance_break, ...}}`). A separate raw-structure tool
would be a strictly less useful, unbundled duplicate of data A2 already receives.

**Response-size discipline:** `mcp_servers/envelope.py`'s `MAX_SERIES_ROWS = 500` and the
already-flagged 25k-token MCP output ceiling both argue for keeping `get_technical_setup`'s payload
bounded by construction (one setup object per ticker/date/timeframe, not a series) and
`get_technical_levels` under the same truncate-and-flag contract every other series tool in
`mcp_servers/idx_data/tools/market.py` already follows (`truncated: bool`, top-N by strength).

**A2's tool order and evidence-only discipline:** `.claude/agents/a2.md`'s explicit call order
("get_triggers, get_quote, get_ohlcv, get_indicators, get_flags, get_index") gains one step —
`get_technical_setup` inserted after `get_indicators` — and its `tools:` frontmatter list gains
`mcp__idx-data__get_technical_setup`(, `get_technical_levels`). No change is needed to A2's HARD
RULE 1 enforcement (`write_analysis_artifact`'s schema-level rating/valuation-vocabulary refusal
already covers any new `findings` entries regardless of which tool sourced them) — the new evidence
is just more `findings`, each still carrying its own `as_of`/`source` copied verbatim from the new
tool's `Envelope`, per A2's existing PIPE-06 discipline.

**Multi-timeframe cost control:** A2 should call `get_technical_setup` once per timeframe it
actually needs (daily by default; weekly/monthly only when cross-timeframe alignment matters for
the trigger class that dispatched it), not receive all three timeframes crammed into one call —
this keeps each response small and re-uses the existing per-call idiom rather than inventing a new
one.

---

## Screener Pipeline

**New entry point, not a mode flag:** `scripts/screener.py`, sibling to `scripts/daily_engine.py`,
matching this codebase's established one-script-per-pipeline pattern (`daily_engine.py`,
`backfill_phase3.py`, `catchup_phase11.py`). `daily_engine.py`'s docstring makes explicit,
load-bearing promises ("ZERO TOKENS on a quiet day," a fixed six-step order) that a very
differently-shaped weekly pipeline (rank whole universe → filter → shortlist ≤3 → dispatch) should
not be interleaved into.

**Deterministic ranking, zero tokens:** `engine/screener/rank.py::rank_universe(conn, as_of) ->
list[ScreenerCandidate]` — pure composition of `engine.ta.setups` Tier 4 output, `indicators.
adtv20_idr` (liquidity floor) and `fundamental_ratios` (fundamental floor), with thresholds declared
in a new `policy/screener.md` (already reserved as a placeholder name in `engine/tests/
test_policy_docs.py::RUBRIC_FILES`) — the same "constants live in policy, code reads them"
discipline `engine/risk/limits.py` already models for RISK-0x.

**No interaction with the trigger/risk engines is needed for ranking** — both are scoped to
`positions/*.md` `HOLDING` rows (confirmed: `engine/triggers/positions.py`, `engine/risk/engine.py::
load_holdings` both glob `positions/*.md`), and a screener candidate is by definition NOT a holding.
The screener's shortlist is dispatched through the SAME `engine/analysis/dispatch.py` machinery, but
needs a **new dispatch-plan shape**: `plan_dispatch`/`dispatch` today take `Sequence[TriggerRow]`,
and a screener candidate has no `TriggerRow` at all (no trigger fired; it was ranked). This is new,
explicit code — not a reuse-as-is.

**Circuit breaker as a first-class, queryable outcome:** `nothing_qualified` must be a typed field
on the screener's run outcome (mirroring `DailyRunOutcome.quiet`), persisted somewhere queryable
(a new `screener_run_log` table, or an extension of the existing `run_log.jsonl` shape) so a
12-week "how often did it return zero" trend is checkable the same way TRIG-06's quiet-day rate is
today.

**Shortlist → watchlist promotion needs a genuinely new write tool.** Every existing `idx-journal`
write tool (`update_position`, `append_event`, `commit_decision`) requires its target file to
already exist; none of them create a new `watchlist/<TICKER>.md`. A new `add_watchlist_entry` tool
is required, and its CAS semantics are different in kind from the existing patch-an-existing-blob
contract — the check here is "does this file already exist" (an existence/creation race), not
"has this blob moved." Design it as its own small state machine rather than forcing it through
`write_with_cas`'s blob-patch shape.

**The universe-wide ETL gap is the largest hidden scope item in this milestone.** Reading
`universe/tracked.yml` directly: it lists **7 tickers**, not 963, with the file's own comment
"Scope is 7 tickers, not the ~963-ticker universe — screener-scale ingestion is M6 (deferred)."
Two separate cost axes, and they scale differently:
- **HTTP request cost does NOT scale with ticker count** — per `CLAUDE.md`'s own stack research,
  `TradingSummary/GetStockSummary?length=-1&date=YYYYMMDD` returns the ENTIRE ~963-ticker universe
  in one call per date. Widening daily OHLCV/flow ingestion to the full universe is not 963x more
  IDX requests; it is closer to the same request count with a larger per-call payload.
- **Per-ticker compute cost DOES scale with ticker count.** `adjust.write_adj_factors`,
  `indicators.write_indicators`, and every new `engine/ta/*` module all run in an explicit
  `for ticker in tickers` Python loop today (confirmed pattern in `engine/etl/ohlcv_flow.py::
  run_for_date`, mirrored in `indicators.py::main`). At 963 tickers this loop remains correct but
  its wall-clock cost is unmeasured. **Recommend an explicit cost-measurement spike before
  committing to a weekly cadence design** — this is exactly the kind of unverified assumption this
  project's own research discipline (CLAUDE.md's Cloudflare-egress precedent) says must be spiked,
  not assumed.

---

## Concentration-Cap Removal — Concrete Blast Radius

Read directly from `engine/risk/checks.py`, `engine/risk/limits.py`, `engine/risk/grandfather.py`,
`engine/risk/engine.py`, `engine/risk/version.py`, `engine/schema/risk_verdict.py`,
`engine/schema/grandfathered.py`, `engine/brief/render.py`, `policy/IPS.md`,
`policy/grandfathered_breaches.yml`, and a repo-wide grep for grandfather/single_position/sector/
top5 vocabulary:

| File | Change |
|---|---|
| `engine/risk/checks.py` | Delete `check_single_position`, `check_sector`, `check_top5_concentration`; shrink `CHECK_ORDER` and `_CHECK_FUNCS` to `liquidity`, `ticker_flag`, `correlated_cluster` |
| `engine/risk/limits.py` | Delete `SINGLE_POSITION_CAP_PCT`, `CONVICTION_LOW_CAP_PCT`, `CONVICTION_LOW_THRESHOLD`, `SECTOR_CAP_PCT`, `TOP5_CAP_PCT`, `TOP5_COUNT`, `TOP5_BREACH_VERDICT` (liquidity/correlation constants untouched) |
| `engine/risk/grandfather.py` | Entire module retires — no surviving check calls `grandfather_for` |
| `engine/schema/grandfathered.py` | Entire module retires alongside it |
| `engine/risk/engine.py` | `build_book`'s `grandfathered` parameter/plumbing and `BookSnapshot.grandfathered` (in `engine/risk/book.py`) removed |
| `engine/risk/version.py` | `RISK_RULESET_VER` bump mandatory — this changes the verdict-set output shape, exactly what the version stamp exists to gate |
| `engine/schema/risk_verdict.py` | `CheckId` Literal narrows from 6 values to 3 — a schema-level breaking change |
| `policy/IPS.md` | `## Position Sizing` and `## Grandfathered Breaches` rewritten with the removal reasoning recorded, per the v2.0 Key Decision's explicit text — not silently deleted |
| `policy/grandfathered_breaches.yml` | Retired/archived |
| `engine/schema/position.py` | `position_cap_pct` becomes vestigial once `check_single_position`'s `cap_coupling_ok` sanity check is gone — verify nothing else reads it before deciding whether to deprecate the frontmatter field itself |
| `engine/brief/render.py::_section_risk` | **No change needed** — confirmed by reading the function: it is check-id-agnostic, loops over whatever rows exist, sorted generically |
| `engine/tests/test_risk_checks.py`, `test_risk_engine.py` | Remove/rewrite cases for the three retired checks |
| `engine/tests/test_grandfathered.py` | Deletes outright |
| `engine/tests/test_risk_verdict_schema.py` | `CheckId` enumeration narrows |
| `engine/tests/test_phase5_coverage.py` | Likely asserts all RISK-0x ids are exercised — needs updating to the new set |
| `engine/tests/test_policy_docs.py`, `test_brief_render.py`, `test_brief_load.py` | Fixtures referencing single_position/sector/top5 rows need updating |
| `mcp_servers/idx_data/tools/triggers_risk.py` | Response shape narrows automatically if it forwards rows generically (verify its own schema/docstring doesn't separately enumerate check ids) |
| `scripts/record_override.py` | Verify whether any override-reason vocabulary is tied to RISK-01/04 specifically and needs narrowing |

**One thing STATE.md flags that this reading does NOT confirm:** the blocker note names
"`05-CALIBRATION.md`'s quiet-day rate" as touched by this removal. Quiet-day rate is computed from
**trigger** evaluation (`engine/triggers/engine.py`), not risk verdicts — a book that stops BLOCKing
on concentration can still fire `T_STOP`/`T_FLAG`/etc., so the quiet-day number should be
structurally unaffected. Recommend an explicit empirical re-check in the removal phase rather than
assuming the coupling STATE.md worried about is real.

---

## Scaling Considerations

| Scale | What changes |
|---|---|
| **Daily book (~6-10 dispatched tickers, today's reality)** | TA Tiers 1-4 computed once per trading day inside `daily_engine.py`'s existing step chain; trivial cost, same order of magnitude as today's `indicators` step |
| **Weekly full universe (~963 tickers, screener)** | The per-ticker Python loop (adjust → indicators → TA tiers) now runs 963x, not ~7x. HTTP fetch cost stays flat (one `GetStockSummary` call per date covers the whole universe) — **compute cost, not fetch cost, is the new bottleneck**, and it is currently unmeasured |
| **Multi-timeframe (x3: daily/weekly/monthly)** | Multiplies whichever of the above is in play by roughly 3x for structure/levels/patterns; weekly/monthly bar COUNTS are much smaller per ticker (a 5-year daily history is ~1,250 rows; the same span is ~60 monthly bars), so the per-timeframe compute cost is NOT uniform — daily dominates |
| **MCP response size** | Already-established `MAX_SERIES_ROWS=500` and the 25k-token MCP output ceiling (documented in `.planning/milestones/v1.0-research/ARCHITECTURE.md` §A2) apply identically to the two new tools; `get_technical_setup`'s single-object shape is bounded by construction, `get_technical_levels` needs the same truncate-and-flag discipline every series tool already has |

**First bottleneck to actually break:** the weekly screener's per-ticker compute loop over ~963
tickers — size it empirically (a timed dry run over even 100 tickers) before committing to a
specific weekly cron window, rather than assuming it is cheap because the daily case is cheap.

---

## Anti-Patterns

### Anti-Pattern 1: Trusting the flock to protect a file two different processes can now write from two different machines

**What people do:** assume "we already have a lock, so concurrent writes are handled" and migrate
`idx-journal` to Cloud Run without touching `daily_engine.py`'s commit paths.
**Why it's wrong:** the flock is a same-filesystem primitive. Once Cloud Run's GraphQL writer has no
filesystem to share, the lock silently stops meaning what it used to for the shared file
(`ledger/predictions.jsonl` above all).
**Instead:** collapse to one CAS-checked write mechanism (see Split-Brain Analysis).

### Anti-Pattern 2: A generic "computed technical value" JSONB blob instead of typed, versioned tables

**What people do:** dump the whole Tier 1-4 payload into one `indicators.extra_jsonb` column to
avoid a schema migration.
**Why it's wrong:** breaks the golden-file/`ENGINE_VER` discipline this whole compute plane depends
on (a JSONB blob's internal shape isn't something a snapshot test can diff cleanly field-by-field),
and makes the screener's SQL-level filtering (liquidity/fundamental floors joined against setup
scores) either impossible or a JSONB-path query nobody will want to maintain.
**Instead:** typed tables, one per tier's output, matching the existing `indicators`/
`risk_verdicts` convention exactly.

### Anti-Pattern 3: Computing TA on-demand inside the MCP tool handler "to keep things simple"

**What people do:** have `get_technical_setup` call `engine.ta.setups.synthesize_setup(...)` live,
on every A2 call, reasoning "it's just Python, it's fast enough."
**Why it's wrong:** it works for 1 ticker on 1 date and quietly becomes the wrong architecture the
moment the same computation needs to run 963 times a week — two different call sites end up with
two different performance profiles for what should be one shared, cached fact.
**Instead:** always materialize (Pattern 2); the MCP tool is a pure Postgres read, identically for
both the daily and the weekly caller.

### Anti-Pattern 4: Folding the screener into `daily_engine.py` as an `--if-saturday` branch

**What people do:** add a conditional inside the existing daily orchestrator to "reuse the
scaffolding."
**Why it's wrong:** `daily_engine.py`'s docstring is a set of promises (zero tokens on a quiet day,
a fixed six-step order, one commit) that a fundamentally different pipeline shape (rank 963 →
filter → shortlist → dispatch, weekly cadence, different failure semantics) would either violate or
silently reinterpret.
**Instead:** a new script, sharing library code (`engine/analysis/dispatch.py`, `engine/ta/*`)
without sharing the orchestrator itself.

---

## Integration Points

### External services

| Service | Integration pattern | Gotchas |
|---|---|---|
| Neon Postgres | psycopg3, same `engine/etl/db.py` connection helper, DSN swapped from local to Neon | Free tier is 0.5 GB / 100 CU-h — size the new `ta_*` tables against it before committing; `indicators` alone was already estimated at hundreds of MB universe-wide in v1.0 research, so a 963-ticker `ta_setups` table needs sizing too |
| Cloud Run (`idx-data`) | Streamable HTTP, `stateless_http=True`, OAuth or static bearer | stdio's "process-spawn boundary is the auth" (current `server.py` docstring) stops being true; needs a real auth layer |
| Cloud Run (`idx-journal`) | GraphQL `createCommitOnBranch` + `expectedHeadOid`, no local clone | See Split-Brain Analysis — this is the load-bearing risk item |
| GitHub GraphQL API | One mutation per commit, batched file changes | 5,000 req/hr authenticated is ample; batch a whole transactional write (e.g. `commit_decision`'s position+ledger pair) into one mutation call, matching the existing "one commit or none" guarantee |
| Claude mobile/desktop (OAuth connector) | Connects to the Cloud Run `idx-data`/`idx-journal` endpoints | Per v1.0 research: OAuth is the GA path for claude.ai connectors; static header auth is beta/gated — plan for OAuth as the primary mechanism, not the fallback |

### Internal boundaries

| Boundary | Communication | Notes |
|---|---|---|
| `engine/ta/*` tiers ↔ each other | Direct Python import, one-directional (Tier N imports Tier <N only) | Enforce with an import-direction test, mirroring `engine/tests/test_repo_layout.py` |
| `engine/ta/*` ↔ Postgres | Thin DB shell per module, matching `indicators.py`'s `compute_from_bars`/`compute_indicators` split | Keeps every tier's core logic golden-testable with no live database |
| `engine/screener/rank.py` ↔ `engine/ta/setups.py` | Reads already-materialized `ta_setups` rows, never recomputes | Pattern 2 |
| `engine/screener/*` ↔ `engine/analysis/dispatch.py` | Reuses the A-tier dispatch/artifact-writing machinery via a new, explicit dispatch-plan type — NOT `policy/routing.yml`'s trigger-class keys, which assume a `TriggerRow` that a screener candidate does not have | New code, not a reuse-as-is |
| `mcp_servers/idx_journal` ↔ `engine/journal/backend.py` | `JournalBackend` Protocol, two implementations | Pattern 4 |
| `scripts/daily_engine.py` ↔ `engine/journal/backend.py` | Should ALSO go through `LocalCloneBackend`, not its own bespoke subprocess-git calls | Split-Brain fix |
| A2 (`.claude/agents/a2.md`) ↔ `mcp_servers/idx_data/tools/technical.py` | Two new bundled tools, same Envelope/provenance discipline as every existing tool | A2 Integration section |

---

## Suggested Build Order

Dependencies stated explicitly; items on the same lettered phase are parallel-safe.

**Phase A — Cloud foundation (gates everything cloud-related):**
1. Neon Postgres provisioning; size the v1.0 tables plus the planned new `ta_*`/`ohlcv_resampled`
   tables against the free tier before committing (STATE.md's own flagged concern).
2. `idx-data` → Cloud Run + HTTP transport + auth — ships first, same rationale v1.0's own research
   already established ("cheapest way to de-risk the MCP deployment story on a server where a bug
   cannot corrupt state").
3. `idx-journal` GraphQL `JournalBackend` — build and test **in isolation** first (a throwaway
   scratch GitHub repo, create/read/CAS-conflict probes) before wiring it into
   `mcp_servers/idx_journal/tools/writes.py`. This is STATE.md's own named highest-risk item;
   treat it as a spike, not a checkbox.

**Phase B — parallel with A, zero cross-dependency (do these while A is in flight):**
4. Concentration-cap removal (mapped concretely above).
5. Reflection/lessons agent (`policy/lessons.md`) — works purely off git history, no DB/TA/cloud
   dependency at all.
6. SEED-002 (manual disclosure entry) / SEED-003 (quarterly de-cumulation) — independent data-plane
   work.

**Phase C — depends on A.3's spike succeeding:**
7. Wire the real `JournalBackend` (`GraphQLBackend`) into `mcp_servers/idx_journal/tools/writes.py`'s
   four tools (refactor `apply_write` closures into render-then-commit).
8. **The split-brain fix in `scripts/daily_engine.py` and `scripts/record_override.py`** — bring
   both onto `LocalCloneBackend` (with the fetch-and-fast-forward-check). This MUST land before
   Cloud Run's `idx-journal` is pointed at the production repo, not after.

**Phase D — parallel with C, depends only on A.1 (Neon schema applied):**
9. `engine/ta/timeframe.py` + new tables + `TA_ENGINE_VER` scaffolding — build the storage and
   test harness first so every subsequent tier has somewhere to write.
10. `engine/ta/structure.py` + `engine/ta/levels.py` (parallel-buildable with each other).
11. `engine/ta/breakouts.py` (depends on 10).
12. `engine/ta/patterns.py` (depends on 10).
13. `engine/ta/confirmation.py` (depends on 10-12).
14. `engine/ta/setups.py` (depends on 10-13 — last by construction).
15. Wire into `scripts/daily_engine.py::DATA_STEPS` as a new `("ta", ...)` step.

**Phase E — depends on D:**
16. A2 integration: `get_technical_setup`/`get_technical_levels` tools, `.claude/agents/a2.md`
    update. Ship before the screener so the TA engine is validated by real daily use first.

**Phase F — depends on A/C:**
17. Push notification + OAuth mobile/desktop connector wiring.

**Phase G — depends on D fully; largest unknown in the milestone:**
18. Cost-measurement spike: time the existing adjust+indicators loop (plus the new TA tiers) over a
    sample of the full ~963-ticker universe BEFORE committing to a weekly cadence design.
19. Universe-wide daily OHLCV/flow ETL (one `GetStockSummary?length=-1` call/date, per CLAUDE.md's
    own stack finding — request cost stays flat; only the per-ticker compute loop scales).
20. `engine/screener/rank.py` + `policy/screener.md` + `scripts/screener.py` (new weekly entry
    point) + `nothing_qualified` circuit breaker/`screener_run_log`.
21. New `add_watchlist_entry` idx-journal write tool (existence-based CAS, not a blob patch).
22. Screener → A-tier dispatch integration (new dispatch-plan type, reusing `engine/analysis/
    dispatch.py`).

**Phase H — no dependency, slot in anytime after A:**
23. Weekly digest (read-only rollup of triggers/thesis-changes/risk state) — lowest-risk item in
    the milestone, independent of the TA engine and screener.

---

## Sources

- Direct reading of: `scripts/daily_engine.py`, `engine/journal/cas.py`,
  `mcp_servers/idx_journal/server.py`, `mcp_servers/idx_journal/tools/writes.py`,
  `mcp_servers/idx_data/server.py`, `mcp_servers/idx_data/tools/market.py`, `mcp_servers/envelope.py`,
  `engine/compute/indicators.py`, `engine/compute/version.py`, `engine/risk/checks.py`,
  `engine/risk/engine.py`, `engine/risk/grandfather.py`, `engine/risk/limits.py`,
  `engine/brief/render.py`, `.claude/agents/a2.md`, `policy/IPS.md`, `policy/routing.yml`,
  `engine/schema/watchlist.py`, `universe/tracked.yml`, `infra/schema.sql`, `.planning/PROJECT.md`,
  `.planning/STATE.md`, `.planning/seeds/SEED-001-weekly-stock-screener.md` (all HIGH confidence —
  read directly, 2026-09-12)
- `.planning/milestones/v1.0-research/ARCHITECTURE.md` — the v1.0 architecture research this
  document builds on, especially §A1 (git-as-database), §A2 (MCP deployment reality), §A5 (build
  order precedent for idx-data shipping before idx-journal)
- `VINN Technical Analysis Enhancement — Implementation Request.md` — the operator's TA
  specification and its stated architectural principles (evidence-only A2, deterministic compute,
  `ENGINE_VER` discipline, computational-cost awareness)
- `CLAUDE.md` — the corrected technology-stack reference, specifically §3.1 (IDX `GetStockSummary`
  single-call-for-whole-universe finding, load-bearing for the screener's ETL cost analysis) and §7
  (Claude orchestration / MCP auth findings)

---
*Architecture research for: VINN v2.0 (Cloud, Technical Depth & Idea Generation) — integration against the shipped v1.0 system*
*Researched: 2026-09-12*
