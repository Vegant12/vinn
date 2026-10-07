# TA Tier 1: Market Structure, Levels, Breakouts and Alignment

This document is the human-authoritative rule set for the Tier 1 technical-analysis compute plane. The output is deterministic evidence computed by code from adjusted prices, the trading calendar and confirmed pivots. It never carries BUY, SELL or HOLD, a rating, a target or a prediction, and A-tier agents never rate (CLAUDE.md).

Rule IDs are stable. `engine/ta/rules.py` and `engine/ta/params.py` mirror this file, `engine/tests/test_ta_policy_parity.py` enforces the match, and any rule or parameter change bumps `TA_ENGINE_VER`.

## Rules

### Market structure (TA-02, TA-03)

- **STRUCT-01**: Each confirmed swing is labelled against the previous confirmed swing of the same kind in formation order: a high is HH above it, LH below it and EH when equal within tolerance; a low is HL above it, LL below it and EL when equal within tolerance; the first swing of each kind is unlabelled.
- **STRUCT-02**: The equality tolerance is EQUAL_TOL_ATR times ATR14 of the same timeframe at the later swing's confirmation bar, and zero when that ATR14 is unavailable.
- **STRUCT-03**: Trend is bullish when the latest labelled high is HH and the latest labelled low is HL, bearish when they are LH and LL, sideways otherwise, and insufficient_data while fewer than MIN_SWINGS_PER_KIND confirmed swings of either kind exist.
- **STRUCT-04**: A swing is known at bar t only when its confirmed_date is on or before the close date of bar t, and no structure output reads a bar or pivot after as_of.
- **BOS-01**: In a bullish trend a close above the latest confirmed swing high is a bullish BOS; in a bearish trend a close below the latest confirmed swing low is a bearish BOS.
- **BOS-02**: Breaks are close-based: a wick beyond a level without a close beyond it is not a break.
- **BOS-03**: Each swing level is broken at most once; a level already broken never produces a second BOS or CHoCH.
- **BOS-04**: No BOS or CHoCH is emitted while the trend at bar t is sideways or insufficient_data; range breaks are left to the zone breakout rules.
- **CHOCH-01**: In a bullish trend a close below the latest confirmed swing low is a bearish CHoCH; in a bearish trend a close above the latest confirmed swing high is a bullish CHoCH.
- **CHOCH-02**: A CHoCH does not change the reported trend, which stays label-derived; the most recent BOS or CHoCH is reported beside it as last_break.

### Zones (TA-04)

- **ZONE-01**: Zone candidates are confirmed pivot highs and lows whose confirmed_date falls within the last LEVEL_LOOKBACK_BARS bars of the timeframe, plus, on daily only, the SMA200 and the 52-week high and low at the evaluation bar when available.
- **ZONE-02**: Candidates are sorted ascending and clustered anchor-to-min: a candidate joins the open cluster when it is within CLUSTER_WIDTH_ATR times ATR14 of that cluster's lowest member, otherwise it opens a new cluster; no zones exist while ATR14 is unavailable.
- **ZONE-03**: A zone spans its members from lowest to highest and is widened symmetrically about its midpoint to a half-width of at least the larger of SINGLE_SOURCE_HALF_BAND_ATR times ATR14 and MIN_ZONE_HALF_WIDTH_PCT percent of the midpoint, so price_low is always strictly below price_high.
- **ZONE-04**: A zone is support when its price_high is below the last close, resistance when its price_low is above the last close, and contested when the last close lies within it.
- **ZONE-05**: A touch is a bar within the lookback window whose low-to-high range intersects the zone; touching bars separated by TOUCH_COOLDOWN_BARS bars or fewer are one visit, touch_count counts visits, and last_tested is the close date of the most recent touching bar.
- **ZONE-06**: Strength points are touches (touch_count capped at STRENGTH_TOUCH_CAP), sources (distinct sources minus one, capped at STRENGTH_SOURCE_CAP) and recency (one point when last_tested is within the last STRENGTH_RECENT_BARS bars); strength is strong at STRENGTH_STRONG_MIN points or more, moderate at STRENGTH_MODERATE_MIN or more, and weak otherwise.
- **ZONE-07**: distance_pct is the signed percent from the last close to the nearest zone edge, positive above, negative below and zero when contested, and distance_atr is the same signed distance in ATR14 units, unavailable when ATR14 is zero or unavailable.
- **ZONE-08**: At most MAX_ZONES_PER_SIDE resistance zones nearest above the last close and MAX_ZONES_PER_SIDE support zones nearest below it are reported, together with every contested zone.
- **ZONE-09**: A reported zone containing the broken edge of a confirmed or weak breakout or breakdown gains the broken_level source and has its strength recomputed.

### Breakouts and breakdowns (TA-05)

- **BRK-01**: A breakout triggers at bar t when the close of bar t-1 is at or below a zone's price_high, the close of bar t is above it and the zone is armed for a breakout under BRK-09, and a breakdown when the close of bar t-1 is at or above a zone's price_low, the close of bar t is below it and the zone is armed for a breakdown under BRK-09, using only zones built from data through bar t-1.
- **BRK-02**: At the trigger bar the event records vol_ratio, volume over its VOLUME_MA_PERIOD-bar average including that bar and unavailable when the average is zero or undefined, and distance_atr, the close's distance beyond the broken edge in ATR14 units at bar t-1 and unavailable when that ATR14 is zero.
- **BRK-03**: An event is failed as soon as a close within the FOLLOW_THROUGH_BARS bars after the trigger is back at or inside the broken edge.
- **BRK-04**: An event is developing while fewer than FOLLOW_THROUGH_BARS bars have closed after the trigger and none of them failed it.
- **BRK-05**: An event is confirmed when all FOLLOW_THROUGH_BARS follow-through closes held beyond the edge, vol_ratio is at least BREAKOUT_VOL_RATIO_MIN and distance_atr is at least BREAKOUT_DIST_ATR_MIN.
- **BRK-06**: An event is weak when all follow-through closes held but the volume or distance criterion of BRK-05 is not met, including when vol_ratio or distance_atr is unavailable.
- **BRK-07**: For confirmed and weak events the first bar within RETEST_WINDOW_BARS bars after the follow-through window that trades back to the broken edge is the retest, tested_held when its close stays beyond the edge and tested_failed otherwise; retest is none when the window passes without one and pending while it is open.
- **BRK-08**: Each event carries its zone range, zone sources and the structure trend at the trigger bar; invalidation after the follow-through window and volume or momentum qualification belong to Phase 23 (TA-17).
- **BRK-09**: A zone is armed for a breakout at bar t when the most recent close among bars t-1 back to t-LEVEL_LOOKBACK_BARS that is either above its price_high or below its price_low by more than REARM_MARGIN_ATR times ATR14 at bar t-1 is below its price_low, and armed for a breakdown when the most recent such close that is either below its price_low or above its price_high by more than that margin is above its price_high; with no such close in that window it is armed for neither.
- **BRK-10**: When several zones trigger in the same direction at bar t, only the zone whose broken edge is nearest the close of bar t-1 produces an event, the lowest price_high for a breakout and the highest price_low for a breakdown.

### Cross-timeframe alignment (TA-07)

- **MTF-01**: Each timeframe is evaluated on closed bars only and reports as_of_bar, the close date of its last closed bar, sessions_since_bar_close, the trading sessions after that date up to as_of, and provisional, true on weekly or monthly when an in-progress period has already traded.
- **MTF-02**: The alignment label is the first matching rule: insufficient_data when daily is insufficient_data; insufficient_higher_timeframe when weekly and monthly are both insufficient_data; aligned_bullish, or bullish_short_term_with_higher_timeframe_resistance when higher-timeframe resistance is near, when daily and every available higher timeframe are bullish; aligned_bearish, or bearish_short_term_with_higher_timeframe_support when higher-timeframe support is near, when they are all bearish; daily_counter_trend_to_higher_timeframe when daily is bullish or bearish and an available higher timeframe has the opposite trend; mixed otherwise.
- **MTF-03**: Higher-timeframe resistance is near when the nearest reported weekly or monthly zone lying entirely above the latest daily close is within MTF_NEAR_ATR times that timeframe's ATR14 of it, and higher-timeframe support is near under the mirrored condition below the close.
- **MTF-04**: Conflicts list every timeframe pair whose trends are one bullish and one bearish, formatted <timeframe>_<trend>_vs_<timeframe>_<trend>, in daily-weekly, daily-monthly, weekly-monthly order.
- **MTF-05**: A higher timeframe whose trend is insufficient_data is excluded from the alignment label rather than counted as agreement or disagreement.

## Parameters

| Name | Value | Rules | Status |
|---|---|---|---|
| `ATR_PERIOD` | 14 | STRUCT-02, ZONE-02, BRK-02 | APPROVED |
| `VOLUME_MA_PERIOD` | 20 | BRK-02 | APPROVED |
| `SMA_LONG_PERIOD` | 200 | ZONE-01 | APPROVED |
| `EQUAL_TOL_ATR` | 0.10 | STRUCT-02 | APPROVED |
| `MIN_SWINGS_PER_KIND` | 2 | STRUCT-03 | APPROVED |
| `LEVEL_LOOKBACK_BARS_DAILY` | 250 | ZONE-01, ZONE-05 | APPROVED |
| `LEVEL_LOOKBACK_BARS_WEEKLY` | 104 | ZONE-01, ZONE-05 | APPROVED |
| `LEVEL_LOOKBACK_BARS_MONTHLY` | 60 | ZONE-01, ZONE-05 | APPROVED |
| `CLUSTER_WIDTH_ATR` | 0.75 | ZONE-02 | APPROVED |
| `SINGLE_SOURCE_HALF_BAND_ATR` | 0.25 | ZONE-03 | APPROVED |
| `MIN_ZONE_HALF_WIDTH_PCT` | 0.25 | ZONE-03 | APPROVED |
| `TOUCH_COOLDOWN_BARS` | 3 | ZONE-05 | APPROVED |
| `STRENGTH_TOUCH_CAP` | 4 | ZONE-06 | APPROVED |
| `STRENGTH_SOURCE_CAP` | 2 | ZONE-06 | APPROVED |
| `STRENGTH_RECENT_BARS` | 20 | ZONE-06 | APPROVED |
| `STRENGTH_MODERATE_MIN` | 3 | ZONE-06 | APPROVED |
| `STRENGTH_STRONG_MIN` | 5 | ZONE-06 | APPROVED |
| `MAX_ZONES_PER_SIDE` | 3 | ZONE-08 | APPROVED |
| `BREAKOUT_VOL_RATIO_MIN` | 1.5 | BRK-05 | APPROVED |
| `BREAKOUT_DIST_ATR_MIN` | 0.5 | BRK-05 | APPROVED |
| `FOLLOW_THROUGH_BARS` | 3 | BRK-03, BRK-04, BRK-05 | APPROVED |
| `RETEST_WINDOW_BARS` | 10 | BRK-07 | APPROVED |
| `REARM_MARGIN_ATR` | 0.5 | BRK-09 | APPROVED |
| `MTF_NEAR_ATR` | 2.0 | MTF-03 | APPROVED |
| `MAX_SWINGS_REPORTED` | 6 | evidence payload bound (Pitfall 7) | APPROVED |
| `MAX_STRUCTURE_EVENTS_REPORTED` | 3 | evidence payload bound | APPROVED |
| `MAX_BREAKOUTS_REPORTED` | 3 | evidence payload bound | APPROVED |
| `PRICE_QUANT_DP` | 4 | decimal places for emitted prices (NUMERIC(18,4) basis) | APPROVED |
| `RATIO_QUANT_DP` | 2 | decimal places for distance_pct / distance_atr / emitted ratios | APPROVED |

## Decisions

- **D-21-01**: Persistence: Tier 1 output is computed on demand and never persisted. It is a pure function of ohlcv, adj_factor, the calendar and pivots; a stored copy would go stale on every adj_factor recompute (Phase 20 D-07, no dual-write). [APPROVED 2026-10-07]
- **D-21-02**: Sideways: no BOS or CHoCH fires while the trend is sideways or insufficient_data. Range breaks are covered by the zone breakout rules (BRK-*). [APPROVED 2026-10-07]
- **D-21-03**: Retest: included as an optional event field (BRK-07). It never changes the event status. [APPROVED 2026-10-07]
- **D-21-04**: Failed-breakout boundary: Phase 21 `failed` covers only the follow-through window and is terminal. Each event carries its zone range, zone sources and the trend at the trigger bar (BRK-08), so Phase 23 (TA-17) can link failures to level and structure state. Invalidation after the window, and volume or momentum qualification, belong to Phase 23. [APPROVED 2026-10-07]
- **D-21-05**: Swing labelling: swings are compared per kind (no forced alternation). Trend uses the latest labelled high and latest labelled low only. [APPROVED 2026-10-07]
- **D-21-06**: Breaks: breaks are close-based, and a level is consumed once. [APPROVED 2026-10-07]
- **D-21-07**: Strength: an ordinal built from a decomposable integer points breakdown. No pseudo-probability. [APPROVED 2026-10-07]
- **D-21-08**: Policy doc: this file, `policy/ta-structure.md`. The `read_policy` PolicyName wiring is Phase 25. [APPROVED 2026-10-07]
- **D-21-09**: Params: constants live in `engine/ta/params.py`, are mirrored in the parameter table and parity-tested. Any edit bumps `TA_ENGINE_VER`. [APPROVED 2026-10-07]
- **D-21-10**: Availability gate: a swing is known at bar t iff `confirmed_date <= closed_on(t)`, the same `<=` as `confirmed_as_of`, so the trend used for breaks at the last bar equals the reported trend. Because fractals are strict, the confirming bar cannot close beyond the pivot it confirms, so no break is lost. [APPROVED 2026-10-07]
- **D-21-11**: D-03 allowlist: the allowlist does not grow. Ordering goes through `pivots.swing_order`, and labelled swings are built with `LabeledSwing.from_pivot`. Downstream code uses `formed_on` for identity and ordering only. [APPROVED 2026-10-07]
- **D-21-12**: Level lookback: zones use pivots confirmed within the last LEVEL_LOOKBACK_BARS_{DAILY,WEEKLY,MONTHLY} bars, bounding compute and keeping stale multi-year levels out. [APPROVED 2026-10-07]
- **D-21-13**: Broken levels: `broken_level` is a source tag added to an existing zone (ZONE-09), not a separately clustered candidate, because the broken edge already belongs to that zone. [APPROVED 2026-10-07]
- **D-21-14**: Version: TA_ENGINE_VER moves 1.0.0 to 1.1.0 in plan 21-08 (minor: outputs added). Re-stamping the live ta_pivots rows is an operator step in plan 21-10. [APPROVED 2026-10-07]
- **D-21-15**: Excluded level sources: round-number and volume-profile levels are excluded (no data-backed rule). The operator confirms this in 21-10. [APPROVED 2026-10-07]
- **D-21-16**: Known limitations are documented and not mitigated; see the next section. [APPROVED 2026-10-07]
- **D-21-17**: Trigger de-bounce (operator veto of BRK-01, 2026-10-07): a zone re-arms by price state (BRK-09), not by a bar counter. Zones are rebuilt from data through bar t-1 on every bar, so no stable zone identity exists for an N-bar cooldown; the hysteresis reads only closes and the current band, so it is stateless and future-invariant. Crossing distance is the zone width plus REARM_MARGIN_ATR times ATR14. Planning-time daily trigger-bar share BBCA/BBRI/CBDK: 42.4/42.5/31.8% at 1.1.0, 18.6/19.5/13.6% with BRK-09 and BRK-10 at margin 0.5. [APPROVED 2026-10-07]
- **D-21-18**: Same-bar collapse (BRK-10): one event per timeframe per bar. A bar cannot trigger both directions, and several zones crossed by one bar are one move (live 2026-09-10: two breakdowns against 6450-6550 and 6613-6686). The kept zone is the one price left; the outermost zone was rejected because its edge sits nearest the close and systematically downgrades the widest-range bars (planning-time BBCA daily confirmed: 22 innermost vs 13 outermost). Only the kept zone gains broken_level under ZONE-09. [APPROVED 2026-10-07]

## Known limitations

- ATR spanning the April 2025 ARA/ARB band change blends regimes (no price_band table exists).
- Adjusted prices sit off the tick grid, so the zone floor is a percent of price, not ticks.
- Monthly trend is often insufficient_data on short histories (planning-time measurement: CBDK monthly has 2 highs and 3 lows over 19 bars; BBCA 6 and 7 over 57; replay BBCA 1 monthly pivot over 12 bars).

## Out of scope

- Chart patterns (Phase 22).
- Volume, divergence, failed-breakout linkage and momentum conflicts (Phase 23).
- Setups and scenarios (Phase 24).
- A2 and MCP exposure (Phase 25).

## Operator sign-off

2026-10-07, option `veto-rule`: all rules, decisions and parameters are APPROVED except the following, which stay ASSUMED pending gap closure:

- **BRK-01 (vetoed):** trigger de-bounce wanted, one trigger per zone per crossing instead of every re-cross. Measured trigger rate was 32-43% of daily bars (see 21-TIER1-MEASUREMENTS.md).
- **D-21-04** and the parameters `BREAKOUT_VOL_RATIO_MIN`, `BREAKOUT_DIST_ATR_MIN`, `FOLLOW_THROUGH_BARS`, `RETEST_WINDOW_BARS`: their calibration depends on the BRK-01 trigger set and is re-reviewed after the gap-closure plan.
- **Gap closure 21-11 (2026-10-07):** BRK-01 amended to require an armed zone; BRK-09, BRK-10, REARM_MARGIN_ATR, D-21-17 and D-21-18 added, ASSUMED pending the 21-12 re-review. TA_ENGINE_VER 1.1.0 -> 1.1.1.
- **Re-review 21-12 (2026-10-07), option approve-all:** BRK-01 (amended), BRK-09, BRK-10, D-21-04, D-21-17, D-21-18 and the parameters BREAKOUT_VOL_RATIO_MIN, BREAKOUT_DIST_ATR_MIN, FOLLOW_THROUGH_BARS, RETEST_WINDOW_BARS, REARM_MARGIN_ATR APPROVED; CLUSTER_WIDTH_ATR re-confirmed. The BRK-01 veto is closed.
