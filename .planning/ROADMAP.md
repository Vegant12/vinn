# Roadmap: VINN

## Milestones

- ✅ **v1.0 MVP** — Phases 1-12 + backlog Phase 999.1 (shipped 2026-09-12). Full detail archived in [.planning/milestones/v1.0-ROADMAP.md](milestones/v1.0-ROADMAP.md).
- 🚧 **v2.0 Cloud, Technical Depth & Idea Generation** — Phases 13-27 (started 2026-09-12). Detail below.

## Phases

<details>
<summary>✅ v1.0 MVP (Phases 1-12, 999.1) — SHIPPED 2026-09-12</summary>

- [x] Phase 1: Governance, Policy & Thesis Foundation (11/11 plans) — completed 2026-08-10
- [x] Phase 2: IDX Access & Host Foundation (7/7 plans) — completed 2026-08-11
- [x] Phase 3: Market Data Ingestion (15/15 plans) — completed 2026-08-19
- [x] Phase 4: Adjusted Series, Indicators & Grading Primitives (7/7 plans) — completed 2026-08-20
- [x] Phase 5: Trigger & Risk Engine (12/12 plans) — completed 2026-08-21
- [x] Phase 6: Daily Brief & Ledger Automation (13/13 plans) — completed 2026-08-22
- [x] Phase 7: Scheduling, Delivery & Operations (6/6 plans) — completed 2026-08-25
- [x] Phase 8: MCP Services (idx-data, idx-journal) (10/10 plans) — completed 2026-08-25
- [x] Phase 9: Analysis Pipeline (14/14 plans) — completed 2026-08-26
- [x] Phase 999.1: Fundamental Ratio Computation (NIM, CASA, credit cost, net gearing) (7/7 plans, backlog) — completed 2026-08-27
- [x] Phase 10: Trigger Calibration & Phase 9 Gate Resolution (GAP CLOSURE) (3/3 plans) — completed 2026-09-02
- [x] Phase 11: Schedule the Data & Compute Pipeline (GAP CLOSURE) (4/4 plans) — completed 2026-09-10
- [x] Phase 12: Ledger Write Safety & Grading Fix (GAP CLOSURE) (4/4 plans) — completed 2026-09-11

**Milestone re-audit (2026-09-12):** confirmed all three defects the original 2026-09-02 audit found (TRIG-06 gate, unscheduled ETL/compute layer, unlocked ledger write) are genuinely closed by Phases 10-12. Known, accepted limitations carried into the next milestone: Phases 4/5 never got a formal VERIFICATION.md (process gap, strong secondary evidence); DELIV-02/03 (quiet-day push, action-day deep-link) await a real quiet trading day and a human visual confirmation respectively. See `.planning/v1.0-MILESTONE-AUDIT.md` and `.planning/PROJECT.md`'s Current State / Next Milestone Goals sections.

</details>

### v2.0 Cloud, Technical Depth & Idea Generation (Phases 13-27)

- [x] **Phase 13: Cloud Foundation — Sizing & CAS Spike** - Neon is sized and proven with a real pg_dump/pg_restore round trip, and the GraphQL journal-write redesign is proven or explicitly abandoned before anything depends on it (completed 2026-09-15)
- [x] **Phase 14: idx-data to Cloud Run (read-only)** - The read-only MCP server is reachable from Claude mobile/desktop over OAuth, de-risking the deployment story before a write-capable server follows (completed 2026-09-28)
- [x] **Phase 15: Mac Split-Brain Fix** - The Mac's own commit paths move onto the same CAS discipline idx-journal uses, closing the split-brain gap before a second, remote writer exists (completed 2026-09-30)
- [x] **Phase 16: idx-journal to Cloud Run (GraphQLBackend cutover)** - The write-capable journal server moves to Cloud Run via the proven (or the Mac keeps writes if the spike failed) CAS design (completed 2026-10-02)
- [x] **Phase 17: Concentration Cap Removal** - The single-position, sector and top-5 caps and their grandfathering machinery retire, with the policy rewrite and calibration re-check landing in the same change (completed 2026-10-02)
- [x] **Phase 18: Reflection & Lessons Agent** - `policy/lessons.md` captures process-conformance lessons from thesis diffs, overrides and R3 artifacts, honestly bannered as ungraded (completed 2026-10-03)
- [x] **Phase 19: Backlog Seeds — Manual Disclosure & Quarterly De-cumulation** - A general manual-disclosure entry path and discrete-quarter ratio de-cumulation close two named v1.0 follow-ups (completed 2026-10-06)
- [x] **Phase 20: TA Foundation — Confirmed Pivots, Timeframes & Test Harness** - The anti-repainting and versioning decisions every later tier inherits are settled and proven before any TA output ships (completed 2026-10-06)
- [x] **Phase 21: TA Tier 1 — Market Structure & Levels** - Structure labelling, BOS/CHoCH, clustered S/R zones, breakout classification and cross-timeframe alignment (completed 2026-10-07)
- [x] **Phase 22: TA Tier 2 — Chart Patterns** - Thirteen pattern families with explicit numeric criteria, decomposable confidence, and a firing-rate metric that makes a miscalibrated detector visible (completed 2026-10-08)
- [x] **Phase 23: TA Tier 3 — Confirmation Signals** - Volume confirmation, RSI/MACD divergence over confirmed swings, failed breakouts and momentum/structure conflicts (plans 10/10 executed; gap closure pending: operator vetoed divergence persistence, conflict carry-over, weak-volume threshold) (completed 2026-10-10)
- [x] **Phase 24: TA Tier 4 — Setup Synthesis** - Setups, scenarios and zones composed purely from lower-tier evidence, with the composite score shipping only under its documentation condition (completed 2026-10-12)
- [x] **Phase 25: A2 Integration with TA Evidence** - A2 consumes the new TA evidence through two bundled tools, remaining evidence-tier only under extended citation and length discipline (completed 2026-10-12)
- [ ] **Phase 26: Mobile & Push Delivery** - The daily brief, weekly digest and screener output reach the operator's phone; the mobile connector is read-only by written allowlist
- [ ] **Phase 27: Weekly Digest & Screener** - A zero-token weekly rollup ships alongside the ~963-ticker screener, gated by an empirically sized cadence and a `nothing_qualified` circuit breaker proven to fire

## Phase Details

### Phase 13: Cloud Foundation — Sizing & CAS Spike

**Goal**: Establish whether the GraphQL journal-write redesign is viable, and size the Neon migration against real measured data, before any other cloud-track phase depends on either answer.
**Depends on**: Nothing (first phase of v2.0)
**Requirements**: CLOUD-04, CLOUD-05, JRNL-10, JRNL-13
**Success Criteria** (what must be TRUE):

  1. Neon Postgres is provisioned and sized against the measured 26 MB local baseline, with an explicit, budgeted decision recorded for the screener's future universe-wide storage approach (transient / minimal-persistence / paid tier)
  2. A `pg_dump`/`pg_restore` round trip between local Postgres and Neon reconciles per-table row counts exactly
  3. The Mac's ETL and daily engine complete writes against Neon within a measured, operator-agreed wall-clock budget — not "it completed once"
  4. A standalone GraphQL CAS spike against a disposable scratch GitHub repo proves that a deliberately injected lost-response scenario resolves correctly, verified by re-reading real git history — or the spike is declared failed and the named fallback (write path stays local, reads go cloud) is recorded as the decision
  5. A genuine two-writer race against the real GitHub API is rejected by `expectedHeadOid`, the same test class that validated the original flock design in Phase 8

**Plans**: 6 plans in 4 waves
Plans:

- [x] 13-01-PLAN.md — Neon DSN settings + `scripts/migrate_to_neon.py` (dump/restore/verify, row-count reconciliation) [wave 1]
- [x] 13-02-PLAN.md — `scripts/spike_graphql_cas.py`: 3-scenario GraphQL CAS spike harness, network-free unit tests [wave 1]
- [x] 13-03-PLAN.md — `scripts/measure_wan_write.py`: local baseline, representative batch, cold/warm timing, budget constants [wave 2]
- [x] 13-04-PLAN.md — Run the CAS spike against a real disposable repo; record the PASS/FAIL verdict; destroy the repo [wave 2]
- [x] 13-05-PLAN.md — Provision Neon Free (aws-us-west-2), run the reconciled cutover, record region + screener storage budget [wave 3]
- [x] 13-06-PLAN.md — Measure WAN writes warm/cold against live Neon, agree the budget, decide and apply the DSN flip [wave 4]

### Phase 14: idx-data to Cloud Run (read-only)

**Goal**: The read-only MCP server is deployed to Cloud Run and reachable from Claude mobile and desktop, de-risking the deployment story on a server where a bug cannot corrupt state before the write-capable server follows.
**Depends on**: Phase 13 (Neon provisioned and sized)
**Requirements**: CLOUD-01, CLOUD-02, CLOUD-03, CLOUD-06, CLOUD-07
**Success Criteria** (what must be TRUE):

  1. `idx-data` runs on Cloud Run over streamable HTTP with `min-instances=0`, reading from Neon
  2. A throwaway validation deploy proves `--allow-unauthenticated` ingress plus `GitHubProvider` OAuth is a working gate, before the real deploy replaces it
  3. Operator adds VINN as a custom connector in both Claude mobile and Claude desktop and successfully calls a read tool
  4. No secret (the database password in particular) appears in any cloud-environment variable visible to a routine
  5. The daily pipeline on the Mac still runs to completion, proven live, on a day when Cloud Run is unavailable

**Plans**: 10 plans

Plans:

- [x] 14-01-PLAN.md — fastmcp 4.x upgrade + auth.py (GitHubProvider, numeric-id allowlist) + Neon-backed encrypted client_storage
- [x] 14-02-PLAN.md — Dockerfile/.dockerignore/.gcloudignore + verify_oauth_gate.py + verify_no_plaintext_secrets.py
- [x] 14-03-PLAN.md — deploy_cloud_run.py (single gcloud entry point) + provision_cloud_run_db_role.py (read-only Neon role)
- [x] 14-04-PLAN.md — idx-data server.py transport/auth wiring + _oauth_spike stub + local HTTP 401/allowlist proofs
- [x] 14-05-PLAN.md — GCP project, IAM, budget, Neon role, seven secrets, two GitHub OAuth Apps (checkpoints)
- [x] 14-06-PLAN.md — deploy vinn-oauth-spike; scripted 401 gate + real Claude OAuth round trip (D-06)
- [x] 14-07-PLAN.md — spike cold-start persistence + wrong-allowlist denial proof; teardown (D-07)
- [x] 14-08-PLAN.md — deploy real idx-data; desktop + mobile connectors; RUNBOOK + infra/SECRETS.md
- [x] 14-09-PLAN.md — CLOUD-07 induced-outage proof across a real launchd window
- [ ] 14-10-PLAN.md — CLOUD-07 gap closure: execution-time baseline gate (G0-G4), then induced-outage proof + RUNBOOK live proof

### Phase 15: Mac Split-Brain Fix

**Goal**: The Mac's own commit paths (`daily_engine.py`, `record_override.py`) move onto the same CAS-checked write discipline `idx-journal` uses, so a second remote writer cannot silently diverge the Mac's local history from `origin/main`.
**Depends on**: Phase 13 (JournalBackend contract informed by the CAS spike's findings)
**Requirements**: JRNL-08, JRNL-09
**Success Criteria** (what must be TRUE):

  1. A `JournalBackend` protocol exists, with a `LocalCloneBackend` implementation satisfying it (the `GraphQLBackend` implementation of the same contract is Phase 16's JRNL-11, not this phase's)
  2. `daily_engine.py`'s `_commit_brief`, `_persist_run_log`, `_write_graded`, and `record_override.py` all commit through `JournalBackend` with a fetch-and-fast-forward check against `origin/main` immediately before every commit
  3. A push failure now produces a hard stop that leaves the commit un-landed and retried next run, not a local commit that stands and silently diverges from `origin/main`
  4. A deliberately reproduced concurrent-write scenario against a shared file (e.g. `ledger/predictions.jsonl`) from two Mac-side callers is correctly serialized under the new discipline, not just under the old advisory flock

**Plans**: 5 plans
Plans:

- [x] 15-01-PLAN.md — JournalBackend Protocol + LocalCloneBackend (fetch-and-fast-forward CAS, D-01 rollback) with real-git contract tests
- [x] 15-02-PLAN.md — Pure ledger parse/render cores (parse_predictions, render_graded_fields) for HEAD-based grading
- [x] 15-03-PLAN.md — daily_engine `_commit_brief` / `_persist_run_log` / `_write_graded` onto JournalBackend; fixtures wired to real origins
- [x] 15-04-PLAN.md — record_override `commit_entry` onto JournalBackend with operator failure messages
- [x] 15-05-PLAN.md — Real-process concurrent-write, split-brain race, and D-01 push-rejection tests (success criteria 3-4)

### Phase 16: idx-journal to Cloud Run (GraphQLBackend cutover)

**Goal**: The write-capable journal server moves to Cloud Run using the CAS design Phase 13 proved — or, if that spike failed, this phase implements and documents the named fallback instead of proceeding unsafely.
**Depends on**: Phase 13 (spike outcome known), Phase 14 (idx-data deployment precedent proven), Phase 15 (Mac split-brain fix landed first)
**Requirements**: JRNL-11, JRNL-12
**Success Criteria** (what must be TRUE):

  1. A `GraphQLBackend` implementation of Phase 15's `JournalBackend` contract exists, and `idx-journal`'s four write tools (`update_position`, `append_event`, `commit_decision`, `write_analysis_artifact`) run on Cloud Run via it with no local disk and no local clone
  2. Every journal commit carries a caller-generated idempotency token in its message, so a retry after an ambiguous outcome is distinguishable from a genuine conflict
  3. A multi-file logical transaction (thesis + event row + prediction row) commits as one GraphQL mutation or none — never split across sequential calls
  4. If Phase 13's spike was declared failed, this phase instead ships the documented fallback (write path stays local on the Mac via `LocalCloneBackend`; only reads and `idx-data` move to Cloud Run) as a deliberate, recorded decision, not a silent workaround

**Plans**: 13 plans in 9 waves
Plans:

- [x] 16-01-PLAN.md — Wave 0 live probes (A1-A9) against a private scratch repo; operator creates the two fine-grained PATs into Secret Manager [wave 1]
- [x] 16-02-PLAN.md — Pure cores: path validator, git blob hash, idempotency-token message builder, bytes-level thesis/ledger renderers [wave 1]
- [x] 16-03-PLAN.md — Move the Phase 14 OAuth + allowlist layer to mcp_servers/_common (service_label), with journal auth tests [wave 1]
- [x] 16-04-PLAN.md — Deploy tooling: idx-journal in cloud_run.json, per-service extra_secrets (PAT), KV table mcp_oauth_kv_journal, SECRETS.md rows [wave 1]
- [x] 16-05-PLAN.md — JournalBackend Protocol read extension (head, read_files, list_dir, last_commit_date) + LocalCloneBackend implementation [wave 2]
- [x] 16-06-PLAN.md — GraphQLBackend (lifted and hardened from the spike) + in-memory FakeGitHub + unit tests [wave 3]
- [x] 16-07-PLAN.md — backends.py factory, server.py stdio/http+auth branch (fail closed), backend-aware journal_health (D-04) [wave 4]
- [x] 16-08-PLAN.md — Live contract test (`live` marker): local/fake/graphql params, real-API race, lost response, blob parity [wave 4]
- [x] 16-09-PLAN.md — reads.py onto the backend (read-at-HEAD, D-10) + no-disk read proofs [wave 5]
- [x] 16-10-PLAN.md — update_position/append_event/commit_decision render-then-commit; commit_decision as ONE mutation (JRNL-12) [wave 6]
- [x] 16-11-PLAN.md — write_analysis_artifact onto the backend, dead local machinery removed, SC #1 end-to-end, RUNBOOK Phase 16 [wave 7]
- [x] 16-12-PLAN.md — Deploy idx-journal to Cloud Run in deny-all mode; OAuth App; prove gates and allowlist denial (D-07) [wave 8]
- [x] 16-13-PLAN.md — Real allowlist; reversible live write pair from a remote connector; Mac fast-forward; rollback drill; SC #4 recorded as not triggered [wave 9]

### Phase 17: Concentration Cap Removal

**Goal**: The single-position, sector and top-5 concentration caps and their grandfathering machinery retire, with the reasoning for removal preserved on the record rather than deleted, and every downstream consumer of the removed checks' output verified to degrade gracefully.
**Depends on**: Nothing (zero cross-dependency on the cloud or TA tracks — runs in parallel)
**Requirements**: RISK-07, RISK-08, RISK-09, RISK-10, RISK-11, RISK-12
**Success Criteria** (what must be TRUE):

  1. The single-position, sector and top-5 concentration caps no longer fire in the risk engine, and `grandfather.py` plus its schema module are retired, with `RISK_RULESET_VER` bumped
  2. `policy/IPS.md` states plainly that no position-size limit applies, with the dated reasoning for the removal preserved on the record
  3. The 68.25% quiet-day rate is either re-measured against the post-removal risk-check configuration or explicitly annotated as pre-removal — landing in the same change as the code deletion, not staged after
  4. Every brief-rendering path that consumed the removed checks' output degrades gracefully (no blank section, no exception, no stale-data leak) against a stubbed absence of that output
  5. Liquidity, ticker-flag and correlated-cluster checks continue to run and render unchanged; tests for the three retired checks are archived rather than deleted, preserving the audit trail

**Plans**: 4 plans in 3 waves
Plans:

- [x] 17-01-PLAN.md — Absence-first brief degradation tests, RISK-12 live-check golden, live-id fixture migration (wave 1)
- [x] 17-02-PLAN.md — History-safe scoping: load_risk_verdicts and write_date's stale-row DELETE keyed on live CHECK_IDS (wave 1)
- [x] 17-03-PLAN.md — Atomic removal commit: caps + grandfathering retired, CheckId narrowed, RISK_RULESET_VER 2.0.0, IPS rewrite, archive, 68.25% pre-removal annotation (wave 2)
- [x] 17-04-PLAN.md — Doc/docstring sweep and operator follow-ups recorded in STATE.md (wave 3)

### Phase 18: Reflection & Lessons Agent

**Goal**: An R-tier reflection agent reads thesis diffs, the override log and stored R3 artifacts into `policy/lessons.md`, scoped to process-conformance only, honestly bannered against the ledger's current zero-graded state.
**Depends on**: Nothing (works purely off git history — no DB, TA, or cloud dependency; runs in parallel)
**Requirements**: REFL-01, REFL-02, REFL-05, REFL-06, REFL-07
**Success Criteria** (what must be TRUE):

  1. A reflection agent reads thesis diffs, the override log, and stored R3 artifacts, and writes `policy/lessons.md`
  2. Lessons are injected into the decision prompt, reachable by R-tier judgment on a future run
  3. Every lesson structurally separates OBSERVATION from HYPOTHESIS, and every claim cites the specific artifact it is drawn from
  4. A lesson only generalizes from repeated instances once an operator-set minimum-occurrence floor (declared in policy) is met
  5. `policy/lessons.md` carries a banner naming the actual graded-prediction count (currently 0), and a CI check bans probability/hit-rate-flavored language while calibration remains deferred

**Plans**: 8 plans in 6 waves
Plans:

- [x] 18-01-PLAN.md — Lesson schema, IPS floor frontmatter, banned-terms policy + loaders [wave 1]
- [x] 18-02-PLAN.md — lessons.md render/parse, floor + capped selection, citation resolver + update validator [wave 2]
- [x] 18-03-PLAN.md — Evidence gathering from git, four conformance detectors, floor-gated draft plan [wave 2]
- [x] 18-04-PLAN.md — idx-journal write_lessons (CAS) + get_lessons (filtered, capped) and pinned tool-surface tests [wave 3]
- [x] 18-05-PLAN.md — Honest-empty lessons.md render + CI guard (banner == ledger, language ban, floor, citations) [wave 3]
- [x] 18-06-PLAN.md — reflect agent + reflect.json, narrow r3 get_lessons edit, roster tests [wave 4]
- [x] 18-07-PLAN.md — scripts/run_reflection.py operator entry point + reflect argv isolation [wave 5]
- [x] 18-08-PLAN.md — Operator-run first reflection on the real repo (checkpoint) [wave 6]

### Phase 19: Backlog Seeds — Manual Disclosure & Quarterly De-cumulation

**Goal**: Two named v1.0 follow-ups close: a general manual-disclosure entry path for facts that are not XBRL data, and discrete-quarter de-cumulation of fundamental ratios.
**Depends on**: Nothing (independent data-plane work — runs in parallel)
**Requirements**: DATA-19, IND-08
**Success Criteria** (what must be TRUE):

  1. A Pydantic-validated manual-disclosure entry CLI (prompt / validate / append / commit) exists, mirroring `scripts/manual_disclosure_entry.py`, with an ETL loader and an MCP read tool
  2. CBDK's pre-sales invalidator is readable through the new manual-disclosure path as its first real consumer
  3. Quarterly fundamental ratios are de-cumulated to discrete quarters (Q4 derived as FY − tw3) before any "N consecutive quarters" invalidator is evaluated
  4. A golden test proves `Q1 + (Q2−Q1) + (Q3−Q2) + (FY−Q3) == FY` against real historical filings

**Plans**: 7 plans in 5 waves
Plans:

- [x] 19-01-PLAN.md — ManualKpiEntry schema, empty ledger/manual_kpis.jsonl, scripts/manual_kpi_entry.py CLI (DATA-19) [wave 1]
- [x] 19-02-PLAN.md — Real-payload decumulation fixture, pure decumulate_payloads(), golden Q1+(Q2−Q1)+(Q3−Q2)+(FY−Q3)==FY test (IND-08) [wave 1]
- [x] 19-03-PLAN.md — manual_kpis table + idempotent latest-wins ledger loader (DATA-19) [wave 2]
- [x] 19-04-PLAN.md — Registry discrete_quarter specs, annualized net_interest_margin_q/credit_cost_q rows, RATIO_ENGINE_VER 1.1.0 (IND-08) [wave 2]
- [x] 19-05-PLAN.md — get_manual_kpis idx-data tool, 16-tool pins, A4-only allowlist, _q guidance for A4 (DATA-19, IND-08) [wave 3]
- [x] 19-06-PLAN.md — RUNBOOK Phase 19 procedures/limits, live apply/backfill, full suite (DATA-19, IND-08) [wave 4]
- [x] 19-07-PLAN.md — Operator checkpoint: real CBDK marketing_sales entry readable via get_manual_kpis (DATA-19) [wave 5]

### Phase 20: TA Foundation — Confirmed Pivots, Timeframes & Test Harness

**Goal**: Settle and prove the three decisions every later TA tier inherits — pivot confirmation semantics, higher-timeframe derivation, and the versioning plus walk-forward test discipline — before any TA output exists to retrofit them onto.
**Depends on**: Phase 13 (Neon schema applied — new TA tables need somewhere to live)
**Requirements**: TA-01, TA-06, TA-23, TA-24
**Success Criteria** (what must be TRUE):

  1. Pivots carry both `formation_date` and `confirmed_date`, and every as-of-today consumer keys off `confirmed_date` — a k=2 Williams fractal cannot leak future information into a claim about today
  2. A walk-forward golden-test harness exists and passes: it replays historical dates using only data available as of each date, and a deliberately introduced repainting bug is demonstrated to fail it — proving the harness detects what a snapshot test cannot
  3. Weekly and monthly series derive from stored daily adjusted OHLCV with partial final bars excluded and trading-calendar alignment correct across IDX holidays, verified against a known historical week containing a mid-week holiday
  4. `TA_ENGINE_VER` exists and stamps TA output, with a test that fails when a calculation changes without a bump — enforced mechanically, not by convention

**Plans**: 9 plans in 6 waves
Plans:

- [x] 20-01-PLAN.md — TA_ENGINE_VER stamp, engine/ta/types.py, ta_pivots DDL + conftest/schema tests [wave 1]
- [x] 20-02-PLAN.md — scripts/capture_ta_fixtures.py: deep-fixture export + holiday-week report, offline tests [wave 1]
- [x] 20-03-PLAN.md — engine/ta/timeframes.py: closed-only weekly/monthly bars, oracle-verified holiday-week goldens (A1 assumption) [wave 2]
- [x] 20-04-PLAN.md — engine/ta/pivots.py: formation/confirmed-date pivots, k=2 fixed, D-03 source scan [wave 3]
- [x] 20-05-PLAN.md — IND-05 corporate-action replay gate extended to weekly/monthly + ca-replay CI step [wave 3]
- [x] 20-06-PLAN.md — engine/ta/store.py: replace-set writer, pivots_as_of accessor, CLI (pipeline wiring deferred to Phase 21) [wave 4]
- [x] 20-07-PLAN.md — walk-forward harness + leaky mutants proven to fail, CI-bearing [wave 4]
- [x] 20-08-PLAN.md — TA_ENGINE_VER two-snapshot gate coupled to ENGINE_VER, bite proofs [wave 5]
- [x] 20-09-PLAN.md — operator gates: A1 decision, live fixture capture + A2 week verification, ta_pivots on Neon [wave 6, checkpoint]

### Phase 21: TA Tier 1 — Market Structure & Levels

**Goal**: Deterministic market-structure labelling, clustered price levels, breakout classification and cross-timeframe alignment, built on Phase 20's confirmed-pivot foundation.
**Depends on**: Phase 20 (confirmed-date pivots, timeframe derivation, test harness)
**Requirements**: TA-02, TA-03, TA-04, TA-05, TA-07
**Success Criteria** (what must be TRUE):

  1. Market structure labels HH/HL/LH/LL from confirmed pivots and classifies trend as bullish, bearish or sideways
  2. Break of Structure and Change of Character are detected by rules documented in policy, and the documented rule set is what the code implements — verified, not asserted
  3. Support and resistance levels cluster into zones carrying type, price range, strength, touch count, source, last-tested date and distance from price — a level backed by zone-shaped evidence is never reported as a single IDR value
  4. Breakouts and breakdowns classify as developing / confirmed / weak / failed from close, volume ratio, distance beyond level and subsequent follow-through
  5. Cross-timeframe alignment and conflict summarise deterministically across daily, weekly and monthly, and all of the above pass the Phase 20 walk-forward harness

**Plans**: 12 plans in 8 waves (21-11, 21-12 are gap closure for the 21-10 BRK-01 veto)
Plans:

- [x] 21-01-PLAN.md — Tier 1 contracts: output types, swing_order, params.py, rules.py, policy/ta-structure.md, parity test [wave 1]
- [x] 21-02-PLAN.md — walk-forward harness events + future-invariance modes with mutant proofs; synthetic series builders [wave 1]
- [x] 21-03-PLAN.md — timeframe-generic ATR/vol_ratio/SMA200/52w (engine/ta/indicators.py); ta_pivots daily pipeline step [wave 1]
- [x] 21-04-PLAN.md — engine/ta/structure.py: HH/HL/LH/LL labels, trend, replayed BOS/CHoCH, walk-forward + mutants (TA-02, TA-03) [wave 2]
- [x] 21-05-PLAN.md — engine/ta/levels.py: clustered S/R zones with all TA-04 attributes, future-invariance + mutant [wave 2]
- [x] 21-06-PLAN.md — engine/ta/alignment.py: per-timeframe staleness, exhaustive alignment table, conflicts (TA-07) [wave 2]
- [x] 21-07-PLAN.md — engine/ta/breakouts.py: developing/confirmed/weak/failed lifecycle, retest, walk-forward + mutant (TA-05) [wave 3]
- [x] 21-08-PLAN.md — engine/ta/evidence.py pure + live shell + JSON CLI; TA_ENGINE_VER 1.1.0 and tier1 payload snapshot [wave 4]
- [x] 21-09-PLAN.md — end-to-end evidence walk-forward, rule->code->test coverage, firing-rate measurement report [wave 5]
- [x] 21-10-PLAN.md — operator sign-off of [ASSUMED] decisions/parameters; live ta_pivots re-stamp [wave 6, checkpoint]
- [x] 21-11-PLAN.md — gap closure: BRK-01 de-bounce (BRK-09 re-arm hysteresis, BRK-10 same-bar collapse, REARM_MARGIN_ATR), TA_ENGINE_VER 1.1.1, measurements + sensitivity grid [wave 7]
- [x] 21-12-PLAN.md — gap closure: operator re-review of BRK-01/09/10 and deferred parameters, live ta_pivots re-stamp, evidence integration tests [wave 8, checkpoint]

### Phase 22: TA Tier 2 — Chart Patterns

**Goal**: Thirteen chart-pattern families detected with explicit numeric validation criteria rather than shape similarity, each carrying decomposable confidence, lifecycle status and an invalidation level — with instrumentation that makes a miscalibrated detector visible rather than silently accepted.
**Depends on**: Phase 21 (structure and levels — necklines and pattern boundaries are built from them)
**Requirements**: TA-08, TA-09, TA-10, TA-11, TA-12, TA-13, TA-14, TA-25, TA-26
**Success Criteria** (what must be TRUE):

  1. Reversal (Double Top/Bottom, Head and Shoulders, Inverse H&S), continuation (Ascending/Descending/Symmetrical Triangle, Bull Flag, Bear Flag, Pennant) and wedge (Rising, Falling) patterns are detected, each against explicit numeric criteria
  2. Cup and Handle is detected with a capped confidence ceiling that structurally prevents it alone driving a high-confidence setup classification
  3. The trendline-construction convention is declared in policy as a decision before any pattern depends on it, and every pattern carries a decomposable confidence score, developing/confirmed/invalidated status, its neckline or breakout level, and an explicit invalidation level
  4. Synthetic positive and negative fixtures exist per pattern family, covering correct detection, correct rejection on insufficient shape, developing versus confirmed, invalidated, multiple simultaneous, conflicting, and no-pattern cases
  5. Pattern firing rate is instrumented and reviewed from the first run over real tickers, and a family firing on an implausible share of ticker-days is treated as evidence the threshold is wrong rather than accepted

**Plans**: 16 plans in 9 waves (22-05 and 22-15 are operator gates; 22-16 is the budgeted firing-review gap closure)
Plans:

- [x] 22-01-PLAN.md — Tier 2 contracts: output types, pattern_params.py, pattern_rules.py, policy/ta-patterns.md (D-22-01 trendline convention declared), parity test [wave 1]
- [x] 22-02-PLAN.md — synthetic path builders (path_bars, mirror_points, spike_volumes) and the SWING-01 replay-order pin (A14) [wave 1]
- [x] 22-03-PLAN.md — engine/ta/swings.py (significant swings, PatternContext) and engine/ta/trendlines.py (TL-01..07), walk-forward + provisional-tail mutant, swing counts [wave 2]
- [x] 22-04-PLAN.md — engine/ta/pattern_confidence.py: six components, bands, Cup ceiling as the single PatternEvent constructor [wave 2]
- [x] 22-05-PLAN.md — operator gate on the foundation conventions (D-22-01/02/03/06/07/16) before any family [wave 3, checkpoint]
- [x] 22-06-PLAN.md — TA-26 report library with IMPLAUSIBLE flags and bite test (scripts/ta_pattern_report.py) [wave 3]
- [x] 22-07-PLAN.md — double top/bottom, head and shoulders, inverse (TA-08) [wave 4]
- [x] 22-08-PLAN.md — triangles and wedges with the exhaustive geometry table (TA-09, TA-10) [wave 4]
- [x] 22-09-PLAN.md — bull/bear flag and pennant (TA-09) [wave 4]
- [x] 22-10-PLAN.md — cup and handle with the dwell proxy and capped band (TA-11) [wave 4]
- [x] 22-11-PLAN.md — engine/ta/patterns.py: creation, identity, suppression, lifecycle replay, reported set, conflicts (TA-13) [wave 5]
- [x] 22-12-PLAN.md — evidence wiring, TA_ENGINE_VER 1.2.0 + snapshots, walk-forward and leak mutants [wave 6]
- [x] 22-13-PLAN.md — TA-25 13 x 7 synthetic fixture matrix with coverage test [wave 6]
- [x] 22-14-PLAN.md — report CLI, first-run 22-PATTERN-MEASUREMENTS.md, rule->marker->test and hidden-tunable scans [wave 7]
- [x] 22-15-PLAN.md — operator sign-off of rules, parameters and firing rates; live ta_pivots re-stamp at 1.2.0 [wave 8, checkpoint]
- [x] 22-16-PLAN.md — firing-review gap closure: value changes under a patch bump, zero-unreviewed-flags regression, re-review [wave 9, checkpoint]

### Phase 23: TA Tier 3 — Confirmation Signals

**Goal**: Volume, divergence, failure and conflict evidence that qualifies what Tiers 1–2 detected — exposed as structured evidence and never resolved into a directional verdict.
**Depends on**: Phase 22 (patterns), Phase 21 (structure and levels)
**Requirements**: TA-15, TA-16, TA-17, TA-18
**Success Criteria** (what must be TRUE):

  1. Volume confirmation evaluates breakouts, breakdowns, pattern confirmations, trend strength, exhaustion and consolidation contraction, reusing the existing `vol_ma20` / `vol_ratio` / `obv` / `adtv20_idr` rather than recomputing them
  2. Bullish and bearish RSI and MACD divergence are detected over confirmed swing points — never adjacent candles — and pass the walk-forward harness
  3. Failed breakouts and breakdowns are detected and linked back to the specific level and structure state they failed against
  4. Momentum-versus-structure conflicts are exposed as named structured evidence, and no code path resolves a conflict into a directional conclusion

**Plans**: 16 plans in 13 waves (23-10 is the operator sign-off gate, preceded by the 23-09 measurement run; 23-11..23-14 are gap closure for the 23-10 veto, ending in the 23-14 re-sign-off gate; 23-15..23-16 close code-review warnings WR-01/WR-02)
Plans:

- [x] 23-01-PLAN.md — Tier 3 contracts: output types, confirm_params.py (43), confirm_rules.py (30 rules), policy/ta-confirmation.md (D-23-01..17), parity test, vocabulary scan [wave 1]
- [x] 23-02-PLAN.md — synthetic builders (divergence_path, breakout_series, declining_volumes) and the pattern_analysis single-run sibling [wave 1]
- [x] 23-03-PLAN.md — engine/ta/momentum.py: RSI/MACD/OBV per timeframe with daily parity, RAW-value adtv20_idr, momentum state (MOM-01..04) [wave 2]
- [x] 23-04-PLAN.md — engine/ta/failures.py: failed breakouts/breakdowns linked to Tier 1 level and structure, walk-forward (TA-17) [wave 2]
- [x] 23-05-PLAN.md — engine/ta/divergence.py: RSI/MACD divergence over settled swings, status replay, walk-forward, provisional-tail and adjacent-candle mutants (TA-16) [wave 3]
- [x] 23-06-PLAN.md — engine/ta/volume.py: breakout/breakdown, pattern, trend, climax, contraction volume on the shared ladder (TA-15) [wave 3]
- [x] 23-07-PLAN.md — engine/ta/conflicts.py truth table + engine/ta/confirmation.py assembler + AST no-verdict and consumer scans (TA-18) [wave 4]
- [x] 23-08-PLAN.md — evidence wiring, TA_ENGINE_VER 1.3.0 + snapshots, whole-set walk-forward and leak mutant [wave 5]
- [x] 23-09-PLAN.md — scripts/ta_tier3_report.py, first-run 23-TIER3-MEASUREMENTS.md (anchor comparison, distributions, sensitivity), rule->marker->test scans [wave 6]
- [x] 23-10-PLAN.md — operator sign-off of Tier 3 definitions/thresholds, value changes under a patch bump, zero-unreviewed-flags regression, live re-stamp [wave 7, checkpoint resolved: veto-rule 2026-10-10; live re-stamp deferred; gap closure required]
- [x] 23-11-PLAN.md — gap closure: DIV-08 divergence liveness (confirmed live for DIV_CONFIRMED_LIVE_BARS 10/4/3 bars, fact and status kept), CFL-03 live-only, TA_ENGINE_VER 1.4.0 [wave 8]
- [x] 23-12-PLAN.md — gap closure: CFL-04 developing-only with Tier 3 WEAK_VOLUME_CONFLICT_RATIO_MAX 1.0, CFL-05 within FAILED_MOVE_LIVE_BARS while the close stays inside the failed edge, CONFLICT_RECENT_BARS removed, TA_ENGINE_VER 1.4.1 [wave 9]
- [x] 23-13-PLAN.md — gap closure: reported-vs-live divergence shares, sensitivity grid over the new parameters, 23-TIER3-MEASUREMENTS.md at 1.4.1 with before/after notes [wave 10]
- [x] 23-14-PLAN.md — operator re-sign-off of D-23-18..21 and remaining ASSUMED items, xfail lifted, validation signed, live ta_pivots re-stamp [wave 11, checkpoint]
- [x] 23-15-PLAN.md — gap closure (review WR-01): VOL-06 contracting uses the whole-window mean as the approved rule states, TA_ENGINE_VER 1.4.2, measurements regenerated [wave 12]
- [x] 23-16-PLAN.md — gap closure (review WR-02, IN-01, IN-03): CFL-04 ceiling enforced on the sensitivity grid, descriptive divergence error, TA-15..18 traceability Complete [wave 13]

### Phase 24: TA Tier 4 — Setup Synthesis

**Goal**: Technical setups, scenarios and zones composed purely from lower-tier deterministic evidence, with the composite score gated behind its documentation condition rather than shipped by default.
**Depends on**: Phase 23 (confirmation), Phase 22 (patterns), Phase 21 (structure and levels)
**Requirements**: TA-19, TA-20, TA-21, TA-22
**Success Criteria** (what must be TRUE):

  1. Technical setups synthesise from lower-tier evidence using a documented taxonomy, and every setup is traceable to the specific Tier 1–3 evidence that composed it
  2. Bullish, neutral and bearish scenarios are expressed as condition → implication, and no output carries BUY/SELL/HOLD or valuation language
  3. Entry, target and invalidation zones are exposed where technically justified, as zones rather than single values, and never as portfolio orders or position sizes
  4. The composite technical evidence score ships only if every component and weighting is documented in policy — otherwise only decomposed sub-scores ship, and that outcome is recorded as a deliberate decision rather than an omission

**Plans**: 15 plans in 11 waves (24-10 is the operator sign-off gate, preceded by the 24-09 measurement run; 24-11..24-15 close review warnings WR-01..WR-03)
Plans:

- [x] 24-01-PLAN.md — Tier 4 contracts: synth_rules.py (33 rules + 7 scenario templates), synth_params.py, policy/ta-setups.md (D-24-01..17, composite deliberately not shipped), Tier 4 types with invariants, parity and vocabulary tests [wave 1]
- [x] 24-02-PLAN.md — engine/tests/synth_fixtures.py: keyword builders of Tier 1-3 evidence for Tier 4 unit tests [wave 1]
- [x] 24-03-PLAN.md — engine/ta/synth_evidence.py: daily view, liveness (SYN-01..04), evidence/zone references and resolver (SYN-05), Activation contract [wave 2]
- [x] 24-04-PLAN.md — engine/ta/synth_zones.py: entry/target/invalidation zones from Tier 1 bounds, measured move, distances, descriptive ratio (TA-21) [wave 3]
- [x] 24-05-PLAN.md — engine/ta/setups.py: ten rule-based setups, precedence, risk factors under CFL-01 (TA-19) [wave 3]
- [x] 24-06-PLAN.md — engine/ta/scenarios.py and components.py: template-only scenarios (TA-20) and eight decomposed components, no composite (TA-22) [wave 3]
- [x] 24-07-PLAN.md — engine/ta/synthesis.py assembler, TAEvidence.synthesis wiring, TA_ENGINE_VER 1.5.0 + snapshots, real-fixture traceability [wave 4]
- [x] 24-08-PLAN.md — walk-forward future invariance, leak mutant, non-vacuity, emitted-string vocabulary walk [wave 5]
- [x] 24-09-PLAN.md — scripts/ta_tier4_report.py, first-run 24-TIER4-MEASUREMENTS.md, rule->marker->test and hidden-tunable scans [wave 5]
- [x] 24-10-PLAN.md — operator sign-off of Tier 4 rules, thresholds and firing rates; value changes under a patch bump; live ta_pivots re-stamp [wave 6, checkpoint]
- [x] 24-11-PLAN.md — gap closure WR-02: bar_dates mismatch degrades to an unavailable synthesis (bar_dates_mismatch), explicit close guard replaces assert, SYN-01 amended [wave 7]
- [x] 24-12-PLAN.md — gap closure WR-01 + WR-03: measured_move must lie beyond the close and differ from next_level (ZON-07); zone_distance_ratio_reason with close_inside_invalidation_zone (ZON-09); D-24-18; TA_ENGINE_VER 1.6.0 + snapshots [wave 8]
- [x] 24-13-PLAN.md — report counts ratio reasons; 24-TIER4-MEASUREMENTS.md regenerated at 1.6.0 with before/after note [wave 9]
- [x] 24-14-PLAN.md — operator re-sign-off of the amended rules, D-24-18 and version 1.6.0; review resolution recorded [wave 10, checkpoint]
- [x] 24-15-PLAN.md — operator-run live ta_pivots re-stamp at 1.6.0 (or recorded deferral); human-UAT test 2 [wave 11, checkpoint]

### Phase 25: A2 Integration with TA Evidence

**Goal**: A2 consumes the new TA evidence through bundled MCP tools and remains structurally evidence-tier only, validating the TA engine against real daily use before the much larger screener consumer depends on it.
**Depends on**: Phase 24 (TA engine complete through Tier 4)
**Requirements**: PIPE-19, PIPE-20, PIPE-21, PIPE-22
**Success Criteria** (what must be TRUE):

  1. A2 reaches the new TA evidence through `get_technical_setup`/`get_technical_levels` bundled MCP tools, preserving its existing tool call order and evidence-only contract
  2. A2's citation-resolution CI check extends to every new TA evidence type by numeric equality (zone bounds, neckline levels, pivot values, invalidation prices), not mere citation presence
  3. A2 remains structurally unable to emit BUY/SELL/HOLD or valuation language despite the far richer payload
  4. A2's output length and hedge language are bounded, verified against synthetic violations constructed specifically against the new evidence types, so richer evidence does not simply become longer, more confident-sounding prose

**Plans**: 10/11 plans executed (7 executed in 5 waves; gap closure 25-08..25-11 in 2 waves from 25-REVIEW.md WR-01..03; 25-07 and 25-11 are operator checkpoints)
Plans:

- [x] 25-01-PLAN.md — engine/ta/finding_grammar.py + engine/ta/catalog.py: single home of citeable TA rows (label grammar, ranked zones, Tier 1-4 rows, full_catalog), size bounds, no TA_ENGINE_VER move (PIPE-19, PIPE-20) [wave 1]
- [x] 25-02-PLAN.md — A2 schema discipline: A2_* caps (OPERATOR-TUNABLE), hedge/certainty lexicons, status-inflation rule, TA-finding shape and unique labels, PIPE-21 drift guard (PIPE-20, PIPE-21, PIPE-22) [wave 2]
- [x] 25-03-PLAN.md — get_technical_setup / get_technical_levels on idx-data: on-demand compute, explicit null gap on stale pivots, SRC_TA, bounded closed-vocabulary payload (PIPE-19, PIPE-21) [wave 2]
- [x] 25-04-PLAN.md — engine/analysis/ta_evidence_check.py exact-Decimal verifier + live shell; zero tolerance for TA citations in resolve_citations (PIPE-20) [wave 3]
- [x] 25-05-PLAN.md — a2.md tools grant, preserved call order, Technical evidence section; agent-definition parity tests (PIPE-19, PIPE-21, PIPE-22) [wave 3]
- [x] 25-06-PLAN.md — fail-closed post-A2 numeric-equality check in dispatch, daily_engine wiring, pivot-refresh ordering test and flagged no-ingest gap (PIPE-19, PIPE-20) [wave 4]
- [x] 25-07-PLAN.md — latency measurement, integration run, validation sign-off, operator-run live A2 and decisions (PIPE-19..22) [wave 5, checkpoint]
- [x] 25-08-PLAN.md — gap WR-02 + IN-01: normalised is_ta_label at every call site (schema, A4/A5 ban, TA cap, resolver zero tolerance), \Z grammar anchors (PIPE-19, PIPE-20, PIPE-22) [gap wave 1]
- [x] 25-09-PLAN.md — gap WR-03 + IN-03: catalog defects reported as PIPE-20 CATALOG-ERROR (verifier) and named ToolError (TA tools), data gaps unchanged; _tf ValueError, typed _zone_slot (PIPE-19, PIPE-20) [gap wave 1]
- [x] 25-10-PLAN.md — gap WR-01: R3 reads only verified agent_ids; post_synthesis_check fails R3 closed if it cites an excluded analyst; tombstoning rejected (PIPE-20) [gap wave 1]
- [x] 25-11-PLAN.md — gap housekeeping: VALIDATION.md rows and evidenced sign-off, operator-started test Postgres on :5433 for integration run, REQUIREMENTS traceability (PIPE-19..22) [gap wave 2, checkpoint]

### Phase 26: Mobile & Push Delivery

**Goal**: The daily brief, weekly digest and screener output become reachable from Claude mobile and desktop and reach the operator's phone as a real push notification, with the mobile surface scoped read-only by a reviewed, CI-checked allowlist.
**Depends on**: Phase 14 (idx-data reachable on Cloud Run), Phase 16 (idx-journal cutover or its recorded fallback decided)
**Requirements**: DELIV-05, DELIV-06, DELIV-07, DELIV-08, DELIV-09, INT-03
**Success Criteria** (what must be TRUE):

  1. A real end-to-end test notification from a real scheduled job to a real installed app runs successfully before the push channel (ntfy vs. Telegram) is chosen
  2. The daily brief reaches the operator's phone as a push notification, preserving the existing action-day-only notification discipline exactly — no notification on quiet days
  3. The weekly digest and screener output reach the phone on their own cadence
  4. The mobile connector exposes read tools only — `idx-journal` write tools are excluded by a reviewed, written allowlist, so a decision cannot be committed from a phone — and a CI check asserts the deployed connector's exposed tool scope matches that allowlist
  5. Operator can ask VINN about the book from Claude mobile and Claude desktop and receive answers citing stored thesis, live indicators, and policy limits together

**Plans**: 8 plans in 4 waves
Plans:

- [ ] 26-01-PLAN.md — Settings + hashed list-only CI token verifier and ToolScopeMiddleware, proven in-process [wave 1]
- [ ] 26-02-PLAN.md — idx_journal_ro read-only service, code-generated allowlist, cloud_run.json entry [wave 2]
- [ ] 26-04-PLAN.md — Daily phone push (to_phone, guarded transport, probe CLI, channel record guard) [wave 2]
- [ ] 26-03-PLAN.md — check_tool_scope.py gate + tool-scope.yml with mutation test [wave 3]
- [ ] 26-05-PLAN.md — notify_weekly transport-only weekend push + Saturday launchd [wave 3]
- [ ] 26-06-PLAN.md — D-07 channel probe job + operator two-day test and channel choice [wave 3, checkpoints]
- [ ] 26-07-PLAN.md — Operator provisioning, validation deploy, connector swap [wave 3, checkpoints]
- [ ] 26-08-PLAN.md — Live gate proof, quiet-day confirmation, production enable, INT-03, RUNBOOK [wave 4, checkpoints]

### Phase 27: Weekly Digest & Screener

**Goal**: A zero-token weekly digest of the existing book ships alongside the ~963-ticker screener, whose weekly cadence is fixed only after an empirical compute-cost spike, and whose `nothing_qualified` circuit breaker is proven to actually fire rather than merely existing as code.
**Depends on**: Phase 24 (TA engine complete — the screener ranks on Tier 4 setups)
**Requirements**: DGST-01, DGST-02, DGST-03, SCRN-01, SCRN-02, SCRN-03, SCRN-04, SCRN-06, SCRN-07, SCRN-08, SCRN-09, SCRN-10
**Success Criteria** (what must be TRUE):

  1. A weekly digest is committed covering the week's triggers, thesis changes and risk state for existing holdings, as zero-token pure aggregation — a week with nothing material produces a short, honest "nothing changed" digest
  2. An empirical compute-cost spike (a timed dry run of the adjust/indicators/TA loop over roughly 100 of the 963 tickers) is run and its result used to fix the screener's weekly cadence design, before the production ranking pipeline ships
  3. Hard pre-filters (`adtv20_idr` floor, Watchlist-board/suspension/UMA exclusion, minimum trading history, data-completeness gate) run before ranking, and the shortlist requires both a rank cutoff and an absolute score floor, both declared in `policy/screener.md` before the first production run
  4. `nothing_qualified` is instrumented and reported from run 1, and is observed to actually fire at least once in a realistic multi-week trial period — not merely present as unexercised code
  5. Screener output lands only in `watchlist/` with a schema-enforced `disposition: candidate_for_research`, routes through the same minimum-holding-period/turnover machinery as any other candidate, and universe OHLCV/TA storage stays inside the hybrid design (1-2 years of universe OHLCV persisted, TA computed transiently, only rankings/shortlist persisted) so Neon Free's ceiling holds

**Plans**: TBD

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 13. Cloud Foundation — Sizing & CAS Spike | 6/6 | Complete   | 2026-09-15 |
| 14. idx-data to Cloud Run (read-only) | 9/9 | Complete   | 2026-09-28 |
| 15. Mac Split-Brain Fix | 5/5 | Complete    | 2026-09-30 |
| 16. idx-journal to Cloud Run (GraphQLBackend cutover) | 13/13 | Complete    | 2026-10-02 |
| 17. Concentration Cap Removal | 4/4 | Complete    | 2026-10-02 |
| 18. Reflection & Lessons Agent | 8/8 | Complete    | 2026-10-03 |
| 19. Backlog Seeds — Manual Disclosure & Quarterly De-cumulation | 7/7 | Complete    | 2026-10-06 |
| 20. TA Foundation — Confirmed Pivots, Timeframes & Test Harness | 9/9 | Complete    | 2026-10-06 |
| 21. TA Tier 1 — Market Structure & Levels | 12/12 | Complete    | 2026-10-08 |
| 22. TA Tier 2 — Chart Patterns | 16/16 | Complete    | 2026-10-08 |
| 23. TA Tier 3 — Confirmation Signals | 16/16 | Complete   | 2026-10-10 |
| 24. TA Tier 4 — Setup Synthesis | 15/15 | Complete    | 2026-10-12 |
| 25. A2 Integration with TA Evidence | 11/11 | Complete    | 2026-10-12 |
| 26. Mobile & Push Delivery | 0/TBD | Not started | - |
| 27. Weekly Digest & Screener | 0/TBD | Not started | - |

## Sequencing Notes

This roadmap deliberately preserves the ordering four independent research files converged on (`.planning/research/SUMMARY.md`, `ARCHITECTURE.md`, `PITFALLS.md`, `FEATURES.md`) rather than grouping by feature-group convenience:

- **Phase 13 (CAS spike) is first and non-parallelizable** — no production prior art exists for GraphQL `createCommitOnBranch` under concurrent/ambiguous-outcome writers, and the cost of being wrong is silent corruption of the one system whose value proposition is "never lose a thesis." Its fallback (write path stays local, reads go cloud) was decided in advance, recorded in `REQUIREMENTS.md`'s Operator Decisions table, so a failed spike degrades scope rather than blocking the milestone.
- **Phase 15 (Mac split-brain fix) lands before Phase 16 (idx-journal cutover), not after** — building the cloud side first and fixing the Mac side "later" is precisely the ordering that would ship the split-brain bug to production.
- **Phase 14 (idx-data, read-only) ships before Phase 16 (idx-journal, write-capable)** — v1.0's own precedent: de-risk the deployment story on a server where a bug cannot corrupt state.
- **Phase 20 (TA Foundation) is its own phase, ahead of every tier** — `confirmed_date` pivots (TA-01), higher-timeframe derivation (TA-06), `TA_ENGINE_VER` (TA-23) and the walk-forward harness (TA-24) are inherited by all four tiers and by the screener. Retrofitting any of them after patterns and setups exist is far more expensive than deciding them up front, and the repainting bug they prevent produces plausible, well-formatted output every time rather than an error.
- **The TA engine is split across five phases (20-24) rather than one** — operator decision at roadmap approval, 2026-09-14. The four tiers were originally scoped as a single 26-requirement phase, roughly 4x every other phase in the milestone. Splitting gives a verification gate between each tier, which matters because Tier 4 composes Tiers 1-3 by construction: a defect in Tier 1 discovered during Tier 4 is expensive to unwind. The cost of the split is four extra phase boundaries to manage across work that shares `TA_ENGINE_VER`, a schema and a test harness.
- **TA tiers build strictly 1 → 2 → 3 → 4 (Phases 21 → 22 → 23 → 24)** — Tier 4 composes all prior tiers by construction and cannot be built first.
- **Phase 25 (A2 integration) comes after Phase 24 and before Phase 27 (screener)** — a small, real daily consumer validates the TA engine before a 963-ticker consumer depends on it.
- **Phase 27 (screener) is last** — it is simultaneously the largest unmeasured compute cost in the milestone and the feature most opposed to the project's stay-silent behavioral premise; it should not be built until the machinery underneath it (correct pivots, the confirmed-date discipline, proven patterns) is already validated at small scale.
- **Phases 17, 18, 19 (concentration-cap removal, reflection agent, backlog seeds) have zero dependency on the cloud or TA tracks** and are sequenced to run in parallel with Phases 13-16 and 20-25, keeping milestone wall-clock down. They are numbered sequentially here for roadmap clarity, not to imply they must execute in that order relative to the cloud/TA phases.
- **Phase 27 folds in the weekly digest (DGST-*)**, which has no dependencies of its own, alongside the screener — the same grouping the research's own "Implications for Roadmap" section used, since both are weekly-cadence, mostly-zero-token aggregation work best reviewed together.

---

*Roadmap created: 2026-08-05*
*v1.0 milestone closed 2026-09-12 — see [.planning/milestones/v1.0-ROADMAP.md](milestones/v1.0-ROADMAP.md) for full phase-by-phase detail, success criteria, and evolution notes.*
*v2.0 roadmap created: 2026-09-12 — 74/74 requirements mapped, zero orphans. Sequencing derived from `.planning/research/SUMMARY.md`/`ARCHITECTURE.md`/`PITFALLS.md`'s converged phase ordering, not reshuffled.*
*v2.0 roadmap revised: 2026-09-14 — 15 phases (13-27). The TA engine, originally a single 26-requirement Phase 20, was split into a foundation phase plus one phase per tier (20-24) at operator decision, so each tier carries its own verification gate before the next composes it. Downstream phases renumbered 21-23 → 25-27. Requirement coverage unchanged at 74/74.*
