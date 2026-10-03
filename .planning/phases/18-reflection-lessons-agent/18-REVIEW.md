---
phase: 18-reflection-lessons-agent
depth: standard
files_reviewed: 12
files_reviewed_list:
  - engine/reflection/evidence.py
  - engine/reflection/validate.py
  - engine/reflection/agent.py
  - engine/reflection/select.py
  - engine/reflection/render.py
  - engine/schema/lesson.py
  - mcp_servers/idx_journal/tools/writes.py
  - mcp_servers/idx_journal/tools/reads.py
  - scripts/run_reflection.py
  - .claude/agents/reflect.md
  - .claude/mcp-configs/reflect.json
  - engine/reflection/detectors.py
findings:
  critical: 0
  warning: 4
  info: 4
  total: 8
status: issues_found
---

# Phase 18: Code Review Report

**Coverage caveat:** the reviewer read 12 of the 22 files in scope. Not read: `loaders.py`, `drafts.py`, `r3.md`, `policy/IPS.md`, `lessons_banned_terms.yml`, `reflection/__init__.py`, and the four test files. `detectors.py` and `reads.py` were only partially read.

## Summary

No critical issues. Verified as holding:

- **R-tier never rates:** the reflect agent's allowlist is exactly one tool (`write_lessons`). `dispatch.build_argv` combines `--strict-mcp-config`, `--allowedTools` and `--permission-mode dontAsk`.
- **`write_lessons` path:** fixed to `LESSONS_REL_PATH`.
- **`write_lessons` reads:** every read is at `expected_head`, pinned by a 40-hex regex.
- **Banner:** regenerated from the ledger at that head; the agent cannot supply it.
- **Dirty tree:** the guard covers `policy/lessons.md` in both the script and `_commit`.
- **Banned terms and rating vocabulary:** enforced on observation, hypothesis and superseded_reason.
- **Git arguments:** no `shell=True`; SHAs and paths reaching git are regex-constrained by the `Lesson` model.

The weaknesses: the "code owns every number" guarantee is weaker than the docstrings claim, and post-run verification happens after the commit has landed.

## Warnings

### WR-01: write_lessons does not re-derive counts; citations are only checked for existence, so floor promotion is forgeable

**File:** `mcp_servers/idx_journal/tools/writes.py:1011-1021, 1061-1070`; `engine/reflection/validate.py:50-63`

`instance_count` is only checked against `len(citations)` (`lesson.py:120`), and the floor is checked against that value. A `thesis_diff` citation resolves if `positions/XXXX.md` merely exists at that sha: no check that the commit touched the file, that its date equals `citation.date`, or that it is reachable from head. An `artifact` citation resolves if the file exists. A prompt-injected or misbehaving agent could cite N arbitrary real shas, set `instance_count=N`, and promote a lesson to `active` (into R3's injected context) with fabricated dates. `verify_against_drafts` runs only after the commit (see WR-02), and only in the prose path.

**Fix:** In `resolve_citation`, for a thesis diff run `git log --format=%cI -1 <sha> -- <path>` and require that the commit touched the path and its Jakarta date equals `citation.date`; require `git merge-base --is-ancestor <sha> <head>`. Better: have `write_lessons` re-run the code detectors at `expected_head` and require each lesson's citation set to be a subset of the detected instances. Failing that, correct the docstring.

### WR-02: Agent output is verified only after it is committed and pushed, with no rollback

**File:** `scripts/run_reflection.py:160-175`; `engine/reflection/agent.py:98-135`

`verify_against_drafts` runs after the reflect agent's `write_lessons` call has already committed and pushed. On mismatch the script returns 1 but leaves the bad lessons.md in the journal, and `get_lessons` would inject it into R3 until someone intervenes. The failure path does not mention that the commit landed.

**Fix:** Validate the same invariants inside `write_lessons` (pass an expected draft digest), or have the script restore the prior lessons via `write_lessons_in_process`. At minimum, print the offending sha and the recovery command.

### WR-03: Evidence text is interpolated raw into the agent prompt

**File:** `engine/reflection/agent.py:90-94`; `engine/reflection/detectors.py:92-94`

`inst.summary` and `inst.detail` (`o.reason[:400]`, which may contain newlines) are written verbatim into the prompt, so an override reason could forge prompt structure. Damage is limited by the one-tool allowlist, the schema, banned terms and post-run checks, but the prose written to lessons.md is attacker-influenced.

**Fix:** Collapse whitespace / `json.dumps` the text; wrap evidence in a tagged block with the closing tag stripped from the content. Same for any commit subject reaching `summary`.

### WR-04: evidence_through is caller-supplied and unverified

**File:** `mcp_servers/idx_journal/tools/writes.py:1058-1059, 1074`

The only check is that the date is not in the future. The agent can set any past date and it is rendered into the "Evidence through" header.

**Fix:** Require `evidence_through >= max(citation dates)`, or drop the parameter and derive it from lessons' `last_seen`.

## Info

### IN-01: evidence.py passes `at`/`head` to git positionally

**File:** `engine/reflection/evidence.py:88-91`

`rev-parse at` accepts a leading `-` as an option. `at` is only ever the internal `head`, so not exploitable today. Use `rev-parse --verify --end-of-options` or `at + "^{commit}"`, and `--` before paths.

### IN-02: write_lessons_in_process bypasses the `repo_root` argument

**File:** `engine/reflection/agent.py:145`; `scripts/run_reflection.py:77,132`

Evidence is read from `repo_root` but the in-process write uses `get_backend()` from settings; if they point at different clones, CAS tokens, evidence and write target diverge. Assert `backend.repo_root == repo_root` or inject the backend.

### IN-03: A prose-needed run does not guard against a head move

**File:** `scripts/run_reflection.py:149-170`

The agent has no read tool, so a CASConflict from a concurrent commit cannot be retried with fresh tokens; the prompt's two retries are wasted. Tell the agent not to retry on CASConflict and have the script surface it.

### IN-04: Digit/percentage ban may be instruction-only

**File:** `engine/reflection/validate.py:28-76`; `.claude/agents/reflect.md:30`

reflect.md says "no digits or percentages in prose". Unless a digit class exists in `lessons_banned_terms.yml` (not read), this is not enforced in code. Confirm or add a validator.

_Reviewer: Claude (gsd-code-reviewer), depth: standard_
