---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 13
subsystem: infra
tags: [cloud-run, cutover, graphql-backend, rollback]
requires: [16-12]
provides:
  - idx-journal live on Cloud Run with the real allowlist (135119143), revision idx-journal-00003-9h5
  - production write proof via GraphQLBackend with idempotency tokens, net-zero
  - rollback (ingress internal/all) drilled
key-files:
  modified: [RUNBOOK.md, infra/SECRETS.md]
requirements: [JRNL-11, JRNL-12]
completed: 2026-10-02
---

# Phase 16 Plan 13: Live cutover Summary

idx-journal now authorizes only the operator's GitHub id, a remote connector wrote and reverted a BBCA probe on production main through Cloud Run GraphQLBackend (net-zero, idem tokens in both headlines), and the ingress rollback was drilled.

## Tasks

| Task | Result |
|---|---|
| 1 Replace deny-all with real allowlist | Live action. Deny-all `idx-journal-00002-zj4` replaced by `idx-journal-00003-9h5`; env IDX_MCP_ALLOWED_GITHUB_IDS="135119143"; gate PASS; no-plaintext-secrets PASS; "Application startup complete." logged. Pre-cutover head 2e03bba47a168d177a2adf50e13b79cc548f4fe7 (git ls-remote and gh api agreed). |
| 2 Operator write pair | Operator replied "cutover verified". Verified from git: 58073e9 (idem:1c75e03a-f212-453e-ba3e-c0b71231c4cf) and d013c19 (idem:62b78485-8282-472a-9329-7db1941de917); each token once; BBCA diff vs pre-cutover empty; author Vegant12. Stale-token refusal: operator confirmed refused; no third commit landed (verified from git). Refusal wording not captured. |
| 3 Rollback drill, evidence, SECRETS dates | See below. Commit recorded in the docs commit for this plan. |

## Evidence

- Mac fast-forward (D-09): local main carried 146 unpushed planning commits, so it had diverged from origin/main and LocalCloneBackend correctly raised `JournalDiverged`. Operator chose to merge origin/main into local main (nothing pushed). After the merge, `read_head` printed local HEAD 2afd537 (contains d013c19) and no longer refuses; `check_journal` printed `True []`; BBCA identical to pre-cutover.
- Rollback drill (UTC): ingress internal 03:45:02; `verify_oauth_gate --expect-unreachable` PASS (404); during the outage `check_journal` printed `True []` and `engine/tests/test_idx_journal_server_startup.py` passed; ingress all 03:45:43; normal gate PASS (401); ingress confirmed `all` 03:46:22.
- SECRETS.md: the four "set in 16-12" placeholders replaced with concrete dates (created 2026-10-01 per Secret Manager createTime; rotate-by 2027-10-01). The PAT expiry date is an assumption of one year from creation, not read from GitHub.

## Success criteria (ROADMAP Phase 16)

- SC #1 (tools run on Cloud Run via GraphQLBackend): production write pair 58073e9/d013c19 made from the remote connector.
- SC #2 (tokens in every commit): both headlines carry distinct `[idem:<uuid4>]` tokens, each once in history.
- SC #3 (race / lost-response safety): proven live on the scratch repo in 16-08 (16-LIVE-CONTRACT-RESULT.md) and offline in 16-10; stale-token refusal observed on production (operator confirmed, no commit landed).
- SC #4: Not triggered: Phase 13 spike verdict PASS (13-CAS-SPIKE-RESULT.md, 2026-09-15); the named fallback was deliberately not shipped (16-CONTEXT Operator amendments).

## Deviations from Plan

**1. [Operational] Mac clone diverged** - local main had 146 unpushed commits, so the Task 2 fast-forward check failed with JournalDiverged. Resolved by operator decision (merge, no push). Not a Cloud Run defect. Note: journal commits made on the Mac stay unpushed-ahead until the operator pushes planning history.

**2. Limited operator evidence** - the three tool outcomes were not pasted; verified from git instead. Refusal wording not recorded.

## Self-Check: PASSED
Live checks above executed; ingress is `all`.
