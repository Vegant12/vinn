---
phase: 15-mac-split-brain-fix
plan: 05
subsystem: testing
tags: [git, concurrency, journal, split-brain, multiprocessing]
requires: ["15-01", "15-02", "15-03"]
provides:
  - real-git evidence for ROADMAP Phase 15 criteria 3 and 4
key-files:
  created:
    - engine/tests/_split_brain_workers.py
    - engine/tests/test_split_brain.py
key-decisions:
  - "Two-OS-process harness driving the production _write_graded call shape (read_head, read_file, render_graded_fields, commit), with a spawn Barrier between read and commit"
requirements-completed: [JRNL-09]
duration: ~15min
completed: 2026-09-30
---

# Phase 15 Plan 05: Split-brain race tests Summary

Real-process and real-bare-origin tests proving LocalCloneBackend serializes concurrent ledger writes, never leaves a clone diverged, and that run_date treats a push rejection as an un-landed hard stop.

## Tests (9, all passing, none skipped)
- Same-clone two-process race (3 rounds): one CASConflict, one ok, both land after retry, no merges, exactly one commit per row.
- Mac vs simulated remote writer: loser is behind-or-equal origin/main, clean working tree, then lands on retry.
- Control: the pre-Phase-15 raw commit+push shape diverges (push rejected, both ancestor checks exit 1).
- run_date: pre-receive hook rejection commits nothing that stands (brief and run-log stay on disk); next run lands exactly once with a run-log row pointing at a real commit; fast-forward over a remote writer with no merge commit; diverged clone refuses with "diverged".

## Deviations from Plan
- Tasks 1 and 2 were committed together in one commit (ddf2624) because both live in the same new file, written in one pass.
- Worktree base was `2e03bba` rather than the expected `46bdb59`; hard-reset to `46bdb59` before starting, as instructed.

## Deferred Issues
- `engine/tests/test_phase9_coverage.py` (2 tests) fails in this worktree: it reads `.planning/phases/09-analysis-pipeline/09-VALIDATION.md` and phase 9 plan files that do not exist in the worktree. Unrelated to this plan; not fixed. Everything else in `engine/tests` passes.

## Self-Check: PASSED
Files exist, commit ddf2624 exists, 9/9 split-brain tests pass, ruff clean.
