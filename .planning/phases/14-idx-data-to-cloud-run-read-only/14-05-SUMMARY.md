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

patterns-established: []

requirements-completed: []  # partial plan -- CLOUD-01/02/06 not yet fully satisfied; Task 2/3 remain

# Metrics
duration: ~25min (Task 1 only; plan not yet complete)
completed: 2026-09-26
---

# Phase 14 Plan 05: Cloud Foundation (Task 1 of 3) Summary

**GCP project vinn-idx stood up with a least-privilege runtime SA, a $5 IDR-denominated budget alert, a read-only Neon role proven live, and 5 of 7 Secret Manager secrets created and access-scoped -- blocked on the GitHub OAuth App human-only gate before Task 2/3 can complete.**

## Performance

- **Duration:** ~25 min (Task 1 only)
- **Started:** 2026-09-26 (continuation of a prior run that stopped at the gcloud auth gate)
- **Completed:** Task 1 only; Task 2 (human-only) and Task 3 (auto) remain
- **Tasks:** 1 of 3 completed
- **Files modified:** 1 (infra/cloud_run.json)

## Accomplishments
- Verified `gcloud auth list` shows an active account (`hovegant12@gmail.com`) before proceeding -- did not trust the operator's word alone
- Created GCP project `vinn-idx` (project number `323878773208`), linked to the operator-confirmed billing account
- Enabled the six required APIs; created `vinn-mcp-runtime` service account with `roles/run.builder` granted to the compute SA for source deploys
- Created an 80,000 IDR (~$5) billing budget with 50/90/100% thresholds
- Wrote `infra/cloud_run.json` per the 14-03 schema (both services present, `github_oauth_client_id` still `""`)
- Provisioned the Neon `idx_data_ro` role, `mcp_oauth_kv`/`mcp_oauth_kv_spike` tables, and the `vinn-idx-data-postgres-dsn` secret; `--check` printed `PASS: idx_data_ro is read-only on VINN tables`
- Created and IAM-scoped 5 of the 7 required secrets (all but the two GitHub OAuth client secrets, which require the OAuth Apps to exist first)

## Task Commits

1. **Task 1: Create the GCP project, IAM, budget, Neon role and generated secrets** - `34a337c` (infra)

Task 2 and Task 3 not yet executed -- see Checkpoint below.

## Files Created/Modified
- `infra/cloud_run.json` - project_id, project_number, region (us-west1), runtime_service_account, postgres_dsn_secret, db_role, both services with empty `github_oauth_client_id` pending Task 2/3

## Decisions Made
- Billing account `01E8E3-6C54F5-D6B9B6` is IDR-denominated. The plan's literal `--budget-amount=5USD` was rejected by GCP as `INVALID_ARGUMENT`; substituted `80000IDR` (~$5 at prevailing rates) to keep the budget's intent (a $5/mo guard against the $50 CLAUDE.md cap) while matching the account's actual currency.
- Exactly one open billing account existed and it matched the operator-supplied `01E8E3-6C54F5-D6B9B6`, so Task 1 step 2 proceeded without a `checkpoint:decision`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Budget currency mismatch**
- **Found during:** Task 1, step 5 (budget creation)
- **Issue:** `gcloud billing budgets create --budget-amount=5USD` failed with `INVALID_ARGUMENT` because the billing account's currency is IDR, not USD.
- **Fix:** Re-ran with `--budget-amount=80000IDR` (billing account currency), same 50/90/100% thresholds.
- **Files modified:** none (GCP-side resource only)
- **Verification:** `gcloud billing budgets create` returned a created budget ID.
- **Committed in:** n/a (not a git-tracked change)

---

**Total deviations:** 1 auto-fixed (Rule 1 - bug)
**Impact on plan:** Necessary for the budget guard to exist at all; no scope creep. The $5/mo intent from CLAUDE.md's $50 budget cap is preserved.

## Issues Encountered
None beyond the documented deviation above.

## Ongoing-cost provisioning (flagged per instructions)

- **Budget alert itself has no cost** -- it is a monitoring guard, not a spend.
- **GCP project `vinn-idx` on the free tier**: Cloud Run, Secret Manager (6 free active versions -- this plan creates 7, so the 7th secret will incur Secret Manager's small per-version storage cost, a few cents/month at most), Artifact Registry, and Cloud Build are all within their free-tier allowances for this workload per the plan's own cost analysis (CLAUDE.md ¶6.2: "$0-5/mo"). No Cloud Run service has been deployed yet in this plan (that is a later plan in the phase), so there is no running compute yet.
- **Neon**: no new Neon project or plan tier change was made; only a role and two tables were added to the existing database.
- Nothing in this plan alone commits the project to spend beyond the $5 budget alert threshold; the operator will see the standard 50/90/100% email alerts if actual Cloud Run/Secret Manager usage approaches that.

## User Setup Required

**This plan is blocked on a genuine human-only step -- GitHub has no API for creating OAuth Apps.** See the Checkpoint section below for exact instructions. Nothing else in this plan requires manual dashboard configuration beyond what is already documented in the plan frontmatter's `user_setup` block (the `gcloud auth login` step, already completed this run).

## Next Phase Readiness
- Task 1's GCP/Neon/secrets foundation is live and verified (`--check` PASS, 5/7 secrets present and IAM-scoped).
- Task 2 (human-only, GitHub OAuth App creation) must be completed by the operator before Task 3 can record client IDs, grant the final two secret IAM bindings, and commit the completed `infra/cloud_run.json`.
- No blockers on the GCP/Neon side; the only blocker is the GitHub UI step.

---
*Phase: 14-idx-data-to-cloud-run-read-only*
*Completed: Task 1 only, 2026-09-26 -- plan continues after operator completes Task 2*
