---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 06
subsystem: journal
tags: [graphql, github, cas, idempotency, httpx, testing]
requires: [16-01, 16-02, 16-05]
provides:
  - GraphQLBackend (full extended JournalBackend Protocol, no clone)
  - FakeGitHub in-memory test double
  - Settings.journal_github_repo / journal_github_branch
affects: [16-07, 16-08, 16-09, 16-10, 16-11]
tech-stack:
  added: []
  patterns: [variable-bound GraphQL, pre-diff no-op, idem-token history resolution, httpx.MockTransport fake]
key-files:
  created:
    - engine/journal/graphql_backend.py
    - engine/tests/fake_github.py
    - engine/tests/test_graphql_backend.py
  modified:
    - engine/config.py
key-decisions:
  - "5xx on the mutation is classified ambiguous (resolved via history), not error"
  - "History unreadable during ambiguous resolution raises AmbiguousCommitOutcome, not BackendUnavailable"
requirements-completed: [JRNL-11, JRNL-12]
duration: ~45m
completed: 2026-10-01
---

# Phase 16 Plan 06: GraphQLBackend Summary

GraphQLBackend implements the whole extended JournalBackend Protocol over GitHub GraphQL (one `createCommitOnBranch` per attempt, `expectedHeadOid` CAS, `[idem:<uuid4>]` lost-response resolution, pre-diff no-ops), proven offline against a new in-memory FakeGitHub.

## Tasks

| Task | Commit | Notes |
|------|--------|-------|
| 1 Settings + FakeGitHub | be03593 | journal repo/branch fields; fake with drop/fail/rate-limit/truncate knobs, `push_external` |
| 2 + 3 Reads and commit | 252b2c5 | Committed together: the test file covers both and the commit tests would fail on a reads-only module |

## Verification

- `pytest engine/tests/test_graphql_backend.py engine/tests/test_spike_graphql_cas.py engine/tests/test_journal_backend.py`: all pass (spike tests untouched).
- `ruff check` and `mypy` clean on the four touched files. Repo-wide mypy (378 pre-existing errors) and full pytest suite not run, per instructions.
- Acceptance greps: six `query Journal*` operations present (ReadFiles is index-generated in an f-string), single `mutation JournalCommit`, `require_idem_token(` and `application/vnd.github.raw+json` present, no path interpolated into query text, no import from `scripts`.
- No live GitHub calls or credentials used.

## Deviations from Plan

**1. [Rule 2 - Correctness] 5xx treated as ambiguous.** A 502/504 from GitHub on the mutation may mean the commit landed; plan's classifier would call it "error". `classify_outcome` returns "ambiguous" for >=500 so history resolution decides. Same file, commit 252b2c5.

**2. [Rule 2] History read failure during resolution raises AmbiguousCommitOutcome** (not BackendUnavailable), because callers may treat BackendUnavailable as "nothing written, safe to retry", which is false when the outcome is unknown.

**3. Reads use tenacity; the mutation rate-limit loop is manual** because it shares a loop with ambiguous/resend handling. Behavior is as specified (honors Retry-After, max 3 retries, then BackendUnavailable).

**4. Tasks 2 and 3 share one commit** (see table).

## Known Stubs

None.

## Threat Flags

None beyond the plan's threat model (T-16-24..30 all mitigated and tested).

## Self-Check: PASSED
