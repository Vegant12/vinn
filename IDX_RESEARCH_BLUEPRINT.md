# IDX Research System — Technical Blueprint

**Version:** 1.0
**Date:** 2026-08-05
**Status:** Design complete, implementation not started
**Owner:** V

---

## 0. How to read this document

Sections 1–3 are context. Sections 4–10 are the build spec — a developer should be able to implement from these alone. Sections 11–14 are operating concerns. Appendix A contains example outputs that define "done" for the report layer.

Anything marked **[HARD RULE]** is a constraint that, if violated, breaks the system's guarantees. Do not relax these for convenience.

---

## 1. Project overview and objectives

### 1.1 What this is

A semi-automated equity research system for the Indonesia Stock Exchange (IDX). It maintains a persistent, versioned investment thesis for each position in a watchlist, monitors those positions for material change, and produces structured research artifacts using a multi-agent LLM pipeline built on Claude.

### 1.2 What this is not

- Not an execution system. It never places orders.
- Not an advisory product. Single-user, personal research only. (See §13.5 on regulatory constraints if that ever changes.)
- Not a quant/statistical alpha system. It does not attempt to predict returns from price data.

### 1.3 Objectives, in priority order

| # | Objective | Measured by |
|---|---|---|
| O1 | Never lose a thesis or the reasoning behind it | Git history completeness; zero unrecoverable state |
| O2 | Surface material change within one trading day | Trigger detection latency; false-negative rate |
| O3 | Suppress non-material noise | % of trading days producing zero action items (target: >80%) |
| O4 | Make decision quality measurable | Prediction ledger coverage (target: 100% of rated calls) |
| O5 | Reduce, not increase, trading frequency | Annual turnover (target: <40%) |
| O6 | Keep running cost bounded | Monthly token spend within budget (§12.4) |

**O5 is not a typo.** The primary failure mode of a system like this is that a well-formatted daily brief saying "BUY, conviction 4" increases trade frequency. On IDX, with round-trip costs plus spread, higher turnover is a reliable way to underperform a portfolio left alone. The system is explicitly designed to output "no change" most days.

### 1.4 Non-goals for v1

- Intraday monitoring (EOD only)
- Options, bonds, or derivatives
- Multi-user access or auth beyond single-user API keys
- Automated order placement

---

## 2. Design principles

These drive every structural decision below.

| Principle | Consequence |
|---|---|
| **State lives in files, not chat** | LLM conversations degrade under summarization. Git is the source of truth for theses. |
| **Determinism where determinism is cheap** | Indicators, triggers, and risk limits are code. LLMs never compute numbers that could be computed. |
| **Evidence is separate from decision** | Analyst agents may not emit ratings. Ratings come only from the decision tier. |
| **Opposition is structural, not optional** | Bull and bear cases are produced in isolated contexts, not by one agent asked to "consider both sides." |
| **Every rated call is logged and later graded** | Without a falsification loop, the system is unfalsifiable and therefore worthless. |
| **Portfolio risk does not wait for a ticker trigger** | Concentration builds quietly while every position looks individually fine. |

---

## 3. System architecture

### 3.1 High-level view

```mermaid
flowchart TB
    subgraph EXT["External data sources"]
        IDX["IDX website<br/>(disclosures, XBRL)"]
        VEND["Vendor API<br/>(Sectors / Invezgo)"]
        YF["yfinance<br/>(fallback OHLCV)"]
        MACRO["BI / BPS / commodity<br/>(macro)"]
    end

    subgraph ING["Ingestion layer — Cloud Run Jobs"]
        ETL["ETL workers<br/>(Python)"]
    end

    subgraph STORE["Storage"]
        TSDB[("TimescaleDB<br/>time series, events,<br/>predictions")]
        GIT[("Git repo<br/>policy, theses,<br/>reports, prompts")]
    end

    subgraph ENGINE["Deterministic engine — Cloud Run Job"]
        IND["Indicator calculator"]
        TRIG["Trigger engine"]
        RISK["Risk limit checker"]
    end

    subgraph MCP["MCP layer — Cloud Run Service"]
        DATA["idx-data<br/>(read-only)"]
        JOUR["idx-journal<br/>(read/write → git)"]
    end

    subgraph CLAUDE["Claude orchestration"]
        ROUT["Routines<br/>(scheduled)"]
        SUB["Sub-agents<br/>A1-A5, R1-R3, D1-D3"]
        CHAT["Interactive project<br/>(ad-hoc Q&A)"]
    end

    IDX --> ETL
    VEND --> ETL
    YF --> ETL
    MACRO --> ETL
    ETL --> TSDB
    TSDB --> IND --> TSDB
    TSDB --> TRIG
    GIT --> TRIG
    TSDB --> RISK
    GIT --> RISK
    TSDB --> DATA
    TRIG --> DATA
    RISK --> DATA
    GIT <--> JOUR
    DATA --> ROUT
    JOUR <--> ROUT
    ROUT --> SUB
    DATA --> CHAT
    JOUR <--> CHAT
```

### 3.2 The four planes

| Plane | Responsibility | Implementation | Never does |
|---|---|---|---|
| **Data plane** | Fetch, normalize, store market and corporate data | Python ETL → TimescaleDB | Interpret |
| **Compute plane** | Indicators, triggers, risk limits | Python, pure functions | Judge materiality of narrative |
| **Judgment plane** | Analysis, debate, thesis, decision | Claude agents | Calculate numbers |
| **State plane** | Persist thesis, history, predictions | Git + TimescaleDB | Contain unversioned truth |

**[HARD RULE]** No component crosses plane boundaries. If you find yourself writing "the agent should calculate the 20-day average volume," you have crossed a boundary — that belongs in the compute plane.

### 3.3 Why two storage systems

| Data | Store | Reason |
|---|---|---|
| OHLCV, indicators, flow, announcements, macro | TimescaleDB | High volume, time-indexed, needs range queries and hypertable compression |
| Theses, policy, rubrics, agent prompts, generated reports | Git | Needs diff history, human editing, and review. A thesis change should be a commit you can read. |
| Prediction ledger | TimescaleDB | Queried analytically for calibration; also mirrored to git as monthly snapshots |

**[HARD RULE]** No dual-write. A given fact has exactly one authoritative home. Position theses are authoritative in git; the engine reads them through the journal MCP, never from a cached copy in Postgres.

---

## 4. Repository layout

```
idx-research/
├── .claude/
│   ├── agents/                    # sub-agent definitions (see §8)
│   │   ├── a1-fundamentals.md
│   │   ├── a2-technical.md
│   │   ├── a3-flow.md
│   │   ├── a4-disclosure.md
│   │   ├── a5-macro.md
│   │   ├── r1-bull.md
│   │   ├── r2-bear.md
│   │   ├── r3-research-manager.md
│   │   ├── d1-position.md
│   │   ├── d2-risk.md
│   │   └── d3-portfolio-manager.md
│   └── CLAUDE.md                  # orchestrator standing instructions
├── policy/
│   ├── IPS.md                     # investment policy statement — sizing, limits, exclusions
│   ├── lessons.md                 # written by M1, injected into D3 prompt
│   ├── conviction-scale.md
│   └── rubrics/
│       ├── initial.md
│       ├── delta.md
│       ├── earnings.md
│       ├── screener.md
│       └── risk-sweep.md
├── universe/
│   ├── candidates.yml             # engine-generated weekly (screener, v2/deferred)
│   └── excluded.yml               # permanent category-level exclusions + reason
├── positions/                     # ever-held: status HOLDING | SOLD
│   ├── BBCA.md                    # ← authoritative thesis state
│   ├── CBDK.md
│   └── ...
├── watchlist/                     # never-bought or under consideration: status WATCHLIST | REJECTED
│   ├── ASII.md
│   └── ...
├── analysis/
│   └── <TICKER>/<YYYY-MM-DD>/     # per-run agent artifacts
│       ├── A1.md ... A5.md
│       ├── R1.md, R2.md, R3.md
│       └── D1.md, D2.md, D3.md
├── reports/
│   ├── daily/YYYY-MM-DD.md
│   ├── weekly/YYYY-Www.md
│   ├── earnings/<TICKER>-YYYYQn.md
│   └── calibration/YYYY-MM.md
├── engine/                        # Python — see §6, §7
│   ├── ingest/
│   ├── indicators/
│   ├── triggers/
│   ├── risk/
│   └── tests/
├── mcp/
│   ├── idx_data/
│   └── idx_journal/
└── infra/
    ├── Dockerfile.engine
    ├── Dockerfile.mcp
    ├── schema.sql
    └── cloudbuild.yaml
```

---

## 5. Data model

### 5.1 TimescaleDB schema

```sql
-- ============ Time series ============
CREATE TABLE ohlcv (
    ticker      TEXT        NOT NULL,
    ts          DATE        NOT NULL,
    open        NUMERIC(18,4) NOT NULL,
    high        NUMERIC(18,4) NOT NULL,
    low         NUMERIC(18,4) NOT NULL,
    close       NUMERIC(18,4) NOT NULL,
    volume      BIGINT      NOT NULL,
    value       BIGINT      NOT NULL,   -- IDR turnover; IDX-critical for liquidity
    frequency   BIGINT,                 -- trade count
    adj_factor  NUMERIC(18,8) NOT NULL DEFAULT 1.0,
    source      TEXT        NOT NULL,
    PRIMARY KEY (ticker, ts)
);
SELECT create_hypertable('ohlcv', 'ts');

CREATE TABLE indicators (
    ticker      TEXT  NOT NULL,
    ts          DATE  NOT NULL,
    payload     JSONB NOT NULL,         -- {sma20, sma50, sma200, rsi14, macd, atr14, adtv20, vol60, ...}
    engine_ver  TEXT  NOT NULL,         -- bump on any formula change
    PRIMARY KEY (ticker, ts)
);
SELECT create_hypertable('indicators', 'ts');

-- ============ Corporate ============
CREATE TABLE announcements (
    id            TEXT PRIMARY KEY,     -- sha256(url + title)
    ticker        TEXT NOT NULL,
    published_at  TIMESTAMPTZ NOT NULL,
    title         TEXT NOT NULL,
    url           TEXT NOT NULL,
    category      TEXT,                 -- IDX category
    materiality   TEXT,                 -- MATERIAL|CONTEXT|NOISE — set by A4
    body_path     TEXT,                 -- GCS object key for PDF
    ingested_at   TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX ON announcements (ticker, published_at DESC);

CREATE TABLE corporate_actions (
    id           TEXT PRIMARY KEY,
    ticker       TEXT NOT NULL,
    action_type  TEXT NOT NULL,         -- DIVIDEND|SPLIT|REVERSE|RIGHTS|BONUS|MERGER|WARRANT
    cum_date     DATE, ex_date DATE, record_date DATE, payment_date DATE,
    ratio        TEXT,                  -- e.g. "5:2"
    price        NUMERIC(18,4),         -- exercise/dividend per share
    raw          JSONB
);

CREATE TABLE financials (
    ticker       TEXT NOT NULL,
    period       TEXT NOT NULL,         -- '2026Q2'
    statement    TEXT NOT NULL,         -- IS|BS|CF
    payload      JSONB NOT NULL,        -- normalized line items
    filed_at     TIMESTAMPTZ NOT NULL,
    source       TEXT NOT NULL,         -- 'IDX_XBRL' | vendor
    PRIMARY KEY (ticker, period, statement)
);

CREATE TABLE flow (
    ticker       TEXT NOT NULL,
    ts           DATE NOT NULL,
    foreign_buy  BIGINT, foreign_sell BIGINT, foreign_net BIGINT,
    top_brokers  JSONB,                 -- [{code, net_lot, net_value}]
    PRIMARY KEY (ticker, ts)
);
SELECT create_hypertable('flow', 'ts');

CREATE TABLE ownership (
    ticker       TEXT NOT NULL,
    period       DATE NOT NULL,         -- KSEI monthly
    local_pct    NUMERIC(6,3),
    foreign_pct  NUMERIC(6,3),
    retail_pct   NUMERIC(6,3),
    institution_pct NUMERIC(6,3),
    PRIMARY KEY (ticker, period)
);

CREATE TABLE ticker_flags (
    ticker       TEXT NOT NULL,
    ts           DATE NOT NULL,
    uma          BOOLEAN DEFAULT FALSE,
    suspended    BOOLEAN DEFAULT FALSE,
    special_notation TEXT,              -- letter codes
    full_call_auction BOOLEAN DEFAULT FALSE,
    PRIMARY KEY (ticker, ts)
);

CREATE TABLE macro (
    series_id    TEXT NOT NULL,         -- BI_RATE, USDIDR, CPI_YOY, ICI4_COAL, CPO_MYR, LME_NI
    ts           DATE NOT NULL,
    value        NUMERIC(18,6) NOT NULL,
    PRIMARY KEY (series_id, ts)
);
SELECT create_hypertable('macro', 'ts');

-- ============ Decisions ============
CREATE TABLE predictions (
    id           UUID PRIMARY KEY,
    ticker       TEXT NOT NULL,
    made_at      DATE NOT NULL,
    rating       TEXT NOT NULL,         -- STRONG_BUY|BUY|HOLD|SELL|STRONG_SELL
    conviction   SMALLINT NOT NULL CHECK (conviction BETWEEN 1 AND 5),
    horizon_days INT NOT NULL,
    ref_price    NUMERIC(18,4) NOT NULL,
    fair_value   NUMERIC(18,4),
    stop         NUMERIC(18,4),
    targets      NUMERIC(18,4)[],
    thesis_hash  TEXT NOT NULL,         -- git blob sha of positions/<T>.md at decision time
    matures_at   DATE NOT NULL,
    -- graded later
    graded_at    DATE,
    outcome_px   NUMERIC(18,4),
    raw_return   NUMERIC(10,4),
    bench_return NUMERIC(10,4),         -- IHSG over same window
    alpha        NUMERIC(10,4),
    hit          BOOLEAN,
    note         TEXT
);

CREATE TABLE run_log (
    id           UUID PRIMARY KEY,
    pipeline     TEXT NOT NULL,         -- daily|weekly|earnings|full|risk_sweep|calibration
    started_at   TIMESTAMPTZ NOT NULL,
    finished_at  TIMESTAMPTZ,
    status       TEXT NOT NULL,         -- OK|PARTIAL|FAILED
    tickers      TEXT[],
    tokens_in    BIGINT, tokens_out BIGINT,
    error        TEXT
);
```

### 5.2 Position file format

**Directory split (corrected 2026-08-07 — see `.planning/decisions/`):** `positions/` holds every company that is or has ever been a holding (`status: HOLDING | SOLD`); `watchlist/` holds every company under research consideration that has never been bought (`status: WATCHLIST | REJECTED`). This is a deliberate two-directory design, not the single-status-enum `HELD | WATCHING | EXITED` originally sketched here — each directory keeps its own smaller schema, and a company only ever exists in one at a time.

**Promotion (watchlist → holding):** `git mv watchlist/<TICKER>.md positions/<TICKER>.md` in a single commit — never copy-then-delete. This preserves git history/blame across the directory boundary and keeps `thesis_hash` (§5.1, defined as the git blob SHA) meaningful across the transition. `security_id` MUST be carried forward unchanged; tooling must check the promoted file's `security_id` matches the pre-promotion value, not a freshly generated one. On promotion, add the HOLDING-only fields (`rating`, `current_weight_pct`, `cost_basis`, `stop`, `targets`) — do not re-write the fields that already existed.

**Archive (sale):** a sold holding stays in `positions/` — it does **not** move to a third directory. Its `status` becomes `SOLD` and it gains `exit_date`, `exit_reason`, `final_return_pct`, `thesis_outcome`, `lessons_learned`. `positions/` is therefore "ever-held," not "currently-held" — every read of `positions/` for portfolio-level purposes (risk checks, triggers, the daily brief) MUST filter to `status == HOLDING`.

**Rejection:** a watchlisted company that is passed over stays in `watchlist/` with `status: REJECTED` plus `rejected_date`/`rejection_reason`, rather than being deleted — the research is not lost if the thesis changes later.

`positions/BBCA.md` — **the authoritative thesis record for a holding.** YAML frontmatter is machine-parsed by the trigger engine; the body is for humans and agents.

```yaml
---
security_id: <uuid-v4>             # generated once, at first_covered; stable for the security's entire life
ticker: BBCA
name: Bank Central Asia
sector: Financials
status: HOLDING                   # HOLDING | SOLD
first_covered: 2025-11-02
last_reviewed: 2026-08-04
rating: BUY
conviction: 4
thesis_status: INTACT             # INTACT|STRENGTHENED|WEAKENED|BROKEN
horizon_days: 365
fair_value: 11200
fv_method: DDM
fv_updated: 2026-07-15
buy_zone: [8900, 9350]
stop: 8200
targets: [10800, 12000]
position_cap_pct: 8.0
current_weight_pct: 6.2
adtv20_idr: 812000000000
flags: []
invalidators:
  - "NIM below 5.2% for two consecutive quarters"
  - "CASA ratio below 78%"
  - "Credit cost above 1.4% ex-restructuring"
# --- present only when status: SOLD ---
# exit_date: 2027-03-10
# exit_reason: "Thesis broken — NIM compression persisted two quarters"
# final_return_pct: 18.4
# thesis_outcome: SUCCEEDED       # SUCCEEDED | FAILED | MIXED
# lessons_learned: "..."
---

## Thesis
<2-4 sentences. Why this is owned.>

## Why (evidence)
- <claim + the number behind it>

## What would make me wrong
- <observable, dated, falsifiable>

## Levels logic
- Buy zone: <why these prices>
- Stop: <why this is thesis-invalidating, not noise>
- Targets: <what has to be true>

## Event log
| Date | Type | Note | Report |
|---|---|---|---|
| 2026-08-04 | DELTA | Volume spike, thesis intact | reports/daily/2026-08-04.md |
| 2026-07-15 | EARNINGS | Q2 beat, FV 10,800 → 11,200 | reports/earnings/BBCA-2026Q2.md |

## Data gaps
- <what could not be verified this cycle>
```

**[HARD RULE]** The frontmatter is the interface contract. Any field the engine reads must be present and typed. Add a CI check (§10.4) that validates every position file against a Pydantic schema on every commit.

### 5.2b Watchlist file format

`watchlist/ASII.md` — the pre-purchase research record. Same body-section shape as a position file (Thesis / Why / What would make me wrong / Data gaps), minus the portfolio-specific fields that only make sense once capital is committed.

```yaml
---
security_id: <uuid-v4>             # generated once, at date_added; carried forward unchanged on promotion
ticker: ASII
name: Astra International
sector: Industrials
status: WATCHLIST                  # WATCHLIST | REJECTED
date_added: 2026-08-07
last_reviewed: 2026-08-07
conviction: 3
horizon_days: 365
fair_value: <null until researched>
fv_method: <null until researched>
buy_zone: <null until researched>
watch_priority: MEDIUM             # HIGH | MEDIUM | LOW
reasons_not_buying: "Valuation not yet at buy zone; awaiting Q3 results"
invalidators:
  - "<observable, dated, falsifiable — same bar as a position file>"
# --- present only when status: REJECTED ---
# rejected_date: 2026-09-01
# rejection_reason: "..."
---

## Thesis
## Why (evidence)
## What would make me wrong
## Catalysts
- <expected events that would move conviction or price>

## Data gaps
- <what could not be verified this cycle>
```

A watchlist file has no `Event log` in v1 — event logging (STATE-07) is a `positions/` concept tied to acted-on decisions. It has no prediction-ledger row either: `predictions` (§5.1) is populated only when a security is `HOLDING`, since grading an opinion nobody acted on would dilute the calibration signal the ledger exists to produce. A watchlist entry may carry `fair_value`/`buy_zone`/`conviction` as a pre-trade opinion, but that opinion is never graded until the security is promoted and a rating is issued.

**[HARD RULE]** Same as positions: the frontmatter is the interface contract, validated against its own Pydantic schema on every commit.

---

## 6. MCP servers

Two servers, deliberately split by read/write. This lets you grant a session read-only access when you don't trust it to mutate state.

### 6.1 `idx-data` (read-only)

| Tool | Signature | Returns |
|---|---|---|
| `get_quote` | `(ticker)` | Latest close, change, volume, value, flags |
| `get_ohlcv` | `(ticker, start, end, adjusted=True)` | OHLCV series |
| `get_indicators` | `(ticker, date=None, set="standard")` | Precomputed indicator payload |
| `get_financials` | `(ticker, periods=8, statement="ALL")` | Normalized statements + derived ratios |
| `get_announcements` | `(ticker, since, materiality=None)` | Disclosure list with URLs |
| `get_corporate_actions` | `(ticker, since)` | CA records |
| `get_flow` | `(ticker, days=60)` | Foreign net + broker summary series |
| `get_ownership` | `(ticker, months=12)` | KSEI ownership series |
| `get_flags` | `(ticker)` | UMA / suspension / special notation / FCA |
| `get_macro` | `(series_ids[], days)` | Macro series |
| `get_peers` | `(ticker)` | Sector peers with comparable multiples |
| `get_daily_triggers` | `(date)` | `[{ticker, triggers[], evidence{}}]` |
| `get_risk_report` | `(date)` | Portfolio-level exposure and limit breaches |
| `screen` | `(filters{})` | Candidate list from `candidates.yml` criteria |

**[HARD RULE]** Every response includes `data_asof` and `source`. Any agent that states a number without a traceable `data_asof` is producing a hallucination risk, and the rubric requires it to be cited.

### 6.2 `idx-journal` (read/write, git-backed)

| Tool | Signature | Effect |
|---|---|---|
| `get_position` | `(ticker)` | Parsed frontmatter + body from `positions/` |
| `list_positions` | `(status=None)` | `positions/` entries, optionally filtered to `HOLDING` or `SOLD` |
| `list_watchlist` | `(status=None)` | `watchlist/` entries, optionally filtered to `WATCHLIST` or `REJECTED` (Phase 8 scope — not built in Phase 1) |
| `upsert_position` | `(ticker, frontmatter_patch, body_sections)` | Commit to git with message |
| `append_event` | `(ticker, date, type, note, report_path)` | Appends event log row, commits |
| `write_report` | `(path, content)` | Commits a generated report |
| `write_analysis_artifact` | `(ticker, date, agent_id, content)` | Writes `analysis/<T>/<date>/<agent>.md` |
| `read_analysis_artifacts` | `(ticker, date, agent_ids[])` | For the researcher/decision tiers |
| `record_prediction` | `(...)` | Inserts into `predictions` |
| `get_open_predictions` | `(ticker=None)` | Ungraded calls |
| `get_calibration` | `(lookback_months=12)` | Hit rate + Brier by conviction level |
| `read_policy` | `(name)` | IPS, lessons, rubric, conviction scale |

**Implementation:** wrap a local clone; each write is `add → commit → push` with a structured commit message (`[delta] BBCA conviction 4→3`). Serialize writes behind a lock; last-write-wins on conflict is unacceptable here.

**[HARD RULE]** `upsert_position` must reject a patch that changes `rating` or `conviction` without an accompanying `record_prediction` call in the same session. No unlogged rated calls.

---

## 7. Deterministic engine

Pure Python, no LLM. Runs as a Cloud Run Job.

### 7.1 Indicator set

Computed once per ticker per day, versioned by `engine_ver`.

| Group | Fields |
|---|---|
| Trend | `sma20/50/200`, `ema12/26`, `macd`, `macd_signal`, `macd_hist` |
| Momentum | `rsi14`, `stoch_k/d`, `roc20` |
| Volatility | `atr14`, `bb_upper/mid/lower`, `realized_vol60` |
| Volume | `vol_ma20`, `vol_ratio`, `obv`, **`adtv20_idr`** |
| Structure | `pivot_high/low` (fractal), `dist_to_sma200_pct`, `52w_high/low` |

`adtv20_idr` is the most important field in this table for IDX and is frequently omitted from generic indicator libraries. It gates position sizing (§7.3).

### 7.2 Trigger rules

Run after close, ~17:15 WIB. Each trigger carries its evidence payload.

| ID | Condition | Class |
|---|---|---|
| `T_MOVE` | `abs(ret_1d) > 1.5 × stdev(ret_60d)` | Price |
| `T_GAP` | `abs(open/prev_close - 1) > 3%` | Price |
| `T_VOLUME` | `volume > 2.5 × vol_ma20` | Volume |
| `T_VALUE_DRY` | `adtv20_idr < position_value × 20` | **Liquidity — always escalates** |
| `T_ZONE_IN` | `close` entered `buy_zone` | Level |
| `T_STOP` | `close < stop` | **Level — always escalates** |
| `T_TARGET` | `close >= targets[i]` | Level |
| `T_MA_CROSS` | `sma50` crossed `sma200` either way | Technical |
| `T_RSI` | `rsi14 > 70` or `< 30` | Technical |
| `T_ANNOUNCE` | New announcement since last run | Corporate |
| `T_FILING` | New `financials` row | Corporate |
| `T_CA` | New corporate action, or `ex_date` within 5 trading days | Corporate |
| `T_FLAG` | Any change in `ticker_flags` | **Risk — always escalates** |
| `T_MACRO` | BI rate change, or USD/IDR 5d move > 2% | Macro |
| `T_COMMODITY` | Sector-linked commodity 5d move > 7% | Macro |
| `T_STALE` | `last_reviewed` older than 90 days | Hygiene |

**[HARD RULE]** Triggers marked *always escalates* bypass any suppression logic and appear in the daily brief even if the LLM pipeline fails.

### 7.3 Risk limit checks

Run unconditionally, weekly and on every decision. These **fail**, they do not opine.

**Scope:** every check in §7.2 and §7.3 reads `positions/` filtered to `status == HOLDING` — a `SOLD` entry in `positions/` (see §5.2) is excluded from triggers, risk checks, and the daily brief, exactly as if it were absent. `watchlist/` entries are never read by the trigger or risk engine in v1.

| Check | Limit (from `IPS.md`) | Action on breach |
|---|---|---|
| Single position weight | ≤ 8% (≤ 4% if conviction ≤ 3) | Block increase |
| Sector weight | ≤ 30% | Block increase |
| Top-5 concentration | ≤ 55% | Warn |
| Liquidity | position value ≤ 20 × `adtv20_idr` ÷ 100 | Block entry |
| Special notation / FCA | Any flag present | Block entry, force review |
| IDR-denominated share of total net worth | ≤ 70% | Warn |
| Correlated cluster | ≥ 3 positions with 120d return corr > 0.75 | Warn |
| Open predictions | Any position with no open prediction | Warn (coverage gap) |

### 7.4 Trigger engine flow

```mermaid
flowchart TD
    START([17:15 WIB, trading day]) --> ING[Run ETL: OHLCV, flow, announcements, flags]
    ING --> FRESH{Data fresh<br/>for all tickers?}
    FRESH -->|No| ALERT[Emit STALE_DATA alert]
    FRESH -->|Yes| IND[Compute indicators]
    ALERT --> IND
    IND --> LOAD[Load all position frontmatter via idx-journal]
    LOAD --> EVAL[Evaluate 16 trigger rules per ticker]
    EVAL --> RISK[Run portfolio risk checks]
    RISK --> ANY{Any triggers<br/>or breaches?}
    ANY -->|No| NOOP[Write reports/daily/DATE.md = NO CHANGE<br/>Exit. Zero LLM cost.]
    ANY -->|Yes| PUB[Publish trigger set to get_daily_triggers]
    PUB --> FIRE[Signal Claude Routine T2]
    NOOP --> END([End])
    FIRE --> END
```

---

## 8. Agent role structure

### 8.1 Roster

| ID | Role | Tier | Context isolation | May emit rating? |
|---|---|---|---|---|
| A1 | Fundamentals Analyst | Evidence | Yes | **No** |
| A2 | Technical Analyst | Evidence | Yes | **No** |
| A3 | Flow Analyst | Evidence | Yes | **No** |
| A4 | Disclosure & News Analyst | Evidence | Yes | **No** |
| A5 | Macro & Sector Analyst | Evidence | Yes | **No** |
| R1 | Bull Researcher | Debate | Yes — no sight of R2 | No |
| R2 | Bear Researcher | Debate | Yes — no sight of R1 in round 1 | No |
| R3 | Research Manager | Debate | Reads A1–A5, R1, R2 | Thesis + conviction |
| D1 | Position Strategist | Decision | Reads R3 + IPS | Levels only |
| D2 | Risk Officer | Decision | Reads D1 + portfolio + engine risk report | **VETO** |
| D3 | Portfolio Manager | Decision | Reads all + lessons + calibration | **Final rating** |
| M1 | Reflection | Meta | Monthly, reads ledger | No |
| M2 | Rubric Auditor | Meta | Quarterly, reads reports | No |

### 8.2 The two constraints that make this work

**[HARD RULE 1] — Analysts may not rate.** An A-tier output containing "BUY", "attractive", "undervalued", or a recommendation is a schema violation. They output findings, magnitudes, and a `data_confidence` score. The moment an analyst writes a conclusion, every downstream agent anchors to it and the debate becomes theatre.

**[HARD RULE 2] — Researchers may not introduce facts.** Every claim in R1/R2 must cite an A-tier artifact by file and line. New numbers at the debate tier are the single most common hallucination vector in multi-agent finance systems.

### 8.3 Agent file template

Each `.claude/agents/<id>.md`:

```markdown
---
name: a1-fundamentals
description: Extracts fundamental evidence. Emits findings, never ratings.
tools: [mcp__idx-data__get_financials, mcp__idx-data__get_peers,
        mcp__idx-journal__write_analysis_artifact]
---

# Role
<one paragraph>

# Inputs
<which MCP calls, in what order>

# Output schema
<YAML + required sections>

# Hard constraints
- MUST NOT output a rating, recommendation, or valuation judgment.
- MUST cite data_asof for every figure.
- MUST populate `data_gaps` — an empty data_gaps section is a schema violation.
- MUST write output via write_analysis_artifact before ending.
```

### 8.4 A-tier output schema (common)

```yaml
---
agent: A1
ticker: BBCA
date: 2026-08-04
data_confidence: 4        # 1-5, how complete/reliable the inputs were
data_asof: 2026-08-04
sources: [IDX_XBRL, vendor]
---
## Findings
- <fact>. [source, asof]
## Changes since last run
- <what moved>
## Data gaps
- <what could not be verified>
```

### 8.5 Debate protocol

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant A as A1-A5 (parallel)
    participant R1 as Bull
    participant R2 as Bear
    participant R3 as Research Mgr

    O->>A: dispatch, isolated contexts
    A-->>O: A1.md ... A5.md
    O->>R1: read A1-A5 only
    O->>R2: read A1-A5 only
    R1-->>O: R1.md (round 1)
    R2-->>O: R2.md (round 1)
    O->>R1: read R2.md, rebut
    O->>R2: read R1.md, rebut
    R1-->>O: R1.md (round 2)
    R2-->>O: R2.md (round 2)
    O->>R3: read A1-A5, R1, R2
    R3-->>O: thesis, fair value, conviction
```

Round 1 is independent. Round 2 is rebuttal. **Two rounds maximum** — beyond that they converge on agreement, which is not the point.

### 8.6 Decision protocol

```mermaid
flowchart LR
    R3[R3 thesis] --> D1[D1 Position Strategist<br/>levels + tranches from IPS]
    D1 --> D2{D2 Risk Officer}
    ENG[Engine risk report] --> D2
    BOOK[Portfolio state] --> D2
    D2 -->|VETO| REJ[Reject / resize<br/>logged with reason]
    D2 -->|PASS| D3[D3 Portfolio Manager]
    LES[policy/lessons.md] --> D3
    CAL[Calibration table] --> D3
    D3 --> OUT[Final rating + conviction]
    OUT --> LOG[record_prediction]
    OUT --> UP[upsert_position]
    REJ --> LOG2[append_event REJECTED]
```

D2's veto is partly mechanical: the engine's hard limits (§7.3) are checked in code, and D2 cannot override a code-level block. D2's judgment is reserved for the softer questions — correlation, thesis overlap, timing concentration.

---

## 9. Pipelines and end-to-end workflow

### 9.1 Pipeline catalogue

| Pipeline | Agents invoked | Trigger | Cadence | Est. cost/run |
|---|---|---|---|---|
| **P0 Ingest + Triggers** | none (code) | Cron | Trading days 17:15 | ~$0 |
| **P1 Daily Delta** | 1–2 A-tier + R3 (+ D1/D3 if thesis changes) | Non-empty trigger set | Trading days 17:30 | Low |
| **P2 Earnings Review** | A1, A5 → R3 → D1, D2, D3 | `T_FILING` | ~4×/yr per ticker | Medium |
| **P3 Full Coverage** | A1–A5 → R1/R2/R3 → D1/D2/D3 | New coverage, `thesis_status: BROKEN`, or quarterly | Rare | High |
| **P4 Weekly Screener** | A1/A2 shallow over candidates → P3 on shortlist ≤3 | Cron | Sat 09:00 | Medium |
| **P5 Risk Sweep** | D2 only, whole book | Cron | Sat 08:00 | Low |
| **P6 Calibration** | M1 | Cron | 1st of month | Low |
| **P7 Rubric Audit** | M2 | Cron | Quarterly | Low |

### 9.2 Daily flow (P0 → P1)

```mermaid
flowchart TD
    A([17:15 Cron]) --> B[P0: ingest + indicators + triggers]
    B --> C{Trigger set empty<br/>and no risk breach?}
    C -->|Yes| D[Write NO CHANGE brief<br/>Exit — no LLM]
    C -->|No| E[17:30 Routine P1 starts]
    E --> F[get_daily_triggers]
    F --> G[For each triggered ticker:<br/>get_position]
    G --> H[Dispatch only the analyst<br/>matching the trigger class]
    H --> I[R3: compare evidence<br/>against stored thesis]
    I --> J{thesis_status<br/>changed?}
    J -->|INTACT| K[append_event<br/>No rating change<br/>No prediction]
    J -->|WEAKENED / STRENGTHENED / BROKEN| L[D1 → D2 → D3]
    L --> M[upsert_position<br/>record_prediction<br/>append_event]
    K --> N[Assemble consolidated daily brief]
    M --> N
    N --> O[write_report reports/daily/DATE.md]
    O --> P[Push notification]
    D --> Q([End])
    P --> Q
```

Trigger-class → analyst routing:

| Trigger class | Analyst dispatched |
|---|---|
| Price, Volume, Technical, Level | A2 |
| Corporate (`T_ANNOUNCE`, `T_CA`) | A4 |
| Corporate (`T_FILING`) | escalate to P2 |
| Macro | A5 |
| Liquidity, Risk flag | A3 + D2 |

**[HARD RULE]** P1 dispatches at most 2 analysts per ticker. If more than 2 trigger classes fire on one ticker, that ticker escalates to P3 instead — that many simultaneous signals means the situation warrants a full re-underwrite, not a patch.

### 9.3 Full coverage flow (P3)

```mermaid
flowchart TD
    S([P3 initiated]) --> PRE[Preflight: get_flags<br/>Suspended or FCA?]
    PRE -->|Yes| HALT[Halt. Write EXCLUDED note.<br/>Add to excluded.yml]
    PRE -->|No| PAR[Dispatch A1-A5 in parallel<br/>isolated contexts]
    PAR --> CHK{All 5 artifacts written<br/>and schema-valid?}
    CHK -->|No| RETRY[Retry failed agent once<br/>then mark PARTIAL]
    CHK -->|Yes| DEB[Debate: R1/R2 round 1]
    RETRY --> DEB
    DEB --> DEB2[R1/R2 round 2 rebuttal]
    DEB2 --> RM[R3 adjudicates<br/>thesis + FV + conviction]
    RM --> D1[D1 levels + tranches]
    D1 --> ENG[Engine hard limit check]
    ENG -->|BLOCK| VETO[Reject, log reason]
    ENG -->|PASS| D2[D2 soft risk judgment]
    D2 -->|VETO| VETO
    D2 -->|PASS| D3[D3 final call<br/>+ lessons + calibration]
    D3 --> W[upsert_position<br/>record_prediction<br/>write_report]
    VETO --> W2[append_event REJECTED]
    W --> E([End])
    W2 --> E
```

### 9.4 Weekly screener (P4)

The candidate list is produced **in code**, not by an LLM searching the market.

```mermaid
flowchart TD
    A([Sat 09:00]) --> B[Engine: filter all IDX tickers]
    B --> C["Hard filters:<br/>adtv20 > Rp 5bn<br/>mcap > Rp 2tn<br/>no special notation / UMA / FCA<br/>not in excluded.yml<br/>4+ quarters of filings"]
    C --> D["Rank by composite:<br/>value + quality + momentum<br/>+ flow persistence"]
    D --> E[Write universe/candidates.yml<br/>top 40]
    E --> F[A1 + A2 shallow pass<br/>over 40 candidates]
    F --> G{Any scoring above<br/>shortlist threshold?}
    G -->|No| H["Write 'Nothing qualified<br/>this week' — valid outcome"]
    G -->|Yes| I[Shortlist max 3]
    I --> J[Run P3 on each]
    J --> K[Assemble weekly report<br/>+ Deteriorating section from book]
    H --> K
    K --> L([write_report])
```

**[HARD RULE]** The screener must be able to return zero ideas. A screener that always fills its template is manufacturing candidates. Instrument this: if `nothing_qualified` never fires in 12 weeks, the threshold is wrong.

### 9.5 Interactive flow

```mermaid
sequenceDiagram
    participant U as You
    participant C as Claude (IDX Research project)
    participant J as idx-journal
    participant D as idx-data

    U->>C: "Should I add to CBDK here?"
    C->>J: get_position(CBDK)
    C->>D: get_quote, get_indicators, get_flags
    C->>J: read_policy(IPS)
    C->>D: get_risk_report
    C-->>U: Answer grounded in stored thesis + live data + limits
    U->>C: "Yes, adding 1 tranche"
    C->>J: append_event(CBDK, DECISION, ...)
    C->>J: record_prediction(...)
    Note over U,C: Chat is now disposable. State persisted.
```

---

## 10. Integration plan

### 10.1 Component communication matrix

| From | To | Protocol | Auth | Failure mode |
|---|---|---|---|---|
| ETL worker | Vendor API | HTTPS REST | API key (Secret Manager) | Retry ×3, exp backoff → mark stale |
| ETL worker | IDX site | HTTPS scrape | none | Retry, then `STALE_DATA` alert |
| ETL worker | TimescaleDB | psycopg3 | IAM + password | Transaction rollback |
| Engine job | TimescaleDB | psycopg3 | IAM | Job fails, alert |
| Engine job | idx-journal | HTTP (internal) | service-to-service token | Read-only fallback to last commit |
| Claude Routine | idx-data MCP | MCP over HTTPS | OAuth / bearer | Agent reports tool failure, run marked PARTIAL |
| Claude Routine | idx-journal MCP | MCP over HTTPS | OAuth / bearer | **Run aborts** — never proceed without write capability |
| idx-journal | GitHub | git over HTTPS | deploy key / PAT | Retry; on conflict, fail loudly |
| Cloud Scheduler | Cloud Run Job | HTTPS + OIDC | service account | Alert on non-2xx |

**[HARD RULE]** If `idx-journal` is unreachable, an LLM pipeline must abort rather than produce analysis it cannot persist. Unpersisted analysis is worse than none — you'll believe a review happened.

### 10.2 Orchestration surface

Claude Routines are the primary orchestration surface: they run on Anthropic-managed infrastructure on a schedule and work from a fresh clone, which fits this design exactly — the repo *is* the state, so a fresh clone loses nothing.

| Routine | Schedule | Prompt entry point |
|---|---|---|
| `daily-delta` | Weekdays 17:30 WIB | `.claude/CLAUDE.md` → P1 |
| `weekly-screener` | Sat 09:00 WIB | → P4 |
| `risk-sweep` | Sat 08:00 WIB | → P5 |
| `calibration` | 1st monthly 08:00 | → P6 |
| `rubric-audit` | Quarterly | → P7 |

Note: routines have a minimum interval of one hour, which is fine for an EOD system. Times are entered in local timezone. Add deterministic jitter tolerance — do not schedule anything that must fire exactly on the minute.

Fallback surface: Claude Desktop scheduled tasks, which run locally and require the app open. Use only for development.

### 10.3 Idempotency

Every pipeline is keyed on `(pipeline, date, ticker)` and checks `run_log` before starting. Re-running P1 for 2026-08-04 must produce the same commits, not duplicate event log rows. Analysis artifacts are written to date-stamped paths, so a rerun overwrites rather than appends.

### 10.4 CI checks (GitHub Actions)

| Check | Runs on | Fails build if |
|---|---|---|
| Position schema validation | every push to `positions/` | Frontmatter missing required field or wrong type |
| Report schema validation | every push to `reports/` | Header block invalid |
| Engine unit tests | every push to `engine/` | Any test fails |
| Indicator golden-file test | every push to `engine/indicators/` | Output differs without `engine_ver` bump |
| Corporate action replay test | weekly | Adjusted series breaks across a known rights issue |
| Prediction coverage | daily | Any `HELD` position with no open prediction |

The corporate action replay test is not optional. Rights issues (HMETD) are common on IDX and are the most likely source of silent data corruption in the whole system.

---

## 11. Technology stack

| Layer | Choice | Rationale | Alternative considered |
|---|---|---|---|
| Engine + ETL language | **Python 3.12** | The financial data ecosystem (pandas, XBRL parsers, statsmodels) is Python-only in practice. This is worth the context switch from your Java/Spring default; rewriting `arelle` or `pandas-ta` equivalents in Java is weeks of work for zero gain. | Java/Spring — familiar, but you'd be building the library layer yourself |
| MCP framework | **FastMCP (Python)** | Same language as the engine; shares the data access layer with zero duplication | TypeScript MCP SDK — would fork your data layer |
| Database | **TimescaleDB on Postgres** | Hypertables + compression suit daily OHLCV across ~900 tickers; you've already designed the schema. Plain Postgres would work but you'd hand-roll partitioning. | ClickHouse (overkill at this volume), DuckDB (no concurrent writes) |
| Thesis storage | **Git (GitHub)** | Diff history is the feature. A thesis change should be reviewable as a commit. Free audit trail, zero infra. | Postgres rows (no readable diffs), Notion (no API discipline) |
| Compute | **Cloud Run Jobs + Service** | Already in use; scale-to-zero suits a job that runs twice a day | GCE VM (idle cost), Cloud Functions (timeout limits on ETL) |
| Scheduling (code) | **Cloud Scheduler → Cloud Run Job** | Managed cron with OIDC auth | GitHub Actions cron (unreliable timing) |
| Scheduling (LLM) | **Claude Routines** | Managed, runs from fresh clone, no local machine dependency | Desktop scheduled tasks — require your machine awake |
| Agent runtime | **Claude Code sub-agents** | Isolated context windows per agent — the primitive this architecture requires and that chat windows cannot provide | Claude Projects chats (no context isolation), LangGraph (would duplicate what Claude Code already does, and adds a second orchestration surface to maintain) |
| Interactive layer | **Claude Project** | Chat is the right interface for ad-hoc questions | CLI (worse for exploratory Q&A) |
| Market data — prices | **Vendor API primary, yfinance fallback** | yfinance mishandles IDX rights issues and lacks flags/flow; acceptable only as a redundancy check | yfinance alone (see §13.2) |
| Market data — fundamentals | **IDX XBRL** (primary), vendor (convenience) | Official filings are the source of truth; vendor for normalization speed | yfinance financials (thin for IDX mid/small caps) |
| Secrets | **GCP Secret Manager** | Standard; avoids keys in the repo | .env files |
| Observability | **Cloud Logging + a status page in the repo** | `run_log` table plus a committed `STATUS.md` gives you a human-readable heartbeat | Full Grafana stack (disproportionate) |

### 11.1 On LangGraph

TradingAgents is built with LangGraph. Do not port it. You would be running two orchestration systems — Claude Routines for scheduling and LangGraph for the agent graph — with state split between them. Claude Code sub-agents give you context isolation and parallel dispatch, which is 90% of what the graph provides here. Revisit only if you need conditional branching that sub-agent dispatch genuinely cannot express.

---

## 12. Implementation roadmap

Ordered so that each milestone is independently useful. Do not build ahead.

### M0 — Manual foundation (target: 1 weekend)

**Goal:** the state layer exists and you are using it, with zero automation.

- [ ] Create `idx-research` repo with the §4 structure
- [ ] Write `policy/IPS.md` — sizing, sector caps, liquidity rule, exclusions, turnover cap
- [ ] Write `policy/conviction-scale.md`
- [ ] Hand-write `positions/*.md` for every current holding using the §5.2 format
- [ ] Start `predictions` as a JSONL file — one row per existing position, backdated honestly
- [ ] Set up a Claude Project pointed at the repo for interactive Q&A

**Exit criteria:** every holding has a written thesis with explicit invalidators, and you can answer "why do I own this" from a file rather than memory.

> This milestone delivers most of the practical value in the entire project. Everything after it is leverage on top of a discipline you've already established.

### M1 — Data plane (target: 1–2 weeks)

- [ ] Provision TimescaleDB, apply `schema.sql`
- [ ] ETL: OHLCV (vendor + yfinance cross-check), backfill 5 years for the watchlist
- [ ] ETL: IDX announcements scraper with dedup by content hash
- [ ] ETL: `ticker_flags` (UMA, suspension, special notation, FCA)
- [ ] Indicator calculator + golden-file tests
- [ ] **Corporate action replay test** — validate the adjusted series across a known historical rights issue
- [ ] Deploy `idx-data` MCP to Cloud Run, connect to Claude

**Exit criteria:** you can ask Claude "what's BBCA's RSI and is it flagged" and get a correct, sourced answer.

### M2 — Journal + triggers (target: 1–2 weeks)

- [ ] `idx-journal` MCP with git-backed writes and write serialization
- [ ] Position schema validation in CI
- [ ] Trigger engine, all 16 rules
- [ ] Risk limit checker (§7.3)
- [ ] Cloud Scheduler → P0 job, weekdays 17:15
- [ ] `reports/daily/` written by the engine even when the LLM tier is off

**Exit criteria:** a daily brief appears every trading day with zero LLM cost, and it says "NO CHANGE" on most days.

### M3 — Delta pipeline (target: 1 week)

- [ ] `.claude/agents/` for A2, A4, A5, R3
- [ ] `.claude/CLAUDE.md` orchestrator instructions
- [ ] Claude Routine `daily-delta`
- [ ] Trigger-class → analyst routing
- [ ] `record_prediction` enforced on any rating change

**Exit criteria:** a triggered ticker produces a delta report that correctly identifies whether the thesis moved, and the change is committed to git.

### M4 — Decision tier + debate (target: 2 weeks)

- [ ] A1, A3 agents
- [ ] R1/R2 with enforced context isolation and two-round rebuttal
- [ ] D1, D2, D3
- [ ] P3 full coverage pipeline
- [ ] P2 earnings pipeline
- [ ] P5 weekly risk sweep

**Exit criteria:** running P3 on a new ticker produces an initial analysis you would act on, and D2 correctly vetoes at least one contrived limit breach in testing.

### M5 — Feedback loop (target: 1 week)

- [ ] Prediction grading job (matures_at → outcome, alpha vs IHSG)
- [ ] M1 reflection agent writing `policy/lessons.md`
- [ ] `lessons.md` + calibration table injected into D3's prompt
- [ ] P6 monthly calibration report

**Exit criteria:** D3's prompt visibly contains your own past errors, and the monthly report shows hit rate by conviction level.

### M6 — Screener (target: 1–2 weeks)

- [ ] Candidate generation in code (hard filters + composite rank)
- [ ] A1/A2 shallow pass
- [ ] Shortlist → P3 escalation
- [ ] "Nothing qualified" as a first-class outcome
- [ ] P7 rubric audit

**Exit criteria:** the screener returns zero ideas at least once in the first eight weeks.

### 12.1 Sequencing rationale

| Built early | Because |
|---|---|
| State layer (M0) | Everything else writes to it; also the only part that works with no code |
| Triggers (M2) before agents (M3) | Without gating, the LLM tier is unaffordable and produces noise |
| Debate (M4) before screener (M6) | You need the analysis quality bar established before generating new ideas |
| Feedback loop (M5) before screener (M6) | Otherwise you scale idea generation before you can measure idea quality |

### 12.2 Critical path

```mermaid
gantt
    dateFormat YYYY-MM-DD
    title Implementation roadmap
    section Foundation
    M0 Manual state           :m0, 2026-08-08, 3d
    section Data
    M1 Data plane             :m1, after m0, 12d
    section Automation
    M2 Journal + triggers     :m2, after m1, 10d
    M3 Delta pipeline         :m3, after m2, 7d
    section Judgment
    M4 Decision tier + debate :m4, after m3, 14d
    M5 Feedback loop          :m5, after m4, 7d
    section Expansion
    M6 Screener               :m6, after m5, 10d
```

### 12.3 What to drop if time-constrained

In order of what you can live without: M6 (screener), then A3 (flow analyst), then the R1/R2 debate (fall back to R3 alone with a mandatory bear section). **Never drop M5** — without the feedback loop the system cannot be evaluated, and an unevaluable research system is a confidence generator, not a research system.

### 12.4 Cost model

| Pipeline | Runs/month | Rough tokens/run | Notes |
|---|---|---|---|
| P0 | ~20 | 0 | Pure code |
| P1 | ~4–8 (gated) | 30–60k | Only fires on triggers |
| P2 | ~7 | 80–120k | Earnings season clusters |
| P3 | ~2–4 | 200–350k | Full debate is the expensive one |
| P4 | 4 | 100–150k | Shallow pass over 40 |
| P5 | 4 | 20k | |
| P6 | 1 | 20k | |

Set a hard monthly budget in `IPS.md` and have the orchestrator check spend before starting P3. If the trigger gate is working, P1 should fire on fewer than a third of trading days.

---

## 13. Risks and limitations

### 13.1 Correlated agent error

**The most important limitation in this document.** Your eleven agents share one base model and one data feed. When five of them agree, that is not five independent confirmations — it is one model's prior restated five times in different costumes. The debate structure helps because you are *forcing* opposition rather than sampling opinions, but it does not create genuine independence.

**Mitigations:**
- Run R2 (bear) on a different model family than R1 where practical
- Require R2 to cite at least one A-tier finding that R1 omitted
- Track a "debate divergence" metric: if R1 and R2 converge more than 70% of the time, the isolation is leaking
- Treat agreement as weak evidence, not strong

### 13.2 IDX data integrity

| Risk | Impact | Mitigation |
|---|---|---|
| Rights issue (HMETD) adjustment errors | Silently corrupts every indicator and backtest | CA replay test in CI; cross-check two sources; flag any ticker with a CA in the last 60 days |
| IDX site structure changes | Announcement feed goes silent | Content-hash monitoring; alert if zero announcements ingested in 3 trading days |
| Vendor shutdown or price change | Data plane outage | Keep the ETL interface abstract; yfinance stays wired as degraded fallback |
| Thin-liquidity price marks | Fair value on stale prices | `T_VALUE_DRY` trigger; ADTV gate on entry |

### 13.3 Systemic behavioral risk

The system produces well-formatted, confident-looking output on a schedule. That is exactly the shape of thing that increases trading frequency. Guard rails:

- Turnover is a tracked KPI with a target ceiling, not a floor
- "NO CHANGE" is the expected daily output
- D3's prompt includes your own realized calibration, which will be humbling
- **[HARD RULE]** No pipeline may recommend an action on a position reviewed within the last 5 trading days unless a *always-escalates* trigger fired

### 13.4 Operational

| Risk | Mitigation |
|---|---|
| Silent scheduled task failure | `run_log` + committed `STATUS.md` heartbeat; alert if no daily brief by 19:00 WIB |
| Git write conflicts | Serialize journal writes behind a lock; fail loudly, never last-write-wins |
| Analysis produced but not persisted | Abort pipeline if `idx-journal` unreachable |
| Prompt drift | Rubrics are versioned files; M2 audits compliance quarterly |
| Model version changes altering output | Pin model versions in routine config; note version in every report header |

### 13.5 Regulatory

Single-user personal research is unproblematic. **The moment output is shared with, sold to, or published for others, this becomes investment advice, which in Indonesia is a licensed activity supervised by OJK.** Do not distribute reports, do not let others subscribe, and do not build a UI that implies you can. If commercializing later, the compliant paths are (a) sell the data/tooling layer without recommendations, or (b) operate under a licensed entity. Get legal advice before either.

### 13.6 Known limitations you should accept

- LLM confidence is not calibrated out of the box. The 1–5 conviction scale plus the ledger is what makes it meaningful, and that takes ~12 months of data.
- The system has no view on market timing, and shouldn't.
- Analyst estimates and consensus data are effectively unavailable for IDX without a terminal. The system will be blind to "versus consensus" framing.
- There is no published evidence that multi-agent debate improves live returns over one well-prompted agent with good data. TradingAgents itself is framed as research, with performance varying by model, temperature, period, and data quality. You are adopting it for reasoning discipline, not for a proven return edge.

### 13.7 Future improvements

| Idea | Prerequisite | Value |
|---|---|---|
| Backtest the trigger set against 3 years of history | M2 + clean CA handling | Tune thresholds empirically instead of by intuition |
| Sector-specific rubrics (bank vs miner vs consumer) | M4 | Large — a bank and a coal miner should not share an earnings template |
| Bear agent on a different model family | M4 | Reduces correlated error |
| Position-level scenario tree (bull/base/bear FV with probabilities) | M4 | Better than a point fair value |
| Automated ex-date / cum-date calendar with action prompts | M1 | Prevents dividend and rights-issue surprises |
| WhatsApp delivery of the daily brief | M3 | Fits your existing MVP interface thinking |
| Sell the data/tooling layer as a product | M6 + legal review | The commercial path that avoids advice licensing |

---

## 14. Success metrics (KPIs)

Reviewed monthly. Grouped by what they actually tell you.

### 14.1 System health — is it running?

| KPI | Definition | Target | Alert |
|---|---|---|---|
| Pipeline success rate | `run_log` status OK ÷ total | ≥ 98% | < 95% |
| Data freshness | Max lag between close and OHLCV availability | < 2h | > 4h |
| Announcement coverage | Announcements ingested ÷ announcements on IDX site (sampled) | ≥ 95% | < 90% |
| Schema compliance | Reports passing CI validation | 100% | any failure |
| Prediction coverage | HELD positions with an open prediction | 100% | < 100% |

### 14.2 Signal quality — is it useful?

| KPI | Definition | Target | Why |
|---|---|---|---|
| **Quiet day rate** | Trading days with zero action items ÷ trading days | **> 80%** | The system's job is to stay silent |
| Trigger precision | Triggers leading to a thesis-status change ÷ total triggers | 15–35% | Below 15% = noisy thresholds; above 35% = missing triggers |
| False negative check | Material events found manually that the system missed | 0/quarter | Sample 10 announcements per quarter and check |
| Escalation rate | P1 runs escalating to P3 ÷ P1 runs | < 20% | High = thresholds too loose |
| Report read rate | Reports you actually open | > 90% | If you stop reading them, they're too long |

### 14.3 Decision quality — is it any good?

Only meaningful after ~30 graded predictions. Expect 12 months.

| KPI | Definition | Target |
|---|---|---|
| Hit rate by conviction | Correct calls ÷ total, split by conviction 1–5 | Monotonically increasing with conviction |
| **Calibration slope** | Regression of realized hit rate on stated conviction | Positive and significant |
| Brier score | Mean squared error of conviction-as-probability | Improving quarter over quarter |
| Alpha vs IHSG | Position return minus IHSG over holding period | > 0 on a 3-year window |
| Bear-case accuracy | R2-identified risks that actually materialized | Tracked, no target — this is diagnostic |
| Veto value | Return of D2-vetoed ideas vs. approved ideas | Vetoed should underperform |

**Calibration slope is the single most important number in this section.** A system where conviction-5 calls hit at the same rate as conviction-2 calls is producing noise with a confidence label. If after 12 months the slope is flat, the correct response is to stop trusting conviction scores, not to tune the prompts until the number looks better.

### 14.4 Behavioral — is it changing you correctly?

| KPI | Definition | Target |
|---|---|---|
| Annual turnover | Value traded ÷ average portfolio value | **< 40%** |
| Positions held > 12 months | Count ÷ total | > 50% |
| Overrides | Times you acted against a D3 rejection | Tracked; each requires a written reason in the event log |
| Time to decision | Trigger → your action | < 2 trading days |

### 14.5 Cost

| KPI | Target |
|---|---|
| Monthly token spend | Within budget set in `IPS.md` |
| Cost per graded prediction | Declining over time |
| Infra spend | < $50/month (Cloud Run scale-to-zero + small Postgres) |

---

## Appendix A — Example outputs

These define "done" for the report layer. Numbers are illustrative.

### A.1 Daily brief — quiet day (the common case)

```markdown
# 2026-08-04 · IDX Daily Brief
IHSG 7,842 (+0.4%) · USD/IDR 16,240 · Foreign net +Rp 412bn

## NO CHANGE (12)
BBCA · BBRI · BMRI · TLKM · ASII · ICBP · KLBF · UNVR · CBDK · PANI · MDKA · ANTM

No triggers fired. No risk limits breached. No LLM analysis run.
Next scheduled review: PANI quarterly (2026-08-14)
```

### A.2 Daily brief — action day

```markdown
# 2026-08-06 · IDX Daily Brief
IHSG 7,791 (−0.7%) · USD/IDR 16,310 (+0.4%) · Foreign net −Rp 1,204bn

## DECISIONS NEEDED (2)
| Ticker | Trigger | Rating | Action |
|---|---|---|---|
| CBDK | T_VOLUME, T_ANNOUNCE | BUY → HOLD | Review sizing before adding |
| BBRI | T_ZONE_IN (4,180) | BUY | Tranche 1 eligible — 2.0% |

## TRIGGERED, NO ACTION (2)
| Ticker | Trigger | Assessment |
|---|---|---|
| ANTM | T_RSI (71.4) | Thesis intact. Momentum extension, no fundamental change. |
| MDKA | T_MACRO (LME Ni −8.1%/5d) | Priced. Sensitivity already in base case. |

## RISK
⚠ Financials sector weight 31.2% (limit 30%). Source: BBCA 6.2 + BBRI 9.1 + BMRI 8.4 + CBDK 7.5.
→ BBRI tranche above is blocked by the sector cap. Resolve before adding.

## NO CHANGE (8)
BBCA · TLKM · ASII · ICBP · KLBF · UNVR · PANI · DSSA
```

### A.3 Delta report

```markdown
---
ticker: CBDK
type: delta
date: 2026-08-06
triggers: [T_VOLUME, T_ANNOUNCE]
rating: BUY → HOLD
conviction: 3 → 2
thesis_status: WEAKENED
stop: 4100 → 4400
fair_value: 6800 (unchanged)
data_asof: 2026-08-06
model: claude-opus-5
---

**What happened** — Volume 3.4× the 20d average on a −4.2% day. IDX disclosure at 16:41 announcing a related-party land acquisition, Rp 1.8tn, from an affiliate of the controlling shareholder.

**Does it touch the thesis** — Yes. The thesis rests on disciplined capital allocation and a clean float story. A related-party transaction at 1.8tn against Rp 4.2tn cash is material to both.

**What changed** — Conviction 3 → 2 pending independent appraisal disclosure. Stop raised to 4,400 (below the pre-announcement consolidation base rather than the older swing low, because the invalidator is now governance, not price structure).

**Action required** — Do not add. Hold existing 7.5%. Re-underwrite (P3) when the appraisal is published.

**Next checkpoint** — Appraisal disclosure, or 2026-08-20, whichever is first.

*Evidence: A4.md (disclosure), A2.md (volume/structure). No new facts introduced at this tier.*
```

### A.4 Initial analysis (excerpt)

```markdown
---
ticker: BBCA
type: initial
date: 2026-08-04
rating: BUY
conviction: 4
horizon: 12-24m
buy_zone: [8900, 9350]
stop: 8200
targets: [10800, 12000]
fair_value: 11200
fv_method: DDM
position_cap_pct: 8.0
adtv20_idr: 812000000000
flags: []
data_asof: 2026-08-04
---

## Call
Accumulate on weakness toward 9,000. The deposit franchise is structurally underpriced relative to its cost of funds advantage, and the market is discounting a NIM compression cycle more severe than the CASA mix supports.

## Why
- CASA ratio 82.1% vs. big-4 peer average 64.3% — the funding cost gap is the entire thesis [IDX_XBRL, 2026Q2]
- Cost of funds 1.14% vs peer 2.87%; a 100bp policy cut compresses peer NIM ~2.4× more than BBCA's [derived, A1.md]
- ROE 19.4% vs 5y average 17.1%, achieved with credit cost of 0.31% — not a leverage-driven number [IDX_XBRL]
- Trading at 4.1× P/B against a 10-year median of 4.6×, with higher ROE than the median period [A1.md]
- Foreign ownership 41.2%, down from 46.8% twelve months ago — the marginal seller is largely done [KSEI, A3.md]

## What would make me wrong
- NIM below 5.2% for two consecutive quarters
- CASA ratio below 78%
- Credit cost above 1.4% excluding restructured book

## Catalysts
| Date | Event | Direction | Priced? |
|---|---|---|---|
| 2026-08-20 | BI rate decision | Mixed — cut helps volume, hurts asset yield | Partly |
| 2026-10-22 | Q3 results | NIM trajectory is the number that matters | No |
| 2027-03 | FY dividend | Payout ratio guidance | No |

## Bear case (from R2.md)
Strongest counter: the CASA advantage is being eroded at the margin by digital-bank deposit pricing, and the 10y median P/B comparison is flattered by a period of structurally higher rates. R2 could not, however, produce evidence of actual CASA erosion in the last 8 quarters — the argument is prospective. This is why conviction is 4 rather than 5.

## Levels logic
- **Buy zone 8,900–9,350** — 4.0–4.2× P/B, the band where the stock has found support in three of the last four drawdowns
- **Stop 8,200** — below this, the P/B discount implies the market is pricing a credit event the fundamentals don't support; if it trades there without a NIM or credit-cost deterioration, my read of the market is wrong, not the market
- **Targets 10,800 / 12,000** — 10,800 is the 10y median multiple on current book; 12,000 requires NIM stability through the cut cycle

## Risk register
| Risk | Likelihood | FV impact |
|---|---|---|
| Deeper-than-expected rate cuts | Medium | −8% |
| Digital bank deposit competition | Medium | −12% |
| Regulatory cap on fee income | Low | −5% |
| Asset quality shock in SME book | Low | −20% |

## Data gaps
- Segment-level NIM not disclosed quarterly; SME vs corporate mix inferred from annual report
- No sell-side consensus available — "versus expectations" framing unavailable

## Decision trail
R3 conviction 4 → D1 levels → D2 PASS (weight 6.2% within 8% cap; sector 24.8% at time of decision) → D3 APPROVED, no resize.
```

### A.5 Weekly screener

```markdown
# Week 32, 2026 · IDX Screener
Universe: 847 tickers → 40 candidates (liquidity, mcap, flags, filing history) → 3 shortlisted → 1 qualified

## QUALIFIED (1)
| Ticker | Rating | Conv | Why now | Buy zone | Stop | Targets | Upside to FV | Risk |
|---|---|---|---|---|---|---|---|---|
| XXXX | BUY | 3 | Q2 filing showed inventory normalization after 4 quarters of build; first positive FCF since 2024 | 1,180–1,240 | 1,050 | 1,560 / 1,820 | +34% | MEDIUM |

## DID NOT QUALIFY (2 shortlisted)
- **YYYY** — screened well on value and momentum, but ADTV Rp 3.1bn caps a position at ~0.8% of book. Not worth the monitoring cost. *Liquidity gate.*
- **ZZZZ** — thesis is real but `why_now` is absent. Cheap for 6 quarters with no catalyst identified. Added to `watchlist.yml` as WATCHING, not bought.

## DETERIORATING (existing book)
- **CBDK** — thesis WEAKENED 2026-08-06 (related-party transaction). No add until re-underwritten.

## PORTFOLIO NOTE
Financials at 31.2% remains above the 30% cap. Any new financial-sector idea is blocked regardless of merit until this resolves.
```

### A.6 Monthly calibration

```markdown
# 2026-07 · Calibration Report
Graded this month: 4 · Cumulative graded: 31 · Open: 12

## Hit rate by conviction
| Conviction | n | Hits | Rate | Mean alpha vs IHSG |
|---|---|---|---|---|
| 5 | 3 | 3 | 100% | +14.2% |
| 4 | 11 | 8 | 73% | +6.1% |
| 3 | 12 | 6 | 50% | +0.4% |
| 2 | 5 | 2 | 40% | −2.8% |

Calibration slope: **+0.19** (positive, n still small)
Brier score: 0.211 (prior quarter 0.244 — improving)

## Lessons written to policy/lessons.md
1. Conviction-3 calls have produced no alpha across 12 observations. Either raise the bar for acting on conviction 3, or size them at half the current level. *Injected into D3 prompt from next run.*
2. Three of four misses shared a pattern: the bear case correctly identified the risk, and D3 approved anyway on momentum grounds. **D3 is systematically underweighting R2 when price action is favourable.** Prompt amended to require explicit engagement with R2's top risk.
3. All 3 conviction-5 calls were in names held over 18 months. Familiarity is doing real work — do not assume conviction 5 is achievable on new coverage.
```

---

## Appendix B — Definition of done

The system is complete when all of the following hold for one full month:

- [ ] A daily brief exists for every trading day, with no manual intervention
- [ ] Quiet day rate exceeds 80%
- [ ] Every HELD position has a thesis file with explicit, falsifiable invalidators
- [ ] Every rating change is accompanied by a logged prediction
- [ ] `git log positions/` reads as a coherent narrative of how your thinking changed
- [ ] `policy/lessons.md` contains at least one lesson derived from your own graded error
- [ ] You have overridden the system at least once and written down why
- [ ] The screener has returned "nothing qualified" at least once

That last pair matters as much as the automation. A system you never override isn't being used, and a screener that never declines isn't screening.
