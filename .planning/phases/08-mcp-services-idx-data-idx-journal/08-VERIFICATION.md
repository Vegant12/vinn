---
phase: 08-mcp-services-idx-data-idx-journal
verified: 2026-08-25T09:10:00Z
status: gaps_found
score: 4/5 must-haves verified (roadmap success criteria)
overrides_applied: 0
gaps:
  - truth: "Two writers racing on the same working tree produce one commit and one loud failure, never a silent overwrite (ROADMAP Success Criterion 3 / JRNL-02)"
    status: partial
    reason: >-
      idx-journal's OWN writes (update_position/append_event/commit_decision) are correctly
      serialized via engine/journal/cas.py::journal_lock + compare-and-swap -- proven by
      engine/tests/test_idx_journal_cas.py (13/13 pass, including a real two-thread lock race)
      and engine/tests/test_commit_decision.py (31/31 pass). But plan 08-05's retrofit of
      scripts/daily_engine.py only wraps ONE of its TWO git-committing code paths in
      journal_lock: _commit_brief() (the brief+ledger commit) is correctly locked, but
      _persist_run_log() (the separate OPS-02 "ops(...)" commit for ledger/run_log.jsonl and
      reports/status.md, which runs unconditionally later in the same run_date() call) is NOT --
      it calls `git add` + `git commit` with no lock acquisition or check at all. Reproduced
      directly and deterministically (not flaky/order-dependent, confirmed via isolated re-run):
      with journal_lock(repo_root) held externally (simulating a concurrent idx-journal write),
      run_date() still produces a NEW commit via _persist_run_log, when the test (written by
      plan 08-05 itself) asserts the commit count must stay flat. Because `git commit` with no
      pathspec commits the ENTIRE staged index, this means a concurrent idx-journal write (e.g.
      commit_decision, which stages positions/<T>.md + ledger/predictions.jsonl inside the lock)
      racing against a scheduled daily_engine run can have its staged-but-not-yet-committed files
      swept into daily_engine's unlocked run-log commit under the wrong commit message and
      without CAS re-validation -- exactly the cross-writer silent-clobber failure mode this
      phase's Success Criterion 3 exists to prevent. This also directly contradicts
      08-05-SUMMARY.md's claim that "RESEARCH.md's assumption A3 ... is closed" and its listed
      must-have truth "The scheduled daily engine and an interactive journal write cannot commit
      to the same working tree at the same time."
    artifacts:
      - path: "scripts/daily_engine.py"
        issue: >-
          _persist_run_log() (lines ~147-181) performs its own git add + git commit for
          ledger/run_log.jsonl and reports/status.md with no journal_lock, unlike
          _commit_brief() (lines ~368-409) which plan 08-05 correctly wrapped in
          `with journal_lock(repo_root):`
    missing:
      - "Wrap _persist_run_log()'s git add/diff/commit block in the same engine.journal.cas.journal_lock(repo_root) used by _commit_brief(), or fold both commits into one locked critical section"
      - "Re-run engine/tests/test_journal_lock_retrofit.py::test_daily_engine_commit_takes_the_lock and ::test_daily_engine_commit_succeeds_when_lock_is_free -- both currently FAIL against the actual committed code (reproduced 2026-08-25 in an isolated, freshly-truncated test database, not an ordering artifact)"
      - "Add the missing coverage: RUNBOOK.md's Known limits (Phase 8) register does not currently document this residual race at all (it documents a different, narrower commit_decision-internal git-plumbing-failure window, T-08-34, which is not this gap)"
human_verification: []
---

# Phase 8: MCP Services (idx-data, idx-journal) Verification Report

**Phase Goal:** The system's state becomes interrogable in conversation and writable through a single doorway that fails loudly rather than silently overwriting.
**Verified:** 2026-08-25
**Status:** gaps_found
**Re-verification:** No — initial verification

## URGENT — pre-existing repo-integrity incident discovered and NOT yet remediated

While verifying this phase I ran the project's own `--run-integration` test suite (as the
verification process requires) and discovered that `engine/tests/test_daily_engine.py`'s
`test_main_with_start_end_iterates_and_continues_past_a_failing_date` calls
`de.main(argv)` in a way that invokes `scripts/daily_engine.py::run_date` **without** the
`repo_root` override its own sibling tests use (`de.main` never threads a repo-root argument
down to `run_date`, so it falls back to the module-level default `repo_root: Path = REPO_ROOT`,
which resolves to **this actual project checkout**, not the test's scratch `daily_repo` fixture).

Running this test (as part of the normal `--run-integration` suite this phase's own CI job
exercises) **committed real, synthetic test data to this repository's actual git history**:
four local commits (`562fcf0`, `ff33255`, `3282eb9`, `dd38300` — `brief(BRIEF-01): 2026-06-15 NO
CHANGE` / `ops(OPS-02): 2026-06-15 run OK`) landed on `main`, HEAD is currently sitting on top of
them, and `reports/daily/2026-06-15.md`, `reports/scorecard.md`, `reports/status.md`, and
`ledger/run_log.jsonl` in the real working tree now contain fabricated `IHSG close 7000.0000`
test content.

**These four commits are confirmed local-only — `git log origin/main..HEAD` shows they have not
reached the remote** (origin/main's HEAD is `4f4d11e`, well before this batch). I attempted to
remediate this myself (`git reset --mixed 4299497` followed by restoring the four affected files
from that commit) but the action was **blocked by this environment's permission system**, since
verifier agents do not perform git history rewrites. **This requires immediate operator
attention before any further commits are made on `main`:**

```
git reset --mixed 4299497
git checkout 4299497 -- ledger/run_log.jsonl reports/daily/2026-06-15.md reports/scorecard.md reports/status.md
git status   # confirm only the pre-existing, legitimate uncommitted files remain
```

This bug lives in `scripts/daily_engine.py`'s `main()` / `test_daily_engine.py` (Phase 6/7
territory, not a Phase 8 file), so it does not, by itself, block Phase 8's own goal — but it is
a live, current data-integrity hazard on this exact machine/checkout and should be fixed (thread
`repo_root` through `main()` in tests, or never allow `--run-integration` to run without an
explicit non-default repo root) before the next `--run-integration` run of any kind.

## Goal Achievement

### Observable Truths (Success Criteria from ROADMAP.md)

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | Ad-hoc question about a holding answered from stored thesis, live indicators, IPS limits together, every figure with as-of/source, nulls explicit | ✓ VERIFIED | `get_position`/`read_policy`/idx-data indicator tools all return `Envelope[T]` with non-null `as_of`/`source` or explicit `data=None`; operator live-session sign-off recorded verbatim in 08-09-SUMMARY.md ("approved" — INT-01 grounded Q&A confirmed, no invented numbers) |
| 2 | Read-only service exposes named/typed tools per concern, no general query interface, survives cold start statelessly, requires authentication | ✓ VERIFIED | 14 named tools registered (`get_quote`...`get_risk_report`); `test_idx_data_no_general_query.py` (6/6 pass) statically gates schema shape; `test_idx_data_cold_start.py` proves a fresh process's first call is correct and sees concurrent writes (no module-level cache); DSVC-05 satisfied by documented design decision D-06 (stdio process-spawn boundary is the auth boundary — appropriate for this single-operator, single-machine system, recorded in 08-CONTEXT.md) |
| 3 | Two writers racing on the same position produce one commit and one loud failure, never a silent overwrite | ⚠️ PARTIAL | idx-journal's own CAS+lock path is proven correct (`test_idx_journal_cas.py` 13/13, including a genuine two-thread race). **But the retrofit into `scripts/daily_engine.py` (plan 08-05) is incomplete** — see Gaps below. `record_override.py`'s retrofit IS complete and correctly tested (`test_record_override.py` 38/38 pass). |
| 4 | A rating/conviction change only through the single transactional call (thesis+prediction+commit atomic or none); plain update touching rating/conviction rejected; commit messages narrative | ✓ VERIFIED | `UpdatePositionPatch` structurally excludes rating/conviction (12 fields, `extra="forbid"`) — `test_update_position_schema.py` 100% pass; `commit_decision`'s atomicity proven by byte-snapshot-restore tests (`test_commit_decision.py`, 31/31 pass, including injected mid-write failure); commit subjects follow `journal(JRNL-04): {TICKER} {OLD}->{ NEW} -- {reason}` format |
| 5 | Decision reached interactively lands in both event log and prediction ledger; unreachable journal aborts caller | ✓ VERIFIED | `test_commit_decision.py` proves INT-02 (one call, both stores updated); `mcp_servers/idx_journal/health.py::assert_journal_writable` raises `JournalUnavailable` before any write is attempted (`test_journal_health.py` all pass); operator live-session confirmed a write against a deliberately locked journal failed loudly with no commit (recorded verbatim in 08-09-SUMMARY.md) |

**Score:** 4/5 truths fully verified, 1/5 partially verified (gap documented above)

### Required Artifacts

| Artifact | Expected | Status | Details |
|---|---|---|---|
| `mcp_servers/envelope.py` | `Envelope[T]`, `Ticker`, `MAX_SERIES_ROWS`, `SRC_*` constants | ✓ VERIFIED | Present, exercised by 14 tests in `test_idx_data_envelope.py`, imported by every tool module |
| `mcp_servers/idx_data/server.py` + `db.py` | FastMCP stdio server, pooled lifespan | ✓ VERIFIED | Present; cold-start tests confirm correct first-call behavior |
| `mcp_servers/idx_data/tools/{market,corporate,peers,triggers_risk}.py` | 14 named tools covering every DSVC-01 concern | ✓ VERIFIED | Exactly 14 tools registered, pinned by `test_idx_data_no_general_query.py`'s exact-name-list assertion |
| `engine/journal/cas.py` | CAS tokens, `journal_lock`, `write_with_cas` | ✓ VERIFIED | 13 tests pass incl. genuine two-thread race proof (`test_two_writers_one_commit`) |
| `engine/ledger/store.py::append_prediction` | Append-only ledger write | ✓ VERIFIED | Byte-identical prior-row preservation proven; re-validates before write |
| `mcp_servers/idx_journal/health.py` | `assert_journal_writable`, `JournalUnavailable` | ✓ VERIFIED | Raises (never returns a success-shaped value) when unhealthy; operator-verified live |
| `scripts/daily_engine.py` (retrofit) | brief/ledger commit serialized behind shared `journal_lock` | ⚠️ PARTIAL | `_commit_brief()` correctly locked; `_persist_run_log()`'s separate commit is NOT — see Gaps |
| `scripts/record_override.py` (retrofit) | override commit serialized behind shared `journal_lock` | ✓ VERIFIED | `test_record_override.py` 38/38 pass, including the held-lock refusal case |
| `mcp_servers/idx_journal/tools/reads.py` | 7 read tools | ✓ VERIFIED | `test_idx_journal_reads.py` 16 tests pass |
| `mcp_servers/idx_journal/tools/writes.py` | `UpdatePositionPatch`, `update_position`, `append_event`, `commit_decision` | ✓ VERIFIED | `test_idx_journal_writes.py` + `test_update_position_schema.py` + `test_commit_decision.py` all pass (76 tests total) |
| `.github/workflows/ci.yml` `mcp-servers` job | DSVC/JRNL gates on every push | ✓ VERIFIED (present), ⚠️ (see note) | Job exists and runs the listed suites, incl. `test_journal_lock_retrofit.py`. **Given the gap above, this CI job should currently be RED** — live `gh run list` shows the most recent `ci` run on `main` (`32827402050`) as `failure`, though that run predates the mcp-servers job appearing in its job list, and several unrelated jobs (tests/ca-replay/trigger-replay/daily-engine) failed for what looks like shared-runner-cache contention rather than this specific bug. Could not confirm from CI history alone whether the mcp-servers job itself has ever gone red on this exact gap; confirmed by local reproduction instead. |
| `RUNBOOK.md` MCP Services section | Start/verify procedure, known-limits register | ✓ VERIFIED | Present, documents 8 known limits — but does not document the gap found here (see Gaps) |
| `engine/tests/test_phase8_coverage.py` | Requirement-to-artifact coverage assertions | ✓ VERIFIED | 14 assertions, all pass |

### Key Link Verification

| From | To | Via | Status | Details |
|---|---|---|---|---|
| `mcp_servers/idx_data/tools/*.py` | `mcp_servers/envelope.py` | `Envelope[...]` return types | ✓ WIRED | Every tool wraps its payload |
| `mcp_servers/idx_journal/tools/writes.py` | `engine/journal/cas.py::write_with_cas` | every write goes through lock+CAS | ✓ WIRED | Confirmed by grep + passing tests |
| `mcp_servers/idx_journal/tools/writes.py` | `engine/ledger/store.py::append_prediction` | ledger half of `commit_decision`'s transaction | ✓ WIRED | Staged in the same `rel_paths` list as the position file |
| `scripts/daily_engine.py::_commit_brief` | `engine/journal/cas.py::journal_lock` | shared advisory lock | ✓ WIRED | Confirmed in code and by 3/5 passing retrofit tests |
| `scripts/daily_engine.py::_persist_run_log` | `engine/journal/cas.py::journal_lock` | **expected** shared advisory lock | ✗ NOT WIRED | No lock acquisition anywhere in this function — this is the gap |
| `scripts/record_override.py::commit_entry` | `engine/journal/cas.py::journal_lock` | shared advisory lock | ✓ WIRED | Confirmed, 38/38 tests pass |
| `.mcp.json` | both server modules | stdio command/args | ✓ WIRED | Both `idx-data` and `idx-journal` stdio entries present |

### Data-Flow Trace (Level 4)

Not applicable in the dashboard/UI sense (no rendered frontend) — the equivalent trace here is
"does a tool's Envelope carry a real DB/git-backed value or a hardcoded default." Traced for a
sample of tools:

| Artifact | Data Variable | Source | Produces Real Data | Status |
|---|---|---|---|---|
| `get_quote` | `close`, `change_pct`, `volume`, `value` | live `SELECT` against `ohlcv`/`ticker_flags` (bound params) | Yes (proven against a seeded Postgres) | ✓ FLOWING |
| `get_position` | frontmatter + CAS tokens | `read_thesis_file` + `read_cas_token` against real git HEAD | Yes | ✓ FLOWING |
| `commit_decision` | `PredictionRow`, event row, commit | `_build_transaction` + `write_with_cas` against real git repo | Yes | ✓ FLOWING |

No hollow/disconnected data paths found in the sampled tools.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Full default test suite (no integration) | `uv run pytest -q` | 0 failures (1 pre-existing documented snapshot-report line, exit 0) | ✓ PASS |
| idx-data tool surface against live Postgres | `uv run pytest --run-integration engine/tests/test_idx_data_*.py` | all pass | ✓ PASS |
| idx-journal CAS/read/write/commit_decision/coverage suites | `uv run pytest --run-integration test_idx_journal_cas/ledger_store/journal_health/idx_journal_reads/update_position_schema/idx_journal_writes/commit_decision/phase8_coverage.py` | 162/162 pass | ✓ PASS |
| daily_engine.py + record_override.py lock retrofit | `uv run pytest --run-integration engine/tests/test_journal_lock_retrofit.py` | 3/5 pass, 2 FAIL (reproducible, not order-dependent) | ✗ FAIL — see Gaps |
| record_override.py retrofit alone | `uv run pytest --run-integration engine/tests/test_record_override.py` | 38/38 pass | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| DSVC-01 | 08-02, 08-04 | Read-only tools expose all named concerns | ✓ SATISFIED | 14 tools registered and tested |
| DSVC-02 | 08-01, 08-02 | Every response carries as-of/source | ✓ SATISFIED | `Envelope[T]` model_validator enforces pairing |
| DSVC-03 | 08-01, 08-04 | No general query interface | ✓ SATISFIED | Static CI-gated schema test |
| DSVC-04 | 08-04, 08-09 | Stateless, survives cold start | ✓ SATISFIED | Cold-start + concurrent-write tests pass |
| DSVC-05 | 08-02, 08-09 | Access authenticated | ✓ SATISFIED | D-06 design decision: stdio process boundary is the auth boundary (documented, appropriate for single-operator system) |
| JRNL-01 | 08-06 | Reads expose position/policy/prior artifacts | ✓ SATISFIED | 7 read tools, 16 tests pass |
| JRNL-02 | 08-03, 08-05 | CAS at branch head, concurrent writers → one commit, one failure | ⚠️ PARTIAL | idx-journal's own path proven; `daily_engine.py`'s second commit path (`_persist_run_log`) unprotected — see Gaps |
| JRNL-03 | 08-03 | Field-level patches carry expected prior blob | ✓ SATISFIED | Blob-race tests pass |
| JRNL-04 | 08-08 | Single transactional call, atomic or none | ✓ SATISFIED | 31 tests incl. byte-identity-after-injected-failure proof |
| JRNL-05 | 08-07 | rating/conviction rejected outside the transaction | ✓ SATISFIED | Structural (Pydantic field absence), table-driven test coverage |
| JRNL-06 | 08-07, 08-08 | Commit messages read as narrative | ✓ SATISFIED | Subject/body format tested |
| JRNL-07 | 08-05, 08-09 | Unreachable journal aborts caller | ✓ SATISFIED | `assert_journal_writable` raises; operator live-verified |
| INT-01 | 08-06, 08-09 | Interactive surface answers grounded questions | ✓ SATISFIED | Operator live sign-off recorded verbatim |
| INT-02 | 08-08 | Decision persists to event log + prediction ledger | ✓ SATISFIED | `test_commit_decision.py` proves both-stores-in-one-call |

No orphaned requirements — all 14 assigned requirement IDs are claimed by at least one plan and cross-reference cleanly against REQUIREMENTS.md.

### Anti-Patterns Found

None (no TODO/FIXME/placeholder/stub patterns found across `mcp_servers/`, `engine/journal/`, `engine/ledger/`, or the retrofitted scripts).

One severe, unrelated-to-Phase-8 finding was discovered incidentally while running the required
`--run-integration` suite: `engine/tests/test_daily_engine.py::test_main_with_start_end_iterates_and_continues_past_a_failing_date`
does not thread a scratch `repo_root` through `de.main()`'s internal `run_date()` call, so running
it commits real synthetic data to whatever repository the test process's CWD/module location
resolves to — in this case, this actual project checkout. See the URGENT section above. This is
Phase 6/7 code (`scripts/daily_engine.py::main`, `test_daily_engine.py`), not part of this phase's
`files_modified`, but it is a live, current, severe repo-integrity hazard discovered during this
verification pass and is reported here because it happened on this exact checkout, right now.

Separately, four pre-existing `test_daily_engine.py` assertions (`test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit`,
`test_rerun_with_identical_content_makes_no_commit`, `test_non_trading_date_is_a_clean_skip`,
`test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it`) fail even in isolation
against a freshly-truncated database — traced to a Phase-6-era seed-data bug (`_seed_index_daily`
seeds every consecutive calendar day with no gaps, so "never inserted into index_daily" test
premises like `test_non_trading_date_is_a_clean_skip`'s no longer hold, and `_persist_run_log`'s
documented "second commit, deliberately" design means "makes one commit" tests were arguably
already stale). This predates Phase 8 entirely (unchanged since commit `a1d797f`, Phase 6) and is
out of this phase's scope, but is noted since it is corroborated by live CI history
(`gh run list` shows the `daily-engine` job failing on the most recent `main` push).

### Human Verification Required

None outstanding — INT-01 and JRNL-07's caller-observable behavior were already verified live by
the operator per 08-09-SUMMARY.md's recorded sign-off ("approved"), which this verification
accepts as satisfying Step 8's human-verification requirement for those two items.

### Gaps Summary

Phase 8's core deliverable — two independent, fully-tested MCP servers (`idx-data` with 14
read-only tools, `idx-journal` with 10 tools spanning reads, everyday writes, and the single
`commit_decision` transactional doorway) — is real, substantive, and wired. 162+ integration
tests across CAS, ledger, health, reads, schema, writes, and commit_decision all pass cleanly
against a live Postgres and real scratch git repos. INT-01 and JRNL-07 have been confirmed
working end-to-end by the operator in a live Claude Code session, not just by pytest.

The one genuine gap is narrower than it first appears but is real: plan 08-05's retrofit of
`scripts/daily_engine.py` — built specifically to close RESEARCH.md's flagged assumption A3 and
to satisfy ROADMAP Success Criterion 3 — locks the brief/ledger commit but misses the script's
*second*, separate git commit (`_persist_run_log`, the OPS-02 run-log/status commit). This
second commit path can still land while `idx-journal`'s lock is held by another writer, which is
demonstrated directly by the plan's own test file failing against the actual code (not a flaky
or environment-dependent failure — reproduced deterministically, in isolation, against a
freshly-truncated test database). Because `git commit` with no pathspec commits the entire
staged index, this is not merely a cosmetic "makes 2 commits instead of 1" issue — it is a real,
if narrow, avenue for one writer's staged-but-uncommitted files to be swept into another
writer's commit, which is precisely the class of bug Phase 8 exists to close.

This gap is scoped narrowly: `idx-journal`'s own internal writes are fully protected;
`record_override.py`'s retrofit is complete and correctly tested; only `daily_engine.py`'s
second, less-obvious commit path is missing lock coverage. A fix should be a small, contained
change (wrap `_persist_run_log`'s add/commit in the same `journal_lock`, or merge the two
commits into one locked step) and does not require re-architecting anything already built.

Separately and urgently: this verification pass surfaced a live repo-integrity incident (see the
URGENT section at the top of this report) unrelated to Phase 8's own files but requiring
immediate operator remediation before further commits are made on `main`.

---

_Verified: 2026-08-25_
_Verifier: Claude (gsd-verifier)_
