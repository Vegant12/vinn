# Phase 4: Adjusted Series, Indicators & Grading Primitives - Research

**Researched:** 2026-08-17
**Domain:** Corporate-action price adjustment (TERP), TA-Lib technical indicators, golden-file
regression testing, IDX market microstructure constants, pure-function grading
**Confidence:** MEDIUM-HIGH (stack/library facts HIGH; TERP formula and tolerance values
MEDIUM — grounded in verified financial theory and researched real prices, but the exact
tolerance numbers are a planning decision, not a fact to look up)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Corporate-action replay gate (IND-05) — the central open risk of this phase**

Phase 3 delivered exactly **2** real, schema-validated pre-retention rights issues
(`ledger/manual_corporate_actions.jsonl`): BBRI RIGHTS 2021-09-08 (ratio 5523:1271, exact
reduction of the operator's true 1,000,000,000:230,128,553) and PANI RIGHTS 2022-08-09 (ratio
1:32). The live backfill's automated post-retention cross-check (functional as of 03-15) found
no third rights issue for any of the 7 tracked tickers. ROADMAP.md's Phase 4 criterion 1
literally requires "at least three real historical IDX rights issues." The operator does not
currently know of a third and does not want to add an 8th ticker just to manufacture one.

- **D-01:** No third rights issue is being sourced right now. Proceed with the 2 that exist.
- **D-02:** Follow the exact precedent set by Phase 1's GOV-04 gap (see
  `.planning/phases/01-governance-policy-thesis-foundation/01-VERIFICATION.md`, "Override
  accepted"). **Do not edit ROADMAP.md's "at least three" wording during this phase.** Build the
  replay test parameterized over a list of real rights-issue fixtures (currently 2 entries), run
  the same three assertions (adjusted turnover == raw turnover, ex-date return within tolerance,
  realized volatility within 2×) against both, and when Phase 4 reaches verification, formally
  accept the 2-of-3 gap as a documented override in `04-VERIFICATION.md` — same shape as GOV-04's
  override: honest discovery, named upgrade path (a third rights issue found later just drops
  into the parameterized fixture list, no redesign), operator sign-off recorded.
- **D-03:** Splits, reverse splits, and bonus shares (DATA-07's other three action types) do
  **not** need the full 3-assertion replay-gate treatment. They are arithmetically simple
  (a clean multiplicative ratio, no TERP calculation) — golden-file/unit tests against BBCA's
  real 2021-10-13 1:5 split and PTRO's real 2025 1:10 split (both already in the database with
  `source='YFINANCE'`) are sufficient. Only the rights-issue case (the genuinely hard TERP-based
  adjustment) gets the heavier replay-gate treatment.

**LEDGER-03 — prediction grader "hit" definition**

- **D-04:** For BUY/STRONG_BUY and SELL/STRONG_SELL ratings, `hit` is **alpha-relative**, not
  raw-return-relative: `hit = (alpha > 0)` for BUY/STRONG_BUY, `hit = (alpha < 0)` for
  SELL/STRONG_SELL, where `alpha = raw_return - bench_return` (IHSG over the same window).
  STRONG_BUY and BUY use the identical sign rule — no extra magnitude bar.
- **D-05:** HOLD ratings are **never graded** — `hit` stays `None`/`null` for any matured HOLD
  prediction. `raw_return`/`bench_return`/`alpha` are still computed and stored for a HOLD
  (reference value only) — only `hit` is excluded. `reports/scorecard.md` (Phase 6) must exclude
  `hit IS NULL` rows from any hit-rate aggregate rather than treating null as false.

**Indicators storage shape**

- **D-06:** The `indicators` table uses **typed columns**, one per indicator field
  (`sma20`, `sma50`, `rsi14`, `adtv20_idr`, etc.) — not a single JSONB `payload` column.
  `engine_ver TEXT NOT NULL` stays a top-level column regardless of storage shape (IND-03).
- **D-07:** `adtv20_idr` provenance is recorded as a **fixed, source-tagged constant** — since
  Phase 3 settled IDX's reported `value` field as the only turnover source (never
  `close × volume`), there is exactly one computation path (median of the last 20 trading days'
  IDX-reported turnover), documented in the schema comment plus a fixed `source` value (e.g.
  `'MEDIAN_OF_IDX_REPORTED_VALUE'`) rather than a per-row provenance column.

**IND-03/04 — engine_ver enforcement mechanism**

- **D-08:** Use **syrupy** (not `pytest-golden`) for golden-file snapshot testing. Snapshot the
  full indicator payload for a fixed ticker/date range; any value diff without an accompanying
  `engine_ver` bump fails the snapshot comparison, forcing the two to change together in the same
  commit. `syrupy` needs to be added as a dev dependency in `pyproject.toml`.

### Claude's Discretion

- Exact TERP (theoretical ex-rights price) adjustment formula mechanics, the multiplicative
  cumulative-factor convention across compounding actions, and the specific ex-date-return
  tolerance value for the replay gate are architecture/compute details governed by "LLMs never
  compute numbers that code could compute" (CLAUDE.md) — research/planning decisions, not user
  decisions.
- IDX lot-size (100 shares/lot) and tick-size band conventions for IND-07's utilities are a
  research question (current IDX rules), not a user preference.
- Exact indicator column types/precision (`NUMERIC(18,4)` etc.) follow the same conventions
  already established in `infra/schema.sql` for `ohlcv`/`flow`.

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope. No todos were pending to fold in or defer.

</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DATA-06 | Adjustment factors are computed and stored by this system, never copied from a source | TERP formula (Architecture Patterns §1), cumulative multiplicative convention, `ohlcv.adj_factor` write pattern |
| DATA-07 | Adjusted series are correct across rights issues, splits, reverse splits, and bonus shares | Per-action-type factor formulas (Architecture Patterns §1), BBCA/PTRO split fixtures identified |
| IND-01 | Trend, momentum, volatility, volume, and structure indicators are computed daily per ticker | TA-Lib function catalogue and signatures (Standard Stack, Code Examples) |
| IND-02 | Twenty-day average daily traded value is computed as a median and marked with its provenance | `adtv20_idr` pattern (Code Examples §3), D-07 provenance constant |
| IND-03 | Indicator output is versioned, and a formula change without a version bump fails CI | syrupy `engine_ver` enforcement pattern (Code Examples §4) |
| IND-04 | Golden-file tests cover every indicator | syrupy setup mechanics (Standard Stack, Code Examples §4) |
| IND-05 | Corporate-action replay test — adjusted turnover == raw turnover, ex-date return within tolerance, realized vol within 2×, across ≥3 real rights issues (2-of-3 override per D-01/D-02) | Tolerance recommendation (Common Pitfalls, Code Examples §2), concrete BBRI/PANI TERP calc |
| IND-06 | Rolling windows count trading days from the calendar oracle, never weekdays | `engine/etl/calendar.py` reuse pattern (Architecture Patterns §3), reindexing pitfall |
| IND-07 | Lot and tick-size utilities exist with golden tests | IDX lot-size/tick-size table (Architecture Patterns §4), verified 2026 bands |
| LEDGER-03 | Mechanical grading computes raw return, benchmark return, alpha versus IHSG, and hit as a pure function | Grader pure-function pattern (Code Examples §5), D-04/D-05 hit logic |

</phase_requirements>

## Summary

Phase 4 has one genuinely hard problem (TERP-based rights-issue price adjustment) and several
mechanically simple ones (splits/bonus ratio adjustment, TA-Lib indicator wiring, syrupy golden
tests, lot/tick-size lookup tables, a pure-function grader). The hard problem has a real gap that
must be surfaced to the planner: **the textbook TERP formula requires the rights subscription
price, and that field does not exist anywhere in this system's schema today** — not in
`engine/schema/corporate_action.py`, not in `infra/schema.sql`'s `corporate_actions` table, not
in `ledger/manual_corporate_actions.jsonl`'s two existing rows. Both real subscription prices
(BBRI Rp3,400; PANI Rp500) are publicly documented and were located during this research, so the
gap is fillable, but it is a schema-and-ledger change, not just an engine-internals task, and it
should be an explicit Wave 0 item in the plan rather than discovered mid-implementation.

Everything else in this phase is well-trodden: TA-Lib 0.7.1 ships prebuilt wheels and covers every
field in the blueprint's indicator table except the two "structure" fields (`pivot_high/low`
fractal detection, `52w_high/low`) which need ~20 lines of custom pandas logic each (TA-Lib's
`MAX`/`MIN` cover the 52-week extremes; there is no TA-Lib fractal function). syrupy 5.5.3 is
current and its default behavior already does most of what IND-03/04 need — the `engine_ver`
enforcement is not a syrupy feature but a thin wrapper test pattern (shown below). IDX's lot size
(100 shares/lot) and tick-size bands (5 tiers, Rp1 through Rp25) are stable since 2014 with no
2024–2026 change found; they must not be confused with the differently-tiered (3-band) ARA/ARB
auto-rejection percentage table already encoded in `policy/auto_rejection_regimes.yml` — these
are two separate IDX rule systems that happen to both be "price bands."

**Primary recommendation:** Add a `subscription_price` field to the `CorporateAction` schema and
`corporate_actions` table (RIGHTS-only, mirroring how `cash_amount` is DIVIDEND-only today),
backfill it for the two existing manual ledger rows using the researched values, then implement
TERP as a pure function of `(p_cum, ratio_old, ratio_new, subscription_price)` that produces a
single per-event multiplicative factor; compound factors across events with a right-to-left
cumulative product exactly as CRSP does, and never touch `value` (turnover) during adjustment —
turnover invariance across the adjustment is precisely IND-05 assertion 1.

## Architectural Responsibility Map

CLAUDE.md's architecture is four planes (data / compute / judgment / state), not web tiers — this
map uses that vocabulary since it is what this project actually has.

| Capability | Primary Plane | Secondary Plane | Rationale |
|------------|-------------|----------------|-----------|
| Adjustment factor computation (DATA-06/07) | Compute | Data (writes `ohlcv.adj_factor`) | Pure arithmetic over stored facts; "LLMs never compute numbers code could compute" — this is code, not judgment |
| Indicator computation (IND-01/02) | Compute | Data (writes `indicators` table) | TA-Lib + custom structure functions over the adjusted series; deterministic, versioned |
| Golden-file/version enforcement (IND-03/04) | Compute (test layer) | — | CI-only; no runtime plane crossing |
| Trading-day rolling windows (IND-06) | Compute | Data (reads `trading_days` view via `calendar.py`) | Read-only dependency on Phase 3's oracle; no new write surface |
| Lot/tick-size utilities (IND-07) | Compute | — | Pure lookup-table functions, no state |
| Prediction grader (LEDGER-03) | Compute | — | Explicitly required to be DB-free — a pure function over `PredictionRow` + price data passed in by the caller |

No judgment-plane (LLM) involvement anywhere in this phase — this is the deterministic engine
(blueprint §7), consistent with the phase boundary in 04-CONTEXT.md ("No LLM, no MCP server").

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `TA-Lib` | 0.7.1 (verified via PyPI JSON API, 2026-08-17) `[VERIFIED: pypi.org/pypi/ta-lib/json]` | RSI, MACD, ATR, Bollinger, Stoch, ROC, OBV, SMA/EMA | Already locked in CLAUDE.md §1; prebuilt wheels cp39–cp314, no C toolchain |
| `syrupy` | 5.5.3 (verified via PyPI JSON API, 2026-08-17) `[VERIFIED: pypi.org/pypi/syrupy/json]` | Golden-file snapshot testing (D-08) | Idiomatic `assert x == snapshot`, fails loudly on a missing snapshot rather than silently creating one |
| `pandas-ta-classic` | 0.6.52 (verified via PyPI JSON API) `[VERIFIED: pypi.org/pypi/pandas-ta-classic/json]` | Fallback indicator source if a TA-Lib wheel is unavailable, or for indicators TA-Lib lacks | Already in CLAUDE.md; not needed unless TA-Lib install fails on the target host |
| `pydantic` | 2.13.4 (already pinned in `pyproject.toml`) | `PredictionRow` grading output, any new `CorporateAction` fields, indicator-row validation | Existing project convention (`extra="forbid"`, `model_validator(mode="after")`) |
| `psycopg` | 3.3.4 (already pinned) | Reading `ohlcv`/`corporate_actions`/`index_daily`, writing `indicators` | Reuse `engine/etl/db.py`'s `connect`/`upsert_many`/`_validate_identifier` pattern verbatim |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `numpy` | pulled in transitively by `pandas`/`TA-Lib` | TA-Lib functions take `float64` numpy arrays, not pandas Series directly | Always cast `series.to_numpy(dtype="float64")` before calling `talib.*` functions |
| `Decimal` | stdlib | Lot/tick-size rounding, `adj_factor` arithmetic if exactness matters more than TA-Lib's float64 path | `infra/schema.sql` stores prices as `NUMERIC` — mirror that precision when rounding to a tick |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| TA-Lib | `pandas-ta-classic` | Pure Python, no wheel-availability risk, but slower and less battle-tested; only reach for this if TA-Lib fails to install on the actual deployment host (untested in this repo as of 2026-08-17) |
| syrupy | `pytest-golden` | Both named in CLAUDE.md; syrupy is more actively maintained (last release 2026-07-11) and D-08 already locked it |
| Custom TERP-only ratio (ignore subscription price) | Full TERP with subscription price | A ratio-only adjustment (treating RIGHTS like BONUS) is strictly wrong for a rights issue below market price — see Common Pitfalls #1. Not recommended, documented only because it is the fallback if the schema change is rejected |

**Installation:**
```bash
uv add --dev syrupy
uv add ta-lib
# fallback only if ta-lib wheel install fails on the target host:
uv add pandas-ta-classic
```

**Version verification:** Confirmed live against PyPI's JSON API on 2026-08-17 (see Sources).
CLAUDE.md's stated versions (`ta-lib` 0.7.1, `pandas-ta-classic` 0.6.52) still match current
PyPI `latest`; `syrupy` has moved from whatever version CLAUDE.md's authors last checked to
**5.5.3** — CLAUDE.md did not pin a syrupy version number, so this is not a conflict, just a
confirmation that 5.5.3 is what `uv add --dev syrupy` will install today.

## Architecture Patterns

### System Architecture Diagram

```
Phase 3 tables (Postgres)          ledger/manual_corporate_actions.jsonl
  ohlcv (raw close/volume/value)     (RIGHTS: BBRI, PANI + any splits already
  corporate_actions                   captured with source=YFINANCE)
  index_daily (IHSG, trading_days)
        |                                      |
        v                                      v
 +---------------------------------------------------------+
 | engine/compute/adjust.py  (NEW, this phase)              |
 |  1. Load all corporate actions for a ticker, sorted      |
 |     by ex_date ascending                                 |
 |  2. For each action: compute a per-event factor          |
 |     - SPLIT/REVERSE_SPLIT/BONUS: ratio_old/ratio_new     |
 |     - RIGHTS: TERP(p_cum, ratio_old, ratio_new,          |
 |       subscription_price) / p_cum                        |
 |  3. Cumulative factor at date t = product of every        |
 |     event factor with ex_date > t (right-to-left)         |
 |  4. Write ohlcv.adj_factor per (ticker, ts)                |
 +---------------------------------------------------------+
        |
        v  adjusted series = raw_price * adj_factor (computed at read time,
        |  OR materialized -- planner decides; adj_factor is always stored)
        v
 +---------------------------------------------------------+
 | engine/compute/indicators.py  (NEW, this phase)          |
 |  - trend: SMA/EMA/MACD via TA-Lib on adjusted close        |
 |  - momentum: RSI/STOCH/ROC via TA-Lib on adjusted close     |
 |  - volatility: ATR/BBANDS/realized_vol60 (ATR needs raw     |
 |    high/low/close, adjusted consistently)                   |
 |  - volume: vol_ma20/vol_ratio/OBV on adjusted volume;        |
 |    adtv20_idr on RAW `value` (never adjusted -- turnover     |
 |    invariance, see IND-05 assertion 1)                        |
 |  - structure: pivot_high/low (custom), dist_to_sma200_pct,     |
 |    52w_high/low (TA-Lib MAX/MIN over calendar-oracle window)    |
 |  - every row stamped with engine_ver                             |
 +---------------------------------------------------------+
        |
        v
   indicators table (typed columns, D-06)  --------> Phase 5 trigger engine
        |                                             (reads via plain SQL)
        v
 +---------------------------------------------------------+
 | engine/tests/test_ca_replay.py  (NEW, this phase --      |
 |   the IND-05 gate)                                        |
 |  parameterized over [BBRI-2021, PANI-2022] fixtures:        |
 |   assert adjusted_turnover == raw_turnover                   |
 |   assert abs(adjusted_ex_date_return) <= tolerance             |
 |   assert realized_vol60_spanning_event <= 2 * realized_vol60_baseline |
 +---------------------------------------------------------+

 +---------------------------------------------------------+
 | engine/compute/grader.py  (NEW, this phase --  LEDGER-03) |
 |  pure function: grade(prediction: PredictionRow,           |
 |    outcome_px: float, bench_start: float, bench_end: float) |
 |    -> GradedResult                                            |
 |  NO database call inside -- caller fetches outcome_px and      |
 |  IHSG closes and passes them in                                 |
 +---------------------------------------------------------+
```

### Recommended Project Structure

```
engine/
├── compute/                  # NEW package this phase
│   ├── __init__.py
│   ├── adjust.py             # DATA-06/07: factor computation + compounding
│   ├── indicators.py         # IND-01/02: TA-Lib wiring + custom structure fns
│   ├── lot_tick.py           # IND-07: lot-size / tick-size utilities
│   └── grader.py             # LEDGER-03: pure-function prediction grader
├── etl/                      # existing Phase 3 package -- unchanged
├── schema/
│   ├── corporate_action.py   # MODIFY: add subscription_price (RIGHTS-only)
│   └── indicator.py          # NEW: typed Pydantic row for one indicators row
└── tests/
    ├── test_adjust.py
    ├── test_ca_replay.py     # the IND-05 gate, parameterized
    ├── test_indicators.py    # syrupy snapshots, one per indicator group
    ├── test_lot_tick.py
    ├── test_grader.py
    └── __snapshots__/        # syrupy-managed, git-committed
```

### Pattern 1: TERP-based rights-issue adjustment factor

**What:** The theoretical ex-rights price blends the cum-rights market price with the
subscription price, weighted by the dilution ratio. This is standard finance theory, cross-
verified against two independent sources (financestrategists.com's textbook formula and a
description of CRSP's actual rights-adjustment methodology).

**When to use:** Every `action_type == "RIGHTS"` corporate action.

**Formula** `[VERIFIED: financestrategists.com; CRSP methodology description via robsonglasscock.wordpress.com]`:

```
TERP = (P_cum × N + PR × M) / (N + M)

  P_cum = last cum-date closing price (read from ohlcv, the row immediately
          before ex_date -- use engine/etl/calendar.py's previous_trading_day
          against ex_date, then look up that ts in ohlcv)
  N     = ratio_old_shares
  M     = ratio_new_shares
  PR    = subscription_price (NEW FIELD -- see "Don't Hand-Roll" / Pitfall #1)

adj_factor_event = TERP / P_cum   # < 1 whenever PR < P_cum, i.e. every real
                                   # rights issue (a subscription price above
                                   # market price would have no takers)
```

**Worked example (BBRI 2021-09-08), using researched real inputs** `[CITED: cnbcindonesia.com 2021-09-07 cum-date close; snips.stockbit.com subscription price]`:
```
P_cum = 3910          (BBRI close 2021-09-07, the cum-date)
PR    = 3400           (official subscription price)
N:M   = 5523:1271       (this project's reduced ratio, ledger/manual_corporate_actions.jsonl)

TERP = (3910 × 5523 + 3400 × 1271) / (5523 + 1271)
     = (21,594,930 + 4,321,400) / 6,794
     ≈ 3,814.3

adj_factor_event ≈ 3814.3 / 3910 ≈ 0.9755   (historical prices scaled down ~2.45%)
```
This is a small, plausible adjustment — BBRI's subscription price (3400) was close to its market
price (3910), so dilution was mild. **Do not treat this number as exact** — it is reconstructed
from news-reported prices, not the project's own ingested `ohlcv` row; the actual implementation
must read `P_cum` from the database, not from this document.

**Worked example (PANI 2022-08-09), using researched real inputs** `[CITED: market.bisnis.com pre-cum-date pricing; snips.stockbit.com subscription price]` — **illustrates why this gate exists**:
```
P_cum ≈ 12,550        (approximate, from news reporting near the cum date --
                        NOT the exact official cum-date close; verify against
                        the project's own ohlcv table)
PR    = 500
N:M   = 1:32            (extreme dilution -- 32 new shares issued per 1 old share)

TERP ≈ (12,550 × 1 + 500 × 32) / (1 + 32)
     = (12,550 + 16,000) / 33
     ≈ 865

adj_factor_event ≈ 865 / 12,550 ≈ 0.069   (historical prices scaled down ~93%)
```
An unadjusted or incorrectly-adjusted PANI series would show what looks like a ~93% one-day
crash on the ex-date — exactly the "false always-escalating trigger" scenario CLAUDE.md and
04-CONTEXT.md warn about. This second example is the one that actually stress-tests the replay
gate; the BBRI case alone (a ~2.5% adjustment) would pass almost any tolerance and would not have
caught a broken TERP implementation.

### Pattern 2: Simple ratio adjustment (splits, reverse splits, bonus shares)

**What:** No subscription price involved — every existing share simply becomes `new/old` shares
(split) or gains a free proportional allotment (bonus). Per D-03 this does NOT need TERP.

```
adj_factor_event = ratio_old_shares / ratio_new_shares

# SPLIT (BBCA 2021-10-13, 1:5): old=1, new=5 -> factor = 1/5 = 0.2
#   historical prices scaled down to 20% (5x more shares at 1/5 the price)
# REVERSE_SPLIT (e.g. 10:1): old=10, new=1 -> factor = 10/1 = 10
#   historical prices scaled UP (fewer, more valuable shares)
# BONUS (e.g. 4:1 bonus -- 1 new free share per 4 held): old=4, new=1
#   total shares after = old+new; factor = old/(old+new) = 4/5 = 0.8
```
`[ASSUMED: BONUS ratio semantics]` — the `corporate_actions` schema stores BONUS with the same
`ratio_old_shares`/`ratio_new_shares` pair as SPLIT, but the *meaning* of "new" differs (a split's
"new" replaces the "old" 1:1 in kind; a bonus's "new" is additive on top of the same holding). This
research assumes bonus-share ratios in this project's data source are recorded as
"X old shares entitle the holder to Y additional bonus shares" (additive), which is the standard
convention, but this was not independently re-verified against a real IDX bonus-share filing in
this session — flag for planner/operator confirmation if a real bonus-share fixture surfaces.

### Pattern 3: Cumulative multiplicative factor across compounding events

**What:** When a ticker has multiple corporate actions over its history, the adjustment factor at
any historical date `t` is the *product* of every event's factor for every action with
`ex_date > t`. The most recent unadjusted regime (today, after the last action) always has
`adj_factor = 1.0` (no NULL default per the existing schema comment — but the *most recent* period
is implicitly 1.0 by construction of this algorithm, not by a stored default).

```
[VERIFIED: robsonglasscock.wordpress.com describing CRSP's CFACPR methodology —
 "an adjustment base date is chosen as the anchor date... all data on this date
 are unadjusted, while other data are converted based on the split events between
 the base date and the time of that data"]

cumulative_factor(t) = product(event.factor for event in actions if event.ex_date > t)
```

**Example:** ticker has a SPLIT (factor 0.2) on 2021-10-13 and a RIGHTS issue (factor 0.9755) on
2021-09-08 (earlier date, so it also predates 2021-10-13):
- For `t` before 2021-09-08: `cumulative_factor(t) = 0.2 × 0.9755 ≈ 0.1951` (both events apply)
- For `t` between 2021-09-08 and 2021-10-13: `cumulative_factor(t) = 0.2` (only the split applies)
- For `t` on/after 2021-10-13: `cumulative_factor(t) = 1.0` (no future events)

Implement this as a right-to-left cumulative product over actions sorted by `ex_date` ascending —
iterate dates newest-to-oldest, multiplying in each action's factor once its `ex_date` is crossed.

### Pattern 4: IDX lot-size and tick-size utilities (IND-07)

**Lot size** `[VERIFIED: multiple Indonesian financial-education sources agreeing; unchanged
since 2014-01-06, no 2024–2026 revision found]`: **100 shares per lot**, uniform across all IDX
board tiers (Main, Development, Watchlist, Acceleration, Ekonomi Baru).

**Tick size (fraksi harga)** `[VERIFIED: kafsekuritas.co.id table, cross-checked against a second
independent source with matching band boundaries]` — 5 tiers based on the *previous* closing
price:

| Previous price | Tick size | Max single-tick move |
|---|---|---|
| < Rp200 | Rp1 | Rp10 |
| Rp200 – Rp500 | Rp2 | Rp20 |
| Rp500 – Rp2,000 | Rp5 | Rp50 |
| Rp2,000 – Rp5,000 | Rp10 | Rp100 |
| ≥ Rp5,000 | Rp25 | Rp250 |

**Do not conflate this with ARA/ARB auto-rejection bands** — `policy/auto_rejection_regimes.yml`
already encodes a *differently-tiered* (3-band: Rp50–200, Rp201–5000, Rp5001+) percentage table
for DATA-11's auto-rejection detection. Tick size and auto-rejection percentage are two separate
IDX rule systems that both happen to be "price bands," administered and changed independently —
IND-07's utilities are tick-size only; do not extend `lot_tick.py` to also own ARA/ARB logic
(that already lives in `engine/etl/auto_rejection.py`).

```python
# engine/compute/lot_tick.py -- illustrative shape, not the full implementation
from decimal import Decimal

LOT_SIZE = 100  # shares per lot, IDX-wide since 2014-01-06

TICK_BANDS = [  # (upper_bound_exclusive, tick)
    (Decimal("200"), Decimal("1")),
    (Decimal("500"), Decimal("2")),
    (Decimal("2000"), Decimal("5")),
    (Decimal("5000"), Decimal("10")),
    (None, Decimal("25")),  # None = no upper bound
]

def tick_for_price(prev_close: Decimal) -> Decimal:
    for upper, tick in TICK_BANDS:
        if upper is None or prev_close < upper:
            return tick
    raise AssertionError("unreachable")  # last band has upper=None

def round_to_tick(price: Decimal, prev_close: Decimal) -> Decimal:
    tick = tick_for_price(prev_close)
    return (price / tick).quantize(Decimal("1")) * tick

def shares_to_lots(shares: int) -> int:
    if shares % LOT_SIZE != 0:
        raise ValueError(f"{shares} is not a whole number of lots (lot size {LOT_SIZE})")
    return shares // LOT_SIZE
```

### Anti-Patterns to Avoid

- **Resampling `ohlcv` to a continuous daily calendar index before computing rolling windows.**
  `ohlcv` rows naturally exist only for trading days (Phase 3 never wrote a row for a non-trading
  date). A naive `.asfreq("D")` or `.resample("D").ffill()` before `.rolling(20)` reintroduces
  weekends and the Lebaran closure as phantom rows, silently turning a 20-*trading*-day window
  into something wider in calendar time — precisely the IND-06 failure mode. Keep the natural
  trading-day-only row order; if you need `previous_trading_day`/`trading_days_between`, call
  `engine/etl/calendar.py` directly rather than re-deriving from a resampled frame.
- **Applying `adj_factor` to the `value` (turnover) column.** IDX-reported `value` is already
  IDR cash turnover, not a per-share quantity — it is invariant under a price/share-count
  adjustment by construction (price_adj × volume_adj ≈ price_raw × volume_raw). Adjusting it
  would make IND-05 assertion 1 fail by design instead of by bug.
  See Pattern 1's architecture diagram note under `adtv20_idr`.
- **Computing TERP without a subscription price.** See Common Pitfalls #1.
- **Calling `talib.set_unstable_period()` anywhere in indicator code.** Doing so changes several
  functions' (RSI, ATR, EMA, ADX-family) internal warm-up behavior and therefore their numeric
  output, without changing `engine_ver` — this would silently violate IND-03's "no formula change
  without a version bump" invariant. If unstable-period tuning is ever wanted, it must ship in
  the same commit as an `engine_ver` bump and a snapshot update.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| RSI/MACD/ATR/Bollinger/Stochastic/ROC/OBV/SMA/EMA | A hand-rolled pandas/numpy indicator formula | `talib.<FUNC>` | TA-Lib's C implementation has 25+ years of production use and matches the industry-canonical formulas exactly (including tie-breaking and warm-up conventions); a hand-rolled version is a second, unverified implementation of well-known math |
| Golden-file diffing / snapshot management | A custom JSON-diff-and-store test helper | `syrupy` | Already locked by D-08; reinventing this is exactly the kind of "don't hand-roll" CLAUDE.md's tech-stack table exists to prevent |
| 52-week high/low | A manual `max()`/`min()` loop over a slice | `talib.MAX(close, timeperiod=N)` / `talib.MIN(...)` where N = the trading-day count for 52 weeks from the calendar oracle (NOT a hardcoded 252) | TA-Lib's rolling max/min is vectorized and NaN-safe up to the lookback boundary; the only project-specific work is sourcing N correctly from `calendar.py` rather than assuming 252 weekdays |
| Trading-day counting for rolling windows | A weekday-based `business_day_count` helper | `engine/etl/calendar.py`'s `trading_days_between`/`count_trading_days` | Already built in Phase 3 specifically to solve IND-06's exact problem; the calendar oracle is authoritative (`trading_days` view backed by ingested IHSG rows), a weekday approximation is provably wrong around Lebaran |

**Key insight:** Every "don't hand-roll" item above already has a proven, in-repo or well-known
library solution — this phase's actual engineering risk is not "which library" but "did we wire
the adjusted series into the indicator computation correctly, and did we get TERP right."

## Common Pitfalls

### Pitfall 1: TERP formula requires a field that does not exist in the schema

**What goes wrong:** `engine/schema/corporate_action.py`'s `CorporateAction` model has
`ratio_old_shares`, `ratio_new_shares`, and `cash_amount` (DIVIDEND-only) — there is no
`subscription_price` field. `infra/schema.sql`'s `corporate_actions` table mirrors this. The two
existing manual ledger rows (`ledger/manual_corporate_actions.jsonl`) also lack it. Without it,
TERP cannot be computed as specified in finance theory — only a ratio-only ("as if it were a
bonus share") approximation is possible, which is systematically wrong for any rights issue where
the subscription price differs from the cum-date market price (i.e., every real one).

**Why it happens:** Phase 3 scoped `CorporateAction` around what DATA-05 needed (a structured
ratio pair) and around DIVIDEND's cash amount; nobody needed the rights subscription price until
Phase 4's TERP calculation.

**How to avoid:** Add `subscription_price: Annotated[Decimal, Field(gt=0)] | None = None` to
`CorporateAction`, constrained (via `model_validator`) to be non-null only when
`action_type == "RIGHTS"`, mirroring the existing DIVIDEND/`cash_amount` coherence check. Add the
matching column to `infra/schema.sql`. Update the two `ledger/manual_corporate_actions.jsonl` rows
with the researched values (BBRI: 3400; PANI: 500 — both `[CITED]` below, re-verify against the
official prospectus/IDX announcement before treating as final, since this research used secondary
news sources, not the primary filing). This is schema surgery on Phase-3-owned files; treat it as
an explicit Wave 0 task, not something silently patched mid-indicator-work.

**Warning signs:** If a plan writes TERP as `(N × P_cum) / (N + M)` or otherwise omits a
subscription-price term entirely, that is the ratio-only fallback, not TERP — flag it.

### Pitfall 2: TA-Lib propagates NaN forward through an entire series

**What goes wrong:** Unlike pandas' `.rolling().mean()`, which skips/handles NaN per-window,
`talib.SMA` (and most TA-Lib functions) treat a single NaN in the input as poisoning every output
value from that point forward in some cases, or produce unexpected results — the exact behavior
differs by function and is a documented surprise `[VERIFIED: TA-Lib-python README, "TA-Lib SMA
NaN Handling" example]`. IDX data has legitimate gaps (suspensions — `ticker_flags.suspended`) that
will produce a stretch of missing `ohlcv` rows, not NaN rows (since `ohlcv`'s PK is
`(ticker, ts)` and a suspended day has no row at all) — the practical exposure is smaller than it
sounds, but any future code path that reindexes to a continuous date range (Anti-Pattern above)
would reintroduce this risk.

**Why it happens:** TA-Lib is a thin wrapper over a C library designed for gap-free market-data
feeds; it does not implement pandas' NaN-aware rolling semantics.

**How to avoid:** Feed TA-Lib only genuinely gap-free numpy arrays built from `ohlcv` rows that
already exist (never resampled/reindexed — see Anti-Patterns). Assert `not np.isnan(series).any()`
on the input array before calling into `talib.*` as a defensive check in `indicators.py`.

**Warning signs:** An indicator value comes back all-NaN for a ticker/date range that should have
data; check for an upstream reindex or an actual `ohlcv` gap first.

### Pitfall 3: `talib.abstract` functions expect a specific input dict shape, not raw arrays

**What goes wrong:** The Function API (`talib.RSI(close, timeperiod=14)`) takes plain numpy
arrays; the Abstract API (`from talib.abstract import *; SMA(inputs, timeperiod=25)`) expects a
dict with keys like `open`/`high`/`low`/`close`/`volume`. Mixing the two calling conventions is a
common source of `KeyError` or silently-wrong default field selection (BBANDS defaults to `close`
if called via the dict form without an explicit price key).

**How to avoid:** Standardize on the plain Function API (`talib.RSI(close_array, ...)`) throughout
`indicators.py` — it is simpler, the existing project has no precedent for the Abstract API, and
explicit arrays make it obvious which price series (raw vs. adjusted) feeds each indicator.

### Pitfall 4: "Realized volatility within 2×" needs a defined baseline, not just a number

**What goes wrong:** ROADMAP.md's exact text is "realized volatility stays within 2×" without
specifying 2× of *what*. Interpreting it as "2× the ticker's own volatility measured over a window
that does NOT span the corporate action" is the only reading that both (a) is computable purely
from stored data and (b) actually catches a broken adjustment: a broken/missing rights-issue
adjustment produces a single-day return of tens of percent (see PANI's ~93% worked example above),
which will inflate a 60-day realized-vol calculation by far more than 2× versus a clean adjacent
window — a wide enough margin that legitimate event-driven volatility upticks (real, not
mechanical) should still pass.

**How to avoid:** Define `realized_vol60_baseline` as the same-length rolling-stdev-of-returns
window computed over the 60 trading days *immediately preceding* the window that contains the
event (or immediately following full settlement, whichever is available in the fixture's date
range), and compare it against `realized_vol60_event_window` computed with the (correctly)
adjusted series spanning the ex-date. This needs to be written down explicitly in the plan/test —
do not leave "2× of what" implicit.

## Code Examples

### 1. Cumulative adjustment factor (compounding multiple events)

```python
# engine/compute/adjust.py -- illustrative shape
from __future__ import annotations
import datetime as dt
from decimal import Decimal

def cumulative_factor(
    as_of: dt.date, events: list[tuple[dt.date, Decimal]]
) -> Decimal:
    """events: [(ex_date, per_event_factor), ...] for one ticker, any order.
    Returns the product of every event's factor whose ex_date is strictly
    after `as_of` -- i.e. how much a raw price observed ON `as_of` must be
    multiplied by to be comparable to today's (fully adjusted, factor=1.0)
    regime."""
    factor = Decimal("1")
    for ex_date, event_factor in events:
        if ex_date > as_of:
            factor *= event_factor
    return factor
```

### 2. IND-05 replay gate assertion shape (parameterized, D-01/D-02)

```python
# engine/tests/test_ca_replay.py -- illustrative shape
import pytest

RIGHTS_FIXTURES = [
    # (ticker, ex_date, tolerance) -- 2 entries per D-01; a 3rd drops in here later
    ("BBRI", "2021-09-08", 0.10),
    ("PANI", "2022-08-09", 0.10),
]

@pytest.mark.integration
@pytest.mark.parametrize("ticker,ex_date,tolerance", RIGHTS_FIXTURES)
def test_ca_replay_rights_issue(pg_conn, ticker, ex_date, tolerance):
    # assertion 1: turnover invariance
    assert adjusted_turnover(pg_conn, ticker) == raw_turnover(pg_conn, ticker)
    # assertion 2: ex-date return stays within tolerance on the ADJUSTED series
    ex_date_return = adjusted_return_across(pg_conn, ticker, ex_date)
    assert abs(ex_date_return) <= tolerance, (
        f"{ticker} adjusted ex-date return {ex_date_return:.2%} exceeds "
        f"tolerance {tolerance:.0%} -- likely a broken/missing adjustment"
    )
    # assertion 3: realized vol doesn't blow up vs. a non-event baseline
    vol_event = realized_vol60(pg_conn, ticker, window="spanning_event", ex_date=ex_date)
    vol_baseline = realized_vol60(pg_conn, ticker, window="baseline", ex_date=ex_date)
    assert vol_event <= 2 * vol_baseline
```
`tolerance=0.10` (±10%) is `[ASSUMED]` — see Assumptions Log #1. It is generous enough to absorb
genuine same-day market noise (IDX's own ARA/ARB bands allow up to 25–35% intraday, though
same-day moves that large are rare for the liquid names in this watchlist) while still catching a
completely broken adjustment, whose error is an order of magnitude larger (BBRI ~2.5%, PANI ~93%
if the TERP factor were simply omitted).

### 3. `adtv20_idr` — median of raw (never adjusted) turnover, with fixed provenance (D-07)

```python
# engine/compute/indicators.py -- illustrative shape
import statistics

ADTV_SOURCE = "MEDIAN_OF_IDX_REPORTED_VALUE"  # D-07: fixed, source-tagged constant

def adtv20_idr(last_20_trading_days_value: list[int]) -> int:
    """Median of IDX-reported `value` (raw IDR turnover) over the last 20
    trading days per the calendar oracle. NEVER close * volume (CLAUDE.md
    §"0. Read this first" #1), and NEVER the adjusted series -- turnover is
    already cash-denominated and invariant under a share-count adjustment."""
    return int(statistics.median(last_20_trading_days_value))
```

### 4. syrupy + `engine_ver` enforcement pattern (IND-03/04, D-08)

syrupy itself has no concept of "engine_ver" — the enforcement is a project-level test pattern
layered on top of ordinary snapshot assertion:

```python
# engine/tests/test_indicators.py -- illustrative shape
from engine.compute.indicators import compute_indicators, ENGINE_VER

def test_indicator_payload_snapshot(snapshot):
    payload = compute_indicators(ticker="BBCA", start="2024-01-02", end="2024-01-31")
    # The payload includes engine_ver as a field. If a formula changes without
    # bumping ENGINE_VER, this snapshot assertion fails on the changed VALUES
    # (the actual regression signal) -- but a reviewer must independently check
    # that engine_ver moved too. Enforce that mechanically with a second test:
    assert payload["engine_ver"] == ENGINE_VER
    assert payload == snapshot

def test_engine_ver_bumped_when_snapshot_changes(snapshot):
    """CI-only guard: compares the committed snapshot's recorded engine_ver
    against ENGINE_VER. If someone updates the snapshot file (--snapshot-update)
    without bumping ENGINE_VER first, this test's OWN snapshot of
    ENGINE_VER goes stale independently, catching the drift as a second,
    unrelated-looking failure -- forcing both changes into the same commit."""
    assert ENGINE_VER == snapshot
```
The second test is the actual "value diff without engine_ver bump fails CI" mechanism the
CONTEXT.md/CLAUDE.md prose describes: it is not a syrupy feature, it is two independent snapshots
(the indicator payload snapshot, and a trivial `ENGINE_VER` snapshot) that must both be
regenerated together — a partial `--snapshot-update` that only touches one file leaves the other
red.

### 5. Pure-function prediction grader (LEDGER-03)

```python
# engine/compute/grader.py -- illustrative shape, consistent with PredictionRow's
# existing graded_at/outcome_px/raw_return/bench_return/alpha/hit fields
from __future__ import annotations
from dataclasses import dataclass
from engine.schema.prediction import PredictionRow, Rating

@dataclass(frozen=True)
class GradedResult:
    raw_return: float
    bench_return: float
    alpha: float
    hit: bool | None  # D-05: None for HOLD

_DIRECTIONAL: dict[Rating, int] = {
    "STRONG_BUY": 1, "BUY": 1, "SELL": -1, "STRONG_SELL": -1,
}  # HOLD deliberately absent -- see grade()

def grade(
    prediction: PredictionRow, outcome_px: float, bench_start: float, bench_end: float
) -> GradedResult:
    """Pure function -- no DB, no I/O. Caller (Phase 6's LEDGER-04 wiring) is
    responsible for fetching outcome_px (the close on matures_at) and the two
    IHSG closes; this function only does arithmetic + the D-04/D-05 hit rule."""
    raw_return = (outcome_px / prediction.ref_price) - 1.0
    bench_return = (bench_end / bench_start) - 1.0
    alpha = raw_return - bench_return

    direction = _DIRECTIONAL.get(prediction.rating)
    hit = (alpha * direction > 0) if direction is not None else None  # D-05: HOLD -> None

    return GradedResult(raw_return=raw_return, bench_return=bench_return, alpha=alpha, hit=hit)
```
This directly matches D-04's sign rule (`alpha > 0` for BUY/STRONG_BUY, `alpha < 0` for
SELL/STRONG_SELL, identical rule for both magnitudes) and D-05 (HOLD → `hit=None`, other three
fields still computed). No test in `test_grader.py` needs a database — every test constructs a
`PredictionRow` in-memory and passes plain floats for `outcome_px`/`bench_start`/`bench_end`.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|---------------|--------|
| `pip install TA-Lib` required a system C library compile (`brew install ta-lib` / apt package) | `pip install ta-lib` installs a prebuilt wheel directly | TA-Lib 0.7.0+ (already reflected in CLAUDE.md, reconfirmed here 2026-08-17) | No Dockerfile system-package step needed for indicator computation |
| `pandas-ta` (twopirllc) as the reference pure-Python indicator library | Repository deleted (404); community fork `pandas-ta-classic` is the maintained continuation | Confirmed dead per CLAUDE.md; unchanged as of this research | Do not add `pandas-ta` as a dependency under any circumstance |

Nothing else in this phase's domain (TERP theory, IDX lot/tick-size rules, syrupy's core API) has
changed materially in the recent past — this is a stable, well-established area.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Ex-date-return tolerance of ±10% for the IND-05 replay gate | Code Examples §2, Pitfall 4 | Too tight: a legitimate volatile ex-date on a real fixture could false-fail the gate and block the phase. Too loose: a subtly-wrong TERP calc (e.g. an off-by-one in N/M) could slip through undetected. Needs explicit operator/planner confirmation before being treated as final — CONTEXT.md left this as Claude's discretion, not a locked number |
| A2 | "Realized volatility within 2×" means 2× a same-ticker, non-event-window baseline (not 2× IHSG's vol, not an absolute cap) | Pitfall 4, Code Examples §2 | If the intended baseline was different (e.g., sector-average vol, or a fixed absolute ceiling), the gate would be measuring the wrong thing entirely. This interpretation is the only one computable purely from data already in this project's schema |
| A3 | BONUS action ratio semantics are additive ("X old shares entitle Y additional bonus shares"), same direction as RIGHTS, not replacement-in-kind like SPLIT | Architecture Patterns §2 | If a real bonus-share fixture is added later and the source data actually encodes it as a replacement ratio (like a split), the `old/(old+new)` formula would be wrong (should be `old/new` instead) — the schema/ledger for the actual bonus-share source (BBCA/PTRO split fixtures per D-03 are SPLIT type, not BONUS, so this has not been tested against a real BONUS row yet) |
| A4 | BBRI subscription price Rp3,400 and cum-date close Rp3,910 (2021-09-07); PANI subscription price Rp500 and approximate pre-cum-date price ~Rp12,550 | Architecture Patterns §1 worked examples | These are `[CITED]` from secondary news sources (Stockbit Snips, CNBC Indonesia, Bisnis.com), not the official BBRI/PANI prospectus or an IDX announcement PDF. The subscription prices (round numbers, widely reported, high confidence) are more reliable than the PANI cum-date price estimate (reconstructed from a nearby-date report, explicitly flagged as approximate in the worked example). Before treating these as final `ledger/manual_corporate_actions.jsonl` values, re-verify against the primary source or the project's own already-ingested `ohlcv` row for `P_cum` |

**If this table is empty:** N/A — see entries above; this phase has real, load-bearing open
questions the planner must resolve or explicitly accept.

## Open Questions

1. **Should `subscription_price` be added to the ledger's JSONL rows, or computed/stored
   elsewhere?**
   - What we know: The field does not exist today; TERP cannot be computed without it; both real
     values were located via web research (Pitfall 1).
   - What's unclear: Whether the planner wants this as a new `CorporateAction` field (requiring a
     Pydantic model change + `infra/schema.sql` column + re-validation of the two existing ledger
     rows) or as a separate small lookup table/constant scoped only to the replay-gate test
     fixtures (avoiding touching Phase-3-owned files, at the cost of the production `adj_factor`
     computation path for RIGHTS actions having no real subscription-price input at all outside
     tests).
   - Recommendation: Add it to the schema properly — a production TERP computation that only works
     in tests, with the real pipeline falling back to a wrong ratio-only formula, would be exactly
     the "computes without error while being wrong" risk 04-CONTEXT.md's Notes section names as
     the central concern of this phase.

2. **Exact ex-date-return tolerance and realized-vol baseline window length.**
   - What we know: ROADMAP.md's wording ("within tolerance", "within 2×") leaves both
     unquantified; this research proposes ±10% and a 60-trading-day non-overlapping baseline
     window (matching `realized_vol60`'s own period) as defensible starting points.
   - What's unclear: Whether the operator wants a tighter or looser number once they see it applied
     against the two real fixtures with actual computed numbers (not the approximate ones in this
     document).
   - Recommendation: Plan a task that computes the actual adjusted ex-date returns for BBRI and
     PANI against the real ingested `ohlcv` data first, inspect the numbers, then set the
     tolerance with real evidence rather than the estimates in this document.

3. **Does TA-Lib's ATR need raw or adjusted high/low/close?**
   - What we know: ATR uses high-low-close relationships within each bar (true range), which are
     scale-sensitive — computing ATR on a mix of raw and adjusted bars (e.g., raw high/low but
     adjusted close) would produce nonsense.
   - What's unclear: Nothing structurally unclear — the answer is "use the adjusted series
     consistently for all of high/low/close" — but this needs to be an explicit statement in the
     plan since `ohlcv.adj_factor` is a single scalar column, and the plan must specify whether
     `open`/`high`/`low`/`close` are all multiplied by the same per-row `adj_factor` (yes, they
     should be — a single multiplicative factor scales an entire OHLC bar consistently) versus
     only `close` being adjusted (wrong, would break ATR/BBANDS which need the full bar).
   - Recommendation: Document in the plan that `adj_factor` scales all four price fields
     (open/high/low/close) identically; only `volume` gets the inverse scaling, and `value` gets
     no scaling at all (Anti-Patterns above).

## Environment Availability

This phase has no new external service dependencies beyond what Phase 2/3 already provisioned
(Postgres, already reachable per `engine/etl/db.py`). TA-Lib and syrupy are pip/uv-installable
packages with prebuilt wheels — not runtime services. Skipping this section's full table per the
"no external dependencies" condition, with one narrow exception:

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| `ta-lib` prebuilt wheel for the target platform | IND-01 | Not yet verified in this repo's actual CI/deployment environment (macOS dev machine per this session's `Darwin 24.5.0` platform has wheel coverage per PyPI's file listing, but this was not empirically installed and tested in this research session) | 0.7.1 | `pandas-ta-classic` (pure Python, no wheel dependency) |

**Missing dependencies with no fallback:** None.

**Missing dependencies with fallback:** `ta-lib` wheel install is unverified on the actual CI
runner; `pandas-ta-classic` is the documented fallback (already in CLAUDE.md) if it fails. Plan a
smoke-test task (`uv add ta-lib && python -c "import talib; print(talib.__version__)"`) early in
Wave 0 to retire this risk before building indicator logic on top of it.

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | `pytest` 9.1.1 (already pinned in `pyproject.toml`) + `syrupy` 5.5.3 (new dev dependency, D-08) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]` — `testpaths = ["engine/tests"]`, `addopts = "-q --strict-markers"` — no changes needed for syrupy (auto-detected as a pytest plugin) |
| Quick run command | `uv run pytest engine/tests/test_adjust.py engine/tests/test_lot_tick.py engine/tests/test_grader.py -q` (pure-function tests, no DB, sub-second) |
| Full suite command | `uv run pytest --run-integration -q` (includes `test_ca_replay.py`'s `@pytest.mark.integration` cases against `IDX_POSTGRES_TEST_DSN`) |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DATA-06 | Adjustment factor computed and stored, never copied | unit | `pytest engine/tests/test_adjust.py -x` | ❌ Wave 0 |
| DATA-07 | Adjusted series correct across all 4 action types | unit + golden | `pytest engine/tests/test_adjust.py engine/tests/test_indicators.py -x` | ❌ Wave 0 |
| IND-01 | Full indicator set computed daily per ticker | golden (syrupy) | `pytest engine/tests/test_indicators.py -x` | ❌ Wave 0 |
| IND-02 | `adtv20_idr` median with provenance | unit | `pytest engine/tests/test_indicators.py -k adtv -x` | ❌ Wave 0 |
| IND-03 | Formula change without version bump fails CI | golden (syrupy, engine_ver guard) | `pytest engine/tests/test_indicators.py -k engine_ver -x` | ❌ Wave 0 |
| IND-04 | Golden-file test per indicator | golden (syrupy) | `pytest engine/tests/test_indicators.py -x` | ❌ Wave 0 |
| IND-05 | Corporate-action replay gate (the phase gate) | integration | `pytest --run-integration engine/tests/test_ca_replay.py -x` | ❌ Wave 0 |
| IND-06 | Rolling windows use calendar oracle, not weekdays | unit | `pytest engine/tests/test_indicators.py -k rolling_window -x` | ❌ Wave 0 |
| IND-07 | Lot/tick-size utilities with golden tests | unit + golden | `pytest engine/tests/test_lot_tick.py -x` | ❌ Wave 0 |
| LEDGER-03 | Grader is a pure function, no DB | unit | `pytest engine/tests/test_grader.py -x` | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** the pure-function quick-run command above (no DB required, fast)
- **Per wave merge:** full suite including `--run-integration` (requires a live
  `IDX_POSTGRES_TEST_DSN` per the existing `pg_conn` fixture pattern in `engine/tests/conftest.py`)
- **Phase gate:** IND-05's replay test green is explicitly the phase-completion gate per
  ROADMAP.md and 04-CONTEXT.md's Notes — full suite must be green before `/gsd-verify-work`

### Wave 0 Gaps

- [ ] `engine/tests/test_adjust.py` — covers DATA-06/07, needs BBCA-split and PTRO-split fixtures
      (both already in the database per D-03) plus the two RIGHTS fixtures
- [ ] `engine/tests/test_ca_replay.py` — covers IND-05, the phase gate, parameterized per D-02
- [ ] `engine/tests/test_indicators.py` — covers IND-01/02/03/04/06, needs a fixed ticker/date-range
      snapshot fixture (recommend BBCA, a date range with no corporate actions, for a clean
      first snapshot, since a range spanning an action conflates two things being tested)
- [ ] `engine/tests/test_lot_tick.py` — covers IND-07
- [ ] `engine/tests/test_grader.py` — covers LEDGER-03, no DB fixture needed at all
- [ ] `syrupy` install: `uv add --dev syrupy` — not present in `pyproject.toml` today
- [ ] `ta-lib` install: `uv add ta-lib` — not present in `pyproject.toml` today; smoke-test the
      wheel installs cleanly on the actual dev/CI platform before relying on it (Environment
      Availability above)
- [ ] `engine/schema/corporate_action.py` — add `subscription_price` field (Pitfall 1); this is a
      modification to an existing Phase-3 file, needs its own task with its own tests
      (`engine/tests/test_corporate_action_schema.py` already exists and will need new cases)

## Security Domain

This phase has no new user-facing input surface, no new network calls, and no new secrets — it is
pure compute over already-ingested, already-validated Postgres data plus a pure-function grader.
ASVS applicability is minimal but not zero (SQL injection discipline still applies to any new
query code).

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No | No new auth surface in this phase |
| V3 Session Management | No | N/A |
| V4 Access Control | No | N/A |
| V5 Input Validation | Yes | Pydantic models (`extra="forbid"`, `model_validator`) for any new schema (`subscription_price`, an `IndicatorRow` model if added) — mirror existing `CorporateAction`/`PredictionRow` conventions |
| V6 Cryptography | No | No secrets or crypto touched by this phase |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SQL injection via a new `indicators` table writer | Tampering | Reuse `engine/etl/db.py`'s `upsert_many` + `_validate_identifier` pattern verbatim — every identifier whitelisted by regex, every value a bound parameter, exactly as Phase 3's ETL modules already do. Do not write ad-hoc f-string SQL for the new `indicators` writer |
| Numeric precision loss silently corrupting `adj_factor` compounding (a Tampering-adjacent data-integrity risk, not a classic security threat, but named here because CLAUDE.md's ASVS framing groups data-integrity gates alongside security controls for this project) | Tampering (data integrity) | Use `Decimal` arithmetic for `adj_factor` computation and storage (`NUMERIC(18,8)` already reserved in `infra/schema.sql`), not `float`, to avoid float64 rounding drift across a long compounding chain of multiplications |

## Sources

### Primary (HIGH confidence)

- Context7 `/ta-lib/ta-lib-python` — RSI/MACD/ATR/BBANDS/SMA/EMA/OBV/ROC/STOCH function
  signatures, unstable-period behavior, NaN-propagation example
- `https://pypi.org/pypi/ta-lib/json`, `https://pypi.org/pypi/syrupy/json`,
  `https://pypi.org/pypi/pandas-ta-classic/json` — live version confirmation, 2026-08-17
- Project files read directly: `infra/schema.sql`, `engine/schema/corporate_action.py`,
  `engine/schema/prediction.py`, `engine/etl/calendar.py`, `engine/etl/db.py`,
  `policy/conviction-scale.md`, `policy/auto_rejection_regimes.yml`,
  `ledger/manual_corporate_actions.jsonl`, `IDX_RESEARCH_BLUEPRINT.md` §7.1/§7.3,
  `.planning/phases/03-market-data-ingestion/03-13-SUMMARY.md`

### Secondary (MEDIUM confidence)

- `https://www.financestrategists.com/wealth-management/stocks/theoretical-ex-rights-price-terp/` — TERP textbook formula
- `https://robsonglasscock.wordpress.com/2016/12/05/stock-price-adjustment-factors-in-compustat-and-crsp/` — CRSP's rights-adjustment methodology description ("Actual cum-rights price / Theoretical ex-rights price"), cumulative multiplicative convention
- `https://www.kafsekuritas.co.id/post/price-fraction-and-auto-rejection-at-indonesia-stock-exchange` — IDX tick-size table (5 tiers), cross-checked against a second independent secondary source with matching boundaries
- Multiple Indonesian financial-education sources (Pluang, Bareksa, RDIS-IDX) agreeing on 100 shares/lot, unchanged since 2014-01-06, no 2024–2026 revision found
- `https://www.cnbcindonesia.com/market/20210907092911-17-274174/` — BBRI 2021-09-07 cum-date close (Rp3,910)
- `https://snips.stockbit.com/investasi/31821` — BBRI subscription price (Rp3,400)
- `https://market.bisnis.com/read/20220803/7/1562429/` — PANI rights-issue schedule, subscription price (Rp500), approximate pre-cum-date pricing

### Tertiary (LOW confidence)

- PANI's exact `P_cum` (2022-08-08 official cum-date close) — reconstructed from a nearby-date
  (2022-08-03) news report, not the exact cum-date close; must be re-verified against the
  project's own ingested `ohlcv` row before use in a real fixture (see Assumption A4)

## Metadata

**Confidence breakdown:**
- Standard stack (TA-Lib, syrupy, pandas-ta-classic versions): HIGH — verified live against PyPI's JSON API this session
- TERP formula and cumulative-factor convention: HIGH (formula itself, cross-verified against two independent sources) / MEDIUM (application to this project's specific schema gap, which is a planning recommendation, not a verified fact)
- IDX lot-size/tick-size table: HIGH — verified against a primary-adjacent source (kafsekuritas.co.id) with matching independent corroboration, and distinguished clearly from the differently-tiered ARA/ARB table
- Tolerance values (±10% ex-date return, 2× vol baseline definition): LOW/ASSUMED — explicitly flagged in the Assumptions Log as needing confirmation against real computed numbers, not a researchable fact
- Architecture (adjust.py/indicators.py/grader.py structure): MEDIUM-HIGH — follows existing project conventions (engine/etl/db.py, Pydantic schema patterns) closely, but the module layout itself is a design proposal, not a locked decision

**Research date:** 2026-08-17
**Valid until:** ~30 days for the stack/library facts (stable domain); the TERP subscription-price
schema gap and tolerance-value open questions should be resolved during planning/execution, not
left to re-research later
