---
phase: 14-idx-data-to-cloud-run-read-only
plan: 05
subsystem: infra
tags: [gcp, cloud-run, secret-manager, neon, iam, github-oauth]

# Dependency graph
requires:
  - phase: 14-03
    provides: scripts/deploy_cloud_run.py and scripts/provision_cloud_run_db_role.py (config schema, DB role provisioning)
provides:
  - "GCP project vinn-idx, billing-linked, with run/secretmanager/artifactregistry/cloudbuild/iam/billingbudgets APIs enabled"
  - "Least-privilege runtime service account vinn-mcp-runtime@vinn-idx.iam.gserviceaccount.com"
  - "80,000 IDR (~$5) budget alert at 50/90/100% thresholds"
  - "Neon idx_data_ro read-only role, mcp_oauth_kv/mcp_oauth_kv_spike tables, vinn-idx-data-postgres-dsn secret (--check PASS)"
  - "Five of seven required secrets created and IAM-scoped to the runtime SA (JWT signing keys + storage encryption keys for both service prefixes, plus the Postgres DSN)"
  - "infra/cloud_run.json with project_id/project_number/region/services (github_oauth_client_id still empty pending Task 2/3)"
affects: [14-06, 14-07, deploy-idx-data, oauth-spike-deploy]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "GCP resources created via gcloud CLI, never through console clicks, so the exact commands are reproducible"
    - "Secrets always piped stdin -> gcloud secrets create --data-file=-, never argv or a printed value"

key-files:
  created:
    - infra/cloud_run.json
  modified: []

key-decisions:
  - "Billing account 01E8E3-6C54F5-D6B9B6 is IDR-denominated, not USD -- budget-amount adjusted to 80000IDR (~$5) instead of the plan's literal 5USD, which GCP rejected as INVALID_ARGUMENT"
  - "Exactly one open billing account was found and it matched the operator-provided ID, so no checkpoint:decision was needed for step 2"
  - "Operator-confirmed GitHub identity vegant-enzy / 278754547 matched the value already recorded in infra/cloud_run.json's allowed_github_ids -- no change needed"
  - "gitleaks flagged both github_oauth_client_id values (public OAuth App identifiers, not secrets) as generic-api-key false positives -- added a scoped .gitleaks.toml allowlist entry rather than disabling the rule"

patterns-established: []

requirements-completed: [CLOUD-01, CLOUD-02, CLOUD-06]

# Metrics
duration: ~35min total (Task 1 ~25min prior run + Task 3 ~10min this run)
completed: 2026-09-27
---

# Phase 14 Plan 05: Cloud Foundation Summary

**GCP project vinn-idx is fully stood up: least-privilege runtime SA, $5 IDR-denominated budget alert, a read-only Neon role proven live, both GitHub OAuth Apps created, and all seven Secret Manager secrets created and IAM-scoped to the runtime SA -- infra/cloud_run.json is complete and committed.**

## Performance

- **Duration:** ~35 min total (Task 1 ~25 min in a prior run; Task 3 ~10 min this run, after the operator completed Task 2's human-only OAuth App creation)
- **Started:** 2026-09-26 (Task 1), resumed 2026-09-27 (Task 3, after Task 2's checkpoint)
- **Completed:** 2026-09-27
- **Tasks:** 3 of 3 completed
- **Files modified:** 2 (`infra/cloud_run.json`, `.gitleaks.toml`)

## Accomplishments
- Verified `gcloud auth list` shows an active account before proceeding -- did not trust the operator's word alone
- Created GCP project `vinn-idx` (project number `323878773208`), linked to the operator-confirmed billing account
- Enabled the six required APIs; created `vinn-mcp-runtime` service account with `roles/run.builder` granted to the compute SA for source deploys
- Created an 80,000 IDR (~$5) billing budget with 50/90/100% thresholds
- Provisioned the Neon `idx_data_ro` role, `mcp_oauth_kv`/`mcp_oauth_kv_spike` tables, and the `vinn-idx-data-postgres-dsn` secret; `--check` printed `PASS: idx_data_ro is read-only on VINN tables`
- Created and IAM-scoped the five generated secrets (JWT signing keys + storage encryption keys for both service prefixes, plus the Postgres DSN)
- Operator created both GitHub OAuth Apps (`VINN oauth-spike`, `VINN idx-data (production)`) manually in the GitHub web UI (no API exists for this) and piped both client secrets directly into Secret Manager as `vinn-spike-github-oauth-client-secret` / `vinn-idx-data-github-oauth-client-secret`
- Recorded both `github_oauth_client_id` values (`Ov23liZxoNqeO6vIwjJ3` for spike, `Ov23liNWdKArU2O7o15Y` for idx-data) into `infra/cloud_run.json`
- Confirmed the operator-reported GitHub identity (`vegant-enzy`, id `278754547`) matches the `allowed_github_ids` already recorded in `infra/cloud_run.json` -- no change required
- Granted the runtime SA `roles/secretmanager.secretAccessor` on the final two secrets (the GitHub OAuth client secrets)
- Verified all seven secrets exist, each with the runtime SA bound as `secretAccessor`
- Ran `gitleaks detect --config .gitleaks.toml` and found it flagged both `github_oauth_client_id` values as `generic-api-key` false positives (public OAuth App client IDs, not client secrets); added a scoped allowlist entry to `.gitleaks.toml` following the existing `security_id` allowlist convention, then confirmed a clean scan
- Committed `infra/cloud_run.json` (the plan's designated final commit) and, separately, the `.gitleaks.toml` fix

## Task Commits

1. **Task 1: Create the GCP project, IAM, budget, Neon role and generated secrets** - `34a337c` (infra)
2. **Task 2: Operator creates the two GitHub OAuth Apps** - human-only, no commit (GitHub UI + operator terminal); operator ran the exact `pbpaste | gcloud secrets create ...` commands the checkpoint specified
3. **Task 3: Record client IDs, grant access, verify inventory, commit** - `9250ee6` (infra: cloud_run.json client IDs), `19f082c` (chore: gitleaks allowlist fix, Rule 3 -- required for the plan's own "gitleaks must pass" acceptance criterion)

## Files Created/Modified
- `infra/cloud_run.json` - complete: project_id, project_number, region (us-west1), runtime_service_account, postgres_dsn_secret, db_role, both services with populated `github_oauth_client_id` and `allowed_github_ids`
- `.gitleaks.toml` - added an allowlist entry scoping out the two public `github_oauth_client_id` values from the `generic-api-key` rule

## Decisions Made
- Billing account `01E8E3-6C54F5-D6B9B6` is IDR-denominated. The plan's literal `--budget-amount=5USD` was rejected by GCP as `INVALID_ARGUMENT`; substituted `80000IDR` (~$5 at prevailing rates) to keep the budget's intent (a $5/mo guard against the $50 CLAUDE.md cap) while matching the account's actual currency.
- Exactly one open billing account existed and it matched the operator-supplied `01E8E3-6C54F5-D6B9B6`, so Task 1 step 2 proceeded without a `checkpoint:decision`.
- The operator's reported numeric GitHub id (`278754547`) matched the value already in `infra/cloud_run.json`'s `allowed_github_ids`, so no update to that field was needed (per Task 3 step 1's conditional).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Budget currency mismatch**
- **Found during:** Task 1, step 5 (budget creation)
- **Issue:** `gcloud billing budgets create --budget-amount=5USD` failed with `INVALID_ARGUMENT` because the billing account's currency is IDR, not USD.
- **Fix:** Re-ran with `--budget-amount=80000IDR` (billing account currency), same 50/90/100% thresholds.
- **Files modified:** none (GCP-side resource only)
- **Verification:** `gcloud billing budgets create` returned a created budget ID.
- **Committed in:** n/a (not a git-tracked change)

**2. [Rule 3 - Blocking issue] gitleaks flagged public OAuth client IDs as generic-api-key**
- **Found during:** Task 3, step 4 (pre-commit gitleaks run)
- **Issue:** The plan's own action step requires "Run gitleaks via the existing pre-commit hook; it must pass." Running `gitleaks detect --config .gitleaks.toml` against the committed `infra/cloud_run.json` found 2 leaks: both `github_oauth_client_id` values (`Ov23li...`) tripped the built-in `generic-api-key` rule on entropy/shape alone. These are GitHub OAuth App **client IDs** -- public identifiers GitHub itself exposes in every OAuth authorization URL, not client secrets, and the plan's own threat model (T-14-28/T-14-29) and acceptance criteria (`infra/cloud_run.json ... contains no secret`) explicitly treat client IDs as safe to commit.
- **Fix:** Added a new `[[allowlists]]` entry to `.gitleaks.toml`, scoped by `regexTarget = "line"` to the exact `"github_oauth_client_id": "Ov23..."` line shape and by `paths` to `infra/cloud_run.json` only -- following the same pattern already established for the `security_id` UUID allowlist. Re-ran `gitleaks detect --config .gitleaks.toml`: clean (`no leaks found`).
- **Files modified:** `.gitleaks.toml`
- **Verification:** `gitleaks detect --source . --config .gitleaks.toml --log-opts="-2"` returned `no leaks found` after the fix.
- **Committed in:** `19f082c`

---

**Total deviations:** 2 auto-fixed (1 Rule 1 - bug, 1 Rule 3 - blocking issue)
**Impact on plan:** Both necessary for the plan's stated acceptance criteria to actually hold (a working budget guard; a genuinely passing gitleaks gate). No scope creep -- no rule content was weakened, only a narrowly-scoped exemption for known-public, non-secret data added.

## Issues Encountered
None beyond the two documented deviations above.

## Ongoing-cost provisioning (flagged per instructions)

- **Budget alert itself has no cost** -- it is a monitoring guard, not a spend.
- **GCP project `vinn-idx` on the free tier**: Cloud Run, Secret Manager (6 free active versions -- this plan creates 7, so the 7th secret incurs Secret Manager's small per-version storage cost, a few cents/month at most), Artifact Registry, and Cloud Build are all within their free-tier allowances for this workload per the plan's own cost analysis (CLAUDE.md ¶6.2: "$0-5/mo"). No Cloud Run service has been deployed yet in this plan (that is a later plan in the phase), so there is no running compute yet.
- **Neon**: no new Neon project or plan tier change was made; only a role and two tables were added to the existing database.
- Nothing in this plan commits the project to spend beyond the $5 (80,000 IDR) budget alert threshold; the operator will see the standard 50/90/100% email alerts if actual Cloud Run/Secret Manager usage approaches that. Total provisioned infra remains well inside the CLAUDE.md $50/month cap.

## User Setup Required
None remaining. The operator already completed the one genuine human-only step (Task 2: creating the two GitHub OAuth Apps and piping their client secrets into Secret Manager), which this run's resume message confirmed.

## Next Phase Readiness
- The cloud foundation is complete: GCP project, billing, APIs, runtime SA, budget alert, Neon read-only role (`--check` PASS), all 7 secrets created and IAM-scoped to the runtime SA, and both GitHub OAuth Apps in place.
- `infra/cloud_run.json` is complete and committed -- ready for the next plan(s) in this phase to read it via `scripts/deploy_cloud_run.py` for the actual Cloud Run deploy.
- No blockers remain from this plan.

## Self-Check: PASSED
- `infra/cloud_run.json` exists and both `github_oauth_client_id` fields are non-empty: confirmed
- `.gitleaks.toml` exists with the new allowlist entry: confirmed
- Commit `9250ee6` exists in git log and modifies `infra/cloud_run.json`: confirmed
- Commit `19f082c` exists in git log and modifies `.gitleaks.toml`: confirmed
- `gcloud secrets list --project=vinn-idx` shows exactly 7 `vinn-` prefixed secrets, each with the runtime SA bound as `secretAccessor`: confirmed
- `gitleaks detect --config .gitleaks.toml` returns `no leaks found`: confirmed

---
*Phase: 14-idx-data-to-cloud-run-read-only*
*Completed: 2026-09-27 -- all 3 tasks complete*
