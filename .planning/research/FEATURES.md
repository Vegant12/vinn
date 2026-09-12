# Feature Research — VINN v2.0 (Cloud, Technical Depth & Idea Generation)

**Domain:** Semi-automated personal equity research system for IDX — subsequent milestone adding idea generation, deeper technical analysis, mobile reach, and process reflection to a shipped monitoring system.
**Researched:** 2026-09-12
**Confidence:** MEDIUM-HIGH overall. HIGH on pattern-detection numeric conventions (multiple independent commercial/OSS implementations converge), HIGH on the behavioral-premise risk analysis (direct extension of v1.0's own verified research), MEDIUM on weekly-digest/reflection-agent design (no close domain analogue exists — synthesized from adjacent literature: decision journaling, alert-fatigue research, digest-email UX), MEDIUM on Claude mobile/connector mechanics (fast-moving product surface, verified against current docs where possible).
**Do not re-research:** v1.0's feature landscape (`.planning/milestones/v1.0-research/FEATURES.md`) — thesis format, event log, brief format, override design, delivery-channel comparison, data-gap tiering, IDX microstructure (lots/ARB/UMA/flags) are all settled and shipped. This file is additive only.

---

## 0. How to read this file

Each of the five v2.0 feature areas gets: what real systems do, table-stakes/differentiator/anti-feature classification, complexity, and named dependencies on existing VINN components. The technical-analysis section (§4) is the longest and most load-bearing — it is written to be lifted directly into phase requirements, with numeric criteria and an explicit objectivity rating per pattern, because vagueness there is expensive per the brief.

**The behavioral premise governs every judgment call in this file:** the system's job is to stay silent; >80% of trading days should produce zero action items; a feature that increases trade frequency is a failure, not a success (`PROJECT.md` Context). Every new feature in v2.0 is evaluated against this, not just against "is it useful." Two of the five feature areas (screener, mobile access) carry a structural risk of cutting against it — flagged explicitly where it arises, not buried.

---

## 1. Weekly stock screener

### How serious systematic screeners structure the funnel

Converging pattern across quant screening literature and tooling (Minalyst, quant-investing.com, TIKR, multiple 2026 screener guides): **universe → hard filters → ranking → shortlist**, in that order, never skipped or reordered.

1. **Universe selection first, before any financial metric.** Filter by exchange/board/listing status before touching valuation or momentum — the point is to remove names that are *categorically* ineligible (wrong exchange, wrong instrument type, delisted) before spending compute on ranking them.
2. **Hard filters — few and binary, not many and graduated.** Practitioner convergence: 2–4 hard filters, not twenty. "A screen with too many conditions often returns zero results or a list that is not meaningful" — i.e., over-filtering produces the same false-precision failure as under-filtering, just in the opposite direction. Hard filters exist to make a name *ineligible*, not to rank it.
3. **Ranking is separate from filtering.** Only after the hard-filter pass does a scoring/ranking function run over the surviving set. Serious systems keep this a pure function of already-computed factors (value/quality/momentum-style composites), not a second filtering pass in disguise.
4. **Shortlist size is deliberately small.** Aggregated guidance across sources converges on 15–40 names as a *human-reviewable* research list for a generalist screener over a large universe (thousands of names). VINN's own design goes further — a shortlist of ≤3 feeding an LLM pass, not a human research list — because the constraint here is token budget and analyst-tier discipline (only ≤2 analysts per ticker, PIPE-02/03), not human attention.

### Table stakes for an EM exchange with thin liquidity and special-notation boards

None of the generic screener literature above covers IDX-specific gates — these are the ones that exist for reasons that don't apply on NYSE/NASDAQ screener tooling, and their absence would make the screener actively dangerous (surfacing untradeable or manipulated names):

| Filter | Why table stakes on IDX specifically | VINN source |
|---|---|---|
| **Liquidity floor on `adtv20_idr`** | A name can rank well on every other factor and still be unexitable. This is IDX's single largest gap vs. any generic screener (v1.0 FEATURES.md TS-11/D-9) | `indicators.adtv20_idr` (Phase 4) |
| **Board exclusion/flagging** | `ListingBoard == "Watchlist"` names trade under full periodic call auction — their price action does not behave like continuously-matched names, so pattern/breakout logic computed on them is not comparable. Acceleration-board names (pre-revenue/early-stage) carry different risk characteristics entirely | `ticker_flags` board membership (Phase 3, Spike 2 finding) |
| **UMA / special-notation exclusion or hard flag** | A technically "clean" breakout on a name currently under Unusual Market Activity notice is exactly the situation a screener must not present as an opportunity — it is compute-plane evidence of exactly the kind of manipulation risk the daily risk engine already treats as a hard block (RISK-03) | `ticker_flags` special notation set |
| **Suspension / delisting-date exclusion** | Trivial to forget, catastrophic to miss — a suspended name can still have stale OHLCV rows that look tradeable | `ohlcv` + `DelistingDate` |
| **Minimum trading history** | SMA200, 52-week high/low, and most Tier-1/2 TA-engine outputs (§4) are undefined or misleading with <200–252 bars of history. A recent IPO ranking well on a partial-history technical score is a data artifact, not a signal | `ohlcv` row count per ticker |
| **Data-completeness gate** | Any ticker with a Tier-B/C data gap touching the ranking inputs should be excluded from ranking (not silently scored on nulls), mirroring the existing three-tier gap model (v1.0 FEATURES.md §3) rather than inventing a new one | existing `data_gaps` tiering |

### How practitioners avoid the "always fills its template" failure mode

This is the single most important design question for this feature, and the project has already named the right instrument (`nothing_qualified` circuit breaker) but not yet the mechanism that makes it *fire*. Three things make it real rather than decorative:

1. **Separate the rank-cutoff from the score-floor.** The most common failure mode in template-driven ranking systems is "always return top N" — which guarantees output every run regardless of whether anything is actually good, because rank is relative and always produces a #1. The fix, consistent across systematic screening practice: the shortlist requires **both** (a) being in the top 3 by rank **and** (b) clearing an absolute, pre-declared minimum score on the composite technical-evidence score (§4) *and* the liquidity/fundamental gates. A ticker ranked #1 out of 900 survivors with a mediocre absolute score should not qualify. This is the entire difference between a screener that can return zero and one that cannot.
2. **The floor must be declared in policy before any run, not tuned after seeing results.** If the threshold is adjusted after observing "the screener never returns anything," that is p-hacking the gate, not fixing a bug — the correct response to a low `nothing_qualified` fire rate is to *investigate the threshold's original justification*, not silently lower it (this is exactly SEED-001's own stated test: "if it never fires in 12 weeks, the threshold is wrong" — the diagnostic is time-boxed and named in advance).
3. **Instrument the rate, not just the outcome.** Log `nothing_qualified` as a first-class weekly metric next to qualified-candidate count, the same way v1.0 tracks quiet-day rate (TRIG-06) as a first-class KPI rather than an afterthought. A screener with a 0% `nothing_qualified` rate over 12 weeks is by definition manufacturing candidates, exactly as much as a daily brief with a 0% quiet-day rate would be.

### What a screener that legitimately returns nothing looks like

Not an apology, not a placeholder, not a "closest candidates that didn't quite make it" consolation list (that is the same anti-pattern in a mask — it re-introduces the always-fills-its-template failure one section down). The correct shape, consistent with the project's existing "no triggers fired is a complete brief" convention (v1.0 AF-15 / D-4):

```
Weekly Screener — 2026-09-12
Universe: 963 tickers → 612 passed hard filters → 0 cleared the shortlist floor
nothing_qualified: true
Highest scoring survivor: [TICKER] (score: 41/100, floor: 65) — informational only, not a candidate
```

A single honest line stating the floor was not cleared, with the raw counts, is the complete artifact. No agent should be dispatched when `nothing_qualified` is true — this is the same zero-token-quiet-path discipline (D-4) applied to idea generation instead of monitoring, and it is the mechanism that keeps the screener's cost near zero on the (expected, common) weeks it finds nothing.

### How screener output must be presented so it does not read as a recommendation

This is the point where the project's hardest architectural rule — analysts (A-tier) may not emit ratings — meets a feature explicitly designed to surface *new* names, which is exactly the situation most likely to be treated as "the system telling me what to buy." Concretely:

- The screener's LLM pass over the ≤3 shortlisted names must be **A-tier evidence extraction, not a rating**, structurally identical to A2/A4/A5's existing constraint (no BUY/SELL/HOLD, no valuation language, evidence + citations + `data_gaps` only). There is no new agent tier here — reuse the A-tier contract exactly.
- A qualifying name's only possible destination is `watchlist/` with `status: WATCHLIST` — never `positions/`, never a conviction score, never a prediction-ledger row. Promotion to a position still requires the existing manual `git mv` + written thesis + invalidators process (unchanged from v1.0's watchlist design) — the screener produces a *research lead*, not a *decision*.
- The weekly report should carry an explicit, structural disclaimer as a rendered field (not prose the operator has to remember): something like `disposition: candidate_for_research` as a schema-enforced value, mirroring how `thesis_status` is a constrained enum rather than free text — this makes "not a recommendation" a structural property of the output, not a caveat that can be silently dropped in a future edit.
- No composite "buy score" (AF-5, already forbidden project-wide) — the technical evidence score (§4) is diagnostic and decomposable, feeding *ranking*, not feeding a recommendation surface directly to the operator without an A-tier evidence pass in between.

**Category:** Differentiator (idea generation is the one capability no monitoring-only system has, and doing it with a hard zero-token ranking pass + mandatory-silence circuit breaker is exactly the kind of "join across categories" that made v1.0's design distinctive per the prior research). **Complexity: Large** (per SEED-001's own estimate — new candidate-universe definition, weekly-cadence pipeline distinct from the daily job, a new rubric file `screener.md` already placeholder-referenced in `engine/tests/test_policy_docs.py`, and a materially larger compute/storage footprint — see dependency note below).

**Dependencies:**
- `engine.ingest` universe-wide OHLCV/flow (Phase 3 — already ingests the full ~963-ticker universe, confirmed by DATA-01..05)
- `ticker_flags` (board, special notation, suspension) — Phase 3
- `adtv20_idr`, all 25 indicators — Phase 4, **but currently computed watchlist-only (~40 tickers, ~15 MB)**, not universe-wide
- Fundamental ratios registry — Phase 999.1 (currently populated for held/watched tickers only — same universe-wide gap as indicators)
- New Tier 1–4 technical-setup engine (§4) — this milestone, and the screener is its second consumer alongside A2
- `policy/routing.yml`-style dispatch discipline, reused for the ≤3-name shortlist dispatch
- A-tier agent contract (evidence-only, cited, `data_gaps`) — Phase 9
- **New, not yet built:** a weekly cron distinct from the daily `launchd` job (blueprint referenced Sat 09:00 WIB)

**Architecture flag for the roadmap — universe-wide compute is a new order of magnitude.** STACK.md's own sizing argument for Neon Free (0.5 GB) explicitly assumed indicators stay watchlist-only (~40 tickers, ~15 MB) precisely *because* universe-wide indicator storage was sized at 315 MB (typed columns) to ~800 MB–1 GB (JSONB) — i.e., close to or past the free-tier ceiling on its own, before the new Tier 1–4 structure/pattern/zone tables add anything. The screener requires ranking the full universe on the new TA engine plus liquidity plus fundamentals, weekly. Recommend: **compute the ranking pass transiently** (indicators + structure + patterns computed in-process for the ranking run, not persisted per-ticker indefinitely) and **persist only the current week's shortlist-worthy rows** (or a small rolling window), pruning prior weeks — rather than backfilling and storing daily technical state for 963 tickers forever. This is a genuine scope/cost decision for the roadmap to make explicitly, not an implementation detail to discover mid-phase.

---

## 2. Weekly digest

No close domain analogue exists for "periodic roll-up of a monitoring-only single-user research system" — the closest adjacent literature is digest-email UX (which addresses *scannability*, not *what's worth aggregating*) and the project's own existing daily-brief design discipline, which is the stronger source here.

### What belongs in a weekly roll-up that isn't already in five daily briefs

The daily brief already covers, per-day: triggers fired, risk breaches, CA calendar, data gaps, quiet/action status (v1.0 TS-4/D-13). A weekly digest that merely concatenates five of these is noise, not signal — the digest email literature is unanimous on this point even outside finance ("respect the reader's time by summarizing, not repeating"). What a week-scale view can show that a day-scale view structurally cannot:

- **Aggregate trigger frequency per ticker across the week** — a single `T_RSI` fire on Monday and another on Thursday look unrelated in two daily briefs; "fired 2/5 trading days this week" is a materially different fact and the kind of pattern that should feed a mute decision (O-b) or a lessons-agent observation (§3).
- **Net thesis-status movement for the week** — not a re-print of each day's status, but the delta: "3/3 positions unchanged status all week" (the common case) vs. "BBCA moved INTACT → WEAKENED on Wednesday, still WEAKENED" (a genuine week-level summary a five-day reader would have to reconstruct manually otherwise).
- **Risk-state duration, not risk-state snapshot** — "liquidity warning on X open for the full week" is a fact only visible in aggregate; a single day's risk section can only ever say "warn today."
- **Override/mute activity summary** — how many overrides this week, on what, with what stated reason category — directly useful input to the reflection agent (§3) and to the operator's own sense of whether the system's calibration is drifting.
- **Screener result for the week** — qualified/`nothing_qualified`, folded in as one section of the same weekly artifact rather than a separate delivery (avoids duplicate-channel fatigue, the same anti-pattern v1.0 FEATURES.md §2 already names for delivery channels generally).
- **Ungraded-predictions-nearing-maturity line** — the existing M5-insurance micro-feature (v1.0 FEATURES.md §6) is naturally a weekly-cadence item, not a daily one; a prediction's maturity date doesn't move day to day.

### What makes a periodic digest worth reading vs. ignorable noise

Directly inherited from the daily-brief design principle that already worked for v1.0 (D-4/TS-4): **the digest must be able to be one line, and that must be the common case.** The digest-email literature converges independently on the same idea from a different angle — "keep it under 8–10 key items," "group content around a single idea," "a digest that always fills every section trains the reader to skim past all of them" — which is the commercial-email restatement of AF-15 (always-full-template) the project already rejected for the daily brief. The two literatures agree: **conditional sections, not standing sections.** A section that never renders empty in 12 weeks is evidence the underlying threshold is wrong, exactly the same diagnostic the screener uses for `nothing_qualified`.

### The "nothing happened this week" case

This should be the majority case on a >80%-quiet-day system by construction — if daily quiet-day rate is >80%, most weeks will have zero action-worthy days, and the digest's honest, complete form is:

```
Week of 2026-09-08 — Weekly Digest
3/3 positions unchanged status. 0 risk breaches. 2 trigger fires (both muted, no escalation).
Screener: nothing_qualified (612 passed hard filters, 0 cleared shortlist floor).
0 overrides this week. Next CA: PANI dividend cum-date 2026-09-22.
```

One paragraph, mostly counts, no manufactured narrative. This is the correct "quiet week" analogue to the existing quiet-day brief, and it should be treated with the same seriousness — a digest that pads out a quiet week with restated daily content to feel substantial is the weekly-scale version of the exact failure mode the daily brief was designed against.

**Category:** Table stakes, once triggers/theses/risk exist at all (which they do) — a monitoring system that never summarizes its own week is incomplete in the same way v1.0's TS-4 named for days. **Complexity: Medium.** This is overwhelmingly an aggregation job over already-structured data (`run_log`, event log, ledger, trigger/risk output, override log) — recommend it ship as a **zero-token, pure compute-plane report by default**, exactly like the daily quiet-day brief (D-4), since every input it needs is already typed data with no synthesis judgment required. An LLM narrative pass over the weekly digest is not obviously needed and should not be added unless a specific gap is identified — adding one by default would be scope creep against the project's own cost discipline.

**Dependencies:** `run_log`/event log (Phase 6/9), trigger and risk engine output (Phase 5), `ledger/predictions.jsonl` (Phase 1/4), override/mute log with expiry (Phase 5 TRIG-07, Phase 6 O-a–O-d), screener output (this milestone), delivery channel (§5). No new agent required; a new weekly cron and a new `reports/weekly/` artifact type are the actual new surface.

**Anti-feature risk to flag explicitly:** a weekly digest that becomes a second "highlights" surface competing with the daily brief for attention reintroduces AF-3's alert-fatigue mechanism at a different cadence, and a P&L-forward framing of the week (AF-4) is exactly as harmful weekly as daily. Both are already-established project anti-features; this section does not add new ones, it just notes the weekly cadence doesn't grant an exemption from them.

---

## 3. Reflection / lessons agent

### How forecasting and journaling systems extract lessons before outcomes exist

The best-evidenced practice here, converging across decision-journaling literature (Annie Duke's *Thinking in Bets*/*How to Decide*) and the forecasting-calibration literature already cited in v1.0's research, is a single governing distinction: **"resulting"** — judging decision quality by outcome rather than by the process and information available at decision time — is the named failure mode, and it is *worse*, not better, when there is no outcome yet to launder into a story, because an LLM asked to write a retrospective with zero graded outcomes has nothing to anchor to except inventing a narrative. Duke's prescription (write down reasoning *before* the outcome is known, then review the reasoning against what was knowable, never against what later happened) is a process discipline, not a statistical one — which is exactly what fits this project's actual data state (3 predictions, 0 graded).

### What can be honestly learned from thesis changes and process alone, without graded outcomes

This is a real, non-empty list — the reflection agent is not vacuous just because calibration is deferred:

- **Override patterns.** Which triggers get overridden or muted repeatedly, and what reasons are actually given (free-text, per v1.0's O-b design) — a trigger muted on the same ticker three times with similar reasoning is measurable evidence the threshold, not the operator, may be miscalibrated for that name/sector. This is available today, at any sample size >0.
- **Process latency.** Time from trigger fire to logged decision (`PENDING_DECISION` resolution time) — measurable without any outcome data, and directly serves the existing "time to decision <2 trading days" KPI.
- **Confirmation-engine check on R3's own output.** Is the mandatory `disconfirming_evidence` section in R3's synthesis ever substantive, or does it default to boilerplate? (v1.0 §6 already named the risk that without structural opposition, `thesis_status` reads INTACT "approximately forever.") This is directly auditable from stored R3 artifacts with zero outcome data — arguably the single most valuable check the reflection agent can run, because it's a process-integrity check on the pipeline itself, not a lesson about the market.
- **Grandfathered-exception aging.** Are dated, "temporary" IPS exceptions (the concentration grandfathering the project itself is retiring this milestone) or trigger mutes being renewed indefinitely rather than resolved? This is a mechanical date comparison, not a judgment call.
- **Invalidator-fired-vs-invalidator-written consistency.** Did the thesis's own pre-written falsifiable invalidators actually correspond to what drove a status change, or did the status change on grounds the thesis never named? This is directly measurable by diffing the thesis file's stated invalidators against the citations in the R3 artifact that drove the change — a genuinely load-bearing check, because a thesis whose invalidators never fire and whose status changes for unrelated reasons is a thesis in name only.

### What cannot be honestly learned yet — and must not be simulated

Whether a rating or conviction level was *correct*. That requires graded outcomes, which the project has explicitly and correctly deferred (`PROJECT.md`'s Calibration note: 3 predictions, 0 graded, first maturing 2026-12-19, against the scorecard's own 50-graded bar). **The reflection agent must not produce any statement that implies predictive validity** — no "this call is looking good," no "conviction 4 was justified," nothing that reads as an early, informal substitute for the deferred Brier-score work. If it did, it would quietly reintroduce the exact thing the project decided to defer, just without the statistical rigor that made deferral the honest choice.

### Known failure modes of LLM-written retrospectives, and how they apply here specifically

| Failure mode | General mechanism | How it would manifest in VINN specifically |
|---|---|---|
| **Hindsight bias** | Explaining a past decision using information that was not available at the time it was made | Because there are no graded outcomes yet, the agent cannot commit *outcome*-hindsight-bias — but it can still commit **structure hindsight bias**: reading a thesis-change commit with knowledge of *subsequent* price action (visible in the same OHLCV table) and writing as if that subsequent action explains the earlier decision. Mitigation: the reflection agent's tool access to price data, if any, must be **time-boxed to what was knowable as of the decision's own commit date** — it should read the thesis diff and the artifacts cited *at that time*, not the ticker's current chart |
| **Narrative fitting** | Constructing a single coherent causal story that stitches together disparate, possibly unrelated signals — the mechanism the recent LLM-in-finance bias literature names directly: models are trained to reward fluent, internally consistent text, not faithfully-represented uncertainty | With 3 predictions and a handful of overrides, any sweeping claim ("the operator has become more risk-averse") is almost certainly overfitting a 3-point sample into a trend. Mitigation: require a minimum occurrence count (e.g., ≥3 instances of the *same* pattern) before a lesson may generalize past a single-incident note |
| **Vacuous generalities** | Producing advice too generic to falsify or act on ("be more careful with disclosure timing") | Not measurable, not tied to a specific artifact, and cannot be confirmed or refuted by a later review. Mitigation: every lesson entry must cite the specific commit/event/override it is drawn from, exactly like A-tier evidence citation — a lesson with no citation is invalid by the same discipline that makes an empty `data_gaps` section invalid (D-7) |
| **Cherry-picking / small-N false confidence** | Selecting the most dramatic 1–2 episodes and presenting them as representative | At the current data volume this is close to unavoidable if the agent is asked to always produce a lesson. Mitigation: the agent must be able to say "insufficient sample, no lesson yet" for a given category — the same "must be able to return zero" discipline as the screener's `nothing_qualified` and the daily brief's quiet day, applied to a third surface |
| **Reification of noise as wisdom** | Treating a single data point's narrative as a durable rule | Same root cause as cherry-picking; the fix is structural (see below), not a prompting instruction |

### What structure makes a lessons file useful rather than decorative

1. **Every entry cites its source artifacts** (commit SHA, event ID, override reason, R3 artifact reference) — non-negotiable, matches the project's existing evidence-citation discipline exactly.
2. **Distinguish OBSERVATION from HYPOTHESIS explicitly**, as a structural field, not prose nuance. An OBSERVATION is a measured fact ("`T_RSI` muted on ANTM 3 times in 6 weeks, same stated reason category each time"). A HYPOTHESIS is an untested inference drawn from it ("the RSI threshold may be miscalibrated for high-beta mining names") — and it must remain visibly a hypothesis, ideally with a stated way it could later be confirmed or refuted once calibration data exists, rather than being silently absorbed as settled fact.
3. **A minimum-occurrence floor before any generalization**, stated as policy (e.g., ≥3 instances) — this is the direct structural fix for both cherry-picking and small-N false confidence, and it should be a written constant the way trigger thresholds are, not an implicit judgment left to the model.
4. **Append-only and dated**, matching the git-diff ethos that already governs every other artifact in this project — `policy/lessons.md` should read like `positions/*.md`'s history: a sequence of dated entries, never silently rewritten, so a later calibration pass can go back and check whether an early hypothesis held up.
5. **Explicit "too early to say" sections** for categories where sample size is insufficient — rather than the agent being pressured (by task framing or its own training incentive toward fluent, complete-sounding output) into manufacturing a lesson to fill a section. This is the direct analogue, for this feature, of the screener's `nothing_qualified` and the daily brief's quiet day: **the lessons file must be able to say nothing, honestly, in most sections, most weeks.**

### An architecture nuance worth flagging for the roadmap

The project's existing A/R-tier boundary rule ("researchers may not introduce facts not cited from an A-tier artifact") was designed for R3 synthesizing *fresh* A-tier evidence about a ticker's current state. The reflection agent is a different shape of consumer: it reads **process/state artifacts** — thesis diffs (git history), the override log, and *R3's own past outputs* (which are themselves R-tier artifacts, not A-tier) — rather than fresh A-tier evidence about a ticker. The existing rule doesn't cleanly cover "may an R-tier agent cite another R-tier agent's stored output, or the override log, or raw git history as its evidence base." This should be resolved explicitly as a phase-design decision (most likely: extend the "must cite" rule to cover *any* stored, dated VINN artifact — A-tier, R-tier, or the event/override log — rather than narrowly A-tier only), not left ambiguous.

**Category:** Differentiator (no surveyed system in v1.0's research — Fatebook/Metaculus/CDS literature/trading-journal templates — does structured process-lessons extraction *before* outcome data exists; all of them either wait for outcomes or never formalize the review at all). **Complexity: Medium** — a new read-only R-tier-adjacent agent plus a policy document, but the interesting risk is not implementation difficulty, it's disciplined scope: keeping the agent honestly reporting "insufficient sample" most of the time given only 3 predictions and a handful of overrides exist today.

**Dependencies:** thesis diff history (`git log positions/*.md`, Phase 1), override/mute log (Phase 6, Phase 5 TRIG-07), stored R3/A-tier artifacts (Phase 9), `ledger/predictions.jsonl` (Phase 1/4), `idx-journal` read tools (Phase 8) for structured access rather than raw git parsing where possible.

---

## 4. Technical analysis — deterministic definitions and validation criteria

This section is written for direct use as phase requirements. Every rule below is stated with a numeric or structural test; where the practitioner literature genuinely has no objective definition, that is stated plainly rather than papered over with a plausible-sounding threshold — per the operator's own explicit instruction not to ship "shape-matching that only looks rigorous."

**Foundational point that governs everything below:** every pattern in this list is built on VINN's existing `pivot_high`/`pivot_low` (Williams fractals, k=2). Nothing here should introduce a second, competing pivot-detection method — the market-structure, S/R, pattern, and divergence engines must all consume the same pivot series so their outputs are mutually consistent (the existing project convention: reuse existing indicators, do not duplicate).

### 4.1 Market structure: HH / HL / LH / LL

**Definition (objective, given fixed pivots):** for consecutive pivots of the same type (high-to-high or low-to-high), classify:
- **HH** if `pivot_high[n] > pivot_high[n-1]`
- **LH** if `pivot_high[n] < pivot_high[n-1]`
- **HL** if `pivot_low[n] > pivot_low[n-1]`
- **LL** if `pivot_low[n] < pivot_low[n-1]`

**Bullish structure:** the most recent confirmed sequence is HH followed by HL (or a run of both). **Bearish:** LH followed by LL. **Sideways/range:** neither condition holds for the required run length, *or* consecutive same-type pivots fall within an equality tolerance (see below) rather than clearly higher/lower.

**The one genuinely subjective element here, and the recommended fix:** raw price comparison (`>`/`<`) with zero tolerance will classify near-identical pivots (e.g., two highs 0.3% apart on a low-volatility name) as a "higher high" that is really noise. Recommend an explicit **equality band**: two consecutive same-type pivots within `max(0.5 × ATR(14), 0.5%)` of each other are classified as **equal**, contributing to "range" rather than to HH/LL. This constant must live in a declared policy file (consistent with the project's existing `policy/*.yml` registry convention, e.g. Phase 999.1's fundamental-ratios registry) and be golden-tested across multiple tickers of different volatility profiles — not tuned per ticker, which the operator's brief explicitly warns against.

**Objectivity: HIGH**, given the pivot source and one documented tolerance constant.

### 4.2 Break of Structure (BOS) vs. Change of Character (CHoCH)

Standard published definitions (converging across ICT/SMC literature, which is the closest thing this space has to a canonical published vocabulary for these two terms specifically):

- **BOS** = price breaks a prior swing point **in the direction of the currently-classified trend** → confirms continuation.
- **CHoCH** = price breaks the **most recent minor swing point that was sustaining the current trend, against that trend's direction** → the first structural signal of a possible reversal.

**Deterministic implementation:** maintain a `trend_state ∈ {bullish, bearish, range}` computed from §4.1. A new pivot break is classified BOS if it extends `trend_state`'s direction (e.g., a new HH while bullish), CHoCH if it breaks the most recent HL (while bullish) or LH (while bearish) — i.e., breaks the pivot that was the last piece of evidence for the *current* trend. A confirmed CHoCH flips `trend_state`.

**Break confirmation rule (this is where most implementations go wrong and must be explicit):** a "break" must be a **close** beyond the pivot level, not an intrabar wick poke — consistent with the false-breakout literature's own convention that a close-based test, not a touch-based test, is what distinguishes a real break from noise. Recommend classifying a break as `developing` until it holds for a minimum number of subsequent closes (document the exact bar count as policy, e.g. 2), then `confirmed`.

**Objectivity: HIGH**, conditional on the trend-state machinery and the close-based break rule both being fixed and documented — this is not inherently subjective, but it *is* two design choices (what counts as "the most recent minor swing," and the confirmation bar count) that must be nailed down in policy, not left to a per-implementation guess.

### 4.3 Consolidation / breakout / breakdown / retest

- **Consolidation:** price remains within an identified support/resistance zone (§4.4) for ≥ a minimum bar count (document, e.g. 10 bars) without a confirmed break.
- **Breakout/breakdown:** a confirmed close beyond the zone boundary, classified further by quality (§4.5).
- **Retest:** after a confirmed breakout, price returns to within the broken zone's width of the former boundary within a bounded window (document, e.g. ≤10 bars) — **successful retest** if it does not close back through the level; **failed retest** (≡ failed breakout, §4.9) if it does.

**Objectivity: HIGH** — this is a direct composition of §4.4/§4.5/§4.9, not a new judgment surface.

### 4.4 Support/resistance zone engine

**Sources to cluster (per the operator's own list):** significant pivot highs/lows, 52-week high/low, SMA200, prior confirmed breakout/breakdown levels.

**Significance filter (needed before clustering, not optional):** not every k=2 fractal pivot deserves to anchor a zone — recommend a **prominence filter**: a pivot only qualifies as a zone anchor if it is also a local extreme over a wider window (e.g., the most extreme point within a rolling ±20-bar window), which distinguishes a "meaningful swing" from micro-noise the k=2 fractal alone would over-generate.

**Clustering rule:** sort all qualifying anchor prices; merge two anchors into one zone if their price difference is ≤ a documented tolerance (recommend `ATR(14) × 0.5`, consistent with the tolerance conventions found across multiple commercial S/R-clustering implementations, which converge on ATR-normalized or ~0.3–2% bands rather than fixed IDR amounts — appropriate given IDX price levels span orders of magnitude across the universe). Zone bounds = min/max of merged anchor prices; **never render a zone as a single-price level** — the operator's brief explicitly warns against pretending a level is precise to one IDR value when the underlying evidence is a zone, and this is a correctness requirement, not a style preference.

**Zone metadata (as specified):** `type`, `price_low`, `price_high`, `strength` (recommend: a function of `touch_count` and recency, documented and fixed), `touch_count`, `source` (list — a zone may be corroborated by more than one anchor type, e.g. a pivot low that also happens to sit near SMA200), `last_tested`, `distance_from_price`.

**Objectivity: MEDIUM.** The clustering *procedure* is fully deterministic and reproducible once the tolerance and prominence-window constants are fixed — but those two constants are genuine policy choices, not derived quantities, and different reasonable choices produce different zones. This must be documented explicitly as a project convention (in a `policy/ta-levels.yml`-style file, following the Phase 999.1 registry pattern) and golden-tested across tickers of differing volatility and price scale, exactly the overfitting risk the operator's brief names directly.

### 4.5 Breakout/breakdown quality classification

Composable, numeric, and directly reuses existing fields (`vol_ma20`, `vol_ratio`, ATR-derived distance):

| Classification | Test |
|---|---|
| **Developing** | Confirmed close beyond zone boundary, but fewer than N subsequent closes have held (document N, e.g. 2) — quality not yet assessable |
| **Confirmed** | Close beyond the boundary holds for ≥N bars, **and** `vol_ratio ≥ 1.5` at the breakout bar, **and** distance beyond the level ≥ a minimum (document, e.g. `0.5 × ATR(14)` or 1% of price, to exclude marginal pokes) |
| **Weak** | Close beyond the boundary holds, but `vol_ratio < 1.0` (below-average volume) — technically a breakout, explicitly flagged as unconfirmed by volume |
| **Failed** | See §4.9 |

Additional corroborating (not gating) factors named in the request — candle behavior (close near the bar's high/low vs. a long wick against direction), momentum agreement (RSI/MACD direction concordant with the break), and broader/multi-timeframe structure agreement (§4.10) — should feed the **confidence** of the classification, not redefine the categories above; keep the primary classification to the numeric gating table so it stays testable, and let the softer factors adjust a secondary confidence label.

**Objectivity: HIGH on the mechanics, MEDIUM on the exact numeric cutoffs** (1.5× volume, N-bar hold, ATR-multiple distance) — these are defensible, well-precedented conventions (consistent with what commercial TA tooling actually ships), but they are chosen thresholds, not physical constants, and must be documented and golden-tested rather than treated as ground truth.

### 4.6 Chart patterns — per-pattern validation criteria

General principle enforced for every pattern below, per the operator's explicit instruction: **no pattern may be confirmed on shape similarity alone.** Every pattern requires (a) a minimum qualifying pivot count, (b) numeric similarity/tolerance tests, (c) a minimum-separation/duration test, (d) an explicit neckline/trendline construction rule, and (e) a breakout-confirmation test with volume — the same five-part discipline the operator's own Double Bottom example lays out, generalized to every pattern in the list.

**Double Top / Double Bottom**
- 2 pivots of the same type, separated by exactly 1 pivot of the opposite type (the neckline pivot) between them.
- Similarity: `|price_2 − price_1| / price_1 ≤ 2–3%` (or `≤ 1.5 × ATR(14)`) — document one, not both, as the enforced test.
- Minimum separation: ≥10–15 trading days between the two same-type pivots (excludes noise); maximum window (e.g., ≤130 trading days / ~6 months) to keep the pattern at "chart pattern" scale rather than a coincidental long-run re-test.
- Minimum reaction depth between the pivots (peak-to-neckline or neckline-to-trough): ≥5% or ≥1×ATR(14).
- Neckline = the price of the single opposite-type pivot between the two same-type pivots.
- **Developing** until a confirmed close through the neckline in the pattern's direction; **confirmed** on that close with `vol_ratio` above threshold; **invalidated** if price exceeds either of the two same-type pivot levels before the neckline breaks (a third higher high invalidates a double top, for example).
- **Objectivity: HIGH** — every test is numeric and reuses the same tolerance/duration constants as §4.1/§4.4.

**Head and Shoulders / Inverse Head and Shoulders**
- 3 alternating pivots (shoulder–head–shoulder), head must exceed both shoulders by ≥ a documented prominence threshold (e.g., `≥1 × ATR(14)` or ≥3–5% beyond the higher shoulder).
- Shoulder symmetry: `|left_shoulder − right_shoulder| / head ≤ 3–5%`.
- Neckline: the line through the two opposite-type pivots between shoulder–head and head–shoulder; may be sloped, but slope magnitude must stay under a documented cap to remain a "neckline" rather than degenerate into an unrelated trendline.
- Time symmetry (shoulder-to-head bar counts comparable, e.g. within 2×) — recommend treating as a **confidence contributor**, not a hard gate, since real formations are frequently time-asymmetric.
- Confirmed on close through the (slope-adjusted) neckline with volume expansion.
- **Objectivity: MEDIUM-HIGH.** The point-based tests (prominence, symmetry) are as objective as the double top/bottom's; the sloped-neckline handling is a genuine added degree of freedom and the one place implementations most commonly diverge — document the exact slope-fitting method chosen (recommend: a straight 2-point line through the two neckline pivots, not a regression) as policy, not left implicit.

**Ascending / Descending / Symmetrical Triangle**
- Requires ≥2 pivot highs and ≥2 pivot lows within the pattern window (4 points minimum) to define both trendlines.
- **Ascending:** upper trendline (through highs) approximately flat (`|slope| ≤` a small documented bound); lower trendline (through lows) rising, slope exceeding a minimum.
- **Descending:** mirror image — lower trendline flat, upper trendline falling.
- **Symmetrical:** both trendlines converge (upper falling, lower rising) with slope magnitudes within a documented ratio of each other (e.g., 0.5–2×) — this "comparable convergence angle" test is the softest numeric criterion in the triangle family.
- **Convergence test (mandatory, not optional):** the price range (upper − lower) at the pattern's start must be measurably wider than at its end (e.g., ≥30–50% narrower) — this is what distinguishes an actual converging triangle from two arbitrary lines that happen to be drawn through four points.
- Minimum pattern duration (e.g., ≥15–20 bars) to exclude noise.
- Confirmed on close beyond the relevant trendline (the flat side for ascending/descending; either side for symmetrical) with volume confirmation.
- **Objectivity: MEDIUM.** The point-selection and convergence tests are objective given fixed rules, but **trendline construction itself is the single largest source of implementation subjectivity in this entire section** — how a line is fit through more than 2 qualifying pivots (simple connection through the extremes vs. a regression fit) is a genuine design choice with no single correct answer in the published literature. Recommend the simplest, most auditable and deterministic choice — a straight line through the two most extreme qualifying pivots, not a regression — and document it explicitly as a project convention, golden-tested the same way indicators are today.

**Bull Flag / Bear Flag / Pennant**
- Requires a preceding **flagpole**: a high-momentum directional move meeting a minimum magnitude in a short window (document, e.g. ≥2–3×ATR move within ≤5–10 bars — an "impulse" test).
- Followed by consolidation: for a **flag**, a channel of two roughly parallel trendlines sloping counter to or sideways against the flagpole; for a **pennant**, a small symmetrical-triangle-style convergence (reuses §4.6's triangle machinery at a smaller scale).
- Duration bound: consolidation should be short relative to the flagpole (e.g., ≤3× the flagpole's duration, with an absolute cap, e.g. ≤20–30 bars) — this is what distinguishes a flag/pennant from a full triangle or wedge, which are allowed to run longer.
- Volume typically contracts during consolidation, expands on breakout in the flagpole's direction.
- **Objectivity: MEDIUM** — same trendline-construction caveat as triangles; the flagpole "impulse" threshold is an explicit, documented, testable constant, which is an improvement over leaving "sharp move" undefined.

**Rising Wedge / Falling Wedge**
- Both trendlines slope in the **same direction** (both rising = rising wedge; both falling = falling wedge) while converging — this is the structural test that distinguishes a wedge from a parallel channel (non-converging, same-direction lines) and from a triangle (one line flat or lines diverging in direction).
- Same convergence and minimum-duration tests as triangles.
- The textbook directional bias (rising wedge → typically bearish; falling wedge → typically bullish) is a heuristic, not a hard rule — recommend reporting it as **context-dependent** (i.e., report the shape and let the setup-synthesis layer, §4.11, weigh it against the prevailing trend), not as an unconditional label.
- **Objectivity: MEDIUM** — same trendline-fitting caveat as triangles/flags.

**Cup and Handle**
- **This is the weakest-founded pattern in the entire list for deterministic detection, and should be treated accordingly.**
- Cup: a long-duration rounding formation (document a bar-count floor appropriate to daily EOD data, e.g. ≥30 trading days), with left/right rim highs roughly equal (tolerance ≤5–10%), and a depth of 12–50% retracement of the move preceding the cup (a documented, deliberately wide accepted range, reflecting how loosely this is defined even in primary TA sources).
- **The "U-shape, not V-shape" test has no universally agreed objective definition anywhere in the surveyed literature.** Recommend an operational proxy — a **dwell-time-near-low** heuristic: the cup's low region must be occupied by price for a minimum number of bars within a tight band of the absolute low (e.g., ≥N bars within 2–3% of the low), which rejects a single-bar V-shaped spike without resorting to curve-fitting or shape-similarity scoring (which the operator's brief explicitly forbids). **This proxy is this project's own convention, not an industry standard, and must be labeled as such in the documentation** — it is a reasonable engineering choice, not a discovered fact.
- Handle: a shallower pullback after the right rim, retracing ≤1/3 of the cup's depth, over a much shorter window than the cup itself (e.g., ≤1/4–1/3 of the cup's duration).
- Confirmed on close above the handle's high with volume expansion (a documented ratio, e.g. `vol_ratio ≥ 1.4`, consistent with the existing indicator field).
- **Objectivity: LOW-MEDIUM — the lowest in this entire section.** Recommend this pattern ship last, with the lowest confidence ceiling of any pattern in the family (i.e., it should never alone drive a "high confidence" setup classification, §4.11), or be explicitly descoped from v2.0 if the roadmap wants to be conservative about the operator's own stated concern — shape-matching that only looks rigorous. This is the one place in the whole request where "we implemented it" and "it is deterministic in a meaningful sense" are genuinely in tension.

### 4.7 Pattern confidence and status

The operator's brief explicitly forbids an arbitrary `87/100`-style score without a defined weighting — this must be honored literally. Recommended structure: a small set of binary/graded sub-checks per pattern (pivot-count met, similarity within tolerance, separation within bounds, volume confirmed, neckline/trendline break confirmed, multi-timeframe alignment agreement), each contributing a fixed, published weight, summing to an ordinal band — **Low/Medium/High**, not a spurious percentage. A percentage implies a precision the underlying tests don't justify (this is the same "don't pretend a zone is a single IDR value" discipline from §4.4, applied to confidence). Status (`developing` / `confirmed` / `invalidated`) is a separate, orthogonal field to confidence — a pattern can be confirmed with low confidence (met the minimum bar but weakly) or developing with high confidence (strong formation, awaiting the breakout test).

### 4.8 RSI / MACD divergence

Standard, well-published, and — given the pivot machinery is already fixed — the **cleanest, most objective item in this entire section**.

- Use the same significant swing pivots as §4.4 (not raw adjacent-candle comparisons, which the operator's brief explicitly warns against).
- **Regular bearish:** price makes HH, RSI/MACD makes LH over the same two pivots.
- **Regular bullish:** price makes LL, RSI/MACD makes HL over the same two pivots.
- Bar separation between the two pivots must fall within a documented window (practitioner convention on shorter timeframes is 5–50 bars; for VINN's daily EOD granularity, document a project-specific window, e.g. 5–60 trading days, and treat pivots outside it as not eligible for a divergence comparison at all).
- **Confirmed vs. detected:** a divergence is only marked `confirmed` once price subsequently breaks a structure level (§4.2/§4.3) in the direction the divergence implied — before that, it is `detected` only. This directly implements the operator's own instruction that divergence "should be treated as supporting evidence, not an automatic signal," as a structural field rather than prose.
- Hidden divergence (price HL + RSI LL below 50, etc.) was not requested in the brief's Tier 3 scope — recommend treating it as an out-of-scope future extension, not a v2.0 requirement, to keep this item's scope matched to what was actually asked for.

**Objectivity: HIGH.**

### 4.9 Failed breakout detection

Directly composed from §4.5's breakout classification: a breakout/breakdown is reclassified **failed** if, having been recorded as `developing` or `confirmed`, price subsequently closes back on the original side of the level within a documented bar window. Practitioner convention on intraday timeframes is a 5-bar window; for daily EOD data, document an explicitly wider window (e.g., 5–10 trading days) rather than porting the intraday convention unscaled. **Objectivity: HIGH** — this is a lookback check over an already-computed event, not a new judgment surface.

### 4.10 Momentum/structure conflicts

A fully mechanical enumerated truth table over already-computed typed fields — e.g. `bullish_structure AND bearish_rsi_divergence → conflict: bullish_structure_vs_bearish_rsi_divergence`; `confirmed_breakout AND NOT volume_confirmation → conflict: breakout_vs_weak_volume`; `bullish_structure AND price_extension_above_sma200 > threshold → conflict: trend_extended`. **Objectivity: HIGH — the cheapest and least ambiguous item in the whole Tier 1–4 list**, provided its inputs (structure, divergence, volume confirmation) are already computed correctly; it adds zero new subjective judgment of its own.

### 4.11 Multi-timeframe (daily/weekly/monthly) alignment

Weekly/monthly bars are a standard OHLC resample of the existing daily series (`open`=first, `high`=max, `low`=min, `close`=last, `volume`=sum) — no new data dependency, matching the operator's own instruction to use existing daily data rather than a new feed. Re-run the *same* structure/pattern/momentum machinery per timeframe (reuse, do not fork a parallel implementation). Alignment classification is then an enumerated combination table over each timeframe's independently-computed trend call (e.g., `daily: bullish, weekly: bullish, monthly: neutral → bullish_short_term_with_higher_timeframe_neutral`).

**One correctness pitfall worth flagging explicitly:** a resampled higher-timeframe bar for the *current*, still-open week or month is provisional — its pivot/trend classification can change before the week or month actually closes. This must be surfaced as an explicit field (e.g., `weekly.provisional: true` until Friday's close, `monthly.provisional: true` until month-end) rather than presented with the same confidence as a settled daily bar. This is a genuine, specific bug class (not a style preference) if omitted — a Tuesday run would otherwise present an incomplete week's structure as final.

**Objectivity: HIGH** on the resampling and reuse; the alignment-label taxonomy itself is an enumeration, not a judgment call, once each timeframe's own call is settled.

### 4.12 Setup synthesis, scenarios, entry/target/invalidation zones, technical evidence score

- **Setup synthesis** is a decision table over already-computed typed evidence (structure + pattern + breakout quality + volume + divergence + multi-timeframe alignment), exactly as the operator's brief specifies — "composed from existing deterministic evidence rather than being an LLM-generated opinion." No new subjective content here beyond what's already been classified above; it is combination logic.
- **Entry/target/invalidation zones:** where a pattern has a *named, standard, measured-move convention* — e.g. double-bottom target = neckline + (neckline − trough); flag/pennant target = breakout point + flagpole height — implement exactly that named convention, since these are genuinely standard and objective within TA literature (not invented). Invalidation level = the pattern's own defined invalidation boundary (e.g., the double-bottom's lower pivot re-breaking). Where no standard measured-move convention exists for a pattern (e.g., triangles' target conventions are looser/more contested in the literature), do not invent one to fill the field — report the zone (support/resistance) without a fabricated price target.
- **Technical evidence score:** the operator's brief is explicit that this must not ship as an arbitrary number, and this is the correct instinct to hold onto through implementation pressure. Recommend treating it as the single item in this whole tier list most likely to be **legitimately descoped or shipped in a reduced form** if a defensible, documented weighting cannot be produced — a decomposable score whose components (`trend_structure`, `pattern`, `volume_confirmation`, `momentum`, `support_resistance`, `divergence`, `multi_timeframe_alignment`, `conflicts`) A2 can inspect individually is fine and matches the request; a single opaque composite number is not, and would be exactly the "Technical score = 87/100" the operator preemptively rejected.

### 4.13 Summary — objectivity by category, for roadmap risk-flagging

| Genuinely objective (given fixed pivots + one documented tolerance) | Deterministic, but policy-parameterized (numeric constants are conventions, not laws — must be documented + golden-tested) | Weakest / most judgment-laden even with a numeric proxy |
|---|---|---|
| HH/HL/LH/LL, BOS/CHoCH (given trend-state machinery), Double Top/Bottom, RSI/MACD divergence, failed breakout, momentum-structure conflicts, multi-timeframe resample + alignment enumeration | S/R zone clustering, breakout/breakdown quality tiers, Head & Shoulders, triangles, flags/pennants, wedges (all share the trendline-construction and threshold-choice caveat) | **Cup and Handle** (the "U vs V shape" test has no agreed objective definition anywhere in the literature — the dwell-time proxy recommended above is this project's own convention); the **single composite technical evidence score** (any weighting is itself a judgment call, and should not ship unless the weighting is written down and defensible, per the operator's own instruction) |

**Category:** Differentiator, and the largest single build in v2.0. **Complexity: Large** across all four tiers combined; individual tiers range Medium (Tier 1 structure/levels, reusing existing pivots) to Large (Tier 2 pattern family, given the trendline-fitting subjectivity that must be resolved and documented per pattern) to Medium (Tier 3 confirmation/divergence/conflicts — mostly composition) to Medium-Large (Tier 4 synthesis — mostly composition, but the evidence-score weighting decision is a real design task, not boilerplate).

**Dependencies:** `pivot_high`/`pivot_low` (Phase 4), `vol_ma20`/`vol_ratio`/`obv`/`adtv20_idr` (Phase 4), SMA200/52-week high-low (Phase 4), `ENGINE_VER` stamping and golden/replay test infrastructure (Phase 4's IND-05 CA-replay-test pattern, directly reusable as the template for pattern golden tests), A2's existing evidence-tier contract (Phase 9) as the consumption boundary — **A2 gains new tools (`get_structure`/`get_levels`/`get_patterns`/`get_setups` or equivalent) but its schema restrictions (no rating, no valuation language, mandatory citation and `data_gaps`) do not change.**

---

## 5. Mobile access

### How people actually interact with a research system from a phone

The realistic answer, given VINN's actual design, is narrower than "mobile access" might suggest, and the current Claude product surface makes this concrete rather than aspirational:

- **Pull:** Claude mobile app reaching a remote MCP server (added via claude.ai web configuration, which syncs to mobile/desktop) lets the operator ask "what's today's brief" or "what's this week's digest" and get an answer grounded in `idx-data`/`idx-journal`'s existing read tools (INT-01, already shipped) — this is a transport change, not a new capability. Reading, ad-hoc Q&A, and acknowledging (`ack`) are all naturally phone-shaped interactions: short, read-then-respond, no synthesis of multiple documents required.
- **Push:** a real notification to the phone. Claude Code's own "Remote Control" feature (shipped April 2026) pushes notifications when a long-running task finishes or needs a decision — but that is Claude Code's own task-completion signal, not a general-purpose delivery mechanism for an externally-scheduled artifact like a daily brief. **VINN's push still needs its own channel** (Telegram/ntfy, exactly as v1.0's research already settled — v1.0 FEATURES.md §2), just re-platformed off the Mac's `alerter` and onto something reachable from anywhere, since the whole point of this milestone's Cloud Run move is that the Mac is no longer the only always-on component. This is not a new design decision, it's an infrastructure-relocation task.

### What's worth doing on mobile vs. deferring to a desk

**Worth doing on mobile:** reading the brief/digest, asking a grounded factual question, acknowledging an action-day brief (`ack`), recording a short override reason via chat (all of these are existing, already-designed chat affordances — INT-01, O-a through O-d — that simply become reachable from a new device).

**Not worth doing on mobile, and should not be encouraged:** editing thesis frontmatter directly, reviewing multi-pattern technical-analysis evidence visually (small screens are a poor fit for zone/pattern review — this is a desk task by nature, not a policy choice), running or reviewing the weekly screener's full shortlist reasoning, anything that requires synthesizing more than one document at once. None of this needs to be *blocked* — it's a UX/ergonomics observation, not a new restriction to build — but the roadmap should not treat "make everything work great on a phone" as a goal; the daily brief/weekly digest/ack loop is the actual mobile surface, not a mobile-optimized version of the whole system.

### What a good push notification for this system contains

Unchanged from v1.0's already-verified design (v1.0 FEATURES.md §2), which should simply carry forward rather than be redesigned:
- **Quiet day (the common case):** the notification body *is* the complete report — `IDX 2026-09-12 · 0 actions · 3 no change · IHSG +0.4% · next: PANI cum-date 09-22`. Zero taps required; being seen on the lock screen is itself "read."
- **Action day:** a ≤200-word push leading with the decision line, plus a deep link into the full artifact — never the reverse (market context first, decision buried).
- **Weekly digest:** the same discipline scaled up — most weeks, a one-line quiet-week summary is the complete notification; only a week with genuine status changes/risk breaches earns a longer push.

**Category:** Table stakes, once the daily brief and weekly digest exist and the operator can no longer rely on being at the Mac to see them (this milestone's own stated motivation — "nothing keeps the Mac awake between the 20:00 and 22:00 launchd fires" was already a known limitation before mobile access was even scoped). **Complexity: Medium** — the delivery *design* is already solved (v1.0), the work here is almost entirely infrastructure (OAuth on both MCP servers via FastMCP's `RemoteAuthProvider`/`JWTVerifier`, Cloud Run deployment, re-pointing the existing push mechanism at a reachable channel) rather than new product design.

**Dependencies:** Cloud Run + Neon migration (this milestone's own first target feature), OAuth connector setup on `idx-data` and `idx-journal`, the existing Telegram/ntfy-style delivery mechanism from v1.0 (currently implemented via `alerter` on the Mac — needs re-platforming, not redesigning), INT-01 ad-hoc Q&A (Phase 8/9), the `ack` callback mechanism (Phase 7 DELIV-04).

### Behavioral-premise risk to flag explicitly — this is the one place in v2.0 where convenience itself is the risk

Making the system reachable from a phone, with materially less friction than opening a laptop and a repo, is a genuine tension against the project's own stated primary failure mode (a system that increases trade frequency). The mechanism is not a new feature request — it's the same one v1.0's own research already identified for push notifications generally (attention-induced trading, Robinhood literature) applied to a new axis: **lower interaction friction, by itself, tends to increase interaction frequency**, independent of whether any single interaction is harmless. Concretely: the same OAuth-reachable MCP that lets the operator ask "what's my brief" from a train platform also lets them ask "should I buy more BBCA" from the same train platform, at a moment when they would not have opened a laptop to ask it. This is not a reason to reject mobile access (`PROJECT.md` has already decided to build it), but it is worth naming as an explicit design constraint for the roadmap: **no new proactive push beyond the existing daily/weekly cadence should be added just because the channel now supports it**, and INT-01's existing "answer from stored thesis + live data + IPS, nulls returned explicitly" contract — which already returns facts, not opinions — is the correct boundary to hold, not loosen, now that it's reachable from more places and more moments.

---

## 6. Cross-cutting feature dependencies

```
Tier 1-4 TA setup engine (§4)               [this milestone]
    └──REQUIRED BY──> Screener ranking (§1)              [zero-token, deterministic]
    └──REQUIRED BY──> A2's new evidence tools (get_structure/get_levels/get_patterns/get_setups)
    └──requires──> pivot_high/pivot_low, vol_ma20/vol_ratio/obv/adtv20_idr, SMA200/52w (Phase 4)
    └──requires──> ENGINE_VER + golden/replay test pattern (Phase 4's IND-05 template)

Screener (§1)
    └──requires──> universe-wide OHLCV/flow (Phase 3 — already ingested)
    └──requires──> universe-wide indicators + TA engine (NEW — currently watchlist-only, ~40 tickers)
    └──requires──> fundamental ratios registry (Phase 999.1 — currently watchlist-only)
    └──requires──> ticker_flags board/notation/suspension (Phase 3)
    └──produces──> watchlist/ entries only, never positions/, never a rating

Weekly digest (§2)
    └──requires──> run_log/event log (Phase 6/9), trigger+risk output (Phase 5), ledger (Phase 1/4),
                    override/mute log (Phase 5/6), screener output (§1)
    └──enables──> reflection agent's override-pattern observations (§3)

Reflection agent (§3)
    └──requires──> thesis diff history (git log, Phase 1), override/mute log (Phase 5/6),
                    stored A/R-tier artifacts (Phase 9), ledger (Phase 1/4)
    └──produces──> policy/lessons.md (append-only, dated, OBSERVATION/HYPOTHESIS-tagged)
    └──BLOCKED FROM──> any statement implying predictive validity (statistical calibration deferred)

Mobile access (§5)
    └──requires──> Cloud Run + Neon migration (this milestone's own infra track)
    └──requires──> OAuth on idx-data + idx-journal (FastMCP RemoteAuthProvider/JWTVerifier)
    └──requires──> existing INT-01 Q&A contract, existing ack mechanism (Phase 7/8)
    └──re-platforms (does not redesign)──> v1.0's Telegram/ntfy two-tier push design

CONFLICTS / RISK FLAGS
Screener "always fills template"      ✗ conflicts with ✗  nothing_qualified circuit breaker (§1) — must be a genuine floor, not a rank cutoff
Weekly digest as second highlight reel ✗ conflicts with ✗  AF-3 (one push per day), AF-4 (thesis-forward not P&L-forward) — already-established v1.0 anti-features, not new ones
Reflection agent stating "call was right/wrong" ✗ conflicts with ✗  deferred statistical calibration — must stay process-only until graded outcomes exist
Cup and Handle "shape matching"       ✗ conflicts with ✗  operator's explicit anti-shape-matching instruction — ship last / lowest confidence ceiling / candidate for descope
Mobile low-friction access            ✗ tension with ✗  behavioral premise (>80% quiet days, no trade-frequency increase) — hold INT-01's factual-only boundary, do not add new proactive pushes
Universe-wide TA/indicator storage    ✗ tension with ✗  Neon Free tier sizing (STACK.md's own 0.5GB argument assumed watchlist-only indicators) — compute transiently, persist minimally
```

---

## 7. Feature classification summary

| Feature | Classification | Complexity | Primary new dependency |
|---|---|---|---|
| Weekly screener — funnel + ranking + shortlist | Differentiator | Large | Universe-wide TA/indicators (new), fundamental ratios (Phase 999.1 extended to universe) |
| `nothing_qualified` circuit breaker, instrumented | Differentiator (the load-bearing safeguard) | Low-Medium | Screener ranking pipeline itself |
| Screener output as watchlist candidate, never a rating | Table stakes (given the screener exists at all) | Low | A-tier evidence contract (Phase 9), `watchlist/` schema (Phase 1) |
| Weekly digest, zero-token by default | Table stakes | Medium | run_log/event log/ledger/trigger-risk output (all existing) |
| "Quiet week" as the honest common case | Table stakes | Low | Same as above |
| Reflection agent — process/override lessons | Differentiator | Medium | Thesis git history, override log, stored R3 artifacts |
| OBSERVATION/HYPOTHESIS structural split in lessons.md | Table stakes (given the agent exists at all) | Low | New policy doc convention |
| Market structure (HH/HL/LH/LL, BOS/CHoCH) | Differentiator | Medium | Existing pivots (Phase 4) |
| S/R zone engine | Differentiator | Medium | Existing pivots + SMA200/52w (Phase 4) |
| Breakout/breakdown quality classification | Differentiator | Medium | vol_ma20/vol_ratio (Phase 4) |
| Multi-timeframe alignment | Differentiator | Medium | Daily OHLCV only (Phase 3), reuse of Tier-1 engine |
| Chart pattern family (Double Top/Bottom, H&S, triangles, flags, wedges) | Differentiator | Large | Pivots + new trendline-construction convention (must be documented) |
| Cup and Handle specifically | Differentiator, weakest-founded — flag for possible descope | Medium-Large | Same, plus a project-invented dwell-time-near-low proxy |
| RSI/MACD divergence | Differentiator | Medium | Existing RSI/MACD indicators (Phase 4), pivots |
| Failed breakout detection | Differentiator | Low-Medium | Breakout classification (this milestone) |
| Momentum/structure conflicts | Differentiator | Low | All of the above, pure composition |
| Technical setup synthesis, scenarios, entry/target/invalidation | Differentiator | Medium-Large | All Tier 1-3 outputs |
| Single composite technical evidence score | Differentiator — ship only if weighting is documented, else descope | Medium | All of the above |
| Mobile pull (ask brief/digest via Claude app) | Table stakes (given cloud MCP exists) | Low-Medium | Cloud Run + Neon migration, OAuth |
| Mobile push (re-platformed delivery) | Table stakes | Low-Medium | Existing v1.0 delivery design, new transport |
| New proactive mobile-specific pushes beyond existing cadence | **Anti-feature** | — | Would reintroduce AF-1/AF-3 on a new channel |
| Real-time/streaming mobile dashboard | **Anti-feature** (already AF-1/AF-11) | — | — |
| Screener "closest candidates" consolation list when `nothing_qualified` | **Anti-feature** | — | Re-introduces always-fills-template failure in disguise |
| Weekly digest as a second daily-brief-strength push | **Anti-feature** (AF-3 analogue) | — | — |
| Reflection agent producing calibration-flavored verdicts pre-grading | **Anti-feature** | — | Undermines the deliberate calibration deferral |
| Any pattern "confidence" rendered as a spurious percentage | **Anti-feature** (operator's own explicit instruction) | — | Use ordinal bands instead |

---

## Sources

**Screener funnel design:** Minalyst "How to Build a Stock Screening Process 2026"; Webull "Stock Screener 2026"; Koyfin "Best Stock Screeners 2026"; quant-investing.com product docs — [minalyst.com](https://minalyst.com/blog/research-guides/stock-screening-process), [webull.com](https://www.webull.com/blog/214-Screener-for-Stocks-How-Stock-Screening-Works-in-2026)

**Chart pattern detection criteria:** ProRealCode double top/bottom detector; MQL5 "Automating Chart Patterns" series (double top/bottom, head & shoulders); QuantInsti "Head and Shoulders Pattern"; QuantConnect H&S detection notebook; LuxAlgo "Head and Shoulder Pattern — New Neckline Tricks"; Trendoscope flag/pennant/triangle documentation; StockCharts ChartSchool "Cup With Handle"; LuxAlgo "Cup and Handle Pattern Success Rates" — [mql5.com](https://www.mql5.com/en/articles/23540), [blog.quantinsti.com](https://blog.quantinsti.com/head-shoulders-pattern/), [luxalgo.com/blog](https://www.luxalgo.com/blog/head-and-shoulder-pattern-new-neckline-tricks/), [chartschool.stockcharts.com](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/cup-with-handle), [docs.trendoscope.com](https://docs.trendoscope.com/flag-and-pennant-chart-patterns/)

**Market structure / BOS / CHoCH:** joshyattridge/smart-money-concepts (GitHub); Smart Money ICT "Break of Structure VS Change of Character"; LuxAlgo "Market Structure Shifts (MSS) in ICT Trading"; Backtrex "ICT Market Structure Shift Guide" — [github.com/joshyattridge/smart-money-concepts](https://github.com/joshyattridge/smart-money-concepts), [smartmoneyict.com](https://smartmoneyict.com/break-of-structure-vs-change-of-character-in-ict/)

**Divergence detection:** TradingView RSI divergence script documentation (NotLazyBear and others); AlgoAlpha "RSI Divergence Trading Strategy" — [algoalpha.io](https://algoalpha.io/blog/rsi-divergence-trading-strategy-how-to-spot-trade-and-avoid-false-signals)

**Support/resistance clustering:** alpharithms "Calculating Support & Resistance in Python using K-Means Clustering"; LuxAlgo "Support & Resistance Zones Strength Classifier" — [alpharithms.com](https://www.alpharithms.com/calculating-support-resistance-in-python-using-k-means-clustering-101517/)

**Failed breakout / false breakout:** LuxAlgo Library "False Breakout: Market Structure Concept"; Titan FX Research "What Is a False Breakout"; PFH Markets "Why Breakouts Fail" — [luxalgo.com/library](https://www.luxalgo.com/library/concept/false-breakout/), [research.titanfx.com](https://research.titanfx.com/technical-analysis/candlestick-chart/what-is-false-breakout)

**Decision journaling / resulting:** Annie Duke, *Thinking in Bets* / *How to Decide* (summarized via grahammann.net book notes and TIP Network interview); Investing Live "Annie Duke on the investing mistakes that quietly destroy most portfolios" — [grahammann.net](https://grahammann.net/book-notes/how-to-decide-annie-duke), [theinvestorspodcast.com](https://www.theinvestorspodcast.com/episodes/the-art-of-decision-making/)

**LLM retrospective / narrative bias:** "Evaluating LLMs in Finance Requires Explicit Bias Consideration" (arXiv 2602.14233); "Can LLM-based Financial Investing Strategies Outperform the Market in Long Run?" (arXiv 2505.07078); "Hindsight bias and investment decisions making — empirical evidence from an emerging financial market" (ResearchGate) — [arxiv.org/html/2602.14233v1](https://arxiv.org/html/2602.14233v1), [arxiv.org/html/2505.07078v3](https://arxiv.org/html/2505.07078v3)

**Digest/email design:** SendPulse "Email Digest Design: Best Practices"; Really Good Emails digest category; Flodesk "Weekly Digest Emails: 10 Great Examples" — [sendpulse.com](https://sendpulse.com/blog/email-digest-design), [flodesk.com](https://flodesk.com/tips/weekly-digest-email-examples)

**Claude mobile / MCP connectors:** Claude Platform Docs "MCP connector"; Claude Code Docs "Continue local sessions from any device with Remote Control"; sunpeak.ai "Claude Connectors Tutorial (July 2026)" — [platform.claude.com/docs](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector), [code.claude.com/docs/en/remote-control](https://code.claude.com/docs/en/remote-control)

**Reused from v1.0 research (not re-verified, cited for continuity):** `.planning/milestones/v1.0-research/FEATURES.md` §2 (delivery/read-rate), §3 (data-gap tiering), §4 (override design), Barber & Odean (2000) and the Robinhood attention-induced-trading literature (behavioral-premise risk analysis), CDS/alert-fatigue systematic reviews.

---
*Feature research for: VINN v2.0 — Cloud, Technical Depth & Idea Generation*
*Researched: 2026-09-12*
