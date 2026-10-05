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
# 1.1.0 (Phase 19 / IND-08): net_interest_margin_q and credit_cost_q added (minor: ratio keys added).
RATIO_ENGINE_VER = "1.1.0"
