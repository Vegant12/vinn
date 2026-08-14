# Phase 3: Market Data Ingestion - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-14
**Phase:** 3-market-data-ingestion
**Areas discussed:** Ticker universe & backfill scope, Database hosting, Corporate actions data source, Financial statements & macro scope

---

## Ticker Universe & Backfill Scope

| Option | Description | Selected |
|--------|-------------|----------|
| Just current holdings (3) | BBCA, BBRI, CBDK only — matches positions/ today | |
| Holdings + a hand-picked watchlist you name now | Add operator-named tickers on top of the 3 holdings | ✓ |
| Broader liquid universe (top 100-200 by turnover) | Positions for future screener, out of M0-M3 scope | |
| Full ~963-ticker universe | Matches GetStockSummary's daily coverage but weeks of backfill time | |

**User's choice:** Holdings + hand-picked watchlist. Named tickers: PANI, PTRO, AMMN, RAJA.

**Follow-up:** How should the ETL know which tickers to track?

| Option | Description | Selected |
|--------|-------------|----------|
| New simple config file (universe/tracked.yml) | Decouples data tracking from thesis-writing | ✓ |
| Derive from positions/ + watchlist/*.md files | Requires stub thesis files before backfill | |

**User's choice:** Asked for Claude's recommendation, then confirmed the new config file option.
**Notes:** Rationale given — the two-directory watchlist design (Phase 1) governs written theses, not raw data collection; gating data on thesis existence creates a chicken-and-egg problem.

---

## Database Hosting

| Option | Description | Selected |
|--------|-------------|----------|
| Local Postgres on your own Mac | Matches Spike-1-validated host, zero incremental cost | ✓ |
| Neon Free (managed, cloud) | Adds a network hop and second account for no clear benefit | |
| Small VM (Hetzner CX22, ~$5/mo) | The unspent Phase 2 fallback; more of a Phase 7 scheduling concern | |

**User's choice:** Local Postgres on the operator's own Mac.

**Follow-up:** Docker Compose or native install?

| Option | Description | Selected |
|--------|-------------|----------|
| Docker Compose | Matches CLAUDE.md's stated dev pattern, versioned in repo | ✓ |
| Native Postgres.app / Homebrew | One less moving part, but diverges from compose-based deploy story | |

**User's choice:** Docker Compose.

**Follow-up:** Postgres 17 or 18?

| Option | Description | Selected |
|--------|-------------|----------|
| Postgres 18 | Keeps create_hypertable() escape hatch available via Neon's PG18 support | ✓ |
| Postgres 17 | More conservative / battle-tested | |

**User's choice:** Postgres 18.

---

## Corporate Actions Data Source

| Option | Description | Selected |
|--------|-------------|----------|
| yfinance-derived, cross-checked against announcements | Structured splits/dividends data, cross-checked to catch rights issues | ✓ |
| Manual entry only (ACCESS-06 pattern) | Fully reliable but doesn't scale, needs operator to notice | |
| Defer the source decision to phase research | Flag as open question for gsd-phase-researcher | |

**User's choice:** yfinance-derived, cross-checked against announcements.

**Follow-up:** When an announcement flags a rights issue, how should the ratio get in?

| Option | Description | Selected |
|--------|-------------|----------|
| Manual entry triggers on detection | CLI prompt asks operator to type in the ratio from the filing | |
| Attempt automated PDF/announcement parsing for the ratio | More automation, but no verified-reliable structured source for ratio text | ✓ |

**User's choice:** Attempt automated parsing (against Claude's recommendation of manual-first).
**Notes:** Claude flagged the risk (real chance of silently parsing a wrong ratio) but the operator chose automation first.

**Follow-up:** When automated parsing fails or is ambiguous, what happens?

| Option | Description | Selected |
|--------|-------------|----------|
| Fall back to manual entry prompt | Never silently guesses or drops the corporate action | ✓ |
| Flag as a data gap and skip | Surfaces later as a blocking gap rather than interrupting the ETL run | |

**User's choice:** Fall back to manual entry prompt.

---

## Financial Statements & Macro Scope

| Option | Description | Selected |
|--------|-------------|----------|
| Minimal core set (~15-20 line items) | Enough for existing invalidators, extensible later | ✓ |
| Full ~60 line items per CLAUDE.md §3.4 | Complete set, most unused until later phases | |
| Defer XBRL extraction, store PDF only | Satisfies filing capture but not DATA-12/13's normalization requirement | |

**User's choice:** Minimal core set.

**Follow-up:** Which filing types — annual only or annual + quarterly?

| Option | Description | Selected |
|--------|-------------|----------|
| Annual audit + all quarterlies | Needed for "two consecutive quarters" invalidator language | ✓ |
| Annual audit only | Simpler but can't evaluate quarterly-cadence invalidators | |

**User's choice:** Annual audit + all quarterlies.

**Follow-up:** Which macro series, and from where?

| Option | Description | Selected |
|--------|-------------|----------|
| BI 7-day repo rate + USD/IDR only | Directly referenced by existing invalidator language, free from BI | ✓ |
| Broader set (+ inflation/CPI from BPS) | More complete but a second data source, no invalidator references it | |
| Defer macro entirely | DATA-15 stays unimplemented, flagged as a research question | |

**User's choice:** BI 7-day repo rate + USD/IDR only.

---

## Claude's Discretion

- Exact `universe/tracked.yml` schema (field names, metadata beyond ticker symbol)
- Confidence threshold / ambiguity detection logic for automated CA ratio parsing
- Exact XBRL `@name` mapping list for the ~15-20 core line items
- BI macro data access mechanics (left to phase research)

## Deferred Ideas

None — discussion stayed within phase scope.
