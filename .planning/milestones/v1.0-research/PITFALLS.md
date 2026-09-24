# Pitfalls Research

**Domain:** Semi-automated IDX equity research system — free-tier market data, multi-agent LLM pipeline, single operator, git-backed state
**Researched:** 2026-08-05
**Confidence:** MEDIUM-HIGH (IDX market microstructure: HIGH, verified against IDX/BEI sources and Indonesian financial press; multi-agent LLM failure modes: MEDIUM-HIGH, verified against 2025–2026 arXiv literature; behavioral finance: HIGH, peer-reviewed; regulatory: MEDIUM, verified against Indonesian press reporting on POJK 6/2026 but **not** against the POJK text itself; solo-operator/git operational pitfalls: MEDIUM, largely reasoned inference marked as such)

> **Reading order.** Pitfalls are ordered by *silence*, not by frequency. The first six do not announce themselves — they produce output that looks correct while being wrong, or they destroy the system's value while the dashboards stay green. The blueprint's §13 already names several of these; where it does, this document verifies, quantifies, or challenges it rather than repeating it.

> **Two decisions elevate specific risks and are flagged throughout:**
> - **[FREE-TIER]** — pitfalls made materially worse by yfinance + IDX scraping instead of a paid vendor. Nine pitfalls carry this tag.
> - **[NO-FEEDBACK]** — pitfalls made materially worse by deferring M5 (prediction grading / calibration). Five pitfalls carry this tag.

---

## Critical Pitfalls

### Pitfall 1: Rights issues (HMETD) silently corrupt the entire adjusted price series — and no free source fixes this **[FREE-TIER]**

**What goes wrong:**

On the ex-HMETD date, IDX itself sets and publishes a *harga teoritis* (theoretical price) that mechanically resets the reference price downward, because new shares are issued below market. This is not a market move. It is arithmetic. The formula IDX applies is TERP:

```
TERP = (N_old × P_cum + N_new × P_exercise) / (N_old + N_new)

where  P_cum        = closing price on cum-date
       P_exercise   = rights subscription price
       N_old:N_new  = the announced ratio, e.g. "5 : 2"

adjustment factor to apply to ALL prices before ex-date:
       f = TERP / P_cum          (f < 1 whenever P_exercise < P_cum)

adjusted_price(t < ex_date) = raw_price(t) × f
adjusted_volume(t < ex_date) = raw_volume(t) / f     ← usually forgotten
```

Yahoo Finance builds its adjustment factor from **splits and cash dividends only**. Rights issues are not in that pipeline. Confirmed indirectly: Yahoo's own portfolio tooling does not adjust for rights issues, and yfinance's `Adj Close` is documented as split + dividend derived (and is already known to be wrong even for dividends — Yahoo's dividend field is the *sum of dividends and capital gains distributions*, per ranaroussi/yfinance#2666).

IDX rights issues are frequent and often extremely dilutive. Ratios of 1:5, 1:10, and worse are routine on small caps; the discount to market is often 50–90%. A 1:10 rights issue at a 70% discount produces `f ≈ 0.36` — a **–64% one-day "return" that never happened.**

What that single unadjusted event does to the blueprint's §7.1 indicator set:

| Field | Corruption |
|---|---|
| `ret_1d` | Fake –64% print |
| `realized_vol60`, `stdev(ret_60d)` | Inflated for 60 trading days → **`T_MOVE` threshold (`1.5 × stdev`) becomes unreachable, the trigger goes dead for three months** |
| `rsi14`, `stoch_k/d`, `roc20` | Garbage for 14–20 days; RSI pinned near 0 → fires `T_RSI` oversold |
| `atr14`, `bb_*` | Massive false volatility → any ATR-based stop is nonsense |
| `sma20/50/200`, `dist_to_sma200_pct` | Blended pre- and post-CA price scales for up to 200 days; **`T_MA_CROSS` fires a fake death cross** |
| `52w_high/low` | 52w high stuck at the pre-CA scale for a year |
| `adtv20_idr` | Pre-CA turnover in old-scale IDR → liquidity gate mis-sized |
| `stop`, `targets`, `buy_zone` in position frontmatter | **Written in old-scale rupiah. `T_STOP` fires immediately and permanently.** |
| Prediction ledger `ref_price` | Every open prediction on that ticker is graded against a price scale that no longer exists |

Note the compounding failure: the corrupted volatility both *fires* false triggers (`T_MA_CROSS`, `T_RSI`, `T_STOP` — and `T_STOP` is an **always-escalates** trigger that bypasses suppression) and *suppresses* the real one (`T_MOVE` needs a move larger than an inflated stdev). The system becomes simultaneously noisier and blinder, and the daily brief looks completely normal throughout.

**Why it happens:**

Because the corruption is arithmetically consistent. Every downstream number computes without error. There is no exception, no null, no schema violation. The only way to notice is to look at a chart and recognise a cliff — which is exactly the manual review the system exists to avoid.

**How to avoid:**

1. **[M1, load-bearing]** Store `close` **raw / unadjusted** as the primary column. Never store yfinance's adjusted output as `close`. Maintain `adj_factor` as an independent, self-computed cumulative column (the schema already has it — use it, don't let the vendor own it). Compute adjusted series as `close × adj_factor` at read time.
2. **[M1]** Explicitly pass `auto_adjust=False` on every yfinance call (see Pitfall 2). Treat yfinance's adjusted values as a *cross-check*, never as truth.
3. **[M1]** Build the corporate action table from IDX's own announcements, not the vendor. IDX publishes the ratio, exercise price, cum-date and ex-date in the HMETD prospectus/announcement, and publishes the *harga teoritis* directly. Parse `ratio` as structured `N_old:N_new` at ingest, not as a free-text string — a `TEXT` ratio column that nobody parses is how this fails.
4. **[M1] The CA replay test (§10.4) needs a stronger spec than "adjusted series breaks."** Concretely:
   - Pick 3+ historical IDX rights issues of differing severity from your own watchlist history.
   - Assert `|adjusted_close(ex_date) / adjusted_close(cum_date) − 1| < 0.15` — i.e. after adjustment, the ex-date is an *ordinary* trading day.
   - Assert `adjusted_close(t) × adjusted_volume(t) ≈ raw_close(t) × raw_volume(t)` for all `t` (turnover is adjustment-invariant — this catches the classic bug of adjusting price but not volume).
   - Assert `realized_vol60` measured over a window spanning the ex-date is within 2× of the window immediately preceding it.
   - Run this **on every push to `engine/`, not weekly.** Weekly means you ship a broken adjuster and find out in six days.
5. **[M1]** Add a **CA proximity gate**: any ticker with a corporate action in the last 60 trading days gets `data_confidence: DEGRADED` stamped into every artifact and is excluded from volatility-derived triggers (`T_MOVE`, `T_RSI`, `T_MA_CROSS`) until the window clears. The blueprint's §13.2 already suggests flagging; make it *suppress*, not just annotate.
6. **[M2]** When a `T_CA` of type `RIGHTS` fires, the trigger engine must **force-invalidate the position's `stop`, `targets`, and `buy_zone`** and refuse to evaluate level triggers until a human rewrites them. Silently re-scaling levels is worse than blocking.

**Warning signs:**
- A ticker where `realized_vol60` more than doubles with no corresponding news in `announcements`
- `T_STOP` firing on a position whose thesis is unchanged and whose chart looks fine to your eye
- `sma200` diverging from `close` by >40% with no trend
- A `corporate_actions` row of type `RIGHTS` whose `ratio` field never got parsed into two integers
- Adjusted turnover ≠ raw turnover on any date

**Phase to address:** **M1.** This is the single highest-value engineering item in the milestone. The blueprint calls the CA replay test "not optional"; that is correct and if anything understated — treat it as a *gate on M1 completion*, i.e. M1 is not done until a real historical IDX rights issue replays cleanly.

---

### Pitfall 2: yfinance's `auto_adjust` default flip means "close" is not the close **[FREE-TIER]**

**What goes wrong:**

Since **yfinance 0.2.51**, `yf.download()` defaults to `auto_adjust=True`. The `Adj Close` column disappeared and `Open/High/Low/Close` are returned *already adjusted*. Code written against older yfinance silently changes meaning on upgrade — the OHLC you store as "the traded price" is now a back-adjusted number that will change again the next time a dividend is paid.

Three concrete downstream breakages specific to this system:

1. **Price-band and tick-size logic breaks.** IDX auto-rejection bands and `fraksi harga` are defined on the *actual traded price* (see Pitfall 5). A stock adjusted back to Rp 43 was never in the "below Rp 50" regime.
2. **`value` / `adtv20_idr` is computed on mismatched scales.** yfinance's `Volume` is split-adjusted, its `Close` is split-and-dividend-adjusted. `close × volume` therefore is not turnover. It is off by the dividend adjustment factor, compounding backwards.
3. **Historical rows mutate.** Adjusted prices change retroactively every time a dividend is paid. Any golden-file test on indicators computed from adjusted inputs will start failing for reasons unrelated to your code, and `engine_ver` bumps become meaningless noise.

Additionally documented yfinance defects relevant here: Yahoo sometimes fails to apply a split to past prices at all (ranaroussi/yfinance#1531 — yfinance added a "repair" heuristic precisely because the upstream data is wrong); the dividend series conflates dividends with capital gains distributions (#2666); and `Adj Close` presence/absence has flip-flopped across 0.2.51/0.2.54/0.2.61.

**Why it happens:**
Because the default changed underneath working code, and because "adjusted close" sounds like the more correct choice.

**How to avoid:**
- **[M1]** `auto_adjust=False, actions=True` on every call, explicitly, always. Pin `yfinance` to an exact version in `requirements.txt` and treat a yfinance bump as a code change requiring the golden-file test to re-run.
- **[M1]** Store raw OHLCV. Derive everything else. Add a CI assertion that ingested `close` for a known ticker/date matches a hand-recorded raw close from an independent source (e.g. an IDX daily trading summary you archived once).
- **[M1]** Add an ETL invariant: `high >= max(open, close) AND low <= min(open, close) AND low > 0 AND volume >= 0`. Cheap, catches a lot.
- **[M1]** Add a **re-fetch drift check**: re-download a fixed historical window weekly and diff against stored raw values. Non-zero drift in *raw* prices means either a vendor restatement or that you accidentally stored adjusted prices. Alert either way.

**Warning signs:**
- `close` for an old date differs between two runs
- A price below Rp 50 for a main-board stock (impossible in raw terms — Rp 50 is the floor)
- `value` (turnover) that doesn't reconcile with any IDX-published daily turnover figure

**Phase to address:** **M1.**

---

### Pitfall 3: `adtv20_idr` is a fabricated number on free data, and it gates position sizing **[FREE-TIER]**

**What goes wrong:**

The blueprint correctly identifies `adtv20_idr` as "the most important field" in §7.1 — it gates §7.3's hard liquidity limit (`position value ≤ 20 × adtv20_idr ÷ 100`) and drives `T_VALUE_DRY`, an **always-escalates** trigger. The `ohlcv` schema has a dedicated `value BIGINT -- IDR turnover; IDX-critical` column.

**yfinance does not provide turnover.** It provides OHLCV only — no value, no trade count (`frequency`). The only free option is `close × volume`, which:
- overstates turnover on days with a wide intraday range (the actual VWAP is below close on a down day),
- is meaningless when `close` is adjusted (Pitfall 2),
- is meaningless for a **full call auction** stock, where "close" is the last auction clearing price and may reflect a single tiny trade (Pitfall 6),
- is badly wrong for a stock that didn't trade at all — `volume = 0` gives `value = 0`, which will trip `T_VALUE_DRY` correctly, but a stock that traded 1 lot gives `value = 100 × close`, which is 1% of a real ADTV and will *also* trip it. Both correct, both indistinguishable from a data outage.

So the system's hardest risk gate is running on a proxy, and `frequency` (trade count — the single best thin-liquidity tell on IDX) is simply absent.

**Why it happens:**
Because `close × volume` looks like turnover, produces plausible-magnitude numbers, and never errors.

**How to avoid:**
- **[M1]** Name the column what it is. Either populate `value` from a real source or store `value_est` and put `source = 'DERIVED_CLOSE_X_VOLUME'` in the row. Never let a derived number sit in a column whose name implies it was reported. This is the "no dual-write / one authoritative home" principle applied to provenance.
- **[M1]** Add a free real source where possible. IDX publishes daily trading summaries (`Ringkasan Saham` / daily trading recap) containing value and frequency per ticker. Scraping the daily recap is the same class of work as the announcement scraper already in M1 scope and gives you *reported* turnover. This is a high-return addition to M1.
- **[M1]** Compute `adtv20_idr` as a **median**, not a mean, or use a trimmed mean. On IDX small caps, one block-crossing day can 10× a 20-day mean and open a liquidity gate that should stay shut. Median-of-20 is far more robust and is the correct default for a *risk gate* whose failure mode is asymmetric.
- **[M1]** Count zero-volume days in the window and expose `n_zero_vol_20d`. If ≥ 3 of 20 days had zero volume, the ticker is untradeable at size regardless of what the mean says. Make that a hard block, not a warning.
- **[M2]** Make the §7.3 liquidity check **fail closed**: if `value.source == 'DERIVED'` and the position is near the limit, block rather than warn. A derived ADTV should not be allowed to authorise a size increase.

**Warning signs:**
- `adtv20_idr` for a small cap that swings >5× week to week
- Position sizing that passes the liquidity gate on a stock you know you couldn't exit in a week
- `T_VALUE_DRY` never firing on any position (thresholds too loose or ADTV overstated)

**Phase to address:** **M1** for provenance and median; **M2** for fail-closed behaviour.

---

### Pitfall 4: A naive trading-day calendar makes every rolling window wrong, and the IDX calendar is *mutable mid-year*

**What goes wrong:**

Two distinct failures, both silent.

**(a) Weekday ≠ trading day.** IDX had **239 trading days in 2026**. A `Mon–Fri` rule gives ~261. That is a 9% error, and it is not uniformly distributed — it clusters. March 2026 has **17 trading days** (Nyepi + the Idul Fitri cuti bersama run); May 2026 has **16** (Labour Day, Ascension, cuti bersama, Idul Adha); February has 18 (Imlek + cuti bersama 16–17 Feb). If any rolling window is computed as calendar days or business days rather than *rows in `ohlcv`*, then during Q1–Q2 a "20-day" SMA silently becomes a ~15-day SMA, and a "60-day" volatility window spans nearly four calendar months.

This directly breaks the trigger set. `T_MOVE` compares `ret_1d` against `stdev(ret_60d)`. `T_STALE` fires on `last_reviewed` older than 90 days — 90 *what*? Calendar days spanning Ramadan/Lebaran is a very different amount of market activity than 90 days spanning Aug–Oct.

Also: the **gap after a long holiday is not a gap.** `T_GAP` fires on `abs(open/prev_close − 1) > 3%`. After a 6-session Lebaran break, a 3% open move is ordinary global-catch-up, not an event. Every Indonesian long weekend will produce a cluster of false `T_GAP` triggers unless gap thresholds scale with the number of calendar days since the previous session.

**(b) The calendar changes during the year.** IDX's own 2026 holiday announcement states the calendar may be revised if Bank Indonesia's clearing calendar changes or if the government announces changes to national holidays and *cuti bersama*. Indonesian *cuti bersama* is set by joint ministerial decree (SKB 3 Menteri) and has historically been amended mid-year. A calendar baked into code or a JSON file at build time will diverge from reality, and the divergence shows up as "the scheduled job ran on a day the exchange was closed" or "no data for a day we expected data" — which the freshness check will report as `STALE_DATA`, training you to ignore `STALE_DATA`.

`exchange_calendars` ships an `XIDX` calendar, but it is community-maintained and its Indonesian holiday coverage — particularly *cuti bersama*, which is not a fixed religious/civil holiday — should not be trusted without verification.

**Why it happens:**
Because pandas' `BDay`/`freq='B'` is the path of least resistance and works acceptably in the US/EU.

**How to avoid:**
- **[M1]** **Define "trading day" as "a row exists in `ohlcv` for the IHSG composite index."** The index has a bar iff the exchange opened. This is self-maintaining, requires no calendar file, and is automatically correct when the government moves a holiday. Every rolling window, every `T_STALE` computation, every "N trading days" in the codebase resolves through this one function.
- **[M1]** Ingest **IHSG (`^JKSE`)** as a first-class ticker in `ohlcv` from day one. It is needed anyway for `bench_return` in the predictions table (§5.1) and for the §14.3 alpha-vs-IHSG KPI. Making it the calendar oracle costs nothing extra.
- **[M1]** Cross-check against `exchange_calendars.get_calendar("XIDX")` in CI and **alert on divergence** rather than trusting either. Divergence means either IDX changed the calendar or the library is stale — both are things you want to know.
- **[M1]** Scrape/store the IDX published holiday calendar (`Jadwal Libur Bursa`) once a year into `infra/` and re-check it quarterly. This is your *scheduling* calendar (when to run the job); the IHSG-row rule is your *analysis* calendar (what counts as a day). Do not conflate them.
- **[M2]** Scale `T_GAP` by elapsed calendar days: threshold `= 3% × sqrt(calendar_days_since_prev_session)`, or simply suppress `T_GAP` on the first session after a break of >2 calendar days and let `T_MOVE` handle it.
- **[M2]** Schedule the daily job on **every weekday** and have it exit cleanly with `status = SKIPPED_NON_TRADING_DAY` when no IHSG bar exists. Do not encode the holiday calendar into Cloud Scheduler cron.

**Warning signs:**
- A `STALE_DATA` alert on a day that was a national holiday
- `T_GAP` firing on 5+ tickers simultaneously (that's a market event or a holiday, not 5 stock events)
- Any use of `pd.bdate_range`, `freq='B'`, or `timedelta(days=90)` in `engine/`
- Indicator values that shift when recomputed after a backfill

**Phase to address:** **M1** (calendar oracle, IHSG ingest), **M2** (gap scaling, job skip semantics).

---

### Pitfall 5: IDX's auto-rejection and price-band regime has changed five times since 2020 — historical volatility statistics span incompatible regimes

**What goes wrong:**

The blueprint's `T_MOVE` calibrates against a 60-day realized standard deviation, and M1 does a **5-year backfill**. That backfill spans at least five distinct volatility-truncation regimes:

| Period | Downside limit (ARB) | Upside limit (ARA) | Note |
|---|---|---|---|
| pre-Mar 2020 | symmetric 35/25/20 by price band | 35/25/20 | Baseline |
| Mar 2020 – Jun 2023 | **asymmetric 7%** (COVID emergency) | 35/25/20 | Downside truncated at 7% |
| 5 Jun 2023 | 15% (phase I normalisation) | 35/25/20 | |
| 4 Sep 2023 | **symmetric restored** 35/25/20 | 35/25/20 | |
| 8 Apr 2025 | **15% flat, all price bands** (tariff shock) | 35/25/20 | Asymmetric again; trading halt threshold also raised to −8% IHSG (30 min), −15% (further 30 min), −20% (suspend) |
| Q3 2026 (targeted) | FCA-board revision in rule-making; ARA on the monitoring board proposed at 35/25/20, three listing criteria proposed for removal | | **Not final** |

Bands are also **price-dependent**: 35% for roughly Rp 50–200, 25% for >Rp 200–5,000, 20% for >Rp 5,000. A stock that crosses Rp 200 changes its own volatility ceiling.

Consequences:
- Downside realized vol computed over 2020–2023 is *structurally* understated relative to upside. Any symmetric volatility measure (`stdev(ret_60d)`, `realized_vol60`, ATR) is regime-contaminated.
- A `T_MOVE` threshold tuned on that history will be systematically too tight on the downside and too loose on the upside.
- The blueprint's §13.7 "backtest the trigger set against 3 years of history" is **not valid** without regime segmentation. Backtesting `T_MOVE` across 2020–2026 measures the regulator's policy history as much as the stock's behaviour.
- A limit-down day is a *censored observation*, not a return. Consecutive ARB days (common on IDX distressed names) look like a slow decline in the data and like a crash in reality.

**Why it happens:**
Because "5 years of daily returns" feels like a homogeneous sample. It isn't. And because these rules are announced in Indonesian in BEI circulars, not in any data vendor's metadata.

**How to avoid:**
- **[M1]** Store the ARA/ARB regime as a macro series or a small `price_band_regime` table keyed by date. It is ~6 rows. Doing this once means every future analysis can segment.
- **[M1]** Compute and store a `limit_hit` boolean per bar: `close == prev_close × (1 ± band(prev_close, date))` within tick tolerance. Exclude limit-hit days from volatility estimation, or use a censored estimator. At minimum, expose the count.
- **[M2]** Do **not** derive `T_MOVE`'s `stdev(ret_60d)` from data older than **September 2023** without a regime adjustment. Prefer computing baseline volatility from the most recent homogeneous regime only.
- **[M2]** Add an explicit trigger for consecutive limit moves — 2+ consecutive ARB days is a materially different event from a −15% single day and should always escalate.
- **[Deferred / M4+]** Any trigger-threshold backtest must segment by regime and report per-regime results separately. Flag this now so the future backtest isn't built naively.
- **[Operational, all phases]** Put "re-check IDX ARA/ARB/FCA rules" on a quarterly calendar reminder. The Q3 2026 revision is in rule-making *right now* and will change the FCA board's mechanics.

**Warning signs:**
- Volatility for a stock that dropped below Rp 200 halving overnight
- `T_MOVE` firing far less often on down days than up days across the book
- Any threshold constant in `engine/` with no comment naming the regime it was fitted on

**Phase to address:** **M1** (regime table, limit-hit flag), **M2** (threshold sourcing), flag for deferred backtest work.

---

### Pitfall 6: Full Call Auction / Papan Pemantauan Khusus stocks produce prices that are not comparable to normal prices

**What goes wrong:**

Since March 2024 IDX operates a **Papan Pemantauan Khusus** (special monitoring board). Stocks on it fall into two treatments:

- **Continuous (hybrid)**: traded continuously, **10% auto-rejection**, minimum price **Rp 50**
- **Full Call Auction (FCA)**: **5 call auction sessions per day**, **10% auto-rejection**, minimum price **Rp 1**

Everything about FCA breaks the assumptions the indicator set is built on:

1. **The price floor drops from Rp 50 to Rp 1.** A stock entering FCA can now legally fall 98% below the old floor. Its historical price series was floor-constrained; its future one is not. Any mean-reversion or support/resistance logic derived from the Rp 50 floor is invalid.
2. **The auto-rejection band collapses to 10%** — a completely different volatility ceiling from the 20/25/35% main-board bands. Same corruption class as Pitfall 5, but it can happen to *your* stock overnight.
3. **"Close" is an auction clearing price**, not the last continuous trade. Open/High/Low are derived from at most 5 discrete price points. `atr14` on a 5-print day is a fiction. `frequency` (trade count) becomes the only meaningful liquidity measure — and it's the one free data doesn't have (Pitfall 3).
4. **Tick size and price fractions change behaviour** below Rp 200 (`fraksi harga` Rp 1), so at Rp 3 a single tick is a 33% move. Percentage-based triggers on sub-Rp-10 stocks are meaningless.
5. **Entering the monitoring board is itself the material event** — far more informative than any price signal, and it is a `ticker_flags` change, i.e. a `T_FLAG` always-escalates trigger. That routing is correct in the blueprint; the risk is that the *price* triggers drown it in noise.

The blueprint's §7.3 already blocks *entry* on FCA/special-notation. It does not say what happens to an existing position when the flag appears — which is the case that actually matters.

**Why it happens:**
Because the board assignment is metadata that no free price feed carries. yfinance will happily serve you `.JK` bars for an FCA stock with no indication that the microstructure changed.

**How to avoid:**
- **[M1]** `ticker_flags` ETL must capture `full_call_auction` and `special_notation` as **daily state with history**, not current state. The schema already keys on `(ticker, ts)` — good. Scrape IDX's Papan Pemantauan Khusus list and the Notasi Khusus list daily.
- **[M1]** When `full_call_auction = TRUE`, mark the bar's `source` or add a `microstructure` field. Indicators computed on FCA bars must be flagged `data_confidence: LOW` in every artifact.
- **[M2]** On `T_FLAG` where FCA turns on for a **held** position: escalate to a mandatory review, suppress all price/technical triggers for that ticker, and force a data-gaps entry in the thesis file. Do not let the system continue emitting RSI readings on a call-auction stock.
- **[M2]** Suppress percentage-based triggers entirely for `close < Rp 20` (tick granularity dominates).
- **[M1]** Track the **17 special notation letter codes** as a parsed set, not a free-text string. Codes such as `B` (bankruptcy/PKPU petition), `M` (PKPU), `C` (material litigation), `Q` (regulator restriction on business activity), `Y` (no AGM within 6 months of fiscal year end) carry very different severity. A single `TEXT` column that stores `"BMY"` and is never decomposed is a flag system that nobody acts on.

**Warning signs:**
- A held ticker whose daily bar count of distinct prices drops to ≤5
- `special_notation` non-null but no trigger ever fired
- Price below Rp 50 on something you believe is main-board

**Phase to address:** **M1** (flag ETL with history, code parsing), **M2** (suppression + escalation semantics).

---

### Pitfall 7: Running for months without a falsification loop turns the system into a confidence generator **[NO-FEEDBACK]**

**What goes wrong:**

M5 is deferred. That means M0–M3 will run for months producing dated, well-formatted, confident analysis with **no mechanism that can ever say "that was wrong."** The blueprint's own §12.3 marks the feedback loop *never drop*, and PROJECT.md correctly names the consequence. What the literature adds is that the damage is not merely "you learn nothing" — it is *actively negative*:

- **Hindsight bias is measurable and large.** Tetlock's work on expert political judgment found experts asked to recall their own prior forecasts about the fall of the Soviet Union reported, on average, **31% higher confidence than they had actually stated**. Without a written, timestamped, immutable record, your memory of what the system predicted will drift toward what happened. Six months of ungraded operation does not produce neutral data; it produces a *false* memory of a system that was mostly right.
- **The "wrong-side-of-maybe" fallacy.** Vague or unfalsifiable predictions ("constructive," "attractive risk/reward") are always interpreted favourably after the fact. A prediction without a pre-committed `horizon_days`, `ref_price`, and success criterion is not gradeable even retrospectively.
- **Feedback must be timely to produce learning at all.** The Good Judgment Project result is that ambiguous or slow feedback yields little calibration improvement. A 12-month gap before the first calibration report means 12 months of *practice without feedback*, which the forecasting literature says entrenches rather than corrects.
- **Compounding with automation bias** (Pitfall 10): trust in an automated system grows with exposure and *decays only on visible failure*. With no grading, there are no visible failures. Trust rises monotonically for a year regardless of actual quality. This is the worst possible trust trajectory.

**Why it happens:**
Because grading has no immediate payoff and the ledger looks like bookkeeping. It is deferred every time.

**How to avoid — the cheap partial version to pull forward:**

The expensive part of M5 is the *reflection agent* and the *calibration report*. The cheap part is **capture**, and capture is worthless if started late because the data must be prospective. Pull these forward:

| Pull into | What | Why it's cheap |
|---|---|---|
| **M0** | `predictions.jsonl` exists, append-only, one row per current holding, honestly backdated. **Already in M0 scope — treat it as the single non-negotiable M0 deliverable.** | It's a file |
| **M0** | Every row carries `made_at`, `ticker`, `rating`, `conviction`, `horizon_days`, `ref_price`, `matures_at`, `thesis_hash`. A row without `matures_at` and `ref_price` is not gradeable — enforce at write time. | Schema discipline, zero code |
| **M0** | Write down, in `policy/conviction-scale.md`, what conviction 1–5 *means as a probability*. "Conviction 4 = I expect this to work ~65% of the time." Without a probability mapping, Brier scores and calibration slope are uncomputable *forever*, including retrospectively. | One paragraph, permanently load-bearing |
| **M1** | **Auto-grading is nearly free once `ohlcv` and IHSG exist.** `raw_return`, `bench_return`, `alpha`, `hit` are four SQL expressions against a price table you're building anyway. Write the grader in M1 as a pure function even if nothing calls it yet. | ~50 lines |
| **M2** | A `matures_at <= today AND graded_at IS NULL` check in the daily engine that **writes the outcome automatically** and surfaces matured predictions in the daily brief. No LLM involved. This is the deterministic 80% of M5. | It is a WHERE clause and a report section |
| **M2** | Ship a `reports/scorecard.md` regenerated daily: raw counts of open/matured/hit/miss by conviction bucket. Ugly, no interpretation, no agent. | Template render |
| **Deferred (M5)** | Reflection agent, lessons extraction, rubric feedback, Brier/calibration-slope statistics with confidence intervals | This is the genuinely expensive part |

The distinction that matters: **grading is deterministic and belongs in the engine plane; learning from grades is judgment and belongs in M5.** The blueprint's four-plane architecture actually implies this split — the deferral should have been drawn along the plane boundary, not around the whole loop. Recommend re-scoping M5 to "reflection + calibration analysis only," with capture in M0 and mechanical grading in M1–M2.

**Additional guard while ungraded:**
- **[M0]** Put a standing banner at the top of every generated report: `UNCALIBRATED — this system has produced N predictions, 0 graded. Conviction scores carry no evidence.` Update N automatically. Remove it only when ≥30 predictions are graded. This is the cheapest possible counter to automation bias, and it costs one template line.
- **[M2]** Add `days_until_first_calibration_possible` to `STATUS.md`. Make the debt visible.

**Warning signs:**
- Any prediction row missing `matures_at`, `ref_price`, or `horizon_days`
- `predictions.jsonl` unchanged for >30 days while reports were produced (analysis happening outside the ledger)
- You find yourself describing the system as "pretty good" with no number behind it
- A rating change with no corresponding new prediction row

**Phase to address:** **M0** (capture schema + probability mapping + uncalibrated banner), **M1** (grader function), **M2** (auto-grade + scorecard). Reflection stays deferred.

---

### Pitfall 8: The daily brief increases trading frequency — the stated primary failure mode, and it is well-evidenced

**What goes wrong:**

This is the blueprint's §13.3 and PROJECT.md's "behavioural premise." The evidence base is stronger than the blueprint states and worth being concrete about:

- **Barber & Odean, "All That Glitters" (2008):** individual investors are net buyers of attention-grabbing stocks — stocks in the news, stocks with abnormally high trading volume, and stocks with extreme one-day returns. **A daily brief that surfaces exactly these three things is, structurally, an attention-generating machine.** Note that `T_ANNOUNCE`, `T_VOLUME`, and `T_MOVE` are literally the three attention proxies from that paper.
- **Barber & Odean, "Trading Is Hazardous to Your Wealth":** the most active traders underperform the least active; stocks individuals buy subsequently underperform stocks they sell.
- **Barber et al., "Attention-Induced Trading and Returns: Evidence from Robinhood Users" (Journal of Finance, 2022):** intense herding into attention-grabbing stocks forecasts **average 20-day abnormal returns of −4.7%** for the most-bought names. This is the quantified cost of an attention feed.

The mechanism is not that the brief gives bad advice. It is that **producing a daily artifact creates a daily decision point where none existed.** A thesis that would have been held for three years gets re-litigated 250 times a year. Each re-litigation has a non-zero probability of producing an action, and those probabilities compound.

**[NO-FEEDBACK] interaction:** with M5 deferred, turnover has no measured cost. Every trade feels justified because nothing computes what the untraded counterfactual would have returned. The §14.4 turnover KPI is trackable from M0 (it's your broker statement), but its *consequence* — did trading help? — is not measurable until grading exists.

**Why it happens:**
Because a system that produces nothing feels broken, and the operator (who built it) wants to see it work. The pressure to make the brief "useful" is a pressure to make it noisier.

**How to avoid:**
- **[M0]** Write the turnover ceiling into `IPS.md` as a **hard number with a pre-committed response**: "if trailing-12m turnover exceeds 40%, no new position may be opened until it falls below 30%." A KPI you merely observe is not a control.
- **[M0]** Pre-commit a **minimum holding period** in the IPS (e.g. 90 days) with an explicit override log. The §14.4 "positions held >12 months > 50%" target is downstream of this.
- **[M2]** Implement the §13.3 hard rule literally in the engine: **no action recommendation on a position reviewed within the last 5 trading days unless an always-escalates trigger fired.** This must be engine-enforced, not prompt-enforced — an LLM instruction is a suggestion.
- **[M2]** **Make quiet days genuinely quiet.** On a NO CHANGE day, write `reports/daily/DATE.md` but **do not notify**. The blueprint's §13.7 mentions WhatsApp delivery — deliver only on action days. A daily ping trains you to check daily; that *is* the attention mechanism.
- **[M2]** Ship the **quiet-day-rate KPI (>80%) as a build-time assertion during backtest/dry-run**, before the LLM tier is wired. If the deterministic trigger set fires on >20% of ticker-days in a 1-year replay, the thresholds are wrong and no amount of LLM filtering downstream will fix it. Tune thresholds against the quiet-day target *first*.
- **[M2]** Rank the brief by **thesis-invalidation relevance**, not by price move. The daily brief should lead with "what would make me wrong" checks, not with what moved. Structure the report so the largest mover is *not* the first thing you see.
- **[M3]** Cap action items per brief at 2. If more fire, the report says "5 triggers, thresholds may be miscalibrated" and escalates the *system*, not the positions.

**Warning signs:**
- Quiet-day rate below 80% (§14.2 target)
- More than 2 action items in a brief, more than once a month
- You open the brief before the market has any reason to have changed anything
- Trades whose event-log rationale cites a trigger rather than a thesis change
- Escalation rate above 20% (§14.2)

**Phase to address:** **M0** (IPS hard limits, minimum holding period), **M2** (engine-enforced cooldown, quiet delivery, threshold tuning against quiet-day rate), **M3** (action-item cap).

---

### Pitfall 9: Correlated agent error, and the fact that debate does not reliably fix it

**What goes wrong:**

The blueprint's §13.1 is correct and the 2025–2026 literature has, if anything, sharpened it. Verified findings:

- **Debate does not reliably improve decision quality.** A 2026 survey of LLM-based financial multi-agent systems ("Toward Reliable Evaluation of LLM-Based Financial Multi-Agent Systems: Taxonomy, Coordination Primacy, and Cost Awareness," arXiv 2603.27539) finds that debate mechanisms *do not reliably improve* outcomes; many configurations produce **worse** results than a single agent, because debate amplifies shared errors rather than correcting them. It also finds **cost-per-decision typically worsens substantially** in multi-agent setups without proportional performance gain, and identifies "coordination primacy" — how agents coordinate matters more than how good the individual agents are.
- **Deliberation degrades facts.** "The Deliberative Illusion: Diagnosing Factual Attrition and Stance Homogenization in Multi-Agent LLM Deliberation" (arXiv 2606.03032) finds that agents *progressively lose factual content across debate rounds* while *converging in stance*. Deliberation produces the appearance of improved reasoning while reducing factual accuracy and viewpoint diversity. Prompt-based mitigations (fact-tracking instructions, perspective-preservation protocols, structured formats) improved fact retention only **modestly** and did not prevent homogenization.
- **Sycophancy is a mechanism, not a nuisance.** Documented patterns include early convergence (agreeing before the argument is made), **confidence mimicry** (following the peer who sounds most certain), language mirroring, and conflict avoidance. Agents converge through *social dynamics*, not through independent evaluation of evidence. Multiple 2025–2026 papers (arXiv 2509.23055, 2604.02668) find sycophancy *propagates* through multi-agent systems.
- **Heterogeneity helps, but has a price.** "Heterogeneous LLM Debate Under Adversarial Peers" (arXiv 2606.19826) finds mixing model families outperforms homogeneous debate. This is the one mitigation with real evidence behind it — and it is exactly §13.1's "run R2 on a different model family," and §13.7's future improvement. It is *not* free: it means a second vendor, second key, second cost line, and different tool-calling behaviour.

**On the blueprint's §13.6 claim** — "there is no published evidence that multi-agent debate improves live returns over one well-prompted agent with good data": **verified, and the situation is worse than stated.** The dominant methodological criticism of TradingAgents-class results is *training-data contamination*: LLMs are pretrained on the very windows they are "predicting," so look-ahead is baked into the weights and cannot be removed by prompt-level date filtering. Papers in 2026 have built explicit benchmarks for exactly this (arXiv 2601.13770 on point-in-time look-ahead bias; arXiv 2605.24564 on mitigating it). Reported findings include that most LLM-based trading agents **fail to outperform buy-and-hold** on genuinely out-of-sample post-training windows. §13.6 should be strengthened from "no published evidence of improvement" to "**published backtest results in this class are not credible as evidence, by construction.**"

Implication for this project: adopting the debate structure for *reasoning discipline* is defensible. Adopting it expecting return improvement is not. And it means M4's cost should be judged against reasoning-quality benefits only.

**Why it happens:**
Because agreement between agents feels like corroboration. It is the single most seductive property of a multi-agent system and it is an illusion when the agents share a base model, a system prompt lineage, and a data feed.

**How to avoid:**
- **[M3, cheap, do it now]** The blueprint's two hard rules (analysts may not rate; researchers may not introduce facts) are the highest-leverage mitigations available and they cost nothing. **Enforce them in CI, not in prompts.** A regex/schema check on A-tier artifacts for rating language ("BUY", "attractive", "undervalued", "overvalued", "compelling", "cheap", "expensive", target prices) that **fails the build**. Prompt-level constraints are violated silently; schema checks are not.
- **[M3]** Enforce citation structurally: every claim in an R-tier artifact must carry `[file:line]` pointing at an A-tier artifact committed in the same run, and CI must **resolve the reference and verify the cited line contains the cited number**. Citation *presence* checking is what fails; citation *resolution* is what works. See Pitfall 11.
- **[M3]** Log a **debate divergence metric from the first debate run**, per §13.1: fraction of runs where R1 and R2 reach materially different conclusions. Target: if convergence >70%, isolation is leaking. Also log per-round stance change — the deliberative-illusion result says convergence happens *across rounds*, so measure round-1 vs round-N stance, not just final agreement.
- **[M3]** Log **fact retention**: count distinct numeric claims in A-tier artifacts vs. count that survive into R3's synthesis. Factual attrition is measurable and the literature says it will be present.
- **[Deferred / M4]** Different model family for R2. Given it is the one evidence-backed mitigation, this should be *the* justification for M4 existing, and it should be in M4's definition of done rather than in §13.7's "future improvements."
- **[M3]** **Treat agreement as weak evidence, explicitly in the rubric.** R3's prompt should require it to state *what would have made R2 right* — a written counterfactual — rather than reporting a vote.
- **[M0]** Write into `policy/` the standing note: "N agents agreeing is one model's prior restated N times." Put it in D3's context permanently.

**Warning signs:**
- R1/R2 convergence above 70%
- R2's bear case citing only findings that R1 also cited
- R3 syntheses that read as summaries rather than adjudications
- Conviction scores clustering at 3–4 (the model hedging, not the market being ambiguous)
- Numeric claims present in R3 that appear in no A-tier artifact

**Phase to address:** **M3** (CI-enforced hard rules, citation resolution, divergence + attrition metrics). Model heterogeneity is a **deferred-milestone (M4)** concern and should be the headline justification for M4.

---

### Pitfall 10: Automation bias — trust in the system rises with exposure and falls only on visible failure **[NO-FEEDBACK]**

**What goes wrong:**

Automation bias is the documented tendency to over-weight automated recommendations, reduce independent verification, and inherit system errors — strongest in high-stakes and cognitively demanding tasks, and amplified by authority cues (formatting, confidence, structure). Automation-induced complacency additionally produces *insufficient monitoring* of the automation's own output, and prolonged reliance produces skill degradation.

Every design choice in this blueprint that makes the output *better* also makes this *worse*: structured schemas, cited evidence, conviction scores, a formal decision trail, an agent named "Risk Officer" with a VETO. The system is engineered to look authoritative. That is correct for reasoning discipline and dangerous for trust calibration.

The interaction with the deferred feedback loop is the real problem: **trust decays only on visible failure, and with no grading there are no visible failures.** After 9 months of unbroken, well-formatted operation, the operator's trust will be high and entirely unearned.

**Why it happens:**
Because it feels like the opposite of a risk — "I built it, I know its limits." Familiarity is one of the documented amplifiers of over-reliance, not a protection against it.

**How to avoid:**
- **[M0]** `data_confidence` must be **prominent, not buried.** A finding derived from `close × volume` on a call-auction stock must say so at the top of the artifact, not in a §Data gaps footer.
- **[M0]** The `UNCALIBRATED` banner from Pitfall 7.
- **[M2]** Ship a **"what the system cannot see" section in every report**, populated deterministically from what's missing: no foreign flow (A3 unbuildable on free data), no analyst consensus (§13.6), no ownership data (KSEI), no intraday, no dividend-adjusted total return. Static text, generated automatically. This is the operator-facing counterpart to §5.2's `## Data gaps`.
- **[M2]** **A deliberate disagreement ritual.** Before acting on any action item, write one sentence in the event log: "the case against this is ___." One sentence, mandatory, enforced by the frontmatter schema in CI. The automation-bias literature is consistent that forcing explicit consideration of the alternative is one of the few effective interventions.
- **[M3]** Never let an agent express certainty it hasn't earned. Ban hedged-confident language in rubrics ("clearly", "obviously", "strongly suggests") the same way §8.2 bans rating language, and check it in CI.
- **[Deferred/M5]** D3's prompt including realized calibration (§13.3) is the real fix. Until then it is not available — which is precisely why the interim guards above matter.

**Warning signs:**
- You act on an action item without reading the underlying A-tier artifacts
- Report read rate (§14.2) high but time-on-report falling
- You cannot state, unprompted, what the system's last three misses were
- Overrides (§14.4) at zero — you never disagree with it, which is not a sign of a good system

**Phase to address:** **M0** (banner, confidence prominence), **M2** (blind-spots section, disagreement ritual), **M3** (language constraints). Full fix is deferred to M5.

---

### Pitfall 11: Hallucinated numbers survive citation enforcement, because presence-checking is not verification

**What goes wrong:**

The blueprint's HARD RULE 2 — researchers may not introduce facts, every claim must cite an A-tier artifact by file and line — is the right rule. The failure mode is in the *enforcement*, and it is well documented:

- Citation hallucination rates in deployed LLMs are measured at **11–57%** in commercial-model studies, with wide ranges across models and domains (19.9%–91.4% across 2023–2025 studies). "Cited but Not Verified" (arXiv 2605.06635) and HALLMARK (arXiv 2607.18360) both find that *citation verifiers themselves* have systematic failure modes.
- The specific finance failure is worse: FAITH-class benchmarks find top models at **95.6% accuracy on simple financial lookups collapsing to near 0% on multivariate calculations**. This is direct empirical support for the blueprint's "LLMs never compute numbers that code could compute" plane boundary — and a warning that the boundary will be crossed accidentally, because "compute" includes things that look like restatement: growth rates, margins, ratios, per-share figures, currency conversion, percentage-of-portfolio.
- The realistic hallucination in this system is not a fabricated citation to a nonexistent file. It is a **citation to a real artifact accompanied by a subtly wrong number** — a margin restated as 14.2% when the artifact says 12.4%, a figure in IDR bn read as IDR tn, a QoQ number quoted as YoY. A checker that verifies "the cited file exists and contains the cited line number" passes all of these.

**Why it happens:**
Because citation checking is easy to implement badly and the bad implementation looks like it works. Also because IDR magnitudes (juta / miliar / triliun, and financial statements presented in thousands) make order-of-magnitude errors uniquely easy on Indonesian filings.

**How to avoid:**
- **[M3]** **A-tier artifacts must emit numbers as structured data, not prose.** Every finding gets a machine-readable block: `{metric, value, unit, period, source_ref}`. R-tier claims reference those by ID.
- **[M3]** CI check that **resolves** each R-tier numeric claim: extract the number, look up the referenced A-tier finding ID, assert numeric equality within tolerance. Fail the build on mismatch. This is a ~100-line check and it converts the single most common hallucination vector into a build error.
- **[M3]** CI check that **every number appearing anywhere in an R-tier or D-tier artifact** has a resolvable reference. Any bare numeral without a citation is a violation. Aggressive, and correct — R-tier agents have no business emitting uncited digits.
- **[M1]** Normalise all currency at ingest to plain IDR units and store the unit explicitly. Never let an agent see a number whose unit is ambiguous. Add a magnitude sanity check on financials (market cap, revenue) against the price × shares outstanding.
- **[M3]** Cap generated report length. Longer output correlates with more uncited assertion, and §14.2's "report read rate > 90%" implicitly requires brevity anyway.

**Warning signs:**
- Any numeral in an R-tier artifact without an adjacent reference
- A number in the daily brief you cannot trace to a database row in under 30 seconds
- Order-of-magnitude oddities (a mid-cap with "IDR 400 revenue")

**Phase to address:** **M3** (structured findings + resolving citation check), **M1** (unit normalisation).

---

### Pitfall 12: Silent scheduled-job failure and alert fatigue — the system stops working and nobody notices

**What goes wrong:**

The blueprint's §13.4 names this and prescribes `run_log` + `STATUS.md` heartbeat + "alert if no daily brief by 19:00 WIB." Correct. Three refinements that solo automation projects consistently get wrong *(this section is reasoned inference from operational practice, not literature — marked LOW-MEDIUM confidence)*:

1. **A heartbeat that the failing system writes is not a heartbeat.** If the job fails to start (bad IAM, expired token, quota, scheduler misconfiguration, container image pull failure), it writes nothing — including no failure. The only reliable pattern is an **external dead-man's switch**: the job pings an outside service on success, and *that service* alerts on absence. Free tools exist (healthchecks.io-class). This inverts the failure mode from "alert if something bad happens" to "alert if nothing good happens," which is the only version that survives total failure.

2. **Partial success is the dangerous state, not failure.** The daily job that ingests 11 of 14 tickers and writes a normal-looking brief is worse than one that crashes. `run_log.status = PARTIAL` exists in the schema — the pitfall is treating PARTIAL as acceptable. It should be **as loud as FAILED**, and the daily brief must state coverage explicitly (`14/14 tickers, 14/14 fresh`) in its header on every run, including quiet days. A brief that silently covers fewer tickers is exactly the "you'll believe a review happened" failure the blueprint warns about for unpersisted analysis.

3. **Alert fatigue is a design failure, not a discipline failure.** The IPS-limits decision in PROJECT.md (grandfathered exceptions so the risk checker doesn't fire every run) shows the right instinct — apply it to *every* alerting surface. Budget: **≤1 alert per week in steady state.** If `STALE_DATA` fires weekly because yfinance rate-limits (Pitfall 13), you will stop reading `STALE_DATA`, and it is the alert that guards Pitfall 1.

**Additional solo-operator killers:**
- **Credential expiry.** GitHub PATs expire; GCP service account keys rotate; Anthropic keys get regenerated. Set calendar reminders *before* expiry and prefer non-expiring auth (deploy keys, workload identity) where possible.
- **The cost of a system you stop reading.** §14.2's "report read rate > 90%" is the real health metric, and it's unmeasurable automatically. Proxy it: require a manual `reviewed: YYYY-MM-DD` bump in `STATUS.md` weekly. If it goes stale for 3 weeks, the system is dead regardless of what the pipeline success rate says.
- **Vacation / illness.** A system that requires daily attention will break on the first two-week absence. Design the brief to be *catchable-up-on*: a weekly digest of unread action items, and `T_STALE` doing exactly its job.

**How to avoid:**
- **[M2]** External dead-man's switch pinged on job success. Alert channel must be one you actually read (WhatsApp/Telegram, not email).
- **[M2]** `PARTIAL` treated as failure; coverage line in every brief header.
- **[M2]** Alert budget of ≤1/week, reviewed monthly. Any alert that fires more often gets its threshold changed or gets deleted — never ignored.
- **[M2]** `STATUS.md` includes: last successful run, ticker coverage, days since last human review, open predictions count, days until first calibration is possible, current token spend vs budget.
- **[M0]** A written runbook in `infra/` covering: how to re-run a failed day, how to backfill, how to rotate each credential, what to check first. Written *when you build it*, because you will need it in month 8 when you've forgotten everything.

**Warning signs:**
- Any alert you've muted, filtered, or stopped reading
- `PARTIAL` runs that you've never investigated
- `STATUS.md` heartbeat stale
- More than 3 days between the last commit by the scheduler and today

**Phase to address:** **M2.**

---

### Pitfall 13: Free-tier data source decay — Yahoo blocking and IDX site changes **[FREE-TIER]**

**What goes wrong:**

Both free sources are actively hostile to automation and neither offers any stability contract.

**yfinance:** Yahoo retired its public API in 2017; yfinance calls internal endpoints. Since roughly April 2025 Yahoo has materially tightened rate limiting — widespread `YFRateLimitError: Too Many Requests` reports (yfinance issues #2125, #2422, #2518, discussion #2431), persisting across version bumps (0.2.57, 0.2.61) and across `curl_cffi` browser-impersonation workarounds. IP blocks reported lasting **longer than 24 hours**. Yahoo's ToS prohibits automated access without written permission; the 2022 *hiQ v. LinkedIn* ruling means scraping public data isn't automatically a CFAA violation, but it does not override contract terms. Personal, non-redistributive research use is low enforcement risk — **redistribution is where the risk becomes real**, which aligns with this project's no-distribution constraint.

**IDX site:** community scrapers report needing `curl_cffi` browser emulation to reach idx.co.id endpoints — i.e. there is bot detection. IDX also restructures its site and changes announcement URL patterns. §13.2's mitigation (content-hash monitoring, alert if zero announcements in 3 trading days) is right but incomplete: the more likely failure is *partial* — one category stops parsing while others keep flowing, so the count is non-zero and the alert never fires.

**How to avoid:**
- **[M1]** Cache aggressively and fetch incrementally. After the 5-year backfill, the daily delta is ~14 rows. Never re-download history casually. Consider `yfinance-cache` or a local parquet/DB-first read path so a Yahoo outage degrades to "yesterday's data + a stale flag" rather than a hard failure.
- **[M1]** Backfill once, slowly, with long sleeps, and **treat the backfill as an irreplaceable asset**: back it up outside the database (a compressed parquet in GCS). If Yahoo blocks you permanently you cannot re-acquire 5 years of IDX history for free.
- **[M1]** Per-category announcement counters with per-category staleness alerts, not one global counter.
- **[M1]** Keep the ETL interface vendor-agnostic (already a PROJECT.md decision). Concretely: a `PriceSource` protocol with `get_ohlcv(ticker, start, end) -> DataFrame[raw OHLCV+value]`. Know your escape hatches in advance — **Sectors (sectors.app)** offers an IDX-focused API with free tier; a paid vendor is the eventual answer. Write down which one you'd switch to and what it costs, so the decision isn't made under outage pressure.
- **[M1]** Never make the LLM pipeline depend on a *live* fetch. The engine reads from TimescaleDB; ETL is a separate job. A Yahoo outage should degrade the brief, not kill it.
- **[Regulatory, M0]** Record in `policy/` the explicit position: data is used for single-user personal research, never redistributed, never resold, no derived data published. This is both the OJK position (Pitfall 15) and the ToS position, and writing it down once makes the constraint visible when you're later tempted to share a report.

**Warning signs:**
- Rising retry counts in `run_log`
- Announcement volume for a category dropping to zero while others continue
- Any `429` that resolves by "trying again tomorrow"
- Scraper code with hardcoded CSS selectors and no fallback

**Phase to address:** **M1.**

---

## Moderate Pitfalls

### Pitfall 14: Timezone handling — WIB, UTC+7, no DST, three places it bites

**What goes wrong:** Asia/Jakarta is UTC+7 with **no DST**, which makes people think it's safe and skip it. Three concrete bites:

1. **Scheduling.** Cloud Scheduler cron in UTC vs. Claude Routines entered in local time. 17:15 WIB = 10:15 UTC. Getting this wrong by 7 hours means the "after close" job runs before the open. Worse: a job set in a DST-observing timezone drifts twice a year against a market that doesn't.
2. **Date-keyed data.** `ohlcv.ts` is a `DATE`. yfinance daily bars come back with a timezone-aware index; naive `.date()` conversion after an implicit UTC localisation shifts Jakarta bars **back one day** (a 00:00 WIB timestamp is 17:00 UTC the previous day). This silently misaligns price data against announcement `published_at TIMESTAMPTZ`, corrupts `T_ANNOUNCE`'s "new since last run" logic, and makes `T_CA`'s "ex_date within 5 trading days" off by one.
3. **`published_at` and same-day announcements.** IDX disclosures posted after 17:15 WIB belong to the *next* trading session for decision purposes but carry today's date. Without an explicit session-assignment rule, an announcement can be processed twice or never.

**How to avoid:** **[M1]** Store all timestamps as `TIMESTAMPTZ` in UTC, derive `ts DATE` from an explicit `.tz_convert('Asia/Jakarta').date()` — never from a naive conversion. Add a test asserting a known IDX trading date maps to the right row. **[M1]** Define a `session_date(timestamp)` function encoding the 17:15 WIB cutoff and use it everywhere. **[M2]** Put the effective WIB timestamp in every report header. **[M2]** Never schedule anything requiring exact-minute firing (§10.2 already notes routine jitter).

**Phase:** M1.

---

### Pitfall 15: Regulatory — OJK, and the line is closer than §13.5 suggests

**What goes wrong:** §13.5's position is **substantially correct and now has newer, sharper regulation behind it.** Verified (MEDIUM confidence — from Indonesian financial press reporting, not from the POJK text itself; **verify against the actual regulation before relying on this**):

- **POJK 13/2025** governs securities firms (PPE/PED) engaging social-media influencers — written agreements required, influencers must hold appropriate licences.
- **POJK No. 6 Tahun 2026** regulates "penyampai informasi" (financial information providers) generally. Reporting indicates it requires an **investment advisor licence (izin penasihat investasi)** for anyone giving recommendations on capital-market products, requires disclosure of economic interests, prohibits misleading claims and guaranteed-return promises, and carries **administrative fines reported up to Rp 15 billion** (Art. 7(8)–(9)) for misleading information. Journalistic and academic-educational activity are reported as exempt.

Two things this changes relative to §13.5:
1. The regulated act is broader than "selling advice." It is *providing recommendations to others*, whether or not money changes hands. A free WhatsApp broadcast to friends, a public GitHub repo containing generated `reports/`, a Substack, a screenshot on X — all plausibly in scope.
2. **The GitHub repository is the sharp edge here.** This system's state *is* a git repo containing rated, conviction-scored recommendations. **A public repo is publication.** This is the most likely accidental violation in the entire project and it happens with one wrong click.

Also relevant: **IDX data licensing.** IDX operates commercial data licences (IDX Market Data, IDX Data Reference, redistributor agreements, General Terms of Use). Personal use of publicly-viewable website content is a different posture from redistribution, but any public repo containing scraped IDX data raises a licensing question in addition to the advice question.

**How to avoid:**
- **[M0, do first]** The repo is **private**. Verify it. Add a CI job that fails if the repo visibility is public — `gh repo view --json visibility` and assert `PRIVATE`. Two lines, prevents the worst outcome.
- **[M0]** No `reports/` content leaves the repo. No sharing, no screenshots with ratings visible, no "look what my system said."
- **[M0]** Write the position into `policy/` with the specific POJK references so future-you has the reasoning, not just the rule.
- **[M0]** If a public artifact is ever wanted, the compliant shape is **the tooling and the data plane without ratings** — §13.5's option (a). Design so ratings are separable (they already are: A-tier vs R/D-tier).
- **[Any phase]** Before any commercialisation, get Indonesian securities counsel. Verify POJK 6/2026's actual text, effective date, and scope — press summaries are not law.

**Phase:** **M0**, and it is a five-minute task with the largest downside avoided per minute in the project.

---

### Pitfall 16: Lot sizes, tick sizes, and position sizing that can't be executed

**What goes wrong:** IDX regular market trades in **lots of 100 shares** (changed from 500 on 6 January 2014 — so any pre-2014 volume/lot reasoning is on a different basis). Sub-100-share holdings are **odd lots** and **cannot be traded on the regular market at all** — only in the negotiated market, at negotiated prices, with far worse liquidity. Rights issues, bonus shares, and stock splits routinely *create* odd lots.

Concrete failures:
- A "size to 3.5% of portfolio" instruction produces a non-integer lot count. Rounding matters: on a Rp 9,000 stock, one lot is Rp 900,000, and on a small book the rounding error can be 0.5%+ of the position — enough to breach or falsely satisfy the §7.3 8% cap.
- Fills against the §7.3 liquidity rule (`≤ 20 × adtv20_idr ÷ 100`) must be expressed in lots, not shares or rupiah, or the rule can't be checked against a real order.
- `fraksi harga` (tick size) is price-banded: Rp 1 below Rp 200, Rp 2 for Rp 200–500, Rp 5 for Rp 500–2,000, Rp 10 for Rp 2,000–5,000, Rp 25 above Rp 5,000 *(band values vary across sources and have been revised — **verify against the current IDX Peraturan II-A before encoding**)*. A `stop` or `target` written at a non-tick price is unplaceable. D1 emitting `stop: 1247` on a stock with a Rp 5 tick produces a level that can never trade.
- The Rp 50 floor (main board) vs Rp 1 floor (FCA board) means a "buy zone" below Rp 50 is impossible on the main board.

**How to avoid:** **[M1]** A `round_to_tick(price, board)` and `shares_to_lots(shares)` utility with golden tests, used by the engine everywhere. **[M2]** Risk-limit checks operate on lots and produce lot-denominated outputs. **[M2]** CI validation on position frontmatter: `stop`, `targets[]`, and `buy_zone` bounds must all be valid tick prices for the current price band, and ≥ the applicable price floor. **[M2]** Flag any odd-lot holding in the portfolio explicitly — it is untradeable at the price you think.

**Phase:** M1 (utilities), M2 (validation).

---

### Pitfall 17: Ticker lifecycle — delistings, suspensions, survivorship bias, and identity changes

**What goes wrong:** IDX has been actively delisting: **10 stocks force-delisted on 21 July 2025** (MAMI, KPAS, JKSW, KRAH, HDTX, PRAS, KPAL, NIPS, FORZ, MYRX), with **~70 listed companies flagged as delisting candidates** as of end-2025 (suspended ≥6 months). Suspensions have no fixed duration.

Consequences:
- **Survivorship bias in any universe built from a current listing snapshot.** A 5-year backfill of today's tickers is not the market of 5 years ago. This poisons any future screener (M6) or trigger backtest far more than it poisons the current watchlist — but the *habit* of snapshotting universes starts now.
- **A suspended stock has no bars.** Not zero-volume bars — *no rows*. Every rolling window silently shortens, `T_STALE` may or may not fire, and `last_close` becomes indefinitely stale while the position value in the portfolio stays frozen at a price that no longer means anything. **The freshness check must distinguish "suspended" (expected, still dangerous) from "ETL broken" (unexpected).** Without the `ticker_flags` suspension data, these are indistinguishable — another reason the flags ETL is M1-critical.
- **Ticker identity is not stable.** Indonesian issuers change names and occasionally codes (mergers, restructurings). Whether IDX reuses retired 4-letter codes for new issuers is **unverified** — I could not find authoritative confirmation either way. Treat reuse as possible and design defensively: it costs almost nothing.
- yfinance will typically return *nothing* for a delisted `.JK` ticker rather than an error, so a delisting looks exactly like a network failure.

**How to avoid:** **[M1]** Store universe membership with `(ticker, first_seen, last_seen)` history rather than a current-state list. **[M1]** Introduce a stable internal `security_id` distinct from the display ticker, and record `(security_id, ticker, valid_from, valid_to)`. Cheap now, impossible to retrofit. **[M1]** Freshness check consults `ticker_flags.suspended` before alerting. **[M2]** A held position suspended for >5 trading days is an always-escalate event with a written note in the thesis. **[M2]** Portfolio valuation must mark suspended positions distinctly, not at last close.

**Phase:** M1 (identity + history), M2 (escalation).

---

### Pitfall 18: Thin liquidity makes technical indicators produce confident nonsense **[FREE-TIER]**

**What goes wrong:** On IDX small/mid caps, closing prices go stale for days — the "close" is the last trade, which may be one lot from three days ago. Concretely:

- **Zero realized volatility → `T_MOVE` becomes a hair trigger.** `T_MOVE` fires on `abs(ret_1d) > 1.5 × stdev(ret_60d)`. If a stock printed the same close for 40 of 60 days, `stdev(ret_60d)` collapses toward zero and *any* tick — a single Rp 1 move on a Rp 100 stock — fires the trigger. This is the mirror image of Pitfall 1's failure and equally silent.
- **`vol_ratio` explodes.** `volume > 2.5 × vol_ma20` fires trivially when `vol_ma20` is near zero. One retail lot becomes a "volume event."
- **RSI, stochastics, and OBV are undefined-ish** on flat series — RSI pins at 50 or oscillates wildly on rounding.
- **Bid-ask spreads on IDX small caps can exceed 5%**, so a "close" is not a price you could transact at. Any fair-value or target computed against it is fiction.
- Combined with Pitfall 3's derived-turnover problem, the liquidity gate that is supposed to catch exactly this is itself unreliable.

**How to avoid:** **[M1]** Compute `n_flat_days_60` (days where `close == prev_close`) and `n_zero_vol_60`. Expose both in the indicator payload. **[M2]** Apply a **volatility floor** in `T_MOVE`: `threshold = max(1.5 × stdev(ret_60d), 3%)`. Without a floor, this trigger is unusable on IDX. **[M2]** Apply a **volume floor** in `T_VOLUME`: require both `volume > 2.5 × vol_ma20` *and* `value > some absolute IDR minimum` (e.g. Rp 500m) — a ratio without a level is meaningless on thin names. **[M2]** Suppress `rsi14`/`stoch` triggers when `n_flat_days_60 > 15`. **[M1]** Set the IPS liquidity exclusion high enough that genuinely thin names never enter the watchlist — the cheapest fix by far is not covering them.

**Phase:** M1 (measurement), M2 (floors and suppression).

---

### Pitfall 19: Cost blowup from an ungated pipeline

**What goes wrong:** The 2026 financial multi-agent survey explicitly flags cost-per-decision worsening substantially in multi-agent setups. The blueprint's §12.4 sets a monthly budget and gates P3 on spend, which is right. Failure modes that get past that:

- **Retry storms.** A pipeline that retries on tool failure, with 11 agents, each retrying 3×, on a day when `idx-data` is flaky. Nothing crashes; the bill triples.
- **Context growth.** Agents that read "all A-tier artifacts" grow monotonically as `analysis/` accumulates. A design that costs $0.40/run in month 1 costs $4/run in month 12 with no code change.
- **A trigger threshold change quietly changing the escalation rate.** If the quiet-day rate drops from 85% to 50%, LLM cost roughly triples. §14.2's escalation-rate KPI exists for this — it must be *enforced*, not just tracked.
- **Debugging loops.** Interactive iteration on prompts against real data is where solo projects actually burn budget, and it's invisible to a pipeline-level budget check.

**How to avoid:** **[M3]** Hard budget check **before** any LLM pipeline starts, reading actual spend, not estimated. Abort, don't warn. **[M3]** Per-run token ceiling in addition to the monthly one — a single run that exceeds N tokens aborts and logs. `run_log` already has `tokens_in`/`tokens_out`; use them as a circuit breaker, not just telemetry. **[M3]** Cap agent input: A-tier agents read a bounded window (last N artifacts / last 90 days), never "everything." **[M3]** Retry budget shared across the whole run, not per-agent. **[M2]** Make the quiet-day rate a *gate*: if the trigger set fires on >30% of ticker-days over a trailing month, the pipeline refuses to escalate and files a `THRESHOLDS_MISCALIBRATED` report instead. **[M0]** Declare the budget in `IPS.md` with a specific number, per §12.4.

**Phase:** M2 (escalation gate), M3 (budget circuit breakers).

---

### Pitfall 20: Git-as-database — conflicts, bloat, secrets, and rewritten history

**What goes wrong:** *(MEDIUM confidence — reasoned from the architecture plus general git operational practice.)*

1. **Concurrent writers.** Claude Routines run from a **fresh clone** (§10.2). You are simultaneously editing `positions/*.md` in your editor and pushing. The routine's clone is stale from the moment it's taken. §13.4's "serialize journal writes behind a lock; fail loudly" is right but incomplete: the lock protects against *concurrent* writes, not against a routine pushing a change based on a thesis you edited 20 minutes ago. The dangerous case is a **semantic** conflict that git merges cleanly — the routine appends to `## Event log` while you rewrote `## Thesis`; git merges both; the event log entry now references a thesis that no longer exists.
   - **Fix [M2]:** the journal MCP reads the position file, records its blob SHA, and on write asserts the SHA is unchanged (optimistic concurrency). Mismatch = abort and alert, never merge. This is the same `thesis_hash` mechanism already in the `predictions` schema — reuse it. Also: prefer **append-only, separate files** for machine writes (`analysis/<date>/<ticker>.md`) over in-place edits of human-owned files. Machine and human should not write the same file.

2. **Bloat and clone time.** Fresh-clone-per-run means clone cost is paid on **every routine execution**. Daily reports + daily analysis artifacts + a growing predictions ledger over 3 years is thousands of small files — manageable. What kills it is **binaries**: announcement PDFs, chart images, CSV dumps of price data. The blueprint correctly puts PDFs in GCS (`body_path`). Hold that line absolutely — git has no delete.
   - **Fix [M0]:** `.gitignore` and a CI check rejecting any file >1 MB and any `.pdf`/`.png`/`.csv`/`.parquet` under version control. **[M2]** shallow clone (`--depth 1`) for routines. **[M2]** annual `reports/daily/` archival into a yearly tarball in GCS, keeping the repo's working tree small.

3. **Secrets.** GCP keys, GitHub PAT, Anthropic key, DB password — and the journal MCP itself has write access to the repo. A committed secret in a *private* repo is still a secret in history forever, and rotation is the only remedy.
   - **Fix [M0]:** secret scanning in CI (gitleaks/trufflehog), pre-commit hook, `.env` in `.gitignore` from commit 1, all secrets in GCP Secret Manager per §11.

4. **History rewriting.** The audit trail *is* the product ("a thesis change should be readable as a commit"). Any `push --force`, rebase of pushed history, or squash destroys the evidence that gives `thesis_hash` meaning — and silently invalidates every `thesis_hash` in `predictions`, because the blob SHA no longer resolves.
   - **Fix [M0]:** branch protection on `main` disallowing force-push. **[M2]** a CI check that every `thesis_hash` in the predictions ledger resolves to a real blob (`git cat-file -e`). If it doesn't, history was rewritten and the ledger is compromised — the *only* way to detect this after the fact.

5. **Commit hygiene.** Machine commits must be identifiable (`[bot]` author, structured message with pipeline + date + tickers) or `git log` becomes unreadable and the "diff history is the feature" claim stops being true.

**Phase:** M0 (gitignore, secret scanning, branch protection, private-repo check), M2 (optimistic concurrency, hash resolution check, archival).

---

## Technical Debt Patterns

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|---|---|---|---|
| Store yfinance's adjusted `close` as `close` | One less column, "adjusted is more correct" | Every historical row mutates over time; golden tests become unstable; rights issues undetectable; price-band logic breaks | **Never** |
| `value = close × volume` without provenance marking | `adtv20_idr` computes today | A hard risk gate silently runs on a proxy; you'll trust it | Only with `source='DERIVED'` and a fail-closed rule at the limit |
| Weekday-based trading calendar | Skip building a calendar | Every rolling window wrong by up to 25% in Ramadan/Lebaran quarters; false `T_GAP` clusters | **Never** — the IHSG-row rule is 5 lines |
| Skip `frequency` (trade count) because free data lacks it | Nothing to build | Best thin-liquidity signal permanently absent; ADTV alone can't distinguish 1 block trade from 200 trades | Acceptable in M1 **if** IDX daily-recap scraping is on the M2 backlog |
| CA replay test runs weekly per §10.4 | Faster CI | Ship a broken adjuster, discover it 6 days later after it has written corrupt indicators | **Never** — run on every `engine/` push |
| `special_notation` as an unparsed `TEXT` blob | Simple ETL | 17 codes with very different severity collapse to a string nobody reads; the flag system becomes decorative | Acceptable only for M1 ingest if M2 parses it |
| `corporate_actions.ratio` as free-text `"5:2"` | Matches source format | The rights adjustment can't be computed; the most important field in the CA table is unusable | Store text *and* parsed `(n_old, n_new)` integers |
| Defer prediction *capture* along with prediction *grading* | Feels consistent | Data is prospective-only; you can never recover months you didn't log | **Never** — capture is a file, grading is a feature |
| Prompt-level enforcement of "analysts may not rate" | No CI to write | Violated silently and invisibly; the anchoring cascade the rule exists to prevent happens anyway | **Never** — it's a regex |
| Citation *presence* check instead of *resolution* | Trivial to implement | Passes exactly the hallucination it was built to catch (real file, wrong number) | Acceptable as a first pass in M3 if resolution lands in the same milestone |
| Public GitHub repo "it's just personal research" | Free CI minutes, easy sharing | Publication of investment recommendations; OJK licensing exposure; IDX data licensing exposure | **Never** |
| Hardcoded ARA/ARB thresholds | Simple | Wrong within a quarter (Q3 2026 revision is in rule-making now) | Only with a dated regime table and a quarterly review reminder |
| Skip `security_id`, key everything on ticker | One less join | Ticker changes and possible code reuse silently merge two different companies' histories | Acceptable only if you never keep data past a delisting — you will |

---

## Integration Gotchas

| Integration | Common Mistake | Correct Approach |
|---|---|---|
| **yfinance** | Rely on default `auto_adjust` (True since 0.2.51); treat `Adj Close` as authoritative; unpinned version | `auto_adjust=False, actions=True`; store raw; pin version; treat adjustment as your own responsibility |
| **yfinance** | Loop over tickers with no delay → 429 → IP block >24h | Batch, cache, incremental delta only; long sleeps on backfill; back up the backfill outside the DB |
| **yfinance** | Assume missing data = network error | Missing `.JK` data may mean delisted or suspended; check `ticker_flags` before alerting |
| **yfinance / .JK** | Assume `Volume × Close` = turnover | It isn't (mixed adjustment bases, no VWAP); mark as derived; get real value from IDX daily recap |
| **IDX site scrape** | Hardcoded selectors; single global "announcements ingested" counter | Browser-impersonating client (`curl_cffi`); per-category counters and per-category staleness alerts; content-hash dedup (already in §4) |
| **IDX site scrape** | Parse announcement titles only | Rights-issue ratio, exercise price, cum/ex dates live in the PDF body — extraction failure here is Pitfall 1 |
| **IDX corporate actions** | Trust vendor CA feed | IDX publishes the official `harga teoritis` and dates; make IDX the source of truth for anything affecting `adj_factor` |
| **TimescaleDB** | Upsert without conflict handling on re-run | `ON CONFLICT (ticker, ts) DO UPDATE`; idempotency keyed `(pipeline, date, ticker)` per §10.3 |
| **TimescaleDB** | `NUMERIC` vs float drift in indicator golden tests | Fix rounding at write; assert with explicit tolerance in golden tests |
| **Claude Routines** | Assume the clone reflects your latest local edits | Push before you rely on it; optimistic-concurrency check via blob SHA; machine and human write different files |
| **Claude Routines** | Schedule holiday-aware cron | Run every weekday; exit `SKIPPED_NON_TRADING_DAY` when no IHSG bar |
| **Claude Routines** | Times entered in local tz vs Cloud Scheduler in UTC | Document both explicitly in `infra/`; assert the effective WIB time in every report header |
| **MCP (`idx-journal`)** | Proceed on write failure | §10.1 hard rule: abort. Unpersisted analysis is worse than none |
| **MCP (`idx-data`)** | Let agents fetch live | Agents read the DB; ETL is a separate job; degrade to stale-flagged data |
| **GitHub** | Force-push / rebase `main` | Branch protection; `thesis_hash` blob-resolution check in CI |
| **GCP Secret Manager** | Long-lived service account key files | Workload identity where possible; calendar reminders before every credential expiry |

---

## Performance Traps

*Scale here is tiny — ~14 watchlist tickers, ~900 IDX tickers max, daily bars. "Performance" mostly means cost and job duration, not throughput.*

| Trap | Symptoms | Prevention | When It Breaks |
|---|---|---|---|
| Agent context grows with `analysis/` history | Token spend rising month-over-month with no code change | Bounded reading windows (last N artifacts / 90 days) | ~6–12 months of daily artifacts |
| Repo clone time on every routine run | Routines slow, then time out | Shallow clone; no binaries in git; annual archival of `reports/daily/` | ~2–3 years of daily commits, or the first committed PDF |
| Full 5-year backfill re-run | 429 rate limit → multi-day IP block | Incremental delta only; backfill once, back it up | Immediately on any careless re-backfill |
| Whole-universe screener (M6) on free data | Hundreds of yfinance calls → guaranteed block | Deferred anyway; when built, needs a paid vendor first | The day M6 starts |
| Indicator recompute over full history on every run | Job duration creeping up | Incremental compute; only recompute on `engine_ver` bump or CA replay | ~2 years × 900 tickers |
| Unbounded `predictions.jsonl` scan | Negligible for years | None needed | Not a real risk at this scale |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---|---|---|
| **Public repository** | Publication of rated investment recommendations → OJK licensed-activity exposure (POJK 6/2026, reported fines up to Rp 15bn); IDX data licensing exposure | Private repo; CI assertion on visibility; written policy in `policy/` |
| Secrets committed to git | Permanent in history even in a private repo; journal MCP holds repo write access, so a leaked token can rewrite the audit trail | Secret Manager; gitleaks in CI + pre-commit; `.env` gitignored from commit 1 |
| Journal MCP with broad repo write scope | A prompt-injected agent (e.g. via a malicious IDX announcement PDF) could rewrite theses or the prediction ledger | Scope the MCP to specific path prefixes; never allow deletion or history rewrite; ledger append-only enforced server-side |
| Untrusted content into agent context | IDX announcement PDFs are third-party documents; classic indirect prompt-injection vector | Treat announcement text as data, never as instructions; strip/neutralise instruction-like content; never grant write tools to the agent that reads raw PDFs |
| MCP servers exposed without auth | Read access to your portfolio and theses; write access to your state | Service-to-service tokens per §10.1; no public ingress; single-user keys only |
| Portfolio position sizes in a shared/synced location | Personal financial exposure disclosed | Private repo; no cloud-sync of the working tree to shared drives |
| Broker credentials anywhere near this system | This is never an execution system (§1.2) — credentials present make it one by accident | Never store broker credentials in this repo or its secret store, at all |

---

## UX Pitfalls

*The "user" is one person, and the interface is a markdown report plus chat.*

| Pitfall | User Impact | Better Approach |
|---|---|---|
| Daily notification regardless of content | Trains daily checking → attention-driven trading (Pitfall 8) | Write daily, **notify only on action days** |
| Report leads with the biggest mover | Anchors on price, not thesis; converts a research tool into a price feed | Lead with thesis-invalidation checks; movers below the fold |
| Long, thorough reports | Read rate falls below §14.2's 90%; a system you stop reading is dead | Hard length cap; the quiet-day brief should be ~10 lines (§A.1 gets this right) |
| Confident prose with no confidence qualifier | Automation bias (Pitfall 10) | `data_confidence` at the top; `UNCALIBRATED` banner until ≥30 graded predictions |
| Risk checker fires every run (concentration breaches) | Becomes wallpaper; the one real breach is invisible | Already solved in PROJECT.md via grandfathered exceptions — apply the same to *all* alerting |
| Action items with no "do nothing" option presented | Implies action is expected | Every action item states the hold-and-do-nothing case explicitly |
| No visible record of what the system got wrong | Trust rises monotonically | `reports/scorecard.md` from M2, even ugly and uninterpreted |
| Blind spots buried in a footer | You forget what it can't see (no foreign flow, no consensus, no ownership) | Generated "what this system cannot see" block in every report |

---

## "Looks Done But Isn't" Checklist

- [ ] **OHLCV ETL:** Often missing raw-vs-adjusted discipline — verify `auto_adjust=False`, `close` is a real traded price, and re-fetching an old window produces byte-identical raw values
- [ ] **Corporate action handling:** Often missing rights issues entirely (only splits/dividends) — verify a real historical IDX HMETD replays with |ex-date adjusted return| < 15% **and** adjusted turnover == raw turnover
- [ ] **`adj_factor`:** Often present as a column but always 1.0 — verify it is non-1.0 for at least one ticker in the backfill and that it is *self-computed*, not vendor-copied
- [ ] **Indicator calculator:** Often missing `adtv20_idr` (§7.1 says generic libraries omit it) and missing the volatility/volume floors — verify `T_MOVE` cannot fire on a Rp 1 tick of a flat stock
- [ ] **Trading calendar:** Often weekday-based — verify March and May 2026 resolve to 17 and 16 trading days, and that no `freq='B'` or `timedelta(days=N)` appears in `engine/`
- [ ] **Announcement scraper:** Often "working" while one category silently stopped — verify per-category counters exist and that a deliberately broken category triggers an alert
- [ ] **`ticker_flags` ETL:** Often current-state only — verify history is retained per `(ticker, ts)` and that special notation is parsed into individual codes, not stored as a blob
- [ ] **Trigger engine:** Often untested against a quiet market — verify the quiet-day rate exceeds 80% on a 1-year historical replay *before* wiring the LLM tier
- [ ] **Always-escalates triggers:** Often routed through the same suppression path as everything else — verify `T_STOP`/`T_VALUE_DRY`/`T_FLAG` still appear in the brief with the LLM tier disabled entirely
- [ ] **Prediction ledger:** Often has rows that can't be graded — verify every row has `made_at`, `ref_price`, `horizon_days`, `matures_at`, `thesis_hash`, and that conviction has a documented probability mapping
- [ ] **`thesis_hash`:** Often a hash of the file content rather than a git blob SHA that resolves — verify `git cat-file -e <hash>` succeeds for every ledger row
- [ ] **Journal MCP writes:** Often last-write-wins — verify a stale-blob-SHA write is rejected, not merged
- [ ] **Scheduled job monitoring:** Often self-reported — verify an *external* dead-man's switch alerts when the job doesn't start at all (kill the job and confirm you get paged)
- [ ] **`PARTIAL` runs:** Often silently accepted — verify a partial run produces the same alert loudness as a failure, and that the brief header states coverage
- [ ] **A-tier "may not rate" rule:** Often prompt-only — verify a deliberately rating-laden A-tier artifact **fails CI**
- [ ] **Citation enforcement:** Often presence-only — verify a claim citing a real artifact with a *wrong number* fails CI
- [ ] **Repo visibility:** Often assumed — verify CI fails if the repo is public
- [ ] **Secret scanning:** Often absent until the first leak — verify a deliberately planted fake key fails the build
- [ ] **Cost circuit breaker:** Often a warning — verify a run that exceeds the per-run token ceiling actually aborts

---

## Recovery Strategies

| Pitfall | Recovery Cost | Recovery Steps |
|---|---|---|
| Rights issue unadjusted, discovered late | **HIGH** | Rebuild `adj_factor` from IDX CA announcements; recompute all indicators with an `engine_ver` bump; **re-baseline every position's `stop`/`targets`/`buy_zone` by hand**; mark all predictions made during the corrupted window as `VOID` with a note — do **not** grade them |
| Stored adjusted prices as `close` | HIGH | Full re-backfill with `auto_adjust=False` (risking rate-limit blocks — this is why the backfill backup matters); recompute everything |
| Missing prediction capture for months | **UNRECOVERABLE** | Cannot be reconstructed; hindsight bias makes backfilled predictions actively misleading. Start capture now; treat the gap as permanent. **This is the reason to pull capture into M0.** |
| Yahoo IP-blocked long-term | MEDIUM | Restore from the parquet backup; switch to the pre-identified alternate source behind the `PriceSource` protocol; accept a gap and mark it |
| IDX scraper broken by site redesign | MEDIUM | Fix selectors; **backfill the missed announcement window manually** — announcement gaps are the one thing you can't re-derive; check `T_ANNOUNCE` didn't silently pass a material event |
| Trading calendar wrong, windows corrupted | LOW-MEDIUM | Switch to the IHSG-row rule; recompute indicators with an `engine_ver` bump; no data loss |
| Git history rewritten, `thesis_hash` broken | HIGH | If a pre-rewrite clone exists anywhere (a Routine's cached clone, your laptop, GitHub's reflog/API), recover from it. Otherwise the audit trail's evidentiary value is gone permanently. Prevention (branch protection) is the only real answer |
| Secret committed | MEDIUM | Rotate immediately — assume compromised. History scrubbing is optional; rotation is not |
| Repo accidentally made public | **HIGH (legal, not technical)** | Make private immediately; assume forks/caches exist; document the exposure window; consider counsel if anyone acted on the content |
| Cost blowout | LOW | Budget circuit breaker should prevent it; if not, disable the routine, add the breaker, re-enable |
| Alert fatigue — you've stopped reading | MEDIUM | Delete or re-threshold every alert that has fired more than once a month without producing action. Fewer, louder alerts. Do not "try harder" |
| System abandoned for weeks | LOW | `T_STALE` (90 days) plus a weekly digest is the designed recovery. Verify it works by deliberately ignoring the system for two weeks during M2 |
| Agents converge / debate is theatre | MEDIUM | Divergence metric detects it; response is heterogeneous models (M4), not prompt tuning. **Do not tune prompts until the metric looks good** — that's fitting the metric |
| Calibration slope flat after 12 months | LOW to fix, HIGH to accept | §14.3 is explicit and correct: stop trusting conviction scores. Do not tune prompts until the number improves |

---

## Pitfall-to-Phase Mapping

| # | Pitfall | Prevention Phase | Verification |
|---|---|---|---|
| 1 | Rights issue (HMETD) corruption **[FREE-TIER]** | **M1** (gate on completion) | CA replay test on ≥3 real IDX rights issues, run on every `engine/` push; adjusted turnover == raw turnover invariant |
| 2 | yfinance `auto_adjust` / adjusted-as-raw **[FREE-TIER]** | **M1** | Re-fetch drift check: raw values byte-identical across runs; pinned yfinance version |
| 3 | `adtv20_idr` fabricated from `close × volume` **[FREE-TIER]** | **M1** + M2 | `source='DERIVED'` present; median-based ADTV; §7.3 fails closed on derived value near the limit |
| 4 | Naive trading calendar | **M1** + M2 | March 2026 = 17 days, May 2026 = 16 days; zero `freq='B'` in `engine/`; IHSG ingested |
| 5 | ARA/ARB regime changes contaminate volatility | **M1** + M2 | `price_band_regime` table populated; `limit_hit` flag computed; no `T_MOVE` threshold sourced from pre-Sep-2023 data |
| 6 | FCA / Papan Pemantauan Khusus microstructure | **M1** + M2 | `full_call_auction` historised; special notation parsed into individual codes; FCA turning on for a held position suppresses price triggers and escalates |
| 7 | No falsification loop **[NO-FEEDBACK]** | **M0** (capture) + M1 (grader fn) + M2 (auto-grade) | Every ledger row gradeable; conviction→probability mapping written; `scorecard.md` regenerating; `UNCALIBRATED` banner live |
| 8 | Brief increases trading frequency | **M0** (IPS) + M2 (engine cooldown, quiet delivery) + M3 (cap) | Quiet-day rate >80% in a 1-year historical replay *before* the LLM tier is wired; 5-day cooldown engine-enforced; no notification on NO CHANGE days |
| 9 | Correlated agent error / debate convergence | **M3** (CI rules, metrics); model heterogeneity **deferred to M4** | Rating-language check fails a deliberately bad A-tier artifact; divergence + fact-attrition metrics logged from run 1 |
| 10 | Automation bias **[NO-FEEDBACK]** | **M0** + M2 + M3 | Blind-spots block in every report; mandatory one-sentence counter-case in the event log, CI-validated |
| 11 | Hallucinated numbers / citation enforcement | **M3** (+ M1 unit normalisation) | A claim citing a real artifact with a wrong number **fails CI** |
| 12 | Silent job failure / alert fatigue | **M2** | Kill the job → external dead-man's switch pages you; `PARTIAL` is as loud as `FAILED`; ≤1 alert/week |
| 13 | Free-tier source decay **[FREE-TIER]** | **M1** | Backfill backed up outside the DB; per-category announcement alerts; `PriceSource` protocol with a named fallback |
| 14 | Timezone / WIB | **M1** | Known IDX date maps to the right `ohlcv` row; `session_date()` used everywhere |
| 15 | OJK / regulatory | **M0** | CI asserts repo is private; policy written with POJK references |
| 16 | Lot / tick / price floor | **M1** + M2 | Frontmatter CI rejects non-tick `stop`/`targets`; sizing expressed in lots |
| 17 | Ticker lifecycle / survivorship | **M1** + M2 | `security_id` + `(first_seen, last_seen)` present; freshness check consults `suspended` |
| 18 | Thin liquidity → nonsense indicators **[FREE-TIER]** | **M1** + M2 | Volatility floor and absolute value floor in triggers; `n_flat_days_60` exposed |
| 19 | Cost blowup | **M2** + M3 | Per-run token ceiling aborts; escalation-rate gate files `THRESHOLDS_MISCALIBRATED` |
| 20 | Git-as-database | **M0** + M2 | Branch protection; gitleaks; binary/size CI reject; stale-blob-SHA write rejected; every `thesis_hash` resolves |

### Recommended scope adjustments

Three changes to M0–M3 scope fall directly out of this research:

1. **Move mechanical prediction grading from M5 into M1–M2.** Grading is deterministic and belongs in the engine plane; only *reflection and calibration analysis* is genuinely judgment work. The current deferral cuts across the architecture's own plane boundary. Cost: ~a day. Value: the system becomes falsifiable ~9 months earlier. **[NO-FEEDBACK]**

2. **Add IDX daily trading summary (`Ringkasan Saham`) scraping to M1.** It supplies reported turnover (`value`) and trade count (`frequency`), which converts `adtv20_idr` — the field gating position sizing — from a proxy into a measurement. Same work class as the announcement scraper already in scope. **[FREE-TIER]**

3. **Add a threshold-calibration step to M2, gated on the quiet-day KPI.** Replay one year of the trigger set against history and tune until the quiet-day rate exceeds 80% *before* M3 wires any LLM. This is the cheapest possible defence against both the behavioural failure mode and cost blowup, and it must happen before token spend starts. Note it requires the regime segmentation from Pitfall 5 to be meaningful.

---

## Sources

**IDX market microstructure (HIGH confidence — official IDX documents and Indonesian financial press)**
- IDX 2026 exchange holiday calendar announcement (Peng-00171/BEI.POP/09-2025) — https://www.idx.co.id/StaticData/NewsAndAnnouncement/ANNOUNCEMENTSTOCK/Exchange/Peng-00171%20Libur%20Bursa%202026-No.%20Peng-00171BEI.POP09-2025.pdf — 239 trading days in 2026; calendar revisable mid-year
- Kontan — 2026 trading calendar detail (17 trading days in March, 16 in May) — https://investasi.kontan.co.id/news/jadwal-libur-bursa-efek-indonesia-akhir-2025-dan-kalender-hari-bursa-sepanjang-2026
- IDX Peraturan II-A (Perdagangan Efek Bersifat Ekuitas) — https://www.idx.co.id/Media/y0vjxqur/signed_peraturan_ii_a_perdagangan_efek_bersifat_ekuitas.pdf
- IDX — Pengembangan Papan Pemantauan Khusus, mechanism document (FCA: 5 sessions/day, 10% AR, Rp 1 floor; hybrid: continuous, 10% AR, Rp 50 floor) — https://vintra.co.id/news_file/Mekanisme_Perdagangan_di_Papan_Pemantauan_Khusus.pdf
- Kompas — BEI changes ARB to 15% and trading halt to 8%, effective 8 April 2025 — https://money.kompas.com/read/2025/04/08/072705226/bei-ubah-batas-auto-reject-bawah-dan-ketentuan-trading-halt-antisipasi-tarif
- Liputan6 — symmetric auto rejection effective 4 September 2023 (35/25/20 by price band) — https://www.liputan6.com/saham/read/5385332/siap-siap-batasan-auto-rejection-simetris-mulai-berlaku-4-september-2023
- CNBC Indonesia / Kompas / EmitenNews — Q3 2026 targeted FCA rule revision, criteria 6/7/10 proposed for removal, ARA proposals — https://www.cnbcindonesia.com/market/20260706153805-17-748427/fca-dievaluasi-bursa-revisi-3-kriteria-saham-papan-pemantauan-khusus
- Bisnis / BIONS — 17 special notation letter codes — https://market.bisnis.com/read/20230928/7/1699137/17-kode-huruf-notasi-bursa-bagi-saham-yang-dipantau-khusus
- IDX — Unusual Market Activity announcements — https://www.idx.co.id/en-us/news/unusual-market-activity-uma/
- Pluang / RHB — lot = 100 shares since 6 Jan 2014; odd lots tradeable only in the negotiated market — https://pluang.com/akademi/berita-analisis/1-lot-saham-berapa-lembar
- Pasardana / Kontan — 10 forced delistings 21 July 2025; ~70 delisting candidates as of Dec 2025 — https://pasardana.id/news/2025/12/30/bei-umumkan-daftar-70-perusahaan-tercatat-yang-berpotensi-delisting
- Cermati / CNBC Indonesia — *harga teoritis* set by IDX on ex-HMETD; TERP formula `[(a × old price) + (b × exercise price)] / (a+b)` — https://www.cermati.com/artikel/harga-teoritis
- Wikipedia / Accounting Simplified — TERP formula corroboration — https://en.wikipedia.org/wiki/Theoretical_ex-rights_price
- IDX Data Services / General Terms of Use — https://www.idx.co.id/media/lbxk4zpy/final-general-term-of-use-version-0-3-2024-efektif-1-january-2024-1.pdf

**yfinance defects (HIGH confidence — maintainer repo issues)**
- ranaroussi/yfinance #2666 — dividends conflate dividends and capital gains, corrupting Adj Close — https://github.com/ranaroussi/yfinance/issues/2666
- ranaroussi/yfinance #1531 — Yahoo sometimes fails to apply splits to past prices — https://github.com/ranaroussi/yfinance/issues/1531
- ranaroussi/yfinance #2219, #2308, discussion #2293 — `auto_adjust` default flip in 0.2.51, `Adj Close` removal — https://github.com/ranaroussi/yfinance/issues/2219
- ranaroussi/yfinance #2125, #2422, #2518, discussion #2431 — sustained 429 rate limiting from April 2025, persisting through `curl_cffi` workarounds — https://github.com/ranaroussi/yfinance/issues/2518
- softhints — `auto_adjust=True` breaking change explainer — https://softhints.com/understanding-yfinance-auto_adjust-true-what-changed-and-how-to-fix-it/

**Multi-agent LLM finance (MEDIUM-HIGH — 2025–2026 arXiv preprints, not peer-reviewed)**
- arXiv 2603.27539 — Toward Reliable Evaluation of LLM-Based Financial Multi-Agent Systems: debate does not reliably improve decisions, cost-per-decision worsens, coordination primacy, correlated agent error — https://arxiv.org/pdf/2603.27539
- arXiv 2606.03032 — The Deliberative Illusion: factual attrition and stance homogenization across debate rounds; prompt-based mitigations only modestly effective — https://arxiv.org/pdf/2606.03032
- arXiv 2606.19826 — Heterogeneous LLM Debate Under Adversarial Peers: mixing model families outperforms homogeneous debate — https://arxiv.org/pdf/2606.19826
- arXiv 2509.23055 — Peacemaker or Troublemaker: how sycophancy shapes multi-agent debate — https://arxiv.org/pdf/2509.23055
- arXiv 2604.02668 — Too Polite to Disagree: sycophancy propagation in multi-agent systems — https://arxiv.org/html/2604.02668
- arXiv 2601.13770 — benchmark of look-ahead bias in point-in-time financial LLM evaluation — https://arxiv.org/pdf/2601.13770
- arXiv 2605.24564 — mitigating look-ahead bias in LLM financial backtesting — https://arxiv.org/pdf/2605.24564
- arXiv 2412.20138 — TradingAgents (the framework the blueprint draws on) — https://arxiv.org/abs/2412.20138
- arXiv 2605.06635 — Cited but Not Verified: source attribution failures in LLM deep-research agents — https://arxiv.org/html/2605.06635v1
- arXiv 2607.18360 — HALLMARK: three failure modes in LLM citation verifiers — https://arxiv.org/html/2607.18360v1
- FAITH-class findings — financial LLM accuracy collapse from lookups to multivariate calculation (via survey coverage)

**Behavioral finance (HIGH — peer-reviewed)**
- Barber & Odean (2008), "All That Glitters: The Effect of Attention and News on the Buying Behavior of Individual and Institutional Investors," Review of Financial Studies — https://faculty.haas.berkeley.edu/odean/papers/Attention/All%20that%20Glitters.pdf
- Barber, Huang, Odean & Schwarz (2022), "Attention-Induced Trading and Returns: Evidence from Robinhood Users," Journal of Finance — −4.7% average 20-day abnormal return on top-bought names — https://onlinelibrary.wiley.com/doi/abs/10.1111/jofi.13183
- Barber & Odean (2011), "The Behavior of Individual Investors" — most active traders underperform — https://www.umass.edu/preferen/You%20Must%20Read%20This/Barber-Odean%202011.pdf
- Tetlock, *Expert Political Judgment* / Tetlock & Gardner, *Superforecasting* — hindsight bias of +31% recalled confidence; wrong-side-of-maybe fallacy; feedback timeliness required for calibration — https://aiimpacts.org/evidence-on-good-forecasting-practices-from-the-good-judgment-project/
- Automation bias literature review — over-reliance, complacency, skill degradation, amplification by familiarity — https://www.researchgate.net/publication/392771285_Exploring_automation_bias_in_human-AI_collaboration_a_review_and_implications_for_explainable_AI

**Regulatory (MEDIUM — Indonesian press reporting on POJK text; NOT verified against the regulation itself)**
- Bareksa — POJK 6/2026: financial influencers giving capital-market recommendations require an investment advisor licence, must disclose economic interests — https://www.bareksa.com/berita/saham/2026-06-24/ojk-atur-influencer-investasi-rekomendasi-saham-kini-wajib-punya-izin-dan-ungkap-komisi/amp
- Kompas — POJK 6/2026 scope and sanctions — https://www.kompas.com/tren/read/2026/06/26/160000165/aturan-baru-ojk--influencer-keuangan-tanpa-sertifikasi-dan-izin-bisa-kena
- Kontan — POJK 13/2025 (securities firms and influencers) and POJK 6/2026 sanction detail, reported fines to Rp 15bn — https://investasi.kontan.co.id/news/resmi-ojk-atur-influencer-investasi-keuangan-ini-syarat-sanksinya
- Yahoo ToS / scraping legal posture, hiQ v. LinkedIn (2022) — ToS is contract law and is not overridden by CFAA rulings — https://www.promptcloud.com/blog/scrape-yahoo-finance/

**Tooling**
- `exchange_calendars` — ships an `XIDX` calendar; community-maintained, Indonesian *cuti bersama* coverage unverified — https://pypi.org/project/exchange_calendars/
- Sectors — IDX-focused financial data API, named fallback option — https://sectors.app/api-for-idx
- IDX scraper projects requiring `curl_cffi` browser impersonation (evidence of bot detection on idx.co.id) — https://github.com/ExRonin/Stock-Scrapper-IDX

**Explicitly marked as inference, not sourced**
- Pitfall 12 (dead-man's switch, PARTIAL-as-failure, alert budget) — operational reasoning, LOW-MEDIUM confidence
- Pitfall 20 (git-as-database) — reasoned from the blueprint's architecture plus general git practice, MEDIUM confidence
- The claim that IDX does not reuse retired ticker codes — **could not verify either way**; treated defensively
- Exact current `fraksi harga` band values — sources disagree; **verify against current IDX Peraturan II-A before encoding**
- Whether ARB is currently (Aug 2026) still 15% asymmetric or has reverted to symmetric — **verify before calibrating any threshold**

---
*Pitfalls research for: semi-automated IDX equity research system (free-tier data, multi-agent LLM, solo operator, git-backed state)*
*Researched: 2026-08-05*
