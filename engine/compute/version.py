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
"""
from __future__ import annotations

ENGINE_VER = "1.0.0"
