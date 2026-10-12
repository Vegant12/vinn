---
phase: 25-a2-integration-with-ta-evidence
plan: 02
subsystem: analysis-artifact-schema
tags: [a2, ta, pipe-19, pipe-20, pipe-21, pipe-22]
requires: ["25-01"]
provides:
  - A2 caps, hedge/certainty lexicons, TA-finding and status-inflation validators in engine/schema/analysis_artifact.py
affects: [25-03, 25-07]
key-files:
  created: [engine/tests/test_a2_ta_discipline.py]
  modified: [engine/schema/analysis_artifact.py]
decisions:
  - "D-25-07: caps are single-home OPERATOR-TUNABLE constants; hedges counted, inflators refused"
  - "D-25-08: 'narrative numbers must equal finding values' NOT adopted (would fail committed BBCA a2.md); status inflation IS adopted"
  - "D-25-10: only A2 may carry TA findings (A4/A5 refused, PIPE-19)"
metrics:
  tasks: 2
  files: 2
  completed: 2026-10-12
---

# Phase 25 Plan 02: A2 TA Discipline Summary

A2 artifacts are now schema-gated for caps, certainty language, unique labels, atomic engine-versioned TA findings and status inflation; A4/A5 cannot carry TA findings.

## Final constants (OPERATOR-TUNABLE, Phase 25, PIPE-22)
A2_NARRATIVE_MAX = 2500, A2_FINDINGS_MAX = 40, A2_TA_FINDINGS_MAX = 24, A2_HEDGE_MAX = 3.

## Decisions
D-25-07, D-25-08 (for the 25-07 operator checkpoint), D-25-10 as in the plan. TA_LABEL_RE is imported from engine.ta.finding_grammar (not redefined).

## Deviations from Plan
Tasks 1 and 2 were implemented and committed together (3d093bd) since the status-inflation block is a sub-rule of the same method; the "2c-h" marker was never left in place. No behavioural deviation.

## Deferred Issues
`test_ta_synthesis.py::test_zon09_ratio_never_read_by_production_code` fails because `engine/ta/catalog.py:241-242` (plan 25-01) reads `zone_distance_ratio`. Not caused by this plan; logged in deferred-items.md. It needs resolving (catalog should not read the attribute, or the ZON-09 test must be amended) before phase verification.

Repo-wide ruff/mypy have many pre-existing errors in unrelated files; files owned by this plan are ruff- and mypy-clean.

## Known Stubs
None.

## Self-Check: PASSED
`python -m engine.checks.analysis_artifacts` prints OK; 42 new tests plus write_analysis_artifact/analysis_artifact/artifact_io suites pass; commit 3d093bd exists.
