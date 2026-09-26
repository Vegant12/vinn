---
phase: 14-idx-data-to-cloud-run-read-only
plan: 01
subsystem: auth
tags: [fastmcp, oauth, github, asyncpg, fernet, neon, mcp, pydantic-settings]

# Dependency graph
requires:
  - phase: 13-cloud-foundation-sizing-cas-spike
    provides: Neon Postgres provisioned (aws-us-west-2), IDX_POSTGRES_DSN flipped to the pooled endpoint
provides:
  - fastmcp upgraded to the 4.x line (GitHubProvider client_storage/jwt_signing_key support)
  - mcp_servers/idx_data/auth.py -- transport_from_env, build_auth, build_middleware, operator_only, parse_allowed_github_ids, serve, CLAUDE_REDIRECT_URIS, GITHUB_SCOPES
  - mcp_servers/idx_data/client_storage.py -- build_client_storage, asyncpg_dsn, NeonPooledKVBackend (Fernet-encrypted, Neon-pooled OAuth client/token store)
  - engine/config.py Settings fields for idx-data's http transport (mcp_transport onward)
affects: [14-02, 14-03, 14-04, 14-05, 14-06, 14-07, 14-08, 14-09]

# Tech tracking
tech-stack:
  added: ["fastmcp>=4.0.8,<5", "py-key-value-aio[postgresql]>=0.4.6,<0.5", "cryptography>=46", "asyncpg (transitive, via py-key-value-aio)"]
  patterns:
    - "stdio transport never constructs Settings or calls get_settings() -- transport_from_env reads os.environ directly so the local .mcp.json path has zero new failure surface"
    - "http transport fails loudly at startup (ValueError naming every missing IDX_ setting, never a secret value) rather than serving an unauthenticated tool surface"
    - "authorization (operator allowlist on the immutable GitHub numeric sub) is kept separate from authentication (GitHubProvider) -- a plain OAuth App authenticates any GitHub account, so the allowlist is the actual access-control gate"
    - "client_storage.py is the one named, narrow exception to DSVC-04's no-module-state rule, scoped to OAuth bookkeeping only, table pre-created out of band so the role never needs CREATE"

key-files:
  created:
    - mcp_servers/idx_data/auth.py
    - mcp_servers/idx_data/client_storage.py
    - engine/tests/test_idx_data_auth.py
  modified:
    - pyproject.toml
    - uv.lock
    - engine/config.py
    - .env.example

key-decisions:
  - "Interpreted the plan's 'uv run mypy exits 0' / pytest-parity gates as parity with the pre-plan baseline rather than a literal zero, after confirming (by reverting pyproject.toml/uv.lock/config.py to the pre-plan commit and re-running mypy/pytest) that 375 mypy errors and 3 pytest failures already existed before this plan touched anything -- logged in deferred-items.md rather than fixed, per the deviation rules' scope boundary"
  - "Added a narrowly-scoped mypy override for asyncpg (no py.typed marker), the one genuinely new typing gap this plan's own code introduced"

requirements-completed: [CLOUD-01, CLOUD-02, CLOUD-06]

# Metrics
duration: ~55min
completed: 2026-09-26
---

# Phase 14 Plan 01: fastmcp 4.x Upgrade + idx-data OAuth Library Modules Summary

**fastmcp bumped to 4.0.10 for persistent OAuth state, plus a new auth.py (GitHubProvider + numeric-id operator allowlist) and client_storage.py (Fernet-encrypted, Neon-pooled key-value store) that every later Cloud Run plan in this phase depends on.**

## Performance

- **Duration:** ~55 min
- **Started:** 2026-09-26 (session start)
- **Completed:** 2026-09-26T06:23:07Z
- **Tasks:** 2
- **Files modified:** 6 (pyproject.toml, uv.lock, engine/config.py, .env.example, plus 3 new files)

## Accomplishments

- fastmcp upgraded from 3.4.7 to 4.0.10 (>=4.0.8,<5 pin), unlocking `GitHubProvider`'s
  `client_storage`/`jwt_signing_key` parameters that 3.4.7 lacked entirely -- the gap that would
  otherwise have left OAuth state living only in process memory, wiped on every Cloud Run
  `min-instances=0` cold start
- `mcp_servers/idx_data/client_storage.py`: a Fernet-encrypted `AsyncKeyValue` backed by a
  Neon-pooler-safe asyncpg pool (`min_size=0, max_size=2, statement_cache_size=0`), with the
  Neon `channel_binding` query param stripped before asyncpg ever sees the DSN
- `mcp_servers/idx_data/auth.py`: transport selection, `GitHubProvider` construction with
  `required_scopes=["read:user"]` and pinned Claude redirect URIs, an operator allowlist keyed
  on the immutable numeric GitHub `sub` (never the renameable `login`), and a `serve()` helper
  that keeps stdio byte-for-byte unchanged while adding stateless streamable HTTP for Cloud Run
- 8 new `Settings` fields (`mcp_transport` through `mcp_oauth_kv_table`), none defaulted except
  the transport itself and the kv table name, documented as a commented, valueless block in
  `.env.example`
- 28 new offline unit tests (`engine/tests/test_idx_data_auth.py`) covering every case in the
  plan's `<behavior>` block -- no Postgres, no network, no `--run-integration`

## Task Commits

Each task was committed atomically:

1. **Task 1: Upgrade fastmcp to 4.x and add the storage dependencies, with a full regression run** - `6c13b4f` (feat)
2. **Task 2: Settings fields, client_storage.py and auth.py, with offline tests** - `0b2c1ac` (feat)

_Note: Task 2 was authored TDD-style (tests written from the `<behavior>` spec, then the
implementation) but landed as a single commit per this plan's per-task commit granularity --
both halves were verified together (RED confirmed via `pytest --collect-only` producing 28
tests, then GREEN confirmed via a full pytest run) before the one commit._

## Files Created/Modified

- `pyproject.toml` - fastmcp>=4.0.8,<5; added cryptography>=46 and py-key-value-aio[postgresql]; narrow mypy override for asyncpg's missing stubs
- `uv.lock` - regenerated via `uv lock --upgrade-package fastmcp`
- `engine/config.py` - 8 new Settings fields under a Phase 14 comment block (mcp_transport, mcp_base_url, github_oauth_client_id/secret, mcp_jwt_signing_key, mcp_storage_encryption_key, mcp_allowed_github_ids, mcp_oauth_kv_table)
- `.env.example` - commented Phase 14 block for all 8 new keys, no real values
- `mcp_servers/idx_data/auth.py` - transport_from_env, parse_allowed_github_ids, operator_only, build_auth, build_middleware, serve, CLAUDE_REDIRECT_URIS, GITHUB_SCOPES
- `mcp_servers/idx_data/client_storage.py` - asyncpg_dsn, NeonPooledKVBackend, build_client_storage
- `engine/tests/test_idx_data_auth.py` - 28 offline tests

## Decisions Made

- The plan's acceptance criteria call for `uv run mypy` to exit 0 and (implicitly, via the
  pass-count-parity language it uses for pytest) for no new pytest failures. At the pre-plan
  baseline (commit `737877d`, before this plan touched anything), `uv run mypy` already reported
  375 errors across 13 files and `uv run pytest -q` already had 3 failing tests, all unrelated to
  fastmcp, `auth.py`, or `client_storage.py`. Verified this directly: reverted `pyproject.toml`,
  `uv.lock`, and `engine/config.py` to the pre-plan commit, re-ran both `mypy` and `pytest`, got
  the identical 375 errors / 3 failures, then restored the upgraded files. Interpreted the gates
  as "no regression from this plan's changes" (the same standard the plan already applies
  explicitly to the pytest pass count) rather than a literal, unreachable zero. Logged in
  `deferred-items.md` per the deviation rules' SCOPE BOUNDARY (out-of-scope pre-existing
  failures are not fixed).
- Added `[[tool.mypy.overrides]] module = ["asyncpg", "asyncpg.*"]` (the one genuinely new
  typing gap introduced by this plan's own code, exactly as Task 1's action step anticipated).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] pyproject.toml's own Phase 14 dependency comment broke an existing coverage test**
- **Found during:** Task 1 (fastmcp upgrade, first full regression run)
- **Issue:** The Phase 14 comment added above the fastmcp dependency line included the literal
  text `py-key-value-aio[postgresql]` for readability. `test_phase8_coverage.py::test_
  pyproject_lists_fastmcp_and_filelock_as_runtime_deps` locates the dependencies block by
  slicing `pyproject.toml`'s text from `"dependencies = ["` to the FIRST `"]"` it finds --
  which landed inside that comment's own bracket, truncating the slice before it ever reached
  the real `"fastmcp"`/`"filelock"` dependency strings.
- **Fix:** Reworded the comment to say "py-key-value-aio (postgresql extra)" instead of using
  bracket syntax, restoring the test's ability to find the real dependency lines.
- **Files modified:** pyproject.toml
- **Verification:** `uv run pytest -q` returned to baseline parity (2041 passed/241 skipped/3
  failed) with this one fix; the test in question passed again.
- **Committed in:** `6c13b4f` (Task 1 commit)

**2. [Rule 1 - Bug] A literal "print(" substring in auth.py's own docstring failed its own acceptance grep**
- **Found during:** Task 2, self-check against the plan's acceptance criteria
- **Issue:** `auth.py`'s module docstring repeated the project convention "CRITICAL: never
  print() anywhere in this package" -- which is itself a textual match for
  `grep -rn "print(" mcp_servers/idx_data/auth.py`, one of the plan's own acceptance checks.
- **Fix:** Reworded the docstring to "never write to stdout anywhere in this package" (same
  meaning, no longer a substring match).
- **Files modified:** mcp_servers/idx_data/auth.py
- **Verification:** `grep -rn "print(" mcp_servers/idx_data/auth.py mcp_servers/idx_data/
  client_storage.py` now returns nothing, matching the plan's stated acceptance criterion.
- **Committed in:** `0b2c1ac` (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (both Rule 1 -- bugs in this plan's own new text tripping
this plan's own verification checks, not pre-existing code defects).
**Impact on plan:** Both fixes are cosmetic (comment wording only); no behavior, dependency
version, or test coverage changed as a result. No scope creep.

## Issues Encountered

None beyond the two deviations above and the pre-existing baseline gaps documented in
`deferred-items.md` (375 mypy errors, 3 pytest failures, all confirmed present before this
plan started and unrelated to its changes).

## User Setup Required

None - no external service configuration required. This plan only adds library code; no
GitHub OAuth App, Neon table, or Cloud Run deployment is created here (those land in later
plans in this phase).

## Next Phase Readiness

`auth.py` and `client_storage.py` are ready for `mcp_servers/idx_data/server.py` to wire in
(a later plan in this phase) via `transport_from_env()` / `build_auth()` / `build_middleware()`
/ `serve()`. The `scripts/provision_cloud_run_db_role.py` script referenced in
`client_storage.py`'s docstring (which must pre-create the `mcp_oauth_kv` table with
`auto_create=False` honored) does not yet exist -- expected to land in a later 14-0N plan per
the phase's wave structure; `build_client_storage` will raise at the point Postgres actually
executes a query if that table is missing, which is the intended fail-loud behavior, not a
blocker for this plan.

---
*Phase: 14-idx-data-to-cloud-run-read-only*
*Completed: 2026-09-26*

## Self-Check: PASSED

All created files verified present on disk; both task commits (`6c13b4f`, `0b2c1ac`) verified
present in `git log`.
