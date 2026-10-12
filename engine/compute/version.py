"""engine/compute/version.py -- IND-03. The compute-plane version stamp.

ONE string covers engine/compute/adjust.py and engine/compute/indicators.py together,
because an adjustment-factor change moves every indicator value just as surely as an
indicator-formula change does. IND-03's rule: any commit that changes a numeric output of
either module MUST bump this constant in the same commit. engine/tests/test_indicators.py
enforces that mechanically with a syrupy snapshot of this value (plan 04-06).

Semver-shaped, but it versions *numeric output*, not an API:
  major -- a change in adjustment methodology (e.g. TERP formula replaced)
  minor -- an indicator added or removed
  patch -- a numeric correction to an existing indicator

To change an indicator formula or the adjustment methodology:
  1. make the code change
  2. bump ENGINE_VER in this file
  3. uv run pytest engine/tests/test_indicators.py --snapshot-update
and commit all three together. Steps 1 and 3 without step 2 leave
test_engine_ver_snapshot green while the payload silently changed meaning -- which is the
exact failure IND-03 forbids. Steps 2 and 3 without step 1 is a no-op version bump, which
is harmless but pointless.
"""
from __future__ import annotations

ENGINE_VER = "1.0.0"

# ---------------------------------------------------------------------------
# 999.1 -- fundamental ratios
# ---------------------------------------------------------------------------
# A SECOND string, deliberately not merged into ENGINE_VER above.
#
# ENGINE_VER is one string for adjust.py and indicators.py because those two are coupled: an
# adjustment-factor change moves every indicator value. Fundamental ratios have no such
# coupling in either direction -- they are computed from `financials` payloads, never from the
# corporate-action-adjusted price series, so a ratio-formula change moves no indicator and an
# indicator-formula change moves no ratio. Sharing one string would mean every ratio tweak
# forced a re-snapshot of every price and indicator golden file (and vice versa), turning the
# version stamp into noise and training the reader to regenerate snapshots reflexively -- which
# is exactly the habit IND-03's mechanism exists to prevent.
#
# Semver-shaped, but it versions *numeric output*, not an API:
#   major -- a change in what a ratio MEANS (e.g. NIM's earning-asset basket redefined)
#   minor -- a ratio added to or removed from policy/fundamental-ratios.yml
#   patch -- a numeric correction to an existing ratio's evaluation
#
# NOTE: policy/fundamental-ratios.yml is an INPUT to the computation. Editing a basket there
# changes stored values just as surely as editing Python would, so a registry edit requires a
# bump here too. engine/tests/test_ratios.py::test_registry_shape_snapshot enforces that
# mechanically by snapshotting the registry alongside the version.
#
# To change a ratio formula or the registry:
#   1. make the change (engine/compute/ratios.py and/or policy/fundamental-ratios.yml)
#   2. bump RATIO_ENGINE_VER in this file
#   3. uv run pytest engine/tests/test_ratios.py --snapshot-update
# and commit all three together. Steps 1 and 3 without step 2 leave
# test_ratio_engine_ver_snapshot green while the payload silently changed meaning.
# 1.1.0 (Phase 19 / IND-08): net_interest_margin_q and credit_cost_q added (minor: keys added).
RATIO_ENGINE_VER = "1.1.0"

# ---------------------------------------------------------------------------
# Phase 20 -- technical analysis (TA-23)
# ---------------------------------------------------------------------------
# A THIRD string, deliberately not merged into ENGINE_VER.
#
# TA output (engine/ta/: confirmed pivots, weekly/monthly bars, and every Tier 1-4 output built
# on them) has its own golden snapshots in engine/tests/test_ta_engine_ver.py. Sharing ENGINE_VER
# would force a re-snapshot of every indicator golden file on every TA change (and vice versa),
# training the reflexive regeneration IND-03 exists to prevent.
#
# Semver-shaped, versioning *TA output*, not an API:
#   major -- a change in confirmation or timeframe semantics (fractal k, the closed-period rule,
#            what confirmed_date means, how weekly/monthly bars are built)
#   minor -- a TA output added or removed
#   patch -- a numeric correction to an existing TA output
#
# TA is NOT independent of ENGINE_VER: engine/ta/ consumes adjust.adjusted_bars() and
# indicators.fractal_pivots(). The TA version snapshot therefore records ENGINE_VER too, so an
# ENGINE_VER bump turns test_ta_engine_ver_snapshot red and forces a conscious TA decision:
# either bump TA_ENGINE_VER (the adjusted daily series or fractal_pivots changed, so TA output
# moved), or regenerate test_ta_engine_ver.ambr without a TA bump and state "no TA effect" in
# the commit message (the change only touched indicator fields engine/ta/ never reads).
#
# To change a TA calculation:
#   1. make the change under engine/ta/
#   2. bump TA_ENGINE_VER in this file
#   3. uv run pytest engine/tests/test_ta_engine_ver.py --snapshot-update
#      (then delete any `test_ta_change_without_version_bump_is_caught.1` entry; see that test)
# and commit all three together. Steps 1 and 3 without step 2 leave
# test_ta_engine_ver_snapshot green while the payload silently changed meaning.
# 1.1.0 (Phase 21 / TA-02..05, TA-07): Tier 1 evidence added -- structure, BOS/CHoCH, zones,
# breakouts, alignment (minor: outputs added; pivot semantics unchanged).
# 1.1.1 (Phase 21 / 21-11, gap closure): BRK-01 de-bounce -- BRK-09 re-arm hysteresis (REARM_MARGIN_ATR) and BRK-10 same-bar collapse; fewer breakout events and broken_level tags (patch: correction to an existing output).
# 1.2.0 (Phase 22 / TA-08..TA-14): Tier 2 chart patterns added to the evidence -- 13 families,
# lifecycle, decomposable confidence, conflicts (minor: outputs added; pivots and Tier 1 outputs
# unchanged).
# 1.2.1 (Phase 22 / 22-16, firing-review gap closure): operator-approved value
# SWING_MIN_ATR_CONVERGING 2.0->3.0 (patch: numeric correction to existing pattern outputs).
# 1.3.0 (Phase 23 / TA-15..TA-18): Tier 3 confirmation evidence added -- momentum state, volume
# confirmation, RSI/MACD divergence, failed breakouts, conflicts (minor: outputs added; pivots,
# Tier 1 and Tier 2 outputs unchanged).
# 1.4.0 (Phase 23 / 23-11, gap closure): DivergenceEvent.live added (DIV-08, DIV_CONFIRMED_LIVE_BARS); CFL-03 lists live divergences only (minor: output added; pivots, Tier 1 and Tier 2 outputs unchanged).
# 1.4.1 (Phase 23 / 23-12, gap closure): CFL-04 lists only developing Tier 1 breakouts below WEAK_VOLUME_CONFLICT_RATIO_MAX; CFL-05 uses FAILED_MOVE_LIVE_BARS and ends when the close moves back beyond the edge; CONFLICT_RECENT_BARS_* removed (patch: correction to existing conflict outputs; pivots, Tier 1 and Tier 2 outputs unchanged).
# 1.4.2 (Phase 23 / 23-15, gap closure for review WR-01): VOL-06 contracting now tests the whole-window mean against CONTRACTION_VOL_RATIO_MAX, as approved rule VOL-06 and D-23-08 state (1.4.1 tested the second-half mean); fewer windows contract (patch: correction to an existing output; pivots, Tier 1 and Tier 2 outputs unchanged).
# 1.5.0 (Phase 24 / TA-19..TA-22): Tier 4 setup synthesis added -- TAEvidence.synthesis with setups, entry/target/invalidation zones, scenarios and decomposed components (minor: outputs added; pivots and Tier 1-3 outputs unchanged).
# 1.6.0 (Phase 24 / 24-11..24-12, gap closure for review WR-01..WR-03): Setup.zone_distance_ratio_reason added (ZON-09: no_invalidation, close_inside_invalidation_zone or the first target zone's reason when the ratio is unavailable); measured_move is unavailable with projection_not_beyond_price or projection_zone_is_next_level unless its zone lies wholly beyond the close and is not the next_level zone (ZON-07); a bar_dates mismatch gives an unavailable synthesis with reason bar_dates_mismatch instead of raising (SYN-01) (minor: output field added; pivots and Tier 1-3 outputs unchanged).
TA_ENGINE_VER = "1.6.0"
