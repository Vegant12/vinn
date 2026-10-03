---
phase: 18-reflection-lessons-agent
plan: 08
subsystem: reflection
tags: [reflection, lessons, operator-run, REFL-01, REFL-02, REFL-07]
requires: [18-07]
provides:
  - First real reflection run committed through write_lessons (fae6176)
affects: [policy/lessons.md]
key-files:
  modified: [policy/lessons.md]
decisions:
  - "Honest-count result accepted: one unpromoted observation (floor 3 unmet), banner 0, injection empty"
metrics:
  tasks: 2
  completed: 2026-10-03
---

# Phase 18 Plan 08: First Real Reflection Run Summary

The operator ran the first real reflection against the live repo. It produced one unpromoted `pending_decision_unresolved` lesson, banner 0 graded predictions, empty injection, and a no-op rerun.

## Task 1: suite and dry run (no commit)

- Dry run (`scripts/run_reflection.py --dry-run`): floor 3, one draft `L-pending_decision_unresolved-1`, status unpromoted, instance_count 2 (BBCA 7e960fe, BBRI 107c034). No other kinds appeared. HEAD unchanged and `policy/lessons.md` clean afterwards.
- Full suite: only 3 known failures (`test_phase9_coverage.py` x2, `test_spike_idx_access.py::test_main_resume_skips_already_ok_dates`), all unrelated to phase 18. Phase 18 tests pass.
- ruff: 6 pre-existing findings. mypy: 380 pre-existing errors.

### Pre-existence check (git worktree of pre-phase-18 commit 5e2803b)

- The 3 mypy errors in `engine/tests/test_agent_definitions.py` (now lines ~125-126 region) **pre-date phase 18**. At 5e2803b the same 3 `"object" has no attribute replace/strip` errors exist at lines 59, 119, 120. Phase 18 only shifted line numbers.
- The syrupy "1 snapshot failed" line **pre-dates phase 18**. It reproduces at 5e2803b (1 failed, 10 passed, 4 unused). It is not caused by this phase. Not investigated further.
- `test_phase9_coverage.py::test_every_pipe_requirement_is_claimed_by_a_plan` also fails at 5e2803b, so it is pre-existing too.

## Task 2: operator checkpoint (APPROVED)

Evidence reported by the operator:

- `uv run python scripts/run_reflection.py` printed `floor=3 drafts: active=0 unpromoted=1 retained=0 prose_needed=True` and `reflect run ok: tokens=54906 cost_usd=0.1230624`.
- Commit fae6176: `policy(REFL-01): lessons.md -- 0 active, 1 unpromoted, 0 superseded [idem:151cb60f-206b-492b-a38a-1d4763e1fe77]`.
- `policy/lessons.md`: banner `<!-- graded-predictions: 0 -->`, one entry `L-pending_decision_unresolved-1`, status unpromoted, hypothesis empty, instance_count 2, two thesis_diff citations (BBCA 7e960fe, BBRI 107c034), evidence-through 2026-09-10.
- `test_lessons_policy.py`: 30 tests pass.
- `get_lessons` payload: lessons `[]`, graded_predictions 0, floor 3, omitted 0, with the banner and the "never evidence" note.
- Rerun: `prose_needed=False`, `no_change: lessons.md already matches`, no model launch.

## Deviations from Plan

None. Plan executed as written. Task 1 acceptance "uv run pytest -q exits 0" was not literally met because of the 3 pre-existing, unrelated failures documented above (deferred, out of scope).

## Known Stubs

None.

## Self-Check: PASSED
