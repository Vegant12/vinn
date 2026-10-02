---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
verified: 2026-10-02T00:00:00Z
status: passed
score: 4/4 must-haves verified
overrides_applied: 0
re_verification: false
---

# Phase 16: idx-journal to Cloud Run (GraphQLBackend cutover) Verification Report

**Phase Goal:** The write-capable journal server moves to Cloud Run using the CAS design Phase 13 proved (or the documented fallback if the spike failed).
**Status:** passed
**Re-verification:** No, initial verification

## Observable Truths (ROADMAP success criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | GraphQLBackend implements JournalBackend; the four write tools run on Cloud Run via it with no disk or clone | VERIFIED | `engine/journal/graphql_backend.py` exists (createCommitOnBranch with `expectedHeadOid`). The write tools in `mcp_servers/idx_journal/tools/writes.py` go through a single `backend.commit` doorway. No REPO_ROOT or subprocess use in the tools. Live: `gcloud run services describe idx-journal` shows revision idx-journal-00003-9h5 with IDX_MCP_TRANSPORT=http, IDX_GITHUB_TOKEN as a secret reference, and allowlist 135119143. Origin/main commits 58073e9 and d013c19 are authored by Vegant12 and touch only positions/BBCA.md. |
| 2 | Every commit carries a caller-generated idempotency token | VERIFIED | Both live commits carry `[idem:<uuid4>]` (1c75e03a..., 62b78485...), distinct. `engine/journal/message.py` has `require_idem_token`. The live contract suite showed token count 1 after a lost response and 0 for a loser. See WR-01 below for a spoofing edge case. |
| 3 | A multi-file transaction commits as one mutation or none | VERIFIED | `commit_decision` calls `backend.commit` once (writes.py ~885). Live scratch-repo test `test_live_multi_file_single_mutation` showed 1 mutation and 1 commit containing both files (16-LIVE-CONTRACT-RESULT.md). |
| 4 | Fallback only if the spike failed | VERIFIED (N/A) | Phase 13 spike verdict PASS (per 16-13-SUMMARY), so the fallback is correctly not triggered. The decision is recorded in 16-CONTEXT and 16-13-SUMMARY. |

**Score:** 4/4

## Independent cross-checks performed

- `gcloud run services describe idx-journal` (read-only): service live, latest ready revision 00003-9h5. Secrets are references only (DSN, OAuth secret, JWT key, storage key, GitHub token). maxScale 1.
- `gh api repos/Vegant12/vinn/commits/main` and `git log origin/main` agree: head d013c19, revert of 58073e9 (net-zero BBCA change).
- Local pytest (journal backend, graphql backend, writes, http backend, server startup, auth): all passed.
- Live contract result (75 passed against the scratch repo), the rollback drill and the OAuth deny-all proofs are taken from the SUMMARY and RESULT documents. I did not independently re-run them, since they would mutate live state.

## Requirements Coverage

| Requirement | Source Plans | Status | Evidence |
|-------------|--------------|--------|----------|
| JRNL-11 (GraphQLBackend plus idempotency token in every commit) | 16-01..13 (all those that declare it) | SATISFIED | See SC 1 and 2 |
| JRNL-12 (multi-file transaction as one mutation) | 16-01, 02, 06, 08, 10, 11, 13 | SATISFIED | See SC 3 |

No orphaned requirements: REQUIREMENTS.md maps only JRNL-11 and JRNL-12 to Phase 16, and both are claimed by plans.

**Documentation drift (not a code gap):** `.planning/REQUIREMENTS.md` still shows JRNL-11 and JRNL-12 as `[ ]` unchecked and the traceability row as "Pending" (lines 25, 26, 171). The orchestrator should tick them and set the row to Complete.

## Code review warnings (16-REVIEW.md, 0 critical / 5 warnings, advisory)

None undermines a success criterion in the normal path. All concern ambiguous-outcome edge cases:

- WR-01 (idem token spoofable via caller text in the headline): weakens SC 2 only under prompt injection. Normal commits are unaffected.
- WR-02 and WR-03 (second ambiguous outcome reports "nothing written"; a rejected resend can mask a landed first attempt, which could duplicate an append): these narrow the SC 3 "or none" guarantee in a double-fault case. A single mutation is still atomic.
- WR-04 (aggregate backoff can exceed the 300 s request timeout) and WR-05 (HTTP 200 with errors is treated as definitive): operational hardening.

Recommend a follow-up hardening plan for WR-01 through WR-03. These are not blockers.

## Anti-Patterns

No blocker stubs found in the verified paths. Code review items are listed above.

## Notes and minor evidence limits

- The stale-token refusal on production was confirmed by the operator, but the refusal wording was not captured, and no third commit landed (verified from git).
- The PAT expiry date in SECRETS.md is assumed to be one year, not read from GitHub.
- The 147 unpushed local planning commits are by design and are not a gap.

## Human Verification Required

None outstanding. The operator's "cutover verified" is already recorded.

---

_Verified: 2026-10-02_
_Verifier: Claude (gsd-verifier)_
