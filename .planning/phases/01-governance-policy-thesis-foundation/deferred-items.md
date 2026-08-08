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

## From 01-09 execution

- `.gitleaks.toml`'s second `[[allowlists]]` entry (the `test_planted_aws_key_is_detected`
  fixture exemption, T-01-11) sets `regexTarget = "match"` and `paths =
  ['''^engine/tests/test_gitleaks\.py$''']` but does **not** set `matchCondition = "AND"`.
  gitleaks 8.30.1's default allowlist match condition is OR, so a `regexes` match alone is
  sufficient to suppress a finding — the `paths` restriction is not actually enforced. Confirmed
  empirically (2026-08-08): committing the fixture's exact literal string
  `abcd1234EFGH5678ijkl9012MNOP3456qrst7890` inside a file *outside*
  `engine/tests/test_gitleaks.py` (a `smoke_secret.txt` at repo root, during 01-09 Task 4's live
  smoke test) was silently allowlisted by CI's `secrets` job, when it should have been flagged.
  This does not create a practical exploit path — the allowlisted value is one specific
  40-character synthetic string, not a pattern — but it is a real gap between the config's stated
  intent (comment: "a scan-time exemption of a known, **path-scoped**, synthetic value") and its
  actual behavior (repo-wide exemption of that literal value). Out of scope for 01-09's
  `files_modified` (`.gitleaks.toml` belongs to plan 01-02). Fix: add `matchCondition = "AND"` to
  the second `[[allowlists]]` entry in `.gitleaks.toml`. See SUMMARY.md Threat Flags.
