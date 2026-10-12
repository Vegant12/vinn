---
phase: 25-a2-integration-with-ta-evidence
plan: 08
subsystem: analysis
tags: [ta, grammar, gap-closure, WR-02, IN-01]
requires: []
provides:
  - normalised is_ta_label used at every TA-ness call site
  - "\\Z-anchored TA_LABEL_RE and TA_SCALAR_VALUE_RE"
affects: [engine/ta/finding_grammar.py, engine/schema/analysis_artifact.py, engine/analysis/citation_resolver.py]
key-files:
  modified:
    - engine/ta/finding_grammar.py
    - engine/schema/analysis_artifact.py
    - engine/analysis/citation_resolver.py
    - engine/tests/test_a2_ta_discipline.py
    - engine/tests/test_citation_resolver.py
decisions:
  - "is_ta_label collapses whitespace and casefolds; canonical form enforced by TA_LABEL_RE, so near-miss labels fail PIPE-20 instead of opting out"
metrics:
  tasks: 2
  completed: 2026-10-12
---

# Phase 25 Plan 08: Normalised TA label detection Summary

Closes review findings WR-02 (TA-ness decided by raw prefix test) and IN-01 (`$` anchor accepted trailing newline). `is_ta_label` is now whitespace/case-normalised and used by the A4/A5 ban, the A2 TA list (cap, grammar, scalar, source checks) and the citation resolver's zero-tolerance decision.

## Commits
- Task 1 RED: 510fc69; GREEN: 591f9e2
- Task 2 RED: 88f71e8; GREEN: 9dfed27

## Verification
- test_a2_ta_discipline, test_citation_resolver, test_analysis_artifact, test_agent_definitions all green
- `python -m engine.checks.analysis_artifacts` exits 0 (committed artifacts still validate)
- ruff and mypy clean on touched files

## Deviations from Plan
- Task 2 RED: the three resolver tests (padded/double-space citation labels) already passed before the fix, because `_collapse` is applied in finding lookup and the padded-label variants already resolved with the expected status in those cases. They are kept as regression guards; the production change was still applied as specified. The schema near-miss tests failed red as expected.
- `ruff check --fix` over engine/tests incidentally edited an unrelated file (test_cloud_run_deploy_scripts.py); reverted, not committed. Pre-existing E501 and format warnings in unrelated test files and the two production files (docstring/format drift) are out of scope.

## Known Stubs
None.

## Self-Check: PASSED
