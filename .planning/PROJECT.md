# IDX Research System

## What This Is

A semi-automated equity research system for the Indonesia Stock Exchange (IDX). It maintains a persistent, versioned investment thesis for each position in a watchlist, monitors those positions for material change, and produces structured research artifacts using a multi-agent LLM pipeline built on Claude. Single-user, personal research only — it never places orders and is never distributed to others.

Full design spec lives in [IDX_RESEARCH_BLUEPRINT.md](../IDX_RESEARCH_BLUEPRINT.md). That document is the authoritative technical reference; this file tracks scope and evolution.

## Core Value

Never lose a thesis or the reasoning behind it — every position has a written, falsifiable rationale in git, and every rated call is logged so decision quality becomes measurable rather than remembered.

## Requirements

### Validated

(None yet — ship to validate)

### Active

Scoped to blueprint milestones **M0–M3**. M4–M6 (debate tier, feedback loop, screener) are deferred to a future milestone and will be re-scoped with real usage data.

**M0 — Manual foundation**
- [ ] Repo structured per blueprint §4 (`policy/`, `universe/`, `positions/`, `analysis/`, `reports/`, `engine/`, `mcp/`, `infra/`)
- [ ] `policy/IPS.md` written — sizing, sector caps, liquidity rule, exclusions, turnover cap, token budget
- [ ] `policy/conviction-scale.md` written
- [ ] A thesis file per current holding in the §5.2 format, with explicit falsifiable invalidators
- [ ] Prediction ledger started as JSONL, one honestly-backdated row per existing position
- [ ] Interactive Claude surface pointed at the repo for ad-hoc Q&A

**M1 — Data plane**
- [ ] TimescaleDB provisioned, `schema.sql` (blueprint §5.1) applied
- [ ] OHLCV ETL with 5-year backfill for the watchlist
- [ ] IDX announcements scraper with content-hash dedup
- [ ] `ticker_flags` ETL (UMA, suspension, special notation, full call auction)
- [ ] Indicator calculator (§7.1) with golden-file tests, including `adtv20_idr`
- [ ] Corporate action replay test validating adjusted series across a historical rights issue
- [ ] `idx-data` MCP server deployed and connected to Claude

**M2 — Journal + triggers**
- [ ] `idx-journal` MCP with git-backed writes and serialized write locking
- [ ] Position frontmatter schema validation in CI
- [ ] Trigger engine — all 16 rules from §7.2
- [ ] Risk limit checker (§7.3)
- [ ] Scheduled P0 job on trading days at 17:15 WIB
- [ ] `reports/daily/` written by the engine even when the LLM tier is off

**M3 — Delta pipeline**
- [ ] Agent definitions for A2 (technical), A4 (disclosure), A5 (macro), R3 (research manager)
- [ ] Orchestrator standing instructions
- [ ] Scheduled `daily-delta` routine
- [ ] Trigger-class → analyst routing with the ≤2-analysts-per-ticker rule
- [ ] `record_prediction` enforced on any rating or conviction change

### Out of Scope

- **M4 — Decision tier + debate (D1/D2/D3, R1/R2)** — deferred; establish the trigger and data quality bar first
- **M5 — Feedback loop (prediction grading, M1 reflection)** — deferred, but flagged as *never drop* in §12.3; must be the first item in the next milestone
- **M6 — Weekly screener** — deferred; §12.1 is explicit that idea generation must not scale before idea quality can be measured
- **Paid market data vendor** — free tiers only for now; ETL interface stays abstract so a vendor drops in without rework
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

**Infrastructure:** Nothing provisioned. No GCP project, no database, no vendor account. The stack in §11 is a proposal, not a commitment, and M1 begins with provisioning.

**Data sources:** Free tiers only — yfinance for OHLCV, direct IDX scraping for disclosures and flags. §13.2 is explicit that this mishandles rights issues (HMETD) and carries no foreign-flow or ownership data. Consequences: the corporate action replay test is load-bearing rather than optional, the ETL interface must stay vendor-agnostic, and A3 (flow analyst) is unbuildable until a data source exists — which is consistent with A3 being deferred to M4 anyway.

**Language:** Python 3.12 despite a Java/Spring default, because the financial data ecosystem (pandas, XBRL parsers) is Python in practice.

**Behavioral premise:** The system's job is to stay silent. Target is >80% of trading days producing zero action items and <40% annual turnover. A well-formatted daily brief that increases trade frequency is the primary failure mode, not a success.

## Constraints

- **Regulatory**: Output must never be shared, sold, or published — distribution makes this licensed investment advice supervised by OJK in Indonesia
- **Architectural**: Four planes (data, compute, judgment, state) with no boundary crossing — LLMs never compute numbers that code could compute
- **Architectural**: Analysts (A-tier) may not emit ratings; researchers (R-tier) may not introduce facts not cited from an A-tier artifact
- **Architectural**: No dual-write — every fact has exactly one authoritative home. Theses are authoritative in git; the engine reads them through the journal MCP, never a Postgres cache
- **Data**: Free tiers only for v1 — accepted risk on corporate action adjustment accuracy, mitigated by CI replay tests
- **Cost**: Infra under $50/month (scale-to-zero compute, small Postgres); monthly token budget declared in `IPS.md` and checked before expensive pipelines
- **Availability**: If the journal MCP is unreachable, LLM pipelines abort rather than produce analysis they cannot persist
- **Tech stack**: Python 3.12, FastMCP, TimescaleDB, git-backed state, scale-to-zero container compute

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Scope this milestone to M0–M3, defer M4–M6 | M3 is a natural stopping point where the system is genuinely useful — a triggered ticker produces a committed delta report. Planning the screener before knowing whether trigger thresholds are right would be building ahead. | — Pending |
| Free-tier data (yfinance + IDX scraping), no paid vendor | Cost discipline at the start. Accepted tradeoff: rights-issue adjustment risk and no foreign-flow data. Mitigated by keeping the ETL interface abstract and treating the CA replay test as mandatory. | — Pending |
| IPS limits written as target-state with grandfathered exceptions | A sub-5-position book breaches the blueprint's caps immediately. Verbatim limits would fire the risk checker every single run until the book diversifies, training the operator to ignore it — a safety system that becomes wallpaper. Exceptions are explicit, dated, and carry a documented path back inside; new additions are still blocked by the real caps. | — Pending |
| Python over Java/Spring | The financial data ecosystem (pandas, XBRL parsing, indicator libraries) is Python-only in practice. Rebuilding it in Java is weeks of work for zero gain. | — Pending |
| Git as the thesis store, TimescaleDB for time series | Diff history is the feature — a thesis change should be readable as a commit. Time series need hypertables and range queries, which git cannot provide. | — Pending |
| Claude sub-agents over LangGraph | Sub-agents already provide the context isolation this architecture requires. LangGraph would add a second orchestration surface with state split across both. | — Pending |
| M5 (feedback loop) is the first item in the next milestone | §12.3 marks it *never drop* — without prediction grading the system is unfalsifiable, and an unevaluable research system is a confidence generator rather than a research system. | — Pending |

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
*Last updated: 2026-08-05 after initialization*
