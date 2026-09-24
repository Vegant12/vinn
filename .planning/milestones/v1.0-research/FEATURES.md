# Feature Research

**Domain:** Personal, single-operator equity research / thesis-tracking / market-monitoring system (IDX)
**Researched:** 2026-08-05
**Confidence:** MEDIUM-HIGH overall — HIGH on behavioural/abandonment evidence and on IDX market structure; MEDIUM on multi-agent OSS "what actually proved useful" (mostly self-reported by authors); MEDIUM on delivery-channel economics (verified against vendor docs but fast-moving)
**Milestone scope:** M0–M3. Every feature below carries a milestone tag. `M4–M6` = deferred. `⚠ DEFERRED-BUT-LOAD-BEARING` = deferred in the blueprint but its absence measurably breaks v1.

---

## 0. Reference systems actually surveyed

| System | Category | What it converges on | Verified |
|---|---|---|---|
| Notion investing templates (Investion, BudgetBits, TheLoftyConcept, ~11 mainstream templates) | Personal journal | Thesis text field, ticker, target buy zone, risk level, status (Watch/Ready/Passed), entry/exit + P&L, free-text notes | HIGH — template listings inspected |
| Obsidian / PKM setups | Personal journal | Plain-text markdown, no schema, high tinkering rate; no dominant investing template emerged in search | MEDIUM |
| Sharesight | Portfolio tracker | ~240 broker connections, **automatic corporate action processing**, tax reporting, SOC 2 Type 2 (May 2025) | HIGH |
| Snowball Analytics | Portfolio tracker | Dividend engine, yield-on-cost, rebalancing, withholding tax, broker sync | HIGH |
| Ghostfolio / Portfolio Performance | OSS tracker | Self-hosted, privacy-first, manual import, no research layer | HIGH |
| TradingAgents (TauricResearch, arXiv 2412.20138) | Multi-agent LLM | Fundamental/sentiment/technical analysts → Bull/Bear researchers → trader → risk team; LangGraph; **authors explicitly frame it as research, performance varies with model, temperature, period, data quality**; community response: "numbers are too optimistic to be true" | HIGH |
| virattt/ai-hedge-fund (~43k stars) | Multi-agent LLM | 18 persona agents (Buffett, Munger, Wood…), portfolio manager aggregates signals, backtester; **explicitly does not trade**; being rebuilt into "pluggable backtestable alpha models" | HIGH |
| FinRobot (AI4Finance) | Agent platform | 4-layer stack, smart LLM scheduler, agent registry, **deterministic valuation engines separate from LLM agents (DCF/DDM/comps computed in code)** | HIGH |
| OpenBB Workspace | Research terminal | Data layer + dashboards + Copilot + MCP servers + custom agents; agents tag relevant widgets; step-by-step reasoning shown | HIGH |
| Fatebook / PredictionBook / Metaculus | Prediction ledger | Brier score, relative Brier, calibration chart; **Fatebook's entire value prop is speed of capture**; PredictionBook criticised as "clunky", "few users updated their predictions" | HIGH |
| Clinical decision support (CPOE alerting) — best-studied analog for "system gets ignored" | Alerting | Override rates 77–96%; **37.7% of overrides in one hospital selected "no overridden reason"** from a dropdown | HIGH (systematic reviews, JMIR/PMC) |

**The single most useful cross-system observation:** every category above solves *one* of {state, monitoring, analysis, calibration} and none solves all four. Notion has thesis state and no monitoring. Sharesight has corporate actions and no thesis. TradingAgents has analysis and no persistent state. Fatebook has calibration and no domain. This project's differentiation is the join — not any individual feature.

---

## 1. Feature landscape

### 1.1 Table stakes — absence causes abandonment or silent failure

| # | Feature | Why it's table stakes | Complexity | Milestone |
|---|---|---|---|---|
| TS-1 | **Written thesis per position with explicit falsifiable invalidators** | Universal across every serious tool and template surveyed; also the only feature that works with zero code. Blueprint §12: "delivers most of the practical value in the entire project" | LOW (writing, not code) | M0 |
| TS-2 | **Sub-2-minute capture path, in a surface already open** | Friction is the #1 mechanical cause of journal abandonment ("30 minutes of manual entry → skipped by week three"). Fatebook beat PredictionBook purely on capture speed | LOW | M0 (chat) → M2 (`append_event`) |
| TS-3 | **Per-position event log / decision audit trail** | Convergent: trading journals, MarketDash "audit trail for each decision", Notion templates' notes-per-trade. This is what makes `git log positions/` a narrative | LOW | M0 manual → M2 automated |
| TS-4 | **A brief that exists on *every* trading day, including quiet days** | Heartbeat semantics. If the brief only appears when something happened, absence is ambiguous between "quiet" and "cron broke". This is why Appendix A.1 (quiet day) is the *primary* artifact, not the fallback | MEDIUM | M2 |
| TS-5 | **IDX trading-day calendar** | 239 trading days in 2026, 14 holidays, and dates *change* when the government announces additional cuti bersama. A hardcoded calendar silently breaks TS-4 and produces false STALE_DATA alarms | LOW — but easy to forget | M1 (prereq for M2) |
| TS-6 | **Volatility-normalised price/volume thresholds** | Practitioner convergence is 1.5–2× the stock's own recent range, not fixed percentages. Blueprint's `T_MOVE = 1.5 × stdev(ret_60d)` matches the published practitioner norm exactly | LOW | M2 |
| TS-7 | **Corporate-action-correct adjusted price series** | Sharesight sells CA processing as a headline feature for a reason. On IDX, a single missed HMETD silently corrupts every indicator. A 2025 IDX rights issue diluted non-participants by up to 57.14% | HIGH | M1 |
| TS-8 | **Disclosure/announcement feed per ticker with dedup** | Without it, the system monitors price only, which is the noisiest signal and the one already on every broker app | HIGH (see §5 on IDX access) | M1 |
| TS-9 | **Provenance on every number (`data_asof` + `source`)** | "A model fed stale inputs returns the wrong prediction with exactly the same confidence as a correct one." Non-negotiable in any LLM-in-the-loop system | LOW-MEDIUM | M1 |
| TS-10 | **Portfolio-level exposure checks that *fail*, not opine** | Every tracker shows an allocation pie; almost none blocks. Concentration builds while each position looks fine individually (blueprint design principle) | MEDIUM | M2 |
| TS-11 | **ADTV-in-IDR liquidity gate** | IDX-specific and frequently omitted from generic indicator libraries. Determines whether a position is exitable at all | LOW | M1 (`adtv20_idr`) / M2 (gate) |
| TS-12 | **Prediction ledger — *recording*, not grading** | Grading is M5. **Recording cannot be backfilled.** A rating made in Aug 2026 and not logged is permanently ungradeable. This is why M0 backdates honestly and M3 enforces `record_prediction` | LOW | M0 → M3 (enforced) |
| TS-13 | **One delivery push per day to a channel the operator already checks** | Report read rate is a KPI at >90%. A committed markdown file nobody is told about has a read rate near zero | LOW | M2 (engine brief) / M3 (LLM brief) |
| TS-14 | **Silent-failure alarm** | Ops literature + blueprint §13.4: alert if no daily brief by 19:00 WIB. A monitoring system that can fail silently trains you to stop trusting it, which is abandonment by another route | LOW | M2 |
| TS-15 | **Idempotent reruns keyed on (pipeline, date, ticker)** | Duplicate event-log rows corrupt the narrative that TS-3 exists to produce | MEDIUM | M2 |
| TS-16 | **Upcoming corporate-action / ex-date calendar, always rendered** | Missing a cum-date is an irreversible cash loss and is the single clearest case where a personal system earns its keep. Blueprint lists this under §13.7 "future improvements" — **it should not be**; `T_CA` already covers it in M2, so render it as a standing brief section rather than a trigger-only line | LOW | M2 |
| TS-17 | **Ad-hoc Q&A grounded in own stored thesis + live data + IPS** | This is the daily-use surface during M1, when nothing else is user-facing. It is the thing that keeps the operator engaged across the 1–2 week infra gap | LOW | M0 (chat) → M1 (`idx-data` MCP) |
| TS-18 | **Override / disagreement record with mandatory free-text reason** | Definition of done requires ≥1 override with a written reason. See §4 — this must exist at M2, before there is anything sophisticated to disagree with | LOW | M2 |

### 1.2 Differentiators — what makes this better than a Notion doc or a TradingAgents clone

| # | Feature | Value proposition | Complexity | Milestone |
|---|---|---|---|---|
| D-1 | **Thesis as versioned git artifact** | Notion has page history; it does not have readable diffs, `git log positions/BBCA.md`, grep, CI, or blame. "A thesis change should be a commit you can read" is unavailable in every commercial tool surveyed | LOW | M0 (store) / M2 (write path) |
| D-2 | **Schema-validated position frontmatter in CI** | Zero surveyed tools do this. It converts the thesis from prose into an interface contract the engine can act on, and it prevents the PKM failure mode of endlessly re-tinkering with the schema | MEDIUM | M2 |
| D-3 | **Invalidators mechanically wired to triggers** | Notion has an "investment thesis" field. Nobody wires "NIM below 5.2% for two consecutive quarters" to an automatic check. Price-level invalidators are wired at M2 via `stop`/`buy_zone`; fundamental invalidators need M1 financials + a per-invalidator evaluable expression | MEDIUM (price) / HIGH (fundamental) | M2 (price) / M3+ (fundamental) |
| D-4 | **Zero-LLM-cost quiet path** | TradingAgents and ai-hedge-fund run the full agent graph on every invocation — that is the demo-ware pattern. Here the deterministic engine writes the brief and the LLM tier never starts on ~80% of days. Cost *and* noise control from one mechanism | MEDIUM | M2 |
| D-5 | **Evidence/decision separation enforced as a schema violation** | TradingAgents separates roles by prompt. Here an A-tier artifact containing "BUY" or "undervalued" is invalid. Prevents downstream anchoring, which is the real failure of persona-agent systems | MEDIUM | M3 |
| D-6 | **Trigger-class → analyst routing, ≤2 analysts per ticker, >2 classes escalates** | Cost governor and a materiality heuristic in one. No surveyed system gates which agents run on what fired | MEDIUM | M3 |
| D-7 | **Mandatory `data_gaps` — an empty section is invalid** | The strongest anti-hallucination affordance in the whole design, and the mechanism by which "I could not verify this" gets surfaced instead of silently smoothed over | LOW | M1 (schema) / M3 (agents) |
| D-8 | **No rating change without a logged prediction, enforced at the MCP layer** | Converts calibration from an intention into an invariant. Fatebook/Metaculus make logging *easy*; this makes it *unavoidable* | MEDIUM | M3 |
| D-9 | **IDX-native flag gating (UMA / suspension / special notation / FCA) as a hard entry block** | Sharesight, Snowball, Ghostfolio, Portfolio Performance have zero IDX microstructure awareness. This is the largest single gap between this system and any off-the-shelf alternative | MEDIUM | M1 (ETL) / M2 (gate) |
| D-10 | **Quiet-day rate and turnover as first-class, tracked KPIs** | Inverts the entire category. Every commercial product optimises engagement; this one optimises silence | LOW | M2 (instrument) |
| D-11 | **Cooling-off rule: no action on a position reviewed in the last 5 trading days unless an always-escalates trigger fired** | Structural anti-churn. Nothing in the surveyed landscape ships this | LOW | M3 |
| D-12 | **Trigger mute with mandatory expiry** | "Suppress `T_RSI` on ANTM for 30 days — momentum extension is expected in this thesis." Permanent mutes recreate alert blindness; expiring mutes let the operator tune signal-to-noise without going blind. See §4 | LOW | M2 |
| D-13 | **Three-tier data-gap surfacing (structural / degraded / blocking)** | The mechanism that stops "no consensus data exists for IDX" from being printed every single day forever. See §3 | MEDIUM | M1 (contracts) / M2 (render) |
| D-14 | **Brief acknowledgement on action days** | Makes the >90% read-rate KPI actually measurable for a self-consumer, and is the natural entry point for an override. See §2 | LOW | M2 |
| D-15 | **Report-layer output shapes fixed by example (Appendix A) before agents exist** | Rare discipline. Defines "done" for the report layer so agents are written against a target rather than free-styling | LOW | M0 (already done) |

### 1.3 Anti-features — deliberately NOT built

Ordered by how directly each attacks the O5 turnover-reduction objective.

| # | Anti-feature | Why it gets requested | Why it is actively harmful here | Do instead |
|---|---|---|---|---|
| AF-1 | **Real-time / intraday alerts, streaming quotes** | "I want to know now" | Attention-induced trading is the mechanism, not a side effect. Robinhood users' intense-buying days forecast **−4.7% 20-day abnormal returns**; push notifications were shown to increase risk-taking and leverage | EOD only, one digest, 17:15 WIB. Already a stated non-goal — keep it |
| AF-2 | **Top movers / trending / most-active surfaces** | Every broker app has one | This is the *specific* Robinhood design element identified in the literature as steering attention to extreme-return stocks and causing underperformance. Building it would import the exact failure mode | The watchlist is the universe. Movement matters only relative to a held thesis |
| AF-3 | **One push notification per trigger** | Feels responsive | ">10 alerts/day and you start ignoring them all, including the critical ones." CDS override rates of 77–96% are what alert fatigue looks like at scale | One consolidated daily push. Always-escalates triggers get prominence *inside* it, not a separate buzz |
| AF-4 | **P&L-forward dashboard / daily green-red** | It's what every tracker shows | Two independent failure paths: (a) outcome aversion — the most-cited reason traders abandon journals is emotional discomfort at reviewing losses; (b) myopic loss aversion increases trading frequency | Thesis-status-forward (`INTACT/WEAKENED/BROKEN`). P&L appears only in the periodic calibration review, where it is the *point* |
| AF-5 | **A composite buy/sell score without a thesis link** | Compresses everything to one number | A score is an action prompt. It invites trading the score rather than the thesis, and it launders model uncertainty into false precision | `thesis_status` + conviction 1–5, always attached to a written thesis and to a logged prediction |
| AF-6 | **Gamification: streaks, badges, "days since last trade"** | Would seem to *support* the goal | Hedonic gamification measurably increases trading volume (+5.17% in the cited study). Even a virtuously-framed streak is an engagement loop, and engagement loops make you look at the market | Quiet-day rate reviewed monthly, not displayed daily |
| AF-7 | **Portfolio optimiser / auto-rebalancer suggestions** | Standard tracker feature | Generates turnover by construction. A rebalancer that never suggests anything is a broken rebalancer, so it will always suggest something | Risk *checks* that fail on breach. Rebalancing is a human decision recorded as an override or a dated plan |
| AF-8 | **Backtesting the LLM tier / publishing "our AI returns X%"** | ai-hedge-fund and TradingAgents both ship backtesters | The authors of TradingAgents state performance varies with backbone model, temperature, period, and data quality; community response is "too optimistic to be true." A backtest of a non-deterministic judgment layer is a confidence generator | Backtest the **deterministic trigger set** (blueprint §13.7 — genuinely valuable, threshold tuning). Grade the LLM tier prospectively via the prediction ledger (M5) |
| AF-9 | **A social-sentiment analyst (X / StockTwits / Stockbit forums)** | TradingAgents has one; it's cheap to add | Lowest signal-to-noise of any input, and on IDX the retail forums are an active pump-and-dump surface — an adversarial data source, not a noisy one | Disclosure materiality classification (A4). If sentiment ever matters, it matters as a `T_FLAG`/UMA event, which is already covered |
| AF-10 | **Auto-generated fair value / price target refreshed every run** | Looks rigorous | Manufacturing precision. Daily-varying FV makes `T_ZONE_IN` unstable and turns a valuation into a moving target that always justifies action | `fair_value` + `fv_method` + `fv_updated` date, changed only by an earnings or full-coverage pipeline. Stale-by-design is correct here |
| AF-11 | **A web UI / dashboard** | Feels like the natural end state | A dashboard is a thing you *check*, which is the attention loop AF-1/AF-2 exist to avoid. Also regulatory: §13.5 — a UI that implies others could subscribe is the path to unlicensed investment advice under OJK | Chat + committed markdown + one daily push. Already out of scope in PROJECT.md — keep it there |
| AF-12 | **"5 of 7 agents agree" consensus meter** | Multi-agent systems make it trivial | Blueprint §13.1 is right and it is the most important limitation in the design: eleven agents on one base model and one data feed produce *one* prior restated eleven times. A consensus meter renders correlated error as confidence | Forced opposition (M4), and treat agreement as weak evidence in the rubric. Never display an agreement count |
| AF-13 | **Persona agents ("what would Buffett do")** | ai-hedge-fund's 18-persona roster is its most popular feature | Personas are a style transfer on the same prior. They add token cost and the appearance of diversity without adding information, and they resist schema enforcement because their whole point is voice | Functional roles bound to data sources with output schemas — the existing A/R/D tiering |
| AF-14 | **Raw disclosure firehose** | "Just show me everything IDX filed" | IDX issuers file constantly (corporate secretary changes, public expose notices, routine reports). An unclassified feed is pure noise and will train the operator to skim past the one that matters | `materiality: MATERIAL/CONTEXT/NOISE` classified by A4, with only MATERIAL surfacing in the brief and CONTEXT collapsing to a count |
| AF-15 | **Filling every report section every day** | Templates want to be filled | Generalises the §9.4 screener rule. A brief with a standing "Idea of the day" section manufactures ideas; a delta report with a standing "Action" section manufactures actions | Sections are conditional. "No triggers fired" is a complete brief. Instrument it: if a section never renders empty, the threshold is wrong |
| AF-16 | **Broker/execution integration** | Closes the loop | Explicitly out of scope, and it would collapse the deliberate friction between decision and action that O5 depends on | Manual execution. The gap between brief and broker is a feature |
| AF-17 | **WhatsApp delivery in v1** | Listed in §13.7; matches existing habits | Business-initiated messages require an approved template and are billed per message; the free 24-hour service window only opens when the *user* messages first, and Meta is moving to charge service messages inside it too. That is a Meta Business account, template review, and per-message billing for a personal cron | Telegram bot or ntfy/Pushover. See §2. Revisit WhatsApp only if the daily habit proves real |

---

## 2. Deep dive — delivery and the >90% read rate

**The read-rate KPI is a design constraint, not a measurement.** A brief that requires opening a repo will not hit 90%.

### Verified channel comparison

| Channel | Setup cost | Per-message cost | Rich text | Length limit | Verdict |
|---|---|---|---|---|---|
| **Telegram bot** | Minutes, one API token | Free | Markdown | 4096 chars/message, chunkable | **Recommended primary.** No approval process, no billing, scriptable in 10 lines |
| **ntfy** (self-host or ntfy.sh) | Minutes | Free | Title/message/priority/tags/click-URL | Practical for short payloads | **Recommended for the terse push.** Priority field maps cleanly to always-escalates triggers |
| **Pushover** | Minutes | One-time licence per platform | Similar field model to ntfy | Short | Fine; paid alternative to ntfy |
| **Email** | Trivial | Free | Full | Unlimited | **Not recommended as primary.** Self-addressed daily mail becomes an unread folder |
| **WhatsApp Business Cloud API** | Meta Business account + template approval | Per-message, per-category, per-country | Limited | Short | **Defer (AF-17).** Business-initiated = approved template + billing |
| **Git commit + repo browse only** | Zero | Zero | Full | Unlimited | Necessary but insufficient. This is the archive, not the delivery |

### The two-tier delivery design (recommended)

This is the specific mechanism that makes >90% achievable:

1. **Tier 1 — the push *is* the quiet-day report.** On an ~80%-quiet-day system, the notification body should be complete on its own:
   `IDX 2026-08-04 · 0 actions · 12 no change · IHSG +0.4% · next: PANI Q2 08-14`
   Zero taps required. A quiet day is "read" by being seen on the lock screen. This alone carries ~80% of the read-rate target.
2. **Tier 2 — action days get a ≤200-word push plus a deep link.** Lead with the decision line, not the market context. Newsletter research is unambiguous: mobile-first, single column, headlines that stand alone, ≥80% bullets (the Axios/Exec Sum pattern), and one prominent CTA (single-CTA emails get 371% more clicks than multi-link ones). Apply the 1/5/10 rule — the top item must land in 1 second of glance, 5 seconds of skim, 10 seconds of read.

### Making read rate measurable (D-14)

Self-reported read rate is unfalsifiable. Recommended feature: **action-day briefs require an acknowledgement.** One of:
- reply `ack` to the Telegram message, or
- an `ack` MCP call from chat, which appends `acknowledged_at` to the report frontmatter and commits.

Unacknowledged action-day briefs older than 24h re-surface once in the next brief's header, then stop. This does three things at once: it produces an honest read-rate number, it feeds the "time to decision <2 trading days" KPI, and it is the natural place to attach an override reason (§4). Quiet days need no ack — requiring one would be AF-3 in disguise.

**Anti-pattern to avoid:** delivering the brief through more than one channel. Duplicate delivery halves attention per copy and destroys the ack signal.

---

## 3. Deep dive — surfacing data gaps without burying them or crying wolf

The blueprint already has the raw materials (`data_asof`, `source`, `data_confidence` 1–5, mandatory `data_gaps`, `T_STALE`, `STALE_DATA`). What it lacks is a **classification of gaps by whether they should ever alarm.** Without that, the daily brief will print "no sell-side consensus available for IDX" every day for a year and the operator will learn to skip the section — which is exactly the CDS alert-fatigue path (77–96% override rates).

### Recommended three-tier model (D-13)

| Tier | Definition | Where it appears | Alarms? | Example |
|---|---|---|---|---|
| **A — Structural** | Permanently unavailable for this market or this ticker. Declared once, dated, in `positions/<T>.md` under `## Data gaps` | Position file only. Reproduced in full-coverage reports, never in the daily brief | Never | "No sell-side consensus for this mid-cap"; "Segment-level NIM not disclosed quarterly" |
| **B — Degraded** | A feed is behind its declared freshness contract but no fired trigger depends on it | One standing footer line in every brief | No — but the line is *always* present, so its absence means the renderer broke | `Coverage: OHLCV ✓ · Announce ✓ · Flags ✓ · Financials 2026Q1 (stale 47d) · Flow ✗ (no source)` |
| **C — Blocking** | A gap touches the evidence for a trigger that actually fired, or an always-escalates trigger fired with an unverifiable input | Top of the brief, above decisions | Yes, loudly | "`T_MOVE` fired on CBDK −6.1%; announcement feed stale since 08-02 — cannot attribute" |

### Freshness contracts, not a global staleness rule

Derive staleness per feed, not globally. Suggested contracts (all belong in `IPS.md` or a `policy/data-contracts.yml` so they are versioned and auditable):

| Feed | Expected max lag | Breach tier |
|---|---|---|
| OHLCV | 2h after close (matches the §14.1 KPI) | B, escalating to C if a price trigger fires |
| Announcements | Same trading day; **zero announcements ingested across 3 trading days = C** (§13.2) | B / C |
| `ticker_flags` | Same trading day | C — always, flags gate entry |
| Financials | 90 days (quarterly cadence + filing lag) | B |
| Macro (BI rate, USDIDR) | 1 business day | B |
| Ownership (KSEI) | 45 days (monthly cadence) | A if no source wired at all |

### Two anti-crying-wolf rules

1. **De-duplicate over time.** The *first* occurrence of a Tier-B breach escalates to a visible line; subsequent consecutive days collapse into the footer with a day counter; resolution emits a one-line "recovered" note. Never re-alarm the same unresolved gap.
2. **New hard rule worth adding to the blueprint:** *no rating or conviction change may be committed when a Tier-C gap touches the evidence for the triggering event.* Instead the pipeline writes the delta report with `thesis_status: UNVERIFIED` and a `DECISION_PENDING` flag. This is the mechanism that stops the system from producing confident output on broken inputs — which the stale-data literature identifies as the specific danger ("returns the wrong prediction with exactly the same confidence").

### Where this maps

`data-contracts.yml` + per-feed lag computation → **M1**. Tier rendering in the brief → **M2**. Tier-C blocking of rating changes → **M3** (alongside `record_prediction` enforcement).

---

## 4. Deep dive — human-in-the-loop override and annotation

Definition of done requires ≥1 override with a written reason. The clinical decision support literature is the best available evidence on how this goes wrong: override rates run 77–96%, and where the reason is a dropdown, **37.7% of overrides selected "no overridden reason."** Two conclusions follow directly.

**Conclusion 1 — free text, never a dropdown, never an "other" option.** A picklist collapses to its cheapest entry. The reason field's value is entirely in the prose.

**Conclusion 2 — overriding must be no more expensive than complying.** If accepting the system's assessment costs zero actions and disagreeing costs a file edit and a commit, disagreement goes unrecorded and the system's apparent accuracy is fake. The override path must be a single chat sentence.

### Four override affordances, by kind

| Kind | What it means | Mechanism | Why it matters | Milestone |
|---|---|---|---|---|
| **O-a. Assessment override** | "You said WEAKENED; I disagree" | `append_event(type=OVERRIDE, note=<free text>)` + optional `upsert_position` correcting `thesis_status` | Keeps git state true to the operator's actual belief. Without it the thesis file drifts into being the *machine's* thesis | M2 |
| **O-b. Materiality override** | "This trigger is noise for this name" | `mute_trigger(ticker, trigger_id, until=<date>, reason)` — **expiry mandatory, max 90 days** | The highest-value override kind. Each one is a labelled datapoint for threshold tuning and directly serves the 15–35% trigger-precision KPI. Permanent mutes are forbidden because they reproduce alert blindness | M2 (D-12) |
| **O-c. Risk-block override** | "The engine blocked this and I did it anyway" | `append_event(type=RISK_OVERRIDE, note=<reason>, limit=<which>)` — loud, and surfaced in the next weekly risk report until resolved | Code-level limits cannot be overridden *by agents* (correct), but the human can always act at the broker. If the system has no way to record that, portfolio state silently diverges from reality and every downstream check becomes wrong | M2 |
| **O-d. Report annotation** | "This brief missed the point" | `## Operator note` section appended to `reports/daily/<date>.md` | Keeps the disagreement adjacent to the artifact disagreed with and inside the git diff. This is the cheapest possible capture and is what actually gets used | M2 |

### Design notes

- **Grandfathered IPS exceptions are a pre-registered override.** PROJECT.md already resolves the sub-5-position concentration breach this way. Structurally identical to O-c but dated and forward-looking, and it prevents the risk checker becoming wallpaper on day one — the correct instinct.
- **Overrides are labelled training data for M5, not just an audit trail.** This is the reason the override log must exist at M2 even though nothing consumes it until M5. Twelve months of O-b records are the empirical basis for retuning the 16 thresholds; if they aren't captured from day one they don't exist later.
- **Track the override *rate*, not just the count.** Blueprint §14.4 tracks count. A rate near 0% means the operator has stopped engaging (blind acceptance); a rate above ~30% means the thresholds or the rubric are wrong. Both are actionable; a raw count is not.

---

## 5. Deep dive — IDX-specific features with no US-market analogue

Verified findings, with the feature each implies.

| Finding | Confidence | Feature implication | Milestone |
|---|---|---|---|
| **Lot size = 100 shares**, regular market | HIGH | Tranche and position sizing must be **lot-rounded**, otherwise D1's numbers are unactionable. Cheap to add, embarrassing to omit | M2 (risk/sizing) |
| **ARB standardised at 15% across Main/Development/Acceleration boards + ETFs/REITs, effective 2025-04-08**; ARA still varies by price band | HIGH (ARB) / MEDIUM (ARA bands) | (a) A stop below a plausible ARB sequence is **not executable** — stops need an ARB-risk annotation; (b) "closed at ARB" is a distinct market state from a normal decline and should be its own flag, not folded into `T_MOVE`. **This is a genuine gap in the blueprint's 16 triggers** | M1 (detect) / M2 (new trigger `T_ARB`) |
| **UMA is a warning notice, issued frequently** (IDX publishes batches — e.g. 11 stocks flagged in a single week) | HIGH | UMA must **block increases and force review, not force exit**. Blueprint's §7.3 treatment is right. But because UMA is frequent, it must not be the loudest thing in the brief every week — Tier-B/C logic from §3 applies | M1 / M2 |
| **Multiple special notation letters can apply to one ticker simultaneously**; new "P" notation for free-float failure phasing in from 2026-11-30 (Acceleration) / 2027-04-30 (Main & Development) | HIGH | `special_notation` must hold a **set of codes**, not one letter. Risk check is "any notation present", never a match on a specific letter. Free-float becomes a monitorable field | M1 |
| **Full Call Auction / Papan Pemantauan Khusus rules are actively being revised — IDX targeting Q3 2026**, with 3 of 11 criteria proposed for removal (free float, low liquidity, long halts) | HIGH | **Do not encode the criteria list.** Store the raw exchange-published flag and the raw notation string; treat the criteria as the exchange's business, not yours. A criteria-replicating implementation will be wrong within a quarter | M1 |
| **HMETD is common and severely dilutive** — a 2025 IDX rights issue diluted non-participants by up to 57.14% | HIGH | Confirms the CA replay test is load-bearing, not optional. Also: `T_CA` firing 5 days before ex-date must produce an **explicit participate/decline prompt with a deadline**, not a passive note | M1 (test) / M2 (trigger + calendar) |
| **IDX 2026 has 239 trading days / 14 holidays, and dates change with government cuti bersama announcements** | HIGH | The trading calendar must be **fetched, not hardcoded** (Sectors.app publishes one; IDX publishes the official). A wrong calendar breaks the every-trading-day brief guarantee and generates false staleness alarms | M1 |
| **IDX's terms reportedly prohibit crawling/scraping**, and idx.co.id returns HTTP 403 to non-browser clients (observed during this research). A widely-used community IDX dataset states explicitly that BEI prohibits scraping and therefore updates manually | MEDIUM-HIGH (403 observed directly; ToS claim is third-party) | **Highest-risk item in M1.** The announcements feed needs either a licensed path (IDX Data Services / data.idx.co.id / TICMI) or a vendor (Sectors.app, Invezgo) that already holds the licence. Design the feed behind an abstract interface with a **manual-entry fallback** so an announcement can always be recorded by hand. Belongs in PITFALLS too | M1 |
| **Foreign flow is more available than PROJECT.md assumes.** IDX publishes market-wide net foreign purchase in its monthly/digital statistics, and per-ticker foreign buy/sell appears in the daily trading-summary and broker-summary files; vendors (Sectors.app, Invezgo, IDXAlpha) resell it | MEDIUM | The Appendix A.1 brief header (`Foreign net +Rp 412bn`) is **market-wide and obtainable free** — build it at M2 as pure context, not as a signal. Per-ticker flow stays deferred with A3 (M4). Recommend correcting PROJECT.md's "no foreign-flow data" to "no *per-ticker* foreign-flow data on the free tier" | M2 (header) / M4 (per-ticker) |
| **KSEI monthly ownership** available from KSEI and resold by vendors (Invezgo, StockMap, IDXAlpha) | MEDIUM | Consistent with deferring A3 to M4. Schema already exists (`ownership`); leave it unpopulated rather than half-populated | M4 |
| **Consensus is available for IDX large caps** (e.g. BBRI shows 23 analysts with a 12-month target on aggregators) but effectively absent for mid/small caps | MEDIUM | §13.6's "consensus effectively unavailable" is over-broad. Do **not** build a "vs consensus" feature (AF-adjacent — it invites benchmarking against a number you can't audit), but **do** record per-ticker whether coverage exists, because its absence changes how much you can assume is priced in. One boolean in frontmatter, e.g. `analyst_coverage: NONE\|THIN\|BROAD` | M0 (field) |

---

## 6. Deferred features that are load-bearing for v1

These sit in M4–M6 in the blueprint. Two of them, if genuinely absent from M0–M3, break v1.

| Feature | Blueprint milestone | Verdict | Recommendation |
|---|---|---|---|
| **Bull/bear debate (R1/R2)** | M4 | ⚠ **DEFERRED-BUT-LOAD-BEARING** | Without *any* structural disconfirmation, R3's delta assessment in M3 is a one-sided confirmation engine and `thesis_status` will read INTACT approximately forever — which quietly destroys the O2 objective. §12.3 already names the fallback ("R3 alone with a mandatory bear section"). **Pull that fallback into M3**: R3's output schema gets a mandatory `disconfirming_evidence` section and a mandatory "what would change this assessment" line, both schema-enforced. Cost: near zero. Full R1/R2 isolation stays in M4 |
| **Prediction grading / calibration** | M5 | Correctly deferred — **but recording is not** | Grading needs 30+ matured predictions (~12 months). Recording (TS-12) cannot be backfilled and is already in M0/M3. **Add one micro-feature at M2:** a line in the daily brief listing predictions past `matures_at` and still ungraded. Costs one SQL query, prevents a 12-month grading backlog, and makes M5 a week of work rather than an archaeology project |
| **Weekly screener (P4)** | M6 | Correctly deferred | §12.1 is right: scaling idea generation before idea quality is measurable is the classic mistake. Nothing in M0–M3 depends on it. Note that its "nothing qualified is a first-class outcome" principle generalises to the brief *now* (AF-15) |
| **D1/D2/D3 decision tier** | M4 | Correctly deferred — **but leaves an M3 hole** | In M3, R3 can set `thesis_status: WEAKENED/BROKEN`, and the blueprint routes that to D1→D2→D3, which do not exist yet. **M3 needs an explicit bridge:** a status change writes the delta report, appends the event, records a prediction at the *unchanged* rating, and marks `DECISION_PENDING` for the human. That flag is the human-in-the-loop seam and it is the most likely place for the first real override (Appendix B) to originate |
| **A3 flow analyst** | M4 | Correctly deferred | Blocked on per-ticker flow data anyway. Market-wide foreign net as brief context (§5) is not the same feature and does not un-defer this |
| **`policy/lessons.md` injected into decision prompts** | M5 | Correctly deferred | Create the file empty at M0 so the path is stable and the injection point exists from the start |

---

## 7. Feature dependencies

```
TS-1 Thesis file w/ invalidators          [M0]
    └──enables──> TS-3 Event log          [M0→M2]
    └──enables──> D-2 CI schema validation [M2]
                      └──enables──> TS-10 Risk checks   [M2]
                      └──enables──> D-3 Invalidator→trigger wiring [M2/M3]

TS-5 IDX trading calendar                 [M1]
    └──REQUIRED BY──> TS-4 Every-trading-day brief [M2]
    └──REQUIRED BY──> §3 freshness contracts       [M1]

TS-7 CA-correct adjusted series           [M1]
    └──REQUIRED BY──> every indicator, every price trigger, TS-11 ADTV
    └──validated by──> CA replay test in CI        [M1]

TS-8 Disclosure feed                      [M1]
    └──requires──> compliant IDX access path (§5)  [M1, highest risk]
    └──enables──> AF-14 materiality classification [M3, A4 agent]
    └──enables──> T_ANNOUNCE, T_CA, TS-16 CA calendar [M2]

TS-9 data_asof + source                   [M1]
    └──enables──> D-7 mandatory data_gaps          [M1/M3]
                      └──enables──> D-13 three-tier gap surfacing [M2]

TS-6 Vol-normalised thresholds + TS-11 ADTV + D-9 flags  [M1/M2]
    └──enables──> trigger engine (16 rules + T_ARB)      [M2]
              └──enables──> D-4 zero-LLM quiet path      [M2]
              └──enables──> D-6 trigger→analyst routing  [M3]
                                └──requires──> D-5 evidence/decision separation [M3]

TS-12 Prediction recording                [M0/M3]
    └──enables──> D-8 no-rating-without-prediction [M3]
    └──REQUIRED BY──> M5 grading & calibration     [deferred — unbackfillable]

TS-18 Override record + D-12 expiring mutes [M2]
    └──enables──> threshold retuning               [M5]
    └──enables──> Appendix B definition of done    [M2+]

TS-13 Delivery push                        [M2]
    └──enables──> D-14 brief acknowledgement       [M2]
              └──enables──> honest read-rate KPI + time-to-decision KPI

CONFLICTS
AF-4 P&L-forward view      ✗ conflicts with ✗  TS-1/O5 (thesis-forward, low turnover)
AF-3 per-trigger push      ✗ conflicts with ✗  TS-13 (one daily digest)
AF-10 daily FV refresh     ✗ conflicts with ✗  T_ZONE_IN stability
AF-12 consensus meter      ✗ conflicts with ✗  §13.1 correlated agent error
AF-15 always-full template ✗ conflicts with ✗  O3 noise suppression
```

### Dependency notes

- **TS-5 (calendar) is the sleeper prerequisite.** It looks trivial and it gates the entire TS-4 guarantee. Build it in M1, not M2, and fetch it rather than hardcoding it.
- **TS-7 (corporate actions) sits under everything price-derived.** If it is wrong, every indicator, every trigger, and every `T_ZONE_IN`/`T_STOP` evaluation is wrong, silently. This is why the CA replay test is a CI gate and not a nice-to-have.
- **TS-8 (disclosure access) is the highest-risk dependency in M1** because it depends on a third party that may prohibit the access method. Design the manual-entry fallback *first*, so a blocked feed degrades to a Tier-B gap instead of halting M2 and M3.
- **TS-12 is the only feature whose omission is irreversible.** Everything else can be added later at normal cost.
- **TS-18 must precede anything worth overriding.** Build the affordance at M2 alongside the trigger engine; the first overrides will be about trigger noise (O-b), not about LLM assessments.

---

## 8. MVP definition

### Launch with — M0 (manual foundation)

- [ ] **TS-1** Thesis file per holding with explicit falsifiable invalidators — the highest-value feature in the project
- [ ] **TS-3** Event log table in each position file (manual)
- [ ] **TS-12** Prediction ledger as JSONL, one honestly-backdated row per holding — unbackfillable later
- [ ] **TS-17** Claude project pointed at the repo for ad-hoc Q&A — the daily-use surface that carries motivation through M1
- [ ] **D-15** Report shapes fixed by example (already done in Appendix A)
- [ ] `analyst_coverage: NONE|THIN|BROAD` field per position (§5)
- [ ] Empty `policy/lessons.md` so the M5 injection point exists from day one

### Launch with — M1 (data plane)

- [ ] **TS-5** IDX trading calendar, fetched not hardcoded
- [ ] **TS-7** CA-correct adjusted OHLCV + replay test in CI
- [ ] **TS-8** Disclosure feed behind an abstract interface **with a manual-entry fallback**
- [ ] **TS-9** `data_asof` + `source` on every MCP response
- [ ] **TS-11** `adtv20_idr` in the indicator set
- [ ] **D-9** `ticker_flags` storing raw notation *sets*, not parsed criteria
- [ ] Freshness contracts declared per feed (§3)
- [ ] ARB/ARA state detection for `T_ARB` (§5)

### Launch with — M2 (journal + triggers)

- [ ] **TS-4** Brief written every trading day, quiet-day format is the primary format
- [ ] **TS-6** All 16 trigger rules + recommended `T_ARB`
- [ ] **TS-10** Risk checks that fail, with dated grandfathered exceptions
- [ ] **TS-13** One daily push (Telegram or ntfy); quiet-day push is self-contained
- [ ] **TS-14** No-brief-by-19:00 alarm
- [ ] **TS-15** Idempotency on (pipeline, date, ticker)
- [ ] **TS-16** Standing upcoming-CA calendar section
- [ ] **TS-18 / O-a–O-d** Override + annotation affordances, free-text reason required
- [ ] **D-1, D-2** Git-backed writes + CI frontmatter validation
- [ ] **D-4** Zero-LLM quiet path
- [ ] **D-12** Expiring trigger mutes
- [ ] **D-13** Three-tier gap rendering
- [ ] **D-14** Action-day acknowledgement
- [ ] Market-wide foreign-net header line (context only)
- [ ] Ungraded-matured-predictions line (M5 insurance, §6)

### Launch with — M3 (delta pipeline)

- [ ] **D-5** Evidence/decision separation, schema-enforced
- [ ] **D-6** Trigger-class routing, ≤2 analysts, >2 classes escalates
- [ ] **D-7** Mandatory non-empty `data_gaps`
- [ ] **D-8** No rating/conviction change without `record_prediction`
- [ ] **D-11** 5-trading-day cooling-off rule
- [ ] ⚠ **Mandatory `disconfirming_evidence` section in R3 output** (pulled forward from M4, §6)
- [ ] ⚠ **`DECISION_PENDING` bridge** for status changes with no decision tier (§6)
- [ ] Tier-C gap blocks rating changes (§3)

### Add after validation (M4–M5, next milestone)

- [ ] R1/R2 isolated debate with two-round rebuttal — replaces the M3 mandatory-bear-section stand-in
- [ ] D1/D2/D3 decision tier — replaces the `DECISION_PENDING` bridge
- [ ] Prediction grading + calibration report + `lessons.md` injection — **first item, per §12.3**
- [ ] A1/A3 analysts; per-ticker foreign flow and KSEI ownership once a data path exists
- [ ] Trigger threshold retuning driven by 12 months of O-b materiality overrides

### Future consideration (M6+)

- [ ] Weekly screener with "nothing qualified" as a first-class outcome
- [ ] Backtest of the **deterministic trigger set** against 3 years of history (not of the LLM tier — AF-8)
- [ ] Sector-specific rubrics (bank vs miner vs consumer)
- [ ] Bear agent on a different model family (§13.1 mitigation)
- [ ] WhatsApp delivery — only if the Telegram/ntfy habit proves durable and the template/billing overhead is accepted

---

## 9. Feature prioritisation matrix

| Feature | Operator value | Impl. cost | Priority | Milestone |
|---|---|---|---|---|
| TS-1 Thesis + invalidators | HIGH | LOW | **P1** | M0 |
| TS-12 Prediction recording | HIGH (irreversible if skipped) | LOW | **P1** | M0/M3 |
| TS-7 CA-correct series + replay test | HIGH (silent corruption otherwise) | HIGH | **P1** | M1 |
| TS-5 Trading calendar | MEDIUM (gates TS-4) | LOW | **P1** | M1 |
| TS-4 Every-trading-day brief | HIGH | MEDIUM | **P1** | M2 |
| TS-13 + Tier-1 self-contained push | HIGH (the read-rate KPI) | LOW | **P1** | M2 |
| TS-18 Override w/ free-text reason | HIGH (definition of done) | LOW | **P1** | M2 |
| D-4 Zero-LLM quiet path | HIGH (cost + noise) | MEDIUM | **P1** | M2 |
| D-9 IDX flag gating | HIGH (unavailable anywhere else) | MEDIUM | **P1** | M1/M2 |
| D-8 No rating without prediction | HIGH | MEDIUM | **P1** | M3 |
| ⚠ R3 mandatory disconfirming section | HIGH (else confirmation engine) | LOW | **P1** | M3 |
| ⚠ `DECISION_PENDING` bridge | HIGH (else M3 has a dead end) | LOW | **P1** | M3 |
| TS-8 Disclosure feed | HIGH | HIGH + access risk | **P1** | M1 |
| TS-14 Silent-failure alarm | MEDIUM | LOW | **P1** | M2 |
| D-13 Three-tier gap surfacing | MEDIUM-HIGH | MEDIUM | **P2** | M2 |
| D-12 Expiring trigger mutes | MEDIUM-HIGH | LOW | **P2** | M2 |
| TS-16 CA calendar section | MEDIUM-HIGH (irreversible losses) | LOW | **P2** | M2 |
| D-14 Brief acknowledgement | MEDIUM (makes a KPI real) | LOW | **P2** | M2 |
| D-11 Cooling-off rule | MEDIUM (serves O5 directly) | LOW | **P2** | M3 |
| T_ARB trigger + ARB-aware stops | MEDIUM (IDX-only) | LOW-MEDIUM | **P2** | M2 |
| Lot-rounded sizing | MEDIUM | LOW | **P2** | M2 |
| Ungraded-prediction line | LOW now, HIGH at M5 | LOW | **P2** | M2 |
| Market-wide foreign-net header | LOW (context only) | LOW | **P3** | M2 |
| D-3 Fundamental invalidator wiring | HIGH | HIGH | **P3** | M3+ |
| `analyst_coverage` field | LOW | LOW | **P3** | M0 |

---

## 10. Competitor feature comparison

| Feature | Notion/Obsidian templates | Sharesight / Snowball / Ghostfolio | TradingAgents / ai-hedge-fund | OpenBB Workspace | Fatebook / Metaculus | **This system** |
|---|---|---|---|---|---|---|
| Persistent written thesis | ✅ free-text field | ❌ | ❌ (stateless per run) | ⚠ notes on dashboards | ❌ | ✅ schema-validated, git-versioned |
| Falsifiable invalidators | ⚠ prose only | ❌ | ❌ | ❌ | n/a | ✅ wired to triggers |
| Readable change history | ⚠ page history, not diffable | ❌ | ❌ | ❌ | ❌ | ✅ `git log positions/` |
| Corporate action correctness | ❌ | ✅ (Sharesight, ~240 brokers) | ❌ | ⚠ provider-dependent | n/a | ✅ CA replay test in CI |
| Materiality-gated alerting | ❌ | ⚠ price alerts only | ❌ (runs every invocation) | ⚠ manual widgets | n/a | ✅ 16 rules + escalation classes |
| Runs with zero LLM cost on quiet days | n/a | n/a | ❌ | ❌ | n/a | ✅ deterministic engine |
| Portfolio risk limits that **block** | ❌ | ⚠ display only | ⚠ soft risk agent | ❌ | n/a | ✅ code-level, non-overridable by agents |
| Prediction ledger + calibration | ❌ | ❌ | ❌ | ❌ | ✅ Brier + calibration chart | ✅ ledger v1, grading at M5 |
| Structured disagreement | ❌ | ❌ | ✅ bull/bear debate | ❌ | n/a | ⚠ mandatory bear section at M3, full debate M4 |
| Deterministic maths outside the LLM | n/a | ✅ | ⚠ partial | ✅ | n/a | ✅ hard rule, four-plane separation |
| IDX microstructure (UMA/FCA/notation/ADTV-IDR/lots/ARB) | ❌ | ❌ | ❌ | ❌ | n/a | ✅ **the largest single gap vs alternatives** |
| Designed to reduce trading frequency | ❌ | ❌ | ❌ (return-maximising framing) | ❌ | n/a | ✅ O5, quiet-day rate, cooling-off |

**Where this system is deliberately worse:** no broker sync, no tax reporting, no multi-currency net-worth view, no UI, no mobile app, no backtester. All are correct omissions — the first three are Sharesight's job and could be run alongside; the last three are anti-features here.

---

## 11. Confidence register

| Claim | Confidence | Basis |
|---|---|---|
| Friction and outcome aversion are the dominant abandonment causes | HIGH (mechanism) / LOW (the specific "62%" figure) | Multiple practitioner sources agree on mechanism; the 62% statistic traces to a single uncited survey reference — do not quote the number |
| Motivation dips at weeks 2–3, recovers on first visible insight | MEDIUM | Consistent across trading-journal sources; no primary study located |
| Push notifications / attention-grabbing UI increase trading and reduce returns | HIGH | Robinhood attention-induced-trading literature; −4.7% 20-day abnormal returns on top-bought names; gamification +5.17% volume |
| High turnover correlates with underperformance | HIGH | Barber & Odean (2000), JoF: highest-turnover households 11.4% vs 17.9% market; average household turned over 75%/yr |
| Alert fatigue at >10 alerts/day; dropdown override reasons collapse | HIGH | CDS systematic reviews (override 77–96%); 37.7% "no reason selected" in a hospital study |
| Newsletter format drives read rate (bullets, single column, standalone headlines, one CTA) | MEDIUM-HIGH | Multiple 2026 practitioner sources; Axios/Exec Sum patterns; 371% single-CTA figure is vendor-sourced |
| WhatsApp Business API requires approved templates + per-message billing for business-initiated messages | HIGH | Meta developer pricing docs + multiple 2026 vendor guides |
| Claude Routines exist, run on Anthropic infra, research preview since 2026-04-14 | HIGH | Anthropic blog + InfoQ |
| IDX lot = 100 shares; ARB standardised at 15% from 2025-04-08 | HIGH (lot, ARB) / MEDIUM (current ARA bands) | Broker and IDX trading-mechanism pages |
| FCA / Special Monitoring Board rules under revision, targeted Q3 2026 | HIGH | IDNFinancials, Kontan, Fortune Indonesia, IDX press release |
| Multiple special notations may apply to one ticker; "P" notation phasing 2026-11/2027-04 | HIGH | IDX special notation page + Tempo |
| IDX prohibits crawling/scraping; idx.co.id 403s non-browser clients | MEDIUM-HIGH | 403 observed directly in this research; ToS claim is a third-party assertion in a widely-used community dataset — **verify against IDX ToS before building the scraper** |
| Per-ticker foreign flow exists in IDX daily summary files and via vendors | MEDIUM | IDX market-data pages + vendor product pages; not directly downloaded and inspected |
| Consensus exists for IDX large caps, absent for mid/small caps | MEDIUM | Aggregator pages show 23 analysts on BBRI; no systematic coverage census located |
| TradingAgents' reported outperformance should not be relied on | HIGH | Authors' own caveats + community skepticism |

---

## Sources

**Personal journal / thesis tracking**
- Notion investing template marketplace and template roundups (Investion, BudgetBits, TheLoftyConcept, JUDKIN 11-template list, super.so top-10, AlphaTechFinance 2025 mega guide)
- Sharesight, Snowball Analytics, Ghostfolio, Portfolio Performance, Kubera, Capitally comparisons (allinvestview.com, mycapitally.com, stockunlock.com, slashdot software comparisons)
- TIKR "How to build an advanced stock watchlist"; WallStreetZen "Why Price Moved"; MarketDash portfolio-analysis roundup
- Trading journal abandonment: TraderLens "Why Most Traders Fail to Use It Properly (2026)", tradealgo journal guide, TradeZella 2026 guide, daytradingtoolkit journal psychology
- PKM abandonment: douglastoft.wordpress.com "Why I Gave Up on Personal Knowledge Management"

**Multi-agent / OSS finance systems**
- TradingAgents — arXiv 2412.20138; TauricResearch GitHub; DigitalOcean guide
- virattt/ai-hedge-fund — GitHub, DeepWiki architecture page
- FinRobot — arXiv 2405.14767; AI4Finance-Foundation GitHub
- OpenBB Workspace — openbb.co product pages, docs.openbb.co AI features and agents.json reference

**Prediction tracking / calibration**
- Fatebook launch posts (EA Forum, LessWrong); LessWrong "Personal predictions", "Tracking accuracy of personal forecasts", PredictionBook alternatives thread
- Tetlock & Gardner, *Superforecasting* (notes, Life Itself); Cambridge JDM "Forecasting forecaster accuracy"

**Alerting / materiality / decision support**
- Traders Agency price & volume alert design; StockAlarm alert setup guides; Guardfolio portfolio risk alerts; oneuptime alert threshold design
- CDS override literature: JMIR Medical Informatics 2020 systematic review (PMC7400042); Olakotan & Yusof 2021 (SAGE); PMC9754301 CPOE override evaluation; PMC9012024 Saudi hospital alert assessment

**Behavioural finance**
- Barber & Odean (2000), "Trading Is Hazardous to Your Wealth", *Journal of Finance* 55:773–806
- Barber & Odean (1999), "The Courage of Misguided Convictions"
- "Attention-Induced Trading and Returns: Evidence from Robinhood Users"; Iowa working paper on brokerage digital engagement practices; gamification/trading-volume studies

**Data freshness / uncertainty UX**
- Smashing Magazine, "From Data To Decisions: UX Strategies For Real-Time Dashboards" (2025)
- Tacnode "Stale Data: Causes, Detection, Freshness SLAs"; DQOps timeliness checks; Metabase data-freshness SLOs

**Delivery channels**
- Meta developer docs, "Pricing on the WhatsApp Business Platform"; 2026 WhatsApp pricing guides (Blueticks, SetSmart, SleekFlow)
- ntfy vs Gotify comparisons (Pi Stack, JellyWatch); Hacker News ntfy-vs-Pushover thread
- Newsletter design: Inbox Collective 1/5/10 strategy; Dupple 2026 newsletter examples; Design Shifu / Upward Engine layout best practices

**IDX market structure**
- IDX: Special Notation page; Unusual Market Activity page; Trading Hours and Mechanism; IDX Data Services; data.idx.co.id; Watchlist Board Phase II (Full Periodic Call Auction) press release
- IDNFinancials: "IDX to revise Special Monitoring Board and auto rejection rules"; UMA flagging reports
- Kontan / Fortune Indonesia / SWA on Papan Pemantauan Khusus revision (Q3 2026 target)
- Tempo: IDX special notations on listed company codes
- Reanda Bernardi: ARB and trading-halt policy adjustment effective 2025-04-08; AEI auto-rejection explainer; KAF Sekuritas price fraction & auto rejection
- IDNFinancials / Kontan / Kompas on 2025–26 HMETD activity (INET 3:4 rights issue, up to 57.14% dilution for non-participants)
- Trading calendar: Sectors.app IDX trading calendar; calendarlabs/tradinghours/markethours IDX 2026 holiday lists (239 trading days, 14 holidays)
- wildangunawan/Dataset-Saham-IDX (states PT BEI prohibits crawling/scraping; manual updates, CC BY-NC 4.0)
- Vendors: Sectors.app, Invezgo, IDXAlpha, StockMap (KSEI ownership, foreign flow, broker summary)
- Anthropic: "Introducing routines in Claude Code" (2026-04-14); InfoQ coverage

---
*Feature research for: personal semi-automated IDX equity research system*
*Researched: 2026-08-05*
