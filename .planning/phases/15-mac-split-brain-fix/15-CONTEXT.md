# Phase 15: Mac Split-Brain Fix - Context

**Gathered:** 2026-09-29
**Status:** Ready for planning

<domain>
## Phase Boundary

The Mac's own commit paths — `daily_engine.py`'s `_commit_brief`, `_persist_run_log`,
`_write_graded`, and `record_override.py`'s `commit_entry` — move off raw
`subprocess.run(["git", ...])` calls inside the advisory `journal_lock` onto a shared
`JournalBackend` protocol, using the `LocalCloneBackend` implementation (per
`ARCHITECTURE.md` Pattern 4). Every commit gains a fetch-and-fast-forward check against
`origin/main` immediately before landing, so a Mac-side writer can no longer commit
against a local HEAD that has silently fallen behind the remote.

This phase does **not**: build the `GraphQLBackend` implementation or cut `idx-journal`
over to it (Phase 16), touch `mcp_servers/idx_journal/tools/writes.py`'s existing
push-tolerant behavior, or move any server to Cloud Run.

</domain>

<decisions>
## Implementation Decisions

### Push-Failure Recovery
- **D-01:** When the fetch-and-fast-forward check passes and the local commit succeeds,
  but the subsequent `git push origin main` fails, `LocalCloneBackend` **rolls back the
  local commit** (e.g. `git reset`) rather than leaving it standing. The write is
  genuinely un-landed: nothing sits in local history that `origin` doesn't also have.
  The next run re-attempts the whole write from scratch — regenerate content, re-check
  CAS/fast-forward, re-commit, re-push. This is a deliberate reversal of
  `mcp_servers/idx_journal/tools/writes.py`'s current `_push_tolerantly` contract (D-04
  there: "the local commit stands even when the push fails") for the Mac's own callers
  specifically — see Scope below for why that inconsistency is accepted for one phase.
  - Rationale: matches the ROADMAP's literal success criterion 3 wording ("a push
    failure now produces a hard stop that leaves the commit un-landed and retried next
    run, not a local commit that stands and silently diverges") and keeps the Mac's
    local HEAD always equal to what is provably on `origin` — the actual mechanism that
    closes the split-brain gap, since a rolled-back-but-uncommitted write cannot diverge
    from anything.
  - Working-tree files written outside the lock (e.g. `_persist_run_log`'s
    `reports/status.md` / `ledger/run_log.jsonl` writes, which happen before the locked
    git operations per that function's existing comment) are unaffected by the rollback
    — they stay modified-but-unstaged, matching the self-healing pattern that function
    already documents for the "no meaningful change" suppression case. Confirm at
    planning time that this composes correctly with a rolled-back commit (i.e. the next
    run's regenerated content supersedes what's on disk rather than double-applying it).

### Scope: Mac-Only, Not idx-journal
- **D-02:** Phase 15 lands `JournalBackend`/`LocalCloneBackend` **only** for the Mac's
  own callers (`daily_engine.py`, `record_override.py`), per `JRNL-08`/`JRNL-09` and
  `ROADMAP.md`. `mcp_servers/idx_journal/tools/writes.py` keeps its current
  push-tolerant `_push_tolerantly` behavior unchanged until Phase 16's `GraphQLBackend`
  cutover — do not touch it in this phase, even to make it consistent with D-01's new
  rollback discipline.
  - Rationale (operator-confirmed): idx-journal already has its own working CAS+flock
    discipline today; the interim inconsistency (Mac push-strict, idx-journal
    push-tolerant) is real but low-risk, and touching `writes.py` now would blur Phase
    15's and Phase 16's boundaries and re-litigate a design Phase 16 owns.

### Claude's Discretion
The following gray areas were surfaced during discussion but the operator chose not to
dig into further, preferring research/planning's judgment, informed by the canonical
refs below:
- **Hard-stop blast radius** — `daily_engine.py`'s existing `step()` wrapper already
  isolates each step's failure (records an error string, the run continues) rather than
  aborting the whole day. Whether a CAS/push failure in `_commit_brief` should fit this
  existing per-step-isolation model (most likely, given the pattern already exists and
  `_commit_brief`/`_persist_run_log`/`_write_graded` are already separately wrapped in
  `step()` calls today) or something stronger is left to planning, informed by the
  existing `step()`/`DailyRunOutcome.errors` contract.
- **Concurrent-write test design (success criterion 4)** — whether the deliberately
  reproduced concurrent-write scenario against a shared file (e.g.
  `ledger/predictions.jsonl`) uses the real production callers (`_write_graded` racing
  `record_override.py`'s `commit_entry`) or a synthetic two-thread harness is left to
  planning's judgment, informed by Phase 13's spike test methodology
  (`scripts/spike_graphql_cas.py`'s real-repo, no-mocked-client precedent) and the
  existing `engine/tests/test_spike_graphql_cas.py` suite's approach.
- **`LocalCloneBackend`'s exact retry/rebuild contract** — whether a fast-forward
  conflict (origin moved between read and commit) retries in-process (rebuilding
  content against the new HEAD, mirroring `write_with_cas`'s existing
  `max_attempts`/`on_retry` shape) or fails fast with `max_attempts=1` per caller. Given
  the daily batch context (not an interactive tool call), a conservative default of
  fail-fast-and-retry-next-run is reasonable but not mandated here.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### JournalBackend design and split-brain analysis
- `.planning/research/ARCHITECTURE.md` Pattern 4 ("One JournalBackend, two
  implementations, one caller contract") — the `FileChange`/`JournalBackend` Protocol
  shape (`read_head`, `commit`), and the `LocalCloneBackend`/`GraphQLBackend` split
- `.planning/research/ARCHITECTURE.md` Split-Brain Analysis section (the two-option
  discussion: minimal fetch-and-fast-forward fix now vs. full GraphQLBackend
  unification deferred past v2.0) — this phase implements option 1 only
- `.planning/research/ARCHITECTURE.md` "Journal CAS Interface Redesign" section — the
  concrete refactor steps for extracting the `JournalBackend` Protocol from
  `engine/journal/cas.py`'s current surface

### Existing CAS primitive (contract to preserve/extend, not replace wholesale)
- `engine/journal/cas.py` — `read_cas_token`, `pre_edit_blob_sha`, `cas_check`,
  `journal_lock`, `write_with_cas`. `LocalCloneBackend` wraps/extends this; the pitfalls
  documented in this module's own docstring (TOCTOU ordering, lock-then-check) apply
  identically to the new backend.

### Requirements and success criteria this phase's plan must satisfy
- `.planning/REQUIREMENTS.md` — `JRNL-08`, `JRNL-09` (this phase's requirements)
- `.planning/ROADMAP.md` §"Phase 15: Mac Split-Brain Fix" — the four success criteria
- `.planning/ROADMAP.md` §"Key Decisions" — "Phase 15 lands before Phase 16... not
  after" ordering constraint

### CAS spike precedent (informs retry/idempotency and test methodology)
- `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md` —
  dated PASS verdict for JRNL-10/JRNL-13; confirms the `expectedHeadOid`-style
  fast-forward check is a sound primitive to extend to the Mac's local git path
  conceptually (same "re-validate against the authoritative ref immediately before
  commit" discipline, filesystem-local instead of GraphQL)
- `.planning/research/PITFALLS.md` Pitfall 4 ("Retrying a GraphQL commit mutation is not
  idempotent...") — the idempotency-token and re-fetch-before-retry discipline; relevant
  even though this phase's backend has a filesystem, because the same
  read-then-decide-before-retry principle governs `LocalCloneBackend`'s fast-forward
  check

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `engine/journal/cas.py`'s `journal_lock`, `read_cas_token`, `cas_check` — the advisory
  lock and CAS-check primitives already used by every Mac-side writer; `LocalCloneBackend`
  extends rather than discards these.
- `_exc_detail()` in `daily_engine.py` (fixed 2026-09-18 for `git-push-fails-under-launchd`)
  — already surfaces `subprocess.CalledProcessError.stderr`, not just the exit code; the new
  backend's push-failure path should keep using this so a real git error stays diagnosable
  from the launchd log.

### Established Patterns
- One shared `journal_lock(repo_root)` context manager, never a second `FileLock` — every
  existing writer (`_commit_brief`, `_persist_run_log`, `_write_graded`,
  `record_override.py::commit_entry`) already follows this; `LocalCloneBackend`'s `commit()`
  must preserve "acquire lock first, re-check CAS inside it" (Pitfall 2 in `cas.py`'s own
  docstring).
- `step()` in `daily_engine.py`'s `run_date()` wraps each side-effecting call, catches
  `Exception`, appends to an `errors: list[str]`, and lets the run continue — the existing
  failure-isolation model these three functions already live inside.
- Push already happens **outside** the lock in every existing caller (`_commit_brief`,
  `_push` at module level, `writes.py::_push_tolerantly`) — network I/O must never hold the
  lock an interactive call or a later step is waiting on. `LocalCloneBackend` should preserve
  this even though D-01 now makes the push's failure retroactively undo the commit.

### Integration Points
- `scripts/daily_engine.py` imports `JournalLockUnavailable, journal_lock` directly from
  `engine.journal.cas` today (line 77) — the new `engine/journal/backend.py` module is the
  natural home for `JournalBackend`/`LocalCloneBackend`, imported alongside or in place of
  the current `cas` import.
- `scripts/record_override.py` imports the same three names from `engine.journal.cas` (line
  32) and has its own `git()` helper (line 43) duplicating `cas.py`'s `git()` — worth
  checking at planning time whether `LocalCloneBackend` subsumes this duplicate.
- `_persist_run_log`'s file writes (`reports/status.md`, `ledger/run_log.jsonl`) happen
  **before** the locked git block, deliberately, so a refused commit still leaves the run
  recorded on disk for the next run to pick up (comment at daily_engine.py:483-493). D-01's
  rollback-on-push-failure must compose with this: confirm the next run's regeneration
  supersedes rather than double-applies against the still-modified-on-disk files.

</code_context>

<specifics>
## Specific Ideas

No specific implementation examples given beyond the decisions above — the operator
deferred hard-stop blast radius, concurrent-write test design, and the exact
retry/rebuild contract to research/planning's judgment.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope. Making `idx-journal`'s `writes.py`
push-strict was explicitly considered and declined for this phase (see D-02); it
remains implicitly in scope for Phase 16's `GraphQLBackend` cutover, which replaces
that file's write path entirely rather than patching its current one.

</deferred>

---

*Phase: 15-mac-split-brain-fix*
*Context gathered: 2026-09-29*
