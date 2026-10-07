# Phase 21 Tier 1 firing-rate measurements

Generated: 2026-10-07
TA_ENGINE_VER: 1.1.1
Alignment sampling: every 5-th of the last 250 daily dates.

Fixture windows:
- BBCA: 2021-12-01 to 2026-09-10 (1141 daily bars)
- BBRI: 2021-12-01 to 2026-09-10 (1141 daily bars)
- CBDK: 2025-01-13 to 2026-09-10 (390 daily bars)

Parameters (sign-off status lives in policy/ta-structure.md):

| Parameter | Value |
|-----------|-------|
| `ATR_PERIOD` | 14 |
| `VOLUME_MA_PERIOD` | 20 |
| `SMA_LONG_PERIOD` | 200 |
| `EQUAL_TOL_ATR` | 0.10 |
| `MIN_SWINGS_PER_KIND` | 2 |
| `LEVEL_LOOKBACK_BARS_DAILY` | 250 |
| `LEVEL_LOOKBACK_BARS_WEEKLY` | 104 |
| `LEVEL_LOOKBACK_BARS_MONTHLY` | 60 |
| `CLUSTER_WIDTH_ATR` | 0.75 |
| `SINGLE_SOURCE_HALF_BAND_ATR` | 0.25 |
| `MIN_ZONE_HALF_WIDTH_PCT` | 0.25 |
| `TOUCH_COOLDOWN_BARS` | 3 |
| `STRENGTH_TOUCH_CAP` | 4 |
| `STRENGTH_SOURCE_CAP` | 2 |
| `STRENGTH_RECENT_BARS` | 20 |
| `STRENGTH_MODERATE_MIN` | 3 |
| `STRENGTH_STRONG_MIN` | 5 |
| `MAX_ZONES_PER_SIDE` | 3 |
| `BREAKOUT_VOL_RATIO_MIN` | 1.5 |
| `BREAKOUT_DIST_ATR_MIN` | 0.5 |
| `FOLLOW_THROUGH_BARS` | 3 |
| `RETEST_WINDOW_BARS` | 10 |
| `REARM_MARGIN_ATR` | 0.5 |
| `MTF_NEAR_ATR` | 2.0 |
| `MAX_SWINGS_REPORTED` | 6 |
| `MAX_STRUCTURE_EVENTS_REPORTED` | 3 |
| `MAX_BREAKOUTS_REPORTED` | 3 |
| `PRICE_QUANT_DP` | 4 |
| `RATIO_QUANT_DP` | 2 |

## Structure

Trend share is bullish / bearish / sideways / insufficient over the last 250 bars of each timeframe.

| Ticker | TF | Bars | Swings by label | Final trend | BOS | CHoCH | Trend share |
|--------|----|------|-----------------|-------------|-----|-------|-------------|
| BBCA | daily | 1141 | EH=7, EL=3, HH=50, HL=53, LH=56, LL=54, unlabelled=2 | bullish | 30 | 23 | 26.8% / 42.0% / 31.2% / 0.0% |
| BBCA | weekly | 245 | EL=2, HH=11, HL=14, LH=13, LL=16, unlabelled=2 | bullish | 10 | 4 | 20.8% / 36.7% / 33.1% / 9.4% |
| BBCA | monthly | 57 | EH=1, EL=1, HH=3, HL=3, LH=1, LL=2, unlabelled=2 | bearish | 0 | 1 | 35.1% / 10.5% / 28.1% / 26.3% |
| BBRI | daily | 1141 | EH=10, EL=8, HH=58, HL=51, LH=66, LL=63, unlabelled=2 | bullish | 30 | 33 | 25.6% / 26.4% / 48.0% / 0.0% |
| BBRI | weekly | 245 | EH=1, EL=1, HH=15, HL=15, LH=14, LL=14, unlabelled=2 | sideways | 9 | 7 | 29.4% / 24.5% / 39.2% / 6.9% |
| BBRI | monthly | 57 | HH=2, HL=3, LH=3, LL=5, unlabelled=2 | bearish | 3 | 1 | 29.8% / 33.3% / 10.5% / 26.3% |
| CBDK | daily | 390 | EL=2, HH=16, HL=23, LH=27, LL=22, unlabelled=2 | bullish | 13 | 5 | 30.8% / 24.0% / 45.2% / 0.0% |
| CBDK | weekly | 85 | EL=1, HH=4, HL=2, LH=4, LL=5, unlabelled=2 | bullish | 0 | 1 | 11.8% / 23.5% / 45.9% / 18.8% |
| CBDK | monthly | 19 | HH=1, HL=1, LL=1, unlabelled=2 | sideways | 0 | 1 | 31.6% / 0.0% / 5.3% / 63.2% |

## Zones

Bands are at the last bar, uncapped; reported is after the per-side cap. Width is in ATR14 units.

| Ticker | TF | Bands | Reported | Median width (ATR) | Max width (ATR) | Median touches |
|--------|----|-------|----------|--------------------|-----------------|----------------|
| BBCA | daily | 18 | 7 | 0.50 | 0.65 | 5.00 |
| BBCA | weekly | 10 | 6 | 0.52 | 0.73 | 3.00 |
| BBCA | monthly | 6 | 4 | 0.58 | 0.74 | 3.00 |
| BBRI | daily | 22 | 6 | 0.50 | 0.68 | 5.00 |
| BBRI | weekly | 12 | 6 | 0.50 | 0.73 | 3.50 |
| BBRI | monthly | 7 | 4 | 0.50 | 0.69 | 1.50 |
| CBDK | daily | 30 | 6 | 0.50 | 0.73 | 6.00 |
| CBDK | weekly | 10 | 5 | 0.50 | 0.70 | 4.00 |
| CBDK | monthly | 4 | 4 | 0.50 | 0.50 | 1.00 |

## Breakouts

| Ticker | TF | Triggers | Per 100 bars | Bars with a trigger | Status | Retest |
|--------|----|----------|--------------|---------------------|--------|--------|
| BBCA | daily | 212 | 18.6 | 18.6% | confirmed=22, developing=1, failed=121, weak=68 | none=37, not_applicable=122, tested_failed=26, tested_held=27 |
| BBCA | weekly | 38 | 15.5 | 15.5% | confirmed=1, developing=1, failed=22, weak=14 | none=6, not_applicable=23, tested_failed=6, tested_held=3 |
| BBCA | monthly | 5 | 8.8 | 8.8% | failed=4, weak=1 | not_applicable=4, pending=1 |
| BBRI | daily | 223 | 19.5 | 19.5% | confirmed=34, failed=111, weak=78 | none=46, not_applicable=111, pending=1, tested_failed=40, tested_held=25 |
| BBRI | weekly | 48 | 19.6 | 19.6% | confirmed=5, developing=2, failed=23, weak=18 | none=7, not_applicable=25, tested_failed=10, tested_held=6 |
| BBRI | monthly | 7 | 12.3 | 12.3% | failed=4, weak=3 | not_applicable=4, pending=2, tested_failed=1 |
| CBDK | daily | 53 | 13.6 | 13.6% | confirmed=9, developing=1, failed=23, weak=20 | none=14, not_applicable=24, tested_failed=8, tested_held=7 |
| CBDK | weekly | 7 | 8.2 | 8.2% | confirmed=1, failed=2, weak=4 | none=3, not_applicable=2, tested_failed=2 |
| CBDK | monthly | 0 | 0.0 | 0.0% | none | none |

## Alignment

| Ticker | Sampled dates | Label distribution |
|--------|---------------|--------------------|
| BBCA | 50 | bearish_short_term_with_higher_timeframe_support=4 (8.0%), daily_counter_trend_to_higher_timeframe=8 (16.0%), mixed=38 (76.0%) |
| BBRI | 50 | aligned_bearish=5 (10.0%), bearish_short_term_with_higher_timeframe_support=1 (2.0%), daily_counter_trend_to_higher_timeframe=11 (22.0%), mixed=33 (66.0%) |
| CBDK | 50 | bullish_short_term_with_higher_timeframe_resistance=4 (8.0%), daily_counter_trend_to_higher_timeframe=5 (10.0%), mixed=41 (82.0%) |

## Flags

None

## Sensitivity

Each row changes exactly one parameter and holds the rest at the params.py values.

| Parameter | Value | TF | Triggers | Bars with a trigger | Confirmed/weak/failed/developing | Failed % of resolved | Retest held/failed/none/pending | Multi-member bands / bands at last bar |
|-----------|-------|----|----------|---------------------|----------------------------------|----------------------|---------------------------------|-----------------------------------------|
| `REARM_MARGIN_ATR` | 0.25 | daily | 557 | 20.8% | 70/186/299/2 | 53.9% | 60/82/113/1 | 53 / 70 |
| `REARM_MARGIN_ATR` | 0.25 | weekly | 105 | 18.3% | 10/38/54/3 | 52.9% | 10/19/19/0 | 21 / 32 |
| `REARM_MARGIN_ATR` | 0.5 (current) | daily | 488 | 18.3% | 65/166/255/2 | 52.5% | 59/74/97/1 | 53 / 70 |
| `REARM_MARGIN_ATR` | 0.5 (current) | weekly | 93 | 16.2% | 7/36/47/3 | 52.2% | 9/18/16/0 | 21 / 32 |
| `REARM_MARGIN_ATR` | 1.0 | daily | 385 | 14.4% | 60/122/202/1 | 52.6% | 46/63/72/1 | 53 / 70 |
| `REARM_MARGIN_ATR` | 1.0 | weekly | 74 | 12.9% | 7/25/39/3 | 54.9% | 7/12/13/0 | 21 / 32 |
| `BREAKOUT_VOL_RATIO_MIN` | 1.2 | daily | 488 | 18.3% | 90/141/255/2 | 52.5% | 59/74/97/1 | 53 / 70 |
| `BREAKOUT_VOL_RATIO_MIN` | 1.2 | weekly | 93 | 16.2% | 13/30/47/3 | 52.2% | 9/18/16/0 | 21 / 32 |
| `BREAKOUT_VOL_RATIO_MIN` | 1.5 (current) | daily | 488 | 18.3% | 65/166/255/2 | 52.5% | 59/74/97/1 | 53 / 70 |
| `BREAKOUT_VOL_RATIO_MIN` | 1.5 (current) | weekly | 93 | 16.2% | 7/36/47/3 | 52.2% | 9/18/16/0 | 21 / 32 |
| `BREAKOUT_VOL_RATIO_MIN` | 2.0 | daily | 488 | 18.3% | 38/193/255/2 | 52.5% | 59/74/97/1 | 53 / 70 |
| `BREAKOUT_VOL_RATIO_MIN` | 2.0 | weekly | 93 | 16.2% | 3/40/47/3 | 52.2% | 9/18/16/0 | 21 / 32 |
| `BREAKOUT_DIST_ATR_MIN` | 0.25 | daily | 488 | 18.3% | 79/152/255/2 | 52.5% | 59/74/97/1 | 53 / 70 |
| `BREAKOUT_DIST_ATR_MIN` | 0.25 | weekly | 93 | 16.2% | 10/33/47/3 | 52.2% | 9/18/16/0 | 21 / 32 |
| `BREAKOUT_DIST_ATR_MIN` | 0.5 (current) | daily | 488 | 18.3% | 65/166/255/2 | 52.5% | 59/74/97/1 | 53 / 70 |
| `BREAKOUT_DIST_ATR_MIN` | 0.5 (current) | weekly | 93 | 16.2% | 7/36/47/3 | 52.2% | 9/18/16/0 | 21 / 32 |
| `BREAKOUT_DIST_ATR_MIN` | 1.0 | daily | 488 | 18.3% | 39/192/255/2 | 52.5% | 59/74/97/1 | 53 / 70 |
| `BREAKOUT_DIST_ATR_MIN` | 1.0 | weekly | 93 | 16.2% | 4/39/47/3 | 52.2% | 9/18/16/0 | 21 / 32 |
| `FOLLOW_THROUGH_BARS` | 2 | daily | 488 | 18.3% | 73/195/218/2 | 44.9% | 79/91/97/1 | 53 / 70 |
| `FOLLOW_THROUGH_BARS` | 2 | weekly | 93 | 16.2% | 8/41/42/2 | 46.2% | 14/19/15/1 | 21 / 32 |
| `FOLLOW_THROUGH_BARS` | 3 (current) | daily | 488 | 18.3% | 65/166/255/2 | 52.5% | 59/74/97/1 | 53 / 70 |
| `FOLLOW_THROUGH_BARS` | 3 (current) | weekly | 93 | 16.2% | 7/36/47/3 | 52.2% | 9/18/16/0 | 21 / 32 |
| `FOLLOW_THROUGH_BARS` | 5 | daily | 488 | 18.3% | 54/128/304/2 | 62.6% | 40/47/94/1 | 53 / 70 |
| `FOLLOW_THROUGH_BARS` | 5 | weekly | 93 | 16.2% | 5/29/56/3 | 62.2% | 3/14/17/0 | 21 / 32 |
| `RETEST_WINDOW_BARS` | 5 | daily | 488 | 18.3% | 65/166/255/2 | 52.5% | 48/60/122/1 | 53 / 70 |
| `RETEST_WINDOW_BARS` | 5 | weekly | 93 | 16.2% | 7/36/47/3 | 52.2% | 8/15/20/0 | 21 / 32 |
| `RETEST_WINDOW_BARS` | 10 (current) | daily | 488 | 18.3% | 65/166/255/2 | 52.5% | 59/74/97/1 | 53 / 70 |
| `RETEST_WINDOW_BARS` | 10 (current) | weekly | 93 | 16.2% | 7/36/47/3 | 52.2% | 9/18/16/0 | 21 / 32 |
| `RETEST_WINDOW_BARS` | 20 | daily | 488 | 18.3% | 65/166/255/2 | 52.5% | 66/85/79/1 | 53 / 70 |
| `RETEST_WINDOW_BARS` | 20 | weekly | 93 | 16.2% | 7/36/47/3 | 52.2% | 14/19/9/1 | 21 / 32 |
| `CLUSTER_WIDTH_ATR` | 0.75 (current) | daily | 488 | 18.3% | 65/166/255/2 | 52.5% | 59/74/97/1 | 53 / 70 |
| `CLUSTER_WIDTH_ATR` | 0.75 (current) | weekly | 93 | 16.2% | 7/36/47/3 | 52.2% | 9/18/16/0 | 21 / 32 |
| `CLUSTER_WIDTH_ATR` | 1.0 | daily | 396 | 14.8% | 55/124/215/2 | 54.6% | 44/57/77/1 | 49 / 55 |
| `CLUSTER_WIDTH_ATR` | 1.0 | weekly | 73 | 12.7% | 5/30/36/2 | 50.7% | 7/14/14/0 | 19 / 30 |
| `CLUSTER_WIDTH_ATR` | 1.25 | daily | 316 | 11.8% | 44/113/158/1 | 50.2% | 41/49/66/1 | 45 / 48 |
| `CLUSTER_WIDTH_ATR` | 1.25 | weekly | 58 | 10.1% | 6/20/30/2 | 53.6% | 3/11/12/0 | 21 / 26 |
