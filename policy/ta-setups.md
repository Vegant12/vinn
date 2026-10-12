# TA Tier 4: Setup Synthesis

This document is the human-authoritative rule set for the Tier 4 setup-synthesis compute plane. The output is deterministic evidence composed by code from the Tier 1, Tier 2 and Tier 3 outputs only; Tier 4 computes no indicator, level or pattern of its own. It never carries BUY, SELL or HOLD, a rating, a valuation, a prediction, a portfolio order or a position size, and A-tier agents never rate (CLAUDE.md). Entry, target and invalidation zones are technical context expressed as zones, never orders. Conflicts are listed, never resolved: Tier 4 copies Tier 3 conflicts onto setups as risk factors and never uses them to rank, weight, net or select a setup.

Rule IDs are stable. `engine/ta/synth_rules.py` and `engine/ta/synth_params.py` mirror this file, `engine/tests/test_ta_synth_policy_parity.py` enforces the match, and any rule, parameter or template change bumps `TA_ENGINE_VER`.

## Rules

### Scope, liveness and traceability (TA-19)

- **SYN-01**: Tier 4 reads the daily timeframe only, and weekly and monthly evidence enters solely through the Tier 1 alignment; when the daily timeframe has no closed bar or no close, the synthesis is unavailable with reason no_daily_evidence, and when the daily bar dates it is given do not end at the daily as-of bar, it is unavailable with reason bar_dates_mismatch instead of raising, so the Tier 1-3 evidence is still reported; an unavailable synthesis reports no setup and marks all three scenarios unavailable with its reason and all eight components unavailable.
- **SYN-02**: A reported Tier 1 breakout (breakdown) is live when its status is developing, confirmed or weak, its bars_observed is at most FOLLOW_THROUGH_BARS plus RETEST_WINDOW_BARS, and the as-of close is above (below) its trigger edge; Tier 4 uses the live event with the latest trigger date in each direction.
- **SYN-03**: A confirmed Tier 2 pattern, a BOS and a CHoCH are live when the confirmation or break date is the date of one of the last SETUP_LIVE_BARS daily bars, the as-of bar included; a live pattern's side is its confirmed side, and live patterns are taken most recently confirmed first, ties broken by PATTERN_FAMILIES order.
- **SYN-04**: A reported failed move is live when its failure date is the date of one of the last FAILED_MOVE_LIVE_BARS daily bars and the as-of close is still at or below (at or above) the trigger edge of a failed_breakout (failed_breakdown), the CFL-05 window without its structure condition; Tier 4 uses the live failure with the latest failure date for each name.
- **SYN-05**: Every setup and component cites the Tier 1-3 objects it was composed from as evidence references that name the object kind, its timeframe, a closed-vocabulary name, its own evidence dates (trigger, break, confirmation, failure, detection or as-of bar dates, never formed_on) and the prices it carries; every zone and scenario names its Tier 1 bounds through zone references; and every reference resolves to exactly one object in the input evidence.

### Setups (TA-19)

- **SET-01**: bullish_breakout is active when a live breakout exists and bearish_breakdown when a live breakdown exists; each is activated on the trigger date and cites the Tier 1 event, its Tier 3 breakout volume when reported, the daily trend and every live confirmed pattern on its side.
- **SET-02**: bullish_reversal is active when the daily last break is a live bullish CHoCH or a live double_bottom or inverse_head_and_shoulders is confirmed up, and bearish_reversal when the last break is a live bearish CHoCH or a live double_top or head_and_shoulders is confirmed down; it is activated on the latest qualifying date and cites every qualifying break and pattern and the daily trend.
- **SET-03**: trend_continuation is active when the daily trend is bullish (bearish) and the daily last break is a live BOS in that direction or a live ascending_triangle, descending_triangle, symmetrical_triangle, bull_flag, bear_flag or pennant is confirmed on that side; its side is the trend, and it is activated on the latest qualifying date and cites every qualifying break and pattern and the daily trend.
- **SET-04**: range_bound is active when the daily trend is sideways and a support zone and a resistance zone are both reported; its side is neutral, and it is activated on the as-of bar and cites the daily trend and the nearest support and resistance zones.
- **SET-05**: pullback_bullish_trend is active when the daily trend is bullish, the as-of close is below the price of the most recently confirmed reported swing high, and, checked in this order, the close lies inside a contested zone (the lowest one), the live breakout's retest is tested_held, or the nearest support zone's distance_atr is at least minus MTF_NEAR_ATR; the first that qualifies is its entry zone, it is activated on the as-of bar and cites that zone or breakout, the swing and the daily trend; pullback_bearish_trend is the mirror with a swing low, the highest contested zone, the live breakdown and the nearest resistance zone's distance_atr at most MTF_NEAR_ATR.
- **SET-06**: failed_breakout is active when a live failed_breakout exists, with side bearish, and failed_breakdown when a live failed_breakdown exists, with side bullish; each is activated on the failure date and cites the failed move, which carries its Tier 1 trigger band, and the daily trend.
- **SET-07**: Every setup's risk factors list each daily Tier 3 conflict verbatim in vocabulary order, then for a bullish (bearish) side each live bearish (bullish) divergence, then the alignment label when it is daily_counter_trend_to_higher_timeframe or, for a bullish side, bullish_short_term_with_higher_timeframe_resistance and, for a bearish side, bearish_short_term_with_higher_timeframe_support; a neutral side lists conflicts only, and risk factors never demote, rank, select or remove a setup (CFL-01).
- **SET-08**: At most one setup per type is reported, in SETUP_TYPES order (failed_breakout, failed_breakdown, bullish_reversal, bearish_reversal, bullish_breakout, bearish_breakdown, pullback_bullish_trend, pullback_bearish_trend, trend_continuation, range_bound), and the first reported setup is primary; the precedence is a fixed documented ordering, never a weight.

### Zones (TA-21)

- **ZON-01**: A setup zone reuses Tier 1 bounds verbatim, from reported daily zones or a Tier 1 breakout trigger band, and carries a zone reference for every source; it is never padded by ATR or any parameter and is never a single price, an available zone has price_low strictly below price_high, and an unavailable zone carries a reason code and no prices.
- **ZON-02**: A single price (a pattern level, a swing price or a measured-move projection) becomes a zone only through the reported daily zone that contains it, bounds inclusive, the one with the lowest price_low when several do; otherwise the zone is unavailable with reason no_zone_at_level, or no_zone_at_projection for a projection.
- **ZON-03**: The invalidation zone is the trigger band (broken_level) for a breakout, breakdown or failed move; for a pattern-activated reversal the zone of the pattern's invalidation level on its confirmed side (pattern_boundary), and for any other reversal the zone of the most recently confirmed reported swing low (high) for a bullish (bearish) side (last_pivot); for trend_continuation the zone of the most recently confirmed reported HL (LH) swing for a bullish (bearish) side (last_pivot); for a pullback its entry zone (level); and for range_bound the range from the nearest support zone's price_low to the nearest resistance zone's price_high (range_bounds); a missing swing makes it unavailable with reason no_qualifying_swing.
- **ZON-04**: When the invalidation zone is unavailable the setup is still reported, its entry zone is unavailable, and every target zone is unavailable with reason no_invalidation.
- **ZON-05**: An entry zone is available only for a pullback setup and is the zone that activated it (a contested zone, the nearest support or resistance zone, or the retested trigger band); every other setup's entry zone is unavailable with reason not_defined_for_setup.
- **ZON-06**: The first target zone (next_level) is the nearest reported daily zone wholly above the close, by lowest price_low, for a bullish side and wholly below it, by highest price_high, for a bearish side; it is unavailable with reason no_zone_beyond_price when none exists and with reason not_defined_for_setup for a neutral side.
- **ZON-07**: When a setup cites a live confirmed pattern on its side, a second target zone (measured_move) is the zone, resolved by ZON-02, containing the most recently confirmed such pattern's breakout or neckline level price on its confirmed side plus the pattern height for an up side or minus it for a down side; it is unavailable with reason projection_not_beyond_price when that zone does not lie wholly above the close for an up side or wholly below it for a down side, and with reason projection_zone_is_next_level when it is the next_level zone; no other setup has a second target zone.
- **ZON-08**: Every available zone carries distance_pct and distance_atr, the signed distance from the as-of close to its nearest edge, positive above, negative below and zero when the close lies within it, in percent and in ATR14 units as in ZONE-07, quantised to RATIO_QUANT_DP places, with distance_atr unavailable when ATR14 is unavailable or zero.
- **ZON-09**: zone_distance_ratio is the absolute distance_pct of the first available target zone divided by the absolute distance_pct of the invalidation zone, quantised to RATIO_QUANT_DP places; when it is unavailable, zone_distance_ratio_reason gives the first of no_invalidation when the invalidation zone is unavailable, close_inside_invalidation_zone when the invalidation distance is zero, which is the case for every range_bound setup and for a pullback whose entry zone contains the close, and the reason of the first target zone when no target zone is available, and zone_distance_ratio_reason is absent when the ratio is available; the ratio is a descriptive ratio of zone distances only and never an input to sizing, orders, ratings or any other output.

### Scenarios (TA-20)

- **SCN-01**: Exactly three scenarios are reported, in the order bullish, neutral, bearish; a scenario whose condition cannot be formed is unavailable with a reason code and is never dropped.
- **SCN-02**: The bullish condition is close_above_resistance_with_volume over the nearest daily resistance zone with vol_ratio at or above BREAKOUT_VOL_RATIO_MIN, unavailable with reason no_resistance_zone when none is reported; the bearish condition is close_below_support over the nearest daily support zone, unavailable with reason no_support_zone; the neutral condition is price_stays_between_support_and_resistance over the range from the nearest support zone's price_low to the nearest resistance zone's price_high, unavailable with reason no_range_zones when either is missing.
- **SCN-03**: The implication follows the daily trend: for the bullish scenario bullish_continuation_evidence_strengthens, range_upside_break_evidence_strengthens or bearish_structure_weakens for a bullish, sideways or bearish trend; for the bearish scenario bullish_structure_weakens, range_downside_break_evidence_strengthens or bearish_continuation_evidence_strengthens for a bullish, sideways or bearish trend; for the neutral scenario consolidation_continues; an insufficient_data trend makes the bullish and bearish scenarios unavailable with reason insufficient_trend_data, checked before any zone.
- **SCN-04**: Scenario text comes only from the fixed SCENARIO_TEMPLATES table keyed by condition and implication and filled with the scenario's own zone bounds and volume threshold; no other text is produced, and no text names a BUY, SELL or HOLD, a rating, a valuation or an order.

### Components (TA-22)

- **CMP-01**: Eight components are reported in the order trend_structure, pattern, volume_confirmation, momentum, support_resistance, divergence, multi_timeframe_alignment, conflicts, each with a closed-vocabulary reading and the evidence references it was read from; no composite, total, weight or ranking over components exists (TA-22, D-24-15).
- **CMP-02**: trend_structure reads the daily trend (bullish or bearish as is, neutral for sideways, unavailable for insufficient_data) and cites the trend and the last break; pattern reads the sides of the live confirmed patterns and divergence the kinds of the live divergences, each bullish or bearish when all agree, mixed when both occur and neutral when there are none.
- **CMP-03**: volume_confirmation reads the Tier 3 breakout volume of the live breakout or breakdown with the later trigger date, the breakout on a tie: its side when the quality is strong or adequate, neutral when weak and unavailable when unavailable or not reported; with no live event it reads the Tier 3 trend volume label: the trend's side for volume_supports_trend, mixed for volume_diverges_from_trend, neutral for mixed and unavailable when unavailable or absent.
- **CMP-04**: momentum is bullish when the MACD histogram rose on at least the last MOMENTUM_SLOPE_BARS bars and the RSI14 change is positive, bearish when the histogram fell on at least the last MOMENTUM_SLOPE_BARS bars and the RSI14 change is negative, unavailable when RSI14, the histogram or the RSI14 change is unavailable, and neutral otherwise.
- **CMP-05**: support_resistance is mixed when the close lies inside a contested zone; otherwise it is bullish when the nearest support zone's distance_atr is at least minus MTF_NEAR_ATR and no resistance zone's distance_atr is at most MTF_NEAR_ATR, bearish for the mirror, mixed when both are near, neutral when neither is, and unavailable when ATR14 is unavailable or zero.
- **CMP-06**: multi_timeframe_alignment reads the Tier 1 alignment label: bullish for aligned_bullish, bearish for aligned_bearish, unavailable for insufficient_higher_timeframe and insufficient_data, and mixed for every other label.
- **CMP-07**: conflicts reads only the number of daily Tier 3 conflicts, listed when there is at least one and none_listed otherwise, cites each conflict, and never maps a conflict to a direction or feeds setup selection (CFL-01).

## Parameters

| Name | Value | Rules | Status |
|---|---|---|---|
| `SETUP_LIVE_BARS` | 10 | SYN-03 | APPROVED 2026-10-11 |

Reused parameters, read at call time from their own files and never redefined: `FOLLOW_THROUGH_BARS`, `RETEST_WINDOW_BARS`, `MTF_NEAR_ATR`, `BREAKOUT_VOL_RATIO_MIN` and `RATIO_QUANT_DP` (engine/ta/params.py), `FAILED_MOVE_LIVE_BARS_DAILY` and `MOMENTUM_SLOPE_BARS_DAILY` (engine/ta/confirm_params.py).

## Scenario templates

| Condition | Implication | Template |
|---|---|---|
| `close_above_resistance_with_volume` | `bullish_continuation_evidence_strengthens` | If a daily close settles above the resistance zone {price_low}-{price_high} with vol_ratio at or above {vol_ratio_min}, evidence for continuation of the bullish structure strengthens. |
| `close_above_resistance_with_volume` | `range_upside_break_evidence_strengthens` | If a daily close settles above the resistance zone {price_low}-{price_high} with vol_ratio at or above {vol_ratio_min}, evidence for an upside break of the sideways range strengthens. |
| `close_above_resistance_with_volume` | `bearish_structure_weakens` | If a daily close settles above the resistance zone {price_low}-{price_high} with vol_ratio at or above {vol_ratio_min}, the bearish structure weakens. |
| `price_stays_between_support_and_resistance` | `consolidation_continues` | While daily closes stay between {price_low} and {price_high}, consolidation continues. |
| `close_below_support` | `bullish_structure_weakens` | If a daily close settles below the support zone {price_low}-{price_high}, the bullish structure weakens. |
| `close_below_support` | `range_downside_break_evidence_strengthens` | If a daily close settles below the support zone {price_low}-{price_high}, evidence for a downside break of the sideways range strengthens. |
| `close_below_support` | `bearish_continuation_evidence_strengthens` | If a daily close settles below the support zone {price_low}-{price_high}, evidence for continuation of the bearish structure strengthens. |

## Decisions

- **D-24-01**: (scope, research A1): synthesis is daily-anchored; weekly and monthly evidence is used only through the Tier 1 Alignment (CMP-06, SET-07), whose higher-timeframe inputs may be provisional between period closes and disclose that through TimeframeState.provisional; per-timeframe setups are out of scope. [APPROVED 2026-10-11]
- **D-24-02**: (scenario text, operator D-01): scenarios are enum-coded; the engine emits condition and implication enums plus numeric parameters, and wording comes only from the fixed SCENARIO_TEMPLATES table; no ad hoc sentence building. [APPROVED 2026-10-11]
- **D-24-03**: (language ban, operator D-02): engine/tests/test_ta_synth_vocab.py walks every Tier 4 Literal value, field name, template and emitted string on synthetic and real fixtures and fails on BUY/SELL/HOLD, valuation, rating, sizing and order vocabulary; entry and target appear only as the exact identifiers entry_zone, target_zone and target_zones. [APPROVED 2026-10-11]
- **D-24-04**: (scenario shape, operator D-03): bullish, neutral and bearish scenarios are always all reported; an unformable one is unavailable with a reason code, never dropped (SCN-01). [APPROVED 2026-10-11]
- **D-24-05**: (targets, operator D-04): the default target is the next Tier 1 level zone (ZON-06); a confirmed pattern's measured move is a second, labelled target zone (ZON-07). [APPROVED 2026-10-11]
- **D-24-06**: (invalidation, operator D-05): every setup type has a defined invalidation source (ZON-03); when none can be derived the setup still ships with its entry and target zones unavailable (ZON-04). [APPROVED 2026-10-11]
- **D-24-07**: (zone shape, operator D-06): zones reuse Tier 1 bounds with traceable zone references, with no ATR padding and no new zone tunable; an entry zone exists only for a pullback or retest setup and breakouts get none (ZON-01, ZON-05). [APPROVED 2026-10-11]
- **D-24-08**: (distances and ratio, operator D-07): zone distances are exposed in percent and ATR multiples (ZON-08); the operator's reward/risk ratio ships as zone_distance_ratio, a descriptive ratio of zone distances only, never an input to sizing, orders or ratings, and tests prove no output field carries sizing or order semantics and no production code reads the ratio (ZON-09); the field name is ASSUMED (research A5). [APPROVED 2026-10-11]
- **D-24-09**: (taxonomy, research default): the ten setups of the operator brief section 11 are rule-based (SET-01..SET-06); reversals activate only on a CHoCH or the brief's reversal families (double_top, double_bottom, head_and_shoulders, inverse_head_and_shoulders), continuation only on a BOS or the brief's continuation families (ascending_triangle, descending_triangle, symmetrical_triangle, bull_flag, bear_flag, pennant); rising_wedge, falling_wedge and cup_and_handle are cited by breakout setups but activate no setup on their own. [APPROVED 2026-10-11]
- **D-24-10**: (activation windows, research A2): live breakouts reuse the Tier 1 observation window FOLLOW_THROUGH_BARS plus RETEST_WINDOW_BARS (SYN-02), live failed moves reuse the approved CFL-05 window FAILED_MOVE_LIVE_BARS (SYN-04), and pattern confirmations, BOS and CHoCH use the one new Tier 4 parameter SETUP_LIVE_BARS = 10 daily bars, the approved 10-bar daily horizon of D-23-18 and D-23-21 (SYN-03). [APPROVED 2026-10-11]
- **D-24-11**: (pullback proximity, research A6 and Open Question 3): a pullback qualifies inside a contested zone, on a tested_held retest, or with the nearest support (resistance) zone within MTF_NEAR_ATR ATR14 of the close, reusing the Tier 1 MTF-03 proximity parameter instead of a new tunable; the zone itself is never padded (SET-05). [APPROVED 2026-10-11]
- **D-24-12**: (primary precedence, research A3): primary is the first active setup in SETUP_TYPES order, failed moves first, then reversals, breakouts and breakdowns, pullbacks, continuation and range (SET-08); an ordering, never a weight. [APPROVED 2026-10-11]
- **D-24-13**: (conflicts, CFL-01): Tier 3 conflicts are copied verbatim onto every setup as risk factors together with opposite live divergences and opposing alignment labels (SET-07); they never demote, rank, select or remove a setup, Tier 4 never imports engine.ta.conflicts, and only CMP-07 counts them. [APPROVED 2026-10-11]
- **D-24-14**: (single prices, research Open Question 1): a pattern level, swing price or measured-move projection becomes a zone only through the reported daily Tier 1 zone that contains it, otherwise it is unavailable with reason no_zone_at_level or no_zone_at_projection (ZON-02); no projected price is emitted on its own. [APPROVED 2026-10-11]
- **D-24-15**: (TA-22, research default): A composite technical evidence score is deliberately not shipped: no weighting is documented, so only the decomposed components ship, as eight ordinal readings with their evidence references (CMP-01..CMP-07); this is a deliberate decision, not an omission, revisited only when a fully documented weighting exists. [APPROVED 2026-10-11]
- **D-24-16**: (instrumentation): scripts/ta_tier4_report.py flags IMPLAUSIBLE above SETUP_ACTIVE_SHARE_MAX = 0.50, NO_SETUP_SHARE_MAX = 0.90 and NO_INVALIDATION_SHARE_MAX = 0.50; a threshold edit after the first measurement requires a TA_ENGINE_VER bump and a sensitivity entry. [APPROVED 2026-10-11]
- **D-24-17**: (version): Tier 4 adds TAEvidence.synthesis and bumps TA_ENGINE_VER 1.4.2 -> 1.5.0 (minor: outputs added; pivots and Tier 1-3 outputs unchanged). [APPROVED by the engine/compute/version.py rule]
- **D-24-18**: (code review 24-REVIEW.md WR-01..WR-03, gap closure 24-11 and 24-12): a measured_move zone must lie wholly beyond the close on its side and differ from the next_level zone (ZON-07); a bar_dates mismatch makes the synthesis unavailable with reason bar_dates_mismatch instead of discarding the Tier 1-3 evidence, and activations report no setup without a daily close instead of asserting (SYN-01); an unavailable zone_distance_ratio carries zone_distance_ratio_reason, so the zero-distance case reads close_inside_invalidation_zone and not missing data (ZON-09); TA_ENGINE_VER 1.5.0 -> 1.6.0 (minor: an output field added; pivots and Tier 1-3 outputs unchanged). [APPROVED 2026-10-12]

## Instrumentation

- `SETUP_ACTIVE_SHARE_MAX` = 0.50: caps the share of sampled as-of dates (the last 250 daily dates) on which any single setup type is active.
- `NO_SETUP_SHARE_MAX` = 0.90: caps the share of sampled as-of dates on which no setup is active; a synthesis that almost never fires is vacuous.
- `NO_INVALIDATION_SHARE_MAX` = 0.50: caps the share of active setups, over sampled as-of dates, whose invalidation zone is unavailable.

## Known limitations

- Daily-anchored only (D-24-01).
- Daily zones are capped at MAX_ZONES_PER_SIDE per side (ZONE-08), so next_level, measured_move and single-price zones are often unavailable near 52-week extremes or for distant projections, which is reported, never padded (D-24-07, D-24-14).
- Liveness windows count daily bars, so a suspension gap counts as no bars.
- Pullback proximity and support_resistance reuse MTF_NEAR_ATR, so changing that Tier 1 parameter moves Tier 4 output.
- Momentum readings restate the CFL-07 definitions from MomentumState fields and add no calculation.
- Firing rates are measured on the committed fixtures only (24-TIER4-MEASUREMENTS.md).
- A measured_move zone that price has already reached, or that is the next_level zone, is reported unavailable (projection_not_beyond_price, projection_zone_is_next_level), so measured_move is available less often from TA_ENGINE_VER 1.6.0 (ZON-07, review WR-01).
- zone_distance_ratio is unavailable with zone_distance_ratio_reason close_inside_invalidation_zone for every range_bound setup and for a pullback whose entry zone contains the close, because the invalidation distance is zero (ZON-09); this is a defined absence, not missing data, and a consumer reads the reason before treating the ratio as missing (review WR-03).

## Out of scope

- A composite score (D-24-15).
- Per-timeframe setups.
- Exposing synthesis to A2 (Phase 25, get_technical_setup).
- Persistence (D-21-01: computed on demand, nothing stored).
- Intraday data.
- Ranking tickers by setups (Phase 27 screener).

## Operator sign-off

- Sign-off 24-10 (2026-10-11): option approve-all
- Operator reply (verbatim): "approve-all"
- Accepted flags: none (## Flags read `none` at TA_ENGINE_VER 1.5.0)
- Value changes: none
- Vetoed: none
- Live re-stamp: done (2026-10-12, ta_engine_ver 1.5.0, 7 tickers; run by operator; BBCA synthesis status available, 4 setups)

- Sign-off 24-14 (2026-10-12): option approve-all (review gap closure WR-01..WR-03, TA_ENGINE_VER 1.6.0)
- Operator reply (verbatim): "approve-all"
- Accepted flags: none (## Flags read `none` at TA_ENGINE_VER 1.6.0)
- Amended rules: SYN-01, ZON-07, ZON-09 (approved)
- Vetoed: none
- Re-stamp choice: now (executed or recorded by 24-15)
- Live re-stamp 24-15: done (2026-10-12, ta_engine_ver 1.6.0, 7 tickers; run by operator; BBCA synthesis status available, 4 setups)
