"""engine/risk/version.py -- RISK-01..06. The risk-plane version stamp.

This versions *numeric risk-verdict output*, not an API:
  major -- a check added or removed
  minor -- a limit constant changed (e.g. an IPS.md sizing cap)
  patch -- an evidence-payload field corrected

`TRIGGER_RULESET_VER` (engine/triggers/version.py) is a SEPARATE constant: a trigger
threshold change must not invalidate stored risk verdicts, and vice versa -- the two rule
families are versioned independently even though they share this module's docstring shape.

To change a risk limit or constant:
  1. make the code change
  2. bump RISK_RULESET_VER in this file
  3. uv run pytest engine/tests/test_ruleset_ver.py --snapshot-update
and commit all three together.
"""
from __future__ import annotations

RISK_RULESET_VER = "1.0.0"
