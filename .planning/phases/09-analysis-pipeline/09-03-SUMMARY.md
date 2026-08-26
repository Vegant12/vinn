---
phase: 09-analysis-pipeline
plan: 03
subsystem: analysis-pipeline
tags: [pydantic, schema-validation, frontmatter, ruamel-yaml, hard-rule-enforcement]

# Dependency graph
requires:
  - phase: 09-analysis-pipeline
    provides: "plan 09-01's engine/analysis package and tier-scoped MCP configs"
provides:
  - "engine/schema/analysis_artifact.py -- AnalysisArtifact/Finding/Citation/GapNote, the
    RATING_LITERALS/VALUATION_PHRASES vocabulary gate, and rating_vocabulary_hits() as the one
    shared word list for the schema, the future CI check (plan 09-13) and agent-definition tests"
  - "engine/analysis/artifact_io.py -- render_artifact/parse_artifact/artifact_rel_path, the
    markdown projection of an AnalysisArtifact at analysis/<ticker>/<date>/<agent>.md"
affects: [09-06, 09-08, 09-13]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Structural HARD RULE enforcement via @model_validator(mode='after'), mirroring
      UpdatePositionPatch/CommitDecisionParams' 'guarantee lives in the type, not a runtime
      branch' discipline"
    - "Two-regex vocabulary gate: a case-sensitive token list for Rating literals and a
      case-insensitive phrase list for valuation judgment, so IDX field names (ForeignBuy,
      foreign_buy) never trip a naive case-insensitive match"
    - "String-in/string-out I/O module (artifact_io.py) with zero filesystem access -- the
      writer (MCP tool) and reader (citation resolver) own I/O, this module owns only
      transformation"

key-files:
  created:
    - engine/schema/analysis_artifact.py
    - engine/analysis/artifact_io.py
    - engine/tests/test_analysis_artifact.py
    - engine/tests/test_artifact_io.py
  modified: []

key-decisions:
  - "R3 is checked against RATING_LITERALS (never STRONG_BUY/BUY/etc.) but exempt from
    VALUATION_PHRASES, because R3's job is comparing evidence against the stored thesis, which
    legitimately requires naming 'fair value' or 'target price' when the thesis itself does"
  - "Citation._numeric_claims_are_resolvable requires a numerically-labelled claim's value to
    carry a digit, so PIPE-09's citation resolver can compare against the source Finding exactly
    rather than by prose regex"
  - "parse_artifact reads ONLY the YAML frontmatter; the markdown body is a projection with no
    authority, so a hand-edited body can never smuggle a fact past validation"

patterns-established:
  - "AnalysisArtifact hard rules: A-tier structurally cannot carry thesis_status/
    disconfirming_evidence/citations; R3 structurally must carry all three"

requirements-completed: [PIPE-05, PIPE-06, PIPE-07, PIPE-10, PIPE-11]

# Metrics
duration: 25min
completed: 2026-08-26
---

# Phase 09 Plan 03: Analysis Artifact Schema + Markdown I/O Summary

**Blueprint 8.2's two HARD RULEs (analysts never rate; only R3 carries a thesis verdict) are
now unconstructible-model invariants, not prompt discipline — enforced by
`engine/schema/analysis_artifact.py` and round-tripped losslessly through
`engine/analysis/artifact_io.py`'s markdown renderer.**

## Performance

- **Duration:** ~25 min
- **Tasks:** 2 completed
- **Files modified:** 4 (all created)

## Accomplishments

- `AnalysisArtifact`/`Finding`/`Citation`/`GapNote` make an A-tier artifact that rates, omits a
  data-gaps section, or carries an undated figure structurally impossible to construct; likewise
  an R3 artifact with no thesis status, no disconfirming evidence, or no citations
- The vocabulary gate is deliberately two separate regexes (case-sensitive `RATING_LITERALS`,
  case-insensitive `VALUATION_PHRASES`) so IDX's own field names — `ForeignBuy`, `foreign_buy`,
  "buy volume" — never trip it; verified directly by test and by an acceptance-criteria one-liner
- `render_artifact`/`parse_artifact` round-trip exactly for both an A-tier and an R3 artifact,
  render deterministically with LF-only line endings, and land at the precise
  `analysis/<ticker>/<date>/<agent>.md` path (lowercase stem) that
  `read_analysis_artifacts` already globs

## Task Commits

Each task followed the RED → GREEN TDD cycle (test file committed first and confirmed failing
via `ModuleNotFoundError` before the implementation was restored):

1. **Task 1: engine/schema/analysis_artifact.py** —
   `7765eb8` (test: failing tests, confirmed RED) → `47a6862` (feat: implementation, GREEN)
2. **Task 2: engine/analysis/artifact_io.py** —
   `145bf37` (test: failing tests, confirmed RED) → `8d2857b` (feat: implementation, GREEN)

**Plan metadata:** committed with this SUMMARY.

## Files Created/Modified

- `engine/schema/analysis_artifact.py` — `Finding`, `Citation`, `GapNote`, `AnalysisArtifact`,
  `RATING_LITERALS`/`VALUATION_PHRASES`, `rating_vocabulary_hits()`, `AnalysisArtifactAdapter`
- `engine/analysis/artifact_io.py` — `artifact_rel_path`, `render_artifact`, `parse_artifact`
- `engine/tests/test_analysis_artifact.py` — 20 tests covering all 13 behaviors in the plan
- `engine/tests/test_artifact_io.py` — 11 tests covering all 10 behaviors in the plan

## Decisions Made

- Test 9 of `test_artifact_io.py` (parse_artifact on a hard-rule-violating frontmatter) mutates
  the parsed `post.metadata` dict directly and re-dumps with the same `RuamelYAMLHandler`, rather
  than hand-crafting the expected ruamel YAML output string — more robust against any future
  formatting change in the handler, same behavioral coverage.
- All other decisions matched the plan's literal specification; no architectural deviation.

## Deviations from Plan

None — plan executed exactly as written. Both tasks' acceptance criteria (grep checks, the
`rating_vocabulary_hits` one-liner, `artifact_rel_path` one-liner, `ruff check`, `mypy`) all pass
as specified, and the full `engine/tests/` suite shows no regressions (exit 0; the one
"snapshot failed" line in the syrupy summary is a pre-existing, non-blocking report unrelated to
these files — no test in this plan uses snapshot fixtures, and the run's exit code is 0).

## Self-Check: PASSED

- FOUND: engine/schema/analysis_artifact.py
- FOUND: engine/analysis/artifact_io.py
- FOUND: engine/tests/test_analysis_artifact.py
- FOUND: engine/tests/test_artifact_io.py
- FOUND: 7765eb8, 47a6862, 145bf37, 8d2857b (all present in `git log`)
