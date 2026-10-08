# TA Tier 2: Chart Patterns

This document is the human-authoritative rule set for the Tier 2 chart-pattern compute plane. The output is deterministic evidence computed by code from adjusted prices, the trading calendar and confirmed pivots. It never carries BUY, SELL or HOLD, a rating, a target or a prediction, and A-tier agents never rate (CLAUDE.md). textbook_bias is a fixed family classification, and confidence classifies how textbook a shape is; neither is a forecast.

Rule IDs are stable. `engine/ta/pattern_rules.py` and `engine/ta/pattern_params.py` mirror this file, `engine/tests/test_ta_pattern_policy_parity.py` enforces the match, and any rule or parameter change bumps `TA_ENGINE_VER`.

## Rules

### Significant swings (D-22-02)

- **SWING-01**: Significant swings are built only from the timeframe's confirmed k=2 pivots, processed in confirmation order (confirmed_date, then a high before a low on the same date), which equals formation order within one timeframe; no second pivot detector exists.
- **SWING-02**: The first usable pivot opens the series; a later pivot of the same kind as the last swing replaces it when it is more extreme, a higher high or a lower low; a pivot of the opposite kind is appended when its price differs from the last swing by at least the scale's SWING_MIN_ATR multiple of ATR14 at the pivot's confirmation bar; every other pivot is ignored.
- **SWING-03**: A pivot whose ATR14 at its confirmation bar is unavailable or zero is not usable and is ignored.
- **SWING-04**: Every swing except the last is settled, with settled_on equal to the confirmed_date of the pivot that appended the next swing; the last swing is provisional, may still be replaced, and is never a pattern anchor.
- **SWING-05**: The reversal scale (SWING_MIN_ATR_REVERSAL) anchors double tops and bottoms, head and shoulders and the cup's left rim and low; the converging scale (SWING_MIN_ATR_CONVERGING) anchors triangles and wedges; flags, pennants and the cup's right rim and handle use raw confirmed pivots, which never change once confirmed.

### Trendline convention (TA-14, D-22-01)

- **TL-01**: A boundary line passes through exactly two anchors, the first and the last same-kind swing of its pattern window; it is never a regression fit and never the two most extreme swings.
- **TL-02**: Every same-kind swing between a line's two anchors lies on the inner side of the line or beyond it by at most TRENDLINE_TOL_ATR times the reference ATR; one violation rejects the candidate, and the line is never re-fitted.
- **TL-03**: Lines are drawn in bar-index and price space using the timeframe's own bar index, so non-trading days never change a slope, and price is linear on the adjusted basis.
- **TL-04**: A line's slope is its price change per bar divided by the reference ATR; the line is flat when the absolute slope is at most FLAT_SLOPE_ATR_PER_BAR, rising when the slope is at least MIN_SLOPE_ATR_PER_BAR, falling when it is at most the negative of MIN_SLOPE_ATR_PER_BAR, and indeterminate otherwise.
- **TL-05**: A line's level at bar j is its straight-line projection from its two anchors to j; breakouts and invalidations compare closes with that level, while containment compares swing highs and lows.
- **TL-06**: Two lines converge when the upper line lies above the lower line at the first anchor bar and their vertical distance at the last anchor bar is positive and at most (1 - CONVERGENCE_MIN) times their distance at the first anchor bar.
- **TL-07**: Only engine/ta/trendlines.py constructs a line, and no pattern module fits lines of its own.

### Candidates and reporting

- **PAT-01**: Each candidate uses one reference ATR, ATR14 at its evaluation bar, and no candidate is evaluated while that ATR14 is unavailable or zero.
- **PAT-02**: A candidate is evaluated once, at the bar on whose close its last anchor becomes known, a settled swing on its settled_on and a raw pivot on its confirmed_date, using only bars and pivots through that bar; a candidate that fails a gate there is never created.
- **PAT-03**: An instance's identity is its family, timeframe and the formation dates of its anchors; an identity is created at most once, and its anchors, lines, reference ATR and gate-derived points never change afterwards.
- **PAT-04**: A candidate is not created when any close from its last anchor's bar through its evaluation bar is already beyond its invalidation level or, for a two-sided candidate, outside either line.
- **PAT-05**: Hard gates reject: a candidate failing any gate is never reported, not even as a low-confidence pattern, and confidence grades only candidates that passed every gate.
- **PAT-06**: Conflicts list every pair of reported developing or confirmed instances in one timeframe whose textbook_bias is one bullish and one bearish and whose anchor spans overlap, formatted <family>_vs_<family> in PATTERN_FAMILIES order; wedges and neutral instances are excluded, and no code resolves a conflict.
- **PAT-07**: An instance is reported from creation while developing and for PATTERN_REPORT_BARS bars after each transition, then it is retired and no longer evaluated; at most MAX_PATTERNS_REPORTED instances per timeframe are reported, the most recently created, ordered by creation bar, family order and anchor dates.
- **PAT-08**: Patterns are computed on demand from one timeframe's closed bars, its confirmed pivots, ATR14, vol_ratio and the Tier 1 trend by bar, and are never persisted.
- **PAT-09**: A triangle or wedge candidate is not created while a developing triangle or wedge instance exists in the timeframe, a flag or pennant candidate is not created while a developing flag or pennant instance exists, and a cup candidate is not created when a cup instance with the same left rim already exists.

### Lifecycle (TA-13)

- **PSTAT-01**: Status is replayed bar by bar from the bar after creation through as_of using closes of closed bars only, and an instance is developing until a transition.
- **PSTAT-02**: An instance is confirmed at the first close beyond its breakout or neckline level by more than PATTERN_CONFIRM_MARGIN_ATR times the reference ATR on a bar strictly after its creation bar; volume never gates confirmation.
- **PSTAT-03**: An instance is invalidated at the first close beyond its invalidation level, before or after confirmation; on one bar invalidation is checked before confirmation, and invalidated is terminal.
- **PSTAT-04**: After confirmation the invalidation level is frozen at its value on the confirmation bar, and a close back through the breakout level that does not reach the invalidation level is not an invalidation and belongs to Phase 23 (TA-17).
- **PSTAT-05**: A developing instance expires PATTERN_MAX_AGE_BARS bars after creation or, for triangles, wedges and pennants, at the first bar on which its lines meet, whichever comes first; expiry is terminal and an expired instance is never reported.
- **PSTAT-06**: Each instance carries at least one breakout or neckline level and at least one invalidation level as (role, side, price); line levels are projected to the as_of bar, except that a frozen invalidation level keeps its confirmation-bar value and an invalidated instance's levels are projected to its invalidation bar.
- **PSTAT-07**: A developing symmetrical triangle carries two sides, upward with the upper line as breakout and the lower line as invalidation and downward the reverse; a close beyond either line by the PSTAT-02 margin confirms that side without invalidating, and from then on only that side's levels remain.

### Confidence (TA-11, TA-12)

- **CONF-01**: Confidence is an ordinal band, low, medium or high, built from integer points of six named components; it classifies how textbook a shape is and is never a probability or a percentage.
- **CONF-02**: The components and their point ranges are swing_prominence 0-2, similarity 0-2, duration 0-1, reaction_depth 0-2, trend_context 0-1 and breakout_volume 0-2, and every event carries all six as (name, points) pairs in that order.
- **CONF-03**: The band is high at CONF_HIGH_MIN_POINTS points or more, medium at CONF_MEDIUM_MIN_POINTS or more, and low otherwise.
- **CONF-04**: A family ceiling caps the band: cup_and_handle never exceeds medium and every other family may reach high; the ceiling is applied only in engine/ta/pattern_confidence.py, the only module that builds a pattern event, and every event reports confidence_ceiling and ceiling_applied.
- **CONF-05**: A move scores 2 when it is at least CONF_MOVE_HIGH_ATR times the reference ATR, 1 when it is at least CONF_MOVE_LOW_ATR times it, and 0 otherwise; swing_prominence scores the move into the pattern, from the same-scale swing before the first anchor to the first anchor, and is 0 when no earlier swing exists.
- **CONF-06**: duration scores 1 when the pattern's bar span is at least its family's minimum plus a quarter of the range and at most its maximum minus a quarter of the range, and 0 otherwise; the ranges are REVERSAL_MIN_SPAN_BARS to PATTERN_MAX_SPAN_BARS for double tops, double bottoms and head and shoulders, TRIANGLE_MIN_BARS to PATTERN_MAX_SPAN_BARS for triangles and wedges, FLAG_MIN_BARS to FLAG_MAX_BARS for flags and pennants, and CUP_MIN_BARS to CUP_MAX_BARS for the cup.
- **CONF-07**: trend_context scores 1 when the same timeframe's Tier 1 trend at the creation bar is the family's textbook precondition, bullish before a double top, head and shoulders or rising wedge, bearish before a double bottom, inverse head and shoulders or falling wedge, bullish for an ascending triangle, bull flag, upward pennant or cup, bearish for a descending triangle, bear flag or downward pennant, and bullish or bearish for a symmetrical triangle; otherwise 0.
- **CONF-08**: breakout_volume scores 0 until confirmation; at confirmation it scores 2 when the confirmation bar's vol_ratio is at least CONF_VOL_RATIO_HIGH, 1 when it is at least CONF_VOL_RATIO_LOW, and 0 otherwise or when vol_ratio is unavailable, and it never gates confirmation.
- **CONF-09**: A similarity gap scores 2 when it is at most CONF_SIMILARITY_TIGHT_FRAC of its gate tolerance, 1 when it is at most CONF_SIMILARITY_LOOSE_FRAC of it, and 0 otherwise.
- **CONF-10**: Line families score similarity 2 when both lines have at least CONF_TOUCH_MIN_COUNT touches, 1 when one line has, and 0 otherwise; a touch is a same-kind swing, anchors included, within TRENDLINE_TOL_ATR times the reference ATR of the line at its bar.

### Double top and double bottom (TA-08)

- **DBL-01**: A double top is three consecutive settled reversal-scale swings, high P1, low N and high P2; a double bottom is low P1, high N and low P2.
- **DBL-02**: The absolute difference between P1 and P2 is at most DOUBLE_SIMILARITY_ATR times the reference ATR.
- **DBL-03**: P2's bar is at least REVERSAL_MIN_SPAN_BARS and at most PATTERN_MAX_SPAN_BARS bars after P1's bar.
- **DBL-04**: The neckline is N's price, broken downward for a double top and upward for a double bottom; the invalidation level is the higher of P1 and P2 for a top and the lower of them for a bottom.
- **DBL-05**: A double top or bottom scores similarity from the P1-P2 difference against the DBL-02 tolerance under CONF-09 and reaction_depth from the smaller of the P1-N and P2-N distances under CONF-05; its height is the distance from the invalidation level to the neckline.

### Head and shoulders (TA-08)

- **HS-01**: A head and shoulders is five consecutive settled reversal-scale swings, high LS, low T1, high H, low T2 and high RS; an inverse head and shoulders is low LS, high T1, low H, high T2 and low RS.
- **HS-02**: The head is beyond the more extreme shoulder, above it for a head and shoulders and below it for an inverse, by at least HS_HEAD_PROMINENCE_ATR times the reference ATR, and the absolute difference between LS and RS is at most HS_SHOULDER_TOL_ATR times the reference ATR.
- **HS-03**: The neckline is the line through T1 and T2, its absolute slope is at most NECKLINE_MAX_SLOPE_ATR_PER_BAR, and RS's bar is at least REVERSAL_MIN_SPAN_BARS and at most PATTERN_MAX_SPAN_BARS bars after LS's bar.
- **HS-04**: The neckline projected to the bar is broken downward for a head and shoulders and upward for an inverse, and the invalidation level is the head's price.
- **HS-05**: A head and shoulders scores similarity from the LS-RS difference against the HS-02 tolerance under CONF-09 and reaction_depth from the distance between the head and the neckline at the head's bar under CONF-05, which is also its height.

### Triangles and wedges (TA-09, TA-10)

- **TRI-01**: Triangle and wedge candidates are trailing runs of 6, 5 or 4 consecutive settled converging-scale swings whose last swing settled on the evaluation bar; the longest run passing every gate becomes the candidate, so at most one triangle or wedge candidate is evaluated per bar.
- **TRI-02**: The upper line joins the run's first and last highs and the lower line its first and last lows, both lines pass containment and converge, and the run spans at least TRIANGLE_MIN_BARS and at most PATTERN_MAX_SPAN_BARS bars from its first to its last swing.
- **TRI-03**: The geometry table classifies the two slopes: flat upper and rising lower is ascending_triangle; falling upper and flat lower is descending_triangle; falling upper and rising lower whose absolute slopes have a ratio, upper over lower, between SYMMETRY_SLOPE_RATIO_MIN and SYMMETRY_SLOPE_RATIO_MAX is symmetrical_triangle; rising upper and a steeper rising lower is rising_wedge; falling lower and a steeper falling upper is falling_wedge; every other combination, including any indeterminate slope, is no pattern.
- **TRI-04**: An ascending triangle breaks upward through the upper line with the lower line as invalidation, a descending triangle breaks downward through the lower line with the upper line as invalidation, and a symmetrical triangle carries both sides under PSTAT-07.
- **TRI-05**: Triangles and wedges score similarity from line touches under CONF-10 and reaction_depth from the vertical distance between the lines at the first anchor bar under CONF-05, which is also their height.
- **WEDGE-01**: A rising wedge breaks downward through the lower line with the run's last swing high as its invalidation level, and a falling wedge breaks upward through the upper line with the run's last swing low as its invalidation level.
- **WEDGE-02**: rising_wedge carries textbook_bias bearish and falling_wedge bullish as a fixed family classification, never a forecast, and wedges are excluded from conflict pairing.

### Flags and pennants (TA-09)

- **FLAG-01**: A pole ends at a raw confirmed pivot, a high for an upward pole and a low for a downward one; it starts at the lowest close for an upward pole, or the highest close for a downward one, among the POLE_MAX_BARS bars before the pole-end bar, and its height, the absolute difference between the pole-end bar's close and the start close, is at least POLE_MIN_ATR times the reference ATR.
- **FLAG-02**: The consolidation anchors are the pole-end pivot and the raw confirmed pivots formed after it; a flag or pennant candidate is evaluated at each bar on which such a pivot is confirmed once at least two highs and two lows exist, with the upper line through the first and last consolidation highs and the lower line through the first and last consolidation lows.
- **FLAG-03**: The consolidation spans at least FLAG_MIN_BARS and at most FLAG_MAX_BARS bars from the pole-end bar to its last anchor and at most FLAG_POLE_BARS_MULTIPLE times the pole's bar count, and its retracement, the furthest consolidation pivot against the pole measured from the pole-end close as a fraction of the pole height, is at most FLAG_MAX_RETRACE.
- **FLAG-04**: A bull flag has an upward pole and a bear flag a downward pole; both lines pass containment, they do not converge, their slopes differ by at most FLAG_PARALLEL_TOL_ATR_PER_BAR, and neither slope runs in the pole's direction by more than FLAT_SLOPE_ATR_PER_BAR.
- **FLAG-05**: A pennant has a pole in either direction, both lines pass containment and converge, the upper line's slope is negative and the lower line's slope is positive.
- **FLAG-06**: A bull flag breaks upward through the upper line with the lowest consolidation low as invalidation, a bear flag breaks downward through the lower line with the highest consolidation high as invalidation, and a pennant breaks through the line on its pole's side with the opposite line as invalidation; a pennant's textbook_bias follows its pole.
- **FLAG-07**: Flags and pennants score swing_prominence from the pole height under CONF-05, similarity from line touches under CONF-10, and reaction_depth 2 when the retracement is at most CONF_RETRACE_SHALLOW_FRAC, 1 when it is at most CONF_RETRACE_MODERATE_FRAC and 0 otherwise; their height is the pole height.

### Cup and handle (TA-11)

- **CUP-01**: The left rim is a settled reversal-scale swing high and the cup low is the next settled swing low; the handle low is a raw confirmed pivot low formed after the cup low, and the right rim is the last raw confirmed pivot high formed after the cup low and before the handle low; a cup is evaluated at the bar on which a handle low is confirmed.
- **CUP-02**: The cup spans at least CUP_MIN_BARS and at most CUP_MAX_BARS bars from the left rim to the right rim, the rims differ by at most CUP_RIM_TOL_ATR times the reference ATR, and the depth, the left rim minus the cup low as a percent of the left rim, lies between CUP_DEPTH_PCT_MIN and CUP_DEPTH_PCT_MAX.
- **CUP-03**: At least CUP_DWELL_MIN_BARS bars between the rims have a low within CUP_DWELL_BAND_PCT percent above the cup low; this dwell count is this project's proxy for a rounded rather than V-shaped bottom, not a literature test.
- **CUP-04**: The handle's depth, the right rim minus the handle low, is at most CUP_HANDLE_MAX_DEPTH_FRAC of the left rim minus the cup low, and its duration from the right rim's bar to the handle low's bar is at most CUP_HANDLE_MAX_DURATION_FRAC of the cup's bar span.
- **CUP-05**: The breakout level is the right rim's price, broken upward, and the invalidation level is the handle low.
- **CUP-06**: The cup scores similarity from the rim difference against the CUP-02 tolerance under CONF-09 and reaction_depth from the left rim minus the cup low under CONF-05, which is also its height, and its band is capped under CONF-04.

## Parameters

| Name | Value | Rules | Status |
|---|---|---|---|
| `SWING_MIN_ATR_REVERSAL` | 3.0 | SWING-02, SWING-05 | APPROVED |
| `SWING_MIN_ATR_CONVERGING` | 3.0 | SWING-02, SWING-05 | APPROVED |
| `TRENDLINE_TOL_ATR` | 0.5 | TL-02, CONF-10 | APPROVED |
| `FLAT_SLOPE_ATR_PER_BAR` | 0.02 | TL-04, FLAG-04 | APPROVED |
| `MIN_SLOPE_ATR_PER_BAR` | 0.04 | TL-04 | APPROVED |
| `CONVERGENCE_MIN` | 0.30 | TL-06 | APPROVED |
| `SYMMETRY_SLOPE_RATIO_MIN` | 0.5 | TRI-03 | APPROVED |
| `SYMMETRY_SLOPE_RATIO_MAX` | 2.0 | TRI-03 | APPROVED |
| `DOUBLE_SIMILARITY_ATR` | 1.0 | DBL-02, DBL-05 | APPROVED |
| `REVERSAL_MIN_SPAN_BARS_DAILY` | 10 | DBL-03, HS-03, CONF-06 | APPROVED |
| `REVERSAL_MIN_SPAN_BARS_WEEKLY` | 5 | DBL-03, HS-03, CONF-06 | APPROVED |
| `REVERSAL_MIN_SPAN_BARS_MONTHLY` | 3 | DBL-03, HS-03, CONF-06 | APPROVED |
| `PATTERN_MAX_SPAN_BARS_DAILY` | 130 | DBL-03, HS-03, TRI-02, CONF-06 | APPROVED |
| `PATTERN_MAX_SPAN_BARS_WEEKLY` | 52 | DBL-03, HS-03, TRI-02, CONF-06 | APPROVED |
| `PATTERN_MAX_SPAN_BARS_MONTHLY` | 24 | DBL-03, HS-03, TRI-02, CONF-06 | APPROVED |
| `HS_HEAD_PROMINENCE_ATR` | 1.0 | HS-02 | APPROVED |
| `HS_SHOULDER_TOL_ATR` | 1.5 | HS-02, HS-05 | APPROVED |
| `NECKLINE_MAX_SLOPE_ATR_PER_BAR` | 0.15 | HS-03 | APPROVED |
| `TRIANGLE_MIN_BARS_DAILY` | 21 | TRI-02, CONF-06 | APPROVED |
| `TRIANGLE_MIN_BARS_WEEKLY` | 10 | TRI-02, CONF-06 | APPROVED |
| `TRIANGLE_MIN_BARS_MONTHLY` | 6 | TRI-02, CONF-06 | APPROVED |
| `POLE_MIN_ATR` | 5.0 | FLAG-01 | APPROVED |
| `POLE_MAX_BARS_DAILY` | 10 | FLAG-01 | APPROVED |
| `POLE_MAX_BARS_WEEKLY` | 6 | FLAG-01 | APPROVED |
| `POLE_MAX_BARS_MONTHLY` | 4 | FLAG-01 | APPROVED |
| `FLAG_MIN_BARS_DAILY` | 5 | FLAG-03, CONF-06 | APPROVED |
| `FLAG_MIN_BARS_WEEKLY` | 4 | FLAG-03, CONF-06 | APPROVED |
| `FLAG_MIN_BARS_MONTHLY` | 4 | FLAG-03, CONF-06 | APPROVED |
| `FLAG_MAX_BARS_DAILY` | 20 | FLAG-03, CONF-06 | APPROVED |
| `FLAG_MAX_BARS_WEEKLY` | 9 | FLAG-03, CONF-06 | APPROVED |
| `FLAG_MAX_BARS_MONTHLY` | 5 | FLAG-03, CONF-06 | APPROVED |
| `FLAG_POLE_BARS_MULTIPLE` | 3 | FLAG-03 | APPROVED |
| `FLAG_MAX_RETRACE` | 0.50 | FLAG-03 | APPROVED |
| `FLAG_PARALLEL_TOL_ATR_PER_BAR` | 0.03 | FLAG-04 | APPROVED |
| `CUP_MIN_BARS_DAILY` | 30 | CUP-02, CONF-06 | APPROVED |
| `CUP_MIN_BARS_WEEKLY` | 7 | CUP-02, CONF-06 | APPROVED |
| `CUP_MIN_BARS_MONTHLY` | 6 | CUP-02, CONF-06 | APPROVED |
| `CUP_MAX_BARS_DAILY` | 325 | CUP-02, CONF-06 | APPROVED |
| `CUP_MAX_BARS_WEEKLY` | 65 | CUP-02, CONF-06 | APPROVED |
| `CUP_MAX_BARS_MONTHLY` | 15 | CUP-02, CONF-06 | APPROVED |
| `CUP_RIM_TOL_ATR` | 1.5 | CUP-02, CUP-06 | APPROVED |
| `CUP_DEPTH_PCT_MIN` | 12 | CUP-02 | APPROVED |
| `CUP_DEPTH_PCT_MAX` | 50 | CUP-02 | APPROVED |
| `CUP_DWELL_MIN_BARS_DAILY` | 5 | CUP-03 | APPROVED |
| `CUP_DWELL_MIN_BARS_WEEKLY` | 3 | CUP-03 | APPROVED |
| `CUP_DWELL_MIN_BARS_MONTHLY` | 2 | CUP-03 | APPROVED |
| `CUP_DWELL_BAND_PCT` | 3 | CUP-03 | APPROVED |
| `CUP_HANDLE_MAX_DEPTH_FRAC` | 0.33 | CUP-04 | APPROVED |
| `CUP_HANDLE_MAX_DURATION_FRAC` | 0.33 | CUP-04 | APPROVED |
| `PATTERN_CONFIRM_MARGIN_ATR` | 0.25 | PSTAT-02, PSTAT-07 | APPROVED |
| `PATTERN_MAX_AGE_BARS_DAILY` | 60 | PSTAT-05 | APPROVED |
| `PATTERN_MAX_AGE_BARS_WEEKLY` | 26 | PSTAT-05 | APPROVED |
| `PATTERN_MAX_AGE_BARS_MONTHLY` | 12 | PSTAT-05 | APPROVED |
| `PATTERN_REPORT_BARS_DAILY` | 20 | PAT-07 | APPROVED |
| `PATTERN_REPORT_BARS_WEEKLY` | 8 | PAT-07 | APPROVED |
| `PATTERN_REPORT_BARS_MONTHLY` | 4 | PAT-07 | APPROVED |
| `MAX_PATTERNS_REPORTED` | 6 | PAT-07 | APPROVED |
| `CONF_MOVE_HIGH_ATR` | 6.0 | CONF-05 | APPROVED |
| `CONF_MOVE_LOW_ATR` | 4.0 | CONF-05 | APPROVED |
| `CONF_SIMILARITY_TIGHT_FRAC` | 0.33 | CONF-09 | APPROVED |
| `CONF_SIMILARITY_LOOSE_FRAC` | 0.67 | CONF-09 | APPROVED |
| `CONF_TOUCH_MIN_COUNT` | 3 | CONF-10 | APPROVED |
| `CONF_RETRACE_SHALLOW_FRAC` | 0.25 | FLAG-07 | APPROVED |
| `CONF_RETRACE_MODERATE_FRAC` | 0.38 | FLAG-07 | APPROVED |
| `CONF_VOL_RATIO_HIGH` | 2.0 | CONF-08 | APPROVED |
| `CONF_VOL_RATIO_LOW` | 1.5 | CONF-08 | APPROVED |
| `CONF_HIGH_MIN_POINTS` | 8 | CONF-03 | APPROVED |
| `CONF_MEDIUM_MIN_POINTS` | 5 | CONF-03 | APPROVED |

## Decisions

- **D-22-01**: (trendline convention, TA-14, research A3): a boundary line passes through exactly two anchors, the FIRST and the LAST same-kind swing of the pattern window (not the two most extreme, not a regression); intermediate same-kind swings must be contained within TRENDLINE_TOL_ATR x reference ATR or the candidate is rejected without re-fitting; lines live in (bar index, price) space of the timeframe's own bars; slope is measured in reference-ATR per bar; price is linear on the adjusted basis; only engine/ta/trendlines.py constructs a line. Rules TL-01..TL-07. [APPROVED 2026-10-08]
- **D-22-02**: (swing significance, research A1/A2, Open Q1): chart patterns anchor on an ATR zigzag over the SAME confirmed k=2 pivots (no second detector), at two declared scales (reversal 3.0 ATR, converging 2.0 ATR), split into an append-only settled prefix and a provisional tail that is never an anchor. Flags, pennants and the cup's right rim and handle use raw confirmed pivots, which never change once confirmed. Tier 1 zones keep using raw pivots, so pattern anchors and zone anchors are different swing sets and A2 (Phase 25) must not conflate them. Planning-time measurement: BBCA daily 225 raw pivots -> 91/45/23 swings at 2x/3x/4x ATR; weekly 58 -> 21/15/4. [APPROVED 2026-10-08]
- **D-22-03**: (replay order, research A14): pivots are processed in confirmation order (confirmed_date, then high before low). Because confirmed_date is the close of the bar FRACTAL_K bars after the pivot bar in the same timeframe, this equals formation order; plan 22-02 pins it with a test on every committed fixture. [APPROVED 2026-10-08]
- **D-22-04**: (confirmation, research A4): confirmed = first close beyond the breakout/neckline level by more than PATTERN_CONFIRM_MARGIN_ATR x reference ATR, strictly after the creation bar. Volume never gates confirmation; breakout-bar vol_ratio is a confidence component only. Volume confirmation proper is Phase 23 (TA-15). [APPROVED 2026-10-08]
- **D-22-05**: (invalidation boundary, research A5): invalidated = a close beyond the family's structural invalidation level at any time before retirement, before or after confirmation; after confirmation the invalidation level is frozen at its confirmation-bar value. A close back through the breakout level that does not reach the invalidation level is failed-breakout territory and belongs to Phase 23 (TA-17). [APPROVED 2026-10-08]
- **D-22-06**: (confidence, research A6, TA-12): six named components with integer points (max 10), ordinal band high >= 8, medium >= 5, else low; never a percentage. A developing pattern scores 0 on breakout_volume, so it reaches high only when every other component is at its maximum. [APPROVED 2026-10-08]
- **D-22-07**: (cup ceiling, research A7, TA-11): cup_and_handle never exceeds medium. The ceiling is applied in exactly one module, engine/ta/pattern_confidence.py, which is also the only module that constructs a PatternEvent. Component maxima are not altered for the cup (one component vocabulary across families). Every event exposes confidence_ceiling and ceiling_applied so Phase 24 can refuse a cup-only high-confidence setup. [APPROVED 2026-10-08]
- **D-22-08**: (candidate scheduling, research A9): a candidate is evaluated once, at the bar on whose close its last anchor becomes known; identity is (family, timeframe, anchor formation dates); status is replayed bar by bar. At most one developing triangle-or-wedge and one developing flag-or-pennant instance per timeframe; one cup per left rim. [APPROVED 2026-10-08]
- **D-22-09**: (persistence and version, research A10): patterns are computed on demand and never persisted (no dual-write; D-21-01 precedent). TA_ENGINE_VER moves 1.1.1 -> 1.2.0 in plan 22-12 when patterns join the evidence (minor: outputs added). Re-stamping live ta_pivots is an operator step in plan 22-15. [APPROVED 2026-10-08]
- **D-22-10**: (separate files): Tier 2 rules, parameters and policy live in pattern_rules.py, pattern_params.py and policy/ta-patterns.md so the Tier 1 parity test (34 rules, 29 params) is untouched. [APPROVED 2026-10-08]
- **D-22-11**: (wedge bias and conflicts, research A11, Open Q3): rising_wedge carries textbook_bias bearish and falling_wedge bullish as a fixed classification, never a forecast; wedges are excluded from conflict pairing. [APPROVED 2026-10-08]
- **D-22-12**: (symmetrical triangle levels, Open Q2): a developing symmetrical triangle carries two sides (up: breakout upper line, invalidation lower line; down: the reverse); a close beyond either line by the margin confirms that side. [APPROVED 2026-10-08]
- **D-22-13**: (timeframes, Open Q4): every family runs on daily, weekly and monthly; monthly is expected to be mostly empty, and no threshold is tuned to monthly. [APPROVED 2026-10-08]
- **D-22-14**: (instrumentation, research A8): the firing-rate report flags IMPLAUSIBLE when one family is active on more than PATTERN_ACTIVE_SHARE_MAX = 0.12 of the last 250 bars of a ticker and timeframe, or any family on more than ANY_PATTERN_ACTIVE_SHARE_MAX = 0.50. Both caps live in scripts/ta_pattern_report.py and are mirrored in the policy's Instrumentation section. A threshold edit after the first measurement requires a TA_ENGINE_VER bump and a sensitivity-grid entry. [APPROVED 2026-10-08]
- **D-22-15**: (measured move): Phase 22 emits only the raw pattern height as a fact; measured-move zones are Phase 24 (TA-21). [APPROVED 2026-10-08]
- **D-22-16**: (cup right rim and handle on raw pivots): a shallow handle rarely moves price 3 ATR, so the right rim would almost never settle as a reversal-scale swing. The right rim and handle low are therefore raw confirmed pivots (immutable once confirmed), while the left rim and cup low are settled reversal-scale swings. [APPROVED 2026-10-08]

## Instrumentation

- `PATTERN_ACTIVE_SHARE_MAX` = 0.12: a family active on more than this share of the last 250 bars of a ticker and timeframe is flagged IMPLAUSIBLE.
- `ANY_PATTERN_ACTIVE_SHARE_MAX` = 0.50: any family active on more than this share is flagged IMPLAUSIBLE.

The caps live in scripts/ta_pattern_report.py; a flagged family is evidence the threshold is wrong, not a finding (ROADMAP Phase 22 criterion 5).

## Known limitations

- ATR spanning the April 2025 ARA/ARB band change blends regimes (no price_band table).
- Adjusted prices sit off the tick grid, so levels are adjusted-basis prices.
- Monthly rarely holds enough settled swings and insufficient is a normal outcome (planning-time BBCA weekly 58 raw pivots -> 15 swings at 3x ATR, CBDK weekly 18 -> 5).
- The cup's dwell count is a project convention, not a literature U-versus-V test (the reason for its ceiling).
- Anchors wait for their swing to settle, so a pattern is created later than a chart reader would draw it and created_on discloses that lag.
- The real-ticker firing review covers the committed fixtures (BBCA, BBRI, CBDK) and synthetic fixtures are ground truth for geometry only.

## Out of scope

- Channels, rectangles and triple tops as named families.
- Volume confirmation, divergence, failed-breakout linkage and momentum conflicts (Phase 23).
- Measured-move zones, setups, scenarios and the composite score (Phase 24).
- A2 and MCP exposure (Phase 25).
- The screener (Phase 27).

## Foundation sign-off

2026-10-08, option `approve-foundation` (operator reply: "approve-foundation (Recommended)"). Approved: parameters SWING_MIN_ATR_REVERSAL, SWING_MIN_ATR_CONVERGING, TRENDLINE_TOL_ATR, FLAT_SLOPE_ATR_PER_BAR, MIN_SLOPE_ATR_PER_BAR, CONVERGENCE_MIN; decisions D-22-01, D-22-02, D-22-03, D-22-06, D-22-07, D-22-16. All other decisions and parameters stay ASSUMED until plan 22-15.

## Operator sign-off

2026-10-08, option `change-values` (operator reply: "change-values (Recommended)": raise SWING_MIN_ATR_CONVERGING toward 3.0, the dominant driver in the sensitivity grid). All other parameters and decisions D-22-04, D-22-05, D-22-08..D-22-15 are APPROVED as measured. SWING_MIN_ATR_CONVERGING returns to ASSUMED until plan 22-16 applies the change and re-reviews the flags.

- Pending value change: SWING_MIN_ATR_CONVERGING 2.0 -> 3.0
- No flags accepted. All six IMPLAUSIBLE flags are routed to the value change and re-review in plan 22-16:
  - IMPLAUSIBLE: BBCA daily descending_triangle active on 32.4% of the last 250 bars
  - IMPLAUSIBLE: BBCA daily any pattern active on 59.2% of the last 250 bars
  - IMPLAUSIBLE: BBRI daily falling_wedge active on 13.6% of the last 250 bars
  - IMPLAUSIBLE: BBRI weekly falling_wedge active on 14.3% of the last 245 bars
  - IMPLAUSIBLE: CBDK daily falling_wedge active on 23.2% of the last 250 bars
  - IMPLAUSIBLE: CBDK daily any pattern active on 53.2% of the last 250 bars
- Unverified (zero instances on n=3 fixtures): head_and_shoulders, inverse_head_and_shoulders, bull_flag, bear_flag.

- Re-review 22-16 (2026-10-08), option approve-all ("Accept flags by name"): SWING_MIN_ATR_CONVERGING 3.0 approved (TA_ENGINE_VER 1.2.1). Flags cut from 6 to 3; the remaining three are accepted by name as a deliberate exception to criterion 5 (CBDK has only 390 daily bars so a few long-lived wedges dominate; raising the swing scale did not help CBDK).
- Accepted flag: IMPLAUSIBLE: BBCA daily descending_triangle active on 18.0% of the last 250 bars
- Accepted flag: IMPLAUSIBLE: CBDK daily falling_wedge active on 30.8% of the last 250 bars
- Accepted flag: IMPLAUSIBLE: CBDK daily any pattern active on 57.6% of the last 250 bars
