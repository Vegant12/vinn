---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
plan: 08
subsystem: testing
tags: [github-graphql, contract-tests, cas, idempotency, live-tests]
requires:
  - phase: 16-06
    provides: GraphQLBackend, FakeGitHub
provides:
  - "--run-live option and `live` marker"
  - "Backend contract suite parametrized over local, fake and graphql (real API)"
  - "Live proofs: two-writer race, lost response, blob parity, multi-file single mutation, stale head"
  - "16-LIVE-CONTRACT-RESULT.md (Verdict: PASS) gating plan 16-12"
affects: [16-12]
tech-stack:
  added: []
  patterns: ["OriginView protocol: assert on what landed via an independent reader, not the backend under test"]
key-files:
  created:
    - engine/tests/test_graphql_backend_live.py
    - .planning/phases/16-idx-journal-to-cloud-run-graphqlbackend-cutover/16-LIVE-CONTRACT-RESULT.md
  modified:
    - pyproject.toml
    - engine/tests/conftest.py
    - engine/tests/test_journal_backend.py
key-decisions:
  - "The `local` fixture builds its own LocalCloneBackend instead of unpacking backend_factory, so L-tests are not tripled across fake/graphql params"
  - "Contract tests that need a directory (R4, R6) write under contract/ in the scratch repo so leftovers from earlier probes (positions/AAAA.md, BBBB.md) cannot pollute exact-list assertions"
patterns-established:
  - "OriginView (tip/log/file/count_with/push_external/pace/pin_next_commit_date) with Local, Fake and GitHub implementations"
requirements-completed: [JRNL-11, JRNL-12]
duration: ~1h
completed: 2026-10-01
---

# Phase 16 Plan 08: Live contract proof of GraphQLBackend Summary

The same C1-C8 and R3/R4/R6/R7/R8 contract tests now pass on local, FakeGitHub and the real GitHub API, and five live-only tests prove CAS race rejection, lost-response resolution, blob-oid parity, single-mutation multi-file commits and stale-head conflicts against `Vegant12/vinn-journal-contract`.

## Tasks

1. **Marker, --run-live, three-param contract suite** - `d8c5f92`
2. **Live-only proofs, live run, recorded result** - `3c59da6`

## Live result (see 16-LIVE-CONTRACT-RESULT.md)

- 75 tests PASSED on the first live run (70 contract incl. L-tests, 5 live), 0 failed, 0 skipped, no reruns.
- Race decided in round 1; lost response: token count 1, exactly 1 mutation forwarded; blob oid parity local == remote; multi-file: 1 mutation, 1 commit, 2 files.
- After a lint-only refactor of the race thread helper (module-level function, B023), the live race test was re-run and passed again (round 1).
- Default suite offline: live tests skip (5 live + graphql params skipped; local and fake params pass).

## Deviations from Plan

**1. [Rule 3 - Blocking] `local` fixture independent of `backend_factory`.** The plan asked `local` to unpack `backend_factory`; that would run every L-test three times. It builds its own local pair instead. Bodies of L-tests are unchanged.

**2. [Rule 1 - Test correctness] R4/R6 write under `contract/`** instead of `positions/`, because the scratch repo already contains `positions/AAAA.md` and `BBBB.md` from the 16-01 probe. R6 additionally pins the commit date on local (GIT_COMMITTER_DATE) and fake (`next_committed_date`) and accepts today in Jakarta on live.

**3. Mutation count is approximate (about 25), not instrumented globally.**

**4. Plan grep gate for PAT material.** `grep -rE "github_pat_|ghp_"` over `engine/tests/` and the planning dir matches only pre-existing fake test strings (`ghp_TESTSECRET`, `ghp_ABC123` in test_graphql_backend.py and test_spike_graphql_cas.py) and plan/validation documents quoting the pattern. No real token material exists; none appears in files created by this plan.

**5. mypy/ruff** were run on the files touched only (repo-wide results have unrelated pre-existing failures); both are clean for those files.

No FakeGitHub or backend changes were needed.

## Known Stubs

None.

## Threat Flags

None. Live tests refuse `Vegant12/vinn` (assert in `live_credentials`) and read the PAT only from process env.

## Self-Check: PASSED

Files exist (test_graphql_backend_live.py, 16-LIVE-CONTRACT-RESULT.md); commits d8c5f92 and 3c59da6 present.
