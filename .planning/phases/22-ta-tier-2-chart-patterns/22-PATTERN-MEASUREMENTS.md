# Phase 22 Tier 2 pattern firing-rate measurements

Generated: 2026-09-10
TA_ENGINE_VER: 1.2.0
Active share and onset rate are over the last 250 bars of each timeframe; instances are full history.

Fixture windows:
- BBCA: 2021-12-01 to 2026-09-10 (1141 daily bars)
- BBRI: 2021-12-01 to 2026-09-10 (1141 daily bars)
- CBDK: 2025-01-13 to 2026-09-10 (390 daily bars)

Parameters (sign-off status lives in policy/ta-patterns.md):

| Parameter | Value |
|-----------|-------|
| `SWING_MIN_ATR_REVERSAL` | 3.0 |
| `SWING_MIN_ATR_CONVERGING` | 2.0 |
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
| BBCA | daily | 1141 | 225 | 40 | 86 | yes |
| BBCA | weekly | 245 | 58 | 13 | 23 | yes |
| BBCA | monthly | 57 | 13 | 2 | 6 | insufficient |
| BBRI | daily | 1141 | 258 | 46 | 106 | yes |
| BBRI | weekly | 245 | 62 | 13 | 21 | yes |
| BBRI | monthly | 57 | 15 | 1 | 3 | insufficient |
| CBDK | daily | 390 | 92 | 23 | 41 | yes |
| CBDK | weekly | 85 | 18 | 3 | 6 | yes |
| CBDK | monthly | 19 | 5 | 0 | 0 | insufficient |

## Patterns

| Ticker | TF | Family | Instances | Onsets per 100 bars (last WINDOW) | Active share (last WINDOW) | developing/confirmed/invalidated/expired | low/medium/high |
|--------|----|--------|-----------|-----------------------------------|----------------------------|------------------------------------------|------------------|
| BBCA | daily | descending_triangle | 6 | 0.8 | 32.4% | 0/3/3/0 | 3/3/0 |
| BBCA | daily | rising_wedge | 5 | 0.0 | 0.0% | 0/1/4/0 | 5/0/0 |
| BBCA | daily | falling_wedge | 3 | 0.4 | 8.8% | 0/2/1/0 | 2/1/0 |
| BBCA | daily | pennant | 1 | 0.4 | 10.0% | 0/1/0/0 | 0/1/0 |
| BBCA | daily | cup_and_handle | 3 | 0.4 | 10.4% | 0/1/2/0 | 1/2/0 |
| BBCA | weekly | double_top | 1 | 0.4 | 6.5% | 0/0/1/0 | 0/1/0 |
| BBCA | weekly | ascending_triangle | 1 | 0.4 | 4.1% | 0/1/0/0 | 1/0/0 |
| BBCA | weekly | descending_triangle | 1 | 0.4 | 7.8% | 0/1/0/0 | 0/1/0 |
| BBCA | weekly | rising_wedge | 1 | 0.4 | 4.1% | 0/0/1/0 | 1/0/0 |
| BBCA | weekly | cup_and_handle | 1 | 0.4 | 4.1% | 0/1/0/0 | 1/0/0 |
| BBRI | daily | double_top | 1 | 0.0 | 0.0% | 0/1/0/0 | 1/0/0 |
| BBRI | daily | double_bottom | 1 | 0.0 | 0.0% | 0/1/0/0 | 1/0/0 |
| BBRI | daily | ascending_triangle | 5 | 0.4 | 3.2% | 0/5/0/0 | 3/2/0 |
| BBRI | daily | descending_triangle | 3 | 0.8 | 12.0% | 0/2/1/0 | 3/0/0 |
| BBRI | daily | symmetrical_triangle | 1 | 0.4 | 11.2% | 0/1/0/0 | 1/0/0 |
| BBRI | daily | rising_wedge | 6 | 0.0 | 0.0% | 0/3/3/0 | 4/2/0 |
| BBRI | daily | falling_wedge | 6 | 0.8 | 13.6% | 0/3/3/0 | 6/0/0 |
| BBRI | daily | pennant | 2 | 0.0 | 0.0% | 0/0/2/0 | 2/0/0 |
| BBRI | daily | cup_and_handle | 4 | 0.4 | 9.2% | 0/2/2/0 | 0/4/0 |
| BBRI | weekly | double_top | 1 | 0.4 | 8.2% | 0/0/1/0 | 1/0/0 |
| BBRI | weekly | double_bottom | 1 | 0.4 | 7.3% | 0/0/1/0 | 0/1/0 |
| BBRI | weekly | ascending_triangle | 1 | 0.4 | 5.3% | 0/1/0/0 | 1/0/0 |
| BBRI | weekly | descending_triangle | 2 | 0.8 | 9.0% | 0/2/0/0 | 2/0/0 |
| BBRI | weekly | falling_wedge | 3 | 1.2 | 14.3% | 0/3/0/0 | 2/1/0 |
| CBDK | daily | double_top | 1 | 0.4 | 10.8% | 0/0/1/0 | 1/0/0 |
| CBDK | daily | double_bottom | 1 | 0.0 | 8.4% | 0/1/0/0 | 0/1/0 |
| CBDK | daily | ascending_triangle | 1 | 0.4 | 9.2% | 0/1/0/0 | 0/1/0 |
| CBDK | daily | descending_triangle | 1 | 0.0 | 7.2% | 0/0/1/0 | 1/0/0 |
| CBDK | daily | symmetrical_triangle | 1 | 0.0 | 0.0% | 1/0/0/1 | 0/1/0 |
| CBDK | daily | rising_wedge | 1 | 0.4 | 10.8% | 0/1/0/0 | 1/0/0 |
| CBDK | daily | falling_wedge | 4 | 1.2 | 23.2% | 0/2/2/0 | 2/2/0 |

## Any pattern

| Ticker | TF | Bars | Any-family active share | Conflict-day share |
|--------|----|------|-------------------------|--------------------|
| BBCA | daily | 1141 | 59.2% | 0.0% |
| BBCA | weekly | 245 | 22.4% | 4.1% |
| BBCA | monthly | 57 | 0.0% | 0.0% |
| BBRI | daily | 1141 | 42.0% | 0.0% |
| BBRI | weekly | 245 | 32.2% | 11.4% |
| BBRI | monthly | 57 | 0.0% | 0.0% |
| CBDK | daily | 390 | 53.2% | 16.4% |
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
| ascending_triangle | 8 | tickers=3 of 3 |
| descending_triangle | 13 | tickers=3 of 3 |
| symmetrical_triangle | 2 | tickers=2 of 3 |
| rising_wedge | 13 | tickers=3 of 3 |
| falling_wedge | 16 | tickers=3 of 3 |
| bull_flag | 0 | tickers=0 of 3 |
| bear_flag | 0 | tickers=0 of 3 |
| pennant | 3 | tickers=2 of 3 |
| cup_and_handle | 8 | tickers=2 of 3 |

## Flags

- IMPLAUSIBLE: BBCA daily descending_triangle active on 32.4% of the last 250 bars
- IMPLAUSIBLE: BBCA daily any pattern active on 59.2% of the last 250 bars
- IMPLAUSIBLE: BBRI daily falling_wedge active on 13.6% of the last 250 bars
- IMPLAUSIBLE: BBRI weekly falling_wedge active on 14.3% of the last 245 bars
- IMPLAUSIBLE: CBDK daily falling_wedge active on 23.2% of the last 250 bars
- IMPLAUSIBLE: CBDK daily any pattern active on 53.2% of the last 250 bars

## Sensitivity

Each row changes exactly one parameter and holds the rest at the pattern_params.py values.

| Parameter | Value | TF | Instances | Onsets per 100 bars | Any-family active share |
|-----------|-------|----|-----------|---------------------|-------------------------|
| `SWING_MIN_ATR_REVERSAL` | 2.5 | daily | 62 | 2.7 | 61.3% |
| `SWING_MIN_ATR_REVERSAL` | 2.5 | weekly | 13 | 2.3 | 24.2% |
| `SWING_MIN_ATR_REVERSAL` | 3.0 (current) | daily | 57 | 2.4 | 51.5% |
| `SWING_MIN_ATR_REVERSAL` | 3.0 (current) | weekly | 13 | 2.3 | 23.3% |
| `SWING_MIN_ATR_REVERSAL` | 4.0 | daily | 54 | 2.3 | 49.5% |
| `SWING_MIN_ATR_REVERSAL` | 4.0 | weekly | 9 | 1.6 | 18.8% |
| `SWING_MIN_ATR_CONVERGING` | 1.5 | daily | 59 | 2.4 | 52.3% |
| `SWING_MIN_ATR_CONVERGING` | 1.5 | weekly | 18 | 3.1 | 27.0% |
| `SWING_MIN_ATR_CONVERGING` | 2.0 (current) | daily | 57 | 2.4 | 51.5% |
| `SWING_MIN_ATR_CONVERGING` | 2.0 (current) | weekly | 13 | 2.3 | 23.3% |
| `SWING_MIN_ATR_CONVERGING` | 3.0 | daily | 31 | 1.6 | 39.1% |
| `SWING_MIN_ATR_CONVERGING` | 3.0 | weekly | 9 | 1.6 | 16.2% |
| `TRENDLINE_TOL_ATR` | 0.25 | daily | 56 | 2.3 | 50.9% |
| `TRENDLINE_TOL_ATR` | 0.25 | weekly | 13 | 2.3 | 23.3% |
| `TRENDLINE_TOL_ATR` | 0.5 (current) | daily | 57 | 2.4 | 51.5% |
| `TRENDLINE_TOL_ATR` | 0.5 (current) | weekly | 13 | 2.3 | 23.3% |
| `TRENDLINE_TOL_ATR` | 1.0 | daily | 59 | 2.4 | 50.9% |
| `TRENDLINE_TOL_ATR` | 1.0 | weekly | 13 | 2.3 | 23.3% |
| `DOUBLE_SIMILARITY_ATR` | 0.5 | daily | 56 | 2.4 | 51.5% |
| `DOUBLE_SIMILARITY_ATR` | 0.5 | weekly | 13 | 2.3 | 23.3% |
| `DOUBLE_SIMILARITY_ATR` | 1.0 (current) | daily | 57 | 2.4 | 51.5% |
| `DOUBLE_SIMILARITY_ATR` | 1.0 (current) | weekly | 13 | 2.3 | 23.3% |
| `DOUBLE_SIMILARITY_ATR` | 1.5 | daily | 62 | 3.1 | 56.4% |
| `DOUBLE_SIMILARITY_ATR` | 1.5 | weekly | 13 | 2.3 | 23.3% |
| `POLE_MIN_ATR` | 4.0 | daily | 59 | 2.7 | 51.5% |
| `POLE_MIN_ATR` | 4.0 | weekly | 13 | 2.3 | 23.3% |
| `POLE_MIN_ATR` | 5.0 (current) | daily | 57 | 2.4 | 51.5% |
| `POLE_MIN_ATR` | 5.0 (current) | weekly | 13 | 2.3 | 23.3% |
| `POLE_MIN_ATR` | 6.0 | daily | 54 | 2.3 | 48.9% |
| `POLE_MIN_ATR` | 6.0 | weekly | 13 | 2.3 | 23.3% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.1 | daily | 59 | 2.7 | 50.0% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.1 | weekly | 13 | 2.3 | 22.1% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.25 (current) | daily | 57 | 2.4 | 51.5% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.25 (current) | weekly | 13 | 2.3 | 23.3% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.5 | daily | 57 | 2.4 | 51.6% |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.5 | weekly | 13 | 2.3 | 23.5% |

## Reviewer notes

These notes are input for the operator gate (22-15). No parameter and no policy text was changed to make a flag disappear.

### Limitations

- Only n=3 fixtures (BBCA, BBRI, CBDK). The PANI, PTRO, AMMN and RAJA fixtures were not captured; use `--extra-fixtures DIR` to add them locally (not committed).
- Monthly sparsity is expected (RESEARCH Pitfall 8): 57, 57 and 19 monthly bars give 2, 1 and 0 settled reversal swings, so reversal-scale patterns are structurally impossible on monthly here. This is a history limit, not a detector failure.

### IMPLAUSIBLE flags and the parameters that move them

- IMPLAUSIBLE: BBCA daily descending_triangle active on 32.4% of the last 250 bars. The grid shows `SWING_MIN_ATR_CONVERGING` moving the any-family daily share most (2.0 -> 3.0 drops instances 57 -> 31 and share 51.5% -> 39.1%). `TRENDLINE_TOL_ATR` and `PATTERN_CONFIRM_MARGIN_ATR` barely move it.
- IMPLAUSIBLE: BBCA daily any pattern active on 59.2% of the last 250 bars. Same driver: `SWING_MIN_ATR_CONVERGING` (51.5% -> 39.1% at 3.0, aggregate across fixtures); also `SWING_MIN_ATR_REVERSAL` (2.5 -> 61.3%, 4.0 -> 49.5%) and `DOUBLE_SIMILARITY_ATR` (1.5 -> 56.4%).
- IMPLAUSIBLE: BBRI daily falling_wedge active on 13.6% of the last 250 bars (cap 12%, marginal). Driver: `SWING_MIN_ATR_CONVERGING`.
- IMPLAUSIBLE: BBRI weekly falling_wedge active on 14.3% of the last 245 bars (cap 12%, marginal). Driver: `SWING_MIN_ATR_CONVERGING` (weekly 1.5 -> 27.0%, 3.0 -> 16.2% any-family share).
- IMPLAUSIBLE: CBDK daily falling_wedge active on 23.2% of the last 250 bars. Driver: `SWING_MIN_ATR_CONVERGING`; CBDK has only 390 daily bars, so a few long-lived wedges dominate the share.
- IMPLAUSIBLE: CBDK daily any pattern active on 53.2% of the last 250 bars. Same drivers as the BBCA any-pattern flag.

Pattern: every flag is in the converging family (triangles and wedges), whose swing scale (`SWING_MIN_ATR_CONVERGING`) is the dominant sensitivity. Long-lived developing triangles and wedges appear to be the common cause.

### Families with zero instances across all fixtures

- head_and_shoulders
- inverse_head_and_shoulders
- bull_flag
- bear_flag

With n=3 this cannot show the detectors are broken or correct; head and shoulders needs 5 settled reversal swings in a window and flags need a pole of at least POLE_MIN_ATR. Treat as unverified rather than a pass.
