---
phase: 01-governance-policy-thesis-foundation
plan: 08
subsystem: testing
tags: [git, ci, pydantic, governance, state-integrity]

# Dependency graph
requires:
  - phase: 01-governance-policy-thesis-foundation
    provides: "engine/tests/conftest.py (scratch_repo, scratch_remote, git helper) and the watchlist_valid.md / position_valid.md golden fixtures, from plan 01-04"
provides:
  - "engine/checks/event_log.py — STATE-07 order-preserving-superset check over `## Event log` rows across two git revisions, scoped to positions/"
  - "engine/checks/security_identity.py — STATE-08 immutability AND STATE-10 promotion continuity in one module"
  - "Both modules run cleanly as python -m entry points against the real repository, ready for CI wiring in plan 01-09"
affects: [01-09, 01-10, 01-11]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Git-native CI checks: subprocess calls to `git show`/`git diff`/`git ls-tree`/`git log`, never a mock, because the finding being enforced is about what git's object store does and does not record"
    - "Content-based identity checks instead of rename-detection-based checks — a git diff similarity score is a heuristic, not a stored fact, and is proven (measured R055/R018) to silently stop firing on realistic promotions"

key-files:
  created:
    - engine/checks/event_log.py
    - engine/checks/security_identity.py
    - engine/tests/test_event_log.py
    - engine/tests/test_security_identity.py
  modified: []

key-decisions:
  - "security_identity.py merges STATE-08 (immutability) and STATE-10 (promotion continuity) into one module keyed on security_id content, per RESEARCH §L.2.2 — engine/checks/security_id_stable.py was never created"
  - "event_log.py's path filter stays scoped to `-- positions/` and is not widened to watchlist/ — D-27 gives watchlist files no event log, and the complementary rejection lives in plan 01-07's validate_watchlist.py"
  - "Neither check depends on github.event.before, so plan 01-09's CI wiring needs an `if:` guard only on event_log.py (which takes two revisions), not on security_identity.py (which reads only HEAD and its history)"

patterns-established:
  - "For any future git-history-dependent check: read historical blobs with `git show <rev>:<path>` and parse with a narrow regex over the raw frontmatter block, never by importing the current Pydantic schema — historical blobs may predate the schema and a parse failure must degrade to a reported finding, not a crash"

requirements-completed: [STATE-07, STATE-08, STATE-10]

duration: 3min
completed: 2026-08-08
---

# Phase 1 Plan 08: Git-native state-integrity checks Summary

**Two CI-ready check modules enforcing append-only event logs and cross-directory security-identity continuity, both content-based and neither dependent on git rename detection (measured to silently fail on realistic promotions).**

## Performance

- **Duration:** ~3 min (commit-to-commit)
- **Started:** 2026-08-08T10:42:02+07:00
- **Completed:** 2026-08-08T10:44:24+07:00
- **Tasks:** 2
- **Files modified:** 4 (all new)

## Accomplishments
- `engine/checks/event_log.py`: an order-preserving-subsequence predicate over parsed `## Event log`
  table rows, scoped to `positions/`, that fails on deletion, mutation or reordering while accepting
  both append-at-bottom and prepend-at-top (the blueprint's newest-first convention), with a
  `Allow-event-log-rewrite:` commit-trailer escape hatch for legitimate corrections
- `engine/checks/security_identity.py`: a two-layer, whole-tree/whole-history check spanning
  `positions/` and `watchlist/` that (1) enforces `security_id` uniqueness and single-directory
  ticker residency, and (2) verifies `security_id` is unchanged since a ticker's first appearance
  in either directory — content-based, so it survives promotions that defeat git's rename detection
- 19 new tests total (9 event-log, 10 security-identity), all using real git in `tmp_path`, none
  mocked

## Task Commits

Each task was committed atomically:

1. **Task 1: STATE-07 append-only event log check, scoped to positions/** - `ba853ce` (feat)
2. **Task 2: STATE-08 + STATE-10 merged security_identity check** - `74673e3` (feat)

**Plan metadata:** committed alongside this summary (worktree mode — SUMMARY.md only; STATE.md/ROADMAP.md are owned by the orchestrator)

## Files Created/Modified
- `engine/checks/event_log.py` - STATE-07 check: `event_rows()`, `is_order_preserving_superset()`, `show()`, `main(base, head)`
- `engine/tests/test_event_log.py` - 9 tests covering all six VALIDATION.md STATE-07 cases plus three guards (new-file exemption, header/separator parsing, watchlist out-of-scope proof)
- `engine/checks/security_identity.py` - STATE-08+10 check: `check_tree()`, `check_first_appearance()`, `main()`
- `engine/tests/test_security_identity.py` - 10 tests covering all seven VALIDATION.md STATE-10 rows plus the STATE-08 carry-over and the honest-limits regression test

## Decisions Made
- Followed the plan's verbatim RESEARCH §F.2 and §L.2.3 module code exactly, with two minor
  ruff-driven reformattings (line-length wraps, one f-string-adjacent docstring rewrite) — no
  behavioral change, both flagged below as Rule 1 auto-fixes since `uv run ruff check engine/`
  is a plan-level verification gate.
- `engine/checks/security_id_stable.py` was deliberately not created, per the plan's explicit
  supersession instruction (D-31).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Lint] Wrapped a >100-char line in event_log.py's failure-message f-string**
- **Found during:** Task 1 verification (`uv run ruff check`)
- **Issue:** The verbatim RESEARCH §F.2 f-string exceeded the repo's `line-length = 100` ruff
  config by one character
- **Fix:** Wrapped the `failures.append(...)` call across three lines; no change to the string
  content or logic
- **Files modified:** engine/checks/event_log.py
- **Verification:** `uv run ruff check engine/checks/event_log.py` passes; all 9 tests still pass
- **Committed in:** `ba853ce` (Task 1 commit)

**2. [Rule 1 - Lint] Reformatted two docstrings and one f-string helper in test_security_identity.py**
- **Found during:** Task 2 verification (`uv run ruff check`)
- **Issue:** `test_heavy_rewrite_still_checked`'s docstring exceeded 100 chars, and
  `test_copy_then_delete_is_indistinguishable_from_git_mv`'s docstring used `.format()` (ruff
  UP032: prefer f-string) while also exceeding 100 chars
- **Fix:** Split both into multi-paragraph docstrings under the line-length limit; the second no
  longer calls `.format()` and instead names the module-level `MEASURED_IDENTICAL_TREE_SHA`
  constant directly, which also keeps the required literal SHA string present exactly once in
  the file (the acceptance-criteria grep target)
- **Files modified:** engine/tests/test_security_identity.py
- **Verification:** `uv run ruff check` and `uv run mypy` both pass; all 10 tests still pass;
  `grep -qF '394760700ff94a9ebd7ff09bc99b3ff3ec2e20c8'` still exits 0
- **Committed in:** `74673e3` (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (2 lint, both Rule 1, zero behavioral change)
**Impact on plan:** Cosmetic only — the check logic and test assertions are byte-identical to
RESEARCH's verbatim code in every branch that matters; only line-wrapping changed.

## Issues Encountered
None.

### Inverted-assertion verification (plan acceptance criteria, both tasks)

Per each task's acceptance criteria ("observed failing when its assertion is inverted"), both
check modules were temporarily neutered and the affected tests re-run before being restored:

- **event_log.py**: `is_order_preserving_superset` replaced with a stub always returning `True`.
  Result: `test_rejects_row_deletion`, `test_rejects_row_mutation`, `test_rejects_reorder` all
  failed (asserted `1`, got `0`) — exactly the three negative cases, confirming the predicate is
  load-bearing.
- **security_identity.py**: `check_tree` and `check_first_appearance` both replaced with stubs
  always returning `[]`. Result: `test_promotion_regenerating_security_id_fails`,
  `test_copy_without_delete_fails`, `test_promotion_split_across_two_commits_with_fresh_id_fails`,
  `test_duplicate_security_id_across_tickers_fails`, `test_rejects_regenerated_id_within_positions`
  all failed — the five negative cases, confirming both layers are load-bearing.

Both modules were restored from backup immediately after and the full suite re-verified green.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Both modules expose the exact `main()` signatures plan 01-09 expects
  (`event_log.main(base, head)` needs an `if:` guard on the diff-range in CI;
  `security_identity.main()` needs none, only `fetch-depth: 0`).
- `engine/checks/security_id_stable.py` is confirmed absent — plan 01-09's CI wiring can safely
  reference only `security_identity.py`.
- No blockers for plan 01-09 (CI wiring) or plan 01-10 (real position/watchlist files, which will
  exercise `security_identity.py`'s non-empty-tree path for the first time).

---
*Phase: 01-governance-policy-thesis-foundation*
*Completed: 2026-08-08*

## Self-Check: PASSED

All four created files confirmed present on disk (`engine/checks/event_log.py`,
`engine/checks/security_identity.py`, `engine/tests/test_event_log.py`,
`engine/tests/test_security_identity.py`). Both task commit hashes (`ba853ce`, `74673e3`)
confirmed present in `git log`. Full engine test suite (120 tests) passes; `uv run mypy engine/`
and `uv run ruff check engine/` both pass.
