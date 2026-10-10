# TA Tier 3: Confirmation Signals

This document is the human-authoritative rule set for the Tier 3 confirmation compute plane. The output is deterministic evidence computed by code from adjusted prices, RAW turnover, the trading calendar and the Tier 1 and Tier 2 outputs. It never carries BUY, SELL or HOLD, a rating, a target or a prediction, and A-tier agents never rate (CLAUDE.md). Volume, divergence and failure evidence qualifies what Tiers 1-2 detected; it never changes a Tier 1 status or a Tier 2 confidence. Conflicts are listed, never resolved: no code ranks, weights, nets or resolves a conflict into a direction.

Rule IDs are stable. `engine/ta/confirm_rules.py` and `engine/ta/confirm_params.py` mirror this file, `engine/tests/test_ta_confirmation_policy_parity.py` enforces the match, and any rule or parameter change bumps `TA_ENGINE_VER`.

## Rules

### Momentum series (TA-15, TA-16)

- **MOM-01**: Tier 3 computes RSI14, the MACD line, signal and histogram (MACD_FAST_PERIOD, MACD_SLOW_PERIOD, MACD_SIGNAL_PERIOD) and OBV per timeframe over closed bars only, with the same TA-Lib calls and periods as the stored daily indicators row, so a daily value equals the stored value; a value whose history is too short is unavailable, never computed over a shortened window.
- **MOM-02**: OBV uses the adjusted share volume; the liquidity context adtv20_idr is the median of the RAW IDR turnover of the last 20 daily bars, reported on the daily timeframe only and never derived from close times volume or from the adjusted series.
- **MOM-03**: vol_ma20 and vol_ratio are never recomputed by Tier 3; every volume ratio Tier 3 reports or compares is read from the Tier 1 timeframe indicators.
- **MOM-04**: The momentum state at the as-of bar carries RSI14, the MACD line, signal and histogram, the number of consecutive bars ending at the as-of bar on which the histogram rose and on which it fell, the RSI14 change over the last MOMENTUM_SLOPE_BARS bars, and on daily only the percent distance of the close from the Tier 1 SMA200.

### Volume confirmation (TA-15)

- **VOL-01**: Volume quality is unavailable when vol_ratio is unavailable, strong at or above CONF_VOL_RATIO_HIGH, adequate at or above BREAKOUT_VOL_RATIO_MIN and weak otherwise; both thresholds are read from the Tier 1 and Tier 2 parameter files and never redefined, so a Tier 1 confirmed breakout is never reported with weak or unavailable volume.
- **VOL-02**: For every reported Tier 1 breakout and breakdown, Tier 3 reports the trigger's vol_ratio and quality, volume_confirmed (vol_ratio at or above BREAKOUT_VOL_RATIO_MIN), price_confirmed (unavailable while the Tier 1 status is developing, otherwise true when the status is not failed and distance_atr is at least BREAKOUT_DIST_ATR_MIN) and obv_agrees (the OBV change over the VOL_OBV_BARS bars ending at the trigger bar has the sign of the move); the Tier 1 status is never changed.
- **VOL-03**: For every reported pattern with a confirmation bar, Tier 3 reports vol_ratio at that bar and its quality; Tier 2 confidence is never changed.
- **VOL-04**: Trend volume is reported only when the trend at the as-of bar is bullish or bearish: over the last TREND_VOLUME_BARS bars it reports the OBV change, whether its sign matches the trend, and the mean vol_ratio of bars closing with and against the trend; the label is volume_supports_trend when OBV agrees and the with-trend mean exceeds the against-trend mean, volume_diverges_from_trend when OBV disagrees and the with-trend mean is below the against-trend mean, unavailable when any input is unavailable, and mixed otherwise.
- **VOL-05**: A volume climax is a bar among the last VOL_REPORT_BARS bars whose vol_ratio is at least EXHAUST_VOL_RATIO_MIN, whose high-low range is at least EXHAUST_RANGE_ATR_MIN times the prior bar's ATR14, and whose close moves in the direction of the bullish or bearish trend at that bar; a climax is possible-exhaustion evidence, never a reversal call.
- **VOL-06**: Volume contraction is measured over each reported developing triangle, wedge, flag or pennant from its first anchor to the as-of bar, and over the last CONTRACTION_BARS bars when the trend at the as-of bar is sideways; it reports the mean vol_ratio and the means of the first and second halves of the window, and is contracting when the mean is at most CONTRACTION_VOL_RATIO_MAX and the second-half mean is at most the first-half mean.

### Divergence (TA-16)

- **DIV-01**: Divergence anchors are two consecutive settled reversal-scale swings of the same kind (SWING-04), never the provisional tail and never adjacent bars, whose pivot bars are between DIV_MIN_SPAN_BARS and DIV_MAX_SPAN_BARS bars apart.
- **DIV-02**: Each indicator value is read at the anchor's pivot bar, never at its confirmation bar or the as-of bar, and a pair with an unavailable indicator value or an unavailable or zero ATR14 at the second pivot bar yields no divergence.
- **DIV-03**: A bearish divergence is a second high above the first by more than DIV_PRICE_MIN_ATR times ATR14 at the second pivot bar with the indicator lower at the second high by at least the indicator's minimum delta; a bullish divergence is the mirror over two lows; the RSI minimum delta is DIV_RSI_MIN_DELTA points and the MACD minimum delta is DIV_MACD_MIN_DELTA_ATR times that ATR14.
- **DIV-04**: RSI14 and the MACD line are independent detectors over the same anchor pairs; hidden divergence is not detected.
- **DIV-05**: A divergence is detected on the second anchor's settled_on, the first date on which both anchors are final, and is never reported before that date.
- **DIV-06**: Status is replayed bar by bar on closes from the bar after detection: invalidated by a close beyond the second anchor's price against the divergence, otherwise confirmed by a Tier 1 BOS or CHoCH in the divergence's direction or, failing that, a Tier 1 breakout trigger in that direction (breakdown for bearish) on that bar, and expired when neither happens within DIV_MAX_AGE_BARS bars; terminal states never change, and a divergence is supporting evidence, never a signal.
- **DIV-07**: The reported divergences are the most recent MAX_DIVERGENCES_REPORTED by detection date.
- **DIV-08**: A reported divergence is live at the as-of bar when its status is detected, or when it is confirmed and its resolution bar is one of the last DIV_CONFIRMED_LIVE_BARS bars, the as-of bar included; invalidated and expired divergences are never live, and liveness never changes a status or removes a divergence from the reported set.

### Failed breakouts and breakdowns (TA-17)

- **FAIL-01**: A Tier 1 breakout or breakdown whose status is failed inside the follow-through window is reported as a within_follow_through failure on its Tier 1 resolution date; the Tier 1 status and its terminal meaning (D-21-04) are unchanged.
- **FAIL-02**: A Tier 1 breakout or breakdown whose status is confirmed or weak fails after_follow_through on the first close at or back inside the trigger's edge within the FAIL_LATE_WINDOW_BARS bars that follow the follow-through window.
- **FAIL-03**: Every failure carries the Tier 1 trigger unchanged (zone band, zone sources, edge, trigger date, trend at trigger), the Tier 1 retest status, the trend at the failure bar and the last BOS or CHoCH known at the trigger bar, so it links back to the level and structure state it failed against.
- **FAIL-04**: Failures are found by forward replay of closes from the trigger bar, at most one per trigger, and a failure is never known before its failure date.
- **FAIL-05**: A failed move is named failed_breakout or failed_breakdown, and the reported failures are the most recent MAX_FAILURES_REPORTED by failure date.

### Momentum and structure conflicts (TA-18)

- **CFL-01**: Conflict names come from a closed vocabulary and are listed in vocabulary order, at most once each; conflicts are listed, never ranked, weighted, netted or resolved, and no code maps a conflict to a direction or trend.
- **CFL-02**: The structure side is the trend at the as-of bar; a sideways or insufficient_data trend produces no structure conflict.
- **CFL-03**: A structure-versus-divergence conflict exists when a reported RSI or MACD divergence of the opposite kind to a bullish or bearish structure is live (DIV-08).
- **CFL-04**: A breakout-versus-weak-volume conflict exists while a reported Tier 1 breakout (breakdown) is developing and its trigger bar's vol_ratio is below WEAK_VOLUME_CONFLICT_RATIO_MAX, a Tier 3 threshold never above BREAKOUT_VOL_RATIO_MIN; the volume quality ladder (VOL-01) and the Tier 1 status are unchanged.
- **CFL-05**: A structure-versus-failed-move conflict exists when a bullish structure has a failed_breakout, or a bearish structure a failed_breakdown, whose failure date lies within the last FAILED_MOVE_LIVE_BARS bars and whose trigger edge the as-of close is still at or back inside; a close back beyond the edge ends the conflict.
- **CFL-06**: On the daily timeframe only, a bullish structure conflicts with a close at least EXTENSION_SMA200_PCT percent above SMA200, and a bearish structure with a close at least that percent below it.
- **CFL-07**: A bearish structure conflicts with improving momentum, a MACD histogram that rose on each of the last MOMENTUM_SLOPE_BARS bars with RSI14 above its value MOMENTUM_SLOPE_BARS bars earlier; a bullish structure conflicts with the mirror, deteriorating momentum.
- **CFL-08**: Every conflict carries the dates of the evidence that produced it (detection, trigger, failure or as-of bar dates), so each listed conflict is traceable to Tier 1-3 evidence.

## Parameters

| Name | Value | Rules | Status |
|---|---|---|---|
| `RSI_PERIOD` | 14 | MOM-01 | FIXED |
| `MACD_FAST_PERIOD` | 12 | MOM-01 | FIXED |
| `MACD_SLOW_PERIOD` | 26 | MOM-01 | FIXED |
| `MACD_SIGNAL_PERIOD` | 9 | MOM-01 | FIXED |
| `MOMENTUM_SLOPE_BARS_DAILY` | 3 | MOM-04, CFL-07 | APPROVED |
| `MOMENTUM_SLOPE_BARS_WEEKLY` | 3 | MOM-04, CFL-07 | APPROVED |
| `MOMENTUM_SLOPE_BARS_MONTHLY` | 2 | MOM-04, CFL-07 | APPROVED |
| `VOL_OBV_BARS_DAILY` | 10 | VOL-02 | APPROVED |
| `VOL_OBV_BARS_WEEKLY` | 4 | VOL-02 | APPROVED |
| `VOL_OBV_BARS_MONTHLY` | 3 | VOL-02 | APPROVED |
| `TREND_VOLUME_BARS_DAILY` | 20 | VOL-04 | APPROVED |
| `TREND_VOLUME_BARS_WEEKLY` | 10 | VOL-04 | APPROVED |
| `TREND_VOLUME_BARS_MONTHLY` | 6 | VOL-04 | APPROVED |
| `EXHAUST_VOL_RATIO_MIN` | 3.0 | VOL-05 | APPROVED |
| `EXHAUST_RANGE_ATR_MIN` | 1.5 | VOL-05 | APPROVED |
| `VOL_REPORT_BARS_DAILY` | 20 | VOL-05 | APPROVED |
| `VOL_REPORT_BARS_WEEKLY` | 8 | VOL-05 | APPROVED |
| `VOL_REPORT_BARS_MONTHLY` | 4 | VOL-05 | APPROVED |
| `CONTRACTION_VOL_RATIO_MAX` | 0.8 | VOL-06 | APPROVED |
| `CONTRACTION_BARS_DAILY` | 20 | VOL-06 | APPROVED |
| `CONTRACTION_BARS_WEEKLY` | 10 | VOL-06 | APPROVED |
| `CONTRACTION_BARS_MONTHLY` | 6 | VOL-06 | APPROVED |
| `DIV_MIN_SPAN_BARS_DAILY` | 5 | DIV-01 | APPROVED |
| `DIV_MIN_SPAN_BARS_WEEKLY` | 3 | DIV-01 | APPROVED |
| `DIV_MIN_SPAN_BARS_MONTHLY` | 2 | DIV-01 | APPROVED |
| `DIV_MAX_SPAN_BARS_DAILY` | 130 | DIV-01 | APPROVED |
| `DIV_MAX_SPAN_BARS_WEEKLY` | 52 | DIV-01 | APPROVED |
| `DIV_MAX_SPAN_BARS_MONTHLY` | 24 | DIV-01 | APPROVED |
| `DIV_PRICE_MIN_ATR` | 0.10 | DIV-03 | APPROVED |
| `DIV_RSI_MIN_DELTA` | 3.0 | DIV-03 | APPROVED |
| `DIV_MACD_MIN_DELTA_ATR` | 0.10 | DIV-03 | APPROVED |
| `DIV_MAX_AGE_BARS_DAILY` | 60 | DIV-06 | APPROVED |
| `DIV_MAX_AGE_BARS_WEEKLY` | 26 | DIV-06 | APPROVED |
| `DIV_MAX_AGE_BARS_MONTHLY` | 12 | DIV-06 | APPROVED |
| `MAX_DIVERGENCES_REPORTED` | 4 | DIV-07 | APPROVED |
| `DIV_CONFIRMED_LIVE_BARS_DAILY` | 10 | DIV-08, CFL-03 | APPROVED |
| `DIV_CONFIRMED_LIVE_BARS_WEEKLY` | 4 | DIV-08, CFL-03 | APPROVED |
| `DIV_CONFIRMED_LIVE_BARS_MONTHLY` | 3 | DIV-08, CFL-03 | APPROVED |
| `FAIL_LATE_WINDOW_BARS_DAILY` | 10 | FAIL-02 | APPROVED |
| `FAIL_LATE_WINDOW_BARS_WEEKLY` | 4 | FAIL-02 | APPROVED |
| `FAIL_LATE_WINDOW_BARS_MONTHLY` | 3 | FAIL-02 | APPROVED |
| `MAX_FAILURES_REPORTED` | 3 | FAIL-05 | APPROVED |
| `EXTENSION_SMA200_PCT` | 25 | CFL-06 | APPROVED |
| `FAILED_MOVE_LIVE_BARS_DAILY` | 10 | CFL-05 | APPROVED |
| `FAILED_MOVE_LIVE_BARS_WEEKLY` | 4 | CFL-05 | APPROVED |
| `FAILED_MOVE_LIVE_BARS_MONTHLY` | 3 | CFL-05 | APPROVED |
| `WEAK_VOLUME_CONFLICT_RATIO_MAX` | 1.0 | CFL-04 | APPROVED |

## Decisions

- **D-23-01**: (divergence anchors): anchors are consecutive same-kind SETTLED reversal-scale swings from PatternContext.reversal (SWING-04); the provisional tail and raw adjacent bars are never anchors. Detection lags until the second swing settles; plan 23-09 measures raw-pivot anchors as the alternative. [APPROVED 2026-10-10]
- **D-23-02**: (divergence status): detected on the second anchor's settled_on; invalidated by a later close beyond the second anchor's price against the divergence; confirmed by a later Tier 1 BOS/CHoCH in the divergence's direction, or failing that a Tier 1 breakout trigger in that direction; expired after DIV_MAX_AGE_BARS bars; invalidation is checked before confirmation on the same bar. Encodes "supporting evidence, not an automatic signal". [APPROVED 2026-10-10]
- **D-23-03**: (indicators): RSI14 and the MACD line (12/26/9, not the histogram), same TA-Lib calls as the stored daily indicators row; hidden divergence is out of scope. [APPROVED 2026-10-10]
- **D-23-04**: (volume ladder): quality reuses params.BREAKOUT_VOL_RATIO_MIN (1.5) and pattern_params.CONF_VOL_RATIO_HIGH (2.0) read at call time; no third volume threshold set exists. [APPROVED 2026-10-10]
- **D-23-05**: (liquidity): adtv20_idr is reported on daily only as liquidity context (median of RAW value). No low_liquidity flag: policy/IPS.md defines liquidity relative to position value (RISK-02, T_VALUE_DRY), never as an absolute threshold. [APPROVED 2026-10-10]
- **D-23-06**: (failed breakouts): additive over Tier 1; Tier 1 statuses and D-21-04 are unchanged; a confirmed or weak breakout fails late on the first close at or inside the edge within FAIL_LATE_WINDOW_BARS bars after the follow-through window. [APPROVED 2026-10-10]
- **D-23-07**: (exhaustion): a volume climax bar (vol_ratio >= EXHAUST_VOL_RATIO_MIN, range >= EXHAUST_RANGE_ATR_MIN x prior ATR14, close moving with the bar's bullish or bearish trend) is the only exhaustion evidence. [APPROVED 2026-10-10]
- **D-23-08**: (contraction): mean vol_ratio over the window <= CONTRACTION_VOL_RATIO_MAX and second-half mean <= first-half mean, over developing triangles, wedges, flags and pennants, and over the last CONTRACTION_BARS bars of a sideways trend. [APPROVED 2026-10-10]
- **D-23-09**: (trend volume): OBV sign agreement plus with-trend vs against-trend mean vol_ratio over TREND_VOLUME_BARS bars. [APPROVED 2026-10-10]
- **D-23-10**: (extension metric): percent distance of the close from SMA200 (the same quantity as the stored dist_to_sma200_pct), daily only, threshold EXTENSION_SMA200_PCT; mirrored below SMA200 for a bearish structure. [APPROVED 2026-10-10]
- **D-23-11**: (momentum direction): improving = MACD histogram rising on each of the last MOMENTUM_SLOPE_BARS bars and RSI14 higher than MOMENTUM_SLOPE_BARS bars earlier; deteriorating is the mirror. Every structure conflict in the operator's request has its mirror, so the vocabulary has no directional asymmetry. [APPROVED 2026-10-10]
- **D-23-12**: (conflicts): closed vocabulary of 12 names, per timeframe, listed in vocabulary order and never ranked or resolved (PAT-06 precedent); cross-timeframe trend conflicts remain MTF-04 in Alignment. [APPROVED 2026-10-10]
- **D-23-13**: (persistence and version): computed on demand, never persisted (D-21-01). TA_ENGINE_VER 1.2.1 -> 1.3.0 in plan 23-08 (minor: outputs added). Re-stamping live ta_pivots is an operator step in plan 23-10. [APPROVED 2026-10-10]
- **D-23-14**: (separate files): Tier 3 rules, parameters and policy live in confirm_rules.py, confirm_params.py and policy/ta-confirmation.md so the Tier 1 and Tier 2 parity tests are untouched. Rule prefixes MOM, VOL, DIV, FAIL, CFL (CONF is Tier 2's). [APPROVED 2026-10-10]
- **D-23-15**: (timeframes): computed on daily, weekly and monthly; short monthly history yields unavailable values and empty tuples, never an error; no threshold is tuned to monthly. [APPROVED 2026-10-10]
- **D-23-16**: (pattern access): engine.ta.patterns.pattern_analysis returns (context, records, pattern set) from ONE detector run; pattern_evidence keeps its signature and output; Tier 3 reads PatternRecord.confirmed_index and PatternContext.reversal from it. [APPROVED 2026-10-10]
- **D-23-17**: (instrumentation): scripts/ta_tier3_report.py flags IMPLAUSIBLE above DIVERGENCE_ACTIVE_SHARE_MAX = 0.40, CLIMAX_BAR_SHARE_MAX = 0.05, CONFLICT_ACTIVE_SHARE_MAX = 0.30, ANY_CONFLICT_ACTIVE_SHARE_MAX = 0.60 and FAILURE_SHARE_MAX = 0.80; a threshold edit after the first measurement requires a TA_ENGINE_VER bump and a sensitivity entry. [APPROVED 2026-10-10]
- **D-23-18**: (divergence liveness, gap closure for the 23-10 veto "divergence persistence"): a reported divergence keeps its fact and terminal status (DIV-06, DIV-07 unchanged) but is live only while detected, or for DIV_CONFIRMED_LIVE_BARS bars (10 daily, 4 weekly, 3 monthly) after its confirmation bar; invalidated and expired are never live. CFL-03 and the report's divergence active share (D-23-17) count live divergences only. Rationale: a confirmation is a Tier 1 BOS/CHoCH or trigger in the divergence's direction, so Tier 1 already carries it; the window reuses the FAIL_LATE_WINDOW_BARS post-resolution horizon approved in D-23-06. Amends D-23-02 and D-23-17. [APPROVED 2026-10-10]
- **D-23-19**: (weak-volume conflict lifetime, gap closure for the 23-10 veto "conflict carry-over"): CFL-04 lists a weak-volume breakout or breakdown only while its Tier 1 status is developing; once Tier 1 resolves it, Tier 1's status and the VOL-02 quality carry the outcome. Replaces the CONFLICT_RECENT_BARS window for CFL-04. Amends D-23-12. [APPROVED 2026-10-10]
- **D-23-20**: (weak-volume conflict threshold, gap closure for the 23-10 veto "weak-volume threshold"): CFL-04 uses Tier 3's own WEAK_VOLUME_CONFLICT_RATIO_MAX = 1.0 (strict below), i.e. trigger-bar volume below its 20-bar average, which is evidence against the move; 1.0 to 1.5 is unconfirmed volume already labelled by Tier 1 status weak and VOL-01 quality weak. BREAKOUT_VOL_RATIO_MIN (1.5), CONF_VOL_RATIO_HIGH and VOL-01 are unchanged (Tier 1/2 frozen); the floor never exceeds BREAKOUT_VOL_RATIO_MIN. Amends D-23-04 for CFL-04 only. [APPROVED 2026-10-10]
- **D-23-21**: (failed-move conflict lifetime, gap closure for the 23-10 veto "conflict carry-over"): CFL-05 lists a failed move while its failure date is within the last FAILED_MOVE_LIVE_BARS bars (10 daily, 4 weekly, 3 monthly: the FAIL_LATE_WINDOW_BARS horizon approved in D-23-06) and the as-of close is still at or back inside the failed edge; CONFLICT_RECENT_BARS_* is removed. Amends D-23-12. [APPROVED 2026-10-10]

## Instrumentation

- `DIVERGENCE_ACTIVE_SHARE_MAX` = 0.40: caps the share of sampled as-of dates (the last 250 daily dates) on which at least one reported divergence is live (DIV-08).
- `CLIMAX_BAR_SHARE_MAX` = 0.05: caps the share of sampled as-of dates (the last 250 daily dates) on which a volume climax is reported.
- `CONFLICT_ACTIVE_SHARE_MAX` = 0.30: caps the share of sampled as-of dates (the last 250 daily dates) on which any single conflict name is active.
- `ANY_CONFLICT_ACTIVE_SHARE_MAX` = 0.60: caps the share of sampled as-of dates (the last 250 daily dates) on which at least one conflict of any name is active.
- `FAILURE_SHARE_MAX` = 0.80: caps the share of Tier 1 triggers that fail, measured over full history and only when there are at least 5 triggers.

## Known limitations

- Settled-swing anchors lag detection: a divergence is not known until the second swing settles.
- Monthly history is mostly too short for MACD (34 bars), so monthly MACD values and divergences are usually unavailable.
- vol_ratio on thin names is dominated by single block trades, which is why adtv20_idr is reported beside it.
- Percent extension from SMA200 is not volatility-normalised.
- CFL-04 is visible only while a Tier 1 breakout is developing (FOLLOW_THROUGH_BARS bars), so a weak-volume breakout that Tier 1 later labels weak shows through its BreakoutVolume quality, not as a conflict.

## Out of scope

- Hidden divergence.
- Setups, scenarios, zones and any composite score (Phase 24).
- A2 consumption and MCP tools (Phase 25).
- Persistence of Tier 3 evidence (D-21-01).

## Operator sign-off

- Date: 2026-10-10
- Option: veto-rule (plan 23-10, task 1)
- Operator answer, verbatim: the operator selected the option "veto-rule (Recommended)" for the question "How do you want to resolve the Phase 23 operator checkpoint (plan 23-10, task 1)?". The option text they chose read: "Change the persistence/definition rules behind the flags (e.g. confirmed divergences listed forever, CONFLICT_RECENT_BARS carry-over, weak-volume threshold). Routes to /gsd-plan-phase 23 --gaps; the phase stays open."
- No finer-grained "ID -> wanted behaviour" lines were given; none are invented here.
- Vetoed: divergence persistence: confirmed divergences remain listed and active indefinitely in the reported set (DIV-06, DIV-07, D-23-02, D-23-17)
- Vetoed: conflict carry-over via CONFLICT_RECENT_BARS (CFL-04, CFL-05, D-23-12)
- Vetoed: weak-volume conflict threshold (CFL-04, which reads BREAKOUT_VOL_RATIO_MIN via D-23-04)
- Flags accepted: none. The 24 IMPLAUSIBLE flags in 23-TIER3-MEASUREMENTS.md ## Flags are NOT accepted; they stand until gap closure (`/gsd-plan-phase 23 --gaps`).
- Status handling (conservative): APPROVED only for rules, parameters and decisions outside the vetoed areas. Left ASSUMED because they feed, or may feed, the vetoed or flagged behaviour: all DIV_* parameters, MAX_DIVERGENCES_REPORTED, CONFLICT_RECENT_BARS_*, MOMENTUM_SLOPE_BARS_* and EXTENSION_SMA200_PCT (inputs to the any-conflict flags), and decisions D-23-01, D-23-02, D-23-03, D-23-04, D-23-10, D-23-11, D-23-12, D-23-17.
- No engine code or rule text changed; TA_ENGINE_VER unchanged. Live ta_pivots re-stamp (plan task 3) deferred to gap closure.

- Re-review 23-14: 2026-10-10, option approve-all
- Operator reply, verbatim: "approve-all"
- Interpretation: the operator did not separately comment on the DIV-08 note that confirmed divergences stay LISTED in the reported set (DIV-07) after they stop being live; approve-all is taken as accepting that. Recorded as an interpretation, not a separate statement.
- Resolved veto: divergence persistence -> DIV-08, D-23-18 (23-11)
- Resolved veto: conflict carry-over via CONFLICT_RECENT_BARS -> D-23-19, D-23-21 (23-12)
- Resolved veto: weak-volume conflict threshold -> D-23-20 (23-12)
- Flags accepted: none. ## Flags in 23-TIER3-MEASUREMENTS.md reads "none" at TA_ENGINE_VER 1.4.1, so there are no Accepted flag lines.
- All parameters and decisions previously ASSUMED (D-23-01..04, 10..12, 17..21, DIV_*, MOMENTUM_SLOPE_BARS_*, EXTENSION_SMA200_PCT, FAILED_MOVE_LIVE_BARS_*, WEAK_VOLUME_CONFLICT_RATIO_MAX, MAX_DIVERGENCES_REPORTED) are now APPROVED. The 23-10 Vetoed lines above are kept as history.
- No engine code or rule text changed; TA_ENGINE_VER stays 1.4.1. Live ta_pivots re-stamp (plan task 3) deferred: no explicit operator go-ahead.
