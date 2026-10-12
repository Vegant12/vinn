# VINN

## What This Is

A semi-automated equity research system for the Indonesia Stock Exchange (IDX). It maintains a persistent, versioned investment thesis for every company under consideration — both current holdings (`positions/`) and companies being researched before any capital is committed (`watchlist/`) — monitors holdings for material change, and produces structured research artifacts using a multi-agent LLM pipeline built on Claude. Single-user, personal research only — it never places orders and is never distributed to others.

**Corrected 2026-08-07:** the original wording ("thesis for each position in a watchlist") conflated two concepts. The repo now has two directories: `positions/` for every company that is or has ever been held (`status: HOLDING | SOLD`), and `watchlist/` for companies under research that have never been bought (`status: WATCHLIST | REJECTED`). A company promotes from watchlist to holding via `git mv`, never a copy — one canonical research file per company, carried across its lifecycle. See `IDX_RESEARCH_BLUEPRINT.md` §5.2/§5.2b.

Full design spec lives in [IDX_RESEARCH_BLUEPRINT.md](../IDX_RESEARCH_BLUEPRINT.md). That document is the authoritative technical reference; this file tracks scope and evolution.

## Core Value

Never lose a thesis or the reasoning behind it — every position has a written, falsifiable rationale in git, and every rated call is logged so decision quality becomes measurable rather than remembered.

## Requirements



### Validated

Validated in Phase 3: Market Data Ingestion (2026-08-19):

- [x] DATA-01..05, DATA-08..18 — five years of IDX-authoritative OHLCV, real turnover/frequency, foreign flow, KSEI ownership, IHSG-based trading-day oracle, ticker flags/special-notation/board-membership history, announcements (content-hash dedup, retention-floor honesty), XBRL financials, and a nightly IDX-vs-yfinance reconciliation, all resumable and idempotent on `(source, run_key)`
- The real five-year backfill ran against production IDX/BI/KSEI/yfinance and surfaced two real `announcements.py` defects fixed live, not caught by fixtures
- See `03-VERIFICATION.md` (5/5 roadmap success criteria, 16/16 requirements) for full evidence

Validated in Phase 4: Adjusted Series, Indicators & Grading Primitives (2026-08-20, VERIFICATION.md still pending — see Known Limitations):

- [x] DATA-06/07, IND-01..05, IND-07, LEDGER-03 — `adj_factor` computed and stored by this project (TERP + share-ratio, compounded, never a copied `Adj Close`), all 25 blueprint indicator fields on the adjusted series, calendar-oracle-sized rolling windows, lot/tick-size utilities, and a pure-function prediction grader
- The IND-05 gate (corporate-action replay test across real BBRI/PANI rights issues, with a negative control) runs on every push via a dedicated CI job
- **Known limitation:** no `04-VERIFICATION.md` was ever run for this phase — a process gap, not a functional one. `04-UAT.md` (7/7 human-run tests pass) and `04-REVIEW.md` (0 critical) stand in; the v1.0 milestone audit independently confirmed this phase's exports are genuinely used downstream. Recommend closing with `/gsd-validate-phase 04` early in the next milestone.

Validated in Phase 5: Trigger & Risk Engine (2026-08-21, VERIFICATION.md still pending — see Known Limitations):

- [x] TRIG-01..05, TRIG-07, RISK-01..06 — all sixteen-plus-one trigger rules with evidence payloads, mute-with-mandatory-expiry, absolute floors alongside ratio thresholds, six pure risk checks (concentration, liquidity, flags, grandfathering, correlated clusters) emitting PASS/WARN/BLOCK verdicts, reading positions from a shallow git clone with zero journal-service dependency
- TRIG-06 (the 80% quiet-day calibration gate) shipped at 68.25% — an honest, thoroughly-evidenced shortfall, not hidden — and was formally resolved by Phase 10's operator accept-as-is re-sign-off
- **Known limitation:** same as Phase 4 — no `05-VERIFICATION.md` exists. `05-REVIEW.md` (0 critical, 4 warnings on unrelated perf/duplication) and passing test suites (incl. `test_mutes.py` 24/24 for TRIG-07) stand in. Recommend `/gsd-validate-phase 05` alongside Phase 4's.

Validated in Phase 6: Daily Brief & Ledger Automation (2026-08-22):

- [x] BRIEF-01..09, LEDGER-06/07, OVR-01..03 — a committed markdown brief every trading day with a quiet-day-primary, zero-token format; market context, trigger separation, risk breaches with contributing positions, corporate-action calendar, three-tier data-gap taxonomy, and a mandatory-free-text override path logged as labelled data
- This is the phase where the project's core value is met — if Phases 8-9 were deleted, "never lose a thesis" and "surface material change within a day" would both still hold
- Gap-closure rounds (06-09..13) fixed a per-source STALE_DATA classification gap, added a `--dry-run` write gate, and closed two whole-book override/cluster-rendering defects (WA-01/WA-02) found in human UAT
- See `06-VERIFICATION.md` for the bulk of this phase's evidence — note its LEDGER-04 verdict is now stale, superseded by Phase 12's independent live re-run (34/34 passed)

Validated in Phase 10: Trigger Calibration & Phase 9 Gate Resolution, gap closure (2026-09-02):

- [x] TRIG-06 — the operator gave a new, dated (2026-09-02), explicit accept-as-is decision on the 68.25% quiet-day rate, naming the Phase 9 sequencing bypass plainly on the record rather than leaving it implicit
- This phase is a governance/record fix, not a rebuild — no calibration numbers, trigger rules, or engine code changed
- See `10-VERIFICATION.md` (11/11 must-haves, re-verified) for full evidence

Validated in Phase 1: Governance, Policy & Thesis Foundation (2026-08-10):

- [x] Repo structured per blueprint §4 (`policy/`, `universe/`, `positions/`, `watchlist/`, `engine/`) — CI-enforced private, hygiene-gated, secret-scanned
- [x] `policy/IPS.md` written — sizing, sector caps, liquidity rule, exclusions, turnover cap; grandfathered breaches dated with an explicit exit condition
- [x] `policy/conviction-scale.md` written — conviction 1–5 mapped to probabilities, so a Brier score is computable retrospectively
- [x] A thesis file per current holding (`positions/BBCA.md`, `BBRI.md`, `CBDK.md`) with explicit, falsifiable invalidators, schema-validated against a `PositionHolding | PositionSold` discriminated union
- [x] `watchlist/` schema exists and validates against its own Pydantic model (`WATCHLIST | REJECTED`) — scaffolded, zero entries required yet, `git mv` promotion procedure documented and `security_id`-continuity checked
- [x] Prediction ledger started as JSONL — one honestly-backdated row per existing position, `thesis_hash` mechanically resolved against real git blobs

Validated in Phase 2: IDX Access & Host Foundation (2026-08-11):

- [x] ACCESS-01/02 — `curl_cffi` TLS-fingerprint impersonation, warmed session, jittered paced requests, bounded retry (`engine/ingest/idx_fetch.py`)
- [x] ACCESS-03/04 — challenge pages classified by content-type before `json.loads`; exhausted retries degrade to `StaleData`, never a crash (`engine/ingest/classify.py`, `engine/ingest/result.py`)
- [x] ACCESS-05 — `PlaywrightFetcher` escape-hatch interface wired, deliberately unimplemented (raises `NotImplementedError`), no `playwright` import in the hot path
- [x] ACCESS-06 — manual disclosure entry CLI (`scripts/manual_disclosure_entry.py`) as the disclosure-feed degrade path
- [x] OPS-08 — typed `Settings` reading `.env` outside version control, fail-fast, `extra="forbid"`, 600-permission gate
- [x] Spike 1 (egress-IP / Cloudflare durability) resolved: **PASS** — 1250/1250 paced requests from the operator's own network, zero challenges (`02-SPIKE-1-RECORD.md`). Hosting decision: no VM needed, operator's own machine is the candidate production host.
- [x] Spike 2 (`Remarks` decode) resolved: **FAIL** — the 17-letter notation hypothesis did not reliably match the official page. Phase 3's flag source is settled instead as `ListingBoard == "Watchlist"` plus `GetAnnouncement` filtering (`02-SPIKE-2-RECORD.md`).

Validated in Phase 8: MCP Services, idx-data & idx-journal (2026-08-25):

- [x] DSVC-01/02/03/04/05 — `idx-data` read-only server: 14 named, typed tools per concern (quote, ohlcv, indicators, financials, announcements, corporate actions, flow, ownership, flags, macro, peers, triggers, risk, index), every response carries as-of date and source, no general query interface (DSVC-03 gate), stateless cold start proven, authenticated
- [x] JRNL-01/03/05/06 — `idx-journal` read tools return the CAS tokens a write must present; field-level patches carry the expected prior blob; `UpdatePositionPatch` structurally excludes rating/conviction; commit messages read as a thesis-change narrative
- [x] JRNL-02/03 — `engine/journal/cas.py`'s compare-and-swap (`flock` + `write_with_cas`) proven against a real two-writers-one-commit race on a scratch repo; retrofitted into every git-committing path in `daily_engine.py`/`record_override.py` (RESEARCH A3), closing a gap the first verification pass caught (`_persist_run_log`'s OPS-02 commit) via gap-closure plan 08-10
- [x] JRNL-04/INT-02 — `commit_decision()` writes thesis + event row + prediction row in one commit or none, pre-edit thesis hash checked, mandatory free-text reason
- [x] JRNL-07 — `assert_journal_writable` fails closed; an unreachable journal aborts the caller rather than producing unpersistable analysis
- [x] INT-01 — ad-hoc questions in chat answered from stored thesis, live indicators, and IPS limits together, nulls returned explicitly
- Both MCP servers, the `mcp-servers` CI gate, RUNBOOK procedures/known-limits register, and operator INT-01/JRNL-07 sign-off shipped in parallel with Phases 6–7 per the roadmap's concurrency note
- See `08-VERIFICATION.md` (5/5 roadmap success criteria passed on re-verification) for full evidence

Validated in Phase 9: Analysis Pipeline (2026-08-26):

- [x] Agent definitions for A2 (technical), A4 (disclosure), A5 (macro), R3 (research manager) — `.claude/agents/{a2,a4,a5,r3}.md`, tool allowlists structurally enforce process isolation (PIPE-04) and the A/R-tier boundary (no `idx-data` tools for R3; no write tools beyond `write_analysis_artifact` for A-tier)
- [x] Orchestrator standing instructions — `scripts/daily_engine.py::_llm_analysis_step`, four preflight gates (PIPE-01 unmuted-trigger, PIPE-17 journal-writable, PIPE-15 budget, PIPE-16 escalation-rate) run before any subprocess spawns
- [x] Scheduled `daily-delta` routine — folded into the existing `daily_engine.py::run_date` unattended pipeline rather than a separate Claude Code Routine (09-CONTEXT.md D-01/D-03); Spike 3 (MCP inside a scheduled headless session) resolved **PASS** — see Open Spikes below
- [x] Trigger-class → analyst routing with the ≤2-analysts-per-ticker rule — `policy/routing.yml` + `engine/analysis/routing.py::plan_dispatch` (PIPE-02/03), a collision beyond 2 classes escalates rather than dispatching a third analyst
- [x] `record_prediction` enforced on any rating or conviction change — thesis-status changes with no available decision tier park as `PENDING_DECISION` (PIPE-12) via `engine/analysis/pending.py`, surfaced in every daily brief until a `commit_decision` call resolves it
- Real end-to-end run executed on 2026-06-15 against production data with real model calls (1,232,291 tokens, ~12 min wall time), reviewed by the operator and signed off — see `09-SIGNOFF.md`. R3 correctly reached WEAKENED on BBCA (an unexplained price swing and dividend cut, with the position's NIM/CASA/credit-cost invalidators untestable — see backlog 999.1) and INTACT on CBDK.
- See `09-VERIFICATION.md` (5/5 roadmap success criteria, 18/18 PIPE requirements) and `09-REVIEW.md` (code review: 5 non-blocking warnings, 8 info items) for full evidence

Validated in Phase 999.1: Fundamental Ratio Computation, NIM/CASA/credit cost/net gearing (2026-08-27):

- [x] The Phase 9 sign-off gap closed — NIM, CASA ratio, credit cost (BBCA/BBRI) and net gearing (all other tickers) computed by `engine/compute/ratios.py` from already-ingested XBRL components, declared as data in `policy/fundamental-ratios.yml` (D-02: zero Python arithmetic outside the registry), stored in `fundamental_ratios` with a `RATIO_ENGINE_VER` stamp, exposed to A4 via `get_fundamental_ratios` (A4 cites, never derives — HARD RULE 2)
- [x] A blocking correctness defect in `engine/etl/financials.py` (last-write-wins over duplicate XBRL facts, silently keeping the wrong reporting period) was found and fixed first (999.1-01), then every `financials` row was replayed from the 176 cached `var/raw/` archives with zero IDX network requests (999.1-07 Task 3)
- [x] Three convention decisions (NIM's earning-asset basket, credit cost's forced `any_of` basis across BBCA/BBRI's mutually exclusive XBRL tags, net gearing's interest-bearing debt basket) reviewed and signed off by the operator at a locked checkpoint (999.1-04) before any golden snapshot was generated
- [x] Live-database verification run and approved by the operator 2026-08-27: schema applied, backfill written for BBCA/BBRI/CBDK/PANI/PTRO/AMMN/RAJA, 9/9 integration tests passed, BBCA 2025FY NIM=6.05%/CASA=84.22%/credit_cost=0.51% and CBDK net_gearing=-32.8% all pinned exactly — see `999.1-07-SUMMARY.md`'s "Task 3 Resolution"
- One follow-up logged rather than fixed in-phase: quarterly `fundamental_ratios` rows hold IDX's cumulative year-to-date figures, not discrete quarters, so a literal "N consecutive quarters" invalidator reading needs a de-cumulation step first — `SEED-003`. CBDK's pre-sales invalidator remains untestable (not an XBRL fact at all) — `SEED-002`, unchanged from Phase 9's finding.
- See `999.1-VERIFICATION.md` (32/32 must-haves, independently re-verified against the live database) for full evidence

Validated in Phase 11: Schedule Data Compute Pipeline (2026-09-10):

- [x] OPS-01/DATA-06/DATA-07/IND-06 — `scripts/daily_engine.py`'s `run_date()` runs five ETL sources and two compute steps (ohlcv_flow, ticker_flags, announcements, reconcile, adjust, indicators) in-process through the existing `step()` wrapper, with the `ihsg` trading-day oracle top-up moved before the gate so a stale oracle self-heals instead of crashing. Proven live on 2026-09-10: all six sources recorded `etl_run_log` rows in one scheduled invocation, `ohlcv.adj_factor` NULL count is 0, and `indicators.high_52w`/`low_52w` NULLs are confirmed confined to a warm-up prefix. This is Phase 7's OPS-01 claim made genuinely true — Phase 7 installed the scheduler but it only ever invoked `daily_engine.py` starting at the trigger step; nothing topped up the oracle or recomputed `adj_factor`, which is how the calendar oracle went stale unnoticed.
- [x] OPS-04/DELIV-01/DELIV-04 — re-validated with real evidence beyond Phase 7's original claim: OPS-04's watchdog correctly reported `failure` on three real, unplanned nights the local database was down (2026-09-04/07/08) and `success` once recovered; a real DELIV-01 banner arrived for an ACTION REQUIRED day (2026-09-10) and the operator's own Acknowledge click landed a real `ack(DELIV-04):` commit, pushed to origin.
- Five real production defects were found and fixed live during this observation, none catchable by a unit test: a Cloudflare fetcher regression in `engine/etl/ihsg.py` (`quick-260902-j5z`), a `launchd`-minimal-PATH bug silently breaking every automated git commit (`quick-260903-ejy`), a confirmed ~1-day IHSG chart publish lag requiring the schedule to move twice — 17:15 → 20:00 → 20:00+22:00 fallback — plus a `run_date` idempotency guard (`skip_if_complete`) so the fallback fire can't re-notify (`quick-260904-d60`, `quick-260909-ubs`), and a second PATH gap specifically breaking desktop notifications (`quick-260910-tb3`).
- DELIV-02 (quiet-day push) and DELIV-03 (action-day deep-link, visual confirmation) remain open — no quiet trading day occurred in the 9-day observation window, and the deep-link's visible open wasn't independently watched. Tracked in `11-HUMAN-UAT.md`, not silently dropped.
- See `11-OPS-RECORD.md` (the full evidence record — nine real calendar days, seven observation questions answered with real command output) and `11-VERIFICATION.md` (8/9 requirements verified live, `human_needed`) for full evidence. `11-REVIEW.md` records two non-blocking code-review findings for future prioritization: a cross-ticker gap-contamination bug in the day-level `adjust`/`indicators` run-log grain, and `ihsg.backfill()` still under-pacing a now-Cloudflare-gated endpoint.

Validated in Phase 7: Scheduling, Delivery & Operations (2026-08-25):

- [x] OPS-01/02/03 — `launchd` runs `daily_engine.py` unattended after close on trading days; `upsert_run_row` guarantees one `run_log.jsonl` row per date, keyed and idempotent, installed and fired for real on the operator's machine
- [x] OPS-04/05 — `.github/workflows/daily-watchdog.yml` + `engine/checks/watchdog_logic.py`, a secret-free external dead-man's switch that alerts on a missing row and treats PARTIAL the same as FAILED; dispatched for real and produced a real GitHub notification
- [x] OPS-06/07 — `alert_gate.py` excludes STRUCTURAL/DEGRADED tiers to bound alert volume to ~1/week; `engine/ops/heartbeat.py` renders a committed `reports/status.md` heartbeat (mechanism proven; no real instance committed yet, blocked on the Phase 3 data-staleness gap, not a Phase 7 defect)
- [x] DELIV-01/02/03/04 — exactly one `alerter` push per run via `scripts/notify_daily.py` (self-contained quiet-day body, deep-linked action-day body); `scripts/ack_callback.py`'s `ack_at`-only mutation guard makes the read-rate measurable, exercised by a real operator Acknowledge click
- [x] Critical fix found by code review after the human checkpoint: nothing ran `git push`, so the OPS-04 watchdog could never see local commits — fixed with a `_push()` call after every commit point in `daily_engine.py`/`ack_callback.py`, proven with a real (non-mocked) push against a scratch git remote
- See `07-VERIFICATION.md` (5/5 roadmap success criteria passed) and `07-OPS-RECORD.md` for full evidence

Validated in Phase 12: Ledger Write Safety & Grading Fix, gap closure (2026-09-11):

- [x] JRNL-02 — `store.write_graded_fields()` (the daily engine's grading step) now runs inside the same `journal_lock` as every other writer of `ledger/predictions.jsonl`; a concurrent `commit_decision()` call fails loudly instead of racing it
- [x] LEDGER-04/LEDGER-05 — mechanical grading runs live against a real matured prediction and `reports/scorecard.md` reflects it; the root-cause fixture bug behind the long-standing `outcome.graded == 0` failure is diagnosed and fixed, not worked around
- [x] OPS-03 — Phase 7's original claim (above) covered the daily commit but not rerun idempotency: a same-date rerun now produces no spurious second commit (timing-only diffs suppressed, HEAD-anchored comparison), and a gap-closure plan (12-04) additionally closed a real incoherence the phase's own verification found live — a FAILED rerun could inherit a prior invocation's `committed=True`/stale `commit_sha`, which `RunLogRow._coherent` now makes unconstructible
- Two real production defects were found and fixed live during this phase, neither in the original plan: (1) earlier manual reproduction of the OPS-03 bug had run `daily_engine.py` directly against the live repo, overwriting real 2026-06-15 research data (6 real decisions) with fabricated test output in git history — restored from the last known-good commit; (2) `scripts/daily_engine.py::main()` had no way to redirect its git operations away from the live checkout, so simply running the phase's own documented regression-sweep test suite reproduced the same corruption a second time — root-caused and fixed with a `--repo-root` CLI flag, verified structurally (not just re-run once) to close the hole for every future caller of `main()`
- See `12-VERIFICATION.md` (11/11 must-haves, third pass) for full evidence

Validated in Phase 15: Mac Split-Brain Fix (2026-09-30, verification `human_needed` — see `15-HUMAN-UAT.md`):

- [x] JRNL-08 — a `JournalBackend` protocol and its `LocalCloneBackend` implementation exist (`engine/journal/backend.py`); `GraphQLBackend` remains Phase 16 (JRNL-11)
- [x] JRNL-09 — `_commit_brief`, `_persist_run_log`, `_write_graded` and `record_override.commit_entry` commit through the backend with a fetch-and-fast-forward check inside the lock; a push failure rolls back (`reset --mixed`) and retries next run instead of leaving a standing local commit. Proven against real git in `test_split_brain.py` (two-process race, Mac-vs-remote-writer race, pre-receive push rejection)
- Behaviour change: `record_override` now pushes immediately and reports failure, rather than committing locally and waiting for the next daily run to push
- Open: Postgres-dependent tests skip without `IDX_POSTGRES_TEST_DSN` (15-04's "no skipped tests" criterion unmet in the execution environment); 4 info-level review findings (IN-01..IN-04) left unfixed; `test_phase9_coverage.py` has two pre-existing failures (Phase 9 plan dir absent), unrelated to this phase
- See `15-VERIFICATION.md` (4/4 must-haves), `15-REVIEW.md` and `15-REVIEW-FIX.md` (5 warnings fixed)

Validated in Phase 16: idx-journal to Cloud Run — GraphQLBackend Cutover (2026-10-02):

- [x] JRNL-11 — `GraphQLBackend` (`engine/journal/graphql_backend.py`) implements the `JournalBackend` contract over GitHub's `createCommitOnBranch`; every journal commit carries a caller-generated `[idem:<uuid4>]` token so a retry after an ambiguous outcome is distinguishable from a conflict. idx-journal serves from Cloud Run (us-west1) behind the OAuth allowlist (operator numeric GitHub id only)
- [x] JRNL-12 — a multi-file logical transaction (`commit_decision`: thesis + ledger row) is one GraphQL mutation or none
- Live proof: contract suite PASS on the local, fake and real GitHub backends (scratch repo); production write/revert on `positions/BBCA.md` landed as two commits with distinct idem tokens and a net-zero diff; stale CAS tokens refused; rollback drill (ingress internal → all) passed
- Open: `16-REVIEW.md` lists 5 warnings (WR-01..WR-05, no criticals) on idempotency/CAS edge cases — WR-01 (headline text can spoof the idem token) and WR-03 (possible duplicate append after an ambiguous resend) are worth a hardening plan; 5 info items unfixed
- Open: local `main` carries unpushed commits (planning history); `origin` has only the two cutover commits beyond Phase 15 — push decision pending with the operator
- See `16-VERIFICATION.md` (4/4 success criteria), `16-REVIEW.md`, `16-LIVE-CONTRACT-RESULT.md`

Validated in Phase 24: TA Tier 4 Setup Synthesis (2026-10-12):

- [x] TA-19, TA-20, TA-21, TA-22 — Tier 4 builds setups, three template-only scenarios and zone-only entry/target/invalidation from lower-tier deterministic evidence; eight decomposed components, no composite score (decision recorded). Gap closure (24-11..24-15) fixed review WR-01 (measured_move must lie beyond the close and differ from next_level), WR-02 (bar_dates mismatch degrades to an unavailable synthesis instead of raising; no bare asserts) and WR-03 (`zone_distance_ratio_reason`); shipped at `TA_ENGINE_VER` 1.6.0 with D-24-18 operator-approved (Sign-off 24-14)
- Live proof: `ta_pivots` re-stamped at 1.6.0 for 7 tickers by the operator; BBCA synthesis available with 4 setups, 3 scenarios, 8 components
- Open: `24-REVIEW.md` has 2 info items (IN-01 unreachable `dt.date.min` fallback in `synth_evidence.py`; IN-02 ZON-09 wording is dense, rewording needs re-approval); `/gsd-secure-phase 24` not yet run
- See `24-VERIFICATION.md` (4/4), `24-REVIEW.md`, `24-HUMAN-UAT.md`

Validated in Phase 25: A2 Integration with TA Evidence (2026-10-12):

- [x] PIPE-19, PIPE-20, PIPE-21, PIPE-22 — A2 reads TA through two bundled on-demand tools (`get_technical_setup`, `get_technical_levels`; 18 idx-data tools), every citeable TA figure has one home in `engine/ta/catalog.py`, A2 TA findings are exact-Decimal verified against the engine (CI fixtures, live check in dispatch, fail-closed D-25-05), and A2 is capped on narrative/findings/hedging with status-inflation refused. Gap closure (25-08..25-11) fixed review WR-01 (R3 reads only verified `agent_ids` plus a read-only post-R3 citation audit), WR-02 (normalised `is_ta_label`, `\Z` anchors) and WR-03 (catalog defects fail loudly as `PIPE-20 CATALOG-ERROR`, not as stale pivots)
- Live proof: BBCA 2026-09-10 A2 run (`0b770f4`) passed `verify_ta_findings_live` with zero problems; the first write was refused at 44 findings vs cap 40 and A2 self-corrected. On-demand compute 2.5-2.8 s per ticker on Neon. DB-backed integration suites green against the local test Postgres
- Accepted limits: T-25-51 (uncited prose reuse of an excluded A2 artifact is undetectable; flagged, not reverted), D-25-08 (narrative numbers not equality-checked), D-25-11 (`--no-ingest`/historical runs do not refresh `ta_pivots`), cap calibration rests on one real run
- See `25-VERIFICATION.md` (4/4), `25-REVIEW.md`, `25-VALIDATION.md`

### Active

**Milestone v2.0 (started 2026-09-12)** — see `## Current Milestone` below for the goal and target features, and `.planning/REQUIREMENTS.md` for the scoped requirement list with REQ-IDs once defined. Seven feature groups: remote MCP on Cloud Run, pull-and-push mobile delivery, four tiers of technical analysis, the weekly digest plus screener, the reflection/lessons agent, concentration-cap removal, and SEED-002/SEED-003.

All blueprint milestones **M0–M3** shipped in v1.0 (2026-09-12) — every item below moved to Validated:

- ~~TimescaleDB provisioned~~ → superseded: **plain PostgreSQL** applied instead (Phase 3) — see Key Decisions
- OHLCV ETL with 5-year backfill → Validated, Phase 3
- IDX announcements scraper with content-hash dedup → Validated, Phase 3
- `ticker_flags` ETL → Validated, Phase 3
- Indicator calculator with golden-file tests, `adtv20_idr` → Validated, Phase 4
- Corporate action replay test → Validated, Phase 4 (IND-05 gate, CI-enforced on every push)
- `idx-data` MCP server → Validated, Phase 8
- Position frontmatter schema validation in CI → Validated, Phase 1
- Trigger engine (all rules) → Validated, Phase 5
- Risk limit checker → Validated, Phase 5
- `reports/daily/` written with the LLM tier off → Validated, Phase 6 (the true zero-token MVP)

A handful of items remain genuinely open — not new requirements, but v1.0 loose ends carried into the next milestone as known, accepted limitations (see Known Limitations below and `.planning/v1.0-MILESTONE-AUDIT.md`):

- [ ] Formal goal-backward VERIFICATION.md for Phases 4 and 5 (process gap only — strong secondary evidence both phases work as built)
- [ ] DELIV-02 (quiet-day push) observed live — needs a real quiet trading day, not more engineering
- [ ] DELIV-03 (action-day deep-link) visually confirmed by a human
- [ ] `scripts/build_ledger.py`'s manual ledger write brought inside `journal_lock` (low-severity, one-shot bootstrap script, not automated)

**M4–M6** (debate tier, feedback loop, screener) remain deferred to a future milestone and will be re-scoped with real usage data.

### Out of Scope

- **M4 — Decision tier + debate (D1/D2/D3, R1/R2)** — still deferred at v2.0; establish the trigger and data quality bar first
- **M5 — Statistical calibration reporting (Brier score, calibration slope)** — deferred again at v2.0, for a measured reason rather than a sequencing preference: the ledger holds 3 predictions, 0 graded, first maturing 2026-12-19, against a self-declared 50-graded bar. The *narrative* half of M5 (the reflection agent writing `policy/lessons.md`) is **in scope for v2.0**. See the Calibration note under Current Milestone.
- ~~**M6 — Weekly screener**~~ → **in scope for v2.0**. The §12.1 gate (idea quality measurable before idea generation scales) was found circular — calibration data requires prediction volume, which the screener generates. Ships with the `nothing_qualified` circuit breaker as the binding safeguard instead. See the Screener gate note under Current Milestone.
- **Paid market data vendor** — free tiers only for now. Rationale corrected by research: not because a vendor is the only source of flow/turnover data (IDX's own endpoints provide it free), but because a vendor is the only way to get it *reliably and without Cloudflare exposure*. Sectors v1 sunset 2026-05-11; v2 is paid-Insider-only. ETL interface stays abstract so a vendor drops in without rework.
- ~~**M1 reflection agent and calibration analysis**~~ → the reflection agent is **in scope for v2.0**. The split has now resolved into three pieces, not two: *mechanical grading* shipped in v1.0 (Phases 4/6/12); the *reflection agent* reading thesis changes, overrides and R3 artifacts into `policy/lessons.md` is v2.0 work; only *statistical calibration* stays deferred, blocked on ledger maturity rather than on engineering.
- **Intraday monitoring** — EOD only
- **Options, bonds, derivatives** — equities only
- **Multi-user access or auth beyond single-user API keys** — single operator
- **Automated order placement** — this is never an execution system
- **Distributing, selling, or publishing reports** — §13.5, this would constitute licensed investment advice under OJK in Indonesia
- **LangGraph or a second orchestration surface** — §11.1, Claude sub-agents already provide context isolation
- **A UI** — chat plus committed markdown reports is the interface



## Context

**Portfolio state:** Fewer than 5 positions. Holdings exist but the reasoning behind them lives in the owner's head, not in writing — extracting and formalizing those theses is the central work of M0 and the point at which the project starts paying off.

**Concentration reality:** With a sub-5-position book, the blueprint's §7.3 limits (8% single position, 55% top-5 concentration) are breached on day one. Resolved by writing the IPS with target-state limits plus explicit grandfathered exceptions — see Key Decisions.

**Infrastructure:** Nothing provisioned. No GCP project, no database, no vendor account. Blueprint §11 was written without verification and research overturned eight of its rows — see `.planning/research/SUMMARY.md` Part 1. M1 begins with provisioning against the corrected stack, not §11.

**Data sources:** Free tiers only. Research (2026-08-05, executed live against production endpoints) corrected the blueprint's premise in both directions:

- *Better than assumed.* IDX's own `TradingSummary/GetStockSummary?length=-1&date=YYYYMMDD` returns the full ~963-ticker universe in one call with `Value` (IDR turnover), `Frequency`, `ForeignBuy`/`ForeignSell`, `ListedShares`, and a `Remarks` notation string — 5+ years of history, free. KSEI publishes monthly ownership as free public ZIPs. Per-ticker foreign flow and ownership are therefore available on the free tier, and `adtv20_idr` is a real measurement rather than a proxy. A3 stays deferred to M4 as a sequencing choice (idea quality before idea generation, §12.1), **not** because the data is missing.
- *Worse than assumed.* `www.idx.co.id` sits behind Cloudflare bot management. `requests`, `httpx`, and `curl` receive 403 on every path including the site root. Access requires TLS-fingerprint impersonation (`curl_cffi` with `impersonate="chrome"`, a warm-up GET on a real page to acquire `__cf_bm`, and a matching `Referer`), and ~15 rapid requests escalates to a JS challenge. Egress IP quality materially affects reliability; datacenter IPs score worse than residential. **This is the single highest-risk item in M1** and gets a spike before anything is built on it.
- yfinance's HMETD failure is confirmed, not suspected: BBRI.JK across its September 2021 rights issue records zero corporate actions, with `Close/AdjClose` flat at 1.4057 through the ex-date. Splits adjust correctly. yfinance has no turnover column at all. It is a backfill accelerator and nightly cross-check, never an authority.

**Language:** Python 3.13 despite a Java/Spring default, because the financial data ecosystem (pandas, XBRL parsing, indicator libraries) is Python in practice. Every dependency in the corrected stack has full wheel coverage on 3.13.

**Behavioral premise:** The system's job is to stay silent. Target is >80% of trading days producing zero action items and <40% annual turnover. A well-formatted daily brief that increases trade frequency is the primary failure mode, not a success.

## Constraints

- **Regulatory**: Output must never be shared, sold, or published — distribution makes this licensed investment advice supervised by OJK in Indonesia
- **Architectural**: Four planes (data, compute, judgment, state) with no boundary crossing — LLMs never compute numbers that code could compute
- **Architectural**: Analysts (A-tier) may not emit ratings; researchers (R-tier) may not introduce facts not cited from an A-tier artifact
- **Architectural**: No dual-write — every fact has exactly one authoritative home. Theses are authoritative in git; the engine reads them through the journal MCP, never a Postgres cache
- **Data**: Free tiers only for v1 — accepted risk on corporate action adjustment accuracy, mitigated by CI replay tests
- **Data access**: IDX endpoints are Cloudflare-gated and rate-limited; all ETL must pace requests, detect challenge pages by content-type before parsing, and degrade to `STALE_DATA` rather than crash
- **Cost**: Infra under $50/month; monthly token budget declared in `IPS.md` and checked before expensive pipelines
- **Availability**: If the journal MCP is unreachable, LLM pipelines abort rather than produce analysis they cannot persist
- **Tech stack**: Python 3.13, FastMCP, plain PostgreSQL, git-backed state. TimescaleDB is *not* used — Tiger Cloud has no permanent free tier ($30/mo = 60% of budget) and the workload does not need hypertables. `create_hypertable()` calls stay behind an extension check so the upgrade remains one SQL statement away.
  - **Sizing corrected 2026-09-12.** The "~1.1M rows / ~135 MB" figure asserted here and in `CLAUDE.md` was always a *projection* for the full ~963-ticker universe and was never realised: `universe/tracked.yml` tracks 7 tickers, and the live database measures **26 MB** (`indicators` 6,850 rows / 6.2 MB; `ohlcv` 7,220 rows / 1.9 MB). The plain-Postgres decision is unaffected — it is more correct than it looked, not less. But the number matters for v2.0: at 5% of Neon Free's 0.5 GB ceiling the cloud migration is not storage-constrained, while the screener's universe-wide computation extrapolates to roughly 1.5–2 GB and is the only thing that breaks the free tier. Neon Launch covers it for about $1/month, so materialise-versus-transient is a design choice rather than a budget problem.
- **Repo visibility**: The repository must remain private. Its state is a corpus of rated, conviction-scored recommendations, and a public repo constitutes publication — which POJK 6/2026 reportedly treats as licensed activity.



## Key Decisions


| Decision                                                                                                     | Rationale                                                                                                                                                                                                                                                                                                                                                                                                                            | Outcome                         |
| ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------- |
| Scope this milestone to M0–M3, defer M4–M6                                                                   | M3 is a natural stopping point where the system is genuinely useful — a triggered ticker produces a committed delta report. Planning the screener before knowing whether trigger thresholds are right would be building ahead.                                                                                                                                                                                                       | ✓ Validated — v1.0 shipped exactly this scope, nothing more |
| Free-tier data: IDX official endpoints primary, yfinance as accelerator/cross-check                          | Cost discipline. Research corrected the tradeoff: foreign flow and turnover *are* available free from IDX itself, so the accepted risk is Cloudflare access fragility, not data absence. yfinance is demoted to bulk backfill and nightly reconciliation because its HMETD handling is confirmed broken. CA replay test is mandatory.                                                                                                | ✓ Validated — Phase 2/3, zero paid vendor, IND-05 CA replay gate green on every push |
| Plain PostgreSQL, not TimescaleDB                                                                            | Tiger Cloud has no permanent free tier; $30/mo consumes 60% of the infra budget for a 135 MB dataset that Postgres scans in tens of milliseconds. Hypertable calls stay behind an extension check, so the decision reverses in one statement if volume ever justifies it.                                                                                                                                                            | ✓ Validated — Phase 3/4, 1.1M+ rows, no partitioning needed |
| Journal writes via GitHub GraphQL `createCommitOnBranch` with `expectedHeadOid`, not a local clone plus lock | Scale-to-zero compute has no durable per-instance disk, and GCS FUSE has no file locking — "last write wins, all previous writes are lost," verbatim the failure §13.4 forbids. A mutex serializes writers but does not stop a serialized writer clobbering a change it read stale. CAS on the ref is the actual fix. Note: no production prior art exists for a multi-writer remote git-backed MCP — this is invented, not adopted. | ✗ Superseded — Phase 2's Spike 1 result made a local machine the host, so Phase 8 built CAS via a real local clone + advisory `flock` + `write_with_cas` instead of remote GraphQL commits. Proven against a real two-writer race; Phase 12 closed the one write path (ledger grading) that had bypassed it. |
| `commit_decision()` replaces the "same session" `record_prediction` coupling                                 | MCP spec `2026-07-28` removed protocol-level sessions, so §6.2's rule is unobservable by the server. One transactional tool writing prediction row and commit atomically enforces the same guarantee through the type system instead of session bookkeeping.                                                                                                                                                                         | ✓ Validated — Phase 8, byte-identity proven after an injected mid-write failure |
| Mechanical prediction grading pulled forward into M1–M2                                                      | Grading is deterministic — `raw_return`, `bench_return`, `alpha`, `hit` are SQL against a price table M1 builds anyway, roughly a day of work. Deferring it means months of confident output with no mechanism that can say "that was wrong," while trust rises monotonically because trust decays only on visible failure. Tetlock: recalled confidence runs +31% above what was actually stated.                                   | ✓ Validated — grader in Phase 4, wiring in Phase 6, the LEDGER-04 defect fixed for real in Phase 12 |
| Repo-visibility CI check is the first M0 task                                                                | POJK 6/2026 reportedly requires an advisor licence for capital-market recommendations, with fines to Rp 15bn. This repo's state *is* rated recommendations; public means published. Two lines of CI, largest downside avoided per minute anywhere in the project.                                                                                                                                                                    | ✓ Validated — Phase 1, GOV-01 workflow green from the first commit |
| Vercel rejected as a host                                                                                    | Hobby cron is once-daily at ±59min precision (the 17:15 WIB job needs precision), the 300s function ceiling cannot hold a paced ~1,250-request backfill, and an ephemeral filesystem defeats the git-backed journal. Candidates are Cloud Run + Neon, or a single small VM — chosen after Spike 1, since egress IP quality drives Cloudflare reliability.                                                                            | ✓ Validated — Phase 2's Spike 1 went further: the operator's own machine passed 1250/1250 with zero challenges, so no VM was needed at all |
| IPS limits written as target-state with grandfathered exceptions                                             | A sub-5-position book breaches the blueprint's caps immediately. Verbatim limits would fire the risk checker every single run until the book diversifies, training the operator to ignore it — a safety system that becomes wallpaper. Exceptions are explicit, dated, and carry a documented path back inside; new additions are still blocked by the real caps.                                                                    | ✓ Validated — Phase 1/5, grandfathering wired into real BBCA/BBRI breaches |
| Python over Java/Spring                                                                                      | The financial data ecosystem (pandas, XBRL parsing, indicator libraries) is Python-only in practice. Rebuilding it in Java is weeks of work for zero gain.                                                                                                                                                                                                                                                                           | ✓ Validated |
| Git as the thesis store, TimescaleDB for time series                                                         | Diff history is the feature — a thesis change should be readable as a commit. Time series need hypertables and range queries, which git cannot provide.                                                                                                                                                                                                                                                                              | ✓ Validated (thesis-in-git half); superseded on the TimescaleDB half — see the plain-Postgres row above |
| Claude sub-agents over LangGraph                                                                             | Sub-agents already provide the context isolation this architecture requires. LangGraph would add a second orchestration surface with state split across both.                                                                                                                                                                                                                                                                        | ✓ Validated — Phase 9, HARD RULE 1/2 enforced as unconstructible-model invariants |
| Reflection/calibration (judgment half of M5) is the first item in the next milestone                         | §12.3 marks the feedback loop *never drop*. The deterministic half is now in M1–M2; what remains deferred is reading the ledger and writing lessons.                                                                                                                                                                                                                                                                                 | — Pending next milestone        |
| Two-directory watchlist design: `positions/` (ever-held) + `watchlist/` (never-bought), not a single unified `securities/` directory | The blueprint's original `status: HELD\|WATCHING\|EXITED` on one directory was considered and rejected in favor of the owner's preference for two smaller, separately-schemad directories. Promotion is `git mv` (never copy) to preserve history and `thesis_hash` continuity; `security_id` is carried forward and checked. A sold holding stays in `positions/` with `status: SOLD` rather than moving to a third directory — same for a rejected watchlist name staying in `watchlist/` with `status: REJECTED`. Automated watchlist research pipelines stay deferred (§12.1 idea-quality-before-idea-generation); v1 watchlist updates happen through the existing interactive chat surface (INT-01/INT-02), not a new automated cadence. | ✓ Validated — Phase 1 |
| **v2.0:** Remove all three concentration caps (single-position, sector, top-5), keep liquidity / ticker-flag / correlated-cluster checks | On a three-name book the three caps fire on the same underlying fact wearing different hats — BBCA+BBRI at 70.9% Financials *is* the single-position concentration — so removing only the per-stock cap would leave the engine breaching every run anyway. The operator wants no limit on how large a stock may be. What survives is the set of checks that measure exitability and data integrity rather than concentration preference: RISK-02 (liquidity), RISK-03 (ticker flags), RISK-05 (correlated clusters). `policy/IPS.md`'s Position Sizing section is rewritten with the reasoning on the record rather than deleted, and RISK-04's grandfathering machinery retires with the caps it existed to excuse. | — Decided 2026-09-12, v2.0 scope |
| **v2.0:** Both MCP servers and the database move to Cloud Run + Neon; ETL stays on the operator's Mac | Mobile and desktop access through Claude requires a publicly reachable OAuth MCP server, which a Mac behind a residential connection cannot be. The migration also fixes a live known limitation — nothing keeps the Mac awake between the 20:00 and 22:00 `launchd` fires. ETL is deliberately excluded: Phase 2's Cloudflare spike passed 1250/1250 from residential egress and datacenter egress is untested, so the one component empirically known to depend on IP reputation does not move. Consequence: `idx-journal`'s CAS loses its local disk and `flock`, and returns to the GitHub GraphQL `createCommitOnBranch` + `expectedHeadOid` design this project already worked out in v1.0 and shelved when Spike 1 made a local host viable — resurrected, not newly invented. | — Decided 2026-09-12, v2.0 scope |
| **v2.0:** Ship the reflection agent, defer statistical calibration on measured evidence | The original candidate list ranked calibration first on the premise that the ledger was ready to read. Measured 2026-09-12: 3 predictions, 0 graded, all 365-day horizons, first maturing 2026-12-19, against `reports/scorecard.md`'s own 50-graded bar. Shortening horizons to force maturity was considered and rejected — it pushes toward more frequent calls, and a brief that increases trade frequency is the project's stated primary failure mode. The reflection agent runs on data that exists (thesis diffs, override log, R3 artifacts); the statistical machinery keeps reporting `UNCALIBRATED` until the ledger earns a verdict. | — Decided 2026-09-12, v2.0 scope |
| **v2.0:** Build the weekly screener despite SEED-001's gate, which is circular as written | SEED-001 and blueprint §12.1 gate the screener on M4 plus real calibration data proving the rating process trustworthy. But calibration data requires prediction volume and prediction volume is what a screener generates — at three predictions a year the gate is unsatisfiable, not merely unmet. The `nothing_qualified` circuit breaker becomes the binding quality safeguard instead: if it never fires in twelve weeks the threshold is wrong. The sequencing bypass is named explicitly here, the same discipline Phase 10 applied to TRIG-06 rather than leaving a bypass implicit. | — Decided 2026-09-12, v2.0 scope |
| **v2.0:** The screener ranks the universe deterministically; the LLM sees only a shortlist | A shallow LLM pass over ~963 tickers weekly would dominate the IPS monthly token budget. The compute plane ranks on the new Tier-4 technical-setup engine plus liquidity and fundamental ratios at zero tokens, and at most three names reach an analyst. This also honours the standing four-planes constraint — the LLM never computes what code could — and makes the technical-analysis investment pay for itself twice, since the setup engine is simultaneously A2's evidence source and the screener's ranking primitive. | — Decided 2026-09-12, v2.0 scope |
| GOV-04 accepted as detect-and-recover, not prevent, for v1 | GitHub Free does not support branch protection on a private repo (live probe: HTTP 403 "Upgrade to GitHub Pro..."). A client-side pre-push hook (bypassable) plus a CI job that flags a force-push after it lands is the only available control at zero incremental cost. Formally accepted via override in `01-VERIFICATION.md`, 2026-08-10. Upgrade path ($4/mo GitHub Pro, exact API payload already written in `RUNBOOK.md`) stays available if a preventive guarantee becomes worth the cost — relevant given `ledger/predictions.jsonl`'s `thesis_hash_commit` values depend on immutable history. | ✓ Accepted — Phase 1 |




## Open Spikes

All three original spikes are now resolved — see `.planning/research/SUMMARY.md` Part 5 for original criteria, `02-SPIKE-1-RECORD.md` / `02-SPIKE-2-RECORD.md` for Phase 2 evidence, and `09-SPIKE3.md` for Phase 9 evidence.

None open.

**Resolved in Phase 2:**
- Egress-IP / Cloudflare durability — **PASS**. Hosting decision: the operator's own machine, no VM provisioned.
- IDX `Remarks` field decode — **FAIL**. Flag source settled as `ListingBoard == "Watchlist"` plus announcement filtering instead.

**Resolved in Phase 9:**
- MCP inside a scheduled headless session — **PASS**. A headless `claude -p` session with `--mcp-config <tier>.json --strict-mcp-config --allowedTools ... --permission-mode dontAsk` reaches both `idx-data` and `idx-journal` MCP servers with zero interactive approval prompts and zero permission denials. Confirmed twice: once in the probe (`scripts/spike3_probe.py`) and again in the real 2026-06-15 end-to-end run. No fallback surface was needed.




## Current State (v1.0, shipped 2026-09-12)

v1.0 is shipped: 13 phases, 113 plans, 227 tasks. The full blueprint M0–M3 scope is built and running unattended on the operator's own machine — ingest through adjust/indicators through triggers/risk through the daily brief/ledger through scheduling/notify/acknowledge through the two MCP servers through the LLM analysis pipeline. A real overnight `launchd` fire reached every hop end-to-end on 2026-09-10, and Phase 12 closed the last confirmed engineering defect (the ledger's grading write racing against `commit_decision()` outside the journal lock). A milestone re-audit on 2026-09-12 confirmed all three defects the original 2026-09-02 audit found are genuinely closed — TRIG-06's gate, the unscheduled ETL/compute layer, and the unlocked ledger write — independently, by re-reading current source and re-running live tests rather than trusting phase summaries.

What's carried forward as known, accepted limitations (not defects): Phases 4 and 5 never got a formal goal-backward VERIFICATION.md (process gap, strong secondary evidence both work); DELIV-02 (quiet-day push) has never been observed live because no quiet trading day occurred in any observation window yet; DELIV-03 (action-day deep-link) is exercised in code but not yet visually confirmed by a human; `scripts/build_ledger.py`'s one-shot manual bootstrap script writes the ledger outside `journal_lock`. See `.planning/v1.0-MILESTONE-AUDIT.md` for full detail.

## Current Milestone: v2.0 Cloud, Technical Depth & Idea Generation

**Goal:** Move VINN off the operator's Mac to an always-on cloud surface reachable from Claude mobile, deepen its deterministic technical analysis into a synthesis engine, turn that engine into the project's first idea-generation capability, and replace concentration limits with written lessons.

**Target features:**

- **Remote MCP on Cloud Run** — both MCP servers deployed to Cloud Run, Postgres moved to managed (Neon), OAuth connector so Claude mobile and desktop can reach them. `idx-journal`'s compare-and-swap returns to the GitHub GraphQL `createCommitOnBranch` + `expectedHeadOid` design v1.0 worked out and shelved when Spike 1 made a local machine the host. **ETL stays on the operator's Mac** — Phase 2's Cloudflare spike passed 1250/1250 only from residential egress, and datacenter egress is untested. Also closes the live known limitation that nothing keeps the Mac awake between the 20:00 and 22:00 `launchd` fires.
- **Pull and push delivery** — the daily brief and weekly output become reachable by asking in Claude mobile/desktop, plus a real push notification to the phone carrying the brief. This is what DELIV-01/02 always intended but could only do on the Mac via `alerter`.
- **Technical analysis, all four tiers** — (1) market structure (HH/HL/LH/LL, BOS, CHoCH, consolidation/breakout/breakdown/retest), a support-resistance zone engine, breakout/breakdown quality classification, and multi-timeframe daily/weekly/monthly alignment; (2) chart-pattern recognition with explicit deterministic validation criteria, confidence scoring, and confirmation/invalidation conditions; (3) volume confirmation, RSI/MACD divergence over real pivots, failed-breakout detection, and momentum-versus-structure conflicts; (4) a setup-synthesis layer, technical scenarios, entry/target/invalidation zones, and a decomposable technical evidence score. Every capability is deterministic compute-plane Python, `ENGINE_VER`-stamped and golden-tested; A2 consumes it as structured evidence and remains evidence-tier only.
- **Weekly digest and screener** — a weekly roll-up of the existing book (triggers, thesis changes, risk state), plus SEED-001's screener: the compute plane ranks the ~963-ticker universe using the new TA setup engine, liquidity and fundamental ratios at **zero tokens**, and only a shortlist of at most 3 receives an LLM pass. The `nothing_qualified` circuit breaker is instrumented — a screener that always fills its template is manufacturing candidates.
- **Reflection and lessons (the tractable half of M5)** — an R-tier reflection agent reads thesis changes, the override log and stored R3 artifacts into `policy/lessons.md`. The statistical half is deliberately not attempted this milestone; see the Calibration note below.
- **Concentration caps removed** — RISK-01's single-position, sector and top-5 caps go, along with their grandfathering machinery. RISK-02 (liquidity), RISK-03 (ticker flags) and RISK-05 (correlated clusters) stay, because they measure exitability and data integrity rather than concentration preference. `policy/IPS.md`'s Position Sizing section is rewritten with the reasoning on the record, not silently deleted.
- **SEED-002 and SEED-003** — a general manual-disclosure entry path (CBDK's pre-sales invalidator its first consumer, since marketing sales is not an XBRL fact), and quarterly ratio de-cumulation so that "N consecutive quarters" invalidators read against discrete quarters rather than IDX's cumulative year-to-date figures.

**Explicitly out of scope for v2.0:** M4 debate/decision tier; statistical Brier-score and calibration-slope reporting; the Phase 4/5 `VERIFICATION.md` backfill. DELIV-02/03's open live observation is largely absorbed by the delivery rebuild rather than pursued separately.

**Calibration note (decided 2026-09-12):** the original next-milestone candidate list put "reflection and calibration" first, on the premise that mechanical grading was proven live and the ledger was ready to read. It is not. `ledger/predictions.jsonl` holds **3 predictions, 0 graded**, all at 365-day horizons — BBCA matures 2026-12-19, CBDK 2027-03-02, BBRI 2027-06-10 — and `reports/scorecard.md` sets the project's own calibration-review bar at **50 graded predictions**. A Brier score or calibration slope built now would compute on an empty set for one to two years. Shortening horizons to force maturity was considered and rejected: it pushes toward more frequent calls, and a brief that increases trade frequency is this project's stated primary failure mode. So the reflection agent ships against data that exists (thesis changes, overrides, R3 artifacts) and the statistical machinery keeps reporting `UNCALIBRATED` honestly until the ledger earns a verdict.

**Screener gate note (decided 2026-09-12):** SEED-001 was planted with a trigger requiring M4 (debate tier) and M5 (calibration) to exist first, so that idea generation would not scale before idea quality could be measured — blueprint §12.1. That gate is circular as written: calibration data needs prediction volume, and prediction volume is what a screener generates. At three predictions a year it is unsatisfiable, not merely unmet. The screener therefore ships in v2.0 with its `nothing_qualified` circuit breaker as the binding quality safeguard, and the sequencing bypass is named here rather than left implicit — the same discipline Phase 10 applied to TRIG-06.

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):

1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):

1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---

*Last updated: 2026-08-27 — Phase 999.1 (Fundamental Ratio Computation) complete: the gap Phase 9's sign-off surfaced is closed. NIM, CASA ratio, credit cost and net gearing are now computed by the compute plane from already-ingested XBRL components, declared as registry-driven policy data, stored with an engine-version stamp, and reachable by A4 through `get_fundamental_ratios` — BBCA's three ratio invalidators and CBDK's net-gearing invalidator are no longer permanently untestable. A blocking last-write-wins extraction defect was found and fixed first; three ratio-convention decisions were signed off by the operator before any golden snapshot existed; the live-database replay and backfill was run and approved 2026-08-27. One follow-up (quarterly cumulative-vs-discrete ratios) logged as `SEED-003` rather than fixed in-phase; CBDK's pre-sales invalidator (`SEED-002`) remains open, unchanged from Phase 9.

*Last updated: 2026-09-02 — Phase 10 (Trigger Calibration & Phase 9 Gate Resolution, gap closure) complete: TRIG-06's 68.25% quiet-day rate — recorded 2026-08-20 as blocking Phase 9 until 80% — was never cleared before Phase 9 was built and run (2026-08-25/26). The operator formally accepted the rate as-is via a dated 2026-09-02 append-only section in `05-CALIBRATION.md`, and the Phase 9 sequencing bypass is now named plainly on the record rather than left implicit. `STATE.md`'s TRIG-06 blocker line was repointed at the new section. A gap-closure plan (10-03) then corrected a stale `REQUIREMENTS.md` Coverage Summary line the phase's own edits had left inconsistent (78 of 128 → 79 of 128, recomputed live). No calibration numbers, trigger rules, or engine code changed — this phase is a governance/record fix, not a rebuild.

*Last updated: 2026-09-10 — Phase 11 (schedule-data-compute-pipeline) complete: OPS-01/DATA-06/DATA-07/IND-06 and OPS-04/DELIV-01/DELIV-04 validated with genuine live production evidence across a nine-day observation window (2026-09-02 through 2026-09-10), not just code review. A real overnight `launchd` fire reached the full ETL/compute/trigger/risk/brief/notify/acknowledge chain end to end on 2026-09-10. Five real production defects were found and fixed live purely by observing the system run — a Cloudflare fetcher regression, a `launchd`-PATH bug silently breaking every automated commit, a confirmed IHSG chart publish lag that forced the schedule to move twice, a five-day Docker outage (correctly caught by OPS-04's watchdog on three real unplanned failure nights), and a second PATH gap breaking desktop notifications. DELIV-02/DELIV-03 remain open (no quiet trading day occurred in the observation window; the deep-link's visible open wasn't independently watched) — tracked in `11-HUMAN-UAT.md`, verification returned `human_needed` rather than a false `passed`. Two non-blocking code-review findings recorded in `11-REVIEW.md` for future prioritization, the more serious being a cross-ticker gap-contamination bug in the day-level `adjust`/`indicators` run-log grain.

*Last updated: 2026-09-11 — Phase 12 (Ledger Write Safety & Grading Fix, gap closure) complete, 11/11 must-haves on a third verification pass: JRNL-02 (grading now shares `journal_lock` with every other `ledger/predictions.jsonl` writer), LEDGER-04/05 (mechanical grading proven live against a real matured prediction, `reports/scorecard.md` reflects it), and OPS-03 (rerun idempotency, including a FAILED-rerun run-log incoherence plan 12-04 closed after the phase's own verification reproduced it live) all move from Pending to Complete in `REQUIREMENTS.md`. Two real production defects were found and fixed mid-phase, neither anticipated by the plan: earlier manual bug reproduction had overwritten real 2026-06-15 research data with fabricated test output in git history (restored from the last known-good commit), and — discovered only because the phase's own regression sweep was re-run during verification — `scripts/daily_engine.py::main()` had no way to keep its git operations off the live repo, reproducing the same corruption a second time before a `--repo-root` CLI flag closed the hole for good. Both are documented in `12-VERIFICATION.md` rather than folded silently into the plan's own narrative.

---

## v1.0 Milestone Closed — 2026-09-12

<details>
<summary>v1.0 evolution history (Phases 1-12, 999.1) — collapsed at milestone close, full detail above and in <code>.planning/milestones/v1.0-ROADMAP.md</code> / <code>v1.0-REQUIREMENTS.md</code></summary>

The full per-phase Validated entries and dated evolution log above (2026-08-05 through 2026-09-11) are preserved as-is; this collapse only marks the milestone boundary, nothing is deleted.

</details>

*Last updated: 2026-09-12 — milestone **v2.0 "Cloud, Technical Depth & Idea Generation"** started. Seven feature groups scoped: remote MCP on Cloud Run (with Postgres to Neon and the journal's CAS returning to the shelved GraphQL `expectedHeadOid` design, ETL deliberately staying on residential egress), pull-and-push delivery to Claude mobile/desktop, all four tiers of the technical-analysis enhancement, a weekly digest plus SEED-001's screener, the reflection agent writing `policy/lessons.md`, removal of all three concentration caps, and SEED-002/SEED-003. Two of the operator's stated priorities were reframed against measured evidence rather than taken at face value: statistical calibration was deferred because the live ledger holds 3 predictions and 0 graded rows against a self-declared 50-graded bar, and the screener's own §12.1 gate was found circular and bypassed explicitly on the record. Five new Key Decisions logged.

*Last updated: 2026-09-12 — v1.0 milestone closed after a re-audit confirmed all three defects the 2026-09-02 audit found (TRIG-06 gate, unscheduled ETL/compute layer, unlocked ledger write) are genuinely closed by Phases 10-12, independently verified this session by re-reading current source and re-running live tests rather than trusting phase summaries. Added missing Validated entries for Phases 3, 4, 5, 6, and 10 (never logged via `/gsd-transition` at the time). All M0-M3 Active requirements moved to Validated or explicitly named as accepted limitations (Phase 4/5 verification gap, DELIV-02/03, `build_ledger.py`'s unlocked write). Key Decisions outcomes reconciled against what was actually built — one decision (remote GraphQL journal writes) marked Superseded by the CAS-over-local-clone design Phase 8 actually shipped. See `.planning/v1.0-MILESTONE-AUDIT.md` and `.planning/MILESTONES.md` for full milestone evidence.

*Last updated: 2026-09-30 — Phase 15 (Mac Split-Brain Fix) complete: JRNL-08/JRNL-09 validated. The Mac's own commit paths now share the CAS discipline `idx-journal` uses, closing the split-brain gap before a second remote writer exists. Verification returned `human_needed` (Postgres-dependent tests need a live DSN); five code-review warnings were fixed in-phase.*

*Last updated: 2026-10-02 — Phase 16 (idx-journal to Cloud Run — GraphQLBackend Cutover) complete: JRNL-11/JRNL-12 validated. idx-journal now serves remote writes from Cloud Run via GraphQLBackend with idempotency tokens; the cutover was proven live on the production repo and the rollback was drilled. Code review (0 critical, 5 warnings) left as follow-up.*

*Last updated: 2026-10-02 — Phase 17 (Concentration Cap Removal) complete: RISK-07..RISK-12 validated. The single-position, sector and top-5 caps and the grandfathering are retired (risk engine now runs liquidity, ticker_flag and correlated_cluster; ruleset 2.0.0), IPS.md records the removal, the 68.25% quiet-day figure is annotated pre-removal, and retired code/tests are archived under docs/archive/phase-17-retired-caps/. Code review: 0 critical, 1 warning (get_risk_report not scoped to live check ids), left as follow-up. Cloud Run idx-data/idx-journal need redeploy to pick up the change (operator follow-up in STATE.md).*

*Last updated: 2026-10-06 — Phase 20 (TA Foundation) complete: TA-01/TA-06/TA-23/TA-24 validated. Confirmed-date pivots (engine/ta), closed-only weekly/monthly series, TA_ENGINE_VER two-snapshot gate and a walk-forward harness with leaky-mutant proofs are in; ta_pivots applied live on Neon. A1 closed-period rule approved by operator. Code review: 0 critical, 2 warnings (WR-01 explicit --as-of past latest ohlcv; WR-02 leading-period drop uses first weekday) left as follow-up.*

*Last updated: 2026-10-12 — Phase 24 (TA Tier 4 Setup Synthesis) complete: TA-19..TA-22 validated at TA_ENGINE_VER 1.6.0. Gap closure fixed review WR-01..WR-03; operator approved D-24-18 and re-stamped live ta_pivots. Code review: 0 critical, 0 warning, 2 info left as follow-up.*

*Last updated: 2026-10-12 — Phase 25 (A2 Integration with TA Evidence) complete: PIPE-19..PIPE-22 validated. Gap closure fixed review WR-01..WR-03; operator approved D-25-05/07/08/11. Code review: 0 critical, 0 warning after gap closure (IN-02/04/05 left as follow-up).*
