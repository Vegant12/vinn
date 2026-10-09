# Phase 23 Tier 3 firing-rate measurements

Generated: 2026-09-10  
TA_ENGINE_VER: 1.3.0  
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
| `FAIL_LATE_WINDOW_BARS_DAILY` | 10 |
| `FAIL_LATE_WINDOW_BARS_WEEKLY` | 4 |
| `FAIL_LATE_WINDOW_BARS_MONTHLY` | 3 |
| `MAX_FAILURES_REPORTED` | 3 |
| `EXTENSION_SMA200_PCT` | 25 |
| `CONFLICT_RECENT_BARS_DAILY` | 20 |
| `CONFLICT_RECENT_BARS_WEEKLY` | 8 |
| `CONFLICT_RECENT_BARS_MONTHLY` | 4 |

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

Share of sampled as-of dates (every 5th of the last 250 daily dates) with at least one detected or confirmed divergence; statuses are detected/confirmed/invalidated/expired at the last date.

| Ticker | TF | Indicator | Active share | Status at last date |
|--------|----|-----------|--------------|---------------------|
| BBCA | daily | rsi | 100.0% | 0/2/1/0 |
| BBCA | daily | macd | 100.0% | 0/1/0/0 |
| BBCA | weekly | rsi | 20.0% | 0/1/0/0 |
| BBCA | weekly | macd | 24.0% | 0/0/2/0 |
| BBCA | monthly | rsi | 0.0% | 0/0/0/0 |
| BBCA | monthly | macd | 0.0% | 0/0/0/0 |
| BBRI | daily | rsi | 56.0% | 0/2/0/0 |
| BBRI | daily | macd | 100.0% | 0/2/0/0 |
| BBRI | weekly | rsi | 16.0% | 0/0/2/0 |
| BBRI | weekly | macd | 100.0% | 0/1/1/0 |
| BBRI | monthly | rsi | 0.0% | 0/0/0/0 |
| BBRI | monthly | macd | 0.0% | 0/0/0/0 |
| CBDK | daily | rsi | 84.0% | 0/1/0/0 |
| CBDK | daily | macd | 32.0% | 0/1/1/0 |
| CBDK | weekly | rsi | 0.0% | 0/0/0/0 |
| CBDK | weekly | macd | 0.0% | 0/0/0/0 |
| CBDK | monthly | rsi | 0.0% | 0/0/0/0 |
| CBDK | monthly | macd | 0.0% | 0/0/0/0 |

## Volume

Climax share is distinct climax dates over the timeframe's bars in the sampled window; breakout quality counts are distinct triggers seen, strong/adequate/weak/unavailable.

| Ticker | TF | Climax dates | Climax bar share | Contracting at last date | Breakout quality |
|--------|----|--------------|------------------|--------------------------|------------------|
| BBCA | daily | 0 | 0.0% | 0 | 12/7/24/0 |
| BBCA | weekly | 0 | 0.0% | 0 | 0/1/8/0 |
| BBCA | monthly | 0 | 0.0% | 0 | 1/2/2/0 |
| BBRI | daily | 0 | 0.0% | 0 | 5/13/48/0 |
| BBRI | weekly | 0 | 0.0% | 1 | 0/3/10/0 |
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
| BBCA | daily | any conflict | 84.0% |
| BBCA | daily | bullish_structure_vs_bearish_rsi_divergence | 10.0% |
| BBCA | daily | bullish_structure_vs_bearish_macd_divergence | 28.0% |
| BBCA | daily | bearish_structure_vs_bullish_rsi_divergence | 42.0% |
| BBCA | daily | bullish_breakout_vs_weak_volume | 32.0% |
| BBCA | daily | bearish_breakdown_vs_weak_volume | 22.0% |
| BBCA | daily | bullish_structure_vs_failed_breakout | 20.0% |
| BBCA | daily | bearish_structure_vs_failed_breakdown | 42.0% |
| BBCA | daily | bearish_structure_vs_extended_below_sma200 | 2.0% |
| BBCA | daily | bearish_structure_vs_improving_momentum | 12.0% |
| BBCA | daily | bullish_structure_vs_deteriorating_momentum | 12.0% |
| BBCA | weekly | any conflict | 68.0% |
| BBCA | weekly | bearish_structure_vs_bullish_rsi_divergence | 4.0% |
| BBCA | weekly | bearish_structure_vs_bullish_macd_divergence | 12.0% |
| BBCA | weekly | bullish_breakout_vs_weak_volume | 4.0% |
| BBCA | weekly | bearish_breakdown_vs_weak_volume | 36.0% |
| BBCA | weekly | bearish_structure_vs_failed_breakdown | 18.0% |
| BBCA | weekly | bearish_structure_vs_improving_momentum | 12.0% |
| BBCA | monthly | any conflict | 62.0% |
| BBCA | monthly | bearish_breakdown_vs_weak_volume | 32.0% |
| BBCA | monthly | bearish_structure_vs_failed_breakdown | 26.0% |
| BBCA | monthly | bearish_structure_vs_improving_momentum | 12.0% |
| BBRI | daily | any conflict | 90.0% |
| BBRI | daily | bullish_structure_vs_bearish_macd_divergence | 24.0% |
| BBRI | daily | bearish_structure_vs_bullish_rsi_divergence | 16.0% |
| BBRI | daily | bearish_structure_vs_bullish_macd_divergence | 16.0% |
| BBRI | daily | bullish_breakout_vs_weak_volume | 32.0% |
| BBRI | daily | bearish_breakdown_vs_weak_volume | 52.0% |
| BBRI | daily | bullish_structure_vs_failed_breakout | 24.0% |
| BBRI | daily | bearish_structure_vs_failed_breakdown | 26.0% |
| BBRI | daily | bearish_structure_vs_extended_below_sma200 | 2.0% |
| BBRI | daily | bearish_structure_vs_improving_momentum | 12.0% |
| BBRI | daily | bullish_structure_vs_deteriorating_momentum | 12.0% |
| BBRI | weekly | any conflict | 62.0% |
| BBRI | weekly | bearish_structure_vs_bullish_macd_divergence | 20.0% |
| BBRI | weekly | bullish_breakout_vs_weak_volume | 6.0% |
| BBRI | weekly | bearish_breakdown_vs_weak_volume | 38.0% |
| BBRI | weekly | bullish_structure_vs_failed_breakout | 6.0% |
| BBRI | weekly | bearish_structure_vs_failed_breakdown | 8.0% |
| BBRI | weekly | bearish_structure_vs_improving_momentum | 4.0% |
| BBRI | monthly | any conflict | 68.0% |
| BBRI | monthly | bearish_breakdown_vs_weak_volume | 40.0% |
| BBRI | monthly | bearish_structure_vs_improving_momentum | 28.0% |
| CBDK | daily | any conflict | 88.0% |
| CBDK | daily | bullish_structure_vs_bearish_rsi_divergence | 26.0% |
| CBDK | daily | bearish_structure_vs_bullish_macd_divergence | 6.0% |
| CBDK | daily | bullish_breakout_vs_weak_volume | 14.0% |
| CBDK | daily | bearish_breakdown_vs_weak_volume | 58.0% |
| CBDK | daily | bullish_structure_vs_failed_breakout | 30.0% |
| CBDK | daily | bearish_structure_vs_failed_breakdown | 18.0% |
| CBDK | daily | bullish_structure_vs_extended_above_sma200 | 6.0% |
| CBDK | daily | bearish_structure_vs_extended_below_sma200 | 8.0% |
| CBDK | daily | bearish_structure_vs_improving_momentum | 10.0% |
| CBDK | daily | bullish_structure_vs_deteriorating_momentum | 8.0% |
| CBDK | weekly | any conflict | 50.0% |
| CBDK | weekly | bearish_breakdown_vs_weak_volume | 42.0% |
| CBDK | weekly | bullish_structure_vs_failed_breakout | 8.0% |
| CBDK | weekly | bearish_structure_vs_improving_momentum | 2.0% |
| CBDK | weekly | bullish_structure_vs_deteriorating_momentum | 2.0% |
| CBDK | monthly | any conflict | 0.0% |

Conflict names that never fired: none

## Flags

- IMPLAUSIBLE: BBCA daily rsi divergence active on 100.0% of sampled dates
- IMPLAUSIBLE: BBCA daily macd divergence active on 100.0% of sampled dates
- IMPLAUSIBLE: BBCA daily any conflict active on 84.0% of sampled dates
- IMPLAUSIBLE: BBCA daily conflict bearish_structure_vs_bullish_rsi_divergence active on 42.0% of sampled dates
- IMPLAUSIBLE: BBCA daily conflict bullish_breakout_vs_weak_volume active on 32.0% of sampled dates
- IMPLAUSIBLE: BBCA daily conflict bearish_structure_vs_failed_breakdown active on 42.0% of sampled dates
- IMPLAUSIBLE: BBCA weekly any conflict active on 68.0% of sampled dates
- IMPLAUSIBLE: BBCA weekly conflict bearish_breakdown_vs_weak_volume active on 36.0% of sampled dates
- IMPLAUSIBLE: BBCA monthly any conflict active on 62.0% of sampled dates
- IMPLAUSIBLE: BBCA monthly conflict bearish_breakdown_vs_weak_volume active on 32.0% of sampled dates
- IMPLAUSIBLE: BBRI daily rsi divergence active on 56.0% of sampled dates
- IMPLAUSIBLE: BBRI daily macd divergence active on 100.0% of sampled dates
- IMPLAUSIBLE: BBRI daily any conflict active on 90.0% of sampled dates
- IMPLAUSIBLE: BBRI daily conflict bullish_breakout_vs_weak_volume active on 32.0% of sampled dates
- IMPLAUSIBLE: BBRI daily conflict bearish_breakdown_vs_weak_volume active on 52.0% of sampled dates
- IMPLAUSIBLE: BBRI weekly macd divergence active on 100.0% of sampled dates
- IMPLAUSIBLE: BBRI weekly any conflict active on 62.0% of sampled dates
- IMPLAUSIBLE: BBRI weekly conflict bearish_breakdown_vs_weak_volume active on 38.0% of sampled dates
- IMPLAUSIBLE: BBRI monthly any conflict active on 68.0% of sampled dates
- IMPLAUSIBLE: BBRI monthly conflict bearish_breakdown_vs_weak_volume active on 40.0% of sampled dates
- IMPLAUSIBLE: CBDK daily rsi divergence active on 84.0% of sampled dates
- IMPLAUSIBLE: CBDK daily any conflict active on 88.0% of sampled dates
- IMPLAUSIBLE: CBDK daily conflict bearish_breakdown_vs_weak_volume active on 58.0% of sampled dates
- IMPLAUSIBLE: CBDK weekly conflict bearish_breakdown_vs_weak_volume active on 42.0% of sampled dates

## Sensitivity

Each row changes exactly one parameter and holds the rest at the confirm_params.py values. Conflict-active share is over every 25th of the last 250 dates.

| Parameter | Value | TF | Divergence facts (full history) | Failures (full history) | Any-conflict active share | Extension-conflict active share | Contracting active share | Distinct climax dates |
|-----------|-------|----|---------------------------------|-------------------------|---------------------------|---------------------------------|--------------------------|-----------------------|
| `DIV_RSI_MIN_DELTA` | 2.0 | daily | 21 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `DIV_RSI_MIN_DELTA` | 2.0 | weekly | 10 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `DIV_RSI_MIN_DELTA` | 2.0 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `DIV_RSI_MIN_DELTA` | 3.0 (current) | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `DIV_RSI_MIN_DELTA` | 3.0 (current) | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `DIV_RSI_MIN_DELTA` | 3.0 (current) | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `DIV_RSI_MIN_DELTA` | 5.0 | daily | 16 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `DIV_RSI_MIN_DELTA` | 5.0 | weekly | 7 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `DIV_RSI_MIN_DELTA` | 5.0 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `DIV_MAX_SPAN_BARS_DAILY` | 60 | daily | 16 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `DIV_MAX_SPAN_BARS_DAILY` | 60 | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `DIV_MAX_SPAN_BARS_DAILY` | 60 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `DIV_MAX_SPAN_BARS_DAILY` | 130 (current) | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `DIV_MAX_SPAN_BARS_DAILY` | 130 (current) | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `DIV_MAX_SPAN_BARS_DAILY` | 130 (current) | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `DIV_MAX_SPAN_BARS_DAILY` | 200 | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `DIV_MAX_SPAN_BARS_DAILY` | 200 | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `DIV_MAX_SPAN_BARS_DAILY` | 200 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `EXHAUST_VOL_RATIO_MIN` | 2.5 | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 6 |
| `EXHAUST_VOL_RATIO_MIN` | 2.5 | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `EXHAUST_VOL_RATIO_MIN` | 2.5 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `EXHAUST_VOL_RATIO_MIN` | 3.0 (current) | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `EXHAUST_VOL_RATIO_MIN` | 3.0 (current) | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `EXHAUST_VOL_RATIO_MIN` | 3.0 (current) | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `EXHAUST_VOL_RATIO_MIN` | 4.0 | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 2 |
| `EXHAUST_VOL_RATIO_MIN` | 4.0 | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 0 |
| `EXHAUST_VOL_RATIO_MIN` | 4.0 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.7 | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.7 | weekly | 8 | 62 | 66.7% | 0.0% | 10.0% | 1 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.7 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.8 (current) | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.8 (current) | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.8 (current) | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.9 | daily | 19 | 365 | 86.7% | 3.3% | 23.3% | 5 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.9 | weekly | 8 | 62 | 66.7% | 0.0% | 23.3% | 1 |
| `CONTRACTION_VOL_RATIO_MAX` | 0.9 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `EXTENSION_SMA200_PCT` | 15 | daily | 19 | 365 | 86.7% | 13.3% | 13.3% | 5 |
| `EXTENSION_SMA200_PCT` | 15 | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `EXTENSION_SMA200_PCT` | 15 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `EXTENSION_SMA200_PCT` | 25 (current) | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `EXTENSION_SMA200_PCT` | 25 (current) | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `EXTENSION_SMA200_PCT` | 25 (current) | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `EXTENSION_SMA200_PCT` | 35 | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `EXTENSION_SMA200_PCT` | 35 | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `EXTENSION_SMA200_PCT` | 35 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 5 | daily | 19 | 340 | 83.3% | 3.3% | 13.3% | 5 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 5 | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 5 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 10 (current) | daily | 19 | 365 | 86.7% | 3.3% | 13.3% | 5 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 10 (current) | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 10 (current) | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 15 | daily | 19 | 378 | 86.7% | 3.3% | 13.3% | 5 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 15 | weekly | 8 | 62 | 66.7% | 0.0% | 16.7% | 1 |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 15 | monthly | 0 | 9 | 46.7% | 0.0% | 0.0% | 0 |

## Reviewer notes

Factual only. No threshold was changed; values change only in 23-10 after the operator decides. The sensitivity grid is pooled across the three fixtures (every 25th sampled date), so it cannot show a per-ticker flag clearing; it can only show whether a pooled figure moves.

Flags and the grid:
- Divergence active share flags (BBCA daily rsi 100.0%, BBCA daily macd 100.0%, BBRI daily rsi 56.0%, BBRI daily macd 100.0%, BBRI weekly macd 100.0%, CBDK daily rsi 84.0%): the grid reports full-history divergence fact counts, not active share, so no grid row measures these flags. Pooled daily fact counts across the three tickers are 16 (`DIV_RSI_MIN_DELTA` 5.0), 19 (3.0), 21 (2.0) and 16 / 19 / 19 for `DIV_MAX_SPAN_BARS_DAILY` 60 / 130 / 200. Active share counts detected and confirmed divergences in the reported set (last `MAX_DIVERGENCES_REPORTED` = 4); a confirmed divergence is terminal. At the last date BBCA daily rsi shows 0 detected, 2 confirmed, 1 invalidated, 0 expired (statuses detected/confirmed/invalidated/expired = 0/2/1/0), consistent with confirmed divergences remaining in the set. This persistence was not isolated by a dedicated measurement.
- Conflict `bearish_structure_vs_bullish_rsi_divergence` (BBCA daily 42.0%) derives from the same live-status set (detected or confirmed) and is covered by the previous bullet.
- Any-conflict flags (daily 84.0% / 90.0% / 88.0%, weekly BBCA 68.0% and BBRI 62.0%, monthly BBCA 62.0% and BBRI 68.0% against a cap of 60%): pooled any-conflict share is 86.7% daily, 66.7% weekly, 46.7% monthly at every grid value, except `FAIL_LATE_WINDOW_BARS_DAILY` = 5 which gives 83.3% daily. No grid value brings the pooled daily or weekly share under 60%. The pooled monthly share (46.7%) is below 60% at every grid value, while BBCA and BBRI monthly are individually 62.0% and 68.0% (CBDK monthly 0.0%).
- Weak-volume conflicts (`bullish_breakout_vs_weak_volume` BBCA daily 32.0% and BBRI daily 32.0%; `bearish_breakdown_vs_weak_volume` BBCA weekly 36.0%, BBCA monthly 32.0%, BBRI daily 52.0%, BBRI weekly 38.0%, BBRI monthly 40.0%, CBDK daily 58.0%, CBDK weekly 42.0%): the weak-volume quality threshold is the Tier 1/2 `BREAKOUT_VOL_RATIO_MIN`, which is not in the grid; no grid value clears these.
- Conflict `bearish_structure_vs_failed_breakdown` (BBCA daily 42.0%): the grid does not report this conflict by name. `FAIL_LATE_WINDOW_BARS_DAILY` 5 / 10 / 15 gives 340 / 365 / 378 pooled failures and 83.3% / 86.7% / 86.7% pooled daily any-conflict share; no grid value clears the flag.

Open Q1, settled-swing versus raw-pivot anchors (full history, count of divergences):
- Daily rsi: settled 8 / 2 / 1 against raw 11 / 7 / 1 for BBCA / BBRI / CBDK (totals 11 and 19). Daily macd: settled 4 / 2 / 2 against raw 10 / 8 / 4 (totals 8 and 22).
- Weekly rsi: settled 1 / 3 / 0 against raw 3 / 6 / 1 (totals 4 and 10). Weekly macd: settled 2 / 2 / 0 against raw 1 / 3 / 2 (totals 4 and 6); BBCA weekly macd has more settled (2) than raw (1) divergences.
- Monthly: settled 0 everywhere; raw 1 for BBCA rsi and 1 for BBRI rsi.
- Settled same-kind pairs above `DIV_MAX_SPAN_BARS`: BBRI daily 6.8% of 44 pairs (max span 154 bars against a limit of 130); every other ticker and timeframe 0.0% of its pairs (BBCA daily 38 pairs, max 119; CBDK daily 21 pairs, max 50; weekly 11 / 11 / 1 pairs); monthly has no settled pairs.

Open Q2 distributions (daily):
- vol_ratio p99 is 3.11 (BBCA), 2.71 (BBRI), 4.01 (CBDK); the share of bars at or above `EXHAUST_VOL_RATIO_MIN` is 1.2%, 0.6%, 3.2%. Distinct climax dates in the sampled window: BBCA 0, BBRI 0, CBDK 5 (2.0%) daily and 1 (1.9%) weekly; no climax flag fired. Pooled distinct climax dates for `EXHAUST_VOL_RATIO_MIN` 2.5 / 3.0 / 4.0: 6 / 5 / 2 daily.
- Percent distance from SMA200 p10 / p50 / p90: BBCA -15.09 / 0.66 / 8.03, BBRI -16.86 / -2.38 / 10.64, CBDK -41.16 / -26.26 / 31.69. Pooled daily extension-conflict share for `EXTENSION_SMA200_PCT` 15 / 25 / 35: 13.3% / 3.3% / 3.3%.
- Contraction: one contracting volume window at the last date (BBRI weekly). Pooled contracting-active share for `CONTRACTION_VOL_RATIO_MAX` 0.7 / 0.8 / 0.9: daily 13.3% / 13.3% / 23.3%, weekly 10.0% / 16.7% / 23.3%.
- Late failures (after_follow_through) for `FAIL_LATE_WINDOW_BARS_DAILY` 5 / 10 / 15: BBCA 35 / 43 / 50, BBRI 42 / 54 / 58, CBDK 8 / 13 / 15.

Failures and Tier 1 trigger volume (measured, not judged):
- Failure share is 57.1% to 80.0% where triggers exist; no failure flag fired (BBCA monthly is 4 of 5 triggers, exactly 80.0%, and the cap is strictly greater than 0.80). The failure count is high relative to history: BBCA daily has 212 Tier 1 triggers over 1141 daily bars (about one per 5.4 bars) and 164 of them are reported as failures (77.4%); BBRI daily 223 triggers and 165 failures (74.0%). The trigger count is produced by Tier 1 detection, which this plan does not change.

Conflict names that never fired: none. All 12 names fired on at least one ticker and timeframe; only 3 tickers were sampled, so this does not show every name fires broadly.

Data limits: CBDK has 390 daily bars, so SMA200 exists for about 191 of them and monthly structure is mostly insufficient.
