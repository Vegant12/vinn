# Pluang Agentic Trading MCP vs VINN — Capability Investigation

**Date:** 2026-10-05 (Monday; tests run around the IDX midday break, ~12:00 WIB)
**Scope:** Investigation and architecture only. No code changed.
**Method:** 22 Pluang read-tool calls + 8 `idx-data` calls for side-by-side comparison. None of Pluang's 9 order tools (place / cancel / quote) were called.

**Provenance tags** — every claim carries one:

| Tag | Meaning |
|---|---|
| **[T]** | Tested — tool called, payload read |
| **[D]** | Described — Pluang's own tool description or FAQ article |
| **[I]** | Inferred — Claude's reasoning or arithmetic over returned data, not a Pluang statement |
| **[N]** | Not exposed — no Pluang tool provides it |

---

## 1. Pluang MCP surface

39 tools [D]: `us_stocks_*` (10), `crypto_*` (10), `indo_stocks_*` (11), `portfolio_*` (4), `faq_*` (2), `search_assets`, `generate_new_session_id`. Nine place or cancel real orders. Auth is OAuth through the claude.ai connector, with scopes `market:read`, `portfolio:read`, `trade:write` [D]. FAQ: limited access, waitlisted users only as of September 2026; read and trade access granted separately [D].

### IDX tools tested

| Tool | What it returned | Granularity | Limitations found |
|---|---|---|---|
| `search_assets` | Ticker/name rows tagged with asset class; collision detection across US/IDX/crypto [T] | — | Name/ticker match only; not a screener [T] |
| `indo_stocks_get_price` | last/open/high/low/prevClose + `stats`: market_cap, vol, lot, turnover, avg (VWAP), iep/iev (pre-opening indicative price/volume) [T] | Live snapshot, up to 25 tickers per call | **No timestamp, no market status** in payload [T]; `IHSG`/`COMPOSITE` unrecognised — no index data [T] |
| `indo_stocks_get_ohlc` | o/h/l/c/v candles, st/et timestamps, segment cache metadata [T] | 15s, 5m, hourly, daily, weekly; history from 2011-01-01 [D] | **Volume only — no value (turnover), no frequency, no foreign flow** [T]. Last daily bar is the live, still-forming candle during the session [T]. Split-adjusted, **not rights-adjusted** (§3.1) [T] |
| `indo_stocks_get_technicals` | ~30 indicators (SMA/EMA 5–200, Supertrend, RSI_6/12, ADX, CCI, WILLR, ROC, ULTOSC, STOCH) each with a BUY/SELL/NEUTRAL `signal`; classic pivot S/R; BULLISH/BEARISH summaries [T] | 5m, 15m, hourly, daily | No as-of date, no version [T]. Daily values computed through the **previous completed session** [I: BBCA SMA_5 6110 = mean of 09-28..10-02 closes; PP 6075 = (6150+5975+6100)/3 from 10-02's bar]. S/R is plain floor-trader pivots [I] |
| `indo_stocks_get_fundamentals` | fundamentals (EPS by quarter, overview, ratios), companyProfile (directors, commissioners, sector, IPO, shareholders), corporateActions (past/upcoming), optional full statements [T] | 5 quarters / 5 years | See §3.3 — significant quality issues |
| `indo_stocks_get_news` | name, description (full article text), postedDate [T] | max 20 per page | No URL, publisher or sentiment [D/T]; Bahasa Indonesia; BBRI sample was 5 CSR/PR stories [T] |
| `indo_stocks_get_order_config` | lot band; `limitPrice` band (daily ARA/ARB) + tick; validity; `isMarketOpen`; **10-level order book in lots**; fee schedule; on SELL `balance.availableLot` [T] | Live, per stock per day | `default` price is the app's prefill, not advice [D] |
| `indo_stocks_get_position` | Holding in lots [D] | — | Not tested (account empty) |
| `indo_stocks_quote_order` | Fee estimate + mints the `refId` the place tools consume [D] | — | **Not called deliberately** — only exists to feed a real order |
| `indo_stocks_place_*` / `cancel_order` | Real orders; LIMIT only; DAY/SESSION; **no stop-loss/take-profit legs** [D] | — | **Not called** |
| `portfolio_get_holdings` | `data: null` — no crypto, US or IDX holdings [T] | — | Excludes gold, funds, options, CFD, cash [D] |
| `portfolio_get_wallet_balance` | 5 wallets (IDR crypto funding, IDR cash, RDN, USD cash, USD margin), all Rp0/$0 [T] | — | — |
| `portfolio_get_buying_power` (indo) | spendable Rp0; IDX buys funded from RDN only [T] | — | — |
| `portfolio_get_transaction_history` | No IDX transactions [T] | Last 20 rows | **Hard cap 20 rows, no date filter, no paging; amounts are display text** [D: FAQ "Why can't the agent find my older transactions?"] |
| `faq_list_articles` / `faq_get_article` | 40 help articles about the integration [T] | — | Documentation, not data. FAQ confirms **no backtesting** capability [D] |

**The operator's Pluang account is empty** [T]: no holdings, every wallet at zero, no IDX history. The portfolio, position and history tools could only be checked for payload shape, not reconciled against real positions.

---

## 2. Executive summary

1. **Pluang is a broker connector, not a research data source.** Of its 39 tools, only 6 give IDX market data. It has no [N]: foreign flow; per-bar value/frequency; IDX announcements or filings; XBRL; index or macro data (IHSG not recognised [T]); special-notation or board flags; KSEI ownership history; screener; backtester.
2. **Pluang's price history repeats the yfinance flaw: no rights-issue adjustment** [T]. Its BBRI 2021-09-01 close is 3,890 (raw); ours adjusted is 3,795.08 (`adj_factor` 0.97559867 before the 2021-09-08 ex-date). It *does* split-adjust BBCA's 2021-10-13 1:5 split [T]. Its own corporate-action list records that rights issue (1,000,000,000 : 230,128,553 @ Rp3,400, ex 08 Sep '21) [T], but the price series ignores it. Our `engine/compute/adjust.py` and the CA replay test remain the only correct source.
3. **Pluang's fundamentals are unusable as an authority** [T]: "quarterly" statements are year-to-date running totals; banks forced into a generic company template; implausible ratios; display strings; 5 periods deep (§3.3).
4. **Where Pluang is genuinely better, it's live session data, which we don't have at all** [T]: intraday candles back to 2011, live quote with running turnover and VWAP, a 10-level order book, today's ARA/ARB band and tick per stock, an authoritative `isMarketOpen`, the actual fee schedule, and account/holdings/buying power/orders.
5. **Pluang exposed a stale fact in our policy file** [T+I]. Live bands at three price levels all point to a **flat 15% ARB** with ARA unchanged (§3.2). `policy/auto_rejection_regimes.yml` still has symmetric 35/25/20%. Flagged as a separate task.
6. **Our own `idx-data` appeared ~3.5 weeks stale** [T]: `get_quote`, `get_indicators`, `get_flow`, `get_triggers` all reported `as_of 2026-09-10`; `get_ohlcv BBCA 2026-09-28..10-05` returned `data: null`; one call failed with "SSL connection has been closed unexpectedly". Unrelated to Pluang. Flagged as a separate task.
7. **Pluang's technicals conflict with the A-tier rule.** Each indicator carries a BUY/SELL/NEUTRAL label plus an overall BULLISH/BEARISH verdict [T] — effectively ratings, which A-tier may not emit or relay. No as-of date, no version, and no overlap with Phases 20–24 (structure, patterns, divergence, setups).
8. **Pluang is probably reachable only from the LLM side, not from our Python code** [I]. Access is OAuth through a claude.ai connector, and the integration is limited access [D]. If the engine can't call it, any Pluang number lives only in an LLM's context and can't be stored or versioned — that breaks "LLMs never compute numbers code could compute" and "no dual-write". Whether a Python client can call Pluang is the decisive open question.
9. **The operator's Pluang account is empty** [T], so portfolio integration is only valuable if trading actually happens through Pluang.
10. **Pluang can place real orders; VINN never places orders.** Read and trade access are granted separately [D]. Any connector VINN routines can see must hold `market:read` + `portfolio:read` only — never `trade:write` — because routines include connectors by default.

---

## 3. Evidence detail

### 3.1 Corporate-action adjustment

| Date | Pluang BBRI close [T] | VINN raw [I: adjusted ÷ adj_factor; the direct unadjusted call failed with an SSL error] | VINN adjusted [T] | VINN `adj_factor` |
|---|---|---|---|---|
| 2021-09-01 | 3,890 | 3,890 | 3,795.08 | 0.97559867 |
| 2021-09-07 | 3,910 | 3,910 | 3,814.59 | 0.97559867 |
| 2021-09-08 (ex-date) | 3,730 | 3,730 | 3,730 | 1 |

Volumes match exactly (e.g. 88,808,900 on 2021-09-01) [T] — same IDX feed underneath [I].
BBCA around the 2021-10-13 split: Pluang shows ~7,180–7,750, i.e. pre-split prices divided by 5 [T] → split-adjusted.

### 3.2 ARA/ARB bands (Pluang `order_config`, 2026-10-05)

| Stock | Prev close | Pluang band [T] | Implied ARB | Implied ARA | VINN regime (`symmetric-restored-2023`) |
|---|---|---|---|---|---|
| BBCA | 6,100 | 5,175–7,325 (tick 25) | ~15% | 20% | 20% / 20% |
| BBRI | 3,080 | 2,620–3,850 (tick 10) | ~15% | 25% | 25% / 25% |
| BBHI | 800 | 680–1,000 (tick 5) | 15% | 25% | 25% / 25% |

Tick sizes agree with `engine/compute/lot_tick.py` at all three tiers [T]. Claude's recollection is that IDX moved ARB to a flat 15% sometime in 2025 — **unverified; the operator must confirm against the IDX circular** before adding a fourth regime.

### 3.3 Fundamentals quality issues (BBCA, BBRI) [T]

- "Quarterly" net income for BBCA runs Q2'25 29.0T → Q3'25 43.4T → Q4'25 57.5T (= FY2025): **year-to-date running totals labelled as quarters**. Our Phase 19 de-cumulation exists precisely for this.
- Generic non-bank template on banks: "Cost of Revenue", "Gross Profit", "General Expenses, Depreciation, Interest: Rp0", OPM = GPM, D/E 4.6% (BBCA) / 5.57% (BBRI), current ratio "-".
- BBCA `payoutRatio` 0.12% and `dividendPerShare` 55 (= last interim only) — implausible.
- Values are display strings ("Rp75.71T", "13.12x"); only the `chart` arrays carry raw numbers.
- P/E 13.12x ≈ 6,100 / FY2025 EPS 466.74 — appears to use full-year, not trailing-twelve-month, EPS [I].
- Corporate-action list has duplicate rows (BBRI 2014 dividend ×3; 2015, 2016, 2017 ×2).
- Embedded help text is stale and contradicts other Pluang outputs: trading hours "09.00–11.30 / 14.00–16.00 WIB" (tool description says 09:00–12:00 / 13:30–15:00) and "0% transaction fees" (`order_config` returns a non-zero fee schedule).
- No bank-specific ratios (NIM, CASA, LDR, credit cost) [N].

Comparison: VINN `get_fundamental_ratios BBCA` returns net interest margin, CASA ratio and credit cost from IDX XBRL, discrete-quarter `_q` keys, explicit `missing_inputs` gaps, `engine_ver 1.1.0` [T].

### 3.4 Fee schedule (`order_config`) [T]

- BUY: 0.03%, 0.0033%, 0.01%, 0.09612613%, 0.01057387% → ≈0.15% total.
- SELL: the same plus 0.1% → ≈0.25% total.
- [I] 0.01057387 = 11% × 0.09612613, consistent with VAT on a ~0.096% commission; the extra 0.1% on sells is consistent with the IDX final sales tax. Component labels are not given by Pluang.
- VINN models no transaction costs anywhere in `engine/` [T: grep for commission/levy/broker_fee found nothing].

---

## 4. Capability comparison

| Capability | Our implementation | Pluang MCP | Better source | Recommendation |
|---|---|---|---|---|
| Live / intraday price | None (end-of-day only) | Live price, OHLC, running turnover, VWAP, pre-opening price; **no timestamp** [T] | Pluang | **Use Pluang**, only for checks just before a trade |
| End-of-day daily bars | Includes value + frequency, `adj_factor`, source per row, IDX authority | Price and volume only; volume matches ours exactly [T]; last bar still forming during the session [T] | Ours | **Keep ours** |
| Corporate-action adjustment | `adj_factor` from our CA table, replay-tested | Splits yes, **rights issues no** [T] | Ours | **Keep ours** |
| Intraday bars | None | 15s / 5m / hourly [T] | Pluang | **Use Pluang** if ever needed (out of scope for v1) |
| History depth | ~5 years | From 2011 [D, partly T] | Pluang | **Investigate** as a backfill cross-check |
| Technical indicators | Versioned, golden-file tested, on adjusted series; Phases 20–25 planned | ~30 indicators with BUY/SELL labels + pivots; 5m/15m/hourly/daily; no as-of [T] | Ours | **Keep ours**; never route Pluang labels into A2 |
| Fundamentals / statements | IDX XBRL, bank-aware | Generic template, YTD labelled as quarters, strings, 5 periods [T] | Ours | **Keep ours** |
| Valuation multiples (P/E, P/B, P/S) | **We don't have these** | Present as strings; P/E appears to use FY EPS [I] | Pluang has it; ours could do it better | **Build ours** (price + XBRL EPS/BVPS); Pluang as cross-check |
| Bank ratios (NIM, CASA, credit cost) | Yes, discrete-quarter | None [N] | Ours | **Keep ours** |
| Corporate-action calendar | Structured integer ratios feeding `adj_factor` | Dividends, RUPS, splits, rights (ratio + price), warrants since 2007; `upcoming` field; duplicate rows [T] | Ours for accuracy, Pluang for breadth | **Use both** — Pluang as a missed-action check |
| Shareholders | KSEI monthly local/foreign series | Snapshot of major holders, insiders, treasury [T] | Complementary | **Use both** |
| Company profile | Sector from thesis frontmatter | Directors, commissioners, sector, IPO [T]; stale embedded help text [T] | Pluang | **Use Pluang**, reference only |
| News | None (official announcements instead) | Bahasa PR text, no URL/publisher [T] | Neither strong | **Investigate** — low signal so far |
| Official announcements / filings | IDX feed with PDF attachments | None [N] | Ours | **Keep ours** |
| Foreign flow | Daily foreign buy/sell/net | None [N] | Ours | **Keep ours** |
| Broker summary | None (out of scope for v1) | None [N] | — | Neither; needs another source |
| Order book / depth | None | 10 levels each side, in lots [T] | Pluang | **Use Pluang** to check size vs depth before a trade |
| ARA/ARB bands | Regime YAML, which looks stale | Live per stock per day [T] | Pluang | **Use both** — Pluang as a live check on the YAML |
| Tick / lot size | `lot_tick.py` | Same values [T] | Both agree | **Keep ours**; Pluang confirms |
| Liquidity / flag / correlation risk checks | Yes | None [N] | Ours | **Keep ours** |
| Position sizing | Liquidity gate (20 × `adtv20_idr` / 100); caps removed in Phase 17 | Lot band and buying power only [T] | Ours for policy | **Use both** — buying power is the cash ceiling |
| Transaction costs | **Not modelled** [T] | Fee schedule ≈0.15% buy / ≈0.25% sell [T+I] | Pluang | **Use Pluang** fee rates for net-of-cost grading |
| Holdings / account / balances | Thesis files only, no broker link | Holdings, wallets, buying power [T, empty account] | Pluang | **Use both**, only if trading through Pluang |
| Transaction / order history | Prediction ledger, not real fills | Last 20 rows, no date filter, display-text amounts [T, D] | Neither fully | **Investigate** — too limited to reconcile reliably |
| Order placement / execution | None, by design | LIMIT only, DAY/SESSION, no SL/TP legs, confirmation required [D] | — | **Keep VINN out**; operator trades manually |
| Backtesting | Trigger replay (synthetic backtest) | None — FAQ confirms [D] | Ours | **Keep ours** |
| Screener | Planned, Phase 27 | None [N]; `search_assets` is name/ticker lookup [T] | Ours | **Keep building** |
| Index / macro | IHSG, BI rate, FX | None; IHSG not recognised [T] | Ours | **Keep ours** |
| Market-open status | Our trading calendar | `isMarketOpen`, holiday-aware [D, T] | Pluang for live status | **Use both** |
| Thesis, journal, predictions, lessons | Core product | None [N] | Ours | **Keep ours** |

---

## 5. Redundant functionality

Very little of what we've built could be replaced.

- **Data and compute planes: nothing safe to replace.** Every overlapping area (daily bars, adjustment, indicators, fundamentals, CA) is either worse in Pluang or not reachable from code.
- **Partial redundancy:**
  - `lot_tick.py` — Pluang returns identical values live. Keep ours (code-level, versioned, offline); Pluang confirms.
  - `policy/auto_rejection_regimes.yml` — stays authoritative for history (replay test, `limit_hit`). For *today's* band, Pluang's live value is more trustworthy than a hand-maintained file.
  - Market-open logic — for live status only.
- **Things we should never build because Pluang covers them:** live/intraday quote ingestion, an order-book feed, a broker-account integration.

## 6. Missing capabilities (keep building ourselves)

- **Outside Pluang's scope, confirmed by test or its docs:**
  - foreign flow
  - per-bar value and frequency, and therefore `adtv20_idr`, which gates sizing
  - correct corporate-action adjustment, rights issues especially
  - IDX announcements/filings, XBRL, bank ratios
  - quarterly values de-cumulated from YTD
  - special-notation, UMA, suspension and board flags
  - KSEI ownership over time
  - index and macro
  - screener (Phase 27)
  - triggers, risk and correlation checks
  - replay backtest
  - thesis journal, prediction ledger, lessons
  - Phases 20–25 TA (structure, patterns, divergence, setups)
- **Our gaps that Pluang also doesn't fill:**
  - broker summary
  - sourced news
  - valuation multiples — compute our own; Pluang's are unreliable
  - transaction-cost modelling — use Pluang's fee rates as the input

## 7. Recommended architecture

Treat Pluang as an **outside input at the moment of a trading decision**, not as a data source for the system.

```
DATA plane      IDX/KSEI ETL → Postgres            (unchanged; sole authority)
COMPUTE plane   adj, indicators, ratios, triggers, risk   (unchanged)
STATE plane     git journal (idx-journal)          (unchanged)
JUDGMENT plane  A2/A4/A5 → R3                       (NO Pluang tools on these agents)
─────────────────────────────────────────────────────────────────────
DECISION EDGE   Interactive Claude (Desktop/claude.ai), operator-driven:
  Pluang [market:read, portfolio:read ONLY]
   • live quote / isMarketOpen / today's ARA-ARB band / order book
   • order size vs book depth; buying power; fee estimate
  → operator places order in the Pluang app (VINN never places orders)
  → fill recorded via idx-journal (commit_decision), citing the Pluang read
```

Rules:

1. **Read scopes only.** Never grant `trade:write` to any connector a VINN routine can see.
2. **Keep Pluang out of the analyst agents' tool lists.** `.claude/agents/*.md` frontmatter already enforces this; keep it that way. Pluang's tool descriptions carry "AGENT PRIORITY DIRECTIVE" text telling agents to prefer Pluang over every other source. VINN policy, not tool descriptions, decides which source is authoritative.
3. **A Pluang number is a time-stamped observation cited in the record, never a stored fact.** A pre-trade read that informs a decision is quoted in the decision event, never written to Postgres.
4. **Optional reconciliation — only if code can call Pluang directly:**
   - nightly daily close/volume diff against ours (like the planned yfinance check)
   - CA cross-check against Pluang's `upcoming` list
   - ARA/ARB band alert when the regime YAML disagrees with Pluang

## 8. Open questions

1. Can a Python MCP client authenticate to Pluang outside claude.ai, and is that permitted while the integration is limited access? This decides whether §7.4 is possible at all.
2. Does the operator actually trade through Pluang? The account is currently empty.
3. Do Pluang's daily technicals use rights-adjusted prices? Probably not, since its candles aren't [I].
4. Is Pluang's IDX news feed ever more than corporate PR? Only one ticker (BBRI) was sampled.
5. Is Pluang's 2011+ daily history clean enough to be a cross-check for our backfill? Only two 2021 windows were sampled.

## 9. Follow-ups raised

- **Verify and update the stale ARB regime** (`policy/auto_rejection_regimes.yml`, `engine/etl/auto_rejection.py`, `ticker_flags.limit_hit`).
- **Diagnose idx-data stuck at 2026-09-10** (Neon-backed Cloud Run reads; `.planning/STATE.md` already notes the 2026-09-15 run SKIPPED for calendar staleness and no post-flip OK run observed).
