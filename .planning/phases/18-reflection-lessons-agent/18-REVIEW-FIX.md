---
phase: 18
fixed_at: 2026-10-03T00:00:00+07:00
review_path: .planning/phases/18-reflection-lessons-agent/18-REVIEW.md
iteration: 1
findings_in_scope: 8
fixed: 6
skipped: 2
status: partial
---

# Phase 18: Code Review Fix Report

**Fixed at:** 2026-10-03
**Source review:** .planning/phases/18-reflection-lessons-agent/18-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 8
- Fixed: 6 (WR-01, WR-02, WR-03, WR-04, IN-01, IN-03)
- Skipped: 2 (IN-02, IN-04)

## Fixed Issues

### WR-01: citations only checked for existence; floor promotion forgeable
**Files modified:** `engine/reflection/validate.py`, `engine/tests/test_lessons_validate.py`, `mcp_servers/idx_journal/tools/writes.py`, `engine/tests/test_lessons_write.py`
**Commits:** 98ae5f0, f35a94b
**Applied fix:** `resolve_citation` now requires, for a thesis_diff on a local clone, that the cited commit touched the path, that its Asia/Jakarta committer date equals `citation.date`, and that it is an ancestor of head (`merge-base --is-ancestor`); missing commits stay "unverifiable". `write_lessons` additionally re-runs the code detectors at `expected_head` and refuses any non-superseded lesson whose citations are not a subset of detected instances (skipped for backends without a local clone). Tests added for each rejection (untouched path, wrong date, non-ancestor, undetected citation). The `test_lessons_write` fixture was reworked to create detectable PENDING_DECISION revisions and real commit dates. Logic change: requires human verification.

### WR-02: output verified only after commit and push
**Files modified:** `scripts/run_reflection.py`, `engine/tests/test_run_reflection.py`
**Commit:** 4614f89
**Applied fix:** The in-tool detector-subset check from WR-01 now blocks forged citations and counts before commit. Restoring prior lessons is not possible (D-09 forbids omitting lessons from an update), so the post-run failure message now states the commit ALREADY LANDED and was pushed, names the sha, and gives the `git revert` recovery command. Residual: prose-level mismatches are still detected only after the commit.

### WR-03: evidence text interpolated raw into the agent prompt
**Files modified:** `engine/reflection/agent.py`, `engine/tests/test_run_reflection.py`
**Commit:** 4614f89
**Applied fix:** Evidence summary and detail are whitespace-collapsed to one line; detail is JSON-encoded. Regression test with a forged "LESSONS JSON" / `expected_head` payload.

### WR-04: evidence_through unverified
**Files modified:** `mcp_servers/idx_journal/tools/writes.py`, `engine/tests/test_lessons_write.py`
**Commit:** f35a94b
**Applied fix:** `write_lessons` refuses `evidence_through` earlier than the latest cited date. Test added.

### IN-01: positional rev passed to git rev-parse
**Files modified:** `engine/reflection/evidence.py`
**Commit:** 15218e4
**Applied fix:** `rev-parse --verify --end-of-options <at>^{commit}`.

### IN-03: agent retries on CASConflict
**Files modified:** `.claude/agents/reflect.md`
**Commit:** 7c6082a
**Applied fix:** Agent told not to retry on CASConflict and to stop and report it.

## Skipped Issues

### IN-02: write_lessons_in_process bypasses repo_root
**File:** `engine/reflection/agent.py:145`
**Reason:** Not changed; asserting backend/repo_root equality risks breaking the tests that monkeypatch `backends.REPO_ROOT`, and the review rates it informational. Needs a design decision (inject backend).
**Original issue:** Evidence read from `repo_root` but in-process write uses `get_backend()`.

### IN-04: digit/percentage ban may be instruction-only
**File:** `engine/reflection/validate.py`, `.claude/agents/reflect.md:30`
**Reason:** Checked `policy/lessons_banned_terms.yml`: `bare_percentage` (`\d+(\.\d+)?\s*%`) is enforced in code; bare digits without `%` are not and reflect.md's "no digits" wording is instruction-only. Adding a digit ban was not attempted since it could reject legitimate prose and changes policy; left for a decision.

---

_Fixed: 2026-10-03_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
