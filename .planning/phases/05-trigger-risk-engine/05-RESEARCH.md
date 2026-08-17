# Phase 5: Trigger & Risk Engine - Research

**Researched:** 2026-08-17
**Domain:** Deterministic rule evaluation over stored market data + git-backed position files; portfolio risk-limit checking; calibration-by-replay
**Confidence:** MEDIUM-HIGH (architecture and schema: HIGH, backed by live-DB evidence; exact calibration constants: LOW by design — deferred to hand-tuning per D-04)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Absolute Liquidity Floors (TRIG-04)**
- **D-01:** Floors for `T_MOVE`/`T_VOLUME` are derived **per-ticker** from that ticker's own
  historical move/volume distribution — not one universal floor applied to every tracked ticker.
  CBDK (thin) gets a floor sized to CBDK; BBCA does not constrain it.
- **D-02:** The floor is derived from a **percentile of the ticker's own historical daily
  move-in-IDR and daily volume** (e.g. median/P25-style), not a fixed multiple of `adtv20_idr`.
  `adtv20_idr` measures turnover, not move size — the mapping from turnover to a move-size floor
  would be indirect. Exact statistic is Claude's discretion during calibration, informed by what
  the real historical data shows.

**Calibration Methodology (TRIG-06 gate)**
- **D-03:** The replay projects **today's live position levels** (`buy_zone`/`stop`/`targets`/
  `conviction`) back as a constant across the full historical replay window. This is a
  **synthetic backtest** and must be labeled as such — never presented as "what would have
  actually fired historically."
- **D-04:** If the first replay pass misses 80%, thresholds are tuned **by hand, one time**,
  following the `IND-05` precedent (`engine/tests/test_ca_replay.py`): inspect what actually
  fired, adjust ratio/floor constants with a documented rationale, re-run, repeat until >80%,
  then hardcode the final constants. **No runtime or automated threshold search.**
- **D-05:** The calibration replay becomes a **permanent CI-gated test** (same shape as
  `test_ca_replay.py`), not a one-off script discarded after Phase 5.

**Output Persistence**
- **D-06:** Fired triggers and risk verdicts are persisted to **new typed Postgres tables**
  (mirroring `indicators`' typed-column design), not returned as function output alone.
- **D-07:** **Every evaluated date writes a record, even a quiet day** with nothing to report —
  distinguishes "ran, found nothing" from "never ran," honest denominator for TRIG-06.

**Trigger Mute Storage (TRIG-07)**
- **D-08:** Mutes live in a new **human-edited policy YAML file** (`policy/muted_triggers.yml`),
  following `policy/auto_rejection_regimes.yml`'s pattern — operator-authored, git-diffable,
  engine reads it read-only.
- **D-09:** A mute entry names **both the ticker and the specific trigger rule ID**.
  **Always-escalating triggers (`T_VALUE_DRY`, `T_STOP`, `T_FLAG`) must be rejected as mute
  targets** — enforced by the mute-file validator, not trust.

### Claude's Discretion
- Exact table/column names and schema for the new `triggers`/`risk_verdicts` tables (D-06),
  following the `indicators` table's typed-column precedent.
- Exact percentile/statistic used to derive per-ticker liquidity floors (D-02).
- The risk-verdict object shape (PASS/WARN/BLOCK + evidence).
- Correlated-cluster check (RISK-05) implementation: fully numeric spec already in `policy/IPS.md`
  (≥3 positions, 120-day return correlation > 0.75); implement per spec even though it may rarely
  or never fire with only 3 holdings today.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope in the `/gsd-discuss-phase` session.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TRIG-01 | All sixteen blueprint trigger rules implemented, each carrying its evidence payload | §7.2 table reproduced below with per-rule data-source verification against live tables; typed-column schema recommendation; hybrid typed+JSONB evidence pattern |
| TRIG-02 | Auto-rejection trigger fires on price-limit close, distinct from a large-move trigger | `engine/etl/ticker_flags.limit_hit` already computed (Phase 3) — Phase 5 reads it, does not recompute; verified live data shows `limit_hit` populated per regime |
| TRIG-03 | Always-escalating triggers appear in the daily brief even when the LLM pipeline fails | Denormalized `always_escalates` boolean column recommended so Phase 6 can `WHERE always_escalates` with no Python import coupling |
| TRIG-04 | Move/volume triggers apply absolute floors alongside ratio thresholds | Real percentile data pulled from live `ohlcv` for CBDK vs BBCA (see Pitfall/Pattern below) — directly informs D-02's calibration starting point |
| TRIG-05 | Trigger engine reads position files directly from git, no journal service, `status: HOLDING` only | `read_thesis_file` + `DEFAULT_GLOB="positions/*.md"` already exist and are directly reusable; verified `PositionHolding` schema fields |
| TRIG-06 | Thresholds calibrated against replayed history until quiet-day rate exceeds 80% | Structural template from `test_ca_replay.py` fully read and reproduced as pattern; live data volume (1,199/1,199/374 rows) checked to confirm a year-plus of history is available today for BBCA/BBRI/CBDK |
| TRIG-07 | A trigger can be muted for a named ticker with an expiry, never permanently | Schema sketch mirroring `auto_rejection.py`'s `Regime`/`RegimeFile` Pydantic pattern, with always-escalating rejection validator |
| RISK-01 | Single/sector/top-5 concentration checked against IPS limits, `status: HOLDING` scoped | Found `position_cap_pct` is *already* stored per-position in frontmatter, conviction-aware — reduces RISK-01 to a direct field read for the single-position check; sector/top-5 need aggregation over the book |
| RISK-02 | Liquidity gated on ADTV, fails closed when derived rather than reported | **Blocking gap found**: `position_value` (absolute IDR) is uncomputable — no total portfolio value is stored anywhere in the repo. Flagged as Open Question #1 |
| RISK-03 | Any ticker flag blocks entry, forces review | `ticker_flags` table (uma/suspended/special_notation/full_call_auction) already populated by Phase 3 — direct read, no new ETL |
| RISK-04 | Grandfathered exceptions warn without blocking; equivalent new breach blocks | `policy/IPS.md`'s `## Grandfathered Breaches` table read exactly — semantics clarified: static subject-match lookup against 3 named exceptions, not a "proposed trade" simulation |
| RISK-05 | Correlated-cluster exposure warned on | Live-data proof of concept run: BBCA/BBRI 120d return corr = 0.7233 (below 0.75 today); SQL `corr()` aggregate recommended over reimplementing Pearson in Python |
| RISK-06 | Risk checks return a verdict, not an opinion | PASS/WARN/BLOCK typed-column recommendation, evidence as JSONB, mirroring the triggers table's hybrid design |
</phase_requirements>

## Summary

Phase 5 is a pure-compute phase: no new external library, no new data source. Everything it
needs — adjusted OHLCV, indicators (`rsi14`, `sma50`/`200`, `adtv20_idr`, `realized_vol60`,
`vol_ratio`), `ticker_flags`, `corporate_actions`, `announcements`, `macro` — already exists in
Postgres from Phases 3–4, and `read_thesis_file` already solves the git-read requirement (TRIG-05)
in `engine/journal/frontmatter_io.py`. The work is: (1) a rule-evaluation module per trigger,
(2) a risk-check module per limit, (3) two new typed Postgres tables, (4) a mute policy file, and
(5) a calibration replay test structurally identical to the existing `test_ca_replay.py` gate.

The single most consequential finding is a **schema gap, not a code gap**: `T_VALUE_DRY`
(TRIG-04's always-escalating liquidity trigger) and `RISK-02` (the liquidity risk check) both
require `position_value` — the position's size in absolute IDR. Nothing in this repository stores
that number. `position.current_weight_pct` is a *percentage of the equity portfolio*
(`policy/IPS.md`: "Weights throughout this document are percent of the equity portfolio, not of
total net worth"), and no policy file, position file, or database table records the equity
portfolio's total IDR value. `position_value_idr = current_weight_pct/100 × total_equity_idr` is
uncomputable without `total_equity_idr` existing somewhere. This must be resolved — most likely by
adding a small, dated, operator-authored value to `policy/IPS.md` (mirroring the existing
`## Grandfathered Breaches` dated-snapshot pattern) — **before** TRIG-04/RISK-02 tasks can be
planned concretely. See Open Question #1.

A second finding worth flagging early: `T_COMMODITY` has no data source. `macro` currently holds
only `USDIDR_BUY`/`USDIDR_SELL`/`BI_RATE` (verified live, 1,202/1,202/60 rows) — no commodity
series (coal, nickel) has been ingested (`DATA-15` is `Pending`, mapped to Phase 3, and Phase 3's
`engine/etl/macro.py` has no commodity fetch). `T_COMMODITY` must still be implemented per TRIG-01
("all sixteen"), but with no live data behind it in v1 — it should behave like
`auto_rejection.py`'s unconfirmed-regime pattern: evaluate to "cannot determine," never guess, and
be visibly absent from the replay's quiet-day count rather than silently never firing in a way
indistinguishable from "checked and found nothing."

Percentile evidence for D-02 was pulled directly from the live database (not estimated): CBDK's
median daily move is 100 IDR vs BBCA's 75 IDR in absolute terms, but as a *percentage* CBDK moves
~3.04%/day on average against BBCA's ~1.15% — this is the exact asymmetry the operator's CBDK/BBCA
concern describes, and confirms the per-ticker absolute floor is solving a real, measured problem,
not a hypothetical one.

**Primary recommendation:** Build `engine/triggers/rules.py` (pure functions, one per rule,
returning `TriggerHit | None`) + `engine/triggers/engine.py` (orchestration: load positions, load
indicators/flags/etc., evaluate all 16+1, apply mutes, write `trigger_runs`+`triggers`) and
`engine/risk/checks.py` + `engine/risk/engine.py` (mirror structure) — both writing typed Postgres
rows via the existing `db.upsert_many` helper, both callable as pure functions from a replay
harness with no network/journal dependency, matching TRIG-05's git-only read requirement.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Trigger rule evaluation (16 rules + auto-rejection) | Compute (engine/triggers) | Database (read) | Pure functions over already-computed indicators/flags; no I/O inside the rule itself |
| Risk limit checking (concentration/liquidity/flags/correlation) | Compute (engine/risk) | Database (read) + Policy files (read) | Same shape as triggers — deterministic, code-only, per CLAUDE.md's "LLMs never compute numbers that code could compute" |
| Position state (HOLDING scope, levels, conviction) | Git (positions/*.md) | — | TRIG-05's explicit requirement: read directly from a shallow git clone, no journal service |
| Fired-trigger / verdict persistence | Database (new tables) | — | D-06: typed Postgres, not function-output-only, so Phase 6/8 can `SELECT` later |
| Mute policy | Git (policy/muted_triggers.yml) | — | D-08: operator-authored, diffable, mirrors `auto_rejection_regimes.yml` |
| Calibration replay | CI (pytest, integration-marked) | Database (test instance) | D-05: permanent gate, same shape as `test_ca_replay.py` |
| Correlation computation | Database (SQL `corr()`) | Compute (orchestration only) | Avoids a new Python numerics dependency; Postgres already computes this natively over `ohlcv` |

## Standard Stack

### Core
No new runtime dependency is needed. Every library Phase 5 touches is already in `pyproject.toml`:

| Library | Version (pinned, verified in repo) | Purpose | Why Standard (for this phase) |
|---------|---------|---------|--------------|
| `psycopg[binary,pool]` | `>=3.3.4,<4` | Read indicators/flags/ohlcv; write triggers/risk_verdicts | Existing single Postgres access path (`engine/etl/db.py`); `upsert_many` already provides the ON CONFLICT DO UPDATE idempotency TRIG/RISK need |
| `pydantic` | `>=2.13.4,<3` | `TriggerRow`/`RiskVerdictRow`/`MuteFile` schemas | Same validation vocabulary as `IndicatorRow`, `Regime`/`RegimeFile` |
| `python-frontmatter` + `ruamel.yaml` | `>=1.3.0,<2` / `>=0.19.1,<0.20` | Read `positions/*.md` (TRIG-05); write `policy/muted_triggers.yml` diffs | `read_thesis_file` already solves the read side; the write side of a mute file is a manual operator edit, not engine-written, so no new writer needed |
| `numpy` | transitive (via `pandas`/`ta-lib`) | Only if a rule genuinely needs array math outside SQL | Prefer Postgres `corr()`/`percentile_cont()` over numpy where the data already lives in Postgres — see Don't Hand-Roll |

### Supporting
No supporting libraries need to be added. `pytest` + `syrupy` (already dev dependencies) cover the
TRIG-06 replay test structure; `--run-integration` + `IDX_POSTGRES_TEST_DSN` (already wired in
`engine/tests/conftest.py`) is the exact harness the replay test should use.

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Postgres `corr()`/`percentile_cont()` for RISK-05 and D-02 | `numpy`/`scipy.stats.pearsonr` in Python | Postgres aggregates avoid a round trip of ~120–1,200 rows per ticker into Python, avoid a new `scipy` dependency, and are directly verifiable via `psql` during calibration (as this research did) |
| Hybrid typed-columns + JSONB evidence for `triggers`/`risk_verdicts` | Fully typed columns for every rule's evidence fields | `indicators` has ~30 *shared* numeric columns queried by value (`WHERE rsi14 > 70`); triggers/risk_verdicts have 17 *heterogeneous* evidence shapes queried by `(ticker, ts)` or `(ts)`, never by evidence sub-field — a fully typed schema would need dozens of nullable columns, one sparse set per rule, for no query benefit |

**Installation:** none — no `pyproject.toml` changes required for Phase 5.

**Version verification:** All versions above were read directly from the repo's own
`pyproject.toml` (2026-08-17), not re-fetched from PyPI, since no new package is proposed.

## Architecture Patterns

### System Architecture Diagram

```
                    ┌─────────────────────────────────────────┐
                    │   positions/*.md (git, shallow clone)     │
                    │   status: HOLDING only (TRIG-05 filter)   │
                    └───────────────────┬───────────────────────┘
                                        │ read_thesis_file (existing)
                                        ▼
 ohlcv/indicators/ ──┐         ┌───────────────────┐         ┌── policy/IPS.md
 ticker_flags/        ├───────▶│  engine/triggers/   │         │   (limits, read-only)
 corporate_actions/   │        │  engine.py           │         │
 announcements/macro ─┘        │  (evaluate_date)      │         ├── policy/muted_triggers.yml
       (Postgres, read)        │                        │◀────────┤   (operator-edited, read-only)
                                │  for each HOLDING       │         │
                                │  ticker: run 16 rules   │         │
                                │  + auto-rejection        │
                                └──────────┬────────────────┘
                                          │ apply mutes (skip non-escalating
                                          │  muted rules, expiry-checked)
                                          ▼
                                ┌───────────────────────┐
                                │ trigger_runs (1/date)   │  D-07: quiet day still writes
                                │ triggers (0..N/date)     │  a row -- honest denominator
                                └───────────────────────┘
                                          │
                                          │ (independently, same date)
                                          ▼
                                ┌───────────────────────┐        ┌── policy/IPS.md
                                │  engine/risk/engine.py  │◀───────┤   (limits, read-only)
                                │  (evaluate_date)          │
                                │  per-ticker: cap, liquidity,│
                                │  flags. whole-book: sector, │
                                │  top-5, correlated cluster  │
                                └──────────┬────────────────┘
                                          │
                                          ▼
                                ┌───────────────────────┐
                                │ risk_verdicts            │  always writes PASS/WARN/BLOCK
                                │ (N rows/date, no "quiet"  │  per check -- no header table
                                │  concept -- PASS IS data) │  needed (RISK-06)
                                └───────────────────────┘
                                          │
                          consumed later by Phase 6 (brief) and
                          Phase 8 (get_daily_triggers MCP tool) --
                          both SELECT-only, no rework needed here
```

A reader tracing the primary use case: git position files + Postgres facts flow into two
independent, parallel evaluators (triggers, risk) that each read the same policy files and write
one typed table apiece. Neither evaluator depends on the other; both depend only on data that
already exists at the start of Phase 5 (Phase 3/4 outputs) plus the position files (Phase 1
output). No LLM, no journal service, no network call beyond Postgres.

### Recommended Project Structure
```
engine/
├── triggers/
│   ├── rules.py         # pure functions, one per rule ID -> TriggerHit | None
│   ├── evidence.py       # small dataclasses/TypedDicts, one per rule's evidence payload shape
│   ├── mutes.py            # load/validate policy/muted_triggers.yml, apply_mute(ticker, rule_id, date)
│   ├── engine.py             # evaluate_date(conn, positions, day) -> orchestration + write
│   └── version.py              # TRIGGER_RULESET_VER, mirroring engine/compute/version.py's ENGINE_VER
├── risk/
│   ├── checks.py         # pure functions, one per check -> RiskVerdict
│   ├── engine.py           # evaluate_date(conn, positions, day) -> orchestration + write
│   └── correlation.py        # SQL-backed correlated-cluster detection (RISK-05)
├── schema/
│   ├── trigger.py         # TriggerRow, TriggerRunRow (Pydantic, extra="forbid")
│   ├── risk_verdict.py      # RiskVerdictRow
│   └── mute.py                 # Mute, MuteFile (mirrors auto_rejection.py's Regime/RegimeFile)
policy/
└── muted_triggers.yml       # D-08, new
```

### Pattern 1: Per-Ticker Absolute Floor (D-01/D-02) — verified against live data

**What:** Compute a percentile of the ticker's own historical `abs(close - prev_close)` (move,
IDR) and `volume` (shares) from `ohlcv`, using that ticker's full available history (or a bounded
trailing window — see Open Question below), and require the ratio condition **and** the absolute
floor **both** to hold before `T_MOVE`/`T_VOLUME` fire.

**When to use:** Every evaluation of `T_MOVE` and `T_VOLUME`.

**Verified real numbers (2026-08-17, live `ohlcv`, `prev_close IS NOT NULL` rows):**

| Ticker | n | P25 move (IDR) | P50 move (IDR) | P75 move (IDR) | P90 move (IDR) | P50 volume (shares) | avg %-move/day |
|---|---:|---:|---:|---:|---:|---:|---:|
| BBCA | 1,199 | 25 | 75 | 150 | 225 | 81,955,300 | 1.15% |
| CBDK | 374 | 50 | 100 | 223.75 | 450 | 5,811,400 | 3.04% |
| AMMN | 739 | 50 | 125 | 250 | 400 | 29,267,300 | 2.75% |

This confirms the operator's stated concern quantitatively: CBDK's *absolute* median move (100
IDR) is actually larger than BBCA's (75 IDR), yet as a *percentage of price* CBDK moves nearly 3x
as often relative to its own average — exactly the profile a ratio-only threshold mishandles.
Zero-volume days: **0 for both tickers** in the sampled window (no need to special-case zero
liquidity in the percentile calculation itself, though `T_VALUE_DRY`/RISK-02 still need to
fail closed on `NULL`, see Pitfall below).

**Recommended starting statistic (informed hypothesis, to be tuned per D-04):** P75 of the
ticker's own trailing move-in-IDR/volume distribution as the floor, not P50. Rationale: the ratio
condition (`abs(ret_1d) > 1.5 × stdev(ret_60d)`) already implicitly biases toward days with
larger-than-typical moves, so a P50 floor adds little independent filtering power on top of it —
CBDK's own data shows the ratio-triggering days are likely already well above its P50 (100 IDR)
purely from the ratio condition itself. A P75 floor (223.75 IDR for CBDK) is a genuine second gate
that filters marginal "statistically unusual but practically tiny" days. **This is a starting
hypothesis for the D-04 hand-tuning loop, not a locked constant** — the CONTEXT explicitly reserves
the exact statistic for calibration.

**Window choice:** Recommend the ticker's full available `ohlcv` history at evaluation time (all
rows to date), not a fixed trailing window, for two reasons: (1) `adtv20_idr` already establishes
a 20-day precedent for *short* liquidity windows but that's a turnover metric with a different
purpose (freshness of turnover matters, freshness of "what counts as a big move for this name"
matters less); (2) CBDK only has 374 rows total (listed 2025-01-13) — a long trailing window (e.g.
252 trading days) would already be nearly its whole history, so a fixed window and "all history"
converge for the very tickers this decision is designed to protect. Recompute the percentile
per-evaluation-date using only data up to and including that date (no lookahead), which the
TRIG-06 replay's date-by-date evaluation naturally enforces.

### Pattern 2: Risk Verdict Object Shape (RISK-06)

**What:** A `RiskVerdictRow` with a small set of shared typed columns plus a JSONB `evidence`
field, mirroring the `triggers` table's hybrid design (see Standard Stack "Alternatives
Considered").

```python
# Source: pattern derived from engine/schema/indicator.py's typed-column precedent
# and engine/etl/auto_rejection.py's Regime/Tier nesting style.
from __future__ import annotations
import datetime as dt
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Verdict = Literal["PASS", "WARN", "BLOCK"]
CheckId = Literal[
    "single_position", "sector", "top5_concentration",
    "liquidity", "ticker_flag", "correlated_cluster",
]

class RiskVerdictRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ts: dt.date
    check_id: CheckId
    # subject: ticker code for per-ticker checks, sector name for the sector check,
    # or a fixed sentinel ("BOOK") for whole-portfolio checks (top5, correlated_cluster).
    # Never NULL -- a NULL subject is indistinguishable from a missing row.
    subject: str
    verdict: Verdict
    limit_value: str | None = None      # e.g. "15%", human-readable, matches IPS.md's own units
    observed_value: str | None = None   # e.g. "28.7%"
    grandfathered: bool = False          # RISK-04
    evidence: dict[str, object] = Field(default_factory=dict)  # JSONB -- rule-specific detail
    ruleset_ver: str
    as_of: dt.date
```

**When to use:** Every risk check, every evaluated date — `risk_verdicts` always writes one row
per `(check_id, subject)` pair regardless of outcome, because PASS is itself the recorded fact
(RISK-06's "verdict, not opinion"). No quiet-day special case is needed here, unlike `triggers`.

### Pattern 3: Trigger Row + Run-Marker Split (D-06/D-07)

**What:** Two tables, not one. `trigger_runs` is a per-date header row (D-07's "we ran" proof);
`triggers` holds only the rules that actually fired (0 or more per date).

**Why:** A single `triggers` table with a NULL-`trigger_id` sentinel row for "quiet day" would
need to defeat the natural-key/CHECK-constraint discipline every other fact table in this repo
uses (`trigger_id IN (...)` cannot include a "nothing happened" value without polluting the enum
the way `limit_hit`'s `NONE` already safely does for a *binary* fact — triggers are not binary,
16+1 independent rules can each independently fire or not). A thin header table avoids this and
gives TRIG-06's replay an honest denominator with a single `SELECT count(*) FROM trigger_runs`.

```sql
-- Source: pattern extending infra/schema.sql's existing conventions
CREATE TABLE IF NOT EXISTS trigger_runs (
    ts               DATE NOT NULL,
    tickers_evaluated INTEGER NOT NULL,
    trigger_count     INTEGER NOT NULL,   -- 0 on a quiet day; denominator/numerator for TRIG-06
    ruleset_ver       TEXT NOT NULL,      -- bump on any threshold/constant change (D-04)
    as_of             DATE NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ts)
);

CREATE TABLE IF NOT EXISTS triggers (
    ticker            TEXT NOT NULL,
    ts                DATE NOT NULL,
    trigger_id        TEXT NOT NULL CHECK (trigger_id IN (
                          'T_MOVE','T_GAP','T_VOLUME','T_VALUE_DRY','T_ZONE_IN','T_STOP',
                          'T_TARGET','T_MA_CROSS','T_RSI','T_ANNOUNCE','T_FILING','T_CA',
                          'T_FLAG','T_MACRO','T_COMMODITY','T_STALE','T_AUTO_REJECT'
                       )),
    class             TEXT NOT NULL,       -- 'Price'|'Volume'|'Liquidity'|'Level'|'Technical'|
                                            -- 'Corporate'|'Risk'|'Macro'|'Hygiene'
    always_escalates  BOOLEAN NOT NULL,    -- denormalized (TRIG-03) -- T_VALUE_DRY/T_STOP/T_FLAG/T_AUTO_REJECT
    muted             BOOLEAN NOT NULL DEFAULT FALSE,  -- TRIG-07: fired but suppressed by a mute
    evidence          JSONB NOT NULL,      -- rule-specific payload, e.g. {"ret_1d": ..., "stdev_60d": ...}
    ruleset_ver       TEXT NOT NULL,
    as_of             DATE NOT NULL,
    ingested_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, ts, trigger_id)
);
```

Note `T_AUTO_REJECT` as the 17th `trigger_id`, distinct from `T_MOVE`/`T_GAP` per TRIG-02's
explicit requirement ("distinct from a large-move trigger").

### Pattern 4: Mute Policy File (D-08/D-09)

**What:** Mirror `policy/auto_rejection_regimes.yml`'s Pydantic-validated, ruamel-round-tripped
structure exactly.

```yaml
# Source: pattern directly mirroring policy/auto_rejection_regimes.yml's structure/comments
schema_version: 1
mutes:
  - ticker: CBDK
    trigger_id: T_RSI
    added: 2026-08-17
    expiry: 2026-11-17
    reason: "CBDK's thin float produces RSI whipsaw on <5 trades/day -- muted pending a liquidity review"
```

```python
# Source: pattern mirroring engine/etl/auto_rejection.py's Regime/RegimeFile
ALWAYS_ESCALATING = frozenset({"T_VALUE_DRY", "T_STOP", "T_FLAG", "T_AUTO_REJECT"})

class Mute(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    trigger_id: str
    added: dt.date
    expiry: dt.date
    reason: Annotated[str, Field(min_length=1)]

    @model_validator(mode="after")
    def _reject_always_escalating(self) -> "Mute":
        if self.trigger_id in ALWAYS_ESCALATING:
            raise ValueError(
                f"{self.trigger_id!r} always-escalates and cannot be muted (blueprint 7.2 hard rule)"
            )
        if self.expiry <= self.added:
            raise ValueError("expiry must be after added -- a mute cannot be permanent (TRIG-07)")
        return self
```

Apply at evaluation time: `is_muted(ticker, trigger_id, day) = any(m.ticker==ticker and
m.trigger_id==trigger_id and m.added <= day <= m.expiry for m in mutes)`. A muted-but-fired
trigger should still be written to `triggers` with `muted=TRUE` (auditability — "it fired but was
suppressed" is different information from "it never evaluated true"), simply excluded from
whatever downstream surface treats unmuted fires as actionable.

### Pattern 5: Correlated-Cluster Detection (RISK-05) — verified against live data

**What:** Use Postgres's native `corr()` aggregate over a 120-row return window per ticker pair,
rather than pulling data into Python/numpy.

**Verified real numbers (2026-08-17, live `ohlcv`, raw close, 121-day window → 120 returns):**

| Pair | 120d return correlation |
|---|---:|
| BBCA / BBRI | 0.7233 |
| BBRI / CBDK | 0.4907 |
| BBCA / CBDK | 0.4867 |

With the current 3-position book, **no pair exceeds 0.75** and RISK-05 requires ≥3 mutually
correlated positions to warn — confirming CONTEXT's own note that "this check may rarely or never
fire" today, with hard evidence rather than assumption. BBCA/BBRI sit closest (0.72, both banks) —
worth a code comment noting this is the pair to watch as the book grows.

```sql
-- Source: pattern demonstrated live against this repo's Postgres, 2026-08-17
WITH rets AS (
  SELECT ticker, ts, (close / LAG(close) OVER (PARTITION BY ticker ORDER BY ts) - 1) AS ret
  FROM ohlcv WHERE ticker = ANY(%(tickers)s) AND ts <= %(day)s
), last120 AS (
  SELECT * FROM rets WHERE ret IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY ts DESC) <= 120
  -- psycopg/Postgres: no QUALIFY -- use a ROW_NUMBER() subquery + WHERE instead
)
SELECT a.ticker AS t1, b.ticker AS t2, corr(a.ret, b.ret) AS correlation
FROM last120 a JOIN last120 b ON a.ts = b.ts AND a.ticker < b.ticker
GROUP BY a.ticker, b.ticker;
```

(`QUALIFY` is not standard Postgres syntax — the demonstration query above used a plain two-CTE
form with `ROW_NUMBER() ... rn <= 121`; keep the final implementation to real Postgres syntax, not
the `QUALIFY` shorthand shown for readability.) **Use the corporate-action-adjusted series**
(`engine.compute.adjust.adjusted_bars`), not raw `close`, for production — the live demonstration
above used raw close because none of the three current holdings had a corporate action inside the
120-day window (verified: BBCA/BBRI/CBDK's most recent CA rows all predate the current window), so
raw and adjusted returns coincide today, but a future position with a rights issue inside its
120-day window would silently corrupt an all-raw correlation the way `test_ca_replay.py`'s PANI
fixture demonstrates for indicators generally.

Cluster detection (≥3 mutually correlated): build a graph where an edge exists between tickers
with `corr > 0.75`, then find connected components of size ≥3 (or, simpler given expected book
sizes stay small for the foreseeable future per PROJECT.md's scope, check all-pairs within any
3-subset — O(n³) is fine at n≤~10 positions).

### Pattern 6: RISK-01's Single-Position Check Simplification

**Finding:** `position.position_cap_pct` is *already* stored per-position in frontmatter and is
*already* conviction-aware (BBCA: 15 at conviction 3; BBRI: 30 at conviction 4 — verified by
reading `positions/*.md` directly). `policy/IPS.md`'s "Review" section states this field is
re-derived by the operator whenever conviction changes. This means RISK-01's single-position check
does **not** need to reimplement the `conviction <= 3 → 15% else 30%` branching logic — it can
compare `current_weight_pct > position_cap_pct` directly, reading both fields straight off the
position.

**Caveat (see Pitfalls):** this makes the risk checker trust a value the operator maintains
by hand with no automated enforcement of the coupling yet (`JRNL-04`, which would transactionally
tie a conviction change to schema-checked position updates, is Phase 8 — not yet built). A
defensive sanity check — flagging (not blocking) when `position_cap_pct` does not match one of
IPS.md's two known values (30 or 15) for the position's stated `conviction` — is cheap insurance
worth adding.

### Anti-Patterns to Avoid
- **Re-deriving `position_cap_pct` from conviction in the risk engine:** the field is already
  authoritative in frontmatter; recomputing it duplicates logic that could drift from `IPS.md` if
  either side changes without the other (see Pattern 6).
- **Computing correlation/percentiles in Python by pulling full OHLCV history into memory per
  evaluation:** Postgres aggregates (`corr()`, `percentile_cont()`) do this in one query; looping
  in Python for 7 tracked tickers is fine today but does not scale and reinvents what SQL already
  does correctly.
- **A single `triggers` row per `(ticker, ts)`:** at most one trigger could be recorded per ticker
  per day — the real requirement is multiple independent rules firing on the same ticker/day
  (e.g., `T_RSI` and `T_MOVE` same day), so the natural key must include `trigger_id`.
- **Silently treating `T_COMMODITY`'s missing data as "never fires":** indistinguishable from "we
  checked and it's fine" — follow `auto_rejection.py`'s pattern of an explicit
  "cannot determine" state instead (see Open Question #2).

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Pearson correlation over price-return series | A numpy/pandas correlation routine in `engine/risk/` | Postgres `corr()` aggregate | Data already lives in Postgres; avoids a new dependency; directly verifiable via `psql` (this research validated real numbers this way) |
| Percentile/floor statistics | A manual sort-and-index percentile function | Postgres `percentile_cont()` (or Python `statistics.quantiles`, already used by `adtv20_idr` for `median`) | `engine/compute/indicators.py::adtv20_idr` already establishes the median-via-`statistics` precedent for exactly this kind of "typical value from a distribution" computation |
| Idempotent upsert-per-date | Hand-written `INSERT ... ON CONFLICT` per new table | `engine/etl/db.py::upsert_many` | Already validates identifiers against SQL injection (ASVS V5), already used by every other fact table in this repo; do not add a second upsert helper |
| YAML round-trip for `muted_triggers.yml` | A fresh ruamel/PyYAML wiring | Copy `engine/etl/auto_rejection.py`'s `YAML(typ="safe")` load pattern for read-only policy files (note: this differs from `frontmatter_io.py`'s `typ="rt"` round-trip mode, which is for files the *engine writes back*; a mute file the engine only reads can use the simpler `typ="safe"` loader, matching `auto_rejection_regimes.yml`'s own loader) | Established, tested pattern; no new parsing code needed |

**Key insight:** Every primitive Phase 5 needs — percentile, correlation, upsert, YAML
round-trip vs. safe-load — already has exactly one established implementation in this codebase.
The phase's actual novelty is entirely in the *rule logic* (which conditions constitute which
trigger) and the *schema* (how to store heterogeneous evidence), not in any new computational
technique.

## Common Pitfalls

### Pitfall 1: `position_value` (absolute IDR) does not exist anywhere
**What goes wrong:** TRIG-04's `T_VALUE_DRY` (`adtv20_idr < position_value × 20`) and RISK-02
(`position value ≤ 20 × adtv20_idr ÷ 100`) both require an absolute-IDR position size. Only
`current_weight_pct` (a percentage of the equity portfolio) is stored, and no file or table in the
repository records the equity portfolio's total IDR value.
**Why it happens:** `policy/IPS.md` was deliberately written in percentage terms (D-05 in that
document: "percent of the equity portfolio, not of total net worth"), and `position.py`'s schema
comment confirms "no share-count field exists" by design — the frontmatter schema never intended
to carry absolute money amounts.
**How to avoid:** Resolve before finalizing TRIG-04/RISK-02 tasks — see Open Question #1. Do not
invent a portfolio total; that would violate CLAUDE.md's "never lose the reasoning" and "an
invented number" pattern the operator has explicitly rejected elsewhere (e.g., `fair_value: null`
in every position file rather than a guessed valuation).
**Warning signs:** Any plan task description that says "compute position_value" without first
naming where the total portfolio IDR figure comes from.

### Pitfall 2: `adtv20_idr` in position frontmatter is permanently `null` in v1 — read from `indicators` instead
**What goes wrong:** `position.adtv20_idr` (the frontmatter field) is `null` for BBCA/BBRI/CBDK
(verified) and has no write path yet — Phase 8's journal-write MCP tool doesn't exist, and even
then it's unclear this derived, daily-changing figure belongs duplicated into a git-tracked file
at all (CLAUDE.md: "no dual-write — every fact has exactly one authoritative home"). A trigger/risk
implementation that reads `position.adtv20_idr` will always see `null`.
**Why it happens:** `engine/schema/position.py`'s own comment says "null until Phase 3/4 (E.4
#2)" — but Phase 3/4 populate `indicators.adtv20_idr`, not the frontmatter field; nothing writes
the frontmatter field.
**How to avoid:** Read `adtv20_idr` from the `indicators` table (`indicators.adtv20_idr` /
`indicators.adtv20_source`) for the evaluation date, joined by `(ticker, ts)`. This is also the
correct interpretation of "fails closed when ADTV is derived rather than reported" — in this
codebase, exactly one computation path exists (`ADTV20_SOURCE =
"MEDIAN_OF_IDX_REPORTED_VALUE"`, no synthetic price×volume fallback is implemented), so in
practice the fail-closed condition reduces to `indicators.adtv20_idr IS NULL` (or no row for that
date) → BLOCK/fail-closed. `adtv20_source` being anything other than the one known constant would
also fail closed, but that branch does not exist yet in this codebase (see `adtv20_source_known`
CHECK constraint in `infra/schema.sql`).
**Warning signs:** A plan task reading `position.adtv20_idr` (frontmatter) rather than joining to
`indicators`.

### Pitfall 3: `T_COMMODITY` has no data source in v1
**What goes wrong:** `macro` table (verified live) holds only `USDIDR_BUY`, `USDIDR_SELL`,
`BI_RATE`. No coal/nickel/commodity series exists. `T_MACRO` (BI rate change, USD/IDR move) is
fully computable; `T_COMMODITY` (sector-linked commodity 5d move > 7%) is not.
**Why it happens:** `DATA-15` ("Macro series are ingested") is `Pending`, and even once done,
commodity-specific series were never explicitly scoped into `engine/etl/macro.py` (checked: no
commodity fetch exists).
**How to avoid:** Implement `T_COMMODITY` as a rule that returns an explicit
"data unavailable, not evaluated" result (mirroring `auto_rejection.py`'s
`RegimeUnknownError`/unconfirmed-regime pattern) rather than silently returning "did not fire."
The TRIG-06 replay's quiet-day accounting should treat this consistently — do not let an
always-false rule with no data manufacture quiet days that a working rule would not have produced.
**Warning signs:** `T_COMMODITY` passing every replay date trivially with no evidence payload —
that is a missing-data artifact, not a real "quiet" result.

### Pitfall 4: `conftest.py`'s `pg_conn` fixture TRUNCATE list will silently miss new tables
**What goes wrong:** `engine/tests/conftest.py::pg_conn` truncates a fixed, named list of tables
on teardown. It does not currently include `triggers`, `trigger_runs`, or `risk_verdicts`. If a
plan adds these tables to `infra/schema.sql` without also adding them to that TRUNCATE statement,
integration tests will accumulate rows across test runs and produce order-dependent failures.
**Why it happens:** The list is a literal string, not derived from `information_schema`.
**How to avoid:** Add the three new table names to the `conn.execute("TRUNCATE ...")` call in
`conftest.py` in the same task that adds them to `infra/schema.sql`.
**Warning signs:** A previously-passing integration test starts failing only when run after
another test in the same session (never in isolation).

### Pitfall 5: "New" vs "grandfathered" breach is a static subject lookup, not a hypothetical-trade simulation
**What goes wrong:** RISK-04's wording ("an equivalent *new* breach... blocks") can be
misread as requiring the risk checker to simulate a proposed trade. Phase 5's scope (per
CONTEXT.md's phase boundary) is evaluating the *current, already-committed* book state read from
`positions/*.md` — there is no "proposed trade" input in this phase.
**Why it happens:** The blueprint's risk-check table and IPS.md's grandfather section were
written before the two-directory watchlist/positions split was finalized, and read naturally as
describing a pre-trade gate.
**How to avoid:** Implement RISK-04 as: detect a breach (weight > cap, sector > cap) → check
whether the breaching subject exactly matches one of the three named, dated entries in
`policy/IPS.md`'s `## Grandfathered Breaches` table (BBCA single-position, BBRI single-position,
Financials sector) → WARN if matched, BLOCK if not. A breach on any ticker/sector *not* in that
table (e.g., a hypothetical future CBDK breach, or the Financials sector breach deepening because
a fourth Financials position gets added) is a genuinely new breach and blocks. This requires
parsing/hardcoding the three named subjects from IPS.md (or, better, extracting them into a small
structured companion — see Open Question #3) rather than re-deriving "new-ness" from a trade
event that doesn't exist as data in this phase.
**Warning signs:** A plan task describing RISK-04 in terms of "before" and "after" a trade.

### Pitfall 6: Zero-volume days exist in the universe (just not for BBCA/CBDK) — do not assume every ticker has continuous trading
**What goes wrong:** A percentile/median computation (Pattern 1) or a rolling-window indicator
join assumes every date has a row. `ticker_flags.suspended` already establishes that a suspended
ticker has no `ohlcv` bar at all for that date (documented in `adjust.py`'s
`cum_close_before` per the CONTEXT canonical refs) — a percentile computed by naively counting
rows rather than trading days would be silently correct only by accident.
**Why it happens:** BBCA and CBDK happened to have zero zero-volume days in the sampled window
(verified), which could make this look like a non-issue during development against just these two
tickers.
**How to avoid:** Percentile/floor computations should operate over the ticker's own `ohlcv` rows
(which are trading-day-aligned to that ticker's actual trading history, not the market-wide
calendar), the same principle `window_52w_bounds` already documents for a different indicator.
**Warning signs:** A floor computed from a market-wide trading-day count rather than the ticker's
own row count for a name with any suspension history.

### Pitfall 7: The TRIG-06 replay is a *synthetic* backtest — the label matters, not just the number
**What goes wrong:** D-03 requires today's live levels (`buy_zone`/`stop`/`targets`/`conviction`)
projected backward as a constant. A report, docstring, or CI failure message that reads as "the
system would have flagged X% of days historically" misstates what the number means (all three
current positions were only formally covered ~a week before this research date — see
`01-CONTEXT.md`).
**Why it happens:** `test_ca_replay.py`'s docstring establishes a strong precedent for rigorous,
literal claims about what a replay proves — TRIG-06's replay proves something narrower
(threshold noise-suppression under today's static levels), and must say so as explicitly as
`test_ca_replay.py`'s own docstring does for its own scope.
**How to avoid:** Mirror `test_ca_replay.py`'s module docstring discipline — state plainly, in the
test file and in any generated report, that this is a synthetic backtest using constant
present-day levels, not a historical simulation of what the system would actually have surfaced.
**Warning signs:** Any output artifact using language like "historically fired on N days" without
the "using today's levels held constant" qualifier.

### Pitfall 8: No `ruleset_ver` bump discipline means a silent threshold change is invisible
**What goes wrong:** `IND-03` established that indicator formula changes without an `engine_ver`
bump fail CI (`test_engine_ver_snapshot`-style enforcement). D-04's hand-tuning loop will change
ratio/floor constants at least once (by design — "if the first pass misses 80%"). Without an
equivalent version-bump discipline for trigger/risk constants, a later threshold change is
indistinguishable in the data from a genuine change in market behavior.
**Why it happens:** No precedent module exists yet for trigger/risk versioning (`engine/compute/
version.py`'s `ENGINE_VER` covers indicators only).
**How to avoid:** Add a `TRIGGER_RULESET_VER` constant (Pattern 3's `ruleset_ver` column already
assumes this) and enforce a bump on any constant change, mirroring `IND-03`'s enforcement
mechanism structurally if not literally (a dedicated test is cheap; reuse the concept from
`test_indicator_schema.py`'s two-snapshot pattern if one exists).
**Warning signs:** A threshold constant changes in a PR with no accompanying version bump.

## Code Examples

### Reading HOLDING-only positions (TRIG-05) — already solved, reuse directly
```python
# Source: engine/checks/validate_positions.py, engine/journal/frontmatter_io.py (existing code)
from pathlib import Path
from engine.journal.frontmatter_io import read_thesis_file
from engine.schema.position import PositionAdapter, PositionHolding

def load_holdings(glob: str = "positions/*.md") -> list[PositionHolding]:
    holdings: list[PositionHolding] = []
    for path in sorted(Path().glob(glob)):
        post = read_thesis_file(path)
        position = PositionAdapter.validate_python(dict(post.metadata))
        if isinstance(position, PositionHolding):
            holdings.append(position)
    return holdings
```

### Reading `limit_hit` for TRIG-02 (auto-rejection) — already computed, do not recompute
```python
# Source: pattern reading engine/etl/ticker_flags.py's already-written output
row = conn.execute(
    "SELECT limit_hit, auto_rejection_regime FROM ticker_flags "
    "WHERE ticker = %(ticker)s AND ts = %(day)s",
    {"ticker": ticker, "day": day},
).fetchone()
if row and row[0] in ("ARA", "ARB"):
    # T_AUTO_REJECT fires; row[0] IS NOT NULL only when the regime was operator-confirmed
    # (engine/etl/auto_rejection.py::to_flags_row) -- a NULL limit_hit is "unknowable," not "NONE."
    ...
```

### Percentile floor query (Pattern 1, verified live)
```sql
-- Source: verified live against this repo's Postgres, 2026-08-17
SELECT
  percentile_cont(0.75) WITHIN GROUP (ORDER BY ABS(close - prev_close)) AS move_floor_idr,
  percentile_cont(0.75) WITHIN GROUP (ORDER BY volume) AS volume_floor_shares
FROM ohlcv
WHERE ticker = %(ticker)s AND ts <= %(as_of_day)s AND prev_close IS NOT NULL;
```

## State of the Art

Not applicable in the usual "library X superseded library Y" sense — Phase 5 introduces no new
external dependency. The one relevant "state of the art" fact is internal to this repository:

| Old Approach (blueprint default) | Current Approach (this repo) | When Changed | Impact |
|--------------------------------|-------------------------------|---------------|--------|
| Blueprint §7.3 concentration limits (8%/4%/30%/55%) | `policy/IPS.md` limits (30%/15%/50%/90%) | Phase 1 (POL-01/02) | RISK-01 must read limits from `IPS.md`, never hardcode blueprint's defaults — already understood by CONTEXT but restated here since it directly affects every RISK-01 threshold constant |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | P75 (not P50) is a reasonable *starting* percentile for the D-02 absolute floor | Pattern 1 | Low — D-04 explicitly requires hand-tuning against the real replay outcome; this is a documented starting hypothesis, not a locked constant, and the research provides the raw percentile data needed to pick a different one just as easily |
| A2 | The correct resolution to the `position_value` gap (Pitfall 1) is a new dated field in `policy/IPS.md` mirroring the `## Grandfathered Breaches` pattern | Open Question #1 | Medium — this is a policy-file change requiring genuine operator input (a real IDR number), not something Claude should invent; flagged prominently rather than silently assumed away |
| A3 | `T_COMMODITY` should surface as "data unavailable" rather than "did not fire" | Pitfall 3 | Low-Medium — affects the honesty of the TRIG-06 quiet-day denominator; if implemented as silently-always-false instead, the 80% gate could be inflated by a rule that never had a chance to fire |
| A4 | RISK-04's grandfather/new-breach distinction is a static subject lookup against IPS.md's three named exceptions, not a proposed-trade simulation | Pitfall 5 | Medium — if wrong, RISK-04 tasks would need a "proposed trade" input concept that does not exist anywhere else in Phase 5's scope, which would be a significant scope expansion |
| A5 | The `indicators.adtv20_idr`/`adtv20_source` join is the correct read path for RISK-02/T_VALUE_DRY, not the frontmatter field | Pitfall 2 | Low — directly verified: the frontmatter field is `null` for all three real positions and has no write path in the codebase today |

**If this table is empty:** N/A — assumptions exist above and should be confirmed alongside the
Open Questions before planning locks in TRIG-04/RISK-02 task shape.

## Open Questions

1. **(RESOLVED — see CONTEXT.md D-10/D-11) Where does `position_value` (absolute IDR) come from?
   (blocks TRIG-04's `T_VALUE_DRY` and RISK-02 entirely)**
   - What we know: `current_weight_pct` is a percentage of the equity portfolio
     (`policy/IPS.md`), never an absolute figure. No file or table in the repository stores total
     equity portfolio value in IDR. `position.py`'s schema deliberately has no share-count field.
   - What's unclear: whether the intended resolution is (a) a new dated field in `policy/IPS.md`
     (e.g. `## Portfolio Value` with a value + as-of date, mirroring `## Grandfathered Breaches`'s
     existing dated-snapshot convention), (b) a new small policy file
     (`policy/portfolio_value.yml`), or (c) something else the operator has in mind that this
     research has no visibility into.
   - Recommendation: **This needs explicit operator input before TRIG-04/RISK-02 tasks are
     planned in detail** — it is a real number (the operator's actual portfolio size in IDR) that
     cannot be derived or safely assumed, and CLAUDE.md's own precedent (`fair_value: null` rather
     than invented) argues strongly against guessing one. Recommend surfacing this as a discussion
     point at plan time, or routing it back through `/gsd-discuss-phase` if the planner judges it
     needs a locked decision before task-writing can proceed. Once the number's location is
     settled, `position_value_idr = current_weight_pct/100 × total_equity_idr` is a one-line
     computation and the rest of TRIG-04/RISK-02 is unaffected.

2. **(RESOLVED — see CONTEXT.md D-12) Does `T_COMMODITY` get a real data source in Phase 5, or
   ship as a permanently-unevaluable stub?**
   - What we know: no commodity series exists in `macro` today; `DATA-15` (macro ingestion,
     broadly) is `Pending`, mapped to Phase 3 which is otherwise `Complete`.
   - What's unclear: whether Phase 5 is expected to *also* add commodity ingestion (which would be
     a `DATA-15`/Phase-3-shaped task landing inside a Phase-5 plan — a layer violation the phase
     boundary section doesn't obviously authorize), or whether `T_COMMODITY` genuinely ships as an
     honestly-inert rule in v1.
   - Recommendation: Treat as inert-with-explicit-reason in Phase 5 (Pitfall 3's mitigation), and
     record the missing commodity data source as a backlog item rather than silently expanding
     Phase 5's scope to include new ETL.

3. **(RESOLVED — see CONTEXT.md D-13) Should the three IPS.md grandfather-table subjects be
   re-expressed as structured data (a small policy YAML) rather than parsed out of Markdown prose
   at evaluation time?**
   - What we know: `policy/IPS.md`'s `## Grandfathered Breaches` table is currently
     Markdown-only, consumed by humans; `test_policy_docs.py` already asserts specific required
     values/headings exist in the file's text.
   - What's unclear: whether RISK-04 should parse this Markdown table directly (fragile against
     reformatting, though `test_policy_docs.py` provides some protection) or whether a
     companion structured file (e.g. `policy/grandfathered_breaches.yml`, generated/maintained
     alongside the prose) is preferred, mirroring the `auto_rejection_regimes.yml` precedent of
     "policy as versioned data, not prose to scrape."
   - Recommendation: A small structured companion file is more in keeping with this repo's
     established pattern (`auto_rejection_regimes.yml` exists specifically so the engine isn't
     scraping prose) and is cheap to add; but this is a discretion point, not a blocker — flagging
     for the planner to decide task shape rather than locking it here.

## Environment Availability

*(Skipped per instructions — Phase 5 has no external dependency beyond the already-running local
Postgres instance, verified reachable at `127.0.0.1:5433` during this research session, and no new
package requirement.)*

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 + syrupy 5.5.3 (golden-file), both already installed |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` — `testpaths = ["engine/tests"]`, `integration` marker requires `--run-integration` |
| Quick run command | `uv run pytest engine/tests/test_triggers.py engine/tests/test_risk.py -q` (unit-level, no DB) |
| Full suite command | `uv run pytest --run-integration -q` (requires `IDX_POSTGRES_TEST_DSN`, e.g. the local docker-compose Postgres at `127.0.0.1:5433`) |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TRIG-01 | 16 rules + auto-rejection each evaluate with evidence payload | unit | `pytest engine/tests/test_trigger_rules.py -x` | ❌ Wave 0 |
| TRIG-02 | Auto-rejection distinct trigger from limit_hit | unit | `pytest engine/tests/test_trigger_rules.py::test_t_auto_reject -x` | ❌ Wave 0 |
| TRIG-03 | Always-escalating triggers flagged independent of LLM tier | unit | `pytest engine/tests/test_trigger_rules.py::test_always_escalates_denormalized -x` | ❌ Wave 0 |
| TRIG-04 | Absolute floor + ratio both required | unit | `pytest engine/tests/test_trigger_rules.py::test_move_volume_floor -x` | ❌ Wave 0 |
| TRIG-05 | Reads `positions/*.md` HOLDING-only, no journal | integration (git only, no DB) | `pytest engine/tests/test_triggers_git_only.py -x` | ❌ Wave 0 |
| TRIG-06 | >80% quiet-day rate on replayed history, CI-gated | integration | `pytest --run-integration engine/tests/test_trigger_replay.py -x` | ❌ Wave 0 (structural template exists: `test_ca_replay.py`) |
| TRIG-07 | Mute suppresses non-escalating trigger, expiry respected, always-escalating rejected | unit | `pytest engine/tests/test_mutes.py -x` | ❌ Wave 0 |
| RISK-01 | Concentration checks vs. `position_cap_pct`/IPS.md sector+top5 | unit | `pytest engine/tests/test_risk_checks.py::test_concentration -x` | ❌ Wave 0 |
| RISK-02 | Liquidity fails closed on NULL/derived ADTV | unit | `pytest engine/tests/test_risk_checks.py::test_liquidity_fail_closed -x` | ❌ Wave 0 |
| RISK-03 | Any ticker flag blocks | unit | `pytest engine/tests/test_risk_checks.py::test_flag_blocks -x` | ❌ Wave 0 |
| RISK-04 | Grandfathered warns, new breach blocks | unit | `pytest engine/tests/test_risk_checks.py::test_grandfather -x` | ❌ Wave 0 |
| RISK-05 | Correlated cluster ≥3 @ >0.75 warns | integration | `pytest --run-integration engine/tests/test_risk_correlation.py -x` | ❌ Wave 0 |
| RISK-06 | Verdict object, not opinion — PASS is a written row | unit | `pytest engine/tests/test_risk_checks.py::test_pass_is_recorded -x` | ❌ Wave 0 |

### Sampling Rate
- **Per task commit:** unit tests only (`engine/tests/test_trigger_rules.py`,
  `engine/tests/test_risk_checks.py`, `engine/tests/test_mutes.py`) — no DB required, mirrors
  `test_indicators.py`'s connection-free split.
- **Per wave merge:** full `--run-integration` suite including the TRIG-06 replay gate.
- **Phase gate:** TRIG-06 replay green (>80% quiet-day rate) before `/gsd-verify-work` — this is
  Success Criterion 2, a hard gate per ROADMAP.md, not merely a checklist item.

### Wave 0 Gaps
- [ ] `engine/tests/test_trigger_rules.py` — pure-function unit tests, one per rule (TRIG-01..04)
- [ ] `engine/tests/test_triggers_git_only.py` — proves TRIG-05 by running with
  `IDX_POSTGRES_DSN`/journal-service concepts absent, git-only, mirroring the phase's own
  Success Criterion 5 demonstration requirement
- [ ] `engine/tests/test_trigger_replay.py` — the TRIG-06 CI gate, structurally following
  `test_ca_replay.py`'s fixture-seed + live-DB-assertion shape, `@pytest.mark.integration`
- [ ] `engine/tests/test_mutes.py` — TRIG-07, including the always-escalating-rejection validator
- [ ] `engine/tests/test_risk_checks.py` — RISK-01/02/03/04/06 unit tests
- [ ] `engine/tests/test_risk_correlation.py` — RISK-05, `@pytest.mark.integration` (needs real
  price history in the test DB)
- [ ] `infra/schema.sql` additions: `trigger_runs`, `triggers`, `risk_verdicts` tables
- [ ] `engine/tests/conftest.py`: add the three new tables to the `pg_conn` fixture's TRUNCATE
  list (Pitfall 4)

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No | Phase 5 has no network-facing surface; runs as a local/CI compute job |
| V3 Session Management | No | Same as above |
| V4 Access Control | No | Single-user system; no multi-tenant boundary in this phase |
| V5 Input Validation | Yes | `policy/muted_triggers.yml` and `policy/IPS.md` are parsed inputs — use Pydantic `extra="forbid"` models (per this repo's universal convention) for `MuteFile`, never permissive parsing; `engine/etl/db.py::upsert_many`'s existing identifier whitelist (`_IDENT_RE`) already covers the SQL-injection surface for any new table — reuse it, do not write new raw SQL string interpolation |
| V6 Cryptography | No | No secrets, no crypto operations in this phase |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SQL injection via a dynamically-built column/table name | Tampering | `engine/etl/db.py::_IDENT_RE` whitelist, already in place — reuse `upsert_many` rather than hand-writing SQL for the new tables |
| A malformed/hand-edited `muted_triggers.yml` silently muting an always-escalating trigger | Tampering / Repudiation | `Mute`'s `_reject_always_escalating` validator (Pattern 4) — raises at load time, fails the run loudly rather than silently suppressing a `T_STOP`/`T_FLAG`/`T_VALUE_DRY` |
| A YAML file with unexpected extra keys silently ignored (e.g. a typo'd `expirey:` field leaving `expiry` unset and defaulting to "no expiry") | Tampering | `extra="forbid"` on every Pydantic model (universal repo convention) turns a typo into a load-time `ValidationError` instead of a silently-permanent mute, directly serving TRIG-07's "never permanently" requirement |

## Sources

### Primary (HIGH confidence)
- `IDX_RESEARCH_BLUEPRINT.md` §7.1–7.4 — indicator set, 16 trigger rules table, risk limit
  checks table, trigger engine flow diagram (read directly, 2026-08-17)
- `policy/IPS.md` — authoritative limit values, grandfathered breach table, liquidity/turnover
  rules (read directly, 2026-08-17)
- `engine/schema/position.py`, `engine/schema/indicator.py`, `infra/schema.sql`,
  `engine/etl/ticker_flags.py`, `engine/etl/auto_rejection.py`, `engine/journal/frontmatter_io.py`,
  `engine/checks/validate_positions.py`, `policy/auto_rejection_regimes.yml`,
  `engine/tests/test_ca_replay.py`, `engine/compute/indicators.py`, `engine/etl/db.py`,
  `engine/tests/conftest.py`, `engine/compute/calendar.py`, `positions/*.md`,
  `universe/tracked.yml`, `pyproject.toml` — all read directly, 2026-08-17
- Live Postgres queries against the project's own docker-compose database
  (`postgresql://idx:***@127.0.0.1:5433/idx`) — row counts, percentile statistics, correlation
  coefficients, zero-volume/zero-move day counts, `macro`/`financials`/`announcements`/
  `corporate_actions` coverage, all executed and verified 2026-08-17

### Secondary (MEDIUM confidence)
None — this research relied entirely on the codebase and a live database query against this
project's own data, not external documentation, since Phase 5 introduces no new library.

### Tertiary (LOW confidence)
None.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new dependency; every library cited is already pinned and in use
- Architecture: HIGH — schema and structure recommendations are grounded in existing, verified
  codebase precedent (D-06's `indicators` typed-column rationale, `auto_rejection.py`'s
  Pydantic/YAML pattern, `db.py`'s upsert helper)
- Pitfalls: HIGH for Pitfalls 1, 2, 3, 4, 6 (each directly verified against live data or code);
  MEDIUM for Pitfall 5 (a reading of CONTEXT/blueprint intent, not independently confirmable
  without operator input) and Pitfall 7/8 (process discipline recommendations, not verifiable
  facts)
- Calibration constants (D-02's exact percentile, D-04's final thresholds): LOW by design — the
  CONTEXT explicitly reserves these for hand-tuning against real replay output; this research
  provides the raw percentile/correlation data needed to start that process, not the final numbers

**Research date:** 2026-08-17
**Valid until:** No external dependency is time-sensitive; re-verify the live-data percentile/
correlation numbers if significant new `ohlcv` history accumulates before planning begins (the
underlying `ohlcv` table is live and will have grown by the time Phase 5 executes) — treat the
specific numbers in Pattern 1/5 as a snapshot, not a permanently fixed fact.
