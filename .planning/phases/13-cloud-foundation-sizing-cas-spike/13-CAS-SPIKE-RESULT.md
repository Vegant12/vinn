# Phase 13 CAS Spike Result

**Date:** 2026-09-15
**Requirements:** JRNL-10, JRNL-13
**Scratch repo:** Vegant12/vinn-cas-spike (private, deleted 2026-09-15)
**Verdict:** PASS

## What was actually tested

Three scenarios ran once each against the real GitHub GraphQL API and a real disposable
private repository, never a mocked client: an uncontended baseline write, a deliberately
injected lost-response (the client never learns whether its own mutation landed), and a
genuine two-writer race over the same `expectedHeadOid`. "A commit landed" was explicitly
not the bar for any of the three — every outcome below was independently re-derived from
`gh api repos/Vegant12/vinn-cas-spike/commits`, never from the HTTP response body the
script happened to receive.

## Evidence

| Scenario | Exit code | Result | Git history excerpt | Notes |
|---|---|---|---|---|
| baseline | 0 | pass | `{"sha":"6cf16a7","message":"spike: baseline write [idem:a4e16662-d984-43d1-ae6f-aa6f42d0155e]"}` | Idempotency token `a4e16662-...` present in exactly one commit on the first re-read. Uncontended write, single attempt. |
| lost-response | 0 | pass | `{"sha":"4b4ad11","message":"spike: lost-response write [idem:a158f084-a992-45db-8737-92f4ee4825b7]"}` | Injection mode **`timeout`** produced the ambiguous outcome on attempt 1 of `INJECTION_ATTEMPTS_MAX=3` — no escalation to `tcp-proxy` was needed. `commits_with_token` was `1` on the first re-read and `1` again on the second re-read 5s later (stable), which is the pass condition. |
| two-writer-race | 0 (on the corrected re-run — see rationale below) | pass | Round 1: `{"sha":"935cb89","message":"spike: race writer B [idem:e86bed50-...]"}` present; writer A's idem token `ff36c259-...` is absent from history entirely. | Loser's parsed error class: **`stale_head`**. Winner (B) commits_with_token=1, loser (A) commits_with_token=0, confirmed on a fresh re-read after the race resolved. Zero rounds were discarded as `rate_limited` in the counted run. |

## Mutation budget

**6 mutations issued out of `MAX_MUTATIONS_TOTAL = 20`:**
- baseline: 1
- lost-response: 1 (timeout mode only; no tcp-proxy escalation)
- two-writer-race: 4 total across two attempted rounds (2 mutations per round: writer A + writer B) — see Verdict rationale for why two rounds were run

**Total wall clock for scenario execution:** ~4 minutes 14 seconds (2026-09-15 02:22:23Z to
02:26:37Z), well inside the plan's 2-hour timebox. (A separate, much longer pause occurred
between Task 1's repo creation on 2026-09-14 and Task 3's scenario runs on 2026-09-15 while
the operator minted the Task 2 fine-grained PAT in a browser — that pause is checkpoint
wait time, not spike execution time, and is excluded from the timebox accounting.)

## Verdict rationale

**JRNL-10** (does a lost-response outcome resolve correctly by re-reading real git history
rather than blind retry) is decided by the lost-response evidence row above: a genuinely
ambiguous outcome was produced (client-side timeout against a deliberately oversized
12-file payload, confirmed via `classify_outcome` returning `"ambiguous"` on attempt 1),
and the resolution protocol — re-read history, count commits carrying the caller's own
idempotency token, re-read again 5 seconds later to rule out replica lag — found the token
present exactly once, stably, across both re-reads. This is a genuine PASS, not an
assumption that the API's later 200 OK meant anything.

**JRNL-13** (does a genuine concurrent race produce exactly one winner and one rejection
correctly classified `stale_head`, distinguished from a rate-limit rejection) is decided by
the two-writer-race evidence row above, but only after a harness bug was fixed mid-task.
The **first** race round genuinely exercised the API correctly — two threads released from
a shared `threading.Barrier` both attempted `createCommitOnBranch` with the same
`expectedHeadOid` — and GitHub's real behavior was exactly what JRNL-13 requires: writer B
committed (`609afa4`), writer A was rejected with a `FORBIDDEN` GraphQL error whose message
was `"is at 609afa4972860502ef241e390a19784395aa47ac but expected
4b4ad11a361916004cc2ce66d3ef034457ca7de2"` — a textbook stale-head rejection. But
`classify_graphql_error()` (built in plan 13-02) only recognized the *reverse* phrasing
(`"expected X but got Y"`) plus a small set of literal markers, none of which matched
GitHub's actual production wording. The rejection was misclassified as `"other"`, and the
scenario correctly refused to call an unrecognized error class a JRNL-13 pass (`detail:
"loser A rejected with class 'other', not stale_head"`) rather than assuming. This is
itself informative: `createCommitOnBranch` has no production prior art, and this is the
first empirical evidence of its actual conflict-error wording. The fix was one line — add
`"but expected"` to `classify_graphql_error`'s `stale_markers` — verified against the
existing 26-test suite in `engine/tests/test_spike_graphql_cas.py` (all passing, unchanged
behavior on every other input), then the race was re-run once more (round 1 again, a fresh
`expectedHeadOid` read): writer B committed (`935cb89`), writer A was rejected with the
identical message shape, now correctly classified `stale_head`, and history re-read
confirmed winner=1/loser=0. JRNL-13 is PASS on real, reproduced evidence — the bug was in
the spike's own classifier, not in GitHub's conflict semantics, which behaved exactly as
`expectedHeadOid`-based CAS requires.

## Consequence for Phase 16

Both scenarios that matter — a lost-response resolved by git-history re-read, and a
genuine two-writer race rejected by real optimistic-concurrency semantics classified
correctly as `stale_head` — passed against the real GitHub GraphQL API. The
`GraphQLBackend` design in `.planning/research/ARCHITECTURE.md` is **viable**, and Phase 16
may cut `idx-journal`'s write path over to `createCommitOnBranch` + `expectedHeadOid`,
subject to Phase 15 (the Mac's own commit paths adopting CAS before the cutover) landing
first. One production hardening item this spike surfaces directly: `idx-journal`'s own
conflict classifier must recognize GitHub's real error wording
(`"is at {oid} but expected {oid}"`), not an assumed or documented phrasing — carry the
corrected `classify_graphql_error` logic (or an equivalent, more permissive pattern such as
a regex over `is at (\S+) but expected (\S+)`) forward into the production implementation
rather than re-deriving it from documentation alone.

## Scratch repo deletion

**Deletion path:** The scripted teardown (`uv run python scripts/spike_graphql_cas.py
--teardown --repo-name vinn-cas-spike`, which shells out to `gh repo delete ... --yes`)
failed on its first invocation at 2026-09-15T02:28:02Z with `HTTP 403: Must have admin
rights to Repository... This API operation needs the "delete_repo" scope.` The operator's
authenticated classic `gh` token held only `gist`, `read:org`, `repo`, `workflow` at that
point — not `delete_repo`. This was a genuine authentication gate: refreshing the token's
OAuth scope requires an interactive browser-based device-flow approval, which the
executor's own tool-use permission system correctly declined to attempt unattended. This
was handed back to the operator as a checkpoint rather than worked around (e.g., the
narrowly-scoped `SPIKE_GITHUB_PAT`, which carries only Contents:Read-and-write on the
single scratch repo, was never used or considered for this — it has no admin permission
and using it for repo administration would have violated the plan's least-privilege
intent).

The operator resolved this and reported "approved." A post-resolution `gh auth status`
check shows the account's classic token now carries `delete_repo` in its scope list
(`'delete_repo', 'gist', 'read:org', 'repo', 'workflow'`), which it did not carry
previously — indicating the operator ran `gh auth refresh -h github.com -s delete_repo`
(one of the two paths offered) rather than deleting purely through the browser UI without
a scope change. Whether the actual deletion API call that followed was `gh repo delete` or
a manual browser click cannot be distinguished from here with certainty; the scope
evidence points to the CLI-refresh path.

**Verification (post-deletion), run 2026-09-15T02:47:19Z:**
```
$ gh repo view Vegant12/vinn-cas-spike
GraphQL: Could not resolve to a Repository with the name 'Vegant12/vinn-cas-spike'. (repository)
$ echo $?
1
```
The repo no longer resolves. T-13-22 (leftover scratch repo hygiene) is closed.
