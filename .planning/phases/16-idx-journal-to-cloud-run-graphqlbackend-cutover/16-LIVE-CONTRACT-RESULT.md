# Phase 16 Live Contract Result (plan 16-08)

Run 2026-10-01 against the private scratch repo `Vegant12/vinn-journal-contract` ONLY (never `Vegant12/vinn`). Scratch PAT loaded from Secret Manager into one child process env; never printed or written.

Command (PAT omitted):

```
JOURNAL_CONTRACT_GITHUB_PAT=<from secret vinn-journal-contract-github-token> \
  uv run pytest engine/tests/test_journal_backend.py engine/tests/test_graphql_backend_live.py --run-live -q -s -rA
```

Reruns: none. All tests passed on the first live run (75 PASSED, 0 failed, 0 skipped). No backend or FakeGitHub change was needed.

## Contract suite over three params (same assertions)

| Tests | local | fake | graphql (real API) |
|-------|-------|------|--------------------|
| C1 read_head, C2 absent path, C3 commit lands, C4 identical-bytes no-op, C5 stale head conflicts, C6 delete, C7 read_file | PASS | PASS | PASS |
| C8 bad paths rejected (x4 paths) | PASS | PASS | PASS |
| R3 read_files, R4 list_dir blobs only, R6 last_commit_date Jakarta, R7 read paths validated (x3), R8 last_commit_oid | PASS | PASS | PASS |
| L1-L12, R1, R2, R5, dirty_paths (LocalCloneBackend-only) | PASS | n/a | n/a |

FakeGitHub shape corrections made to match the real API: none (the fake already matched on every contract assertion).

## Live-only proofs

| Test | Result | Evidence |
|------|--------|----------|
| test_live_two_writer_race | PASS | Round 1 decided it. Winner A landed `612d4df` from expected head `84c345c`; loser raised CASConflict "HEAD moved: expected <84c345c...>"; history shows winner token x1, loser token x0. |
| test_live_lost_response_resolves_once | PASS | First mutation response dropped (ReadTimeout after the server processed it). Commit returned `d6b39c3` (resolved as landed); token count in history n1 = 1; transport forwarded exactly 1 mutation (no resend, no duplicate). |
| test_live_blob_parity | PASS | Local `git_blob_sha` = remote blob oid = `5405655f1f14f6f0b20aa8dcddd9e1f77fbacbf9` (read after a 5 s settle); bytes round-trip equal ("Rp 1.000 -- u-umlaut" UTF-8 plus a trailing line). |
| test_live_multi_file_single_mutation | PASS | `[positions/AAAA.md, ledger/predictions.jsonl]` produced 1 mutation, 1 new commit (`2b71453`), and both files changed in it. |
| test_live_stale_after_external_commit | PASS | External commit moved head; commit with the old head raised CASConflict; token count 0, no new commit. |

Mutation budget: about 25 real mutations in total (contract graphql param seeds and commits, 2 racing, 1 lost-response, 1 parity, 1 multi-file, 1 external), all paced at 3.0 s except the 2 racing writers (approximate count; the run did not instrument a global counter).

Verdict: PASS
