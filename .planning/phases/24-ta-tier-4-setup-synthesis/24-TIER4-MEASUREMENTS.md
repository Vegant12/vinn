# Phase 24 Tier 4 firing-rate measurements

Generated: 2026-09-10
TA_ENGINE_VER: 1.6.0
Sampled as-of dates are every 5th of the last 250 daily dates.

Fixture windows:
- BBCA: 2021-12-01 to 2026-09-10 (1141 daily bars)
- BBRI: 2021-12-01 to 2026-09-10 (1141 daily bars)
- CBDK: 2025-01-13 to 2026-09-10 (390 daily bars)

Parameters (sign-off status lives in policy/ta-setups.md):

| Parameter | Value |
|-----------|-------|
| `SETUP_LIVE_BARS` | 10 |
| `FOLLOW_THROUGH_BARS` | 3 |
| `RETEST_WINDOW_BARS` | 10 |
| `MTF_NEAR_ATR` | 2.0 |
| `BREAKOUT_VOL_RATIO_MIN` | 1.5 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 10 |
| `MOMENTUM_SLOPE_BARS_DAILY` | 3 |

## Setups

Share of sampled as-of dates (every 5th of the last 250 daily dates) on which the setup type is active and on which it is the primary setup (SET-08).

| Ticker | Setup type | Active share | Primary share |
|--------|------------|--------------|---------------|
| BBCA | failed_breakout | 24.0% | 24.0% |
| BBCA | failed_breakdown | 42.0% | 34.0% |
| BBCA | bullish_reversal | 10.0% | 2.0% |
| BBCA | bearish_reversal | 4.0% | 2.0% |
| BBCA | bullish_breakout | 28.0% | 8.0% |
| BBCA | bearish_breakdown | 38.0% | 16.0% |
| BBCA | pullback_bullish_trend | 24.0% | 4.0% |
| BBCA | pullback_bearish_trend | 32.0% | 8.0% |
| BBCA | trend_continuation | 26.0% | 0.0% |
| BBCA | range_bound | 30.0% | 2.0% |
| BBCA | any setup | 100.0% | n/a |
| BBCA | no setup | 0.0% | n/a |
| BBRI | failed_breakout | 46.0% | 46.0% |
| BBRI | failed_breakdown | 46.0% | 34.0% |
| BBRI | bullish_reversal | 10.0% | 0.0% |
| BBRI | bearish_reversal | 22.0% | 2.0% |
| BBRI | bullish_breakout | 44.0% | 14.0% |
| BBRI | bearish_breakdown | 42.0% | 4.0% |
| BBRI | pullback_bullish_trend | 20.0% | 0.0% |
| BBRI | pullback_bearish_trend | 20.0% | 0.0% |
| BBRI | trend_continuation | 20.0% | 0.0% |
| BBRI | range_bound | 46.0% | 0.0% |
| BBRI | any setup | 100.0% | n/a |
| BBRI | no setup | 0.0% | n/a |
| CBDK | failed_breakout | 30.0% | 30.0% |
| CBDK | failed_breakdown | 26.0% | 16.0% |
| CBDK | bullish_reversal | 8.0% | 2.0% |
| CBDK | bearish_reversal | 8.0% | 4.0% |
| CBDK | bullish_breakout | 28.0% | 18.0% |
| CBDK | bearish_breakdown | 42.0% | 24.0% |
| CBDK | pullback_bullish_trend | 26.0% | 0.0% |
| CBDK | pullback_bearish_trend | 24.0% | 2.0% |
| CBDK | trend_continuation | 22.0% | 0.0% |
| CBDK | range_bound | 36.0% | 4.0% |
| CBDK | any setup | 100.0% | n/a |
| CBDK | no setup | 0.0% | n/a |

## Zones

Over every active occurrence at the sampled dates: availability of the entry zone, invalidation zone and next_level target, presence and availability of the measured_move target, presence of zone_distance_ratio, and the reason codes of unavailable invalidation and target zones and of an unavailable zone_distance_ratio (zone_distance_ratio_reason).

| Ticker | Setup type | Occurrences | Entry available | Invalidation available | next_level available | measured_move present | measured_move available | Ratio present | Unavailable reasons |
|--------|------------|-------------|-----------------|------------------------|----------------------|-----------------------|-------------------------|---------------|---------------------|
| BBCA | failed_breakout | 12 | 0.0% | 100.0% | 100.0% | 0.0% | 0.0% | 50.0% | zone_distance_ratio:close_inside_invalidation_zone=6 |
| BBCA | failed_breakdown | 21 | 0.0% | 100.0% | 100.0% | 0.0% | 0.0% | 61.9% | zone_distance_ratio:close_inside_invalidation_zone=8 |
| BBCA | bullish_reversal | 5 | 0.0% | 100.0% | 100.0% | 0.0% | 0.0% | 80.0% | zone_distance_ratio:close_inside_invalidation_zone=1 |
| BBCA | bearish_reversal | 2 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | invalidation_zone:no_zone_at_level=2, target_zone:no_invalidation=2, zone_distance_ratio:no_invalidation=2 |
| BBCA | bullish_breakout | 14 | 0.0% | 100.0% | 100.0% | 7.1% | 0.0% | 100.0% | target_zone:no_zone_at_projection=1 |
| BBCA | bearish_breakdown | 19 | 0.0% | 100.0% | 94.7% | 5.3% | 0.0% | 94.7% | target_zone:no_zone_at_projection=1, target_zone:no_zone_beyond_price=1, zone_distance_ratio:no_zone_beyond_price=1 |
| BBCA | pullback_bullish_trend | 12 | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% | 41.7% | zone_distance_ratio:close_inside_invalidation_zone=7 |
| BBCA | pullback_bearish_trend | 16 | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% | 43.8% | zone_distance_ratio:close_inside_invalidation_zone=9 |
| BBCA | trend_continuation | 13 | 0.0% | 92.3% | 84.6% | 15.4% | 0.0% | 69.2% | invalidation_zone:no_zone_at_level=1, target_zone:no_invalidation=1, target_zone:no_zone_at_projection=2, target_zone:no_zone_beyond_price=1, zone_distance_ratio:close_inside_invalidation_zone=2, zone_distance_ratio:no_invalidation=1, zone_distance_ratio:no_zone_beyond_price=1 |
| BBCA | range_bound | 15 | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% | target_zone:not_defined_for_setup=15, zone_distance_ratio:close_inside_invalidation_zone=15 |
| BBRI | failed_breakout | 23 | 0.0% | 100.0% | 91.3% | 0.0% | 0.0% | 56.5% | target_zone:no_zone_beyond_price=2, zone_distance_ratio:close_inside_invalidation_zone=8, zone_distance_ratio:no_zone_beyond_price=2 |
| BBRI | failed_breakdown | 23 | 0.0% | 100.0% | 100.0% | 0.0% | 0.0% | 47.8% | zone_distance_ratio:close_inside_invalidation_zone=12 |
| BBRI | bullish_reversal | 5 | 0.0% | 80.0% | 80.0% | 0.0% | 0.0% | 80.0% | invalidation_zone:no_zone_at_level=1, target_zone:no_invalidation=1, zone_distance_ratio:no_invalidation=1 |
| BBRI | bearish_reversal | 11 | 0.0% | 45.5% | 45.5% | 0.0% | 0.0% | 45.5% | invalidation_zone:no_zone_at_level=6, target_zone:no_invalidation=6, zone_distance_ratio:no_invalidation=6 |
| BBRI | bullish_breakout | 22 | 0.0% | 100.0% | 100.0% | 0.0% | 0.0% | 100.0% | none |
| BBRI | bearish_breakdown | 21 | 0.0% | 100.0% | 85.7% | 0.0% | 0.0% | 85.7% | target_zone:no_zone_beyond_price=3, zone_distance_ratio:no_zone_beyond_price=3 |
| BBRI | pullback_bullish_trend | 10 | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% | 30.0% | zone_distance_ratio:close_inside_invalidation_zone=7 |
| BBRI | pullback_bearish_trend | 10 | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% | 40.0% | zone_distance_ratio:close_inside_invalidation_zone=6 |
| BBRI | trend_continuation | 10 | 0.0% | 70.0% | 60.0% | 0.0% | 0.0% | 50.0% | invalidation_zone:no_zone_at_level=3, target_zone:no_invalidation=3, target_zone:no_zone_beyond_price=1, zone_distance_ratio:close_inside_invalidation_zone=1, zone_distance_ratio:no_invalidation=3, zone_distance_ratio:no_zone_beyond_price=1 |
| BBRI | range_bound | 23 | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% | target_zone:not_defined_for_setup=23, zone_distance_ratio:close_inside_invalidation_zone=23 |
| CBDK | failed_breakout | 15 | 0.0% | 100.0% | 100.0% | 0.0% | 0.0% | 46.7% | zone_distance_ratio:close_inside_invalidation_zone=8 |
| CBDK | failed_breakdown | 13 | 0.0% | 100.0% | 100.0% | 0.0% | 0.0% | 38.5% | zone_distance_ratio:close_inside_invalidation_zone=8 |
| CBDK | bullish_reversal | 4 | 0.0% | 100.0% | 100.0% | 50.0% | 25.0% | 100.0% | target_zone:no_zone_at_projection=1 |
| CBDK | bearish_reversal | 4 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | invalidation_zone:no_zone_at_level=4, target_zone:no_invalidation=4, zone_distance_ratio:no_invalidation=4 |
| CBDK | bullish_breakout | 14 | 0.0% | 100.0% | 100.0% | 14.3% | 7.1% | 100.0% | target_zone:no_zone_at_projection=1 |
| CBDK | bearish_breakdown | 21 | 0.0% | 100.0% | 95.2% | 4.8% | 4.8% | 95.2% | target_zone:no_zone_beyond_price=1, zone_distance_ratio:no_zone_beyond_price=1 |
| CBDK | pullback_bullish_trend | 13 | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% | 53.8% | zone_distance_ratio:close_inside_invalidation_zone=6 |
| CBDK | pullback_bearish_trend | 12 | 100.0% | 100.0% | 100.0% | 0.0% | 0.0% | 58.3% | zone_distance_ratio:close_inside_invalidation_zone=5 |
| CBDK | trend_continuation | 11 | 0.0% | 54.5% | 54.5% | 9.1% | 0.0% | 54.5% | invalidation_zone:no_zone_at_level=5, target_zone:no_invalidation=5, target_zone:no_zone_at_projection=1, zone_distance_ratio:no_invalidation=5 |
| CBDK | range_bound | 18 | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% | target_zone:not_defined_for_setup=18, zone_distance_ratio:close_inside_invalidation_zone=18 |

## Scenarios

| Ticker | Side | Available share | Unavailable reasons |
|--------|------|-----------------|---------------------|
| BBCA | bullish | 100.0% | none |
| BBCA | neutral | 98.0% | no_range_zones=1 |
| BBCA | bearish | 98.0% | no_support_zone=1 |
| BBRI | bullish | 100.0% | none |
| BBRI | neutral | 94.0% | no_range_zones=3 |
| BBRI | bearish | 94.0% | no_support_zone=3 |
| CBDK | bullish | 100.0% | none |
| CBDK | neutral | 98.0% | no_range_zones=1 |
| CBDK | bearish | 98.0% | no_support_zone=1 |

## Components

| Ticker | Component | Reading counts |
|--------|-----------|----------------|
| BBCA | trend_structure | bearish=21, bullish=14, neutral=15 |
| BBCA | pattern | bearish=2, bullish=2, neutral=46 |
| BBCA | volume_confirmation | bearish=17, bullish=7, neutral=21, unavailable=5 |
| BBCA | momentum | bearish=12, bullish=10, neutral=28 |
| BBCA | support_resistance | bearish=1, bullish=2, mixed=47 |
| BBCA | divergence | bullish=4, neutral=46 |
| BBCA | multi_timeframe_alignment | mixed=50 |
| BBCA | conflicts | listed=22, none_listed=28 |
| BBRI | trend_structure | bearish=13, bullish=12, neutral=25 |
| BBRI | pattern | bullish=1, neutral=49 |
| BBRI | volume_confirmation | bearish=6, bullish=8, mixed=1, neutral=31, unavailable=4 |
| BBRI | momentum | bearish=14, bullish=16, neutral=20 |
| BBRI | support_resistance | bearish=2, mixed=48 |
| BBRI | divergence | bullish=9, neutral=41 |
| BBRI | multi_timeframe_alignment | bearish=4, mixed=46 |
| BBRI | conflicts | listed=26, none_listed=24 |
| CBDK | trend_structure | bearish=14, bullish=17, neutral=19 |
| CBDK | pattern | bearish=2, bullish=10, neutral=38 |
| CBDK | volume_confirmation | bearish=7, bullish=12, mixed=3, neutral=22, unavailable=6 |
| CBDK | momentum | bearish=14, bullish=15, neutral=21 |
| CBDK | support_resistance | bearish=2, bullish=2, mixed=45, neutral=1 |
| CBDK | divergence | bearish=3, bullish=10, neutral=37 |
| CBDK | multi_timeframe_alignment | mixed=50 |
| CBDK | conflicts | listed=26, none_listed=24 |

## Flags

- none

## Sensitivity

Each row changes exactly one parameter and holds the rest at their committed values. Shares are over every 25th of the last 250 dates, summed across fixtures. MTF_NEAR_ATR also moves Tier 1 MTF-03 alignment, so it shifts Tier 4 through more than one path.

| Parameter | Value | Samples | failed_breakout | failed_breakdown | bullish_reversal | bearish_reversal | bullish_breakout | bearish_breakdown | pullback_bullish_trend | pullback_bearish_trend | trend_continuation | range_bound |
|-----------|-------|---------|---|---|---|---|---|---|---|---|---|---|
| `SETUP_LIVE_BARS` | 5 | 30 | 33.3% | 40.0% | 6.7% | 6.7% | 33.3% | 36.7% | 26.7% | 23.3% | 13.3% | 36.7% |
| `SETUP_LIVE_BARS` | 10 (current) | 30 | 33.3% | 40.0% | 13.3% | 6.7% | 33.3% | 36.7% | 26.7% | 23.3% | 30.0% | 36.7% |
| `SETUP_LIVE_BARS` | 15 | 30 | 33.3% | 40.0% | 13.3% | 6.7% | 33.3% | 36.7% | 26.7% | 23.3% | 36.7% | 36.7% |
| `MTF_NEAR_ATR` | 1.0 | 30 | 33.3% | 40.0% | 13.3% | 6.7% | 33.3% | 36.7% | 26.7% | 20.0% | 30.0% | 36.7% |
| `MTF_NEAR_ATR` | 2.0 (current) | 30 | 33.3% | 40.0% | 13.3% | 6.7% | 33.3% | 36.7% | 26.7% | 23.3% | 30.0% | 36.7% |
| `MTF_NEAR_ATR` | 3.0 | 30 | 33.3% | 40.0% | 13.3% | 6.7% | 33.3% | 36.7% | 26.7% | 23.3% | 30.0% | 36.7% |

## Reviewer notes

Written by hand after generation (24-09; updated 24-13).

### 1.5.0 (24-09)

- Setup types that fired at least once per fixture (research Open Question 4): all 10 of 10 on BBCA, BBRI and CBDK. The lowest active shares are bearish_reversal on BBCA (4.0%) and bullish_reversal on CBDK (8.0%); the highest is 46.0% (BBRI failed_breakout, failed_breakdown and range_bound), under the 50% cap.
- "any setup" is active on 100.0% of sampled dates for every fixture and "no setup" is 0.0%, so the synthesis is never vacuous. Because trend_continuation, range_bound and the failed-move setups are broad, the operator may want to judge whether 100% coverage is too permissive; it is below no flag threshold.
- Invalidation zone availability: 100% for failed_breakout, failed_breakdown, bullish_breakout, bearish_breakdown, pullback setups and range_bound on all fixtures. The weak spots are bearish_reversal (0.0% on BBCA and CBDK, 45.5% on BBRI) and trend_continuation (92.3% BBCA, 70.0% BBRI, 54.5% CBDK), all with reason no_zone_at_level; the dependent targets then read no_invalidation (ZON-04). No fixture exceeds NO_INVALIDATION_SHARE_MAX across all active setups.
- next_level target availability tracks invalidation: 100% for most types, 84.6% / 60.0% / 54.5% for trend_continuation, 45.5% for BBRI bearish_reversal, 0.0% for range_bound (not_defined_for_setup by design). measured_move is present on at most 50% of occurrences and available on at most 25% (CBDK bullish_reversal); it is rarely available, as the policy limitations section anticipates.
- zone_distance_ratio is present on 30% to 100% of occurrences (lowest for pullbacks, 100% for breakouts).
- Sensitivity: SETUP_LIVE_BARS moves only the structure-break-driven setups (bullish_reversal 6.7% to 13.3% and trend_continuation 13.3% to 36.7% from 5 to 15 bars); the rest are flat. MTF_NEAR_ATR changes only pullback_bearish_trend (20.0% at 1.0, 23.3% at 2.0 and 3.0) at the coarse step-25 sampling (30 samples), so both ASSUMED parameters are low-sensitivity except trend_continuation to SETUP_LIVE_BARS.
- IMPLAUSIBLE flags for the operator: none. `## Flags` reads `- none` at TA_ENGINE_VER 1.5.0, so there are no Accepted flag lines to add to policy/ta-setups.md.

### 1.5.0 -> 1.6.0 (24-13, review WR-01..WR-03)

- No row's "measured_move present", "measured_move available" or "Ratio present" figure changed between 1.5.0 and 1.6.0 on BBCA, BBRI or CBDK. The 1.5.0 maxima are unchanged: CBDK bullish_reversal 25.0% measured_move available, CBDK bullish_breakout 7.1%, CBDK bearish_breakdown 4.8%. The only changed column in `## Zones` is "Unavailable reasons".
- `target_zone:projection_not_beyond_price` = 0 and `target_zone:projection_zone_is_next_level` = 0 over all fixtures: the WR-01 guard never fired at the sampled dates.
- `zone_distance_ratio:<reason>` summed over the three fixtures: close_inside_invalidation_zone = 150, no_invalidation = 22, no_zone_beyond_price = 9. Every range_bound row's close_inside_invalidation_zone count equals its occurrences (BBCA 15, BBRI 23, CBDK 18).
- `## Setups`, `## Scenarios` and `## Components` are byte-identical to 1.5.0. `## Sensitivity` is also identical to 1.5.0 (no zone, ratio or measured_move differences to list).
- `## Flags` result verbatim: `- none`. No IMPLAUSIBLE line, so nothing extra for the operator in 24-14.
