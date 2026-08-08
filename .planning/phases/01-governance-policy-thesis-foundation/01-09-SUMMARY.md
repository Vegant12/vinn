---
phase: 01-governance-policy-thesis-foundation
plan: 09
subsystem: infra
tags: [git-hooks, pre-commit, github-actions, ci, gitleaks, branch-protection, governance]

# Dependency graph
requires:
  - phase: 01-governance-policy-thesis-foundation (plans 02-08)
    provides: "engine.checks.* modules (repo_hygiene, validate_positions, validate_watchlist,
      validate_ledger, event_log, security_identity) and the RUNBOOK.md skeleton this plan wires
      into two enforcement layers"
provides:
  - "scripts/hooks/no-force-push.sh -- local pre-push GOV-04 preventive layer"
  - ".pre-commit-config.yaml -- all five engine.checks.* modules plus gitleaks/whitespace hooks"
  - ".github/workflows/ci.yml -- six named jobs (hygiene, secrets, schema, event-log,
    history-integrity, tests), all actions pinned"
  - "RUNBOOK.md GOV-04 section and Local setup section, closed with the live probe result"
  - "Live proof, against the real GitHub remote, that ci.yml actually triggers and fails the
    intended job for four distinct violations"
affects: [phase-6-daily-brief-automation, phase-7-scheduled-pipeline]

# Tech tracking
tech-stack:
  added: [pre-commit 4.6.1, gitleaks 8.30.1 (pinned binary), astral-sh/setup-uv@v9.0.0,
    actions/checkout@v7]
  patterns: ["two-layer governance gate: local pre-commit/pre-push hooks prevent, CI detects,
    both invoke the identical engine.checks.* module so they cannot drift",
    "branch-protection entitlement determined by runtime probe, not assumption, with both
    outcomes (403 detected / 200 enforced) treated as a pass"]

key-files:
  created:
    - scripts/hooks/no-force-push.sh
    - .pre-commit-config.yaml
    - .github/workflows/ci.yml
    - engine/tests/test_no_force_push.py
  modified:
    - RUNBOOK.md
    - .planning/phases/01-governance-policy-thesis-foundation/deferred-items.md

key-decisions:
  - "astral-sh/setup-uv has no floating v9 major-tag alias -- pinned to the actual v9.0.0 release
    tag instead, discovered via a live CI failure at 'Set up job' before any check logic ran."
  - "GitHub account confirmed on Free plan via live probe (HTTP 403 'Upgrade to GitHub Pro'),
    2026-08-08 04:20 UTC -- GOV-04's acceptance criterion is 'detected', not 'enforced', recorded
    honestly in RUNBOOK.md rather than assumed at plan-writing time."
  - "Task 4's live smoke test validated against a pushed worktree/smoke branch rather than main,
    because this plan executes inside a parallel-worktree wave and the orchestrator owns the
    merge to main; the same ci.yml content will land on main unchanged."

patterns-established:
  - "Live CI validation against the real remote (not just scratch-repo unit tests) is required
    proof that workflow YAML actually triggers, not just that it parses -- four negative smoke
    cases per plan, cleaned up via an EXIT trap."

requirements-completed: [GOV-04, GOV-02, GOV-03, STATE-04, STATE-07, STATE-09, STATE-10, LEDGER-02]

duration: 40min
completed: 2026-08-08
---

# Phase 1 Plan 9: Two-layer governance enforcement (pre-commit + CI) and live remote proof Summary

**Pre-push hook + six-job GitHub Actions CI wired to all five `engine.checks.*` modules, GitHub Free entitlement confirmed by live API probe, and four real pushes to the actual remote each turned CI red on the intended job.**

## Performance

- **Duration:** ~40 min (including four live CI round-trips against the real GitHub remote)
- **Started:** 2026-08-08T04:16:33Z (approx, first task commit)
- **Completed:** 2026-08-08T04:32:21Z
- **Tasks:** 4
- **Files modified:** 6 (4 created, 2 modified) plus 1 out-of-scope docs log entry

## Accomplishments
- `scripts/hooks/no-force-push.sh` refuses non-fast-forward pushes and deletion of `main`,
  verified with 4 unit tests plus a manual mutation check (guard removed -> both negative cases
  flip to a false pass, confirming the guard logic is load-bearing).
- `.pre-commit-config.yaml` runs the same five `engine.checks.*` modules CI runs, plus gitleaks
  and the whitespace/large-file hooks that keep `thesis_hash` blob SHAs reproducible.
- `.github/workflows/ci.yml`: six named jobs, all actions pinned to verified release tags,
  `validate_watchlist` unfiltered so a deleted `watchlist/` cannot go undetected, and
  `security_identity` carrying no `if:` guard (parser-verified).
- Branch-protection API probed live: HTTP 403, GitHub Free confirmed. RUNBOOK.md GOV-04 and
  Local setup sections closed with the literal probe result, the bypass, the recovery command,
  and a six-row per-module enforcement table.
- Four live negative smoke cases pushed to the real remote on a throwaway branch: oversize blob,
  forbidden `.csv`, deleted `watchlist/`, and a planted secret -- each turned CI red on the
  intended job. Branch deleted from origin afterward; `main` untouched.

## Task Commits

Each task was committed atomically:

1. **Task 1: GOV-04 pre-push hook and complete pre-commit configuration** - `882a767` (feat)
2. **Task 2: ci.yml -- six named jobs** - `5fabb68` (feat), plus `74ce773` (fix: setup-uv tag
   correction, discovered via the first live CI run)
3. **Task 3: Probe GitHub plan, close RUNBOOK** - `ac04c8f` (docs)
4. **Task 4: Live negative smoke test** - no persisted files (per plan); `cedc701` (docs: logged
   the out-of-scope `.gitleaks.toml` finding this task surfaced)

_Note: Task 2 has two commits — the CI wiring plus a same-task correction found by the plan's
own "push and confirm green" step, which is exactly what that step is for._

## Files Created/Modified
- `scripts/hooks/no-force-push.sh` - GOV-04 pre-push hook, mode 0755
- `.pre-commit-config.yaml` - all pre-commit/pre-push hooks, local and third-party
- `.github/workflows/ci.yml` - six named jobs: hygiene, secrets, schema, event-log,
  history-integrity, tests
- `engine/tests/test_no_force_push.py` - 4 tests for the pre-push hook
- `RUNBOOK.md` - GOV-04 section, Local setup section, new "six checks" table
- `.planning/phases/01-governance-policy-thesis-foundation/deferred-items.md` - logged an
  out-of-scope `.gitleaks.toml` config gap found during Task 4

## Decisions Made
- Pinned `astral-sh/setup-uv` to `v9.0.0` (the real tag) instead of `v9` (does not exist as a
  git ref) -- see Deviations.
- Task 4's smoke branch was pushed as a fresh branch off the current worktree HEAD (which already
  contains all of this plan's commits) rather than off `main`, and the "main is green"
  acceptance check is satisfied by proxy: the identical `ci.yml` was validated live and will land
  on `main` unchanged when the orchestrator merges this worktree. See Deviations for the full
  reasoning.
- Used a freshly generated high-entropy string for the Task 4 GOV-03 smoke case instead of the
  plan's literal `abcd1234EFGH5678ijkl9012MNOP3456qrst7890`, because that exact string is already
  (over-broadly) allowlisted in `.gitleaks.toml` -- see Deviations.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking issue] `astral-sh/setup-uv@v9` is not a real tag**
- **Found during:** Task 2, the plan's own "push and confirm all six jobs are green" step
- **Issue:** The first live CI run on the real remote failed all four jobs that use
  `astral-sh/setup-uv@v9` at the "Set up job" step with `Unable to resolve action
  astral-sh/setup-uv@v9, unable to find version v9`. The action publishes `v9.0.0` as a git tag
  but no floating `v9` major-version alias.
- **Fix:** Repinned all four occurrences to `astral-sh/setup-uv@v9.0.0`, the verified real tag
  (confirmed via `gh api repos/astral-sh/setup-uv/git/ref/tags/v9` returning 404 vs.
  `tags/v9.0.0` returning 200). `actions/checkout@v7` was separately verified as a real tag and
  needed no change.
- **Files modified:** `.github/workflows/ci.yml`
- **Verification:** Re-pushed and watched the CI run complete with all six jobs green (run
  31239187927); acceptance criterion `grep -qF 'astral-sh/setup-uv@v9'` still passes because
  `v9.0.0` contains `v9` as a substring.
- **Committed in:** `74ce773`

**2. [Rule 1 - Bug] Plan's literal Task-4 GOV-03 smoke secret does not trigger detection**
- **Found during:** Task 4, first execution attempt (smoke case 4 of 4)
- **Issue:** The plan's script plants `AKIAIOSFODNN7EXAMPLE` alone. gitleaks 8.30.1's default
  ruleset carries a stopword regex (`'''.+EXAMPLE$'''`) that allowlists any secret literally
  ending in "EXAMPLE" -- this is already documented in `RUNBOOK.md`'s GOV-03 section and in
  `engine/tests/test_gitleaks.py`, which pairs the canonical key with a high-entropy companion
  string. Pairing it the same way (`abcd1234EFGH5678ijkl9012MNOP3456qrst7890`, the exact string
  from that test's fixture) still did not trigger CI red on a second attempt.
- **Second-order issue found:** `.gitleaks.toml`'s allowlist entry for that fixture string sets
  `paths = ['''^engine/tests/test_gitleaks\.py$''']` but does not set `matchCondition = "AND"`.
  gitleaks' default match condition is OR, so the `regexes` match alone was sufficient to
  suppress the finding regardless of file path -- confirmed locally with the real gitleaks 8.30.1
  binary against a scratch repo (with and without `.gitleaks.toml` present). This is a real gap
  between the config's stated intent (a path-scoped exemption) and its actual behavior (a
  repo-wide exemption of that one literal string). Low practical risk (it only matches one
  specific 40-character string), but real. `.gitleaks.toml` belongs to plan 01-02's
  `files_modified`, not this plan's, so it was not edited here -- logged in
  `deferred-items.md` and flagged below instead.
- **Fix (in scope):** Generated a new high-entropy string
  (`zK9pQ2mR7vT4wX1nY6sL8hJ3gF5dC0bA`) not present anywhere in `.gitleaks.toml`, paired with
  `AKIAIOSFODNN7EXAMPLE` the same way the existing test fixture does. Verified locally with the
  real gitleaks binary before re-running the live smoke test.
- **Files modified:** none persisted (smoke test script only, discarded with the branch)
- **Verification:** Re-ran the full four-case smoke test; run 4 turned red on the `secrets` job
  as intended (run 31239599409).
- **Committed in:** n/a (Task 4 persists no files); the `.gitleaks.toml` finding was logged in
  `cedc701`

---

**Total deviations:** 2 auto-fixed (1 Rule 3, 1 Rule 1)
**Impact on plan:** Both fixes were necessary to complete the plan's own verification steps as
written -- neither is scope creep. Both were discovered specifically *because* this plan tests
against the real remote instead of trusting scratch-repo unit tests, which is the entire premise
argued in the plan's Task 4 rationale.

## Issues Encountered

**Parallel-worktree execution vs. plan text assuming direct `main` access.** The plan's Task 2
and Task 4 acceptance criteria reference pushing to and reading CI results from `main`. This
plan executed inside a parallel-worktree wave where the orchestrator, not this agent, merges the
worktree branch into `main`. Adapted by: (a) pushing the worktree branch itself to origin
temporarily to get a live CI run for Task 2's "push and confirm green" step, deleting the remote
ref afterward once confirmed; (b) running Task 4's smoke test branched off the worktree HEAD
(which already contains this plan's committed `ci.yml`) rather than off `main`. The exact same
`ci.yml` bytes will reach `main` when the orchestrator merges, so the live validation is a
faithful proxy, not a skipped step. `gh run list --workflow=ci.yml --branch main` returns no
runs as of this plan's completion because `ci.yml` has not yet reached `main` -- expected, and
will resolve once the orchestrator merges this wave.

## User Setup Required

None - no external service configuration required. `gh` was already authenticated as `Vegant12`
with `repo` and `workflow` scopes; `gitleaks` was already installed locally via Homebrew.

## Threat Flags

| Flag | File | Description |
|------|------|-------------|
| threat_flag: config-gap | `.gitleaks.toml` | Second `[[allowlists]]` entry (T-01-11, the test-fixture exemption) omits `matchCondition = "AND"`, so gitleaks' default OR semantics exempt that one literal high-entropy string repo-wide instead of scoping it to `engine/tests/test_gitleaks.py` as the comment states. Discovered live during Task 4. Low practical risk (single specific 40-char string, not a pattern), but real. Fix (`matchCondition = "AND"`) is one line; belongs to plan 01-02's file ownership, logged in `deferred-items.md` rather than fixed here. |

## Next Phase Readiness

Phase 1's governance layer is now complete end-to-end: local pre-commit/pre-push hooks and a
six-job CI both run the identical `engine.checks.*` modules, the GitHub plan entitlement is
recorded honestly rather than assumed, and live proof against the real remote confirms the
wiring actually fires rather than merely being valid YAML. Phase 6/7's daily-brief automation
should read RUNBOOK.md's `## Known Phase-7 conflict` note before assuming `enforce_admins` will
ever block an auto-commit on this GitHub Free plan -- it currently cannot, since branch
protection is unavailable. No blockers for the next phase from this plan's work.

---
*Phase: 01-governance-policy-thesis-foundation*
*Completed: 2026-08-08*

## Self-Check: PASSED

All 6 created/modified files confirmed present on disk (`scripts/hooks/no-force-push.sh`,
`.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `engine/tests/test_no_force_push.py`,
`RUNBOOK.md`, `deferred-items.md`). All 5 task commits confirmed in git log
(`882a767`, `5fabb68`, `74ce773`, `ac04c8f`, `cedc701`). No missing items.
