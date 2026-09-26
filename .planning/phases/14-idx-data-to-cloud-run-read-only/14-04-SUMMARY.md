---
phase: 14-idx-data-to-cloud-run-read-only
plan: 04
subsystem: mcp-servers
tags: [fastmcp, oauth, github, cloud-run, mcp, testing]

# Dependency graph
requires:
  - phase: 14-idx-data-to-cloud-run-read-only
    plan: "01"
    provides: mcp_servers/idx_data/auth.py (build_auth/build_middleware/serve/transport_from_env), client_storage.py
provides:
  - idx-data server.py branches transport/auth/middleware on one env var (IDX_MCP_TRANSPORT), inside one file
  - mcp_servers/_oauth_spike -- the D-05 throwaway Cloud Run OAuth-pattern proof, reusing idx-data's exact auth wiring
  - engine/tests/test_idx_data_http_transport.py -- local, real-HTTP proofs of the 401 gate and operator allowlist, no cloud deploy required
affects: ["14-05", "14-06", "14-07", "14-08", "14-09"]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "server.py imports build_auth/build_middleware/serve/transport_from_env from auth.py and constructs FastMCP with auth=/middleware= directly at module load, keyed on a module-level _TRANSPORT computed once from the environment"
    - "the oauth spike package is byte-for-byte the same three calls (build_auth, build_middleware, serve) as idx-data, so a live proof against the spike transfers directly to the real server"
    - "HTTP-transport tests load scripts/verify_oauth_gate.py via importlib.util rather than invoking it as a subprocess, so the exact function the live deploy gate uses runs in-process against a local uvicorn-served FastMCP app on an ephemeral loopback port"

key-files:
  created:
    - mcp_servers/_oauth_spike/__init__.py
    - mcp_servers/_oauth_spike/server.py
    - engine/tests/test_idx_data_http_transport.py
  modified:
    - mcp_servers/idx_data/server.py

key-decisions:
  - "Confirmed (by stashing this plan's changes and re-running mypy/pytest at HEAD) that the mypy 377-error/14-file baseline and the 3 pre-existing pytest failures (test_phase9_coverage.py x2, test_spike_idx_access.py x1) predate this plan entirely -- this plan's own new code introduces zero mypy errors and zero pytest failures once two self-introduced issues (a mypy no-any-return in a test helper, a ruff SIM117 nested-with) were fixed"
  - "Loaded scripts/verify_oauth_gate.py via importlib.util.spec_from_file_location rather than subprocess, so check_gate runs in-process against a local FastMCP app for a fast, unmarked (non-integration) test while still exercising literally the same function the live-deploy plans (14-06/14-08/14-09) invoke as a script"

requirements-completed: [CLOUD-01, CLOUD-02]

# Metrics
duration: ~35min
completed: 2026-09-26
---

# Phase 14 Plan 04: idx-data HTTP Transport Wiring + OAuth Spike + Local Proofs Summary

**idx-data's server.py now branches transport, auth and middleware on `IDX_MCP_TRANSPORT` inside one file (never two divergent modules), a byte-identical throwaway `_oauth_spike` package proves the same wiring is deployable, and eight new tests prove over real loopback HTTP -- before any cloud deploy -- that an unauthenticated request gets the RFC 9728 401 the live gate script checks for and that the operator allowlist actually filters non-operator GitHub identities.**

## Performance

- **Duration:** ~35 min
- **Started:** 2026-09-26 (session start, after worktree base correction)
- **Completed:** 2026-09-26
- **Tasks:** 2
- **Files modified:** 4 (1 modified, 3 created)

## Accomplishments

- `mcp_servers/idx_data/server.py`: added `from mcp_servers.idx_data.auth import build_auth,
  build_middleware, serve, transport_from_env`, a module-level `_TRANSPORT =
  transport_from_env()`, `FastMCP("idx-data", lifespan=lifespan, auth=build_auth(_TRANSPORT),
  middleware=build_middleware(_TRANSPORT))`, and `serve(mcp, _TRANSPORT)` replacing
  `mcp.run()`. The module docstring's D-06 paragraph now covers both transports. `lifespan`,
  `_register_all()` and every tool module are untouched; `.mcp.json` and `idx_journal/` are
  verified unchanged (`git diff --quiet -- .mcp.json` exits 0; `grep -rn 'idx_data.auth'
  mcp_servers/idx_journal/` returns nothing).
- `mcp_servers/_oauth_spike/` (new package): `ping`/`whoami` tools sharing idx-data's exact
  `build_auth`/`build_middleware`/`serve`/`transport_from_env` wiring, no DB pool, no market
  data -- the D-05 throwaway Cloud Run pattern-proof, explicitly kept post-teardown (D-07) as a
  reusable fixture for Phase 16's idx-journal spike.
- `engine/tests/test_idx_data_http_transport.py` (new, 8 tests, none `integration`):
  - subprocess import tests: stdio has `auth is None` with empty stdout; http fails loudly
    (non-zero exit, `IDX_GITHUB_OAUTH_CLIENT_ID` and `IDX_MCP_BASE_URL` named in stderr)
    without OAuth settings; http wires a real `GitHubProvider` for both idx-data and the spike
    once all six OAuth vars are set, with no DB connection attempted at import
  - real loopback HTTP: `scripts/verify_oauth_gate.py::check_gate` -- the exact script the live
    Cloud Run deploys (14-06/14-08/14-09) invoke -- returns `[]` (PASS) against a
    `GitHubProvider`-protected FastMCP server served locally via uvicorn on an ephemeral port
  - real loopback HTTP: the operator allowlist (`build_middleware("http", ...)` with
    `IDX_MCP_ALLOWED_GITHUB_IDS=278754547`) admits a `StaticTokenVerifier` token whose `sub`
    matches and lets it list and call `ping`; a second token with a different `sub` sees no
    `ping` in `list_tools` and its `call_tool` raises, with `mcp_servers.idx_data.auth`'s
    "idx-data authz denied" warning captured at WARNING level; no token at all is also denied

## Task Commits

Each task was committed atomically:

1. **Task 1: Wire auth into idx-data server.py and create the _oauth_spike stub** - `79c9403` (feat)
2. **Task 2: HTTP-transport tests -- import behaviour, local 401 gate, allowlist over real HTTP** - `2215d8b` (test)

## Files Created/Modified

- `mcp_servers/idx_data/server.py` - env-branched transport/auth/middleware wiring, updated D-06 docstring, `serve()` replacing `mcp.run()`
- `mcp_servers/_oauth_spike/__init__.py` - one-line package docstring
- `mcp_servers/_oauth_spike/server.py` - D-05 throwaway stub with `ping`/`whoami`, identical auth wiring to idx-data
- `engine/tests/test_idx_data_http_transport.py` - 8 local, real-HTTP proof tests (subprocess import behaviour x4, real-loopback 401 gate x1, allowlist x3)

## Decisions Made

- Interpreted the plan's `uv run mypy` / full-suite pytest gates as parity-with-baseline (the
  same standard 14-01's SUMMARY already established), verified directly by stashing this plan's
  changes, re-running both tools at the unmodified worktree HEAD, and confirming the identical
  377 mypy errors (14 files) and 3 pytest failures existed before this plan touched anything.
  This plan's own new/modified files introduced zero net new errors after two self-caused
  issues were fixed in-scope (see Deviations).
- `scripts/verify_oauth_gate.py` is loaded via `importlib.util.spec_from_file_location` (a
  script, not a package module, has no importable dotted path) so the test suite calls
  `check_gate` in-process rather than shelling out to a subprocess -- faster, and it is still
  literally the same function object the live-deploy plans invoke as a CLI script.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Nested `with` statement in the new test file tripped ruff's SIM117**
- **Found during:** Task 2, running `uv run ruff check engine/ mcp_servers/` as part of the plan's verify command
- **Issue:** `test_local_unauthenticated_request_gets_401_with_resource_metadata` opened
  `serving(...)` and `httpx.Client(...)` as two nested `with` blocks; ruff's SIM117 flags this
  as combinable.
- **Fix:** Combined into a single `with serving(app, port) as url, httpx.Client(timeout=10) as
  client:` statement.
- **Files modified:** engine/tests/test_idx_data_http_transport.py
- **Verification:** `uv run ruff check engine/tests/test_idx_data_http_transport.py` returns
  "All checks passed!"; the 4 remaining ruff findings across `engine/`/`mcp_servers/` are all
  in `engine/tests/test_cloud_run_deploy_scripts.py`, pre-existing and out of scope.
- **Committed in:** `2215d8b` (Task 2 commit)

**2. [Rule 1 - Bug] `_free_port()` returned `Any` instead of `int` under mypy**
- **Found during:** Task 2, running `uv run mypy` as part of the plan's verify command
- **Issue:** `sock.getsockname()[1]` types as `Any`; the function's declared return type is
  `int`, tripping mypy's `no-any-return`.
- **Fix:** Added an explicit `port: int = sock.getsockname()[1]` annotation.
- **Files modified:** engine/tests/test_idx_data_http_transport.py
- **Verification:** `uv run mypy` returns to the exact pre-plan baseline: 377 errors, 14 files
  (confirmed by stashing and re-running against unmodified HEAD).
- **Committed in:** `2215d8b` (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (both Rule 1 -- lint/type issues in this plan's own new test
file, not pre-existing code defects).
**Impact on plan:** Both fixes are contained to the new test file; no behavior, dependency, or
test-coverage change resulted. No scope creep.

## Issues Encountered

None beyond the two deviations above. The pre-existing baseline (377 mypy errors across 14
files predating any Phase 14 work; 3 pytest failures in `test_phase9_coverage.py` and
`test_spike_idx_access.py`, also predating this plan and unrelated to auth/transport) was
confirmed unchanged by this plan via a stash-and-recheck against the unmodified worktree HEAD,
consistent with 14-01-SUMMARY's own documented baseline.

## User Setup Required

None -- no external service configuration required. This plan wires already-built library code
(plan 14-01's auth.py/client_storage.py) into the real server and proves it locally; no GitHub
OAuth App, Neon table, or Cloud Run deployment is created or touched here (those land in later
plans in this phase, per the plan's own `<context>` interfaces list).

## Next Phase Readiness

`mcp_servers/idx_data/server.py` and `mcp_servers/_oauth_spike/server.py` are both ready to be
containerized and deployed to Cloud Run in later plans (14-05 onward) with `IDX_MCP_TRANSPORT=
http` and the six OAuth env vars set for real. `scripts/verify_oauth_gate.py::check_gate` --
now proven correct against a local FastMCP app in this plan's tests -- is the same script those
later plans will point at the live deployed `base_url`, so a live-deploy failure will be
diagnosable as a deploy/config problem rather than a code problem in the gate script itself.

---
*Phase: 14-idx-data-to-cloud-run-read-only*
*Completed: 2026-09-26*

## Self-Check: PASSED

All created files verified present on disk (`mcp_servers/_oauth_spike/__init__.py`,
`mcp_servers/_oauth_spike/server.py`, `engine/tests/test_idx_data_http_transport.py`); both task
commits (`79c9403`, `2215d8b`) verified present in `git log`; `mcp_servers/idx_data/server.py`
modification confirmed via `git diff --stat` in the Task 1 commit.
