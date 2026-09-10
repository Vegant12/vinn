---
ticker: BBRI
security_id: 4381a35d-8587-4c58-a76f-1769f62c44fb
name: Bank Rakyat Indonesia (Persero) Tbk
sector: Financials
status: HOLDING
first_covered: 2026-06-10
last_reviewed: 2026-08-10
model_version: human
rating: BUY
conviction: 4
thesis_status: INTACT
analyst_coverage: BROAD
horizon_days: 365
fair_value:
fv_method:
fv_updated:
buy_zone:
stop:
targets: []
position_cap_pct: 30
current_weight_pct: 42.2
adtv20_idr:
flags: []
invalidators:
  - "Dividend cut or guided down"
  - "Gross NPL above 3.5%"
  - "NIM compressing meaningfully below current level"
---

## Thesis
Undervalued relative to fundamentals, with an attractive dividend yield (~12%).

## Why (evidence)
- The operator's stated view is that BRI trades below what its fundamentals justify. The
  specific valuation figures (P/B, P/E, or a fair-value estimate) behind that view have not yet
  been supplied or sourced from a filing — no market/financial data plane exists until Phase 3.
- Dividend yield ~12% — this is the operator's own stated estimate as of this file's authoring
  date (2026-08-10), not yet cross-checked against BRI's actual dividend declarations or the
  underlying price used to compute it. Flagged here explicitly as the operator's figure, not a
  sourced one.

## What would make me wrong
- Dividend is cut or guided down, read from BRI's dividend announcements / corporate actions
  disclosures.
- Gross NPL ratio rises above 3.5%, read from BRI's quarterly financial statements.
- NIM compresses meaningfully below its current level, read from BRI's quarterly financial
  statements. The operator explicitly confirmed this wording as-is at the Task 1 checkpoint,
  without a numeric threshold — noted here as a known weak spot per RESEARCH Pitfall 5: without a
  number, this invalidator relies on the operator's judgment at review time to decide what
  "meaningfully" means, rather than an automatable threshold.

## Levels logic
- Buy zone: not yet set. The operator did not supply a buy zone at the Task 1 checkpoint (D-06);
  a null is the honest answer here, not an invented range. A future review would set this from a
  fair-value estimate and method the operator supplies.
- Stop: not yet set, for the same reason. Once set, it must sit below the buy-zone low and mark
  the level at which the dividend/NPL/NIM thesis above is considered broken, not a generic
  technical level.
- Targets: not yet set, for the same reason.

## Event log
| Date | Type | Note | Report |
|---|---|---|---|
| 2026-08-10 | COVERAGE | Thesis file created at first ledger construction; backdated to first_covered 2026-06-10. Not a contemporaneous record. Invalidators drafted with Claude assistance and confirmed by the operator against filings. | — |
| 2026-09-10 | PENDING_DECISION | R3 SYNTHESIS (2026-09-10): thesis_status = BROKEN. The stored invalidator "NIM compressing meaningfully below current level" has fired -- A4's fundamental-ratios pull (as_of 2026-08-27, surfaced since the thesis's 2026-08-10 last_reviewed date) shows net_interest_margin falling from 0.0595795 to 0.02026175 across its two most recent quarters, a ~66% relative decline in BRI's core profitability metric. Caveats on record: only two NIM data points (middle quarter truncated), and casa_ratio/credit_cost both improved over the same window -- see analysis/BBRI/2026-09-10/r3.md disconfirming_evidence for the full counter-case. Human decision required: no commit_decision tool is available to this pipeline; BUY rating and conviction 4 stand unchanged pending operator review. | — |

## Data gaps
- `fair_value`, `fv_method`, `fv_updated`, `buy_zone`, `stop`, `targets`: all null/empty — the
  operator did not supply levels at the Task 1 checkpoint; a null is the honest answer, not an
  invented number.
- `adtv20_idr`: null — no market data plane exists until Phase 3; RISK-02's liquidity gate
  therefore fails closed on this position for any new-entry sizing decision, consistent with the
  freeze already in effect under `policy/IPS.md`'s Grandfathered Breaches.
- `current_weight_pct` (42.2) is as of 2026-08-06 (D-09); it has not been recomputed since.
- The ~12% dividend yield in `## Thesis` is the operator's stated figure, not yet sourced from a
  BRI filing or dividend-declaration record.
- Gross NPL and NIM current-quarter figures behind the invalidators are not yet pulled from a
  BRI filing.
- The "NIM compressing meaningfully below current level" invalidator has no numeric threshold —
  the operator explicitly confirmed it as-is at the Task 1 checkpoint rather than tightening it.
