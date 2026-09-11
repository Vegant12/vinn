# Roadmap: IDX Research System

## Overview

The journey runs from a repository that cannot leak, through data that is provably correct, to a deterministic daily brief that is the real product — and only then to the LLM tier that makes it richer. Phase 1 writes down what is currently only in the owner's head and puts the CI guards around it. Phase 2 answers the single highest-risk engineering question in the project (can we reach IDX at all, from the host we will actually run on) before anything is built on top of it. Phases 3–4 build the data plane and gate its completion on a corporate-action replay test, because a corrupted adjusted series computes without error while being wrong. Phase 5 turns that data into a trigger set and a risk verdict, and calibrates it until the system is quiet more than eighty percent of the time. Phases 6–7 deliver the true MVP: a committed markdown brief every trading day, with zero LLM cost and no MCP server — if everything after this point were deleted, the core value would still be met. Phases 8–9 are additive: the MCP layer makes the state interrogable and writable, and the delta pipeline adds judgment on top of evidence that already exists.

This ordering deliberately departs from the blueprint's M0–M6 list. Domain research restructured it: mechanical prediction grading moved forward, the repo-visibility check moved to the front, and the trigger engine was decoupled from the journal service — which turns the MCP work into a parallel track rather than a prerequisite.

**Interface:** CLI, files, and chat. No phase has a UI component — a user interface is explicitly out of scope (PROJECT.md), and committed markdown plus a chat surface is the whole interaction model.

## Phases

**Phase Numbering:**

- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Governance, Policy & Thesis Foundation** - The repo cannot leak, every holding has a falsifiable written thesis, and the prediction ledger is started
- [x] **Phase 2: IDX Access & Host Foundation** - IDX is reachable at production pace from the real host, and access failures degrade instead of crashing (Spikes 1 and 2)
- [x] **Phase 3: Market Data Ingestion** - Five years of IDX truth — prices, turnover, flow, flags, filings, announcements, macro — resumably loaded with provenance
- [x] **Phase 4: Adjusted Series, Indicators & Grading Primitives** - Numbers that are right, proven right across real rights issues, with the prediction grader as a pure function
- [x] **Phase 5: Trigger & Risk Engine** - Deterministic code decides what deserves attention, and is calibrated to stay quiet on >80% of trading days
- [x] **Phase 6: Daily Brief & Ledger Automation** - A committed markdown brief per trading day with zero LLM cost — the true MVP
- [x] **Phase 7: Scheduling, Delivery & Operations** - It runs itself, reaches your phone once a day, and its silence is alarmed
- [x] **Phase 8: MCP Services (idx-data, idx-journal)** - State becomes interrogable in chat and writable through a single doorway that cannot silently overwrite
- [x] **Phase 9: Analysis Pipeline** - On a triggered day, isolated analysts extract evidence and a research manager emits a thesis status (Spike 3)
- [x] **Phase 10: Trigger Calibration & Phase 9 Gate Resolution** (GAP CLOSURE) - TRIG-06's 80% quiet-day floor was not cleared and Phase 9 shipped anyway; get an explicit, current operator decision or a real recalibration (completed 2026-09-02)
- [x] **Phase 11: Schedule the Data & Compute Pipeline** (GAP CLOSURE) - Only the decide/persist/notify half of the daily run is actually scheduled; wire ETL and indicator/adjustment compute in so the system is unattended for real (completed 2026-09-10)
- [ ] **Phase 12: Ledger Write Safety & Grading Fix** (GAP CLOSURE) - Automatic prediction grading has never been observed to work, and its write path bypasses the journal lock (12-01..03 completed 2026-09-10; reopened 2026-09-11 — verification found 9/10 truths, gap-closure plan 12-04 pending)



## Phase Details



### Phase 1: Governance, Policy & Thesis Foundation

**Goal**: The repository is a private, schema-validated home for written investment reasoning — every current holding carries a falsifiable rationale and a backdated prediction row, and the rules the system will later enforce exist in writing.
**Depends on**: Nothing (first phase)
**Requirements**: GOV-01, GOV-02, GOV-03, GOV-04, GOV-05, POL-01, POL-02, POL-03, POL-04, POL-05, STATE-01, STATE-02, STATE-03, STATE-04, STATE-05, STATE-06, STATE-07, STATE-08, STATE-09, STATE-10, STATE-11, LEDGER-01, LEDGER-02
**Success Criteria** (what must be TRUE):

1. A push that would make the repo public, add a binary over 1 MB, commit a `.csv`/`.pdf`/`.png`/`.parquet`, or leak a secret fails CI before it lands, and a force-push or history rewrite to `main` is detected and flagged for recovery (a bypassable local pre-push hook plus after-the-fact CI detection — not a server-side block, since GitHub Free does not support branch protection on private repos; accepted as the v1 posture in 01-VERIFICATION.md, upgrade path to GitHub Pro documented in RUNBOOK.md).
2. Every current holding has a thesis file whose invalidators name an observable event that would prove the thesis wrong, and CI rejects any position file whose frontmatter breaks the Pydantic schema.
3. Changing one frontmatter field produces a one-line diff, the position's event log shows history appended rather than overwritten, and each position carries `analyst_coverage` and a stable internal security id distinct from its display ticker.
4. `policy/IPS.md` and `policy/conviction-scale.md` state in writing what size is permitted, which current breaches are grandfathered and how they exit, what turnover ceiling triggers what pre-committed response, and what probability a conviction of 4 means — so a Brier score is computable retrospectively.
5. The prediction ledger holds one honestly backdated row per existing position, each carrying rating, conviction, horizon, reference price, and the thesis hash at decision time.
6. A parallel `watchlist/` directory exists with its own Pydantic-validated schema (`WATCHLIST | REJECTED`), CI rejects a malformed watchlist file exactly as it rejects a malformed position file, and a documented `git mv` procedure — checked for `security_id` continuity — governs promotion to `positions/`. No watchlist entries are required yet.

**Plans:** 9/11 plans executed

Plans:

- [x] 01-01-PLAN.md — Private remote, LF normalisation, blueprint §4 scaffold incl. `watchlist/` (and no `universe/watchlist.yml`), uv Python project, GOV-01 visibility workflow, RUNBOOK skeleton
- [x] 01-02-PLAN.md — GOV-02 forbidden-extension/size gate and GOV-03 gitleaks scanning (allowlist widened to both thesis directories)
- [x] 01-03-PLAN.md — policy/IPS.md, conviction scale, lessons stub, rubrics, report + security-lifecycle conventions, universe scaffolds *(operator gate on the grandfathering prose)*
- [x] 01-04-PLAN.md — ruamel one-line-diff frontmatter handler serving both directories, plus the golden `position_valid.md` and `watchlist_valid.md` fixtures
- [x] 01-05-PLAN.md — PredictionRow schema, ledger validator, ledger/README.md
- [x] 01-06-PLAN.md — Position schema as a `HOLDING|SOLD` discriminated union, validate_positions, SOLD fixture + 13 negative fixtures
- [x] 01-07-PLAN.md — Watchlist schema as a `WATCHLIST|REJECTED` discriminated union, validate_watchlist (hard-fails on a missing dir), 10 fixtures
- [x] 01-08-PLAN.md — Append-only event-log check, and `security_identity.py` merging STATE-08 immutability with STATE-10 promotion continuity
- [x] 01-09-PLAN.md — GOV-04 pre-push hook, pre-commit config, six-job ci.yml, branch-protection probe, live negative smoke test
- [x] 01-10-PLAN.md — Thesis files for BBCA, BBRI, CBDK *(blocks on operator input)*
- [x] 01-11-PLAN.md — Backdated prediction ledger rows with git blob thesis hashes *(blocks on operator input)*

**Waves:** 1 = {01} · 2 = {02, 03, 04, 05} · 3 = {06, 07, 08} · 4 = {09} · 5 = {10} · 6 = {11}

**UI**: none (files and CI only)

**Notes:** This phase is mostly writing, not coding, and it is the highest-value-per-minute work in the project. The repo-visibility check is the very first task — POJK 6/2026 exposure is the only catastrophic downside here. The prediction ledger is unbackfillable if skipped. **2026-08-07:** adopted a two-directory watchlist design (`positions/` = ever-held, `watchlist/` = never-bought) after a design-change request — see PROJECT.md Key Decisions and `IDX_RESEARCH_BLUEPRINT.md` §5.2/§5.2b. Replanned into 11 plans; the prior 9 are archived under `.superseded-2026-08-07/`. Both schemas are `Literal`-discriminated unions (RESEARCH §L.1), and STATE-10 is enforced by content (`security_id` uniqueness + first-appearance continuity), not by git rename detection, because `git mv` and copy-then-delete produce a byte-identical commit.

### Phase 2: IDX Access & Host Foundation

**Goal**: IDX data is reachable at backfill pace from the host the system will actually run on, the hosting decision is made on evidence rather than assumption, and every access failure mode has a named degraded state instead of a crash.
**Depends on**: Phase 1 (repo skeleton and secrets policy) — the spike work can begin in parallel as soon as the skeleton exists
**Requirements**: ACCESS-01, ACCESS-02, ACCESS-03, ACCESS-04, ACCESS-05, ACCESS-06, OPS-08
**Success Criteria** (what must be TRUE):

1. **Spike 1 resolved.** A sustained, paced session from the candidate production host completes backfill-scale request volume against IDX without the Cloudflare challenge becoming persistent — repeated across several days — and the hosting choice is recorded with that evidence. On failure, the documented fallback ladder (friendlier-ASN VM → Playwright → yfinance-only price data) is chosen explicitly rather than discovered mid-build.
2. **Spike 2 resolved.** The `Remarks` special-notation decode agrees with the notasi khusus page for a dozen known-flagged tickers, or the `ListingBoard == "Watchlist"` plus announcement-filtering fallback is in place instead — either way the flag story for Phase 3 is settled, not open.
3. A challenge page returned mid-run surfaces as a `STALE_DATA` condition naming the affected feed, never as a JSON parse error at character 0 and never as a crashed job; retries are paced with jitter and bounded.
4. The disclosure feed has a working manual-entry path and a wired-but-unimplemented headless-browser interface, so a hard block degrades the pipeline instead of halting it and the escape hatch needs no refactor.
5. No credential appears anywhere in the repository, and the running host reads every secret from outside version control.

**Plans:** 7 plans

Plans:

- [x] 02-01-PLAN.md — curl_cffi/tenacity/pydantic-settings deps, `engine/ingest` package, typed `Ok`/`TextOk`/`StaleData` results and the content-type response classifier (ACCESS-03/04)
- [x] 02-02-PLAN.md — `ManualDisclosureEntry` schema and the `scripts/manual_disclosure_entry.py` CLI prompt-validate-append-commit path (ACCESS-06, D-07)
- [x] 02-03-PLAN.md — `Fetcher` protocol, `CurlCffiFetcher` with session warm-up, tenacity paced/jittered/bounded retry, `PlaywrightFetcher` stub (ACCESS-01/02/04/05)
- [x] 02-04-PLAN.md — `engine/config.py` typed `.env` settings with fail-fast + 600-permission gate, `.env.example`, RUNBOOK OPS-08 procedure (OPS-08, D-06)
- [x] 02-05-PLAN.md — Spike 1 runner, **operator-run backfill-scale paced session**, captured fixtures, verdict + hosting decision *(blocks on operator; D-01/D-03)*
- [x] 02-06-PLAN.md — `Remarks` decoder + `ListingBoard` fallback, Spike 2 cross-validation harness, **operator-run agreement judgement** *(blocks on operator)*
- [x] 02-07-PLAN.md — Spike 2 record, settled flag source for Phase 3, phase contract tests, reconciled 02-VALIDATION.md

**Waves:** 1 = {01, 02} · 2 = {03, 04} · 3 = {05} · 4 = {06} · 5 = {07}

**UI**: none (ETL and infrastructure)

**Notes:** Both spikes gate the entire data plane. Phase 3 must not begin on the assumption that Spike 1 passed. The access layer is written behind an abstract fetch interface so the fallback path is a swap, not a redesign.

### Phase 3: Market Data Ingestion

**Goal**: Five years of IDX-authoritative market history for the watchlist lives in Postgres — prices, real turnover and frequency, foreign flow, ownership, corporate actions, flags, filings, announcements and macro — loaded resumably, idempotently, and stamped with source and as-of date.
**Depends on**: Phase 2
**Requirements**: DATA-01, DATA-02, DATA-03, DATA-04, DATA-05, DATA-08, DATA-09, DATA-10, DATA-11, DATA-12, DATA-13, DATA-14, DATA-15, DATA-16, DATA-17, DATA-18
**Success Criteria** (what must be TRUE):

1. Five years of daily OHLCV plus IDX-**reported** IDR turnover and trade frequency, per-ticker foreign buy and sell, KSEI monthly ownership, and IHSG as a first-class series are queryable for every watchlist ticker.
2. "Was this date a trading day?" is answered by the presence of an IHSG row, never by a weekday calculation or a hardcoded calendar.
3. Ticker flags, special notation stored as a set of individual codes, board membership, and the auto-rejection regime in force are all stored with full daily history rather than current state only, with limit-hit bars flagged.
4. Rerunning any ingestion job for an already-loaded date changes no row counts and creates no duplicates; announcements ingested twice deduplicate by content hash; corporate-action ratios are stored as structured integer pairs, never free text; financial figures are magnitude-normalized at ingest.
5. Every stored fact reports its source and as-of date, and a nightly reconciliation against the independent price source reports divergence as a number rather than failing silently.

**Plans:** 15 plans

Plans:

- [x] 03-01-PLAN.md — Postgres 18 via Docker Compose, `infra/schema.sql` (DATA-05/10/16/17 as constraints), DB settings, live-Postgres test plumbing
- [x] 03-02-PLAN.md — `universe/tracked.yml` (7 tickers, D-01/D-02) and the `CorporateAction` schema whose ratio is a structured integer pair
- [x] 03-03-PLAN.md — `httpx_fetch.py` for BI/KSEI/index endpoints, plus capture of every Wave 0 fixture *(operator runs the capture)*
- [x] 03-04-PLAN.md — `engine/etl` foundation: the single parameterized SQL path, the `(source, run_key)` idempotency gate, shared IDX source calls
- [x] 03-05-PLAN.md — OHLCV + IDX-reported turnover/frequency + foreign flow, resumable backfill, and the DATA-17 idempotency proof
- [x] 03-06-PLAN.md — IHSG as a first-class series and the trading-day oracle (`engine/etl/calendar.py`)
- [x] 03-07-PLAN.md — Ticker flags, special notation as a set, ARA/ARB regime and limit-hit *(operator confirms the regime bands)*
- [x] 03-08-PLAN.md — Announcements with sha256(url+title) dedup and the ~2023-07 retention floor declared as a gap
- [x] 03-09-PLAN.md — KSEI monthly ownership, with zip-bomb and zip-slip guards
- [x] 03-10-PLAN.md — BI 7-day repo rate and USD/IDR (single-request kurs pull; bounded ASP.NET pagination)
- [x] 03-11-PLAN.md — Format-detecting XBRL extractor (both real filing shapes), sector-split field map, financials ETL
- [x] 03-12-PLAN.md — Confidence-gated CA-ratio parser and the `manual_ca_entry.py` fallback CLI
- [x] 03-13-PLAN.md — Corporate actions: yfinance + announcement cross-check + handoff *(operator enters pre-retention actions, incl. BBRI 2021 HMETD)*
- [x] 03-14-PLAN.md — Nightly reconciliation reporting divergence as a number (raw close vs raw close)
- [x] 03-15-PLAN.md — Backfill orchestrator, coverage report, RUNBOOK data-gap register *(operator runs the five-year backfill)*

**Waves:** 1 = {01, 02, 03} · 2 = {04} · 3 = {05, 06, 08, 09, 10, 11} · 4 = {07, 12, 14} · 5 = {13} · 6 = {15}

**UI**: none (ETL)

**Notes:** yfinance is a bulk-backfill accelerator and nightly cross-check only — its HMETD handling is confirmed broken. IDX's own `GetStockSummary` is the authority for value, frequency, flow, and flags.

### Phase 4: Adjusted Series, Indicators & Grading Primitives

**Goal**: Every derived number the system will act on is computed by this project, versioned, golden-tested, and proven correct across real corporate actions — and a matured prediction can be graded by a pure function.
**Depends on**: Phase 3
**Requirements**: DATA-06, DATA-07, IND-01, IND-02, IND-03, IND-04, IND-05, IND-06, IND-07, LEDGER-03
**Success Criteria** (what must be TRUE):

1. **Gate.** A corporate-action replay test asserts adjusted turnover equals raw turnover, ex-date return stays within tolerance, and realized volatility stays within 2× across at least three real historical IDX rights issues — and it runs on every push to `engine/`. The data plane is not complete until this passes. Splits, reverse splits, and bonus shares are covered too, with adjustment factors computed and stored here, never copied from a source.
2. `adtv20_idr` is a median of IDX-reported turnover carrying explicit provenance, so a derived value is visibly marked as derived rather than silently substituted for a measurement.
3. Every trend, momentum, volatility, volume and structure indicator has a golden file, and changing a formula without bumping the indicator version fails CI.
4. A 20-day rolling window over a Lebaran-shortened month counts 20 trading days from the calendar oracle, not 20 weekdays; lot and tick-size utilities have their own golden tests.
5. Given a matured prediction, the grader returns raw return, benchmark return, IHSG-relative alpha, and hit as a pure function a test can call with no database.

**Plans:** 7 plans

Plans:

- [x] 04-01-PLAN.md — ta-lib/syrupy deps, the typed-column `indicators` DDL (D-06), `corporate_actions.subscription_price`, and the `IndicatorRow` contract
- [x] 04-02-PLAN.md — IDX lot/tick-size utilities (IND-07) and the pure-function prediction grader (LEDGER-03, D-04/D-05)
- [x] 04-03-PLAN.md — `CorporateAction.subscription_price`, the BBRI/PANI subscription-price backfill, and the manual-ledger → Postgres import that Phase 3 never built
- [x] 04-04-PLAN.md — `engine/compute/adjust.py`: TERP, share-ratio and compounding factors, plus the live `ohlcv.adj_factor` backfill
- [x] 04-05-PLAN.md — `engine/compute/indicators.py`: the blueprint §7.1 set on the adjusted series, `adtv20_idr`, and calendar-oracle window sizing (IND-06)
- [x] 04-06-PLAN.md — the `indicators` writer, hermetic syrupy goldens, and the two-snapshot `ENGINE_VER` enforcement (IND-03/04)
- [x] 04-07-PLAN.md — the IND-05 replay gate with a negative control, its CI job, and the RUNBOOK gap register

**Waves:** 1 = {01, 02} · 2 = {03} · 3 = {04} · 4 = {05} · 5 = {06} · 6 = {07}

**UI**: none (compute)

**Notes (2026-08-17, planning):** Planning found that `ledger/manual_corporate_actions.jsonl`'s two rights issues were never imported into the Postgres `corporate_actions` table — plan 04-03 builds that path, without which the adjustment engine would compute a clean `adj_factor` of 1.0 across both ex-dates. The IND-05 tolerances are set from real computed numbers (BBRI adjusted ex-date return -2.22%, PANI +9.41%, versus raw -4.60% and -92.23%), and only PANI discriminates — recorded honestly rather than hidden. Rights-issue corruption is the highest-silence risk in the project — it computes without error while being wrong, firing false always-escalating triggers and blinding real ones. That is why criterion 1 is a gate and not a checklist item.

### Phase 5: Trigger & Risk Engine

**Goal**: For any trading date, deterministic code decides which positions deserve attention and whether the book sits inside policy — and it is tuned to say nothing on most days.
**Depends on**: Phase 4 (indicators) and Phase 1 (position files, IPS limits)
**Requirements**: TRIG-01, TRIG-02, TRIG-03, TRIG-04, TRIG-05, TRIG-06, TRIG-07, RISK-01, RISK-02, RISK-03, RISK-04, RISK-05, RISK-06
**Success Criteria** (what must be TRUE):

1. All sixteen trigger rules plus a distinct auto-rejection trigger evaluate for a given date, each firing carries the evidence payload that produced it, and always-escalating triggers are identifiable independently of any LLM tier.
2. **Gate.** Replaying a year of history produces a quiet-day rate above eighty percent, recorded as a number. This must pass before the LLM tier is wired in Phase 9 — untuned thresholds make that tier both unaffordable and noisy.
3. A thin, illiquid name does not fire move or volume triggers on noise, because absolute floors apply alongside ratio thresholds; a trigger can be muted for a named ticker with an expiry date, never permanently.
4. The risk checker returns a verdict rather than an opinion: single-position, sector, and top-five concentration are checked against IPS limits, a grandfathered breach warns without blocking while an equivalent new breach blocks, any ticker flag blocks entry, correlated-cluster exposure warns, and the liquidity gate fails closed when ADTV is derived rather than reported.
5. The engine produces its trigger set and risk verdict reading position files from a shallow git clone with no journal service present — demonstrated by running it with that service deliberately absent.

**Plans:** 12 plans

Plans:

- [x] 05-01-PLAN.md — `TriggerRow`/`TriggerRunRow`/`RiskVerdictRow` contracts, the two ruleset-version stamps, and the three new tables (D-06/D-07)
- [x] 05-02-PLAN.md — `## Portfolio Value` in IPS.md with a fail-closed parser (D-10/D-11) and `policy/grandfathered_breaches.yml` (D-13)
- [x] 05-03-PLAN.md — `policy/muted_triggers.yml`, the `Mute` schema rejecting always-escalating rules, and `is_muted` (TRIG-07, D-08/D-09)
- [x] 05-04-PLAN.md — `TickerFacts`/`RuleResult`/`thresholds.py`, per-ticker absolute floors (D-01/D-02), and the nine price/volume/liquidity/level/technical rules
- [x] 05-05-PLAN.md — the eight corporate/risk/macro/hygiene rules incl. `T_AUTO_REJECT` (TRIG-02) and the `T_COMMODITY` stub (D-12), plus `ALL_RULES`
- [x] 05-06-PLAN.md — `load_holdings` from a shallow clone with no journal service (TRIG-05) and the trigger orchestrator writing `trigger_runs`/`triggers`
- [x] 05-07-PLAN.md — the five pure risk checks and `run_checks`, PASS rows included (RISK-01/02/03/04/06)
- [x] 05-08-PLAN.md — correlated-cluster detection over the adjusted series (RISK-05) and the risk orchestrator writing `risk_verdicts`
- [x] 05-09-PLAN.md — a 252-day replay fixture capture, the `replay_range` harness, and the TRIG-06 gate with its negative control
- [x] 05-10-PLAN.md — the D-04 hand-tuning loop, the calibration record, and the append-only ruleset lock (Pitfall 8)
- [x] 05-11-PLAN.md — the `trigger-replay` and `trig05-no-journal` CI jobs (D-05), RUNBOOK procedures and known-limits register, phase coverage tests
- [x] 05-12-PLAN.md — operator sign-off on the calibrated thresholds and this phase's three judgement calls *(blocks on operator)*

**Waves:** 1 = {01, 02} · 2 = {03, 04, 07} · 3 = {05, 08} · 4 = {06} · 5 = {09} · 6 = {10} · 7 = {11} · 8 = {12}

**UI**: none (compute)

**Notes:** Criterion 5 is what makes Phase 8 a parallel track rather than a prerequisite. Calibration in criterion 2 requires the auto-rejection regime segmentation from Phase 3 to be meaningful. **2026-08-17 (planning):** research found a blocking schema gap — `position_value` in absolute IDR exists nowhere in the repo, so `T_VALUE_DRY` and RISK-02 were uncomputable; plan 05-02 resolves it with a dated `## Portfolio Value` section in `policy/IPS.md` (D-10/D-11). Two rules ship deliberately inert and visibly so: `T_COMMODITY` has no data source (D-12) and the Level-class rules have no subject because all three positions carry null `buy_zone`/`stop`/`targets` by operator choice — both are counted separately from quiet days so they cannot inflate the TRIG-06 gate. `indicators.realized_vol60` is annualized while blueprint §7.2's `stdev(ret_60d)` is daily; the de-annualization is called out explicitly because getting it wrong by sqrt(252) would silently break `T_MOVE` in either direction.

### Phase 6: Daily Brief & Ledger Automation

**Goal**: A single committed markdown file per trading day that a human reads in thirty seconds and acts on rarely — produced with no MCP server, no LLM, and no tokens on a quiet day.
**Depends on**: Phase 5
**Requirements**: BRIEF-01, BRIEF-02, BRIEF-03, BRIEF-04, BRIEF-05, BRIEF-06, BRIEF-07, BRIEF-08, BRIEF-09, LEDGER-04, LEDGER-05, LEDGER-06, LEDGER-07, OVR-01, OVR-02, OVR-03
**Success Criteria** (what must be TRUE):

1. Running the engine for a trading date writes and commits a brief whose quiet-day form is the primary format — complete, self-contained, and costing zero tokens — and it renders market context: index level, currency, market-wide foreign net.
2. The brief separates triggered tickers needing a decision from those needing none, renders risk breaches alongside their contributing positions, and carries the upcoming corporate-action calendar as a standing section.
3. Data gaps render in three tiers — structural, degraded, blocking — so a permanently unavailable feed reads as structural rather than as an alarm; a blocking gap touching the triggering evidence refuses a rating change outright.
4. A matured prediction surfaces in the brief, is graded automatically by the daily engine, and `reports/scorecard.md` regenerates daily with raw counts and no interpretation, under an UNCALIBRATED banner until the declared graded-prediction threshold is passed. CI warns when a HELD position has no open prediction.
5. Any assessment, materiality judgment, or risk block can be overridden with a mandatory free-text reason — never a menu selection — and every override is logged as labelled data for later threshold retuning.

**Plans:** 13 plans (8 original + 3 gap-closure + 2 gap-closure round 2)

Plans:

- [x] 06-01-PLAN.md — `OverrideEntry` schema, `scripts/record_override.py`, the append-only `ledger/overrides.jsonl` (OVR-01/02/03, D-07/D-08/D-09)
- [x] 06-02-PLAN.md — `engine/ledger/store.py` (graded-fields-only rewrite, canonical conviction scale) and `grading.py`'s LEDGER-04 maturity scan + `grade()` wiring (D-10/D-11)
- [x] 06-03-PLAN.md — `engine/brief/gaps.py`: the three-tier gap taxonomy, `TRIGGER_REQUIRED_FIELDS`, and the BRIEF-09 refusal trace (D-01..D-04)
- [x] 06-04-PLAN.md — `engine/brief/scorecard.py` and the first committed `reports/scorecard.md`, reading the existing `conviction-scale.yml` threshold (D-12, D-13 revised)
- [x] 06-05-PLAN.md — `engine/checks/ledger_coverage.py` (LEDGER-07) matched on `security_id`, wired into the `schema` CI job
- [x] 06-06-PLAN.md — `engine/brief/contracts.py` + `render.py`: the pure renderer, evidence-verbatim rendering (D-05/D-06), and two golden snapshots
- [x] 06-07-PLAN.md — `engine/brief/load.py`: the single Postgres read path, tracked-universe market context (D-14), schema-derived column lists
- [x] 06-08-PLAN.md — `scripts/daily_engine.py`, the phase-6 coverage suite, the `daily-engine` CI job and the RUNBOOK procedures
- [x] 06-09-PLAN.md — gap closure: per-source `_SOURCE_MATCHERS` in `engine/brief/load.py::load_stale_feeds` so a STALE_DATA feed classifies DEGRADED for all 8 ETL sources (BRIEF-08)
- [x] 06-10-PLAN.md — gap closure: `--dry-run` write gate (zero DB writes) and `step()`-wrapped load/render/scorecard with a committed `BRIEF UNAVAILABLE` fallback (BRIEF-01)
- [x] 06-11-PLAN.md — gap closure: Jakarta-local `recorded_at`, `BOOK_SUBJECT_CHECKS` imported not hand-copied, typed `record_override.py` (OVR-01/02/03)
- [x] 06-12-PLAN.md — gap closure (WA-01): scoped whole-book carve-out in `OverrideEntry._coherent` for `sector` free-text subjects and portfolio-wide `T_MACRO`/`T_COMMODITY` overrides (OVR-01)
- [x] 06-13-PLAN.md — gap closure (WA-02): `_CONTRIBUTOR_KEYS` gains `'clusters'` plus nesting-aware flattening so a `correlated_cluster` breach names its member tickers (BRIEF-05)

**Waves:** 1 = {01, 02, 03} · 2 = {04, 05, 06} · 3 = {07} · 4 = {08} · gap-closure round 1 = {09, 10, 11} · gap-closure round 2 = {12, 13} (parallel, no file overlap)

**UI**: none (committed markdown is the interface)

**Notes:** This is the point at which the project's core value is met. If Phases 8 and 9 were deleted, "never lose a thesis" and "surface material change within a day" would both still hold. **2026-08-22 (planning):** two CONTEXT.md decisions were amended during plan-phase research. D-13 is superseded — `policy/conviction-scale.md`/`.yml` already declare the 20-graded-prediction UNCALIBRATED threshold (Phase 1 / POL-03), so the scorecard reads that single canonical source rather than adding a second dated value to `policy/IPS.md`. D-14 was added — `ohlcv`/`flow` cover `universe/tracked.yml`'s 7 tickers, not IDX's ~963-ticker exchange, so criterion 1's "market-wide foreign net" renders and is labelled as a **tracked-universe** figure; a true exchange-wide number is new ETL scope and out of this phase. Planning also found that **no combined daily orchestrator exists** — `engine/triggers/engine.py` and `engine/risk/engine.py` are separate CLI entry points — so `scripts/daily_engine.py` is an implicit but necessary deliverable here, which Phase 7's OPS-01 then schedules rather than builds.

### Phase 7: Scheduling, Delivery & Operations

**Goal**: The brief arrives without anyone remembering to ask for it, exactly once a day, and its absence is louder than its failure.
**Depends on**: Phase 6
**Requirements**: OPS-01, OPS-02, OPS-03, OPS-04, OPS-05, OPS-06, OPS-07, DELIV-01, DELIV-02, DELIV-03, DELIV-04
**Success Criteria** (what must be TRUE):

1. The deterministic pipeline runs unattended after close on every trading day, and a rerun keyed to the same date produces the same result rather than a duplicate.
2. A day with no successful run raises an alert from an external dead-man's switch — alerting on absence, not on the presence of a failure — and a partial run surfaces as loudly as a failed one.
3. Exactly one push arrives per day, never one per trigger: the quiet-day push is readable without opening anything, the action-day push is short, deep-links to the full report, and requires an acknowledgement so the read rate is measurable.
4. Normal operation produces roughly one alert per week, and a committed status file gives a human-readable heartbeat of the last run.
5. Every run is logged with status, timing, tickers covered, and token usage.

**Plans:** 6 plans

Plans:

- [x] 07-01-PLAN.md — `RunLogRow` schema, the `ledger/run_log.jsonl` store (idempotent upsert + `ack_at`-only mutation guard), and the D-07 alert-worthiness gate (OPS-02/03/05/06)
- [x] 07-02-PLAN.md — `daily_engine.py` writes/commits the run-log row and `reports/status.md`, plus the `launchd` plist, `run_daily.sh` wrapper and the `pmset`/timezone RUNBOOK procedure (OPS-01/02/03/07)
- [x] 07-03-PLAN.md — `scripts/ack_callback.py`, the DELIV-04 acknowledgement writer with the `ack_at`-only allow-list and one-line commit
- [x] 07-04-PLAN.md — `engine/checks/watchdog_logic.py` (fail-closed pure decision core) and the secret-free `daily-watchdog.yml` dead-man's switch (OPS-04/05/06)
- [x] 07-05-PLAN.md — `scripts/notify_daily.py`: one `alerter` notification per run, self-contained quiet-day body, deep-linked action-day body with an Acknowledge button (DELIV-01..04)
- [x] 07-06-PLAN.md — install `alerter`/plist/`pmset`, observed end-to-end smoke test, alert-response and normal-week RUNBOOK procedures *(blocks on operator)*

**Waves:** 1 = {01} · 2 = {02, 03, 04} · 3 = {05} · 4 = {06}

**UI**: none (push notification and committed markdown)

**Notes:** Together with Phase 6 this completes the MVP. Alert volume is a design constraint, not an ops detail — alert fatigue destroys the read rate the whole system depends on. **2026-08-23 (planning):** research overturned CONTEXT.md D-04's tool assumption — `terminal-notifier` 2.0 removed action buttons and `osascript display notification` never had a per-button callback, so `alerter` (`vjeantet/tap/alerter`) is the only tool that can make DELIV-04's acknowledgement a real interaction rather than an inferred proxy; it is a hard dependency, not a preference. Two further planning decisions: the run-log row is written in a **second** commit after the brief's own, because `committed`/`commit_sha` are facts that do not exist until the brief commit has been made (DELIV-01's "one push per day" is about pushes, not commits); and a non-trading day writes a `SKIPPED` row rather than returning silently, so an absent row means an absent run and nothing else — without which the OPS-04 watchdog cannot tell a market holiday from a Mac that never woke.

### Phase 8: MCP Services (idx-data, idx-journal)

**Goal**: The system's state becomes interrogable in conversation and writable through a single doorway that fails loudly rather than silently overwriting.
**Depends on**: Phase 4 (indicators), Phase 5 (trigger and risk outputs), Phase 1 (position schema). **Runs in parallel with Phases 6 and 7.**
**Requirements**: DSVC-01, DSVC-02, DSVC-03, DSVC-04, DSVC-05, JRNL-01, JRNL-02, JRNL-03, JRNL-04, JRNL-05, JRNL-06, JRNL-07, INT-01, INT-02
**Success Criteria** (what must be TRUE):

1. Asking an ad-hoc question about a holding in chat is answered from the stored thesis, live indicators, and IPS limits together, with every figure carrying its as-of date and source and null values returned explicitly rather than omitted.
2. The read-only service exposes named, typed tools per concern — quotes, history, indicators, financials, announcements, corporate actions, flow, ownership, flags, macro, peers, triggers, risk — with no general query interface anywhere, survives a cold start statelessly, and requires authentication.
3. Two writers racing on the same position produce one commit and one loud failure, never a silent overwrite: compare-and-swap holds at the branch head and at the field's prior blob, and the failing writer re-reads and retries within bounds.
4. A rating or conviction change is possible only through the single transactional call that writes the prediction row and the git commit together or neither; a plain position update touching rating or conviction is rejected outright. Commit messages read as a narrative of thesis change.
5. A decision reached interactively lands in both the event log and the prediction ledger, and an unreachable journal aborts the caller rather than producing analysis that cannot be persisted.

**Plans:** 10 plans (9 original + 1 gap-closure)

Plans:

- [x] 08-01-PLAN.md — deps (`fastmcp`, `filelock`), the `mcp/` -> `mcp_servers/` rename that unshadows the MCP SDK, the shared `Envelope[T]` (D-11), and the journal lock/CAS Settings fields
- [x] 08-02-PLAN.md — `idx-data` server bootstrap, pooled lifespan, `.mcp.json`, and 8 market tools (quote, ohlcv, indicators, flags, flow, ownership, macro, index)
- [x] 08-03-PLAN.md — `engine/journal/cas.py`: git CAS tokens, the `flock` + `write_with_cas` driver, the two-writers-one-commit race proof, and `append_prediction` (JRNL-02/03)
- [x] 08-04-PLAN.md — the remaining 6 `idx-data` tools (financials, announcements, corporate actions, peers, triggers, risk) plus the DSVC-03 no-general-query gate and the DSVC-04 cold-start proof
- [x] 08-05-PLAN.md — retrofit the shared journal lock into `daily_engine.py`/`record_override.py` (RESEARCH A3), and `health.py`'s fail-closed `assert_journal_writable` (JRNL-07)
- [x] 08-06-PLAN.md — `idx-journal` server (second process) and its 7 read tools, incl. `get_position` returning the CAS tokens a write must present (JRNL-01, INT-01)
- [x] 08-07-PLAN.md — `UpdatePositionPatch` (rating/conviction structurally absent, D-13), `update_position` and `append_event` (JRNL-05/06)
- [x] 08-08-PLAN.md — `commit_decision()`: thesis + event row + prediction row in one commit or none, pre-edit thesis hash (D-12), mandatory free-text reason (D-14) (JRNL-04, INT-02)
- [x] 08-09-PLAN.md — `mcp-servers` CI job for every DSVC/JRNL gate, RUNBOOK procedures and known-limits register, phase coverage tests, **operator INT-01/JRNL-07 sign-off** *(blocks on operator)*
- [x] 08-10-PLAN.md — gap closure: `_persist_run_log`'s OPS-02 commit — `daily_engine.py`'s second, unlocked git-committing path — serialised behind the same `journal_lock`, plus the staged-index sweep proof and the known-limits entry (JRNL-02)

**Waves:** 1 = {01} · 2 = {02, 03} · 3 = {04, 05} · 4 = {06} · 5 = {07} · 6 = {08} · 7 = {09} · gap-closure = {10}

**UI**: none (MCP tools consumed by a chat surface)

**Notes:** Ship `idx-data` before `idx-journal` — it de-risks transport, auth, cold start, and output limits on a server where a bug cannot corrupt state. An early reachability probe from a scheduled context here also front-loads half of Spike 3. The journal's compare-and-swap design has no production prior art; it is being invented, so criterion 3 must be demonstrated against a scratch repo, not assumed.

**2026-08-25 (planning):** three findings changed the shape of this phase. (1) A top-level package named `mcp/` — blueprint §4's own name — **shadows the installed MCP SDK that** `fastmcp` **imports**, and breaks `import fastmcp` with the misleading error "FastMCP server support is not installed"; reproduced and fixed by renaming to `mcp_servers/` (plan 08-01). (2) RESEARCH assumption A3 was confirmed as a real gap: `daily_engine.py` and `record_override.py` both stage `ledger/predictions.jsonl` and neither takes any lock, so `idx-journal`'s new lock would have serialised it against itself only — plan 08-05 retrofits both, because criterion 3's two racing writers are precisely the interactive write and the scheduled cron commit (D-02). (3) `filelock` was verified to resolve to `UnixFileLock` → `fcntl.flock(2)` on this repo's APFS volume and to self-release under SIGKILL, which is what makes the stale-lock failure mode a non-issue; a test asserts the class so a filesystem that forced `SoftFileLock` would fail loudly instead of degrading silently. Blueprint §6.1's `screen` is out of scope (M6), `materiality` is dropped (no such column exists), `get_daily_triggers` becomes `get_triggers` (D-10), and `get_index` is added because IHSG is the benchmark every alpha figure cites.

### Phase 9: Analysis Pipeline

**Goal**: On a triggered day, isolated analysts extract evidence and a research manager synthesizes a thesis status — with structural guarantees that an analyst cannot rate, a researcher cannot invent a fact, and nothing reaches state except through the journal.
**Depends on**: Phase 5 (calibration gate), Phase 7 (run logging and scheduling), Phase 8 (both MCP servers)
**Requirements**: PIPE-01, PIPE-02, PIPE-03, PIPE-04, PIPE-05, PIPE-06, PIPE-07, PIPE-08, PIPE-09, PIPE-10, PIPE-11, PIPE-12, PIPE-13, PIPE-14, PIPE-15, PIPE-16, PIPE-17, PIPE-18
**Success Criteria** (what must be TRUE):

1. **Spike 3 resolved, before any agent definition is written.** A scheduled run reaches both MCP servers and lands a signed commit with no blocking approval prompt — or the documented fallback surface (OAuth connector, or the Agent SDK over localhost on the same host) is in place, with the agent definitions, routing file, and persistence layer moved across unchanged rather than redesigned.
2. An empty trigger set dispatches nothing and spends nothing; a non-empty one routes trigger class to analyst by a testable rule file rather than prose, dispatches at most two analysts per ticker and escalates rather than adding a third, and aborts on a per-run or per-month token-budget breach.
3. An analyst artifact containing rating, recommendation, or valuation vocabulary is blocked before it commits — by schema and by a vocabulary check on free text — as is one with an empty data-gaps section; analysts run in isolated contexts and cannot read each other's output; every analyst figure carries an as-of date.
4. Every synthesis claim cites an analyst artifact, and every cited number is resolved and compared against its source value rather than merely checked for existence; a disconfirming-evidence section is mandatory and non-empty.
5. Synthesis compares evidence against the stored thesis and emits a status: an intact thesis appends an event and changes no rating, a status change with no decision tier available parks in a pending-decision state for human resolution, a position reviewed within five trading days draws no action unless an always-escalating trigger fired, and a sustained high escalation rate files a miscalibration report instead of escalating. The orchestrator writes no file directly — all persistence goes through the journal, to date-stamped paths a rerun overwrites.

**Plans:** 14 plans

Plans:

- [x] 09-01-PLAN.md — `engine/analysis` package, tier-scoped MCP configs (`r3.json` omits `idx-data`), the `--output-format json` result parser, and `scripts/spike3_probe.py`
- [x] 09-02-PLAN.md — `policy/routing.yml` + `engine/schema/routing.py` + `plan_dispatch`'s ≤2-analyst cap and its zero-token escalation branch (PIPE-02/03, D-05)
- [x] 09-03-PLAN.md — `engine/schema/analysis_artifact.py`: HARD RULE 1 as a validator, per-`Finding` as-of dates, non-empty `data_gaps`, the R3 branch; plus the markdown renderer/parser
- [x] 09-04-PLAN.md — `policy/IPS.md` `## LLM Run Ceilings` (D-10 revised per-agent) with a fail-closed parser, and the PIPE-14 cooling-off gate
- [x] 09-05-PLAN.md — escalation-rate aggregation, D-11's two distinct thresholds, `reports/miscalibration/YYYY-MM.md`, and the status.md KPI line
- [x] 09-06-PLAN.md — `engine/analysis/citation_resolver.py`: resolution with unit comparison, not presence checking, plus PIPE-08's uncited-figure scan
- [x] 09-07-PLAN.md — **Spike 3 resolution**: operator-run probe, `09-SPIKE3.md` verdict, measured MCP overhead, ceilings confirmed or revised *(blocks on operator)*
- [x] 09-08-PLAN.md — `write_analysis_artifact` MCP tool (lock, no CAS, overwrite-on-rerun) and the `PENDING_DECISION` `EventType` (D-06)
- [x] 09-09-PLAN.md — `.claude/agents/{a2,a4,a5,r3}.md` with exact `tools:` allowlists, and the data-driven test that fails when one widens
- [x] 09-10-PLAN.md — the open-`PENDING_DECISION` query and its standing `## Open pending decisions` brief section (D-08)
- [x] 09-11-PLAN.md — `engine/analysis/dispatch.py`: one `claude -p --agent` process per agent, allowlist read from the agent file, both budget layers
- [x] 09-12-PLAN.md — the D-03 LLM step inside `run_date()` with its four preflight gates, and the real `RunLogRow.token_usage`
- [x] 09-13-PLAN.md — `engine/checks/analysis_artifacts.py` (layer 3), the `analysis-pipeline` CI job, RUNBOOK procedures and known limits, coverage tests
- [x] 09-14-PLAN.md — end-to-end run on a real triggered date and operator sign-off *(blocks on operator)*

**Waves:** 1 = {01} · 2 = {02, 03, 04} · 3 = {05, 06, 07} · 4 = {08} · 5 = {09, 10} · 6 = {11} · 7 = {12} · 8 = {13} · 9 = {14}

**UI**: none (agents, hooks, committed markdown reports)

**Notes:** Keep agent definitions, `policy/routing.yml`, and all persistence outside the orchestrator from the first line of code — that is what makes the Spike 3 fallback a two-hour port rather than a rewrite.

**2026-08-25 (planning):** four decisions were made that CONTEXT.md left open, and each is recorded in the plan that makes it. (1) **D-10's 100k-token ceiling is per-agent, not per-run.** 09-RESEARCH.md measured 44k–69k tokens of pure MCP schema-loading overhead per fresh headless session against this repo's actual `.mcp.json`; three subprocesses on one ticker therefore start at ~150k–210k before any analysis, so a 100k whole-pipeline ceiling would have aborted every run on connection cost. `policy/IPS.md` now declares per-agent 100k, per-run 600k and monthly 6M with the arithmetic written down, and plan 09-07 revises them against the operator's own measurement. (2) **A >2-analyst-class collision dispatches nobody** (RESEARCH Pitfall 5 / Assumption A2, unresolved there): blueprint 9.2's escalation target is pipeline P3, which is M4 scope, and dispatching two of three by an invented priority would silently drop evidence — so the collision surfaces as a deterministic zero-token escalation in the brief and the operator decides. (3) **One write tool, not two** (RESEARCH Open Question 1): `write_analysis_artifact` ships; `write_report`, which RUNBOOK's Phase 8 limits list named as Phase 9 work, does not — the only other report this phase produces is pure Python aggregation with no LLM involved and goes through `journal_lock` directly, so an MCP tool no model calls would be stdio surface for no guarantee. (4) **An open** `PENDING_DECISION` **renders in every brief but does not re-alarm**: it stays visible per D-08 without flipping the quiet-day classification or the notifier's decision count, because Phase 7 names alert volume as a design constraint rather than an ops detail. Planning also found that **PIPE-06's "every analyst figure carries an as-of date" is not satisfiable by blueprint 8.4's single artifact-level** `data_asof` — so `findings` is a list of `Finding(label, value, as_of, source)` and the per-figure date is a property of the type, which additionally makes PIPE-09's citation resolution an exact label lookup rather than a regex over prose.

### Phase 10: Trigger Calibration & Phase 9 Gate Resolution (GAP CLOSURE)

**Goal**: The TRIG-06 quiet-day floor is either genuinely cleared or explicitly, currently re-accepted by the operator — Phase 9 is not left standing on a gate its own record says was never cleared.
**Depends on**: Phase 5 (05-CALIBRATION.md), Phase 9 (already built and run on the unresolved gate)
**Requirements**: TRIG-06
**Gap Closure**: Closes the `v1.0-MILESTONE-AUDIT.md` finding that 05-12-SUMMARY.md's operator sign-off (2026-08-20) explicitly recorded the 68.25% quiet-day rate as "blocks Phase 9," and that Phase 9 was built and run for real on 2026-08-25/26 with nothing the calibration record named as a path to 80% having changed in between.
**Success Criteria** (what must be TRUE):

1. Either a fresh replay clears the 80% floor with a real, checked-in change (a position gaining levels, commodity data landing, or a further threshold pass within the existing D-04 discipline), or the operator has given a new, dated, explicit decision to proceed with Phase 9 already built on the sub-80% rate — recorded the same way 05-12's sign-off was, not implied.
2. `05-CALIBRATION.md` (or a successor record) and `STATE.md`'s blockers section reflect whichever outcome actually happened — no silent overwrite of the prior honest result.

**Plans:** 3/3 plans complete

Plans:

- [x] 10-01-PLAN.md — Append the dated 2026-09-02 `## Phase 10 Operator Re-Sign-off` section to `05-CALIBRATION.md` (accept-as-is at 68.25%, explicit Phase 9 sequencing-bypass acknowledgement per D-03/D-04/D-05) and repoint STATE.md's single `TRIG-06 is a gate` blocker line at it (D-06)
- [x] 10-02-PLAN.md — Operator checkpoint: the recorded wording is presented verbatim with diff proof, confirmed as the operator's real decision, and any requested revision applied *(blocks on operator)*

**Waves:** 1 = {01} · 2 = {02}

**Notes:** This is fundamentally a decision checkpoint, not a rebuild — 05-CALIBRATION.md already proved the 80% floor is close to the achievable ceiling (81.35%) once the `_load_macro` bug was fixed, given today's 3-position book with no levels set. Do not re-litigate the whole calibration; confirm whether anything material has changed since 2026-08-20 first.

### Phase 11: Schedule the Data & Compute Pipeline (GAP CLOSURE)

**Goal**: The daily pipeline is unattended end to end — ingestion and compute run on the same schedule as decide/persist/notify, not just the second half.
**Depends on**: Phase 3 (ETL scripts), Phase 4 (indicator/adjustment compute), Phase 7 (the existing `launchd` + `run_daily.sh` scheduling surface)
**Requirements**: OPS-01, DATA-06, DATA-07, IND-06, OPS-04, DELIV-01, DELIV-02, DELIV-03, DELIV-04
**Gap Closure**: Closes the integration-checker finding that `run_daily.sh` (the only installed scheduled job) runs only `daily_engine.py` — no ETL step, no indicator compute, no `adj_factor` backfill — which is why the calendar oracle was stuck 18+ months stale and `adj_factor` NULL on every row in the one environment this was live-tested against, and why the push/notification path (OPS-04, DELIV-01..04) has never been observed to fire in real production.
**Success Criteria** (what must be TRUE):

1. A single scheduled invocation runs the full chain — `ihsg`/`ohlcv_flow`/`ticker_flags`/`announcements`/`reconcile`, then `engine.compute.indicators` and `engine.compute.adjust`, then `daily_engine.py` — in that order, with each step's failure surfaced through the existing run-log/alert machinery rather than silently blocking the next.
2. Run against a real trading date, the calendar oracle (`index_daily`) and `ohlcv` stay within one trading day of each other, and `ohlcv.adj_factor` is non-NULL for every row a level-based trigger reads.
3. `high_52w`/`low_52w` are non-NULL for every ticker-date the 52-week window should cover, once the oracle is current (IND-06).
4. A full unattended run is observed reaching the push/notify step for real, at least once, closing OPS-04/DELIV-01..04's "never observed in production" gap.

**Plans:** 4/4 plans complete

Plans:
- [x] 11-01-PLAN.md — Wire the ETL/compute half into `run_date()`: `ihsg` top-up before the trading-day gate, `ohlcv_flow`/`ticker_flags`/`announcements`/`reconcile`/`adjust`/`indicators` after it, and a `CalendarRangeError` that records a run-log row instead of aborting silently
- [x] 11-02-PLAN.md — Route ETL/compute failures into exactly two channels: always a brief gap tier, conditionally the existing OPS-05/06 alert gate (`adjust` -> `ohlcv`, `reconcile` -> nothing)
- [x] 11-03-PLAN.md — `scripts/catchup_phase11.py`: measure the real staleness, then close the whole historical gap with month/date-range ETL plus a full-range `adjust`/`indicators` recompute
- [x] 11-04-PLAN.md — BLOCKING: run the catch-up for real, then observe one unattended overnight `launchd` fire reaching push and notify, and record the evidence

**Notes:** RUNBOOK.md's "daily-cadence subset Phase 7 will schedule" section already names most of the ETL commands needed — this phase is mostly wiring what was documented but never actually installed, plus adding the two compute steps RUNBOOK's own list omitted.

### Phase 12: Ledger Write Safety & Grading Fix (GAP CLOSURE)

**Goal**: Automatic prediction grading actually works against a real matured prediction, and every writer of `ledger/predictions.jsonl` — including the grading step — goes through the same lock as `commit_decision`.
**Depends on**: Phase 6 (grading step), Phase 8 (`journal_lock`, `commit_decision`)
**Requirements**: LEDGER-04, LEDGER-05, JRNL-02, OPS-03
**Gap Closure**: Closes the integration-checker finding that `scripts/daily_engine.py` calls `store.write_graded_fields()` with no `journal_lock` held — a real race against `commit_decision()`'s locked `append_prediction` on the same file — and the two-phase-old, never-diagnosed `test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it` failure (`outcome.graded == 0`). Also closes the undiagnosed `OPS-03` rerun-idempotency failure (`test_rerun_with_identical_content_makes_no_commit`) logged in 09-12's deferred-items.md.
**Success Criteria** (what must be TRUE):

1. `store.write_graded_fields()` runs inside the same `journal_lock` every other writer of `ledger/predictions.jsonl` uses; a concurrent `commit_decision()` call during grading fails loudly rather than losing either writer's change.
2. `test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it` passes live against a real matured prediction — the root cause of `outcome.graded == 0` is diagnosed and fixed, not worked around with a deeper test fixture.
3. `test_rerun_with_identical_content_makes_no_commit` passes live, with the cause (test-state leakage vs. a real duplicate-commit bug) identified rather than left as "tentative."
4. `reports/scorecard.md` reflects a real graded row after a live run (LEDGER-05, downstream of LEDGER-04).

**Plans:** 3/4 plans complete (12-04 added 2026-09-11 by `/gsd-plan-phase --gaps`)

**Waves:** 1 = {01, 02} · 2 = {03} · 3 = {04}

Plans:

- [x] 12-01-PLAN.md — JRNL-02: wrap `store.write_graded_fields()` (the third, unlocked writer of `ledger/predictions.jsonl`) in the same `journal_lock` as `_commit_brief`/`_persist_run_log`, proven by a new held-lock concurrency test, with the static 2-commits/3-lock-blocks invariant updated in the same commit
- [x] 12-02-PLAN.md — LEDGER-04/LEDGER-05: move `test_ledger04_...`'s seeded `made_at` from `DAY - 365` (outside the `daily_repo` fixture's 200-day `index_daily` window, so `grade_matured` correctly skipped it) to `DAY - 180`, no fixture widening and no grading-code change; plus two scope-adjacent red-test corrections in the same file (no requirement ID, cited from 12-RESEARCH.md Open Question 2)
- [x] 12-03-PLAN.md — OPS-03: exclude `RunLogRow`'s three wall-clock fields from `_persist_run_log`'s commit-suppression comparison (anchored on git HEAD's row, `git add` skipped entirely when suppressed) and carry `committed`/`commit_sha` forward in `upsert_run_row` so a no-commit rerun cannot null the day's brief-commit sha
- [ ] 12-04-PLAN.md — OPS-03 gap closure (12-VERIFICATION.md truth #8): gate `upsert_run_row`'s `committed`/`commit_sha` carry-forward on the incoming row's own status so a genuinely FAILED rerun cannot inherit a previous invocation's commit, and encode `FAILED implies not committed` as a `RunLogRow._coherent` invariant so no call site can construct the combination

**Notes (2026-09-10, planning):** no `/gsd-discuss-phase` ran for this phase, so 12-RESEARCH.md's
Open Questions were resolved by the planner and recorded as explicit, citable decisions rather than
left blocking. **OQ1** (OPS-03 semantics) adopted as plan 12-03 **D-01**: timing-only differences
never earn a commit, business fields are derived by exclusion so a future field defaults to
"meaningful", and the comparison is HEAD-anchored so a lock-refused commit still gets retried.
Needs eventual operator confirmation — it is a product-semantics call, not a bug fix. **OQ2**
adopted: the two scope-adjacent red tests (`test_quiet_day_..._makes_one_commit`,
`test_non_trading_date_is_a_clean_skip`) are fixed in plan 12-02 Task 2, tagged in frontmatter as
`scope_adjacent` and mapped to no requirement ID. **OQ3** adopted: no real matured prediction exists
in production (earliest `matures_at` 2026-12-19), so integration-test-live against real Postgres is
this phase's verification ceiling for LEDGER-05; seeding a synthetic prediction into the real ledger
was rejected as a LEDGER-01/02 violation.

Planning also found a second, coupled OPS-03 defect that 12-RESEARCH.md had not: on a rerun whose
brief was byte-identical, `_commit_brief` returns `(False, None)` and the rebuilt run-log row
**overwrites the day's real brief-commit sha with null** — a fact `engine/ops/heartbeat.py` renders
into `reports/status.md` and OPS-04's watchdog reads. Excluding only the timing fields would not
have made the rerun suppress, because `committed`/`commit_sha` also differ. Both are fixed together
in plan 12-03.

## Dependencies and Parallel Tracks

**Strict chain (each blocks the next):**

```
Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5
```

**After Phase 5, two independent tracks:**

```
                    ┌─ Phase 6 (Daily Brief) → Phase 7 (Ops & Delivery) ─┐
Phase 5 ────────────┤                                                     ├─→ Phase 9
                    └─ Phase 8 (MCP Services) ────────────────────────────┘
```


| Pair                        | Can run in parallel?                | Why                                                                                                                     |
| --------------------------- | ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Phase 1 ∥ Phase 2 (partial) | Yes, after the repo skeleton exists | Spike 1 and Spike 2 need only a host and network; thesis writing needs neither                                          |
| Phase 6/7 ∥ Phase 8         | **Yes — the largest schedule win**  | The trigger engine reads position files from a shallow git clone (TRIG-05); it has no dependency on the journal service |
| Phase 8's two servers       | Sequential within the phase         | `idx-data` ships first deliberately, to de-risk MCP deployment where a bug cannot corrupt state                         |
| Anything ∥ Phase 9          | No                                  | Phase 9 depends on the calibration gate, run logging, and both MCP servers                                              |


**Gates that block downstream work regardless of schedule:**


| Gate                                                     | In phase | Blocks                                                               |
| -------------------------------------------------------- | -------- | -------------------------------------------------------------------- |
| Spike 1 — Cloudflare durability from the production host | 2        | The hosting decision and all of Phase 3                              |
| Spike 2 — `Remarks` decode                               | 2        | DATA-09, DATA-10, and therefore `T_FLAG` in Phase 5                  |
| IND-05 — corporate-action replay test passing            | 4        | Completion of the data plane; every indicator and trigger downstream |
| TRIG-06 — quiet-day rate above 80%                       | 5        | Wiring the LLM tier in Phase 9                                       |
| Spike 3 — MCP inside a scheduled routine                 | 9        | All agent definitions in Phase 9                                     |




## Progress

**Execution Order:**
Phases execute in numeric order, with Phase 8 permitted to run concurrently with Phases 6 and 7: 1 → 2 → 3 → 4 → 5 → {6 → 7 ∥ 8} → 9


| Phase                                               | Plans Complete | Status   | Completed  |
| --------------------------------------------------- | -------------- | -------- | ---------- |
| 1. Governance, Policy & Thesis Foundation           | 11/11          | Complete | 2026-08-10 |
| 2. IDX Access & Host Foundation                     | 7/7            | Complete | 2026-08-11 |
| 3. Market Data Ingestion                            | 0/15           | Planned  | -          |
| 4. Adjusted Series, Indicators & Grading Primitives | 0/7            | Planned  | -          |
| 5. Trigger & Risk Engine                            | 0/12           | Planned  | -          |
| 6. Daily Brief & Ledger Automation                  | 0/8            | Planned  | -          |
| 7. Scheduling, Delivery & Operations                | 0/6            | Planned  | -          |
| 8. MCP Services (idx-data, idx-journal)             | 0/9            | Planned  | -          |
| 9. Analysis Pipeline                                | 0/14           | Planned  | -          |
| 10. Trigger Calibration & Phase 9 Gate Resolution   | 3/3            | Complete | 2026-09-02 |
| 11. Schedule the Data & Compute Pipeline            | 4/4 | Complete    | 2026-09-10 |
| 12. Ledger Write Safety & Grading Fix               | 3/3 | Complete   | 2026-09-10 |




## Coverage


| Phase     | Requirements                                                                                      | Count   |
| --------- | ------------------------------------------------------------------------------------------------- | ------- |
| 1         | GOV-01..05, POL-01..05, STATE-01..11, LEDGER-01, LEDGER-02                                        | 23      |
| 2         | ACCESS-01..06, OPS-08                                                                             | 7       |
| 3         | DATA-01..05, DATA-08..18                                                                          | 16      |
| 4         | IND-01, IND-02, IND-03, IND-04, IND-05, IND-07, LEDGER-03                                         | 7       |
| 5         | TRIG-01, TRIG-02, TRIG-03, TRIG-04, TRIG-05, TRIG-07, RISK-01..06                                 | 12      |
| 6         | BRIEF-01..09, LEDGER-06, LEDGER-07, OVR-01..03                                                    | 14      |
| 7         | OPS-02, OPS-05, OPS-06, OPS-07                                                                    | 4       |
| 8         | DSVC-01..05, JRNL-01, JRNL-03..07, INT-01, INT-02                                                 | 13      |
| 9         | PIPE-01..18                                                                                       | 18      |
| 10        | TRIG-06 (reassigned from Phase 5 — gap closure)                                                   | 1       |
| 11        | DATA-06, DATA-07, IND-06, OPS-01, OPS-04, DELIV-01..04 (reassigned from Phases 4/7 — gap closure) | 9       |
| 12        | LEDGER-04, LEDGER-05, JRNL-02, OPS-03 (reassigned from Phases 6/7/8 — gap closure)                | 4       |
| **Total** |                                                                                                   | **128** |


All 128 v1 requirements are mapped to exactly one phase. No orphans, no duplicates. Phases
10–12 (added 2026-09-02 by `/gsd-plan-milestone-gaps` after the v1.0 audit) reassign 14
requirement IDs out of their original phases where the audit found the original phase's
"Complete"/"Pending" status did not hold up under cross-phase inspection — see
`v1.0-MILESTONE-AUDIT.md` for the evidence behind each reassignment.

---



## Backlog

Unsequenced ideas parked outside the active phase sequence. Promote with `/gsd-review-backlog` when ready.

### Phase 999.1: Fundamental ratio computation (NIM, CASA, credit cost, net gearing) (BACKLOG)

**Goal:** NIM, CASA ratio, credit cost and net gearing are computed by the compute plane from
already-ingested XBRL components, stored with a version stamp, and reachable by A4 through a
named MCP tool — so BBCA's three ratio invalidators and CBDK's net-gearing invalidator stop
being permanently untestable.
**Requirements:** None mapped. Logged from Phase 9's sign-off follow-up rather than the original
requirements pass; 999.1-RESEARCH.md Open Question 3 resolved as "stay requirement-less". Plans
trace to CONTEXT.md's locked decisions D-01..D-04 instead.
**Plans:** 7/7 plans complete

Bank/company fundamental ratio computation (NIM, CASA ratio, credit cost, net gearing) is
missing from the compute plane. `engine/etl/financial_items.py`'s `KNOWN_GAPS` registry
documents these as "Compute in Phase 4 from [raw XBRL components]" but Phase 4 (Adjusted
Series, Indicators & Grading Primitives) never actually built this — its 7 completed plans
cover only corporate-action-adjusted price series, TA-Lib technical indicators, lot/tick-size
utilities, and the prediction grader. No phase on the roadmap is scoped to build it.

Discovered during Phase 9's real end-to-end sign-off (09-14): BBCA's stored thesis
(`positions/BBCA.md`) names four invalidators — NIM below 5.0%, CASA ratio below 75%, credit
cost above 1.5%, and foreign outflow with earnings deterioration — and three of the four are
currently untestable by any A-tier analyst because the underlying ratios don't exist anywhere
in the data. CBDK's net-gearing invalidator has the same problem. A4 (disclosure analyst) has
`get_financials` access and can pull raw filed components (InterestIncome, InterestExpenses,
CurrentAccounts, SavingsDeposits, impairment provisions), but per the project's architectural
constraint ("LLMs never compute numbers that code could compute"), A4 must not compute
NIM/CASA itself — that math belongs in the compute plane, which has no implementation.

Needed: a Phase 4-style compute step (`engine/compute/` or similar) that derives NIM, CASA
ratio, credit cost (bank-specific) and net gearing (general) from already-ingested
`financials.payload` data, stores them (likely alongside or extending the `indicators` table),
and exposes them through a new or extended MCP tool so A2/A4/A5 (or a future dedicated
fundamentals analyst) can cite real computed figures instead of leaving these invalidators
permanently untestable.

Separately (smaller, could be bundled): A4's own execution also has a narrower fixable gap —
when `get_financials(periods=4, statement=ALL)` returns an oversized payload (~390k chars),
A4 gives up rather than retrying with a narrower statement filter (`RATIO`/`IS`/`BS`/`CF`) or
fewer periods. Worth tightening A4's agent instructions to retry narrower on an oversized
response, independent of whether the ratio-computation gap above is fixed.

**Waves:** 1 = {01, 02} · 2 = {03} · 3 = {04} · 4 = {05} · 5 = {06} · 6 = {07}

Plans:

- [x] 999.1-01-PLAN.md — context selection in `engine/etl/financials.py` (the current reporting period, not the prior one) plus a zero-network re-extract path over cached archives
- [x] 999.1-02-PLAN.md — the `fundamental_ratios` table (EAV, own PK, no dual-write with `financials`) and `engine/schema/fundamental_ratios.py`'s registry + storage-row contracts
- [x] 999.1-03-PLAN.md — 19 new `BANK_ITEMS` and 12 new `GENERAL_ITEMS` raw components, a committed BBRI fixture pair, and the four stale `KNOWN_GAPS` entries retired
- [x] 999.1-04-PLAN.md — `policy/fundamental-ratios.yml` + loader, and operator sign-off on the NIM basket, credit-cost basis and debt basket *(blocks on operator)*
- [x] 999.1-05-PLAN.md — `engine/compute/ratios.py`, a separate `RATIO_ENGINE_VER`, and the three-snapshot version gate
- [x] 999.1-06-PLAN.md — the `get_fundamental_ratios` MCP tool, A4's allowlist + HARD RULE 2 (cite, never compute), and the oversized-response retry instruction
- [x] 999.1-07-PLAN.md — replay + ratio backfill, RUNBOOK procedures and known limits, SEED-002 for D-03, phase coverage suite *(blocks on operator)*

**Notes (2026-08-27, planning):** planning found a **blocking defect neither RESEARCH.md nor
PATTERNS.md had caught** — `engine/etl/financials.py`'s fact loop was last-write-wins across all
XBRL contexts, so every stored `financials.payload` item held the **prior** reporting period
(BBCA `interest_income` held FY2024's 94,796,454,000,000 under a `2025FY` label) and CBDK's
`revenue` held a nil-valued dimensional export-revenue member. Every ratio computed from that
data would have been silently one period stale, so plan 01 fixes it first and plan 07 replays
every affected row from the 176 archives already cached in `var/raw/` — zero IDX requests.
Fixing it also yields the prior-period value from the same filing, which is exactly the input a
two-period average needs, resolving RESEARCH.md Assumption A2 without a cross-period join.

Two RESEARCH.md assumptions were **refuted by measurement**. A4: `idx-cor:TotalBankLoanGross` is
not an aggregate — 180 dimensional per-lender/per-currency note-schedule occurrences in CBDK's
filing, no consolidated fact — so it is deliberately unmapped. A5 (BBRI shares BBCA's tags) was
wrong in six places: BBRI files none of `CurrentAccounts`, `SavingsDeposits`, `TimeDeposits`,
`NonPerformingFinancingGross`/`Net`, nor the credit-cost tag BBCA uses. CASA therefore maps the
ThirdParties/RelatedParties **components** (portable across both banks) rather than the
BBCA-only aggregates, and credit cost uses an `any_of` group. A real BBRI fixture is now
committed, closing the verification hole `financial_items.py`'s own docstring discipline had
left open since Phase 3.

Open Question 1 resolved: a **separate** `RATIO_ENGINE_VER`, with `policy/fundamental-ratios.yml`
counted as a formula input so a registry edit requires the bump too. Open Question 2 resolved:
one generic formula shape `(SUM(num) - SUM(less)) / DENOM`, not a `formula_kind` enum — an enum
with one member per ratio is the if/elif ladder D-02 forbids, merely relocated. Open Question 3
resolved: stay requirement-less; `get_fundamental_ratios` is additive beyond DSVC-01's
enumerated list and is not claimed under it.

---

*Roadmap created: 2026-08-05*
*Updated 2026-08-07: added STATE-09/10/11 (watchlist/ directory) to Phase 1 after adopting the two-directory watchlist design; Phase 1 replanned into 11 plans across 6 waves.*
*Updated 2026-08-27: planned backlog phase 999.1 into 7 plans across 6 waves.*
*Updated 2026-08-26: added backlog item 999.1 (fundamental ratio computation) after Phase 9's real end-to-end sign-off surfaced three of BBCA's four thesis invalidators as untestable.*
