---
phase: 9
slug: analysis-pipeline
status: planned
nyquist_compliant: true
wave_0_complete: true
created: 2026-08-25
---

# Phase 9 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 (existing, `[tool.pytest.ini_options] testpaths = ["engine/tests"]`) |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `uv run pytest engine/tests/test_routing.py engine/tests/test_analysis_artifact.py engine/tests/test_citation_resolver.py -x` (the three purest gates) |
| **Full suite command** | `uv run pytest engine/tests/` |
| **Estimated runtime** | ~30 seconds |

---

## Sampling Rate

- **After every task commit:** Run the specific new test file(s) for that task
- **After every plan wave:** Run `uv run pytest engine/tests/`
- **Before `/gsd-verify-work`:** the full suite green, `uv run python -m engine.checks.analysis_artifacts` exiting 0, and plan 09-14's real end-to-end run recorded in `09-SIGNOFF.md` — the literal Spike-3-in-context proof Success Criterion #1 demands, extended to the whole pipeline rather than one agent.
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 09-12-01 | 09-12 | 7 | PIPE-01 | T-09-63 | Empty trigger set dispatches nothing, spends nothing | unit | `pytest engine/tests/test_daily_engine.py::test_llm_step_skipped_when_no_triggers -x` | ❌ W7 | ⬜ pending |
| 09-11-02 | 09-11 | 6 | PIPE-01 | T-09-63 | `dispatch` over an empty plan spawns zero processes | unit | `pytest engine/tests/test_dispatch.py -x -k "empty or no_trigger"` | ❌ W6 | ⬜ pending |
| 09-02-01 | 09-02 | 2 | PIPE-02 | T-09-06 | Trigger class routes to analyst via `routing.yml`, data-only; a missing row fails at load | unit | `pytest engine/tests/test_routing.py -x` | ❌ W2 | ⬜ pending |
| 09-02-02 | 09-02 | 2 | PIPE-03 | T-09-08 | ≤2 analysts/ticker; a third distinct analyst escalates with zero tokens | unit | `pytest engine/tests/test_routing.py::test_escalation_cap -x` | ❌ W2 | ⬜ pending |
| 09-11-02 | 09-11 | 6 | PIPE-03 | T-09-08 | An escalated ticker spawns no subprocess | unit | `pytest engine/tests/test_dispatch.py -x -k "escalat"` | ❌ W6 | ⬜ pending |
| 09-01-01 | 09-01 | 1 | PIPE-04 | T-09-01 | `r3.json` names only `idx-journal`; tier blocks match `.mcp.json` | unit | `pytest engine/tests/test_mcp_tier_configs.py -x` | ❌ W1 | ⬜ pending |
| 09-09-03 | 09-09 | 5 | PIPE-04 | T-09-43, T-09-45 | No A-tier allowlist has `read_analysis_artifacts`; r3 has no `idx-data` tool | unit | `pytest engine/tests/test_agent_definitions.py -x` | ❌ W5 | ⬜ pending |
| 09-11-03 | 09-11 | 6 | PIPE-04 | T-09-57, T-09-58 | Separate OS process per agent; no `--bare`; R3 scoped to `r3.json` | integration (process-boundary + allowlist) | `pytest engine/tests/test_agent_isolation.py -x` | ❌ W6 | ⬜ pending |
| 09-03-01 | 09-03 | 2 | PIPE-05 | T-09-11 | Rating/valuation vocabulary in an A-tier artifact is unconstructible | unit | `pytest engine/tests/test_analysis_artifact.py::test_rejects_rating_vocabulary -x` | ❌ W2 | ⬜ pending |
| 09-08-02 | 09-08 | 4 | PIPE-05 | T-09-36 | The tool boundary refuses it as a `ToolError` | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_rejects_rating_vocabulary -x` | ❌ W4 | ⬜ pending |
| 09-03-01 | 09-03 | 2 | PIPE-06 | T-09-13 | Every `Finding` carries its own `as_of` and `source`; both required | unit (schema) | `pytest engine/tests/test_analysis_artifact.py::test_requires_data_asof -x` | ❌ W2 | ⬜ pending |
| 09-08-02 | 09-08 | 4 | PIPE-06 | T-09-13 | The tool refuses an undated figure | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_requires_data_asof -x` | ❌ W4 | ⬜ pending |
| 09-03-01 | 09-03 | 2 | PIPE-07 | T-09-11 | `data_gaps=[]` is a schema violation for every tier | unit | `pytest engine/tests/test_analysis_artifact.py::test_rejects_empty_data_gaps -x` | ❌ W2 | ⬜ pending |
| 09-08-02 | 09-08 | 4 | PIPE-07 | T-09-11 | The tool refuses it as a `ToolError` | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_rejects_empty_data_gaps -x` | ❌ W4 | ⬜ pending |
| 09-06-02 | 09-06 | 3 | PIPE-08 | T-09-27 | A numeric figure in R3's prose that no citation asserts is reported | unit | `pytest engine/tests/test_citation_resolver.py -x` | ❌ W3 | ⬜ pending |
| 09-06-01 | 09-06 | 3 | PIPE-09 | T-09-26, T-09-28 | A real citation with a wrong number resolves as MISMATCH, not OK; units compared | unit | `pytest engine/tests/test_citation_resolver.py -x` | ❌ W3 | ⬜ pending |
| 09-08-02 | 09-08 | 4 | PIPE-09 | T-09-38 | The tool refuses an R3 write whose citation mismatches its source | unit | `pytest engine/tests/test_write_analysis_artifact.py -x -k "citation or mismatch"` | ❌ W4 | ⬜ pending |
| 09-03-01 | 09-03 | 2 | PIPE-10 | T-09-11 | R3 without a non-empty disconfirming-evidence section is unconstructible | unit | `pytest engine/tests/test_analysis_artifact.py::test_r3_requires_disconfirming_evidence -x` | ❌ W2 | ⬜ pending |
| 09-08-02 | 09-08 | 4 | PIPE-10 | T-09-11 | The tool refuses it | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_r3_requires_disconfirming_evidence -x` | ❌ W4 | ⬜ pending |
| 09-03-01 | 09-03 | 2 | PIPE-11 | T-09-12 | R3 must set `thesis_status`; an A-tier agent may not | unit | `pytest engine/tests/test_analysis_artifact.py -x -k "thesis_status"` | ❌ W2 | ⬜ pending |
| 09-09-02 | 09-09 | 5 | PIPE-11 | T-09-46 | R3 reads `get_position` + `read_analysis_artifacts`, never `idx-data` | unit | `pytest engine/tests/test_agent_definitions.py -x -k "r3"` | ❌ W5 | ⬜ pending |
| 09-08-01 | 09-08 | 4 | PIPE-12 | — | `PENDING_DECISION` is a valid `EventType`; the vocabulary stays closed | unit | `pytest engine/tests/test_write_analysis_artifact.py -x -k "event_type or vocabulary"` | ❌ W4 | ⬜ pending |
| 09-10-01 | 09-10 | 5 | PIPE-12 | T-09-51, T-09-52 | Open until a later `DECISION` row; `REVIEW` does not resolve it | unit | `pytest engine/tests/test_pending_decision.py -x` | ❌ W5 | ⬜ pending |
| 09-10-02 | 09-10 | 5 | PIPE-13 | T-09-54 | INTACT appends `REVIEW` and leaves frontmatter byte-identical; the item renders on quiet days | unit | `pytest engine/tests/test_pending_decision.py -x` | ❌ W5 | ⬜ pending |
| 09-09-02 | 09-09 | 5 | PIPE-13 | T-09-44 | R3's allowlist has no `commit_decision` or `update_position` | unit | `pytest engine/tests/test_agent_definitions.py -x -k "r3"` | ❌ W5 | ⬜ pending |
| 09-04-02 | 09-04 | 2 | PIPE-14 | T-09-20, T-09-21 | Suppressed at ≤5 trading days; released at 6; always-escalating overrides | unit (calendar oracle) | `pytest engine/tests/test_cooling_off.py -x` | ❌ W2 | ⬜ pending |
| 09-04-01 | 09-04 | 2 | PIPE-15 | T-09-17, T-09-18 | Ceilings parsed fail-closed; trailing-month breach aborts pre-spend | unit | `pytest engine/tests/test_budget_gate.py -x` | ❌ W2 | ⬜ pending |
| 09-11-02 | 09-11 | 6 | PIPE-15 | T-09-60 | The per-run ceiling stops the next spawn mid-run | unit | `pytest engine/tests/test_dispatch.py -x -k "ceiling"` | ❌ W6 | ⬜ pending |
| 09-05-01 | 09-05 | 3 | PIPE-16 | T-09-22 | >30% trailing rate breaches the gate; <20 evaluated days cannot breach | unit | `pytest engine/tests/test_miscalibration.py -x` | ❌ W3 | ⬜ pending |
| 09-12-01 | 09-12 | 7 | PIPE-16 | T-09-67 | A breached gate files the report and skips dispatch; a KPI-only breach still dispatches | unit | `pytest engine/tests/test_daily_engine.py -x -k "escalation or miscalib"` | ❌ W7 | ⬜ pending |
| 09-12-01 | 09-12 | 7 | PIPE-17 | T-09-64 | An unwritable journal aborts before any token is spent | unit | `pytest engine/tests/test_daily_engine.py::test_pipe17_preflight_abort -x` | ❌ W7 | ⬜ pending |
| 09-11-02 | 09-11 | 6 | PIPE-17 | T-09-62 | `dispatch.py` runs no git command and writes no file | unit | `pytest engine/tests/test_dispatch.py -x` | ❌ W6 | ⬜ pending |
| 09-08-02 | 09-08 | 4 | PIPE-18 | T-09-37, T-09-39 | Date-stamped path; a rerun overwrites; an identical rerun commits nothing | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_rerun_overwrites -x` | ❌ W4 | ⬜ pending |
| 09-13-01 | 09-13 | 8 | PIPE-05/06/07/10/18 | T-09-70, T-09-71 | Every COMMITTED artifact re-validated in CI; path/content mismatch caught | check | `uv run python -m engine.checks.analysis_artifacts` | ❌ W8 | ⬜ pending |
| 09-13-03 | 09-13 | 8 | PIPE-01..18 | T-09-72 | Every requirement is bound to a test, a plan and a CI step | unit | `pytest engine/tests/test_phase9_coverage.py -x` | ❌ W8 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*
*Task IDs are `{plan}-{task}`. Wave numbers match each plan's `wave:` frontmatter. `❌ W<n>` means the test file is created in that wave and does not exist before it.*

---

## Wave 0 Requirements

Phase 9 has no separate Wave 0: every test file is created in the same plan and the same task as
the code it covers, using `tdd="true"` tasks whose `<behavior>` block states the expectations
before the implementation. The file-creation wave for each is recorded in the `File Exists`
column above.

| Test file | Created by | Wave | Covers |
|---|---|---|---|
| `engine/tests/test_mcp_tier_configs.py` | 09-01 T1 | 1 | PIPE-04 (tier scoping) |
| `engine/tests/test_cli_result.py` | 09-01 T2 | 1 | PIPE-15 (usage parsing) |
| `engine/tests/test_routing.py` | 09-02 T1/T2 | 2 | PIPE-02, PIPE-03 |
| `engine/tests/test_analysis_artifact.py` | 09-03 T1 | 2 | PIPE-05, 06, 07, 10, 11 |
| `engine/tests/test_artifact_io.py` | 09-03 T2 | 2 | PIPE-18 (path convention, round trip) |
| `engine/tests/test_budget_gate.py` | 09-04 T1 | 2 | PIPE-15 |
| `engine/tests/test_cooling_off.py` | 09-04 T2 | 2 | PIPE-14 |
| `engine/tests/test_miscalibration.py` | 09-05 T1/T2 | 3 | PIPE-16 |
| `engine/tests/test_citation_resolver.py` | 09-06 T1/T2 | 3 | PIPE-08, PIPE-09 |
| `engine/tests/test_write_analysis_artifact.py` | 09-08 T1/T2 | 4 | PIPE-05..10, 12, 17, 18 |
| `engine/tests/test_agent_definitions.py` | 09-09 T3 | 5 | PIPE-04, 11, 13 |
| `engine/tests/test_pending_decision.py` | 09-10 T1/T2 | 5 | PIPE-12, PIPE-13 |
| `engine/tests/test_dispatch.py` | 09-11 T1/T2 | 6 | PIPE-01, 03, 04, 15, 17 |
| `engine/tests/test_agent_isolation.py` | 09-11 T3 | 6 | PIPE-04 |
| `engine/tests/test_daily_engine.py` (extended) | 09-12 T1/T2 | 7 | PIPE-01, 14, 15, 16, 17 |
| `engine/tests/test_phase9_coverage.py` | 09-13 T1/T3 | 8 | all eighteen |

Non-code deliverables that must exist before the phase gate can run at all — each asserted by
`engine/tests/test_phase9_coverage.py` Test 13:

- [ ] `.claude/agents/{a2,a4,a5,r3}.md` (09-09)
- [ ] `.claude/mcp-configs/{a-tier,r3}.json` (09-01)
- [ ] `policy/routing.yml` (09-02)
- [ ] `policy/IPS.md` `## LLM Run Ceilings` (09-04, revised 09-07)

---

## Manual-Only Verifications

| Behavior | Requirement | Plan | Why Manual | Test Instructions |
|----------|-------------|------|------------|--------------------|
| Spike 3: a headless `claude -p` session reaches both MCP servers with no blocking approval prompt, from the production host | Success Criterion #1; PIPE-04, PIPE-17 | 09-07 | Spends real subscription tokens and needs the operator's own logged-in CLI; D-02 forbids substituting a metered API key | `uv run python scripts/spike3_probe.py`; assert exit 0, `permission_denials == []`, and that no prompt appeared. Verdict recorded in `09-SPIKE3.md` |
| Real per-session MCP connection overhead, in tokens, against this repo's actual server set | PIPE-15 | 09-07 | Only measurable by running a real session | Read `spike3/summary.json`; compare against the 70,000-token assumption in `policy/IPS.md`'s derivation and revise the ceilings by the plan's mechanical rule if exceeded |
| A real triggered date processed end to end: real agents dispatched, real artifacts committed, real event rows appended | Success Criteria #2–#5; PIPE-01, 04, 11, 15, 17, 18 | 09-14 | Spends real tokens and commits model-authored analysis that becomes cited evidence for every future R3 run | Follow 09-14 Task 1's seven steps; `uv run python -m engine.checks.analysis_artifacts` must exit 0 against the artifacts a model actually wrote |
| Whether the committed `analysis/**` artifacts are useful or noise, and whether they should stay in the repository | Success Criteria #3–#5 | 09-14 | A judgement only the operator can make | 09-14 Task 3: read each artifact, decide, and name any path to remove |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify — every one of the 34 tasks across the 14 plans, verified by the planner
- [x] Sampling continuity: no 3 consecutive tasks without automated verify — the four checkpoint tasks (09-07 T1/T3, 09-14 T1/T3) are each adjacent to an automated task in the same plan
- [x] Wave 0 covers all MISSING references — no separate Wave 0; each test file is created by the same `tdd="true"` task as its code, mapped above
- [x] No watch-mode flags — every command is a single `pytest -x` or a `uv run python -m` check
- [x] Feedback latency < 30s — all suites are offline; the Postgres and live-CLI tests are `integration`-marked and skip by default
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** planned 2026-08-25 by the phase planner. Task IDs and waves reflect the 14-plan breakdown in `.planning/ROADMAP.md`.
