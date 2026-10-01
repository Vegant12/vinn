---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 01
subsystem: journal
tags: [github-graphql, probes, secret-manager, createCommitOnBranch]
requires: []
provides:
  - "Live verdicts for research assumptions A1-A9 (16-PROBE-RESULT.md)"
  - "Private scratch repo Vegant12/vinn-journal-contract"
  - "Secret Manager secrets vinn-idx-journal-github-token and vinn-journal-contract-github-token"
affects: [16-05, 16-06, 16-07, 16-08, 16-12]
tech-stack:
  added: []
  patterns: ["GraphQL variables-only queries", "PAT only via env from gcloud secrets"]
key-files:
  created:
    - scripts/probe_graphql_journal.py
    - .planning/phases/16-idx-journal-to-cloud-run-graphqlbackend-cutover/16-PROBE-RESULT.md
    - .planning/phases/16-idx-journal-to-cloud-run-graphqlbackend-cutover/16-probe-log.jsonl
  modified: []
key-decisions:
  - "A1: GitHub ACCEPTS no-op commits; backend must pre-diff and skip"
  - "Blob.text truncates at 512,000 chars; REST raw-blob fallback is mandatory when isTruncated"
  - "Read the [idem:] token from GraphQL message, not messageHeadline (truncated to 70 chars)"
  - "committedDate is UTC (Z); convert to Asia/Jakarta explicitly"
metrics:
  completed: 2026-10-01
---

# Phase 16 Plan 01: Live GraphQL probes Summary

Live probes settled every GitHub behavior the GraphQLBackend design assumed, and both fine-grained PATs now live only in Secret Manager (both expire 2027-09-30).

## Results

All of A1, A2, A3, A5, A6 (scratch and production), A8, A9 produced live evidence; A7 recorded as unprotected. Full table in `16-PROBE-RESULT.md`. Key design consequences:

- A1: no-op `createCommitOnBranch` succeeds with an identical tree, so the backend must pre-diff.
- A2: one Tree-entries query returns all blob texts in a directory.
- A3: `Blob.text` truncated at 512,000 chars for a 3 MiB file; REST raw fallback returned all bytes.
- A5: local git-blob sha1 equals the GraphQL oid; text round-trips byte-exact.
- A6: `viewerPermission=ADMIN` for both PATs; production probe sent 0 mutations.
- A7: branch protection/rulesets return 403 (plan limitation), so nothing blocks API commits. The repo must stay private.
- A8: `committedDate` is UTC.
- A9: commits are GitHub-signed (web-flow), author is the PAT owner.
- Headline: `messageHeadline` truncates to 70 chars while the full 220-char message is intact.

No blockers for cutover.

## Task Commits

1. Task 1: probe harness - a72b264 (scratch repo created and seeded by operator)
2. Task 2: PATs stored by operator (checkpoint, no commit)
3. Task 3: probe run + results - see final commit below

## Deviations from Plan

- **[Rule 3 - Blocking]** First probe run returned NOT_FOUND because the operator's PATs lacked repository selection. Operator fixed the PATs; probes were re-run and the failed log discarded.
- **[Rule 1 - Bug]** Final HEAD read in `main()` crashed when the repo was invisible; wrapped in try/except.
- Scratch repo creation and seeding were done by the operator (gh account mismatch in the executor session), not by the executor.
- PATs were passed to the probe via a scratchpad wrapper script that reads Secret Manager into the child environment only (the harness refused the inline form).

## Known Stubs

None.

## Threat Flags

None. Token-leak grep: no token material in `16-probe-log.jsonl`, `16-PROBE-RESULT.md` or this file (matches elsewhere in the phase dir are only the grep patterns quoted in plan text).

## Self-Check: PASSED
