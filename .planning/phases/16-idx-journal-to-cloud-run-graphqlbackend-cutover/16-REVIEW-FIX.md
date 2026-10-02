---
phase: 16-idx-journal-to-cloud-run-graphqlbackend-cutover
fixed_at: 2026-10-02T00:00:00Z
review_path: .planning/phases/16-idx-journal-to-cloud-run-graphqlbackend-cutover/16-REVIEW.md
iteration: 1
findings_in_scope: 5
fixed: 5
skipped: 0
status: all_fixed
---

# Phase 16: Code Review Fix Report

**Fixed at:** 2026-10-02
**Source review:** 16-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 5 (Critical 0, Warning 5)
- Fixed: 5
- Skipped: 0

Info findings (IN-01..IN-05) were out of scope (fix_scope=critical_warning). Targeted suites (test_journal_message, test_graphql_backend, test_journal_backend, test_idx_journal_writes, test_commit_decision, test_idx_journal_http_backend, test_write_analysis_artifact, test_idx_journal_reads, test_phase8_coverage) pass; ruff clean on touched files.

## Fixed Issues

### WR-01: Idempotency token spoofing via headline text

**Files modified:** `engine/journal/message.py`, `engine/tests/test_journal_message.py`
**Commit:** 76ab7d5
**Applied fix:** `build_message` neutralises `[idem:` in caller text (to `[idem-`); `extract_idem_token` returns the last match. New test fails before, passes after. The reviewer's extra suggestion (commit() verifying the headline ends with the token) was not added; sanitising plus last-match already closes the spoof.

### WR-02: Second ambiguous outcome claimed "nothing was written"

**Files modified:** `engine/journal/graphql_backend.py`, `engine/tests/test_graphql_backend.py`
**Commit:** 72f3ebf
**Applied fix:** Raises `AmbiguousCommitOutcome` naming the idem token ("may still land -- inspect history") instead of `BackendUnavailable`. Existing test updated to the new contract. Tool layer already handles `AmbiguousCommitOutcome`. Requires human verification (error-contract change in an exception path).

### WR-03: Rejected resend masked a late-landed first attempt

**Files modified:** `engine/journal/graphql_backend.py`, `engine/tests/test_graphql_backend.py`
**Commit:** 6059493
**Applied fix:** When the resend is rejected as stale, re-run `_resolve_ambiguous`; one match returns success, two raises the invariant error, none raises `CASConflict`. New test (late-landing simulation) fails before, passes after. Requires human verification (logic).

### WR-05: HTTP 200 server-side GraphQL errors treated as definitive failure

**Files modified:** `engine/journal/graphql_backend.py`, `engine/tests/test_graphql_backend.py`
**Commit:** 8d4821b
**Applied fix:** `classify_outcome` returns `"ambiguous"` for errors with SERVICE_UNAVAILABLE / timeout / "something went wrong" / internal markers (after stale and rate-limit checks), so the idem resolution runs. Unrecognised errors still map to `"error"`. Tests added for classification and end-to-end resolve. Requires human verification (marker list is heuristic).

### WR-04: Aggregate rate-limit backoff unbounded versus 300 s request limit

**Files modified:** `engine/journal/graphql_backend.py`, `engine/tests/test_graphql_backend.py`
**Commit:** 50e0ec9
**Applied fix:** Per-`commit()` deadline (`COMMIT_BUDGET_SECONDS = 240`, injectable clock/budget); all backoff and resolve sleeps go through `_sleep_within_budget`, which raises `BackendUnavailable` instead of sleeping past the deadline. Docstring corrected. New test with a fake clock. Note: the deadline is per commit call; the `write_analysis_artifact` retry loop (up to 3 commits) is not under a single shared budget. Requires human verification.

---

_Fixed: 2026-10-02_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
