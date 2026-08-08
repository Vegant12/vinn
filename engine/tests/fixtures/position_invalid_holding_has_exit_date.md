---
ticker: BBCA
security_id: 4c9c9f4e-8b2a-4e11-9c7a-1f3a5d6e7b01
name: Bank Central Asia
sector: Financials
status: HOLDING
first_covered: 2025-11-02
last_reviewed: 2026-08-04
model_version: engine-0.1.0
rating: BUY
conviction: 3
thesis_status: INTACT
analyst_coverage: BROAD
horizon_days: 365
horizon_label: 12-24m
fair_value: 11200
fv_method: DDM
fv_updated: 2026-07-15
buy_zone: [8900, 9350]
stop: 8200
targets: [10800, 12000]
position_cap_pct: 15.0
current_weight_pct: 6.2
adtv20_idr:
flags: []
invalidators:
  - "NIM below 5.2% for two consecutive quarters"
  - "CASA ratio below 78%"
  - "Foreign outflow persists alongside actual earnings deterioration, not merely price or sentiment noise"
exit_date: 2026-07-01
---

## Thesis
Dominant Indonesian bank franchise with the lowest cost of funds in the sector, driven by an
entrenched low-cost CASA base and a payments network competitors have not replicated.

## Why (evidence)
- CASA ratio above 78% for six consecutive quarters, funding NIM 1.5pp above peer average
- Credit cost has stayed below 1.2% through two rate cycles

## What would make me wrong
- NIM compresses below 5.2% for two consecutive quarters as digital-bank competition bites
- CASA ratio falls below 78%, forcing reliance on costlier time deposits

## Levels logic
- Buy zone: 8900-9350, just above the post-split support tested twice in 2025
- Stop: 8200, below the level that would confirm the CASA thesis has broken
- Targets: 10800 is the prior all-time high; 12000 requires FY27 ROE re-rating

## Event log
| Date | Type | Note | Report |
|---|---|---|---|
| 2026-08-04 | DELTA | Volume spike, thesis intact | reports/daily/2026-08-04.md |
| 2026-07-15 | EARNINGS | Q2 beat, FV 10,800 -> 11,200 | reports/earnings/BBCA-2026Q2.md |

## Data gaps
- adtv20_idr not yet computed; no data plane exists in Phase 1
