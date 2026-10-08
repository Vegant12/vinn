# Phase 22 Tier 2 pattern firing-rate measurements

Generated: 2026-09-10
TA_ENGINE_VER: 1.2.1
Active share and onset rate are over the last 250 bars of each timeframe; instances are full history.

Fixture windows:
- BBCA: 2021-12-01 to 2026-09-10 (1141 daily bars)
- BBRI: 2021-12-01 to 2026-09-10 (1141 daily bars)
- CBDK: 2025-01-13 to 2026-09-10 (390 daily bars)

Parameters (sign-off status lives in policy/ta-patterns.md):

| Parameter | Value |
|-----------|-------|
| `SWING_MIN_ATR_REVERSAL` | 3.0 |
| `SWING_MIN_ATR_CONVERGING` | 3.0 |
| `TRENDLINE_TOL_ATR` | 0.5 |
| `FLAT_SLOPE_ATR_PER_BAR` | 0.02 |
| `MIN_SLOPE_ATR_PER_BAR` | 0.04 |
| `CONVERGENCE_MIN` | 0.30 |
| `SYMMETRY_SLOPE_RATIO_MIN` | 0.5 |
| `SYMMETRY_SLOPE_RATIO_MAX` | 2.0 |
| `DOUBLE_SIMILARITY_ATR` | 1.0 |
| `REVERSAL_MIN_SPAN_BARS_DAILY` | 10 |
| `REVERSAL_MIN_SPAN_BARS_WEEKLY` | 5 |
| `REVERSAL_MIN_SPAN_BARS_MONTHLY` | 3 |
| `PATTERN_MAX_SPAN_BARS_DAILY` | 130 |
| `PATTERN_MAX_SPAN_BARS_WEEKLY` | 52 |
| `PATTERN_MAX_SPAN_BARS_MONTHLY` | 24 |
| `HS_HEAD_PROMINENCE_ATR` | 1.0 |
| `HS_SHOULDER_TOL_ATR` | 1.5 |
| `NECKLINE_MAX_SLOPE_ATR_PER_BAR` | 0.15 |
| `TRIANGLE_MIN_BARS_DAILY` | 21 |
| `TRIANGLE_MIN_BARS_WEEKLY` | 10 |
| `TRIANGLE_MIN_BARS_MONTHLY` | 6 |
| `POLE_MIN_ATR` | 5.0 |
| `POLE_MAX_BARS_DAILY` | 10 |
| `POLE_MAX_BARS_WEEKLY` | 6 |
| `POLE_MAX_BARS_MONTHLY` | 4 |
| `FLAG_MIN_BARS_DAILY` | 5 |
| `FLAG_MIN_BARS_WEEKLY` | 4 |
| `FLAG_MIN_BARS_MONTHLY` | 4 |
| `FLAG_MAX_BARS_DAILY` | 20 |
| `FLAG_MAX_BARS_WEEKLY` | 9 |
| `FLAG_MAX_BARS_MONTHLY` | 5 |
| `FLAG_POLE_BARS_MULTIPLE` | 3 |
| `FLAG_MAX_RETRACE` | 0.50 |
| `FLAG_PARALLEL_TOL_ATR_PER_BAR` | 0.03 |
| `CUP_MIN_BARS_DAILY` | 30 |
| `CUP_MIN_BARS_WEEKLY` | 7 |
| `CUP_MIN_BARS_MONTHLY` | 6 |
| `CUP_MAX_BARS_DAILY` | 325 |
| `CUP_MAX_BARS_WEEKLY` | 65 |
| `CUP_MAX_BARS_MONTHLY` | 15 |
| `CUP_RIM_TOL_ATR` | 1.5 |
| `CUP_DEPTH_PCT_MIN` | 12 |
| `CUP_DEPTH_PCT_MAX` | 50 |
| `CUP_DWELL_MIN_BARS_DAILY` | 5 |
| `CUP_DWELL_MIN_BARS_WEEKLY` | 3 |
| `CUP_DWELL_MIN_BARS_MONTHLY` | 2 |
| `CUP_DWELL_BAND_PCT` | 3 |
| `CUP_HANDLE_MAX_DEPTH_FRAC` | 0.33 |
| `CUP_HANDLE_MAX_DURATION_FRAC` | 0.33 |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.25 |
| `PATTERN_MAX_AGE_BARS_DAILY` | 60 |
| `PATTERN_MAX_AGE_BARS_WEEKLY` | 26 |
| `PATTERN_MAX_AGE_BARS_MONTHLY` | 12 |
| `PATTERN_REPORT_BARS_DAILY` | 20 |
| `PATTERN_REPORT_BARS_WEEKLY` | 8 |
| `PATTERN_REPORT_BARS_MONTHLY` | 4 |
| `MAX_PATTERNS_REPORTED` | 6 |
| `CONF_MOVE_HIGH_ATR` | 6.0 |
| `CONF_MOVE_LOW_ATR` | 4.0 |
| `CONF_SIMILARITY_TIGHT_FRAC` | 0.33 |
| `CONF_SIMILARITY_LOOSE_FRAC` | 0.67 |
| `CONF_TOUCH_MIN_COUNT` | 3 |
| `CONF_RETRACE_SHALLOW_FRAC` | 0.25 |
| `CONF_RETRACE_MODERATE_FRAC` | 0.38 |
| `CONF_VOL_RATIO_HIGH` | 2.0 |
| `CONF_VOL_RATIO_LOW` | 1.5 |
| `CONF_HIGH_MIN_POINTS` | 8 |
| `CONF_MEDIUM_MIN_POINTS` | 5 |

## Swings

Settled swing counts per scale; `insufficient` means fewer than 3 settled reversal swings, a history limit and not a detector failure.

| Ticker | TF | Bars | Raw pivots | Reversal settled | Converging settled | Reversal-scale patterns possible |
|--------|----|------|------------|------------------|--------------------|----------------------------------|
| BBCA | daily | 1141 | 225 | 40 | 40 | yes |
| BBCA | weekly | 245 | 58 | 13 | 13 | yes |
| BBCA | monthly | 57 | 13 | 2 | 2 | insufficient |
| BBRI | daily | 1141 | 258 | 46 | 46 | yes |
| BBRI | weekly | 245 | 62 | 13 | 13 | yes |
| BBRI | monthly | 57 | 15 | 1 | 1 | insufficient |
| CBDK | daily | 390 | 92 | 23 | 23 | yes |
| CBDK | weekly | 85 | 18 | 3 | 3 | yes |
| CBDK | monthly | 19 | 5 | 0 | 0 | insufficient |

## Patterns

| Ticker | TF | Family | Instances | Onsets per 100 bars (last WINDOW) | Active share (last WINDOW) | developing/confirmed/invalidated/expired | low/medium/high |
|--------|----|--------|-----------|-----------------------------------|----------------------------|------------------------------------------|------------------|
| BBCA | daily | ascending_triangle | 1 | 0.0 | 0.0% | 0/1/0/0 | 0/1/0 |
| BBCA | daily | descending_triangle | 5 | 0.4 | 18.0% | 0/2/3/0 | 2/3/0 |
| BBCA | daily | rising_wedge | 3 | 0.0 | 0.0% | 0/1/2/0 | 3/0/0 |
| BBCA | daily | pennant | 1 | 0.4 | 10.0% | 0/1/0/0 | 0/1/0 |
| BBCA | daily | cup_and_handle | 3 | 0.4 | 10.4% | 0/1/2/0 | 1/2/0 |
| BBCA | weekly | double_top | 1 | 0.4 | 6.5% | 0/0/1/0 | 0/1/0 |
| BBCA | weekly | ascending_triangle | 1 | 0.4 | 4.1% | 0/1/0/0 | 1/0/0 |
| BBCA | weekly | descending_triangle | 1 | 0.4 | 4.9% | 0/1/0/0 | 0/1/0 |
| BBCA | weekly | cup_and_handle | 1 | 0.4 | 4.1% | 0/1/0/0 | 1/0/0 |
| BBRI | daily | double_top | 1 | 0.0 | 0.0% | 0/1/0/0 | 1/0/0 |
| BBRI | daily | double_bottom | 1 | 0.0 | 0.0% | 0/1/0/0 | 1/0/0 |
| BBRI | daily | falling_wedge | 2 | 0.4 | 12.0% | 0/0/2/0 | 1/1/0 |
| BBRI | daily | pennant | 2 | 0.0 | 0.0% | 0/0/2/0 | 2/0/0 |
| BBRI | daily | cup_and_handle | 4 | 0.4 | 9.2% | 0/2/2/0 | 0/4/0 |
| BBRI | weekly | double_top | 1 | 0.4 | 8.2% | 0/0/1/0 | 1/0/0 |
| BBRI | weekly | double_bottom | 1 | 0.4 | 7.3% | 0/0/1/0 | 0/1/0 |
| BBRI | weekly | ascending_triangle | 1 | 0.4 | 5.3% | 0/1/0/0 | 1/0/0 |
| BBRI | weekly | descending_triangle | 1 | 0.4 | 4.1% | 0/1/0/0 | 1/0/0 |
| BBRI | weekly | falling_wedge | 1 | 0.4 | 4.1% | 0/1/0/0 | 1/0/0 |
| CBDK | daily | double_top | 1 | 0.4 | 10.8% | 0/0/1/0 | 1/0/0 |
| CBDK | daily | double_bottom | 1 | 0.0 | 8.4% | 0/1/0/0 | 0/1/0 |
| CBDK | daily | ascending_triangle | 1 | 0.4 | 9.2% | 0/1/0/0 | 0/1/0 |
| CBDK | daily | rising_wedge | 1 | 0.4 | 10.8% | 0/1/0/0 | 1/0/0 |
| CBDK | daily | falling_wedge | 4 | 1.6 | 30.8% | 0/2/2/0 | 0/4/0 |

## Any pattern

| Ticker | TF | Bars | Any-family active share | Conflict-day share |
|--------|----|------|-------------------------|--------------------|
| BBCA | daily | 1141 | 38.4% | 0.0% |
| BBCA | weekly | 245 | 15.5% | 4.1% |
| BBCA | monthly | 57 | 0.0% | 0.0% |
| BBRI | daily | 1141 | 21.2% | 0.0% |
| BBRI | weekly | 245 | 22.4% | 6.5% |
| BBRI | monthly | 57 | 0.0% | 0.0% |
| CBDK | daily | 390 | 57.6% | 9.2% |
| CBDK | weekly | 85 | 0.0% | 0.0% |
| CBDK | monthly | 19 | 0.0% | 0.0% |

## Family totals

A handful of tickers cannot prove a family never fires.

| Family | Instances | Coverage |
|--------|-----------|----------|
| double_top | 4 | tickers=3 of 3 |
| double_bottom | 3 | tickers=2 of 3 |
| head_and_shoulders | 0 | tickers=0 of 3 |
| inverse_head_and_shoulders | 0 | tickers=0 of 3 |
| ascending_triangle | 4 | tickers=3 of 3 |
| descending_triangle | 7 | tickers=2 of 3 |
| symmetrical_triangle | 0 | tickers=0 of 3 |
| rising_wedge | 4 | tickers=2 of 3 |
| falling_wedge | 7 | tickers=2 of 3 |
| bull_flag | 0 | tickers=0 of 3 |
| bear_flag | 0 | tickers=0 of 3 |
| pennant | 3 | tickers=2 of 3 |
| cup_and_handle | 8 | tickers=2 of 3 |

## Flags

- IMPLAUSIBLE: BBCA daily descending_triangle active on 18.0% of the last 250 bars
- IMPLAUSIBLE: CBDK daily falling_wedge active on 30.8% of the last 250 bars
- IMPLAUSIBLE: CBDK daily any pattern active on 57.6% of the last 250 bars

## Sensitivity

Each row changes exactly one parameter and holds the rest at the pattern_params.py values.

| Parameter | Value | TF | Instances | Onsets per 100 bars | Any-family active share |
|-----------|-------|----|-----------|---------------------|-------------------------|
| `SWING_MIN_ATR_REVERSAL` | 2.5 | daily | 36 | 1.9 | 49.5% |
| `SWING_MIN_ATR_REVERSAL` | 2.5 | weekly | 9 | 1.6 | 17.0% |
| `SWING_MIN_ATR_REVERSAL` | 3.0 (current) | daily | 31 | 1.6 | 39.1% |
| `SWING_MIN_ATR_REVERSAL` | 3.0 (current) | weekly | 9 | 1.6 | 16.2% |
| `SWING_MIN_ATR_REVERSAL` | 4.0 | daily | 28 | 1.5 | 33.2% |
| `SWING_MIN_ATR_REVERSAL` | 4.0 | weekly | 5 | 0.9 | 9.6% |
| `SWING_MIN_ATR_CONVERGING` | 1.5 | daily | 59 | 2.4 | 52.3% |
| `SWING_MIN_ATR_CONVERGING` | 1.5 | weekly | 18 | 3.1 | 27.0% |
| `SWING_MIN_ATR_CONVERGING` | 2.0 | daily | 57 | 2.4 | 51.5% |
| `SWING_MIN_ATR_CONVERGING` | 2.0 | weekly | 13 | 2.3 | 23.3% |
| `SWING_MIN_ATR_CONVERGING` | 3.0 (current) | daily | 31 | 1.6 | 39.1% |
| `SWING_MIN_ATR_CONVERGING` | 3.0 (current) | weekly | 9 | 1.6 | 16.2% |
| `TRENDLINE_TOL_ATR` | 0.25 | daily | 31 | 1.6 | 39.1% |
| `TRENDLINE_TOL_ATR` | 0.25 | weekly | 9 | 1.6 | 16.2% |
| `TRENDLINE_TOL_ATR` | 0.5 (current) | daily | 31 | 1.6 | 39.1% |
| `TRENDLINE_TOL_ATR` | 0.5 (current) | weekly | 9 | 1.6 | 16.2% |
| `TRENDLINE_TOL_ATR` | 1.0 | daily | 36 | 1.9 | 40.3% |
| `TRENDLINE_TOL_ATR` | 1.0 | weekly | 9 | 1.6 | 16.2% |
| `DOUBLE_SIMILARITY_ATR` | 0.5 | daily | 30 | 1.6 | 39.1% |
| `DOUBLE_SIMILARITY_ATR` | 0.5 | weekly | 9 | 1.6 | 16.2% |
| `DOUBLE_SIMILARITY_ATR` | 1.0 (current) | daily | 31 | 1.6 | 39.1% |
| `DOUBLE_SIMILARITY_ATR` | 1.0 (current) | weekly | 9 | 1.6 | 16.2% |
| `DOUBLE_SIMILARITY_ATR` | 1.5 | daily | 36 | 2.3 | 43.5% |
| `DOUBLE_SIMILARITY_ATR` | 1.5 | weekly | 9 | 1.6 | 16.2% |
| `POLE_MIN_ATR` | 4.0 | daily | 33 | 1.9 | 40.8% |
| `POLE_MIN_ATR` | 4.0 | weekly | 9 | 1.6 | 16.2% |
| `POLE_MIN_ATR` | 5.0 (current) | daily | 31 | 1.6 | 39.1% |
| `POLE_MIN_ATR` | 5.0 (current) | weekly | 9 | 1.6 | 16.2% |
| `POLE_MIN_ATR` | 6.0 | daily | 28 | 1.5 | 35.7% |
| `POLE_MIN_ATR` | 6.0 | weekly | 9 | 1.6 | 16.2% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.1 | daily | 31 | 1.6 | 38.8% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.1 | weekly | 9 | 1.6 | 15.7% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.25 (current) | daily | 31 | 1.6 | 39.1% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.25 (current) | weekly | 9 | 1.6 | 16.2% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.5 | daily | 31 | 1.6 | 39.1% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.5 | weekly | 9 | 1.6 | 16.3% |

## Reviewer notes

Regenerated in 22-16 after the operator-approved change `SWING_MIN_ATR_CONVERGING` 2.0 -> 3.0 (TA_ENGINE_VER 1.2.1). No other parameter or policy text was changed to make a flag disappear. The value 3.0 was applied as directed and not tuned further.

Before/after for the changed parameter (aggregate across fixtures, from the Sensitivity grid):

| Parameter | Value | TF | Instances | Onsets per 100 bars | Any-family active share |
|-----------|-------|----|-----------|---------------------|-------------------------|
| `SWING_MIN_ATR_CONVERGING` | 2.0 (before) | daily | 57 | 2.4 | 51.5% |
| `SWING_MIN_ATR_CONVERGING` | 2.0 (before) | weekly | 13 | 2.3 | 23.3% |
| `SWING_MIN_ATR_CONVERGING` | 3.0 (after) | daily | 31 | 1.6 | 39.1% |
| `SWING_MIN_ATR_CONVERGING` | 3.0 (after) | weekly | 9 | 1.6 | 16.2% |

Flags before (22-15, six) -> after (three remain):

- BBCA daily descending_triangle 32.4% -> 18.0% (still flagged)
- BBCA daily any pattern 59.2% -> 38.4% (cleared)
- BBRI daily falling_wedge 13.6% -> no longer flagged
- BBRI weekly falling_wedge 14.3% -> no longer flagged
- CBDK daily falling_wedge 23.2% -> 30.8% (worse, still flagged)
- CBDK daily any pattern 53.2% -> 57.6% (worse, still flagged)

Remaining IMPLAUSIBLE flags, awaiting operator re-review (none accepted by name):

- IMPLAUSIBLE: BBCA daily descending_triangle active on 18.0% of the last 250 bars
- IMPLAUSIBLE: CBDK daily falling_wedge active on 30.8% of the last 250 bars
- IMPLAUSIBLE: CBDK daily any pattern active on 57.6% of the last 250 bars
