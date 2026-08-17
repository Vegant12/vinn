"""engine/triggers/version.py -- TRIG-01..07. The trigger-plane version stamp.

This versions *numeric trigger output*, not an API:
  major -- a rule added or removed
  minor -- a threshold constant changed
  patch -- an evidence-payload field corrected

Plan 05-10's D-04 hand-tuning loop WILL bump this at least once -- threshold constants are
expected to move as real trigger history accumulates. A threshold change without a bump is
exactly the failure 05-RESEARCH.md Pitfall 8 names: a stored `triggers.ruleset_ver` value
that no longer describes the code that produced it, making historical rows silently
unreproducible.

`RISK_RULESET_VER` (engine/risk/version.py) is a SEPARATE constant: a trigger threshold
change must not invalidate stored risk verdicts, and vice versa -- the two rule families are
versioned independently even though they share this module's docstring shape.

To change a trigger threshold or constant:
  1. make the code change
  2. bump TRIGGER_RULESET_VER in this file
  3. uv run pytest engine/tests/test_ruleset_ver.py --snapshot-update
and commit all three together.
"""
from __future__ import annotations

TRIGGER_RULESET_VER = "1.0.0"
