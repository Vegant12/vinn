# Requirements: VINN — Milestone v2.0 "Cloud, Technical Depth & Idea Generation"

**Defined:** 2026-09-12
**Core Value:** Never lose a thesis or the reasoning behind it — every position has a written, falsifiable rationale in git, and every rated call is logged so decision quality becomes measurable rather than remembered.

**Numbering:** REQ-IDs continue from v1.0 (`.planning/milestones/v1.0-REQUIREMENTS.md`). `SCRN-*` and `REFL-*` reuse IDs v1.0 reserved for deferred M5/M6 work — restated here where v2.0's scope differs from the original wording. `CLOUD-*`, `TA-*` and `DGST-*` are new categories.

## v2.0 Requirements

### Cloud Migration (CLOUD)

- [x] **CLOUD-01**: `idx-data` runs on Cloud Run over streamable HTTP with `min-instances=0`
- [x] **CLOUD-02**: Cloud Run ingress is `--allow-unauthenticated` and FastMCP's `GitHubProvider` OAuth is the sole application-layer gate — validated by a throwaway deploy before the real one, because Google's own tutorial defaults to IAM-gated ingress that Claude's connector cannot satisfy
- [x] **CLOUD-03**: Operator can add VINN as a custom connector in both Claude mobile and Claude desktop and successfully call a read tool
- [x] **CLOUD-04**: PostgreSQL runs on Neon, and the Mac's ETL and daily engine complete their writes over WAN within a measured, agreed wall-clock budget — not "it completed once"
- [x] **CLOUD-05**: Neon cutover is proven by a `pg_dump`/`pg_restore` round trip with per-table row counts reconciled against the 26 MB local baseline
- [x] **CLOUD-06**: Secrets are managed across both environments without the database password appearing in any cloud-environment variable visible to a routine
- [ ] **CLOUD-07**: The daily pipeline still runs to completion on a day when Cloud Run is unavailable — ETL and engine independence proven, not assumed

### Journal Write Safety (JRNL — continues from JRNL-07)

- [x] **JRNL-08**: A `JournalBackend` protocol exists, with a `LocalCloneBackend` implementation satisfying it (Phase 15); `GraphQLBackend` is a separate implementation of the same contract, delivered in Phase 16 under JRNL-11
- [x] **JRNL-09**: `daily_engine.py`'s `_commit_brief`, `_persist_run_log` and `_write_graded`, plus `record_override.py`, commit through `JournalBackend` with a fetch-and-fast-forward check against `origin/main` — closing the gap where they hold only the advisory flock and never call `write_with_cas`
- [x] **JRNL-10**: The GraphQL CAS spike proves a deliberately injected lost-response scenario resolves correctly, verified by re-reading real git history on a scratch repo — not against a mocked client
- [x] **JRNL-11**: `idx-journal` ships a `GraphQLBackend` implementation of the `JournalBackend` contract (JRNL-08), and every journal commit carries a caller-generated idempotency token in its message, so a retry after an ambiguous outcome is distinguishable from a genuine conflict
- [x] **JRNL-12**: A multi-file logical transaction (thesis + event row + prediction row) commits as one GraphQL mutation or none
- [x] **JRNL-13**: A genuine two-writer race is rejected by `expectedHeadOid`, proven against the real API — the same test that validated the flock design

### Technical Analysis — Tier 1, Market Structure (TA)

- [x] **TA-01**: Pivots carry both `formation_date` and `confirmed_date`, and every as-of-today consumer keys off `confirmed_date` so a k=2 Williams fractal cannot leak future information into a "current" claim
- [x] **TA-02**: Market structure labels HH/HL/LH/LL from confirmed pivots and classifies trend as bullish, bearish or sideways
- [x] **TA-03**: Break of Structure and Change of Character are detected by documented deterministic rules
- [x] **TA-04**: Support and resistance levels are clustered into zones carrying type, price range, strength, touch count, source, last-tested date and distance from price — never a single IDR value where the evidence is a zone
- [x] **TA-05**: Breakouts and breakdowns are classified developing / confirmed / weak / failed from close, volume ratio, distance beyond level and subsequent follow-through
- [x] **TA-06**: Weekly and monthly series are derived from stored daily adjusted OHLCV with partial final bars excluded and trading-calendar alignment correct across holidays
- [x] **TA-07**: Cross-timeframe alignment and conflict are summarised deterministically across daily, weekly and monthly

### Technical Analysis — Tier 2, Chart Patterns (TA)

- [x] **TA-08**: Reversal patterns detected — Double Top, Double Bottom, Head and Shoulders, Inverse Head and Shoulders — each with explicit numeric validation criteria
- [x] **TA-09**: Continuation patterns detected — Ascending Triangle, Descending Triangle, Symmetrical Triangle, Bull Flag, Bear Flag, Pennant
- [x] **TA-10**: Wedge patterns detected — Rising Wedge, Falling Wedge
- [x] **TA-11**: Cup and Handle detected with a capped confidence ceiling — it may never solely drive a high-confidence setup classification, because no objective U-versus-V test exists in the literature
- [x] **TA-12**: Every pattern carries a confidence score composed of documented, individually inspectable components
- [x] **TA-13**: Every pattern carries status developing / confirmed / invalidated, plus its neckline or breakout level and an explicit invalidation level
- [x] **TA-14**: The trendline-construction convention is documented in policy as a declared decision, not derived ad hoc per pattern

### Technical Analysis — Tier 3, Confirmation (TA)

- [x] **TA-15**: Volume confirmation evaluates breakouts, breakdowns, pattern confirmations, trend strength, exhaustion and consolidation contraction, reusing existing `vol_ma20` / `vol_ratio` / `obv` / `adtv20_idr` rather than recomputing them
- [x] **TA-16**: Bullish and bearish RSI and MACD divergence are detected over confirmed swing points, never adjacent candles
- [x] **TA-17**: Failed breakouts and breakdowns are detected and linked back to the level and structure engines
- [x] **TA-18**: Momentum-versus-structure conflicts are exposed as structured evidence and never resolved into a directional verdict

### Technical Analysis — Tier 4, Synthesis (TA)

- [x] **TA-19**: Technical setups are synthesised from lower-tier evidence using a documented taxonomy, composed from deterministic evidence rather than LLM opinion
- [x] **TA-20**: Bullish, neutral and bearish technical scenarios are expressed as condition → implication, never as BUY/SELL recommendations
- [x] **TA-21**: Entry, target and invalidation zones are exposed where technically justified, as zones rather than single values, and never as portfolio orders
- [x] **TA-22**: A composite technical evidence score ships **only if** every component and weighting is documented in policy; otherwise only the decomposed sub-scores ship

### Technical Analysis — Engine Discipline (TA)

- [x] **TA-23**: `TA_ENGINE_VER` stamps every TA output, and a calculation change requires an explicit bump enforced by a test rather than a convention
- [x] **TA-24**: Golden tests walk forward through a historical window using only data available as of each date — a snapshot-only test cannot catch repainting
- [x] **TA-25**: Synthetic positive and negative fixtures exist per pattern family, covering correct detection, correct rejection on insufficient shape, developing versus confirmed, invalidated, multiple simultaneous, conflicting, and no-pattern cases
- [x] **TA-26**: Pattern firing rate is instrumented and reported from the first run, so a detector firing on an implausible share of ticker-days is visible rather than silently accepted

### A2 Integration (PIPE — continues from PIPE-18)

- [x] **PIPE-19**: A2 reaches the new TA evidence through bundled MCP tools, preserving its existing tool order and evidence-only contract
- [x] **PIPE-20**: A2's citation-resolution CI check extends to every new evidence type by numeric equality, not mere presence
- [x] **PIPE-21**: A2 remains structurally unable to emit BUY/SELL/HOLD or valuation language despite the far richer payload
- [x] **PIPE-22**: A2's output length and hedge language are bounded, so richer evidence does not simply become longer and more confident-sounding prose

### Risk — Concentration Cap Removal (RISK — continues from RISK-06)

- [x] **RISK-07**: Single-position, sector and top-5 concentration caps are removed from the risk engine
- [x] **RISK-08**: `grandfather.py` and its schema are retired, the `CheckId` literal is narrowed, and `RISK_RULESET_VER` is bumped
- [x] **RISK-09**: `policy/IPS.md` is rewritten to state that no position-size limit applies, with the dated reasoning for the removal preserved on the record rather than deleted
- [x] **RISK-10**: The 68.25% quiet-day rate is either re-measured post-removal or annotated with a dated note marking it pre-removal — it does not silently go stale
- [x] **RISK-11**: Tests for the removed checks are archived rather than deleted, preserving the audit trail of why the caps existed
- [x] **RISK-12**: Liquidity (RISK-02), ticker-flag (RISK-03) and correlated-cluster (RISK-05) checks continue to run and render unchanged

### Reflection and Lessons (REFL)

- [x] **REFL-01**: A reflection agent reads thesis diffs, the override log and stored R3 artifacts, and writes `policy/lessons.md` — restated from v1.0's "reads the graded ledger", which is not yet possible
- [x] **REFL-02**: Lessons are injected into the decision prompt
- [x] **REFL-05**: Every lesson structurally separates OBSERVATION from HYPOTHESIS
- [x] **REFL-06**: A minimum-occurrence floor, set as an operator constant in policy, gates any generalisation from instances to a lesson
- [x] **REFL-07**: `policy/lessons.md` carries a banner naming the actual graded-prediction count, and probability or hit-rate language is banned by a CI check while calibration remains deferred

### Weekly Digest (DGST)

- [ ] **DGST-01**: A weekly digest is committed covering the week's triggers, thesis changes and risk state for existing holdings
- [ ] **DGST-02**: The digest is zero-token pure aggregation with no LLM pass
- [ ] **DGST-03**: A week with nothing material produces a short, honest "nothing changed" digest rather than a manufactured summary

### Screener (SCRN)

- [ ] **SCRN-01**: Candidates are generated in code by hard filters and a composite rank, at zero tokens
- [ ] **SCRN-02**: Hard pre-filters run *before* ranking, not as a post-hoc quality check: `adtv20_idr` floor, Watchlist-board / suspension / UMA exclusion, minimum trading history, and a data-completeness gate
- [ ] **SCRN-03**: The shortlist requires **both** a rank cutoff and an absolute score floor, both declared in `policy/screener.md` before the first production run
- [ ] **SCRN-04**: Returning zero ideas is a first-class outcome, with `nothing_qualified` instrumented and reported from run 1 the way TRIG-06 tracks quiet-day rate
- [ ] **SCRN-06**: A shallow LLM pass runs only on the shortlist of at most 3 names
- [ ] **SCRN-07**: Screener output lands only in `watchlist/` with a schema-enforced `disposition: candidate_for_research` — never in `positions/`, never carrying a rating
- [ ] **SCRN-08**: Universe OHLCV is stored for 1–2 years; TA is computed transiently at screen time; only rankings and the shortlist are persisted — keeping the database inside Neon Free
- [ ] **SCRN-09**: Screener-sourced candidates route through the same minimum-holding-period and turnover machinery as any other candidate
- [ ] **SCRN-10**: A threshold change made after observing candidate volume requires the same version-bump discipline as an indicator change — not a silent retune

### Delivery (DELIV — continues from DELIV-04)

- [x] **DELIV-05**: The daily brief reaches the operator's phone as a push notification
- [x] **DELIV-06**: The push channel is chosen only after a real end-to-end test notification from a real scheduled job to a real installed app
- [ ] **DELIV-07**: The weekly digest and screener output reach the phone on their own cadence
- [x] **DELIV-08**: The mobile connector exposes read tools only — `idx-journal` write tools are excluded by a reviewed, written allowlist, so a decision cannot be committed from a phone
- [x] **DELIV-09**: A CI check asserts the connector's exposed tool scope, by analogy to the existing repo-visibility gate

### Interactive (INT — continues from INT-02)

- [ ] **INT-03**: Operator can ask VINN about the book from Claude mobile and Claude desktop and receive answers citing stored thesis, live indicators and policy limits together

### Backlog Seeds

- [x] **DATA-19**: A general manual-disclosure entry path exists — a Pydantic-validated prompt / validate / append / commit CLI mirroring `scripts/manual_disclosure_entry.py`, plus an ETL loader and an MCP read tool — with CBDK's pre-sales invalidator as its first consumer (SEED-002)
- [x] **IND-08**: Quarterly fundamental ratios are de-cumulated to discrete quarters before any "N consecutive quarters" invalidator is evaluated, with Q4 derived as FY − tw3 and a golden test proving `Q1 + (Q2−Q1) + (Q3−Q2) + (FY−Q3) == FY` (SEED-003)

## Deferred Requirements

Acknowledged, not in the v2.0 roadmap.

### Calibration (REFL)

- **REFL-03**: A monthly calibration report shows hit rate and alpha by conviction level
- **REFL-04**: Calibration slope and Brier score are computed and tracked

Blocked on ledger maturity, not engineering: 3 predictions, 0 graded, first maturing 2026-12-19, against a self-declared 50-graded bar.

### Debate and Decision Tier (DEBATE, DEC)

- **DEBATE-01..05**, **DEC-01..04** — blueprint M4, unchanged from v1.0's deferral.

### Screener Governance

- **SCRN-05**: A rubric auditor checks prompt compliance quarterly — deferred until the screener has run long enough for compliance drift to be observable.

## Out of Scope

| Feature | Reason |
|---------|--------|
| Statistical Brier / calibration-slope reporting | No data. 3 predictions, 0 graded, first matures 2026-12-19. Machinery reports `UNCALIBRATED` honestly instead. |
| Shortening prediction horizons to force grading | Pushes toward more frequent calls; increased trade frequency is the project's named primary failure mode. |
| Moving ETL to Cloud Run | Cloudflare access proven only from residential egress (1250/1250). Datacenter egress untested and is the one thing empirically known to depend on IP reputation. |
| Committing decisions from mobile | DELIV-08. Read-only on the phone directly serves the stay-silent premise and shrinks the first public attack surface to reads. |
| `min-instances >= 1` on Cloud Run | ~$50/month alone — the entire infra budget. |
| Materialising TA for all 963 tickers | ~1.1 GB+ against Neon Free's 0.5 GB ceiling. SCRN-08's transient-compute design avoids both the cost and the storage. |
| M4 debate/decision tier | Unchanged deferral — establish the trigger and data-quality bar first. |
| Phase 4/5 `VERIFICATION.md` backfill | Process gap with strong secondary evidence; not re-opened in v2.0. |
| A UI | Chat plus committed markdown remains the interface. |
| Distributing, selling or publishing any output | OJK licensing. Unchanged, permanent. |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| CLOUD-04, CLOUD-05 | Phase 13 | Pending |
| JRNL-10, JRNL-13 | Phase 13 | Pending |
| CLOUD-01, CLOUD-02, CLOUD-03, CLOUD-06, CLOUD-07 | Phase 14 | Pending |
| JRNL-08, JRNL-09 | Phase 15 | Complete |
| JRNL-11, JRNL-12 | Phase 16 | Complete |
| RISK-07..12 | Phase 17 | Complete |
| REFL-01/02/05/06/07 | Phase 18 | Pending |
| DATA-19, IND-08 | Phase 19 | Complete |
| TA-01, TA-06, TA-23, TA-24 | Phase 20 (TA Foundation) | Complete |
| TA-02, TA-03, TA-04, TA-05, TA-07 | Phase 21 (Tier 1) | Complete |
| TA-08..TA-14, TA-25, TA-26 | Phase 22 (Tier 2) | Complete |
| TA-15, TA-16, TA-17, TA-18 | Phase 23 (Tier 3) | Complete |
| TA-19, TA-20, TA-21, TA-22 | Phase 24 (Tier 4) | Complete |
| PIPE-19..22 | Phase 25 | Complete |
| DELIV-05..09, INT-03 | Phase 26 | Pending |
| DGST-01..03, SCRN-01..04, 06..10 | Phase 27 | Pending |

**Coverage:**
- v2.0 requirements: 74 total
- Mapped to phases: 74
- Unmapped: 0 ✓

## Operator Decisions Recorded at Definition

Four choice points the research surfaced without a single correct answer, resolved 2026-09-12 before roadmapping rather than left to whoever implements the phase:

| Decision | Resolution |
|---|---|
| Cup and Handle + composite technical score | **Both ship, with guardrails** — Cup and Handle at a capped confidence ceiling (TA-11); the composite score only if a documented weighting exists, else decomposed sub-scores only (TA-22). Conditional shipping is what the operator's own brief specified. |
| CAS spike fallback, decided *before* the spike | **Writes stay local, reads go cloud.** If JRNL-10 fails, `idx-journal`'s write path keeps the Mac's proven clone + flock; `idx-data` and journal reads still move to Cloud Run. Coherent with DELIV-08 — since mobile is read-only anyway, this degrades almost nothing. |
| Universe TA storage | **Hybrid.** Materialise TA only for `positions/` + `watchlist/` (~10 MB); store 1–2 years of universe OHLCV (~64–128 MB); compute screener TA transiently and persist only rankings. Stays on Neon Free at ~150–200 MB of 500 MB. Trades instant historical threshold backtesting for zero monthly cost — recoverable, since TA is deterministic. |
| Mobile connector scope | **Read-only.** Writes require the desk (DELIV-08/09). |

Five further decisions were judged phase-planning detail rather than scope: the exact screener floor and cutoff values, ntfy versus Telegram (decide only after a real test notification), the reflection agent's minimum-occurrence floor, the Mac's WAN-write wall-clock budget, and whether the quiet-day rate is re-measured or annotated.

---
*Requirements defined: 2026-09-12*
*Last updated: 2026-09-12 at initial definition for milestone v2.0*
*Last updated: 2026-09-12 — roadmap created: 74/74 requirements mapped to Phases 13-23, zero orphans. See `.planning/ROADMAP.md`.*
