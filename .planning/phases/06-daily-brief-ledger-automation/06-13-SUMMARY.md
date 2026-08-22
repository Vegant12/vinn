---
phase: 06-daily-brief-ledger-automation
plan: 13
subsystem: api
tags: [brief-rendering, risk-checks, testing, gap-closure]

# Dependency graph
requires:
  - phase: 06-daily-brief-ledger-automation
    provides: engine/brief/render.py (BRIEF-02..09 renderer), engine/risk/checks.py (check_correlated_cluster)
provides:
  - "_CONTRIBUTOR_KEYS in engine/brief/render.py now includes 'clusters', the only evidence key check_correlated_cluster actually writes"
  - "_flatten_tickers helper that flattens one level of nesting (list of lists), sorted and de-duplicated"
  - "Cross-module drift guard test proving the real check_correlated_cluster producer and the real _contributing_line consumer agree on the evidence key"
affects: [06-daily-brief-ledger-automation]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Cross-module drift guard: a test that calls the real producer function and feeds its output directly to the real consumer function, so a key rename on either side breaks a test instead of silently drifting"

key-files:
  created: []
  modified:
    - engine/brief/render.py
    - engine/tests/test_brief_render.py
    - engine/tests/test_risk_checks.py

key-decisions:
  - "Kept _contributing_line's fallback semantics: an evidence key present but holding an empty flattened list now falls through to the next key instead of rendering an empty 'Contributing:' line — a real behavior change from the pre-existing code, scoped exactly to WA-02's fix"
  - "Chose to add the render->risk-checks test dependency direction (test_risk_checks.py imports from engine.brief.render) rather than the reverse, since engine/brief/render.py is pure and imports nothing from engine.risk, avoiding any import cycle"

patterns-established:
  - "Cross-module drift guard: real producer output -> real consumer function, asserted directly in a test, for any evidence-shaped coupling between risk checks and the brief renderer"

requirements-completed: [BRIEF-05]

# Metrics
duration: 12min
completed: 2026-08-22
---

# Phase 06 Plan 13: Correlated-Cluster Contributing-Tickers Fix Summary

**Fixed `_CONTRIBUTOR_KEYS` omitting `"clusters"` (the only evidence key `check_correlated_cluster` writes), added a nesting-aware `_flatten_tickers` helper, and added a cross-module drift guard so producer/consumer evidence-key agreement can never silently break again.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-08-22 (session start)
- **Completed:** 2026-08-22
- **Tasks:** 2 completed
- **Files modified:** 3

## Accomplishments
- A `correlated_cluster` WARN now renders `Contributing: <sorted, de-duplicated ticker list>` instead of the misleading "not recorded in evidence"
- `_flatten_tickers` handles both flat (`contributors`, `tickers`, `members`) and one-level-nested (`clusters`) evidence shapes without new imports, keeping `render.py` pure
- 6 new render-level regression tests using `check_correlated_cluster`'s literal evidence payload shape
- 2 new cross-module tests in `test_risk_checks.py` proving the real check output flows correctly into the real renderer, and guarding against future key drift

## Task Commits

Each task was committed atomically:

1. **Task 1: Nesting-aware contributor rendering for cluster evidence** - `168f126` (fix)
2. **Task 2: Cross-module drift guard driven by the real check function** - `3464937` (test)

_Note: TDD-style verification was applied to Task 2's acceptance criterion (temporarily reverting the `"clusters"` key to confirm the new test fails), then the fix was restored before committing._

## Files Created/Modified
- `engine/brief/render.py` - Added `"clusters"` to `_CONTRIBUTOR_KEYS`; replaced `_contributing_line`'s inline list-check with a new `_flatten_tickers` helper that flattens one level of nesting, sorts, and de-duplicates
- `engine/tests/test_brief_render.py` - Added 6 regression tests covering nested clusters, single-cluster, overlapping-cluster dedup, empty-list fallthrough, flat-list regression, and a `_CONTRIBUTOR_KEYS` membership check; extended the `render` import block
- `engine/tests/test_risk_checks.py` - Added `test_correlated_cluster_evidence_renders_in_the_brief` (real `check_correlated_cluster` output fed to the real `_contributing_line`) and `test_correlated_cluster_evidence_key_is_a_contributor_key` (drift guard); added the `from engine.brief.render import ...` import

## Decisions Made
- The empty-list-falls-through behavior change (an evidence key holding `[]` now continues to the next key rather than rendering an empty `Contributing:` line) is a deliberate, in-scope correctness fix per the plan's `<action>` note — it makes "not recorded in evidence" the only way to represent "no members known," rather than two representations (empty line vs. explicit fallback message) for the same state.
- No new module dependency was introduced in `render.py`; `_flatten_tickers` uses only builtins already available via the existing `Mapping`/stdlib imports.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- WA-02 (06-REVIEW.md, 06-VERIFICATION.md) is closed: the real `check_correlated_cluster` -> `_contributing_line` data flow is now covered by both unit-level (render) and cross-module (risk-checks) tests.
- No blockers for subsequent phase-06 plans.

## Self-Check: PASSED

All commits verified present in git log:
- `168f126` - fix(06-13): render correlated_cluster contributing tickers
- `3464937` - test(06-13): cross-module drift guard for correlated_cluster evidence

All modified files verified present on disk: `engine/brief/render.py`, `engine/tests/test_brief_render.py`, `engine/tests/test_risk_checks.py`.

Verification commands re-run and passing:
- `uv run pytest engine/tests/test_brief_render.py engine/tests/test_risk_checks.py -q` -- all pass, golden snapshots pass without `--snapshot-update`
- `uv run mypy engine/brief/render.py` -- no issues
- `uv run pytest engine/tests/ -k zero_token -q` -- passes (renderer purity intact)
- Confirmed `test_correlated_cluster_evidence_renders_in_the_brief` fails when `"clusters"` is reverted from `_CONTRIBUTOR_KEYS`, then restored the fix and re-verified clean `git diff`

---
*Phase: 06-daily-brief-ledger-automation*
*Completed: 2026-08-22*
