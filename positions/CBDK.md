---
ticker: CBDK
security_id: d3cf480f-abb2-4c49-a1b4-815bd0aa32e5
name: Bangun Kosambi Sukses Tbk
sector: Properties & Real Estate
status: HOLDING
first_covered: 2026-03-02
last_reviewed: 2026-08-10
model_version: human
rating: HOLD
conviction: 3
thesis_status: INTACT
analyst_coverage: THIN
horizon_days: 365
fair_value:
fv_method:
fv_updated:
buy_zone:
stop:
targets: []
position_cap_pct: 15
current_weight_pct: 9.6
adtv20_idr:
flags: []
invalidators:
  - "Marketing/pre-sales growth negative for two consecutive quarters"
  - "Net gearing rising materially above current level"
  - "Property-sector demand deteriorating structurally (not just sentiment)"
---

## Thesis
Stock undervalued, company performance strong. The property sector is currently unattractive to
foreign investors — a sentiment headwind, not a fundamentals problem.

## Why (evidence)
- The operator's stated view is that CBDK's marketing sales / pre-sales performance is strong and
  that the stock trades below what that performance justifies. The specific pre-sales, revenue,
  or valuation figures behind that view have not yet been pulled from a filing — no
  market/financial data plane exists until Phase 3.
- The property sector's unattractiveness to foreign investors is read as a sentiment/flow effect,
  not a fundamentals problem. The quantified foreign buy/sell figures that would confirm or
  refute that reading are not yet available — they require the IDX `GetStockSummary` ETL, which
  is Phase 3 work.

## What would make me wrong
- Marketing sales / pre-sales growth turns negative for two consecutive quarters, read from
  CBDK's quarterly financial statements or investor updates.
- Net gearing rises materially above its current level, read from CBDK's quarterly financial
  statements (balance sheet). The operator explicitly confirmed this wording as-is at the Task 1
  checkpoint, without a numeric threshold — noted here as a known weak spot per RESEARCH Pitfall
  5: without a number, this invalidator relies on the operator's judgment at review time to
  decide what "materially" means, rather than an automatable threshold.
- Property-sector demand conditions deteriorate structurally — not just a sentiment shift — read
  from sector-wide marketing-sales data and IDX property-sector announcements, distinguished from
  a mere foreign-flow/sentiment move by persistence across multiple issuers, not just CBDK.

## Levels logic
- Buy zone: not yet set. The operator did not supply a buy zone at the Task 1 checkpoint (D-06);
  a null is the honest answer here, not an invented range. A future review would set this from a
  fair-value estimate and method the operator supplies.
- Stop: not yet set, for the same reason. Once set, it must sit below the buy-zone low and mark
  the level at which the pre-sales/gearing thesis above is considered broken, not a generic
  technical level.
- Targets: not yet set, for the same reason.

## Event log
| Date | Type | Note | Report |
|---|---|---|---|
| 2026-08-10 | COVERAGE | Thesis file created at first ledger construction; backdated to first_covered 2026-03-02. Not a contemporaneous record. Invalidators drafted with Claude assistance and confirmed by the operator against filings. | — |
| 2026-06-15 | REVIEW | R3 synthesis (2026-06-15): thesis_status INTACT. Only A4 artifact available -- a fired T_CA DIVIDEND trigger (cash_amount=5/share, ex_date=2026-06-15) with clean ticker flags; no pre-sales, net-gearing, or sector-demand evidence was in today's evidence set, so none of the three named invalidators fired. BLOCKING gap noted: announcement feed had no disclosure text corroborating the dividend's funding source. | — |

## Data gaps
- `fair_value`, `fv_method`, `fv_updated`, `buy_zone`, `stop`, `targets`: all null/empty — the
  operator did not supply levels at the Task 1 checkpoint; a null is the honest answer, not an
  invented number.
- `adtv20_idr`: null — no market data plane exists until Phase 3; RISK-02's liquidity gate
  therefore fails closed on this position for any new-entry sizing decision, consistent with the
  freeze already in effect under `policy/IPS.md`'s Grandfathered Breaches.
- `current_weight_pct` (9.6) is as of 2026-08-06 (D-09); it has not been recomputed since.
- Marketing sales / pre-sales growth and net-gearing current figures behind the invalidators are
  not yet pulled from a CBDK filing.
- `analyst_coverage: THIN` reflects that this is a thinner-coverage name than BBCA/BBRI; no
  external analyst research has been collected in this file yet.
- The "Net gearing rising materially above current level" invalidator has no numeric threshold —
  the operator explicitly confirmed it as-is at the Task 1 checkpoint rather than tightening it.
