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
