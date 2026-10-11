"""engine/ta/synth_params.py -- the ONLY file holding Tier 4 tunables (D-24-10).

Mirrored in policy/ta-setups.md and parity-tested by
engine/tests/test_ta_synth_policy_parity.py. Any edit changes TA output and requires a
TA_ENGINE_VER bump in the same commit. Modules read these at call time (`sp.NAME`, never
`from ... import NAME`, never cached in a module-level dict) so the report's sensitivity grid
can patch them. Tier 4 is daily-only (D-24-01), so there is no per-timeframe helper.
"""
from __future__ import annotations

from typing import Final

SETUP_LIVE_BARS: Final = 10  # SYN-03
