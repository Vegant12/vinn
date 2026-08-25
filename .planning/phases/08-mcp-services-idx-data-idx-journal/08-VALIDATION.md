---
phase: 8
slug: mcp-services-idx-data-idx-journal
status: draft
nyquist_compliant: false
wave_0_complete: false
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
| 08-xx-xx | TBD | 0 | DSVC-01 | — | Each of the ~13 idx-data tools returns correctly-shaped data for a known fixture ticker | unit (FastMCP in-memory `Client`) | `uv run pytest engine/tests/test_idx_data_tools.py -x` | ❌ W0 | ⬜ pending |
| 08-xx-xx | TBD | 0 | DSVC-02 | — | Every tool response envelope carries non-null `as_of`/`source`, or explicit `data=None` on a gap | unit | `uv run pytest engine/tests/test_idx_data_envelope.py -x` | ❌ W0 | ⬜ pending |
| 08-xx-xx | TBD | 0 | DSVC-03 | — | No tool accepts a free-form query/filter dict; tool signatures are typed scalars only | static/schema check | `uv run pytest engine/tests/test_idx_data_no_general_query.py -x` | ❌ W0 | ⬜ pending |
| 08-xx-xx | TBD | 0 | DSVC-04 | — | A freshly-constructed server (simulating cold start) answers its first tool call correctly with no prior state | integration (`pg_conn`) | `uv run pytest engine/tests/test_idx_data_cold_start.py -x --run-integration` | ❌ W0 | ⬜ pending |
| 08-xx-xx | TBD | 0 | JRNL-02 | T-8-CAS | Two writers racing on the same position: the second correctly detects the moved HEAD and aborts | integration (`scratch_repo`) | `uv run pytest engine/tests/test_idx_journal_cas.py::test_head_race -x` | ❌ W0 | ⬜ pending |
| 08-xx-xx | TBD | 0 | JRNL-03 | T-8-CAS | A stale field-level read (blob sha mismatch even when HEAD is unchanged) is rejected | integration (`scratch_repo`) | `uv run pytest engine/tests/test_idx_journal_cas.py::test_blob_race -x` | ❌ W0 | ⬜ pending |
| 08-xx-xx | TBD | 0 | JRNL-04 | — | `commit_decision()` failing validation before touching disk leaves frontmatter and ledger byte-identical (atomicity) | integration (`scratch_repo`) | `uv run pytest engine/tests/test_commit_decision.py::test_atomic_or_nothing -x` | ❌ W0 | ⬜ pending |
| 08-xx-xx | TBD | 0 | JRNL-05 | — | `update_position` rejects a patch containing `rating` or `conviction` at the Pydantic validation layer | unit | `uv run pytest engine/tests/test_update_position_schema.py -x` | ❌ W0 | ⬜ pending |
| 08-xx-xx | TBD | 0 | JRNL-06 | — | Commit message matches the `journal(JRNL-04): ...` convention | unit | `uv run pytest engine/tests/test_commit_decision.py::test_commit_subject -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky. Task IDs/plan/wave are TBD — the planner fills these in once tasks are assigned.*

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

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
