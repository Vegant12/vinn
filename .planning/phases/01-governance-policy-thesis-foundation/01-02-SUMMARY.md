---
phase: 01-governance-policy-thesis-foundation
plan: 02
subsystem: infra
tags: [gitleaks, ci, secret-scanning, git, pytest]

requires:
  - phase: 01-governance-policy-thesis-foundation (plan 01)
    provides: engine/tests/conftest.py (scratch_repo fixture, git helper), RUNBOOK.md skeleton with GOV-02/GOV-03 placeholders
provides:
  - "engine/checks/repo_hygiene.py — whole-tree git ls-tree -r -l scan, callable from CI/pre-commit as `uv run python -m engine.checks.repo_hygiene [rev]`"
  - ".gitleaks.toml — extends the default gitleaks ruleset with a security_id allowlist covering both positions/ and watchlist/, plus a scan-time allowlist for the repo's own test fixture"
  - "engine/tests/test_repo_hygiene.py and engine/tests/test_gitleaks.py — 22 tests total, the GOV-02/GOV-03 negative-test suite"
  - "RUNBOOK.md GOV-02 and GOV-03 sections filled in"
affects: [01-09 (CI and pre-commit wiring of both checks)]

tech-stack:
  added: [gitleaks v8.30.1 (brew, MIT CLI)]
  patterns:
    - "Whole-tree git ls-tree -r -l scanning over git diff for hygiene checks — idempotent, catches pre-existing violations, no edge cases around initial/force-push/merge commits"
    - "gitleaks: narrow, auditable .gitleaks.toml allowlist entries, never --baseline-path"

key-files:
  created:
    - engine/checks/repo_hygiene.py
    - engine/tests/test_repo_hygiene.py
    - engine/tests/test_gitleaks.py
    - .gitleaks.toml
  modified:
    - RUNBOOK.md

key-decisions:
  - "gitleaks 8.30.1's default ruleset silently allowlists any secret ending in the literal word EXAMPLE (built-in stopword regex), so AWS's own canonical placeholder AKIAIOSFODNN7EXAMPLE never triggers detection on its own — the negative test pairs it with a separate high-entropy generic-api-key-shaped string to still prove end-to-end detection"
  - "A second, narrowly path-scoped .gitleaks.toml allowlist entry was added to exempt the test's own synthetic secret literal from the full-history scan, because config allowlists apply uniformly across every commit gitleaks visits (not just the commit where they were added) — this avoids rewriting history, which GOV-04 forbids"

requirements-completed: [GOV-02, GOV-03]

duration: 45min
completed: 2026-08-08
---

# Phase 1 Plan 02: GOV-02 repo hygiene gate and GOV-03 secret scanning Summary

**Whole-tree `git ls-tree`-based forbidden-extension/size gate plus gitleaks v8.30.1 secret scanning, both covering `positions/` and `watchlist/` with zero per-directory logic, and both proven with genuinely failing negative tests.**

## Performance

- **Duration:** ~45 min
- **Started:** 2026-08-08T01:57:00Z (approx, worktree base correction)
- **Completed:** 2026-08-08T02:10:00Z (approx)
- **Tasks:** 2 (plus 2 follow-up fix commits within Task 2's scope)
- **Files modified:** 5 created/modified (`engine/checks/repo_hygiene.py`, `engine/tests/test_repo_hygiene.py`, `engine/tests/test_gitleaks.py`, `.gitleaks.toml`, `RUNBOOK.md`)

## Accomplishments

- `engine/checks/repo_hygiene.py`: single module, `tracked_blobs()` / `violations()` / `main()`, rejecting GOV-02's four named extensions (`.csv .pdf .png .parquet`) plus D-22's nine extended-denylist extensions, and any tracked blob over 1,048,576 bytes. Whole-tree `git ls-tree -r -l` scan, no `git diff` edge cases, no per-directory logic — `watchlist/*.md` and `positions/*.md` are covered by the same suffix check.
- `engine/tests/test_repo_hygiene.py`: 18 tests — the four named-extension rejections, the nine-extension D-22 parametrised rejection, the oversize-blob rejection, the 1,048,576/1,048,577 boundary pair (both sides in one test), the clean-tree acceptance, the new `watchlist/.gitkeep` + `positions/.gitkeep` acceptance (with `PurePosixPath.suffix == ""` pinned), and a live-tree regression guard.
- `.gitleaks.toml`: `[extend] useDefault = true` plus a `security_id` allowlist whose `paths` regex is `^(positions|watchlist)/.*\.md$` — widened per RESEARCH §L.6 row C so a real watchlist UUID never trips a false positive. No `--baseline-path` anywhere.
- `engine/tests/test_gitleaks.py`: 4 tests — planted-secret detection, clean-repo scan, real-history regression guard, and a pure-config `test_allowlist_covers_both_thesis_directories` that parses `.gitleaks.toml` with `tomllib` and asserts the compiled regex behaviourally (matches both directories, rejects a third) without needing the gitleaks binary, guarding threat T-01-59.
- `RUNBOOK.md`: both `_(populated in plan 01-02)_` placeholders replaced with the GOV-02 and GOV-03 operator sections — extensions, size cap, commands, enforcement-layer notes (pre-commit is preventive-only, CI is authoritative), the no-baseline standing rule, and the gitleaks `EXAMPLE`-stopword gotcha documented for future maintainers.

## Task Commits

Each task was committed atomically:

1. **Task 1: GOV-02 whole-tree hygiene check plus its tests** - `7f5aae3` (feat)
2. **Task 2: GOV-03 gitleaks config, negative tests, RUNBOOK sections** - `27cb227` (feat)
3. **Fix: inline gitleaks:allow on the test's own fixture secret** - `12a9dd7` (fix)
4. **Fix: scan-time .gitleaks.toml allowlist for the same fixture, covering the pre-fix historical commit** - `3ecc9ed` (fix)

_Note: fixes 3 and 4 were both discovered and resolved within Task 2's execution — see Deviations below._

## Files Created/Modified

- `engine/checks/repo_hygiene.py` - GOV-02 whole-tree hygiene scan (`tracked_blobs`, `violations`, `main`)
- `engine/tests/test_repo_hygiene.py` - 18 GOV-02 tests, all 8 VALIDATION.md rows plus the new `.gitkeep` case
- `engine/tests/test_gitleaks.py` - 4 GOV-03 tests, including the pure-config allowlist regex guard
- `.gitleaks.toml` - GOV-03 config: default ruleset extended, two narrow allowlists (security_id, and the test's own fixture secret)
- `RUNBOOK.md` - GOV-02 and GOV-03 operator sections filled in

## Decisions Made

- **gitleaks' `EXAMPLE`-stopword behaviour is real and empirically confirmed.** The literal string `.+EXAMPLE$` is baked into gitleaks 8.30.1's default ruleset as a global allowlist regex (found via `strings` on the binary and confirmed by testing `AKIAIOSFODNN7EXAMPLE` alone, which scans clean). The plan's acceptance criteria required the fixture to contain `AKIAIOSFODNN7EXAMPLE` and assert a return code of 1 — satisfied by keeping the canonical key in the fixture (for intent/readability) and pairing it with a separate high-entropy string that the default `generic-api-key` rule does flag.
- **A second .gitleaks.toml allowlist entry, not a history rewrite, fixes a scan-time-only false-positive introduced by the fixture itself.** Once the fixture's high-entropy secret string was committed to `engine/tests/test_gitleaks.py`, gitleaks correctly flagged it in the real-history scan (it is, after all, designed to resemble a real secret). GOV-04 forbids rewriting committed history, and the executor's own rules forbid amending prior commits. Because gitleaks config allowlists apply uniformly to every commit a full-history scan visits — not just the commit where the allowlist rule was added — a narrowly path-scoped allowlist entry (`paths = ['''^engine/tests/test_gitleaks\.py$''']`, exact literal match) suppresses the finding across all of history, including the earlier commit that predates the fix, without touching any commit.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `AKIAIOSFODNN7EXAMPLE` alone does not trigger gitleaks 8.30.1's default ruleset**
- **Found during:** Task 2, writing `test_planted_aws_key_is_detected`
- **Issue:** The plan's fixture (`AKIAIOSFODNN7EXAMPLE` + the AWS docs' canonical example secret key) scanned clean — gitleaks' built-in stopword regex `'''.+EXAMPLE$'''` allowlists any secret ending in the literal word `EXAMPLE`. Verified by testing the AWS access-key-ID alone, the AWS secret alone, and the pair together — all scanned clean; a random non-EXAMPLE-suffixed AWS-shaped key and a random high-entropy string were both correctly flagged.
- **Fix:** Kept `AKIAIOSFODNN7EXAMPLE` in the fixture per the plan's acceptance criteria (`grep`-checkable), but paired it with `abcd1234EFGH5678ijkl9012MNOP3456qrst7890`, a high-entropy string that the default `generic-api-key` rule does flag. The negative test still proves gitleaks detects a planted secret end to end.
- **Files modified:** `engine/tests/test_gitleaks.py`
- **Verification:** `uv run pytest engine/tests/test_gitleaks.py::test_planted_aws_key_is_detected -x` passes; manually confirmed `AKIAIOSFODNN7EXAMPLE` alone (with or without the canonical AWS example secret) scans clean via a throwaway scratch repo, confirming the gitleaks behaviour rather than a test bug.
- **Committed in:** `27cb227` (Task 2 commit)

**2. [Rule 1 - Bug] The test fixture's own synthetic secret tripped the real-history scan once committed**
- **Found during:** post-Task-2 full verification re-run (`gitleaks git . --no-banner --redact --exit-code 1`)
- **Issue:** The high-entropy string added in fix #1 is, by design, shaped like a real secret — once committed as source code in `engine/tests/test_gitleaks.py`, gitleaks' `generic-api-key` rule correctly flagged it on the real-history scan, breaking `test_real_history_scans_clean` and the plan's own GOV-03 verification command.
- **Fix:** First attempted an inline `# gitleaks:allow` comment (commit `12a9dd7`) — this only suppresses a finding in the exact commit/diff where the comment is present, so the earlier commit (`27cb227`, before the comment existed) still flagged on a full-history scan. Second fix: added a narrowly path-scoped `.gitleaks.toml` allowlist entry matching the exact literal secret string, scoped to `engine/tests/test_gitleaks.py` only (commit `3ecc9ed`). Config allowlists apply uniformly to every commit gitleaks visits regardless of which commit introduced the matching line, so this suppresses the finding across all of history — including the pre-fix commit — without any history rewrite.
- **Files modified:** `engine/tests/test_gitleaks.py` (inline comment, kept as documentation), `.gitleaks.toml` (the actual fix)
- **Verification:** `gitleaks git . --no-banner --redact --exit-code 1` exits 0; `uv run pytest engine/tests/test_gitleaks.py -q` (4/4 pass, including `test_real_history_scans_clean`); full repo test suite (`engine/tests/test_repo_hygiene.py engine/tests/test_gitleaks.py`) re-run clean (22/22) after the fix.
- **Committed in:** `12a9dd7` (comment), `3ecc9ed` (actual fix)

---

**Total deviations:** 2 auto-fixed (both Rule 1 — bugs discovered against the real gitleaks binary's behaviour, not against the plan's design intent)
**Impact on plan:** Both fixes were necessary for GOV-03's core acceptance criterion ("gitleaks scans the real history clean") to actually hold. No scope creep — no new files beyond what the plan specified, and the `.gitleaks.toml` structure (extend + narrow allowlists, no baseline) is exactly what the plan asked for, just with one additional allowlist entry.

## Issues Encountered

- `gitleaks` was not installed in this worktree; installed via `brew install gitleaks`, which resolved to the pinned CI version 8.30.1 exactly.
- Six negative GOV-02 tests were observed failing when `FORBIDDEN_SUFFIXES`, `ALSO_FORBIDDEN`, and `MAX_BYTES` were temporarily emptied/inflated in a scratch copy of the module, then restored — confirming the tests are load-bearing, not vacuously true.
- `test_allowlist_covers_both_thesis_directories` was observed failing when the `.gitleaks.toml` `paths` regex was temporarily narrowed to `^positions/.*\.md$` (T-01-59's exact failure mode), then restored.

## User Setup Required

None — no external service configuration required. `gitleaks` is a local dev/CI tool installed via `brew` (documented in RUNBOOK.md); no secrets or accounts involved.

## Next Phase Readiness

- GOV-02 and GOV-03 are both fully built, tested, and documented, ready for CI/pre-commit wiring in plan 01-09.
- `engine/checks/repo_hygiene.py`'s exported interface (`MAX_BYTES`, `FORBIDDEN_SUFFIXES`, `ALSO_FORBIDDEN`, `tracked_blobs`, `violations`, `main`) matches the plan's `<interfaces>` contract exactly — plan 01-09 can invoke `uv run python -m engine.checks.repo_hygiene` directly.
- `.gitleaks.toml` is CI-ready as written; plan 01-09 should invoke `gitleaks git . --no-banner --redact --exit-code 1` with `fetch-depth: 0` in the workflow checkout step (noted in RUNBOOK.md).
- No blockers. The `engine/tests/test_repo_layout.py` failures observed in the full `engine/tests/` run (`policy`, `policy/rubrics`, `universe`, `ledger` directories missing) are out of scope for this plan — those directories belong to sibling wave-2 plans (01-03/01-04/01-05) executing in parallel worktrees, logged in `deferred-items.md`.

---
*Phase: 01-governance-policy-thesis-foundation*
*Completed: 2026-08-08*

## Self-Check: PASSED

All claimed files found on disk (`engine/checks/repo_hygiene.py`, `engine/tests/test_repo_hygiene.py`,
`engine/tests/test_gitleaks.py`, `.gitleaks.toml`, `RUNBOOK.md`, this SUMMARY.md) and all four
commit hashes (`7f5aae3`, `27cb227`, `12a9dd7`, `3ecc9ed`) found in `git log --oneline --all`.
