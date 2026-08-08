# Deferred Items — Phase 1

Out-of-scope discoveries logged during plan execution. Not fixed by the plan that found them.

## From 01-02 execution

- `engine/tests/test_repo_layout.py::test_blueprint_directories_exist[policy]`,
  `[policy/rubrics]`, `[universe]`, `[ledger]` fail in this worktree because `policy/`,
  `universe/`, and `ledger/` do not exist here yet. These directories are created by sibling
  wave-2 plans (01-03/01-04/01-05) running in parallel worktrees, not by 01-02. Out of scope for
  01-02's `files_modified` (`engine/checks/repo_hygiene.py`, `engine/tests/test_repo_hygiene.py`,
  `engine/tests/test_gitleaks.py`, `.gitleaks.toml`, `RUNBOOK.md`). Expected to resolve once the
  wave's parallel worktrees are merged.
