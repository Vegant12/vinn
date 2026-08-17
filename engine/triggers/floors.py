"""engine/triggers/floors.py -- TRIG-04 / D-01 / D-02. Per-ticker absolute move and volume
floors.

D-01/D-02: the floor is per-ticker, derived from that ticker's OWN historical distribution, so
CBDK's floor is sized to CBDK and does not constrain BBCA. It records the measured asymmetry
that motivated the decision (05-RESEARCH.md Pattern 1, live-verified 2026-08-17): CBDK's median
absolute move is 100 IDR against BBCA's 75 IDR, yet CBDK moves ~3.04%/day against BBCA's ~1.15%
-- a ratio-only threshold makes CBDK hair-trigger on ordinary noise. The percentile is computed
on the CORPORATE-ACTION-ADJUSTED series, never raw `ohlcv.close`, because a split or rights
issue puts historical raw moves on a different price scale and would silently corrupt the floor
exactly as `test_ca_replay.py`'s PANI fixture demonstrates for indicators.

`Floors` (this module's public row shape) is defined here in Task 1 of plan 05-04 because
`engine.triggers.context.TickerFacts` needs the type; the compute functions
(`floors_from_bars`/`compute_floors`/`floors_series`) are added by Task 2 of the same plan.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Floors:
    ticker: str
    as_of: dt.date
    move_floor_idr: Decimal  # quantized to PRICE_QUANT = Decimal("0.0001")
    volume_floor_shares: int
    sample_rows: int
    percentile: Decimal
