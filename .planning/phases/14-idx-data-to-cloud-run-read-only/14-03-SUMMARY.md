---
phase: 14-idx-data-to-cloud-run-read-only
plan: 03
subsystem: cloud-ops-scripts
tags: [cloud-run, gcloud, neon, secret-manager, least-privilege, oauth-kv]
dependency_graph:
  requires: []
  provides:
    - "scripts/deploy_cloud_run.py: single gcloud run entry point (deploy/restart/ingress/url/delete)"
    - "scripts/provision_cloud_run_db_role.py: idx_data_ro Neon role provisioning/rotation + Secret Manager DSN write"
  affects:
    - "plan 14-05 (writes the real infra/cloud_run.json this script reads)"
    - "plan 14-07 (uses delete_argv/--drop-spike-table to tear down vinn-oauth-spike)"
tech_stack:
  added: []
  patterns:
    - "psycopg.sql.SQL(...).format(sql.Identifier(...), sql.Literal(...)) for all DDL/GRANT statements -- no f-string ever reaches SQL text"
    - "subprocess.run(argv, input=secret, text=True) -- secret crosses process boundary via stdin only, never argv"
    - "importlib.util.spec_from_file_location to load a scripts/*.py module in tests, matching scripts/measure_wan_write.py's existing test convention"
key_files:
  created:
    - scripts/deploy_cloud_run.py
    - scripts/provision_cloud_run_db_role.py
    - engine/tests/test_cloud_run_deploy_scripts.py
    - .planning/phases/14-idx-data-to-cloud-run-read-only/deferred-items.md
  modified: []
decisions:
  - "ingress_argv places --ingress=<value> as the LAST argv element (not --quiet) so the plan's exact-match acceptance test holds; deploy/restart/delete keep --quiet last instead, matching their own spec"
  - "provisioning_statements() accepts a password kwarg for signature symmetry with role_statement() but does not use it -- the role statement itself (which does use the password) is produced separately per the plan's own interface split"
  - "check_read_only asserts the SELECT probe never raises (any exception there is itself reported as a failure), so a working read path is proven, not just that writes fail"
metrics:
  duration: "~35min"
  tasks_completed: 2
  files_changed: 4
  completed_date: "2026-09-26"
---

# Phase 14 Plan 03: Cloud Run deploy + Neon role provisioning scripts Summary

Two tested operator scripts: one gcloud entry point that makes every Cloud Run mutation for this
phase structurally incapable of leaking a secret into a plaintext env var, and one Neon
provisioning script that makes the deployed server's database credential read-only by
construction.

## What Was Built

**Task 1 -- `scripts/deploy_cloud_run.py`:** the single entry point for `gcloud run deploy` /
`services update` (restart, ingress) / `services describe` (url) / `services delete` against the
services declared in `infra/cloud_run.json` (real config file lands in plan 14-05). `build_env`
returns a fixed 7-key, non-secret environment map; `secrets_flag` builds the one
`--set-secrets=...` argv element carrying every secret as a `name:latest` reference. `deploy_argv`
never contains `--set-env-vars`/`--update-env-vars` or `--no-allow-unauthenticated`. `delete_argv`
raises `ValueError` for every service except the disposable `vinn-oauth-spike` stub, so this
script cannot be used to tear down the real `idx-data` deployment. The env file written for
`--env-vars-file` lives in a `tempfile.TemporaryDirectory()` and is removed even if the deploy
subprocess raises.

**Task 2 -- `scripts/provision_cloud_run_db_role.py`:** creates or rotates the `idx_data_ro` Neon
role (`CREATE ROLE` / `ALTER ROLE`, both rendered via `psycopg.sql` -- never an f-string into SQL
text), grants it `SELECT` on every current and future public table via
`ALTER DEFAULT PRIVILEGES`, pre-creates the two FastMCP OAuth kv tables
(`mcp_oauth_kv`/`mcp_oauth_kv_spike`, DDL matching `py-key-value-aio`'s `PostgreSQLStore`
byte-for-byte) since the role itself has no `CREATE`, and grants the role
`SELECT, INSERT, UPDATE, DELETE` on those two tables only. The freshly generated
`secrets.token_urlsafe(32)` password is substituted into the pooled Neon DSN (`role_dsn`, which
refuses a non-`-pooler` host) and pushed to Secret Manager via `subprocess.run(..., input=dsn)` --
never argv, never a print, never a log line (a SENTINEL-value test proves this end to end).
`--check` reads the live secret and runs `check_read_only`, which proves an `INSERT`/
`CREATE TABLE` against a VINN table raises `psycopg.errors.InsufficientPrivilege` while a
`SELECT` still succeeds. `--drop-spike-table` executes exactly one `DROP TABLE IF EXISTS` for
plan 14-07's teardown.

## Verification

- `uv run pytest engine/tests/test_cloud_run_deploy_scripts.py -q` -- **27 passed**, 0 failed
  (exceeds the plan's own "at least 20 passed" bar)
- `uv run ruff check scripts/deploy_cloud_run.py scripts/provision_cloud_run_db_role.py` -- clean
- Every acceptance-criteria grep from the plan (`--allow-unauthenticated`, `--min-instances=0`,
  `--env-vars-file=`, `IDX_RESTART_NONCE`, `IDX_MCP_OAUTH_KV_TABLE` in the test file,
  `token_urlsafe(32)`, `ALTER DEFAULT PRIVILEGES`, `--data-file=-`, `InsufficientPrivilege`,
  `mcp_oauth_kv_spike`, the SENTINEL test, and the negative check that no `print(password/dsn)`
  line exists) -- all pass as specified
- `uv run pytest -q` (full suite) surfaces exactly 3 pre-existing failures, none touching this
  plan's files -- logged to `deferred-items.md`, not fixed (out of scope per the executor's
  scope-boundary rule): two `test_phase9_coverage.py` tests failing on a missing
  `09-VALIDATION.md` in this worktree, and one `test_spike_idx_access.py` test whose fixture is
  sensitive to the current calendar date.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `ingress_argv`'s element order**

- **Found during:** Task 1, initial test run
- **Issue:** The plan's behavior spec requires `ingress_argv(cfg, "idx-data", "internal")` to
  END with `"--ingress=internal"`. My first draft appended `--quiet` after `--ingress=...` (to
  match deploy/restart/delete's own trailing `--quiet` convention), which failed the exact-match
  test.
- **Fix:** Reordered `ingress_argv` to place `--quiet` before `--ingress=<value>`, so the ingress
  flag is genuinely last, matching the plan's own asserted shape.
- **Files modified:** `scripts/deploy_cloud_run.py`
- **Commit:** 53e70a3

No other deviations -- both tasks otherwise executed exactly as specified in the plan.

## Known Stubs

None. Both scripts are fully implemented per the plan; nothing is stubbed pending a later plan.
`infra/cloud_run.json` itself does not exist yet (deliberately -- plan 14-05's job, once the real
GCP project number exists), so no live `gcloud`/Neon call was made by this plan; every behavior
is proven offline against a fixture config dict and fake connection/cursor objects.

## Threat Flags

None. This plan's own `<threat_model>` (T-14-14 through T-14-19) already covers every piece of
new surface these two scripts introduce -- no additional network endpoint, auth path, file
access pattern, or schema change at a trust boundary was added beyond what the plan anticipated.

## Self-Check: PASSED

- `scripts/deploy_cloud_run.py` -- FOUND
- `scripts/provision_cloud_run_db_role.py` -- FOUND
- `engine/tests/test_cloud_run_deploy_scripts.py` -- FOUND
- `.planning/phases/14-idx-data-to-cloud-run-read-only/deferred-items.md` -- FOUND
- Commit `53e70a3` -- FOUND in `git log --oneline --all`
- Commit `777db4e` -- FOUND in `git log --oneline --all`
