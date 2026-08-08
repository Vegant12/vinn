---
phase: 01-governance-policy-thesis-foundation
plan: 01
subsystem: infra
tags: [github, uv, pytest, ruff, mypy, github-actions, gitattributes, gov-01]

# Dependency graph
requires: []
provides:
  - "Private GitHub remote Vegant12/idx-research with verified private:true visibility"
  - "LF line-ending normalisation (.gitattributes) committed before any thesis-bearing file"
  - "uv-managed Python 3.13 project (pyproject.toml, uv.lock) with pydantic/python-frontmatter/ruamel.yaml runtime deps and pytest/ruff/mypy dev group"
  - "Blueprint §4 repository tree, including watchlist/ (STATE-09) and excluding the superseded universe/watchlist.yml"
  - "engine/tests/conftest.py git/scratch_repo/scratch_remote fixtures every later git-integration test depends on"
  - "GOV-01 repo-visibility GitHub Actions workflow (on: public/push/workflow_dispatch/schedule), verified green on first run"
  - "RUNBOOK.md with the GOV-01 detection-not-prevention statement and the STATE-10 promotion recipe"
affects: [01-02, 01-03, 01-04, 01-05, 01-06, 01-07, 01-08, 01-09, 01-10, 01-11]

# Tech tracking
tech-stack:
  added: [uv, python 3.13, pydantic 2.13.4, python-frontmatter 1.3.0, ruamel.yaml 0.19.1, pytest 9.1.1, ruff 0.16.2, mypy 2.3.0, gh CLI]
  patterns:
    - "git blob SHA (git rev-parse HEAD:<path>) as thesis_hash; requires LF normalisation locked in before any hashed content is committed"
    - "scratch_repo/scratch_remote pytest fixtures for git-integration tests, defined once in conftest.py"
    - "GitHub Actions on: public trigger as the detection mechanism for repo-visibility, not a prevention mechanism"

key-files:
  created:
    - .gitattributes
    - .gitignore (extended)
    - .python-version
    - pyproject.toml
    - uv.lock
    - engine/tests/conftest.py
    - engine/tests/test_repo_layout.py
    - engine/tests/test_visibility_assert.py
    - .github/workflows/repo-visibility.yml
    - RUNBOOK.md
    - watchlist/.gitkeep (plus .gitkeep placeholders across the §4 tree)
  modified:
    - .planning/REQUIREMENTS.md (GOV-01, STATE-01, STATE-09 marked complete)

key-decisions:
  - "Created the GitHub repo without --source=. (gh CLI's --source flag fails to detect a linked git worktree's .git-file pointer, erroring 'current directory is not a git repository'); created it standalone via `gh repo create Vegant12/idx-research --private`, then `git remote add origin` manually."
  - "Ran `gh auth setup-git` to install gh as the git credential helper for github.com — the pre-existing osxkeychain-cached credential resolved to the wrong account (vegant-enzy) and the initial push got a 'Repository not found' 404 against the private repo."
  - "Pushed with `git push origin HEAD:main` instead of the plan's literal `git push -u origin main`, because the worktree's local branch is named `worktree-agent-ae05af4caa2fd8c1f`, not `main` — `git push origin main` would have pushed a stale/nonexistent local main ref instead of this plan's actual commits."
  - "Moved the `# fires within seconds of private -> public` comment off the `public:` trigger line in repo-visibility.yml onto its own line above it: the plan's verbatim YAML (comment trailing `public:` on the same line) is unsatisfiable against the plan's own verification regex `^\\s*public:\\s*$`, which requires `public:` alone on a line. Semantics are unchanged; both the workflow behaviour and the plan's machine-checked acceptance criterion now pass."

patterns-established:
  - "Pattern: hard ordering constraint enforced by task order — .gitattributes committed in the same first commit as .gitignore, before any position/watchlist content exists, so thesis_hash blob SHAs stay machine-independent for the rest of the phase."
  - "Pattern: RUNBOOK.md as the single operator record of enforced-vs-detected controls, with per-plan H2 sections filled in incrementally; sections not yet owned by this plan are marked `_(populated in plan NN)_`."

requirements-completed: [GOV-01, STATE-01, STATE-09]

# Metrics
duration: 25min
completed: 2026-08-08
---

# Phase 01 Plan 01: Repo Bootstrap, LF Normalisation, Python Project, GOV-01 Summary

**Private GitHub remote (Vegant12/idx-research) created and pushed, LF-normalised via .gitattributes before any thesis content, uv-managed Python 3.13 project scaffolded with the full blueprint §4 tree (including watchlist/, excluding the superseded universe/watchlist.yml), and a GOV-01 repo-visibility GitHub Actions workflow verified green on its first run.**

## Performance

- **Duration:** ~25 min
- **Started:** 2026-08-08T01:43:00Z (approx.)
- **Completed:** 2026-08-08T01:51:12Z
- **Tasks:** 3/3 completed
- **Files modified:** 30 (created) + 1 (REQUIREMENTS.md)

## Accomplishments
- Private GitHub remote `Vegant12/idx-research` exists, verified `private: true` and owned by `Vegant12`, with `main` pushed and `.gitattributes`/`.gitignore` as the first commit in history — before any thesis-bearing content.
- Full uv-managed Python 3.13 project: `pyproject.toml` with pinned runtime deps (`pydantic`, `python-frontmatter`, `ruamel.yaml`) and dev group (`pytest`, `ruff`, `mypy`), `uv.lock` committed, `.python-version` pinning `3.13` (system Python was 3.14, explicitly excluded by CLAUDE.md).
- Complete blueprint §4 repository tree scaffolded, including the new `watchlist/` directory (STATE-09, tracked via `.gitkeep`) and explicitly excluding the superseded `universe/watchlist.yml` (D-24/L.7) — verified via a negative test that was observed failing when the stale file was temporarily reintroduced, then restored to absent.
- `engine/tests/conftest.py` git/`scratch_repo`/`scratch_remote` fixtures in place — the shared contract every later plan's git-integration tests depend on.
- GOV-01 repo-visibility workflow (`on: public/push/workflow_dispatch/schedule`, `permissions: contents: read`, no admin PAT) is live on the default branch and its first run completed with `conclusion: success`.
- `RUNBOOK.md` created with the GOV-01 detection-not-prevention statement, the manual revert command, the `positions/` vs `watchlist/` lifecycle, and the STATE-10 promotion recipe with an honest statement of what CI can and cannot enforce (D-31).
- `uv run pytest -q` passes: 31 tests across `test_repo_layout.py` (26) and `test_visibility_assert.py` (5).

## Task Commits

Each task was committed atomically:

1. **Task 1: Create the private remote and land LF normalisation** - `6f509a7` (chore)
2. **Task 2: Scaffold the blueprint §4 tree and the uv Python project** - `bd5fced` (chore)
3. **Task 3: GOV-01 repository-visibility workflow, static test, and RUNBOOK** - `6a7f676` (feat)

**Plan metadata:** committed alongside this summary (docs: complete plan)

## Files Created/Modified
- `.gitattributes` - LF normalisation (`* text=auto eol=lf` plus 8 per-extension rules) so `thesis_hash` blob SHAs stay reproducible across machines
- `.gitignore` - extended from the pre-existing `.DS_Store`-only file to cover Python artifacts, secrets, local machine state, and scratch files
- `.python-version` / `pyproject.toml` / `uv.lock` - CPython 3.13 pin and the uv-managed project (pydantic, python-frontmatter, ruamel.yaml runtime; pytest/ruff/mypy dev group)
- `engine/tests/conftest.py` - `git()`, `scratch_repo`, `scratch_remote` fixtures exported for every later git-integration test
- `engine/tests/test_repo_layout.py` - STATE-01/STATE-09: 24 parametrised directory-existence checks, a `watchlist/` git-tracking check, and a negative guard against `universe/watchlist.yml`
- `engine/tests/test_visibility_assert.py` - static YAML-structure test for the GOV-01 workflow (triggers, permissions, exit-1 guards, no stray secrets)
- `.github/workflows/repo-visibility.yml` - GOV-01 detection workflow, verified green on first run
- `RUNBOOK.md` - operator record of enforced-vs-detected governance controls
- Blueprint §4 directory tree with `.gitkeep` placeholders: `.claude/agents/`, `positions/`, `watchlist/`, `analysis/`, `reports/{daily,weekly,earnings,calibration}/`, `engine/tests/fixtures/`, `engine/{ingest,indicators,triggers,risk}/`, `mcp/{idx_data,idx_journal}/`, `infra/`, `scripts/hooks/`
- `engine/{__init__,schema/__init__,journal/__init__,checks/__init__,tests/__init__}.py` - Python package markers (deliberately NOT added to `engine/ingest`, `indicators`, `triggers`, `risk` — those stay non-packages per RESEARCH §J.2, to avoid Phases 3–5 inheriting an undesigned structure)
- `.planning/REQUIREMENTS.md` - GOV-01, STATE-01, STATE-09 marked complete

## Decisions Made
- **gh CLI `--source=.` does not work inside a linked git worktree** (errors "current directory is not a git repository" against the worktree's `.git`-file pointer). Worked around by creating the remote repo standalone (`gh repo create Vegant12/idx-research --private`, no `--source`) and adding the remote manually with `git remote add origin`.
- **osxkeychain-cached git credentials resolved to the wrong GitHub account** (`vegant-enzy`, not `Vegant12`), causing a 404 "Repository not found" on the first push attempt even though the repo existed and was correctly owned by `Vegant12`. Fixed by running `gh auth setup-git`, which installs `gh` itself as the per-host credential helper and correctly uses the currently-active (`Vegant12`, switched via `gh auth switch --user Vegant12`) account's token.
- **Pushed with `git push origin HEAD:main`, not the plan's literal `git push -u origin main`.** In this worktree the local branch is `worktree-agent-ae05af4caa2fd8c1f`; `git push origin main` would push whatever local `refs/heads/main` happens to point at (stale, pre-dating this plan's commits) rather than this plan's actual work. `HEAD:main` pushes the current commit to the remote's `main` branch, which is what the plan's intent (and every downstream acceptance criterion referencing `origin/main`) requires.
- **Fixed a self-contradiction in the plan's own Task 3 acceptance criteria.** The plan instructs writing the `on:` block with `public:` followed by an inline trailing comment on the same line (verbatim from RESEARCH §A.2), but the plan's own verify step greps for `^\s*public:\s*$` — a line containing *only* `public:`, which the verbatim inline-comment form does not satisfy. Moved the comment to its own line immediately above `public:`; workflow behaviour is identical, and the acceptance grep now passes.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] `gh repo create --source=.` fails inside a git worktree**
- **Found during:** Task 1
- **Issue:** `gh repo create Vegant12/idx-research --private --source=. --remote=origin` errored with "current directory is not a git repository. Run `git init` to initialize it" — gh's repository detection does not follow the linked-worktree `.git` file (`gitdir: .../worktrees/<name>`) the way `git` itself does.
- **Fix:** Created the remote repository standalone: `gh repo create Vegant12/idx-research --private --description "..."` (no `--source`/`--remote`), then `git remote add origin https://github.com/Vegant12/idx-research.git` by hand.
- **Files modified:** none (git config only)
- **Verification:** `gh api repos/Vegant12/idx-research --jq .private` → `true`; `gh api repos/Vegant12/idx-research --jq .owner.login` → `Vegant12`; `git remote get-url origin` → the correct URL
- **Committed in:** N/A (repo creation and remote config, not a file commit)

**2. [Rule 3 - Blocking] Cached git credentials targeted the wrong GitHub account**
- **Found during:** Task 1
- **Issue:** `git push -u origin HEAD:main` failed with "remote: Repository not found" even though the private repo existed and was correctly owned by `Vegant12` — the osxkeychain credential helper had a cached token for a different account.
- **Fix:** Ran `gh auth setup-git` to register `gh` itself as the per-host (`github.com`) credential helper, which resolves credentials from the currently-active `gh auth` account (`Vegant12`, after `gh auth switch --user Vegant12`) rather than a stale keychain entry.
- **Files modified:** none (git/gh config only)
- **Verification:** subsequent `git push origin HEAD:main` succeeded
- **Committed in:** N/A

**3. [Rule 1 - Bug] Task 1's literal push command targets the wrong ref for a worktree branch**
- **Found during:** Task 1
- **Issue:** The plan's literal instruction `git push -u origin main` assumes the current local branch is named `main`. In this worktree-parallel execution context the local branch is `worktree-agent-ae05af4caa2fd8c1f`; pushing "main" verbatim would push the stale `refs/heads/main` (which does not include this plan's commits) rather than the current work.
- **Fix:** Used `git push -u origin HEAD:main` (first push) and `git push origin HEAD:main` (subsequent pushes) to push the current worktree HEAD to the remote's `main` branch.
- **Files modified:** none
- **Verification:** `git rev-parse --verify origin/main` resolves to this plan's final commit (`6a7f676`); `git log --oneline origin/main -3` shows all three task commits
- **Committed in:** N/A

**4. [Rule 1 - Bug] Plan's Task 3 verbatim workflow YAML fails the plan's own verification regex**
- **Found during:** Task 3
- **Issue:** RESEARCH §A.2's exact YAML (which the plan instructs writing verbatim) places `# fires within seconds of private -> public` as a trailing comment on the same line as `public:`. The plan's `<verify>` block and acceptance criteria grep for `^\s*public:\s*$` (a line consisting only of `public:`), which the trailing-comment form never matches.
- **Fix:** Moved the comment to its own line directly above `public:` in `.github/workflows/repo-visibility.yml`. YAML/workflow semantics are unchanged (comments have no effect on parsing); the `public:` key now sits alone on its line.
- **Files modified:** `.github/workflows/repo-visibility.yml`
- **Verification:** `grep -qE '^\s*public:\s*$' .github/workflows/repo-visibility.yml` exits 0; `uv run pytest engine/tests/test_visibility_assert.py -q` still passes (5/5); the workflow's first live run on GitHub Actions succeeded (`conclusion: success`)
- **Committed in:** `6a7f676` (Task 3 commit)

---

**Total deviations:** 4 auto-fixed (3 Rule 3 - blocking environment/tooling issues specific to worktree-parallel execution, 1 Rule 1 - bug in the plan's own verify step)
**Impact on plan:** All four were necessary to satisfy the plan's own stated acceptance criteria; none change the delivered architecture, schema, or governance behaviour. No scope creep.

## Issues Encountered
None beyond the four auto-fixed deviations above.

## User Setup Required

None - no external service configuration required beyond what this plan itself performed (GitHub repo creation, verified private). One manual, non-automatable item is recorded in `RUNBOOK.md` under "Account security": confirm 2FA is enabled on the `Vegant12` GitHub account at https://github.com/settings/security — this cannot be verified programmatically because the local OAuth tokens lack the `user` scope.

## Next Phase Readiness

- The remote exists, is private, and has LF normalisation locked in before any thesis file — plans 01-04/01-05/01-08/01-10 (position/watchlist files, ledger rows) can proceed without risk of `thesis_hash` blob-SHA drift.
- `uv run pytest -q` works from a clean checkout on CPython 3.13; `engine/tests/conftest.py`'s `git`/`scratch_repo`/`scratch_remote` fixtures are available to every later plan's git-integration tests by name, per the plan's declared interface contract.
- `pyproject.toml`'s exact dependency set (`pydantic>=2.13.4,<3`, `python-frontmatter>=1.3.0,<2`, `ruamel.yaml>=0.19.1,<0.20`) is committed and importable — plan 01-02 (GOV-02/GOV-03) and plan 01-03 (policy docs / Pydantic schemas) can build on it directly.
- `watchlist/` exists and is git-tracked with zero entries, matching D-28; `universe/watchlist.yml` is proven absent and guarded by a negative test.
- No blockers. `RUNBOOK.md`'s GOV-02/GOV-03/GOV-04/"Local setup" sections are intentionally stubbed `_(populated in plan NN)_` for the plans that own them.

---
*Phase: 01-governance-policy-thesis-foundation*
*Completed: 2026-08-08*

## Self-Check: PASSED

All created files verified present on disk (`.gitattributes`, `.gitignore`, `.python-version`,
`pyproject.toml`, `uv.lock`, `engine/tests/conftest.py`, `engine/tests/test_repo_layout.py`,
`engine/tests/test_visibility_assert.py`, `.github/workflows/repo-visibility.yml`, `RUNBOOK.md`,
`watchlist/.gitkeep`). All three task commit hashes (`6f509a7`, `bd5fced`, `6a7f676`) verified
present in `git log --oneline --all`.
