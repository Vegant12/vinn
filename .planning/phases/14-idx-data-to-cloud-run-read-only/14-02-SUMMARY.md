---
phase: 14-idx-data-to-cloud-run-read-only
plan: 02
subsystem: cloud-run-container-and-proof-scripts
tags: [docker, cloud-run, oauth, secrets, cloud-06, cloud-02, cloud-01]
requires: []
provides:
  - Dockerfile
  - .dockerignore
  - .gcloudignore
  - scripts/verify_oauth_gate.py
  - scripts/verify_no_plaintext_secrets.py
affects:
  - plan 14-06 (spike server build, first real user of the Dockerfile and both scripts)
  - plan 14-08 (real idx-data Cloud Run deploy, runs both scripts against the live service)
  - plan 14-09 (induced-outage drill, runs check_unreachable)
tech-stack:
  added: []
  patterns:
    - "One Dockerfile, module selected at container start by IDX_MCP_MODULE env var"
    - "Ignore-file exclusion vocabulary reused verbatim from .gitignore, kept identical across .dockerignore/.gcloudignore and enforced equal by a static test"
    - "Reusable offline-testable proof scripts (check_gate/check_unreachable/find_violations) instead of manual browser/gcloud-console eyeballing"
key-files:
  created:
    - Dockerfile
    - .dockerignore
    - .gcloudignore
    - scripts/verify_oauth_gate.py
    - scripts/verify_no_plaintext_secrets.py
    - engine/tests/test_cloud_run_container.py
    - engine/tests/test_verify_cloud_run_scripts.py
    - .planning/phases/14-idx-data-to-cloud-run-read-only/deferred-items.md
  modified: []
decisions:
  - "Docker build itself is best-effort/optional in this test suite (skipped when no docker daemon is present) -- Cloud Build in plan 14-06 is the authoritative build, this plan only guards the static files that feed it"
  - "check_gate's invalid-bearer probe always runs, independent of the no-auth probe's outcome, so a single check_gate() call surfaces every distinct gate defect in one pass rather than stopping at the first"
metrics:
  duration_minutes: 35
  tasks_completed: 2
  files_changed: 7
  completed_date: "2026-09-26"
---

# Phase 14 Plan 02: Cloud Run container artifacts and reusable proof scripts Summary

One Dockerfile plus matched .dockerignore/.gcloudignore that keep secrets and git-authoritative
theses out of every future Cloud Run build, plus two offline-testable Python scripts
(`verify_oauth_gate.py`, `verify_no_plaintext_secrets.py`) that replace eyeballing a browser or
`gcloud` console output with a repeatable, non-subjective PASS/FAIL check -- reused unchanged by
plans 14-06, 14-08, and 14-09.

## What Was Built

**Task 1 -- Dockerfile, .dockerignore, .gcloudignore, and their static test**
(`Dockerfile`, `.dockerignore`, `.gcloudignore`, `engine/tests/test_cloud_run_container.py`)

- `Dockerfile`: `python:3.13-slim` base, `uv sync --frozen --no-dev` (two-stage: dependencies
  first for layer caching, then the full project), non-root `USER app` (uid 10001),
  `IDX_MCP_TRANSPORT=http` baked in, and a `CMD` that selects the module to run at container
  start via `${IDX_MCP_MODULE:-mcp_servers.idx_data.server}` -- the same `python -m <module>`
  invocation style `.mcp.json` already uses for stdio. No `EXPOSE`/`ENV PORT` -- Cloud Run
  injects `PORT` itself. `exec` in the shell form keeps python as PID 1 so it receives SIGTERM
  directly on scale-down.
- `.dockerignore` / `.gcloudignore`: identical exclusion lists (verified equal by a dedicated
  test), reusing `.gitignore`'s vocabulary (`.env`, `.env.*`, `*.pem`, `*.key`, `secrets/`) plus
  this repo's own git-authoritative and governance directories (`.git`, `.planning/`,
  `positions/`, `watchlist/`, `ledger/`, root-level `*.md`). `policy/` and `universe/` are
  deliberately kept in the build context. `.gcloudignore` starts with the required
  `.gcloudignore` self-reference line.
- `engine/tests/test_cloud_run_container.py`: static, offline assertions on both files' content
  (base image, `USER app`, no `EXPOSE`/`ENV PORT`, the module-selection default, the ignore-file
  exclusion sets being identical, and the Dockerfile's Python version tag matching
  `pyproject.toml`'s `requires-python`). One additional test attempts a real `docker build` only
  if a docker daemon is reachable, and never fails the suite on the outcome -- Cloud Build in
  plan 14-06 is the authoritative build.

**Task 2 -- `verify_oauth_gate.py` and `verify_no_plaintext_secrets.py`, TDD**
(`scripts/verify_oauth_gate.py`, `scripts/verify_no_plaintext_secrets.py`,
`engine/tests/test_verify_cloud_run_scripts.py`)

- RED: `engine/tests/test_verify_cloud_run_scripts.py` committed first, with both scripts
  temporarily absent -- collection failed with `FileNotFoundError`, confirming the test genuinely
  exercises code that does not yet exist.
- GREEN: both scripts implemented and restored.
  - `verify_oauth_gate.py`: `check_gate(base_url, client)` POSTs an unauthenticated JSON-RPC
    `initialize` body to `/mcp`, requires a `401` carrying `WWW-Authenticate: Bearer ...
    resource_metadata="<url>"`, follows that URL to protected-resource metadata (a non-empty
    `authorization_servers` list), then to that server's
    `/.well-known/oauth-authorization-server` (must contain `registration_endpoint` and
    `authorization_endpoint`). A `403` is flagged explicitly as the wrong failure mode ("IAM or
    ingress", not the FastMCP layer); a `200` is flagged as `UNAUTHENTICATED REQUEST WAS
    ACCEPTED`. A second probe with `Authorization: Bearer invalid-probe-token` (the
    `INVALID_PROBE_TOKEN` constant) must also get `401` -- a 2xx there is flagged as `INVALID
    BEARER WAS ACCEPTED`. `check_unreachable(base_url, client)` is the induced-outage drill's
    inverted assertion: a `ConnectError` or `{403,404,503}` passes (genuinely unreachable); a
    `401` still carrying `WWW-Authenticate`, or any `2xx`, fails as "service is still reachable".
  - `verify_no_plaintext_secrets.py`: `find_violations(service)` walks every container's `env[]`
    in a Knative-shaped Cloud Run service description, flags any of the four
    `REQUIRED_SECRET_ENV` names present as a plaintext `value` instead of
    `valueFrom.secretKeyRef` (or missing entirely), any other sensitive-looking name
    (`SENSITIVE_ENV_RE`) set as a literal, and any literal value that is DSN-shaped
    (`DSN_VALUE_RE`) regardless of its name. Violation strings name the env var only, never its
    value -- verified by a dedicated test that a real DSN string and password never appear in
    the output, including through the `--from-file` CLI path exercised via `subprocess`.

## Deviations from Plan

None -- plan executed as written. Two minor `ruff` line-length/unused-import fixes were made
during Task 2's GREEN phase (Rule 1, cosmetic bugs in the first-draft implementation, fixed
before commit, no behavior change).

## Verification

- `uv run pytest engine/tests/test_cloud_run_container.py -x -q` -- 12 passed, 1 skipped (no
  docker daemon in this environment)
- `uv run pytest engine/tests/test_verify_cloud_run_scripts.py -x -q` -- 23 passed (required: at
  least 13)
- `uv run ruff check scripts/verify_oauth_gate.py scripts/verify_no_plaintext_secrets.py` -- all
  checks passed
- `uv run pytest engine/tests/test_cloud_run_container.py engine/tests/test_verify_cloud_run_scripts.py -q`
  (plan's own `<verification>` line) -- 36 passed, 1 skipped
- All Task 1 and Task 2 acceptance-criteria `grep` commands from the plan pass against the real
  `grep` binary (note: this sandbox's interactive `grep` shell function is aliased to `ugrep`,
  whose BRE handling of `^` differs from GNU/BSD grep and produced a false negative on one
  criterion until re-run via `command grep` -- a sandbox artifact, not a defect in the scripts)
- `uv run pytest -q` (whole suite): 3 pre-existing failures unrelated to this plan's files,
  confirmed via `git diff <base>..HEAD --stat` and logged to `deferred-items.md` per the
  scope-boundary rule rather than fixed here

## TDD Gate Compliance

Task 2 followed the RED/GREEN gate sequence:
- RED: commit `8e337cf` -- `test(14-02): add failing tests for OAuth gate and plaintext-secret proof scripts`
- GREEN: commit `9c7fc5b` -- `feat(14-02): implement verify_oauth_gate.py and verify_no_plaintext_secrets.py`

No REFACTOR commit was needed -- the two lint fixes were folded into the GREEN commit before it
was made (no separate refactor pass required after GREEN).

## Known Stubs

None. Both scripts are fully implemented per the plan's `<behavior>` spec; no placeholder or
empty-value code paths were introduced.

## Threat Flags

None. Every new file here directly implements one of the plan's own `<threat_model>` mitigations
(T-14-09, T-14-10, T-14-11, T-14-12, T-14-13) and introduces no new network endpoint, auth path,
or schema change beyond what the threat register already names.

## Commits

- `312759c` -- feat(14-02): add Dockerfile, .dockerignore, .gcloudignore and container test
- `8e337cf` -- test(14-02): add failing tests for OAuth gate and plaintext-secret proof scripts (RED)
- `9c7fc5b` -- feat(14-02): implement verify_oauth_gate.py and verify_no_plaintext_secrets.py (GREEN)

## Self-Check: PASSED

All 8 created files found on disk; all 3 commits (`312759c`, `8e337cf`, `9c7fc5b`) found in
`git log --oneline --all`.
