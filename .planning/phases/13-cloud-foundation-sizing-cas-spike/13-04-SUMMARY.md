---
phase: 13-cloud-foundation-sizing-cas-spike
plan: 04
subsystem: journal-cas-spike
tags: [github-graphql, createCommitOnBranch, expectedHeadOid, gitleaks, spike]
requires:
  - 13-02 (scripts/spike_graphql_cas.py, its scenario functions and classifier)
provides:
  - "13-CAS-SPIKE-RESULT.md: dated PASS verdict for JRNL-10 and JRNL-13, with real-API evidence"
  - "13-cas-spike-log.jsonl: committed, redacted per-attempt evidence log"
  - "RUNBOOK.md Phase 13 CAS spike verdict section"
  - "a corrected classify_graphql_error() that recognizes GitHub's actual stale-head error wording"
affects:
  - Phase 16 (idx-journal write-path cutover to GraphQLBackend is now unblocked, pending Phase 15)
tech-stack:
  added: []
  patterns:
    - "GraphQL CAS: createCommitOnBranch + expectedHeadOid, conflict resolved by re-reading real git history via a separate query, never by trusting the mutation's own HTTP response"
    - "gitleaks allowlist entries scoped to (regex shape, file path) pairs rather than blanket path exemptions, to preserve detection of an actual leaked secret in the same file"
key-files:
  created:
    - .planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md
    - .planning/phases/13-cloud-foundation-sizing-cas-spike/13-cas-spike-log.jsonl
  modified:
    - scripts/spike_graphql_cas.py (one-line fix to classify_graphql_error's stale_markers)
    - RUNBOOK.md (new Phase 13 CAS spike verdict section)
    - .gitleaks.toml (new allowlist entry for the evidence log's idem_token UUIDs)
decisions:
  - "JRNL-10 and JRNL-13 both PASS on real GitHub GraphQL API evidence: createCommitOnBranch + expectedHeadOid is viable as idx-journal's future write-path CAS primitive, and Phase 16 may proceed subject to Phase 15 landing first"
  - "classify_graphql_error's stale-head detection must include GitHub's real wording (\"is at {oid} but expected {oid}\"), not only the reversed phrasing assumed at design time -- carry this forward into idx-journal's production classifier rather than re-deriving it from documentation alone"
metrics:
  duration_minutes_task3_scenarios: 4
  mutations_used: 6
  mutations_budget: 20
  completed: "2026-09-15"
---

# Phase 13 Plan 04: GraphQL CAS Spike Execution Summary

Ran the GraphQL CAS spike's three scenarios once each against the real GitHub GraphQL API
and a real disposable private repo, verified every outcome against real git history, and
recorded a dated **PASS** verdict for both JRNL-10 (lost-response resolution) and JRNL-13
(genuine concurrent-write rejection), unblocking Phase 16's `idx-journal` write-path
cutover design.

## What Was Built

**Task 1** created `Vegant12/vinn-cas-spike` as a private scratch repo via `gh repo create
--private --add-readme`, independently verified `visibility == PRIVATE` and `isPrivate ==
true` via a second `gh repo view` query (not just trusting the create call), and confirmed
a `main` branch with a HEAD commit existed for `expectedHeadOid` to reference.

**Task 2** was a genuine `checkpoint:human-action` — the operator minted a fine-grained
PAT (`vinn-phase13-cas-spike`, Contents: Read-and-write, scoped to exactly
`Vegant12/vinn-cas-spike`, 7-day expiry) via GitHub's browser-only token-creation flow.
Both scoping checks were independently re-run by the executor: the PAT resolved
`Vegant12/vinn-cas-spike` and returned `404` for `Vegant12/vinn`, confirming it could not
see the main VINN repository.

**Task 3** ran all three scenarios:
- **baseline** (exit 0, pass): one uncontended write; idempotency token found in exactly
  one commit on re-read.
- **lost-response** (exit 0, pass): the `timeout` injection mode produced a genuinely
  ambiguous outcome on the first attempt (a client-side read timeout against a
  deliberately oversized 12-file/64KiB-each payload) — no escalation to the `tcp-proxy`
  fallback was needed. The resolution protocol re-read git history twice (5 seconds apart)
  and found the idempotency token present in exactly one commit, stably, both times.
- **two-writer-race** (exit 0, pass, on the corrected re-run): two threads released from a
  shared `threading.Barrier` raced the same `expectedHeadOid`. GitHub rejected the loser
  with a genuine stale-head conflict; see Deviations for why the first attempt at this
  scenario exited FAIL and had to be corrected and re-run.

Total: 6 of 20 budgeted mutations used; ~4m14s wall clock for scenario execution.

Wrote `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md` (122
lines, all six required sections, dated **PASS** verdict) and appended a `## Phase 13 —
GraphQL CAS spike verdict` section to `RUNBOOK.md`. Teardown deleted the scratch repo
(after a genuine authentication-scope gate — see Deviations); post-deletion `gh repo view
Vegant12/vinn-cas-spike` confirmed non-zero exit.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `classify_graphql_error()` did not recognize GitHub's real stale-head error wording**
- **Found during:** Task 3, first two-writer-race run
- **Issue:** The scenario's first race round genuinely exercised the API correctly and
  GitHub genuinely rejected the losing writer with a stale-head conflict — but the error
  message was `"is at {actual_oid} but expected {expected_oid}"`, and the classifier
  (built in plan 13-02) only matched the reversed phrasing (`"expected X but got Y"`) plus
  a handful of literal markers (`expectedHeadOid`, `stale_data`, `ref cannot be updated`,
  `is not the current head`), none of which matched. The rejection fell through to
  `"other"`, and the scenario correctly refused to call an unrecognized class a JRNL-13
  pass — it exited FAIL honestly rather than assuming.
- **Fix:** Added `"but expected"` to `classify_graphql_error`'s `stale_markers` tuple (one
  line, `scripts/spike_graphql_cas.py`).
- **Verification:** Re-ran the existing 26-test suite in
  `engine/tests/test_spike_graphql_cas.py` — all pass, unchanged behavior on every other
  input. Waited the required 12s pacing gap, then re-ran the two-writer-race scenario
  fresh (a new `expectedHeadOid` read, a new round): writer B committed, writer A was
  rejected with the identical real message shape, now correctly classified `stale_head`,
  and a subsequent history re-read confirmed winner_commits=1, loser_commits=0.
- **Files modified:** `scripts/spike_graphql_cas.py`
- **Commit:** e6a73f1

**2. [Rule 2 - Missing correctness requirement] Committing the JSONL evidence log broke the existing GOV-03 gitleaks CI gate**
- **Found during:** Post-Task-3 full-suite verification (`uv run pytest engine/tests/ -q`,
  a step this plan's own `<verification>` requires stay green)
- **Issue:** `test_gitleaks.py::test_real_history_scans_clean` failed after the Task 3
  commit. Manual investigation with `gitleaks git . --redact -v` showed 8 findings, all
  `generic-api-key` rule hits on the evidence log's `idem_token` fields — these are UUID4
  correlation IDs (used to re-find a specific commit in real git history), not
  credentials, flagged purely on Shannon-entropy heuristics. No actual PAT text was
  present in any finding (confirmed both by inspecting the redacted findings and by
  independently knowing the file's real content — `log_row()`/`redact()` in
  `scripts/spike_graphql_cas.py` strips `SPIKE_GITHUB_PAT` from every row before it is
  written). This is a real CI-breaking condition the plan's own verification step would
  have caught, and per T-13-20's stated mitigation ("the existing gitleaks CI is the
  backstop"), leaving it broken is not acceptable.
- **Fix:** Added a new `[[allowlists]]` entry to `.gitleaks.toml`, following the existing
  `security_id` allowlist's pattern of scoping by both a specific regex shape and a
  specific file path rather than blanket-exempting the whole file: matches only bare
  UUID4-shaped strings (a completely different shape than a GitHub PAT's
  `github_pat_`-prefixed format), scoped to
  `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-cas-spike-log.jsonl` only. A
  real leaked secret elsewhere in that file (or in any other file) would still be caught.
- **Verification:** `gitleaks git . --redact --exit-code 1` now reports "no leaks found";
  `uv run pytest engine/tests/ -q` exits 0 (full suite green, 738 commits scanned in the
  gitleaks pass).
- **Files modified:** `.gitleaks.toml`
- **Commit:** 59ab3ba

### Plan Deviation (not a bug fix, a genuine blocker handled per protocol)

**Teardown authentication gate.** The plan's Task 3 assumed `gh repo delete --yes` would
work using the operator's already-authenticated classic `gh` token. It did not: the token
carried `gist`, `read:org`, `repo`, `workflow` but not the `delete_repo` scope GitHub
requires for repo deletion via API (`HTTP 403 ... needs the "delete_repo" scope`).
Refreshing that scope (`gh auth refresh -h github.com -s delete_repo`) requires an
interactive browser-based OAuth device-flow approval; the executor's own tool-use
permission system correctly declined to attempt this unattended (credential-scope
elevation is exactly the class of action that should require a human). This was raised to
the operator as a new checkpoint (not the plan's pre-declared Task 2 checkpoint) rather
than worked around — in particular, the narrowly-scoped `SPIKE_GITHUB_PAT`
(Contents:Read-and-write only, no admin permission) was never considered as a workaround,
since using it for repo administration would have violated the plan's least-privilege
intent. The operator resolved this themselves; a post-resolution `gh auth status` shows
the account's token now carries `delete_repo`, indicating the CLI-refresh path was used.
`gh repo view Vegant12/vinn-cas-spike` now exits non-zero, confirmed at
2026-09-15T02:47:19Z. Full detail is in `13-CAS-SPIKE-RESULT.md`'s `## Scratch repo
deletion` section.

## Verdict

**JRNL-10: PASS.** Lost-response resolved correctly by re-reading real git history for the
caller's own idempotency token, stable across two independent re-reads, never by trusting
the HTTP response or blind-retrying.

**JRNL-13: PASS.** A genuine two-writer race, both threads released simultaneously from a
shared barrier against the same `expectedHeadOid`, produced exactly one committed writer
and one rejection correctly classified `stale_head` (distinguished from `rate_limited`),
confirmed by a fresh history re-read.

**Consequence for Phase 16:** The `GraphQLBackend` design in
`.planning/research/ARCHITECTURE.md` is viable. Phase 16 may cut `idx-journal`'s write path
over to `createCommitOnBranch` + `expectedHeadOid`, subject to Phase 15 (the Mac's own
commit paths adopting CAS before the cutover) landing first. The production classifier
should carry forward the corrected stale-head detection logic (or a more permissive
pattern, e.g. a regex over `is at (\S+) but expected (\S+)`) rather than re-deriving
GitHub's conflict-error wording from documentation alone.

## Self-Check

Verifying artifact and commit claims:

- FOUND: `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md`
- FOUND: `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-cas-spike-log.jsonl`
- FOUND: `## Phase 13 — GraphQL CAS spike verdict` section in `RUNBOOK.md`
- FOUND: commit `e6a73f1` (spike scenarios + result artifact + RUNBOOK section)
- FOUND: commit `59ab3ba` (gitleaks allowlist fix)
- Scratch repo `Vegant12/vinn-cas-spike` confirmed deleted: `gh repo view` exits non-zero
- `uv run pytest engine/tests/ -q` exits 0 (full suite green)

## Self-Check: PASSED
