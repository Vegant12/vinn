---
phase: 02-idx-access-host-foundation
plan: 04
subsystem: infra
tags: [pydantic-settings, dotenv, config, secrets, ops]

# Dependency graph
requires:
  - phase: 02-idx-access-host-foundation
    provides: "engine/ingest package (result.py, classify.py) and curl_cffi/tenacity/pydantic-settings locked as deps (plan 02-01)"
provides:
  - "engine/config.py: typed, frozen Settings(BaseSettings) with env_prefix IDX_, extra=forbid, fail-fast .env loading, D-06 file-mode gate, lru_cache'd get_settings()"
  - "engine/config.py:load_settings(env_file: Path | None) -> Settings -- the interface plan 02-05's spike runner reads egress_label from"
  - ".env.example committed placeholder template; .gitignore negation so it stays tracked while real env files are ignored"
  - "RUNBOOK.md OPS-08 section: setup procedure, settings table, D-06 accepted risk, SSH posture for the contingent Hetzner VM"
affects: [02-05, 02-06, 02-07]

# Tech tracking
tech-stack:
  added: []  # pydantic-settings was already locked in pyproject.toml by plan 02-01
  patterns:
    - "Settings loaded via _env_file init argument (not process env mutation) so tests point at tmp_path files without touching the real environment or module config"
    - "assert_env_file_permissions() runs before Settings() construction, not inside a validator -- a permission failure is a PermissionError, not a ValidationError, so callers can distinguish 'file unsafe' from 'file invalid'"
    - "get_settings() is @lru_cache(maxsize=1) process-wide; tests must call get_settings.cache_clear() in an autouse fixture to avoid cross-test leakage"

key-files:
  created:
    - engine/config.py
    - engine/tests/test_settings.py
    - .env.example
  modified:
    - .gitignore
    - RUNBOOK.md

key-decisions:
  - "gitignore negation comment moved to its own line above !.env.example, not trailing on the same line -- git treats a trailing '# comment' as part of the ignore pattern itself (verified with a throwaway repro), so the plan's literal trailing-comment snippet would have silently kept .env.example ignored"
  - "Test fixture for SecretStr masking uses a non-credential-shaped string ('not-a-real-token-fixture-value-...') instead of a ghp_-prefixed value, satisfying the plan's own acceptance criterion that no real-looking credential pattern (ghp_|sk-|AKIA|-----BEGIN) appears in engine/config.py or engine/tests/test_settings.py"

patterns-established:
  - "D-06 file-mode gate as a standalone, independently-testable function (assert_env_file_permissions) called before model construction -- future settings additions (Postgres URL in Phase 3, MCP token in Phase 8) get the same gate for free by going through load_settings()"

requirements-completed: [OPS-08]

# Metrics
duration: 5min
completed: 2026-08-10
---

# Phase 2 Plan 4: Typed Settings, .env.example Template, and RUNBOOK OPS-08 Procedure Summary

**Frozen `Settings(BaseSettings)` reading every runtime setting from a gitignored `.env`, refusing to load a group/world-readable file with an exact `chmod 600` remediation message, backed by a committed placeholder template and a documented operator procedure.**

## Performance

- **Duration:** 5 min
- **Started:** 2026-08-10T20:38:38+07:00 (first commit)
- **Completed:** 2026-08-10T20:41:30+07:00
- **Tasks:** 2 (Task 1 executed as TDD: RED then GREEN)
- **Files modified:** 5 (engine/config.py, engine/tests/test_settings.py, .env.example, .gitignore, RUNBOOK.md)

## Accomplishments
- `engine/config.py` defines `Settings(BaseSettings)` exactly matching the plan's `<interfaces>` contract: `egress_label: str` (required), `base_url`, `pace_min_seconds`, `pace_max_seconds`, `ssh_key_path`, `github_token: SecretStr | None`, with `env_prefix="IDX_"`, `extra="forbid"`, `frozen=True`
- `assert_env_file_permissions()` enforces D-06's 600-only mode on POSIX, raising `PermissionError` with the exact `chmod 600 {path}` remediation string; no-ops on non-POSIX or a missing file
- `load_settings(env_file)` and `get_settings()` (process-wide `lru_cache`) match the plan's interface signatures verbatim, so plan 02-05's spike runner can import `get_settings().egress_label` directly
- 12 tests in `engine/tests/test_settings.py` cover every `<behavior>` bullet: required-field fail-fast, `extra="forbid"` rejection of unknown keys, permission gate (both refuse and accept paths), missing-file fail-fast, frozen-model immutability, `SecretStr` masking in both `repr()` and `str()`, and `get_settings()` singleton caching
- `.env.example` ships with `IDX_EGRESS_LABEL=` as the only uncommented (empty) key and every other setting commented out with a placeholder — zero real values, verified by `grep -cE '^IDX_[A-Z_]+=.+' .env.example` returning 0
- `.gitignore` negates `.env.example` so it stays tracked while `.env`/`.env.*` remain ignored — fixed a real bug in the plan's literal snippet along the way (see Deviations)
- `RUNBOOK.md` gained an `## OPS-08 -- secrets outside version control` section immediately before `## Account security`: setup procedure with the startup smoke-test one-liner, the full settings table, the D-06 accepted-risk paragraph, and the contingent Hetzner SSH posture
- Full repo suite (162 tests), `mypy --strict`, `ruff check`, `gitleaks git .` (92 commits scanned), `git check-ignore`, and `engine.checks.repo_hygiene` all pass clean with these files present

## Task Commits

Each task was committed atomically:

1. **Task 1 RED: failing tests for OPS-08 Settings loader** - `c9b31f2` (test)
2. **Task 1 GREEN: implement typed Settings with fail-fast .env loading** - `8d8007f` (feat)
3. **Task 2: .env.example template, .gitignore negation, RUNBOOK OPS-08 procedure** - `a4df5a4` (feat)

_Note: Task 1 used the TDD flow (RED -> GREEN); no separate REFACTOR commit was needed -- two small lint/type fixes (Generator return-type annotation, an unused type:ignore, one line-length wrap) were folded into the GREEN commit since they were made before that commit landed._

## Files Created/Modified
- `engine/config.py` - `Settings(BaseSettings)`, `DEFAULT_ENV_FILE`, `REQUIRED_MODE_MASK`, `assert_env_file_permissions()`, `load_settings()`, `get_settings()`
- `engine/tests/test_settings.py` - 12 tests, one `_clear_settings_cache` autouse fixture, `_write_env` helper matching the repo's `encoding="utf-8", newline="\n"` convention
- `.env.example` - committed placeholder template, `IDX_EGRESS_LABEL=` only uncommented key
- `.gitignore` - added `!.env.example` negation (on its own line, with the explanatory comment above it rather than trailing)
- `RUNBOOK.md` - new OPS-08 section inserted before Account security

## Decisions Made
- Moved the `.gitignore` negation's explanatory comment to its own line above `!.env.example` instead of trailing on the same line as the plan's literal snippet showed. Trailing text after a gitignore pattern is part of the pattern itself, not a stripped comment — verified with a throwaway `git init`/`check-ignore` repro before fixing, since the plan's own acceptance criterion (`! git check-ignore -q .env.example`) would otherwise fail.
- Used a non-credential-shaped placeholder (`not-a-real-token-fixture-value-...`) in the `SecretStr` masking test rather than a `ghp_`-prefixed string, so the plan's own credential-lookalike acceptance check (`grep -cE '(ghp_|sk-|AKIA|-----BEGIN)' ...` returns 0) passes without weakening what the test proves.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `.gitignore` trailing comment silently defeated the `.env.example` negation**
- **Found during:** Task 2 verification (`git check-ignore -q .env.example` was expected to exit 1, exited 0)
- **Issue:** The plan's literal snippet `!.env.example                    # OPS-08: ...` puts the comment on the same line as the pattern. Git's `.gitignore` parser does not treat text after a pattern as a comment unless the *entire* line starts with `#` — the whole string including the trailing comment is treated as one (non-matching) pattern, so `.env.example` remained ignored by the earlier `.env.*` rule.
- **Fix:** Moved the explanatory comment to its own line immediately above `!.env.example`.
- **Files modified:** `.gitignore`
- **Verification:** `git check-ignore -q .env.example` now exits 1 (not ignored); `git check-ignore -q .env` still exits 0 (still ignored).
- **Committed in:** `a4df5a4` (Task 2 commit)

**2. [Rule 1 - Lint/type compliance] Two small mypy/ruff fixes in the RED test file**
- **Found during:** Task 1 GREEN phase (`uv run mypy engine/`, `uv run ruff check engine/`)
- **Issue:** The autouse fixture's `-> None` return type was wrong for a generator function (mypy `[misc]`); ruff flagged `Generator[None, None, None]` as unnecessary default type args and one line exceeded `line-length = 100`.
- **Fix:** Annotated the fixture `-> Generator[None]`, wrapped the long `def` signature across two lines.
- **Files modified:** `engine/tests/test_settings.py`
- **Verification:** `uv run mypy engine/` and `uv run ruff check engine/` both report clean.
- **Committed in:** `8d8007f` (Task 1 GREEN commit)

---

**Total deviations:** 2 auto-fixed (1 Rule 1 bug in `.gitignore` semantics, 1 Rule 1 lint/type compliance). Neither changed scope or behavior beyond what the plan specified; the `.gitignore` fix was necessary for the plan's own stated acceptance criterion to actually hold.
**Impact on plan:** None on scope. The gitignore fix is the more consequential one — without it, `.env.example` would never have been trackable and every downstream host-setup step in RUNBOOK.md would silently fail to work from a fresh clone.

## Issues Encountered
None beyond the two auto-fixed items above.

## User Setup Required
None - no external service configuration required. `.env.example` remains a template with zero values; an operator sets `IDX_EGRESS_LABEL` on whichever host runs Spike 1 (plan 02-05), not as part of this plan.

## Next Phase Readiness
- `engine/config.py`'s `load_settings`/`get_settings`/`Settings.egress_label` interface is ready for plan 02-05's spike runner to import directly, exactly as specified in this plan's `<interfaces>` block.
- The OPS-08 discipline (fail-fast, forbid-extra, 600-mode gate) is now established before Phase 3 needs to add a Postgres URL and Phase 8 an MCP token — both will be new optional fields on the same `Settings` class, gated by the same mechanism.
- No blockers for downstream plans in this wave.

---
*Phase: 02-idx-access-host-foundation*
*Completed: 2026-08-10*

## Self-Check: PASSED

All 5 claimed files found on disk (engine/config.py, engine/tests/test_settings.py,
.env.example, .gitignore, RUNBOOK.md — modifications confirmed via git diff), plus this
SUMMARY.md. All 3 claimed commit hashes (c9b31f2, 8d8007f, a4df5a4) found in
`git log --oneline --all`.
