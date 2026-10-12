---
phase: 25-a2-integration-with-ta-evidence
plan: 09
subsystem: analysis
tags: [ta, gap-closure, WR-03, IN-03, PIPE-19, PIPE-20]
requires: []
provides:
  - PIPE-20 CATALOG-ERROR distinct from UNVERIFIABLE in the verifier
  - named ToolError for catalog defects in get_technical_setup / get_technical_levels
affects: [engine/ta/catalog.py, engine/analysis/ta_evidence_check.py, mcp_servers/idx_data/tools/technical.py]
key-files:
  modified:
    - engine/ta/catalog.py
    - engine/analysis/ta_evidence_check.py
    - mcp_servers/idx_data/tools/technical.py
    - engine/tests/test_ta_catalog.py
    - engine/tests/test_ta_evidence_check.py
    - engine/tests/test_technical_tools.py
decisions:
  - "WR-03 rule: ValueError/StalePivotsError from compute_ta_evidence_for is a data gap (D-25-02 envelope / UNVERIFIABLE); ValueError while building catalog rows is an engine defect (logged ERROR, CATALOG-ERROR problem or ToolError). data=None is never used for a defect."
metrics:
  tasks: 2
  completed: 2026-10-12
---

# Phase 25 Plan 09: Catalog defects vs data gaps Summary

Closes WR-03 and IN-03. A broken catalog can no longer be reported as stale pivots, and row-building errors no longer escape the TA tools unnamed.

## Commits
- Task 1 RED: fefadf7; GREEN: 85a99d0
- Task 2 RED: bce3931 ; GREEN: d03aea4

## Changes
- catalog: `_tf` raises `ValueError("PIPE-20: ... has no 'tf' timeframe")` instead of leaking StopIteration; `_zone_slot` typed `SetupZone`, assert removed (IN-03).
- verifier: compute and catalog build handled in separate try blocks; `catalog_errors` kw on `verify_ta_findings`; defect yields `PIPE-20 CATALOG-ERROR` (non-empty, so the fail-closed dispatch guard still holds) and an ERROR log.
- tools: `_catalog_defect` logs at ERROR and raises `ToolError("PIPE-20 CATALOG-ERROR: ...")`; `_evidence` data-gap path unchanged. a2.md untouched (104 lines).

## Verification
test_technical_tools, test_agent_definitions, test_ta_catalog, test_ta_evidence_check green; ruff and mypy clean on touched files.

## Deviations from Plan
None of substance. Task 1 RED: my initial dataclasses import was skipped by a naive check and added at module level in the GREEN commit; one ruff SIM117 fix in a new test.

## Known Stubs
None.

## Self-Check: PASSED
