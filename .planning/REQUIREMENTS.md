# Requirements: IDX Research System

**Defined:** 2026-08-05
**Core Value:** Never lose a thesis or the reasoning behind it — every position has a written, falsifiable rationale in git, and every rated call is logged so decision quality becomes measurable rather than remembered.

**Milestone scope:** Blueprint milestones M0–M3, as corrected by domain research (`.planning/research/SUMMARY.md`). M4 (debate + decision tier) and the judgment half of M5 (reflection, calibration analysis) are deferred.

---

## v1 Requirements

### Governance

Regulatory and repository-integrity guarantees. These come first because they are the cheapest catastrophic-downside avoidance in the project.

- [x] **GOV-01**: CI fails the build if the repository is not private
- [x] **GOV-02**: CI rejects commits containing binaries over 1 MB or `.pdf`/`.png`/`.csv`/`.parquet` files under version control
- [x] **GOV-03**: CI runs secret scanning on every push and blocks on detection
- [x] **GOV-04**: `main` is protected against force-push and history rewriting
- [x] **GOV-05**: Every report and position file carries the model version that produced it

### Policy

The written rules the system enforces. All are human-authored files; the engine reads them.

- [x] **POL-01**: `policy/IPS.md` declares position sizing, sector caps, the liquidity rule, exclusions, a turnover ceiling with a pre-committed response, a minimum holding period, and a monthly token budget
- [x] **POL-02**: `policy/IPS.md` records current concentration breaches as dated, grandfathered exceptions with a documented path back inside the limit
- [x] **POL-03**: `policy/conviction-scale.md` maps conviction 1–5 to explicit probabilities, so Brier scores are computable
- [x] **POL-04**: `policy/lessons.md` exists as an empty file from day one, so the injection point is present before there are lessons
- [x] **POL-05**: Rubric files exist for the pipelines in scope (delta, earnings)

### State

The authoritative thesis record. This is the milestone that delivers most of the practical value.

- [x] **STATE-01**: Repository is structured per blueprint §4
- [x] **STATE-02**: Every current holding has a thesis file with frontmatter matching the §5.2 schema
- [x] **STATE-03**: Every thesis states falsifiable, observable invalidators
- [x] **STATE-04**: CI validates every position file's frontmatter against a Pydantic schema on every commit
- [x] **STATE-05**: Frontmatter edits produce minimal diffs — a one-field change does not reflow the file
- [x] **STATE-06**: Position files record `analyst_coverage` as NONE / THIN / BROAD
- [x] **STATE-07**: Every position carries an event log that appends rather than overwrites
- [x] **STATE-08**: A stable internal security identifier exists, distinct from the display ticker
- [x] **STATE-09**: A parallel `watchlist/` directory holds research-grade thesis files for companies under consideration that have never been bought (`status: WATCHLIST | REJECTED`), validated against its own Pydantic schema, structurally scaffolded in Phase 1 with zero entries required
- [x] **STATE-10**: Promoting a watchlist company to a holding is a `git mv` from `watchlist/` to `positions/` in a single commit — never a copy — and the `security_id` is verified unchanged across the promotion
- [x] **STATE-11**: A sold holding remains in `positions/` with `status: SOLD` and gains `exit_date`, `exit_reason`, `final_return_pct`, `thesis_outcome`, and `lessons_learned` — it is never deleted or moved to a third location

### Prediction Ledger

Unbackfillable if skipped. Capture starts before any automation exists.

- [x] **LEDGER-01**: Every existing position has a prediction row, honestly backdated
- [x] **LEDGER-02**: A prediction row records ticker, date, rating, conviction, horizon, reference price, and the thesis hash at decision time
- [ ] **LEDGER-03**: Mechanical grading computes raw return, benchmark return, alpha versus IHSG, and hit for any matured prediction
- [x] **LEDGER-04**: Grading runs automatically in the daily engine when a prediction matures
- [x] **LEDGER-05**: `reports/scorecard.md` regenerates daily with raw counts and no interpretation
- [ ] **LEDGER-06**: Reports carry an UNCALIBRATED banner until the graded-prediction count passes a declared threshold
- [ ] **LEDGER-07**: CI warns when a HELD position has no open prediction

### Data Access

Reaching IDX at all is the highest-risk engineering problem in this milestone.

- [x] **ACCESS-01**: IDX requests use TLS-fingerprint impersonation with a warmed session and matching referer
- [x] **ACCESS-02**: Requests are paced with jitter and retried with bounded exponential backoff
- [x] **ACCESS-03**: Responses are checked for challenge pages by content type before parsing, so an access failure never surfaces as a parse error
- [x] **ACCESS-04**: Exhausted retries degrade to a STALE_DATA condition rather than crashing the run
- [x] **ACCESS-05**: A headless-browser fallback interface is wired but unimplemented, so the escape hatch requires no refactor
- [x] **ACCESS-06**: A manual-entry path exists for the disclosure feed, so a blocked scraper degrades rather than halting the pipeline

### Market Data

- [ ] **DATA-01**: Daily OHLCV is stored for the watchlist with five years of history
- [ ] **DATA-02**: Reported IDR turnover and trade frequency are ingested from IDX, not derived from close times volume
- [ ] **DATA-03**: Per-ticker foreign buy and sell values are ingested daily
- [ ] **DATA-04**: Monthly ownership data is ingested from KSEI
- [x] **DATA-05**: Corporate actions are ingested with ratios parsed into structured integer pairs
- [x] **DATA-06**: Adjustment factors are computed and stored by this system, never copied from a source
- [x] **DATA-07**: Adjusted series are correct across rights issues, splits, reverse splits, and bonus shares
- [ ] **DATA-08**: IHSG is ingested as a first-class series and serves as the trading-day oracle
- [ ] **DATA-09**: Ticker flags — unusual market activity, suspension, special notation, full call auction — are stored daily with full history
- [ ] **DATA-10**: Special notation is stored as a set of codes, not a single value or raw string
- [ ] **DATA-11**: The auto-rejection regime in force on a given date is recorded, and bars that closed at a price limit are flagged
- [ ] **DATA-12**: Financial statements are extracted from official filings and normalized
- [ ] **DATA-13**: Financial figures are magnitude-normalized at ingest
- [ ] **DATA-14**: Announcements are ingested with content-hash deduplication
- [ ] **DATA-15**: Macro series are ingested
- [x] **DATA-16**: Every stored fact carries its source and as-of date
- [x] **DATA-17**: Ingestion is resumable and idempotent — a rerun overwrites rather than duplicates
- [ ] **DATA-18**: A nightly reconciliation compares the primary price source against an independent one and reports divergence

### Indicators

- [x] **IND-01**: Trend, momentum, volatility, volume, and structure indicators are computed daily per ticker
- [x] **IND-02**: Twenty-day average daily traded value is computed as a median and marked with its provenance
- [x] **IND-03**: Indicator output is versioned, and a formula change without a version bump fails CI
- [x] **IND-04**: Golden-file tests cover every indicator
- [x] **IND-05**: A corporate-action replay test runs on every engine change and asserts that adjusted turnover equals raw turnover across at least three real historical rights issues
- [x] **IND-06**: Rolling windows count trading days from the calendar oracle, never weekdays
- [ ] **IND-07**: Lot and tick-size utilities exist with golden tests

### Triggers

- [x] **TRIG-01**: All sixteen blueprint trigger rules are implemented, each carrying its evidence payload
- [x] **TRIG-02**: An auto-rejection trigger fires when a stock closes at a price limit, distinct from a large-move trigger
- [x] **TRIG-03**: Always-escalating triggers appear in the daily brief even when the LLM tier fails
- [x] **TRIG-04**: Move and volume triggers apply absolute floors alongside their ratio thresholds, so thin names do not produce hair-trigger firing
- [x] **TRIG-05**: The trigger engine reads position files directly from git without depending on the journal service, filtered to `positions/` entries with `status: HOLDING` — `watchlist/` is never read by the trigger engine in v1
- [x] **TRIG-06**: Trigger thresholds are calibrated against replayed history until the quiet-day rate exceeds eighty percent, before any LLM tier is wired
- [ ] **TRIG-07**: A trigger can be muted for a named ticker with an expiry, never permanently

### Risk

- [x] **RISK-01**: Single-position weight, sector weight, and top-five concentration are checked against IPS limits, scoped to `positions/` entries with `status: HOLDING` — a `SOLD` entry is excluded
- [x] **RISK-02**: Liquidity is gated on average daily traded value, and the gate fails closed when the value is derived rather than reported
- [x] **RISK-03**: Any ticker flag blocks entry and forces review
- [x] **RISK-04**: Grandfathered exceptions suppress the recurring warning for existing positions while still blocking increases
- [x] **RISK-05**: Correlated-cluster exposure is warned on
- [x] **RISK-06**: Risk checks fail with a verdict rather than producing an opinion

### Daily Brief

The deterministic minimum viable product. This works with no MCP server and no LLM.

- [ ] **BRIEF-01**: A brief is written and committed for every trading day
- [ ] **BRIEF-02**: The quiet-day format is the primary format, and a quiet day costs nothing in tokens
- [x] **BRIEF-03**: The brief renders market context — index level, currency, market-wide foreign net
- [ ] **BRIEF-04**: Triggered tickers are separated into those needing a decision and those needing none
- [x] **BRIEF-05**: Risk breaches render with their contributing positions
- [x] **BRIEF-06**: Upcoming corporate-action dates render as a standing section
- [x] **BRIEF-07**: Matured predictions surface for grading
- [x] **BRIEF-08**: Data gaps render in three tiers — structural, degraded, and blocking — so a permanent gap never reads as an alarm
- [ ] **BRIEF-09**: A rating change is refused when a blocking gap touches the triggering evidence

### Scheduling and Operations

- [x] **OPS-01**: The deterministic pipeline runs automatically after close on every trading day
- [x] **OPS-02**: Every run is logged with status, timing, tickers, and token usage
- [x] **OPS-03**: Pipelines are keyed so that a rerun for the same date produces the same result
- [x] **OPS-04**: An external dead-man's switch alerts on the absence of a successful run, not the presence of a failure
- [x] **OPS-05**: A partial run is surfaced as loudly as a failed run
- [x] **OPS-06**: Alert volume is bounded to roughly one per week in normal operation
- [x] **OPS-07**: A committed status file gives a human-readable heartbeat
- [x] **OPS-08**: Secrets are held outside the repository

### Delivery

- [x] **DELIV-01**: One consolidated push per day, never one per trigger
- [ ] **DELIV-02**: The quiet-day push is self-contained and requires no tap to read
- [ ] **DELIV-03**: The action-day push is short and deep-links to the full report
- [x] **DELIV-04**: An action day requires an acknowledgement, making the read-rate measurable

### Journal Service

- [ ] **JRNL-01**: Reads expose position state, policy, and prior analysis artifacts
- [x] **JRNL-02**: Writes use compare-and-swap against the expected commit, so a concurrent write fails loudly instead of clobbering
- [ ] **JRNL-03**: Field-level patches carry the expected prior blob, so a stale read cannot silently overwrite
- [ ] **JRNL-04**: A single transactional call writes a rating change and its prediction row atomically, or neither
- [ ] **JRNL-05**: A position update that touches rating or conviction outside that transaction is rejected
- [ ] **JRNL-06**: Commit messages are structured and readable as a narrative of thesis change
- [ ] **JRNL-07**: An unreachable journal aborts the pipeline rather than producing unpersistable analysis

### Data Service

- [ ] **DSVC-01**: Read-only tools expose quotes, price history, indicators, financials, announcements, corporate actions, flow, ownership, flags, macro, peers, triggers, and the risk report
- [x] **DSVC-02**: Every response carries its as-of date and source
- [x] **DSVC-03**: Tools are named and typed per concern — no general query interface is exposed
- [ ] **DSVC-04**: The service is stateless and survives cold starts
- [ ] **DSVC-05**: Access is authenticated

### Analysis Pipeline

- [x] **PIPE-01**: A non-empty trigger set dispatches analysis; an empty one does not
- [x] **PIPE-02**: Trigger class routes to analyst by a testable rule file, not prose
- [x] **PIPE-03**: At most two analysts run per ticker; more trigger classes escalate instead
- [x] **PIPE-04**: Analysts run in isolated contexts and cannot read each other's output
- [x] **PIPE-05**: An analyst cannot emit a rating, recommendation, or valuation judgment — enforced by schema and by a vocabulary check, since a schema cannot forbid a phrase inside free text
- [x] **PIPE-06**: Every analyst figure carries an as-of date
- [x] **PIPE-07**: An empty data-gaps section is a schema violation
- [x] **PIPE-08**: Synthesis cites every claim to an analyst artifact
- [x] **PIPE-09**: Numeric citations are resolved and compared against the source value, not merely checked for existence
- [x] **PIPE-10**: Synthesis output includes a mandatory disconfirming-evidence section
- [x] **PIPE-11**: Synthesis compares evidence against the stored thesis and emits a thesis status
- [x] **PIPE-12**: A thesis status change with no decision tier available routes to a pending-decision state for human resolution
- [x] **PIPE-13**: An intact thesis appends an event and changes no rating
- [x] **PIPE-14**: No action is recommended on a position reviewed within five trading days unless an always-escalating trigger fired
- [x] **PIPE-15**: Token spend is checked before a run and aborts on breach, per run and per month
- [x] **PIPE-16**: A sustained high escalation rate files a miscalibration report instead of escalating
- [x] **PIPE-17**: The orchestrator cannot write files directly — all persistence goes through the journal
- [x] **PIPE-18**: Analysis artifacts are written to date-stamped paths so a rerun overwrites

### Override

- [ ] **OVR-01**: A human can override an assessment, a materiality judgment, or a risk block
- [ ] **OVR-02**: Every override requires a free-text reason — never a menu selection
- [ ] **OVR-03**: Overrides are logged as labelled data for later threshold retuning

### Interactive

- [ ] **INT-01**: An interactive surface answers ad-hoc questions grounded in stored thesis, live data, and policy limits
- [ ] **INT-02**: A decision reached interactively can be persisted to the event log and prediction ledger

---

## v2 Requirements

Deferred. Tracked but not in this roadmap.

### Debate Tier

- **DEBATE-01**: Bull and bear researchers run in isolated contexts with no sight of each other in round one
- **DEBATE-02**: A second round permits rebuttal, and rounds are capped at two
- **DEBATE-03**: Researchers may not introduce facts absent from analyst artifacts
- **DEBATE-04**: The bear researcher runs on a different model family, the one evidence-backed mitigation for correlated agent error
- **DEBATE-05**: Debate divergence is tracked, and convergence above a threshold signals leaking isolation

### Decision Tier

- **DEC-01**: A position strategist derives levels and tranches from policy
- **DEC-02**: A risk officer holds veto power and cannot override a code-level block
- **DEC-03**: A portfolio manager issues the final rating with lessons and calibration in context
- **DEC-04**: A rejection is logged with its reason

### Reflection

- **REFL-01**: A reflection agent reads the graded ledger and writes lessons
- **REFL-02**: Lessons and the calibration table are injected into the decision prompt
- **REFL-03**: A monthly calibration report shows hit rate and alpha by conviction level
- **REFL-04**: Calibration slope and Brier score are computed and tracked

### Screener

- **SCRN-01**: Candidates are generated in code by hard filters and a composite rank
- **SCRN-02**: A shallow analyst pass scores candidates
- **SCRN-03**: A shortlist escalates to full coverage
- **SCRN-04**: Returning zero ideas is a first-class outcome
- **SCRN-05**: A rubric auditor checks prompt compliance quarterly

### Other

- **OTHER-01**: Earnings pipeline on new filings
- **OTHER-02**: Full coverage pipeline for new coverage and broken theses
- **OTHER-03**: Weekly risk sweep across the whole book
- **OTHER-04**: Sector-specific rubrics
- **OTHER-05**: Scenario tree with probability-weighted fair values

---

## Out of Scope

| Feature | Reason |
|---|---|
| Order placement | Never an execution system — the defining boundary |
| Distribution, sale, or publication of reports | Constitutes licensed investment advice under Indonesian regulation |
| Public repository | The repository state is rated recommendations; public means published |
| Multi-user access | Single operator; no auth beyond personal keys |
| Intraday monitoring | End-of-day only, and by design — attention-induced trading is the primary behavioural risk |
| Real-time or streaming quotes | Same reason |
| Top-movers or trending surface | Identified in the literature as the design element that steers attention toward extreme-return stocks |
| Per-trigger push notification | Alert fatigue destroys the read rate the system depends on |
| Profit-and-loss-forward dashboard | Thesis status is the organizing frame; P&L invites trading the number |
| Composite buy/sell score | A score is an action prompt, and invites trading the score rather than the thesis |
| Consensus or agreement meter across agents | Would render correlated agent error as confidence — the exact inversion of what agreement means here |
| Gamification of any kind | Measurably increases trading volume |
| Portfolio optimizer or auto-rebalancer | Generates turnover by construction; failing risk checks replace it |
| Backtesting the LLM tier | Not credible evidence by construction — training-data contamination on the very windows being predicted |
| Options, bonds, derivatives | Equities only |
| Paid market data vendor | Free tier suffices for v1; interface stays abstract so a vendor drops in later |
| TimescaleDB | No permanent free tier, and the dataset does not need hypertables |
| A user interface | Chat plus committed markdown is the interface |
| Second orchestration framework | Sub-agents already provide the required context isolation |

---

## Traceability

Mapped during roadmap creation (2026-08-05). See `.planning/ROADMAP.md` for phase goals, success criteria, and dependencies.

- **Phase 1 — Governance, Policy & Thesis Foundation** — 23 requirements
- **Phase 2 — IDX Access & Host Foundation** — 7 requirements
- **Phase 3 — Market Data Ingestion** — 16 requirements
- **Phase 4 — Adjusted Series, Indicators & Grading Primitives** — 7 requirements (3 reassigned to Phase 11 by gap closure, 2026-09-02)
- **Phase 5 — Trigger & Risk Engine** — 12 requirements (1 reassigned to Phase 10 by gap closure, 2026-09-02)
- **Phase 6 — Daily Brief & Ledger Automation** — 14 requirements (2 reassigned to Phase 12 by gap closure, 2026-09-02)
- **Phase 7 — Scheduling, Delivery & Operations** — 4 requirements (7 reassigned to Phases 11/12 by gap closure, 2026-09-02)
- **Phase 8 — MCP Services (idx-data, idx-journal)** — 13 requirements (1 reassigned to Phase 12 by gap closure, 2026-09-02)
- **Phase 9 — Analysis Pipeline** — 18 requirements
- **Phase 10 — Trigger Calibration & Phase 9 Gate Resolution (GAP CLOSURE)** — 1 requirement
- **Phase 11 — Schedule the Data & Compute Pipeline (GAP CLOSURE)** — 9 requirements
- **Phase 12 — Ledger Write Safety & Grading Fix (GAP CLOSURE)** — 4 requirements

| Requirement | Phase | Status |
|---|---|---|
| GOV-01 | Phase 1 | Complete |
| GOV-02 | Phase 1 | Complete |
| GOV-03 | Phase 1 | Complete |
| GOV-04 | Phase 1 | Complete |
| GOV-05 | Phase 1 | Complete |
| POL-01 | Phase 1 | Complete |
| POL-02 | Phase 1 | Complete |
| POL-03 | Phase 1 | Complete |
| POL-04 | Phase 1 | Complete |
| POL-05 | Phase 1 | Complete |
| STATE-01 | Phase 1 | Complete |
| STATE-02 | Phase 1 | Complete |
| STATE-03 | Phase 1 | Complete |
| STATE-04 | Phase 1 | Complete |
| STATE-05 | Phase 1 | Complete |
| STATE-06 | Phase 1 | Complete |
| STATE-07 | Phase 1 | Complete |
| STATE-08 | Phase 1 | Complete |
| STATE-09 | Phase 1 | Complete |
| STATE-10 | Phase 1 | Complete |
| STATE-11 | Phase 1 | Complete |
| LEDGER-01 | Phase 1 | Complete |
| LEDGER-02 | Phase 1 | Complete |
| LEDGER-03 | Phase 4 | Pending |
| LEDGER-04 | Phase 12 | Complete |
| LEDGER-05 | Phase 12 | Complete |
| LEDGER-06 | Phase 6 | Pending |
| LEDGER-07 | Phase 6 | Pending |
| ACCESS-01 | Phase 2 | Complete |
| ACCESS-02 | Phase 2 | Complete |
| ACCESS-03 | Phase 2 | Complete |
| ACCESS-04 | Phase 2 | Complete |
| ACCESS-05 | Phase 2 | Complete |
| ACCESS-06 | Phase 2 | Complete |
| DATA-01 | Phase 3 | Pending |
| DATA-02 | Phase 3 | Pending |
| DATA-03 | Phase 3 | Pending |
| DATA-04 | Phase 3 | Pending |
| DATA-05 | Phase 3 | Complete |
| DATA-06 | Phase 11 | Complete |
| DATA-07 | Phase 11 | Complete |
| DATA-08 | Phase 3 | Pending |
| DATA-09 | Phase 3 | Pending |
| DATA-10 | Phase 3 | Pending |
| DATA-11 | Phase 3 | Pending |
| DATA-12 | Phase 3 | Pending |
| DATA-13 | Phase 3 | Pending |
| DATA-14 | Phase 3 | Pending |
| DATA-15 | Phase 3 | Pending |
| DATA-16 | Phase 3 | Complete |
| DATA-17 | Phase 3 | Complete |
| DATA-18 | Phase 3 | Pending |
| IND-01 | Phase 4 | Complete |
| IND-02 | Phase 4 | Complete |
| IND-03 | Phase 4 | Complete |
| IND-04 | Phase 4 | Complete |
| IND-05 | Phase 4 | Complete |
| IND-06 | Phase 11 | Complete |
| IND-07 | Phase 4 | Pending |
| TRIG-01 | Phase 5 | Complete |
| TRIG-02 | Phase 5 | Complete |
| TRIG-03 | Phase 5 | Complete |
| TRIG-04 | Phase 5 | Complete |
| TRIG-05 | Phase 5 | Complete |
| TRIG-06 | Phase 10 | Complete |
| TRIG-07 | Phase 5 | Pending |
| RISK-01 | Phase 5 | Complete |
| RISK-02 | Phase 5 | Complete |
| RISK-03 | Phase 5 | Complete |
| RISK-04 | Phase 5 | Complete |
| RISK-05 | Phase 5 | Complete |
| RISK-06 | Phase 5 | Complete |
| BRIEF-01 | Phase 6 | Pending |
| BRIEF-02 | Phase 6 | Pending |
| BRIEF-03 | Phase 6 | Complete |
| BRIEF-04 | Phase 6 | Pending |
| BRIEF-05 | Phase 6 | Complete |
| BRIEF-06 | Phase 6 | Complete |
| BRIEF-07 | Phase 6 | Complete |
| BRIEF-08 | Phase 6 | Complete |
| BRIEF-09 | Phase 6 | Pending |
| OPS-01 | Phase 11 | Complete |
| OPS-02 | Phase 7 | Complete |
| OPS-03 | Phase 12 | Complete |
| OPS-04 | Phase 11 | Complete |
| OPS-05 | Phase 7 | Complete |
| OPS-06 | Phase 7 | Complete |
| OPS-07 | Phase 7 | Complete |
| OPS-08 | Phase 2 | Complete |
| DELIV-01 | Phase 11 | Complete |
| DELIV-02 | Phase 11 | Pending |
| DELIV-03 | Phase 11 | Pending |
| DELIV-04 | Phase 11 | Complete |
| JRNL-01 | Phase 8 | Pending |
| JRNL-02 | Phase 12 | Complete |
| JRNL-03 | Phase 8 | Pending |
| JRNL-04 | Phase 8 | Pending |
| JRNL-05 | Phase 8 | Pending |
| JRNL-06 | Phase 8 | Pending |
| JRNL-07 | Phase 8 | Pending |
| DSVC-01 | Phase 8 | Pending |
| DSVC-02 | Phase 8 | Complete |
| DSVC-03 | Phase 8 | Complete |
| DSVC-04 | Phase 8 | Pending |
| DSVC-05 | Phase 8 | Pending |
| PIPE-01 | Phase 9 | Complete |
| PIPE-02 | Phase 9 | Complete |
| PIPE-03 | Phase 9 | Complete |
| PIPE-04 | Phase 9 | Complete |
| PIPE-05 | Phase 9 | Complete |
| PIPE-06 | Phase 9 | Complete |
| PIPE-07 | Phase 9 | Complete |
| PIPE-08 | Phase 9 | Complete |
| PIPE-09 | Phase 9 | Complete |
| PIPE-10 | Phase 9 | Complete |
| PIPE-11 | Phase 9 | Complete |
| PIPE-12 | Phase 9 | Complete |
| PIPE-13 | Phase 9 | Complete |
| PIPE-14 | Phase 9 | Complete |
| PIPE-15 | Phase 9 | Complete |
| PIPE-16 | Phase 9 | Complete |
| PIPE-17 | Phase 9 | Complete |
| PIPE-18 | Phase 9 | Complete |
| OVR-01 | Phase 6 | Pending |
| OVR-02 | Phase 6 | Pending |
| OVR-03 | Phase 6 | Pending |
| INT-01 | Phase 8 | Pending |
| INT-02 | Phase 8 | Pending |

**Coverage:**
- v1 requirements: 128 total
- Mapped to phases: 128 ✓
- Unmapped: 0
- Duplicated across phases: 0
- Checked off `[x]`: 86 of 128 — the checkbox list has never fully tracked completion (many `[ ]` items are independently confirmed satisfied by their phase's VERIFICATION.md/SUMMARY.md despite the box; see each phase's VERIFICATION.md "staleness" notes). The 14 IDs newly reassigned to Phases 10-12 are the ones a fresh cross-phase audit found genuinely unsatisfied, not merely unchecked — see `v1.0-MILESTONE-AUDIT.md`.

---
*Requirements defined: 2026-08-05*
*Last updated: 2026-08-07 — added STATE-09/10/11 (watchlist/ directory, git-mv promotion, sold-holding archive) after adopting the two-directory watchlist design; see PROJECT.md Key Decisions*
*Last updated: 2026-09-02 — `/gsd-plan-milestone-gaps` reassigned 14 requirement IDs (TRIG-06; DATA-06/07, IND-06, OPS-01, OPS-04, DELIV-01..04; LEDGER-04/05, JRNL-02, OPS-03) to new gap-closure Phases 10-12 after the v1.0 milestone audit found each unsatisfied or contradicted by fresh cross-phase evidence, independent of the phase that originally marked it Complete. See `.planning/v1.0-MILESTONE-AUDIT.md`.*
*Last updated: 2026-09-10 — Phase 11 complete. DATA-06, DATA-07, IND-06, OPS-01, OPS-04, DELIV-01, DELIV-04 checked off — proven with live production evidence, not just code (a real overnight `launchd` fire reached the full ETL/compute/trigger/risk/brief/notify/acknowledge chain on 2026-09-10; see `11-OPS-RECORD.md`). DELIV-02 and DELIV-03 stay `[ ]`/Pending — verification came back `human_needed`: no quiet trading day occurred in the observation window to exercise DELIV-02, and DELIV-03's deep-link open was not independently confirmed visually. Both tracked in `11-HUMAN-UAT.md`, not silently dropped.
