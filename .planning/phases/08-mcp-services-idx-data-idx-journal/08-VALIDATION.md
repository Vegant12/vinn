---
phase: 8
slug: mcp-services-idx-data-idx-journal
status: approved
nyquist_compliant: true
wave_0_complete: false  # test files are created by the plan that implements each requirement, not a separate wave-0 plan
created: 2026-08-25
---

# Phase 8 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 (already the project's framework, per `pyproject.toml`) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]`; `engine/tests/conftest.py` already provides `scratch_repo`, `scratch_remote`, `pg_conn` fixtures directly reusable for this phase |
| **Quick run command** | `uv run pytest engine/tests/test_idx_journal_cas.py -x` |
| **Full suite command** | `uv run pytest -q` (add `--run-integration` for `pg_conn`-marked tests) |
| **Estimated runtime** | ~15s quick / ~60s full with `--run-integration` |

---

## Sampling Rate

- **After every task commit:** Run the single test file covering the requirement just implemented (see map below)
- **After every plan wave:** Run `uv run pytest -q --run-integration` (needs `docker compose up -d postgres` and `IDX_POSTGRES_TEST_DSN` set)
- **Before `/gsd-verify-work`:** Full suite must be green, including the JRNL-02/JRNL-03 CAS race simulations
- **Max feedback latency:** 60 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 08-02-02/03, 08-04-01/02 | 02, 04 | 2, 3 | DSVC-01 | T-08-01 | Each of the 14 idx-data tools returns correctly-shaped data for a known fixture ticker | unit + integration (FastMCP in-memory `Client`) | `uv run pytest engine/tests/test_idx_data_tools.py -x --run-integration` | ❌ W2 | ⬜ pending |
| 08-01-02 | 01 | 1 | DSVC-02 | — | Every tool response envelope carries non-null `as_of`/`source`, or explicit `data=None` on a gap; the two can never disagree | unit | `uv run pytest engine/tests/test_idx_data_envelope.py -x` | ❌ W1 | ⬜ pending |
| 08-04-03 | 04 | 3 | DSVC-03 | T-08-13 | No tool accepts a free-form query/filter dict; tool signatures are typed scalars only; the tool list is pinned | static/schema check | `uv run pytest engine/tests/test_idx_data_no_general_query.py -x` | ❌ W3 | ⬜ pending |
| 08-04-03 | 04 | 3 | DSVC-04 | T-08-15 | A freshly-constructed server answers its first tool call correctly with no prior state, and a second fresh server sees a concurrent write | integration (`pg_conn`) | `uv run pytest engine/tests/test_idx_data_cold_start.py -x --run-integration` | ❌ W3 | ⬜ pending |
| 08-02-01, 08-06-01 | 02, 06 | 2, 4 | DSVC-05 | T-08-09 | Both servers are declared as local stdio subprocesses in `.mcp.json`; the process boundary is the auth (D-06) | static | `uv run pytest engine/tests/test_phase8_coverage.py -x --run-integration` | ❌ W7 | ⬜ pending |
| 08-06-02 | 06 | 4 | JRNL-01 | T-08-02, T-08-20 | Position state, policy, watchlist, open predictions and analysis artifacts are all readable by name; a path-traversal ticker is rejected | integration (`scratch_repo`) | `uv run pytest engine/tests/test_idx_journal_reads.py -x` | ❌ W4 | ⬜ pending |
| 08-03-01/02 | 03 | 2 | JRNL-02 | T-08-03, T-08-04 | Two writers racing on the same position: one commit, one loud `CASConflict`; the lock is `UnixFileLock` and self-releases on crash | integration (`scratch_repo`) | `uv run pytest engine/tests/test_idx_journal_cas.py::test_head_race engine/tests/test_idx_journal_cas.py::test_two_writers_one_commit -x` | ❌ W2 | ⬜ pending |
| 08-05-01 | 05 | 3 | JRNL-02 | T-08-03 | `daily_engine.py` and `record_override.py` commit behind the SAME advisory lock; push stays outside it | integration (`scratch_repo`) | `uv run pytest engine/tests/test_journal_lock_retrofit.py -x` | ❌ W3 | ⬜ pending |
| 08-03-01 | 03 | 2 | JRNL-03 | T-08-03 | A stale field-level read (blob sha mismatch) is rejected; the pre-edit blob survives a working-tree edit | integration (`scratch_repo`) | `uv run pytest engine/tests/test_idx_journal_cas.py::test_blob_race -x` | ❌ W2 | ⬜ pending |
| 08-08-01/02 | 08 | 6 | JRNL-04 | T-08-26, T-08-27 | One commit contains both the thesis and the ledger, or an injected failure leaves BOTH byte-identical; `thesis_hash` is the pre-edit blob | integration (`scratch_repo`) | `uv run pytest engine/tests/test_commit_decision.py::test_atomic_or_nothing engine/tests/test_commit_decision.py::test_thesis_hash_is_pre_edit -x` | ❌ W6 | ⬜ pending |
| 08-07-01 | 07 | 5 | JRNL-05 | T-08-06 | `rating`/`conviction` are absent from `UpdatePositionPatch.model_fields` and present on `CommitDecisionParams.model_fields` | unit (pure Pydantic) | `uv run pytest engine/tests/test_update_position_schema.py -x` | ❌ W5 | ⬜ pending |
| 08-07-02/03, 08-08-02 | 07, 08 | 5, 6 | JRNL-06 | — | Commit subjects match `journal(STATE-02)`, `journal(STATE-07)` and `journal(JRNL-04)`; the decision body carries `Prediction-Id:` and `Thesis-Hash:` trailers | unit | `uv run pytest engine/tests/test_commit_decision.py::test_commit_subject engine/tests/test_commit_decision.py::test_commit_body_has_trailers -x` | ❌ W6 | ⬜ pending |
| 08-05-02 | 05 | 3 | JRNL-07 | T-08-17, T-08-19 | `check_journal` lists every reason fast, writes nothing; `assert_journal_writable` raises rather than returning a success envelope | integration (`scratch_repo`) | `uv run pytest engine/tests/test_journal_health.py -x` | ❌ W3 | ⬜ pending |
| 08-06-02, 08-09-03 | 06, 09 | 4, 7 | INT-01 | T-08-33 | An ad-hoc chat question is answered from thesis + indicators + IPS limits with as-of and source on every figure | manual (live session) — see Manual-Only Verifications | operator checkpoint in 08-09 Task 3 | n/a | ⬜ pending |
| 08-08-02 | 08 | 6 | INT-02 | T-08-06 | One `commit_decision` call lands a DECISION event row AND an open prediction ledger row | integration (`scratch_repo`) | `uv run pytest engine/tests/test_commit_decision.py::test_decision_lands_in_both_stores -x` | ❌ W6 | ⬜ pending |
| 08-09-01/02 | 09 | 7 | all | all | Every gate above runs in CI on every push and cannot pass by skipping | integration | `uv run pytest engine/tests/test_phase8_coverage.py -q --run-integration` | ❌ W7 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky. `File Exists` column shows the wave that creates the test file. Task IDs, plans, waves and threat refs assigned by the planner 2026-08-25.*

---

## Wave 0 Requirements

- [ ] `engine/tests/test_idx_journal_cas.py` — covers JRNL-02/JRNL-03, reusing `scratch_repo`
- [ ] `engine/tests/test_idx_data_tools.py` + `test_idx_data_envelope.py` — covers DSVC-01/02/03, using FastMCP's in-memory `Client` (no subprocess needed for speed)
- [ ] `engine/tests/test_idx_data_no_general_query.py` — static schema check for DSVC-03
- [ ] `engine/tests/test_idx_data_cold_start.py` — DSVC-04, integration-marked
- [ ] `engine/tests/test_commit_decision.py` — covers JRNL-04/06, reusing `scratch_repo`
- [ ] `engine/tests/test_update_position_schema.py` — covers JRNL-05, pure Pydantic, no fixtures needed
- [ ] Framework install: `uv add "fastmcp>=3.4.5,<4" "filelock>=3.32,<4"` — both are runtime dependencies (`mcp/idx_data/server.py` and `mcp/idx_journal/server.py` import them directly; `fastmcp`'s `Client` is also needed at test time)
- [ ] No new fixture files needed beyond `conftest.py`'s existing `scratch_repo`/`scratch_remote`/`pg_conn` fixtures — this phase reuses established fixture patterns

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Both servers launch correctly via `.mcp.json` inside a real Claude Code session and respond to a live chat question | INT-01 | Requires an actual Claude Code session driving stdio JSON-RPC against the spawned subprocess — not reproducible headlessly in pytest | Add both servers to `.mcp.json`, start a Claude Code session in this repo, ask a real ad-hoc question about a tracked holding (e.g. "what's BBCA's latest RSI and does it breach any IPS limit"), confirm the answer cites `as_of`/`source` and reads correctly |
| An unreachable journal aborts the caller rather than producing unpersistable analysis | JRNL-07 | Requires actually killing/blocking the journal process mid-session and observing the caller's behavior in a live tool-call context | Manually stop the idx-journal server process (or point its DSN at an unreachable host) mid-session, attempt a `commit_decision()` call, confirm the call fails loudly with no partial write rather than silently no-oping |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 60s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-08-25 by the planner. Every requirement has an automated command except INT-01, which is manual-only by construction (a live Claude Code session driving stdio JSON-RPC is not reproducible headlessly) and is covered by the blocking operator checkpoint in 08-09 Task 3.
