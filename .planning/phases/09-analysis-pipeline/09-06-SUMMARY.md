---
phase: 09-analysis-pipeline
plan: 06
subsystem: analysis-pipeline
tags: [citation-resolution, pydantic, pure-compute, pipe-08, pipe-09]

# Dependency graph
requires:
  - phase: 09-analysis-pipeline (plan 03)
    provides: "engine/schema/analysis_artifact.py -- AnalysisArtifact, Citation, Finding, GapNote types"
provides:
  - "engine/analysis/citation_resolver.py: parse_number, resolve_citations, uncited_numbers, verify_synthesis"
  - "Typed CitationStatus/CitationResult/CitationReport/SynthesisVerdict result types for PIPE-08/PIPE-09"
affects: [09-08 (write_analysis_artifact MCP tool -- calls verify_synthesis before committing R3's output)]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Pure-compute typed-result module (no I/O) mirroring engine/brief/gaps.py::classify_gaps -- frozen dataclasses, no bare dicts/tuples"
    - "Resolution, not presence-checking: every citation is looked up by Finding.label and its value COMPARED, not merely confirmed to exist"

key-files:
  created:
    - engine/analysis/citation_resolver.py
    - engine/tests/test_citation_resolver.py
  modified: []

key-decisions:
  - "Fixed a truncation bug in the plan's verbatim _NUMERIC_TOKEN regex: a bare 4+-digit run with no thousands separator (e.g. '8050') matched only its first 3 digits ('805') because the alternation's first branch short-circuited before trying the plain-digit-run branch. Rewrote the numeric core as an explicit `\\d{1,3}(?:,\\d{3})+|\\d+` alternation so a comma-grouped figure and a plain digit run both match in full."
  - "AnalysisArtifact.findings requires min_length=1 for every agent tier including R3 (whose own finding list is separate from the A-tier findings its citations point at); test fixtures supply a placeholder R3 finding so tests can exercise citations/narrative without an unrelated schema violation."

patterns-established:
  - "Citation resolution is a pure function over already-parsed artifacts: resolve_citations/uncited_numbers/verify_synthesis take in-memory AnalysisArtifact objects and a Mapping[str, AnalysisArtifact], never touch a filesystem or database."

requirements-completed: [PIPE-08, PIPE-09]

# Metrics
duration: 25min
completed: 2026-08-26
---

# Phase 09 Plan 06: Citation Resolver Summary

**A citation resolver that RESOLVES R3's citations against A-tier Finding values (with unit-aware numeric comparison and relative tolerance) instead of merely checking that a cited artifact exists, plus a companion scan that flags any numeric figure in R3's prose that no citation asserts.**

## Performance

- **Duration:** 25 min
- **Started:** 2026-08-26T (session start)
- **Completed:** 2026-08-26
- **Tasks:** 2
- **Files modified:** 2 (both created)

## Accomplishments
- `parse_number` parses currency/percent/multiple figures into a `NumericValue(amount, unit)`, correctly rejecting prose and ISO dates as non-figures
- `resolve_citations` resolves each `Citation` against the `Finding` it names in the cited A-tier artifact, distinguishing `UNRESOLVED` (missing artifact/label) from `MISMATCH` (found, but the value differs) -- the exact "real citation, subtly wrong number" hallucination class the plan's Don't-Hand-Roll table calls out
- `uncited_numbers` + `verify_synthesis` implement PIPE-08: every numeric claim in R3's narrative/disconfirming_evidence/changes_since_last_run must be asserted by some citation, with a narrow, explicitly-rationalized allowlist (ISO dates, bare integers 1-20)
- `verify_synthesis` raises `ValueError` for a non-R3 artifact rather than silently returning `ok=True`, so a mis-wired call site fails loudly

## Task Commits

Each task was committed atomically:

1. **Task 1: parse_number and resolve_citations** - `d42f0e9` (feat)
2. **Task 2: uncited_numbers and verify_synthesis** - `dbf84c0` (feat)

_Note: both tasks extend the same module file; committed as two separate diffs (module content built incrementally, then extended) rather than one combined patch, to keep task-level history atomic._

## Files Created/Modified
- `engine/analysis/citation_resolver.py` - `parse_number`, `CitationStatus`/`CitationResult`/`CitationReport`, `resolve_citations` (Task 1); `uncited_numbers`, `SynthesisVerdict`, `verify_synthesis` (Task 2). 297 lines, no filesystem/database/subprocess access.
- `engine/tests/test_citation_resolver.py` - 32 tests covering behaviors 1-22 from the plan, plus 2 extra structural tests (frozen-dataclass check, pure-no-I/O check via `monkeypatch`ed `open`).

## Decisions Made
- Fixed the `_NUMERIC_TOKEN` regex truncation bug described above (Rule 1 auto-fix -- the plan's verbatim regex failed its own Test 17 requirement).
- Kept `resolve_citations`'/`uncited_numbers`' internals close to the plan's literal spec otherwise; deviations were limited to the one regex fix and a docstring rewording to avoid a false-positive match against the acceptance-criteria's `grep -c "subprocess"` check (the module's own docstring said "no subprocess", which the grep innocently flagged -- reworded to "no external process spawning of any kind").

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed `_NUMERIC_TOKEN` regex truncating ungrouped 4+-digit numbers**
- **Found during:** Task 2, running Test 17 (`uncited_numbers("close was 8050 today", citations_with_"8,050")` expected to return `()`)
- **Issue:** The plan's verbatim two-alternative regex (`\d{1,3}(?:,\d{3})*...|...\d+...`) tries the first, comma-grouped alternative first at every position; for a bare "8050" (no thousands separator) that alternative partially matches "805" and stops there (Python `re` alternation does not backtrack to try a longer overall match once an alternative succeeds), leaving the trailing "0" as a second, lookbehind-blocked non-match. Net effect: `uncited_numbers` reported a spurious `"805"` uncited-claim token even though the citation covered the number in full.
- **Fix:** Rewrote the numeric core as `(?:\d{1,3}(?:,\d{3})+|\d+)` -- an explicit alternation between "at least one comma-group" and "plain digit run" -- inside the same prefix/suffix wrapper, so "8,050" and "8050" both match to their full extent.
- **Files modified:** engine/analysis/citation_resolver.py (only the `_NUMERIC_TOKEN` regex definition)
- **Verification:** Test 17 and the full 32-test suite pass; `uv run ruff check` and `uv run mypy engine/analysis/citation_resolver.py` both clean.
- **Committed in:** dbf84c0 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 bug fix)
**Impact on plan:** The fix corrects a functional defect that would have caused false uncited-claim reports for common bare-integer prose (e.g. plain volume figures without thousands separators). No scope creep -- confined to the one regex.

## Issues Encountered
- The plan's example test fixtures implicitly assumed `AnalysisArtifact.findings` could be empty for R3 test artifacts; the schema (from plan 09-03) enforces `min_length=1` for every agent tier, including R3. Test fixtures were adjusted to supply a placeholder R3 finding (`label="synthesis", value="see narrative"`) so R3-tier test artifacts validate without affecting citation-resolution behavior under test.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- `verify_synthesis` is ready for plan 09-08 to call from `write_analysis_artifact` before committing R3's synthesis to the journal, turning `ok is False` into a `ToolError`.
- No blockers. All acceptance criteria in the plan (grep checks, inline `python -c` smoke tests, pytest/ruff/mypy) pass.

---
*Phase: 09-analysis-pipeline*
*Completed: 2026-08-26*

## Self-Check: PASSED

- FOUND: engine/analysis/citation_resolver.py
- FOUND: engine/tests/test_citation_resolver.py
- FOUND: .planning/phases/09-analysis-pipeline/09-06-SUMMARY.md
- FOUND commit: d42f0e9
- FOUND commit: dbf84c0
