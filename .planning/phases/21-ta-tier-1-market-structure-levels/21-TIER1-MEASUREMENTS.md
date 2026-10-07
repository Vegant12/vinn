# Phase 21 Tier 1 firing-rate measurements

Generated: 2026-10-07  
TA_ENGINE_VER: 1.1.0  
Alignment sampling: every 5-th of the last 250 daily dates.

Fixture windows:
- BBCA: 2021-12-01 to 2026-09-10 (1141 daily bars)
- BBRI: 2021-12-01 to 2026-09-10 (1141 daily bars)
- CBDK: 2025-01-13 to 2026-09-10 (390 daily bars)

Parameters under review (all [ASSUMED] until operator sign-off):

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
| BBCA | daily | 554 | 48.6 | 42.4% | confirmed=42, developing=2, failed=306, weak=204 | none=97, not_applicable=308, tested_failed=89, tested_held=60 |
| BBCA | weekly | 87 | 35.5 | 32.7% | confirmed=6, developing=1, failed=47, weak=33 | none=19, not_applicable=48, tested_failed=9, tested_held=11 |
| BBCA | monthly | 11 | 19.3 | 15.8% | confirmed=1, failed=5, weak=5 | none=3, not_applicable=5, pending=2, tested_held=1 |
| BBRI | daily | 554 | 48.6 | 42.5% | confirmed=66, developing=1, failed=286, weak=201 | none=126, not_applicable=287, pending=3, tested_failed=79, tested_held=59 |
| BBRI | weekly | 101 | 41.2 | 36.7% | confirmed=8, developing=2, failed=49, weak=42 | none=21, not_applicable=51, tested_failed=17, tested_held=12 |
| BBRI | monthly | 15 | 26.3 | 24.6% | failed=7, weak=8 | none=1, not_applicable=7, pending=4, tested_failed=3 |
| CBDK | daily | 143 | 36.7 | 31.8% | confirmed=20, developing=2, failed=65, weak=56 | none=37, not_applicable=67, pending=1, tested_failed=18, tested_held=20 |
| CBDK | weekly | 15 | 17.6 | 12.9% | confirmed=3, failed=6, weak=6 | none=4, not_applicable=6, tested_failed=4, tested_held=1 |
| CBDK | monthly | 0 | 0.0 | 0.0% | none | none |

## Alignment

| Ticker | Sampled dates | Label distribution |
|--------|---------------|--------------------|
| BBCA | 50 | bearish_short_term_with_higher_timeframe_support=4 (8.0%), daily_counter_trend_to_higher_timeframe=8 (16.0%), mixed=38 (76.0%) |
| BBRI | 50 | aligned_bearish=5 (10.0%), bearish_short_term_with_higher_timeframe_support=1 (2.0%), daily_counter_trend_to_higher_timeframe=11 (22.0%), mixed=33 (66.0%) |
| CBDK | 50 | bullish_short_term_with_higher_timeframe_resistance=4 (8.0%), daily_counter_trend_to_higher_timeframe=5 (10.0%), mixed=41 (82.0%) |

## Flags

- IMPLAUSIBLE: BBCA daily has a trigger on 42.4% of bars (554 triggers over 1141 bars)
- IMPLAUSIBLE: BBCA weekly has a trigger on 32.7% of bars (87 triggers over 245 bars)
- IMPLAUSIBLE: BBRI daily has a trigger on 42.5% of bars (554 triggers over 1141 bars)
- IMPLAUSIBLE: BBRI weekly has a trigger on 36.7% of bars (101 triggers over 245 bars)
- IMPLAUSIBLE: BBRI monthly has a trigger on 24.6% of bars (15 triggers over 57 bars)
- IMPLAUSIBLE: CBDK daily has a trigger on 31.8% of bars (143 triggers over 390 bars)
