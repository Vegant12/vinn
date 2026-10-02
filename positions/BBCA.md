---
ticker: BBCA
security_id: 6cde6ed1-9ad2-40b9-9bce-ff9a19fbace6
name: N (Phase 16 cutover probe)
sector: Financials
status: HOLDING
first_covered: 2025-12-19
last_reviewed: 2026-08-10
model_version: human
rating: HOLD
conviction: 3
thesis_status: INTACT
analyst_coverage: BROAD
horizon_days: 365
fair_value:
fv_method:
fv_updated:
buy_zone:
stop:
targets: []
position_cap_pct: 15
current_weight_pct: 28.7
adtv20_idr:
flags: []
invalidators:
  - "NIM below 5.0% for two consecutive quarters"
  - "CASA ratio below 75%"
  - "Credit cost above 1.5% ex-restructuring"
  - "Foreign outflow persisting alongside actual earnings deterioration (not merely price/sentiment noise)"
---

## Thesis
Good underlying fundamentals. Foreign sentiment is not currently positive, which causes price
fluctuation rather than reflecting a change in the business itself.

## Why (evidence)
- The operator's stated view is that BCA's underlying fundamentals — cost of funds, franchise
  quality, funding mix — remain sound. The specific current-quarter NIM, CASA ratio, and credit
  cost figures behind that view are not yet pulled from a BCA filing; no market/financial data
  plane exists until Phase 3, so no unsourced number is asserted here.
- Foreign sentiment is currently not positive, per the operator's observation, and this is read
  as a sentiment/flow effect rather than a fundamentals problem. The quantified foreign buy/sell
  figures that would confirm or refute that reading are not yet available — they require the IDX
  `GetStockSummary` ETL, which is Phase 3 work.

## What would make me wrong
- NIM falls below 5.0% for two consecutive quarters, read from BCA's quarterly financial
  statements.
- CASA ratio drops below 75%, read from BCA's quarterly financial statements.
- Credit cost rises above 1.5% ex-restructuring, read from BCA's quarterly financial statements.
- Foreign outflow persists alongside actual earnings deterioration — not merely price or
  sentiment noise — read foreign flow from IDX `GetStockSummary` data (once the Phase 3 ETL
  exists) and earnings deterioration from the quarterly financial statements.

## Levels logic
- Buy zone: not yet set. The operator did not supply a buy zone at the Task 1 checkpoint (D-06);
  a null is the honest answer here, not an invented range. A future review would set this from a
  fair-value estimate and method the operator supplies.
- Stop: not yet set, for the same reason. Once set, it must sit below the buy-zone low and mark
  the level at which the CASA/NIM thesis above is considered broken, not a generic technical
  level.
- Targets: not yet set, for the same reason.

## Event log
| Date | Type | Note | Report |
|---|---|---|---|
| 2026-08-10 | COVERAGE | Thesis file created at first ledger construction; backdated to first_covered 2025-12-19. Not a contemporaneous record. Invalidators drafted with Claude assistance and confirmed by the operator against filings. | — |
| 2026-08-25 | REVIEW | JRNL-07 concurrency verification: attempted write while lock held by second process. | — |
| 2026-06-15 | PENDING_DECISION | R3 synthesis 2026-06-15: thesis_status WEAKENED. BBCA posted a large same-day gain (A2 T_MOVE finding) capping a sharp multi-week decline-then-recovery round trip (A2), with price still well below its long-run moving average despite the bounce, and BBCA's move only modestly outpacing a strongly rallying broader index (A2). Separately, the per-share cash amount of the upcoming 2026-06-17 dividend fell sharply versus the prior 2026-03-30 distribution (A4), and A4's announcement-feed query found no disclosure on file explaining either the price swing or the dividend cut. No named invalidator (NIM, CASA ratio, credit cost, or foreign-outflow-with-earnings-deterioration) fired because neither A2 nor A4 pulled NIM/CASA/credit-cost/foreign-flow data this run -- so the thesis's central "sentiment, not fundamentals" claim could not be tested either way. Human decision required: review the unexplained price swing and the dividend reduction before the next scheduled review; no rating or level change is proposed here. | — |

## Data gaps
- `fair_value`, `fv_method`, `fv_updated`, `buy_zone`, `stop`, `targets`: all null/empty — the
  operator did not supply levels at the Task 1 checkpoint; a null is the honest answer, not an
  invented number.
- `adtv20_idr`: null — no market data plane exists until Phase 3; RISK-02's liquidity gate
  therefore fails closed on this position for any new-entry sizing decision, consistent with the
  freeze already in effect under `policy/IPS.md`'s Grandfathered Breaches.
- `current_weight_pct` (28.7) is as of 2026-08-06 (D-09); it has not been recomputed since.
- Current-quarter NIM, CASA ratio and credit cost figures behind the thesis are not yet pulled
  from a BCA filing.
- Foreign flow (foreign buy/sell) data does not exist yet; the IDX `GetStockSummary` ETL is
  Phase 3 work.
