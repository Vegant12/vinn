"""engine/risk/version.py -- RISK-02, RISK-03, RISK-05, RISK-06. The risk-plane version stamp.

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
  3. update the pin in engine/tests/test_risk_checks.py::test_risk_version_and_check_order
-- and commit all three together. (There is no risk-plane snapshot;
engine/tests/test_ruleset_ver.py locks TRIGGER_RULESET_VER only.)

2.0.0 (2026-10-02, Phase 17): single_position, sector and top5_concentration removed -- major
bump per the rule above.
"""
from __future__ import annotations

RISK_RULESET_VER = "2.0.0"
