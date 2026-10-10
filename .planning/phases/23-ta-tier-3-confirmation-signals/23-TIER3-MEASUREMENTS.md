# Phase 23 Tier 3 firing-rate measurements

Generated: 2026-09-10
TA_ENGINE_VER: 1.4.2
Sampled as-of dates are every 5th of the last 250 daily dates; divergence, failure and distribution figures use full history.

Fixture windows:
- BBCA: 2021-12-01 to 2026-09-10 (1141 daily bars)
- BBRI: 2021-12-01 to 2026-09-10 (1141 daily bars)
- CBDK: 2025-01-13 to 2026-09-10 (390 daily bars)

Parameters (sign-off status lives in policy/ta-confirmation.md):

| Parameter | Value |
|-----------|-------|
| `RSI_PERIOD` | 14 |
| `MACD_FAST_PERIOD` | 12 |
| `MACD_SLOW_PERIOD` | 26 |
| `MACD_SIGNAL_PERIOD` | 9 |
| `MOMENTUM_SLOPE_BARS_DAILY` | 3 |
| `MOMENTUM_SLOPE_BARS_WEEKLY` | 3 |
| `MOMENTUM_SLOPE_BARS_MONTHLY` | 2 |
| `VOL_OBV_BARS_DAILY` | 10 |
| `VOL_OBV_BARS_WEEKLY` | 4 |
| `VOL_OBV_BARS_MONTHLY` | 3 |
| `TREND_VOLUME_BARS_DAILY` | 20 |
| `TREND_VOLUME_BARS_WEEKLY` | 10 |
| `TREND_VOLUME_BARS_MONTHLY` | 6 |
| `EXHAUST_VOL_RATIO_MIN` | 3.0 |
| `EXHAUST_RANGE_ATR_MIN` | 1.5 |
| `VOL_REPORT_BARS_DAILY` | 20 |
| `VOL_REPORT_BARS_WEEKLY` | 8 |
| `VOL_REPORT_BARS_MONTHLY` | 4 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.8 |
| `CONTRACTION_BARS_DAILY` | 20 |
| `CONTRACTION_BARS_WEEKLY` | 10 |
| `CONTRACTION_BARS_MONTHLY` | 6 |
| `DIV_MIN_SPAN_BARS_DAILY` | 5 |
| `DIV_MIN_SPAN_BARS_WEEKLY` | 3 |
| `DIV_MIN_SPAN_BARS_MONTHLY` | 2 |
| `DIV_MAX_SPAN_BARS_DAILY` | 130 |
| `DIV_MAX_SPAN_BARS_WEEKLY` | 52 |
| `DIV_MAX_SPAN_BARS_MONTHLY` | 24 |
| `DIV_PRICE_MIN_ATR` | 0.10 |
| `DIV_RSI_MIN_DELTA` | 3.0 |
| `DIV_MACD_MIN_DELTA_ATR` | 0.10 |
| `DIV_MAX_AGE_BARS_DAILY` | 60 |
| `DIV_MAX_AGE_BARS_WEEKLY` | 26 |
| `DIV_MAX_AGE_BARS_MONTHLY` | 12 |
| `MAX_DIVERGENCES_REPORTED` | 4 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 10 |
| `DIV_CONFIRMED_LIVE_BARS_WEEKLY` | 4 |
| `DIV_CONFIRMED_LIVE_BARS_MONTHLY` | 3 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 10 |
| `FAIL_LATE_WINDOW_BARS_WEEKLY` | 4 |
| `FAIL_LATE_WINDOW_BARS_MONTHLY` | 3 |
| `MAX_FAILURES_REPORTED` | 3 |
| `EXTENSION_SMA200_PCT` | 25 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 10 |
| `FAILED_MOVE_LIVE_BARS_WEEKLY` | 4 |
| `FAILED_MOVE_LIVE_BARS_MONTHLY` | 3 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.0 |

## Divergence anchors

Full-history divergence counts with settled anchors (as shipped) against raw-pivot anchors (consecutive same-kind raw swings, known on confirmed_date).

| Ticker | TF | Indicator | Settled-anchor divergences | Raw-pivot divergences |
|--------|----|-----------|----------------------------|-----------------------|
| BBCA | daily | rsi | 8 | 11 |
| BBCA | daily | macd | 4 | 10 |
| BBCA | weekly | rsi | 1 | 3 |
| BBCA | weekly | macd | 2 | 1 |
| BBCA | monthly | rsi | 0 | 1 |
| BBCA | monthly | macd | 0 | 0 |
| BBRI | daily | rsi | 2 | 7 |
| BBRI | daily | macd | 2 | 8 |
| BBRI | weekly | rsi | 3 | 6 |
| BBRI | weekly | macd | 2 | 3 |
| BBRI | monthly | rsi | 0 | 1 |
| BBRI | monthly | macd | 0 | 0 |
| CBDK | daily | rsi | 1 | 1 |
| CBDK | daily | macd | 2 | 4 |
| CBDK | weekly | rsi | 0 | 1 |
| CBDK | weekly | macd | 0 | 2 |
| CBDK | monthly | rsi | 0 | 0 |
| CBDK | monthly | macd | 0 | 0 |

Span of consecutive same-kind settled pairs (pivot bars apart).

| Ticker | TF | Pairs | Median span | Max span | Share above DIV_MAX_SPAN_BARS |
|--------|----|-------|-------------|----------|-------------------------------|
| BBCA | daily | 38 | 45.0 | 119 | 0.0% |
| BBCA | weekly | 11 | 33.0 | 44 | 0.0% |
| BBCA | monthly | 0 | n/a | n/a | n/a |
| BBRI | daily | 44 | 36.5 | 154 | 6.8% |
| BBRI | weekly | 11 | 34.0 | 47 | 0.0% |
| BBRI | monthly | 0 | n/a | n/a | n/a |
| CBDK | daily | 21 | 32.0 | 50 | 0.0% |
| CBDK | weekly | 1 | 8.0 | 8 | 0.0% |
| CBDK | monthly | 0 | n/a | n/a | n/a |

## Distributions

Daily, full history. vol_ratio share is bars at or above EXHAUST_VOL_RATIO_MIN; SMA200 distance is percent; late failures are after_follow_through counts for each FAIL_LATE_WINDOW_BARS_DAILY value.

| Ticker | vol_ratio p50 | p90 | p99 | Share >= EXHAUST_VOL_RATIO_MIN | SMA200 dist p10 | p50 | p90 | Late failures by window |
|--------|---------------|-----|-----|--------------------------------|-----------------|-----|-----|-------------------------|
| BBCA | 0.89 | 1.64 | 3.11 | 1.2% | -15.09 | 0.66 | 8.03 | 5: 35, 10: 43, 15: 50 |
| BBRI | 0.90 | 1.60 | 2.71 | 0.6% | -16.86 | -2.38 | 10.64 | 5: 42, 10: 54, 15: 58 |
| CBDK | 0.72 | 1.97 | 4.01 | 3.2% | -41.16 | -26.26 | 31.69 | 5: 8, 10: 13, 15: 15 |

## Divergences

Share of sampled as-of dates (every 5th of the last 250 daily dates) with at least one reported divergence of any status (fact exists) and with at least one live divergence (DIV-08, the flagged figure); statuses are detected/confirmed/invalidated/expired at the last date.

| Ticker | TF | Indicator | Reported share (any status) | Active share (live, DIV-08) | Status at last date |
|--------|----|-----------|-----------------------------|-----------------------------|---------------------|
| BBCA | daily | rsi | 100.0% | 8.0% | 0/2/1/0 |
| BBCA | daily | macd | 100.0% | 0.0% | 0/1/0/0 |
| BBCA | weekly | rsi | 20.0% | 20.0% | 0/1/0/0 |
| BBCA | weekly | macd | 100.0% | 24.0% | 0/0/2/0 |
| BBCA | monthly | rsi | 0.0% | 0.0% | 0/0/0/0 |
| BBCA | monthly | macd | 0.0% | 0.0% | 0/0/0/0 |
| BBRI | daily | rsi | 56.0% | 18.0% | 0/2/0/0 |
| BBRI | daily | macd | 100.0% | 8.0% | 0/2/0/0 |
| BBRI | weekly | rsi | 100.0% | 16.0% | 0/0/2/0 |
| BBRI | weekly | macd | 100.0% | 20.0% | 0/1/1/0 |
| BBRI | monthly | rsi | 0.0% | 0.0% | 0/0/0/0 |
| BBRI | monthly | macd | 0.0% | 0.0% | 0/0/0/0 |
| CBDK | daily | rsi | 84.0% | 6.0% | 0/1/0/0 |
| CBDK | daily | macd | 40.0% | 20.0% | 0/1/1/0 |
| CBDK | weekly | rsi | 0.0% | 0.0% | 0/0/0/0 |
| CBDK | weekly | macd | 0.0% | 0.0% | 0/0/0/0 |
| CBDK | monthly | rsi | 0.0% | 0.0% | 0/0/0/0 |
| CBDK | monthly | macd | 0.0% | 0.0% | 0/0/0/0 |

## Volume

Climax share is distinct climax dates over the timeframe's bars in the sampled window; breakout quality counts are distinct triggers seen, strong/adequate/weak/unavailable.

| Ticker | TF | Climax dates | Climax bar share | Contracting at last date | Breakout quality |
|--------|----|--------------|------------------|--------------------------|------------------|
| BBCA | daily | 0 | 0.0% | 0 | 12/7/24/0 |
| BBCA | weekly | 0 | 0.0% | 0 | 0/1/8/0 |
| BBCA | monthly | 0 | 0.0% | 0 | 1/2/2/0 |
| BBRI | daily | 0 | 0.0% | 0 | 5/13/48/0 |
| BBRI | weekly | 0 | 0.0% | 0 | 0/3/10/0 |
| BBRI | monthly | 0 | 0.0% | 0 | 0/1/4/0 |
| CBDK | daily | 5 | 2.0% | 0 | 12/8/22/0 |
| CBDK | weekly | 1 | 1.9% | 0 | 3/0/4/0 |
| CBDK | monthly | 0 | 0.0% | 0 | 0/0/0/0 |

## Failures

Full history; failure share is failed moves over Tier 1 triggers.

| Ticker | TF | Triggers | within_follow_through | after_follow_through | Failure share |
|--------|----|----------|-----------------------|----------------------|---------------|
| BBCA | daily | 212 | 121 | 43 | 77.4% |
| BBCA | weekly | 38 | 22 | 3 | 65.8% |
| BBCA | monthly | 5 | 4 | 0 | 80.0% |
| BBRI | daily | 223 | 111 | 54 | 74.0% |
| BBRI | weekly | 48 | 23 | 10 | 68.8% |
| BBRI | monthly | 7 | 4 | 1 | 71.4% |
| CBDK | daily | 53 | 23 | 13 | 67.9% |
| CBDK | weekly | 7 | 2 | 2 | 57.1% |
| CBDK | monthly | 0 | 0 | 0 | n/a |

## Conflicts

Share of sampled as-of dates on which the conflict is listed; names with no activity are omitted from the table and listed below.

| Ticker | TF | Conflict | Active share |
|--------|----|----------|--------------|
| BBCA | daily | any conflict | 44.0% |
| BBCA | daily | bearish_structure_vs_bullish_rsi_divergence | 4.0% |
| BBCA | daily | bullish_breakout_vs_weak_volume | 2.0% |
| BBCA | daily | bearish_breakdown_vs_weak_volume | 2.0% |
| BBCA | daily | bullish_structure_vs_failed_breakout | 10.0% |
| BBCA | daily | bearish_structure_vs_failed_breakdown | 22.0% |
| BBCA | daily | bearish_structure_vs_extended_below_sma200 | 2.0% |
| BBCA | daily | bearish_structure_vs_improving_momentum | 12.0% |
| BBCA | daily | bullish_structure_vs_deteriorating_momentum | 12.0% |
| BBCA | weekly | any conflict | 28.0% |
| BBCA | weekly | bearish_structure_vs_bullish_rsi_divergence | 4.0% |
| BBCA | weekly | bearish_structure_vs_bullish_macd_divergence | 12.0% |
| BBCA | weekly | bullish_breakout_vs_weak_volume | 4.0% |
| BBCA | weekly | bearish_breakdown_vs_weak_volume | 4.0% |
| BBCA | weekly | bearish_structure_vs_failed_breakdown | 2.0% |
| BBCA | weekly | bearish_structure_vs_improving_momentum | 12.0% |
| BBCA | monthly | any conflict | 20.0% |
| BBCA | monthly | bearish_structure_vs_failed_breakdown | 16.0% |
| BBCA | monthly | bearish_structure_vs_improving_momentum | 12.0% |
| BBRI | daily | any conflict | 52.0% |
| BBRI | daily | bearish_structure_vs_bullish_rsi_divergence | 4.0% |
| BBRI | daily | bullish_breakout_vs_weak_volume | 8.0% |
| BBRI | daily | bearish_breakdown_vs_weak_volume | 12.0% |
| BBRI | daily | bullish_structure_vs_failed_breakout | 12.0% |
| BBRI | daily | bearish_structure_vs_failed_breakdown | 18.0% |
| BBRI | daily | bearish_structure_vs_extended_below_sma200 | 2.0% |
| BBRI | daily | bearish_structure_vs_improving_momentum | 12.0% |
| BBRI | daily | bullish_structure_vs_deteriorating_momentum | 12.0% |
| BBRI | weekly | any conflict | 22.0% |
| BBRI | weekly | bullish_breakout_vs_weak_volume | 6.0% |
| BBRI | weekly | bearish_breakdown_vs_weak_volume | 10.0% |
| BBRI | weekly | bearish_structure_vs_failed_breakdown | 2.0% |
| BBRI | weekly | bearish_structure_vs_improving_momentum | 4.0% |
| BBRI | monthly | any conflict | 52.0% |
| BBRI | monthly | bearish_breakdown_vs_weak_volume | 24.0% |
| BBRI | monthly | bearish_structure_vs_improving_momentum | 28.0% |
| CBDK | daily | any conflict | 52.0% |
| CBDK | daily | bullish_structure_vs_bearish_rsi_divergence | 2.0% |
| CBDK | daily | bearish_structure_vs_bullish_macd_divergence | 6.0% |
| CBDK | daily | bullish_breakout_vs_weak_volume | 4.0% |
| CBDK | daily | bearish_breakdown_vs_weak_volume | 12.0% |
| CBDK | daily | bullish_structure_vs_failed_breakout | 16.0% |
| CBDK | daily | bearish_structure_vs_failed_breakdown | 10.0% |
| CBDK | daily | bullish_structure_vs_extended_above_sma200 | 6.0% |
| CBDK | daily | bearish_structure_vs_extended_below_sma200 | 8.0% |
| CBDK | daily | bearish_structure_vs_improving_momentum | 10.0% |
| CBDK | daily | bullish_structure_vs_deteriorating_momentum | 8.0% |
| CBDK | weekly | any conflict | 18.0% |
| CBDK | weekly | bearish_breakdown_vs_weak_volume | 8.0% |
| CBDK | weekly | bullish_structure_vs_failed_breakout | 8.0% |
| CBDK | weekly | bearish_structure_vs_improving_momentum | 2.0% |
| CBDK | weekly | bullish_structure_vs_deteriorating_momentum | 2.0% |
| CBDK | monthly | any conflict | 0.0% |

Conflict names that never fired: `bullish_structure_vs_bearish_macd_divergence`

## Flags

- none

## Sensitivity

Each row changes exactly one parameter and holds the rest at the confirm_params.py values. Conflict-active share is over every 25th of the last 250 dates.

| Parameter | Value | TF | Divergence facts (full history) | Failures (full history) | Any-conflict active share | Divergence live share | Weak-volume conflict share | Failed-move conflict share | Extension-conflict active share | Contracting active share | Distinct climax dates |
|-----------|-------|----|---------------------------------|-------------------------|---------------------------|-----------------------|----------------------------|----------------------------|---------------------------------|--------------------------|-----------------------|
| `DIV_RSI_MIN_DELTA` | 2.0 | daily | 21 | 365 | 63.3% | 20.0% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `DIV_RSI_MIN_DELTA` | 2.0 | weekly | 10 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `DIV_RSI_MIN_DELTA` | 2.0 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `DIV_RSI_MIN_DELTA` | 3.0 (current) | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `DIV_RSI_MIN_DELTA` | 3.0 (current) | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `DIV_RSI_MIN_DELTA` | 3.0 (current) | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `DIV_RSI_MIN_DELTA` | 5.0 | daily | 16 | 365 | 60.0% | 13.3% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `DIV_RSI_MIN_DELTA` | 5.0 | weekly | 7 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `DIV_RSI_MIN_DELTA` | 5.0 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `DIV_MAX_SPAN_BARS_DAILY` | 60 | daily | 16 | 365 | 60.0% | 13.3% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `DIV_MAX_SPAN_BARS_DAILY` | 60 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `DIV_MAX_SPAN_BARS_DAILY` | 60 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `DIV_MAX_SPAN_BARS_DAILY` | 130 (current) | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `DIV_MAX_SPAN_BARS_DAILY` | 130 (current) | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `DIV_MAX_SPAN_BARS_DAILY` | 130 (current) | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `DIV_MAX_SPAN_BARS_DAILY` | 200 | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `DIV_MAX_SPAN_BARS_DAILY` | 200 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `DIV_MAX_SPAN_BARS_DAILY` | 200 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `EXHAUST_VOL_RATIO_MIN` | 2.5 | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 6 |
| `EXHAUST_VOL_RATIO_MIN` | 2.5 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `EXHAUST_VOL_RATIO_MIN` | 2.5 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `EXHAUST_VOL_RATIO_MIN` | 3.0 (current) | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `EXHAUST_VOL_RATIO_MIN` | 3.0 (current) | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `EXHAUST_VOL_RATIO_MIN` | 3.0 (current) | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `EXHAUST_VOL_RATIO_MIN` | 4.0 | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 2 |
| `EXHAUST_VOL_RATIO_MIN` | 4.0 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 0 |
| `EXHAUST_VOL_RATIO_MIN` | 4.0 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.7 | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.7 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.7 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.8 (current) | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.8 (current) | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.8 (current) | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.9 | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 13.3% | 5 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.9 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 10.0% | 1 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.9 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `EXTENSION_SMA200_PCT` | 15 | daily | 19 | 365 | 66.7% | 16.7% | 23.3% | 30.0% | 13.3% | 3.3% | 5 |
| `EXTENSION_SMA200_PCT` | 15 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `EXTENSION_SMA200_PCT` | 15 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `EXTENSION_SMA200_PCT` | 25 (current) | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `EXTENSION_SMA200_PCT` | 25 (current) | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `EXTENSION_SMA200_PCT` | 25 (current) | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `EXTENSION_SMA200_PCT` | 35 | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `EXTENSION_SMA200_PCT` | 35 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `EXTENSION_SMA200_PCT` | 35 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 5 | daily | 19 | 340 | 63.3% | 16.7% | 23.3% | 26.7% | 3.3% | 3.3% | 5 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 5 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 5 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 10 (current) | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 10 (current) | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 10 (current) | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 15 | daily | 19 | 378 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 15 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 15 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 0 | daily | 19 | 365 | 63.3% | 10.0% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 0 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 0 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 10 (current) | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 10 (current) | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 10 (current) | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 20 | daily | 19 | 365 | 63.3% | 23.3% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 20 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 20 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 1300 | daily | 19 | 365 | 73.3% | 96.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 1300 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 1300 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 4 | daily | 19 | 365 | 60.0% | 16.7% | 23.3% | 26.7% | 3.3% | 3.3% | 5 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 4 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 4 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 10 (current) | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 10 (current) | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 10 (current) | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 20 | daily | 19 | 365 | 66.7% | 16.7% | 23.3% | 40.0% | 3.3% | 3.3% | 5 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 20 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 20 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 0.8 | daily | 19 | 365 | 56.7% | 16.7% | 13.3% | 30.0% | 3.3% | 3.3% | 5 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 0.8 | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 0.8 | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.0 (current) | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.0 (current) | weekly | 8 | 62 | 33.3% | 20.0% | 10.0% | 6.7% | 0.0% | 6.7% | 1 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.0 (current) | monthly | 0 | 9 | 30.0% | 0.0% | 10.0% | 6.7% | 0.0% | 0.0% | 0 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.2 | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.2 | weekly | 8 | 62 | 36.7% | 20.0% | 13.3% | 6.7% | 0.0% | 6.7% | 1 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.2 | monthly | 0 | 9 | 40.0% | 0.0% | 20.0% | 6.7% | 0.0% | 0.0% | 0 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.5 | daily | 19 | 365 | 63.3% | 16.7% | 23.3% | 30.0% | 3.3% | 3.3% | 5 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.5 | weekly | 8 | 62 | 36.7% | 20.0% | 13.3% | 6.7% | 0.0% | 6.7% | 1 |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.5 | monthly | 0 | 9 | 40.0% | 0.0% | 20.0% | 6.7% | 0.0% | 0.0% | 0 |

## Reviewer notes


Factual record of the 1.3.0 -> 1.4.1 gap closure. Baseline: this file as committed in 1371770
(TA_ENGINE_VER 1.3.0). No threshold or cap was changed after measurement.

Each of the 24 flags of the 1.3.0 baseline. The 1.4.1 share is the live (divergence) or active
(conflict) share over the same sampled dates; "Still flagged" compares it with the unchanged cap
(divergence 40%, any-conflict 60%, single conflict 30%).

| 1.3.0 flag | 1.3.0 share | 1.4.1 share | Still flagged |
|------------|-------------|-------------|---------------|
| IMPLAUSIBLE: BBCA daily rsi divergence active on 100.0% of sampled dates | 100.0% | 8.0% live (100.0% reported) | no |
| IMPLAUSIBLE: BBCA daily macd divergence active on 100.0% of sampled dates | 100.0% | 0.0% live (100.0% reported) | no |
| IMPLAUSIBLE: BBCA daily any conflict active on 84.0% of sampled dates | 84.0% | 44.0% | no |
| IMPLAUSIBLE: BBCA daily conflict bearish_structure_vs_bullish_rsi_divergence active on 42.0% of sampled dates | 42.0% | 4.0% | no |
| IMPLAUSIBLE: BBCA daily conflict bullish_breakout_vs_weak_volume active on 32.0% of sampled dates | 32.0% | 2.0% | no |
| IMPLAUSIBLE: BBCA daily conflict bearish_structure_vs_failed_breakdown active on 42.0% of sampled dates | 42.0% | 22.0% | no |
| IMPLAUSIBLE: BBCA weekly any conflict active on 68.0% of sampled dates | 68.0% | 28.0% | no |
| IMPLAUSIBLE: BBCA weekly conflict bearish_breakdown_vs_weak_volume active on 36.0% of sampled dates | 36.0% | 4.0% | no |
| IMPLAUSIBLE: BBCA monthly any conflict active on 62.0% of sampled dates | 62.0% | 20.0% | no |
| IMPLAUSIBLE: BBCA monthly conflict bearish_breakdown_vs_weak_volume active on 32.0% of sampled dates | 32.0% | 0.0% (not listed) | no |
| IMPLAUSIBLE: BBRI daily rsi divergence active on 56.0% of sampled dates | 56.0% | 18.0% live (56.0% reported) | no |
| IMPLAUSIBLE: BBRI daily macd divergence active on 100.0% of sampled dates | 100.0% | 8.0% live (100.0% reported) | no |
| IMPLAUSIBLE: BBRI daily any conflict active on 90.0% of sampled dates | 90.0% | 52.0% | no |
| IMPLAUSIBLE: BBRI daily conflict bullish_breakout_vs_weak_volume active on 32.0% of sampled dates | 32.0% | 8.0% | no |
| IMPLAUSIBLE: BBRI daily conflict bearish_breakdown_vs_weak_volume active on 52.0% of sampled dates | 52.0% | 12.0% | no |
| IMPLAUSIBLE: BBRI weekly macd divergence active on 100.0% of sampled dates | 100.0% | 20.0% live (100.0% reported) | no |
| IMPLAUSIBLE: BBRI weekly any conflict active on 62.0% of sampled dates | 62.0% | 22.0% | no |
| IMPLAUSIBLE: BBRI weekly conflict bearish_breakdown_vs_weak_volume active on 38.0% of sampled dates | 38.0% | 10.0% | no |
| IMPLAUSIBLE: BBRI monthly any conflict active on 68.0% of sampled dates | 68.0% | 52.0% | no |
| IMPLAUSIBLE: BBRI monthly conflict bearish_breakdown_vs_weak_volume active on 40.0% of sampled dates | 40.0% | 24.0% | no |
| IMPLAUSIBLE: CBDK daily rsi divergence active on 84.0% of sampled dates | 84.0% | 6.0% live (84.0% reported) | no |
| IMPLAUSIBLE: CBDK daily any conflict active on 88.0% of sampled dates | 88.0% | 52.0% | no |
| IMPLAUSIBLE: CBDK daily conflict bearish_breakdown_vs_weak_volume active on 58.0% of sampled dates | 58.0% | 12.0% | no |
| IMPLAUSIBLE: CBDK weekly conflict bearish_breakdown_vs_weak_volume active on 42.0% of sampled dates | 42.0% | 8.0% | no |

New flags at 1.4.1: none. The ## Flags section reads "none" (24 flags at 1.3.0).

Changes, decision -> rule -> measured effect:

- D-23-18 / DIV-08: a confirmed divergence stays live for DIV_CONFIRMED_LIVE_BARS bars; the
  Divergences table now shows the reported share (fact exists, any status) beside the live share.
  Every flagged divergence fact is still reported on the same share of dates (for example BBCA daily
  macd reported 100.0%, live 0.0%); only the live share fell. In the sensitivity grid (daily, pooled),
  DIV_CONFIRMED_LIVE_BARS_DAILY 0 / 10 (current) / 20 / 1300 give divergence live share
  10.0% / 16.7% / 23.3% / 96.7% and any-conflict share 63.3% / 63.3% / 63.3% / 73.3%; 1300
  reproduces 1.3.0 persistence of confirmed divergences.
- D-23-19: CFL-04 is developing-only. This is not a parameter, so it is compared against the
  1.3.0 baseline only (the weak-volume rows in the table above).
- D-23-20: WEAK_VOLUME_CONFLICT_RATIO_MAX 0.8 / 1.0 (current) / 1.2 / 1.5 give daily weak-volume
  conflict share 13.3% / 23.3% / 23.3% / 23.3% and any-conflict share 56.7% / 63.3% / 63.3% / 63.3%
  (pooled). The 1.5 row equals the old BREAKOUT_VOL_RATIO_MIN threshold; at the sampled dates it
  does not differ from 1.0 on the daily timeframe.
- D-23-21: FAILED_MOVE_LIVE_BARS_DAILY 4 / 10 (current) / 20 give daily failed-move conflict
  share 26.7% / 30.0% / 40.0% and any-conflict share 60.0% / 63.3% / 66.7% (pooled). The 20 row
  equals the old CONFLICT_RECENT_BARS_DAILY window length.

The sensitivity grid is pooled over every 25th sampled date of the last 250 daily dates, summed across
the three fixtures; it cannot show a per-ticker flag clearing, which is why the per-flag table above
uses the every-5th-date Divergences and Conflicts tables.


### 1.4.1 -> 1.4.2 (23-15, review WR-01)

VOL-06 `contracting` now tests the whole-window mean vol_ratio against CONTRACTION_VOL_RATIO_MAX,
as approved rule VOL-06 and D-23-08 state; 1.4.1 tested the second-half mean. No rule text,
parameter or cap changed. Contraction feeds no conflict, divergence or flag, so only contraction
figures moved.

| Section | Row | 1.4.1 | 1.4.2 |
|---------|-----|-------|-------|
| Volume | BBRI weekly Contracting at last date | 1 | 0 |
| Sensitivity | `DIV_RSI_MIN_DELTA` 2.0 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `DIV_RSI_MIN_DELTA` 2.0 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `DIV_RSI_MIN_DELTA` 3.0 (current) daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `DIV_RSI_MIN_DELTA` 3.0 (current) weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `DIV_RSI_MIN_DELTA` 5.0 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `DIV_RSI_MIN_DELTA` 5.0 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `DIV_MAX_SPAN_BARS_DAILY` 60 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `DIV_MAX_SPAN_BARS_DAILY` 60 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `DIV_MAX_SPAN_BARS_DAILY` 130 (current) daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `DIV_MAX_SPAN_BARS_DAILY` 130 (current) weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `DIV_MAX_SPAN_BARS_DAILY` 200 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `DIV_MAX_SPAN_BARS_DAILY` 200 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `EXHAUST_VOL_RATIO_MIN` 2.5 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `EXHAUST_VOL_RATIO_MIN` 2.5 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `EXHAUST_VOL_RATIO_MIN` 3.0 (current) daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `EXHAUST_VOL_RATIO_MIN` 3.0 (current) weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `EXHAUST_VOL_RATIO_MIN` 4.0 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `EXHAUST_VOL_RATIO_MIN` 4.0 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `CONTRACTION_VOL_RATIO_MAX` 0.7 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `CONTRACTION_VOL_RATIO_MAX` 0.7 weekly Contracting active share | 10.0% | 6.7% |
| Sensitivity | `CONTRACTION_VOL_RATIO_MAX` 0.8 (current) daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `CONTRACTION_VOL_RATIO_MAX` 0.8 (current) weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `CONTRACTION_VOL_RATIO_MAX` 0.9 daily Contracting active share | 23.3% | 13.3% |
| Sensitivity | `CONTRACTION_VOL_RATIO_MAX` 0.9 weekly Contracting active share | 23.3% | 10.0% |
| Sensitivity | `EXTENSION_SMA200_PCT` 15 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `EXTENSION_SMA200_PCT` 15 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `EXTENSION_SMA200_PCT` 25 (current) daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `EXTENSION_SMA200_PCT` 25 (current) weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `EXTENSION_SMA200_PCT` 35 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `EXTENSION_SMA200_PCT` 35 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `FAIL_LATE_WINDOW_BARS_DAILY` 5 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `FAIL_LATE_WINDOW_BARS_DAILY` 5 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `FAIL_LATE_WINDOW_BARS_DAILY` 10 (current) daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `FAIL_LATE_WINDOW_BARS_DAILY` 10 (current) weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `FAIL_LATE_WINDOW_BARS_DAILY` 15 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `FAIL_LATE_WINDOW_BARS_DAILY` 15 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `DIV_CONFIRMED_LIVE_BARS_DAILY` 0 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `DIV_CONFIRMED_LIVE_BARS_DAILY` 0 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `DIV_CONFIRMED_LIVE_BARS_DAILY` 10 (current) daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `DIV_CONFIRMED_LIVE_BARS_DAILY` 10 (current) weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `DIV_CONFIRMED_LIVE_BARS_DAILY` 20 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `DIV_CONFIRMED_LIVE_BARS_DAILY` 20 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `DIV_CONFIRMED_LIVE_BARS_DAILY` 1300 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `DIV_CONFIRMED_LIVE_BARS_DAILY` 1300 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `FAILED_MOVE_LIVE_BARS_DAILY` 4 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `FAILED_MOVE_LIVE_BARS_DAILY` 4 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `FAILED_MOVE_LIVE_BARS_DAILY` 10 (current) daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `FAILED_MOVE_LIVE_BARS_DAILY` 10 (current) weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `FAILED_MOVE_LIVE_BARS_DAILY` 20 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `FAILED_MOVE_LIVE_BARS_DAILY` 20 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `WEAK_VOLUME_CONFLICT_RATIO_MAX` 0.8 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `WEAK_VOLUME_CONFLICT_RATIO_MAX` 0.8 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `WEAK_VOLUME_CONFLICT_RATIO_MAX` 1.0 (current) daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `WEAK_VOLUME_CONFLICT_RATIO_MAX` 1.0 (current) weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `WEAK_VOLUME_CONFLICT_RATIO_MAX` 1.2 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `WEAK_VOLUME_CONFLICT_RATIO_MAX` 1.2 weekly Contracting active share | 16.7% | 6.7% |
| Sensitivity | `WEAK_VOLUME_CONFLICT_RATIO_MAX` 1.5 daily Contracting active share | 13.3% | 3.3% |
| Sensitivity | `WEAK_VOLUME_CONFLICT_RATIO_MAX` 1.5 weekly Contracting active share | 16.7% | 6.7% |

Flags at 1.4.2: none.
