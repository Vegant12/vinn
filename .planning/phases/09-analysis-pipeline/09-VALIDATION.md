---
phase: 9
slug: analysis-pipeline
status: draft
nyquist_compliant: false
wave_0_complete: false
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
| **Quick run command** | `uv run pytest engine/tests/test_routing.py engine/tests/test_write_analysis_artifact.py -x` (new files, Wave 0) |
| **Full suite command** | `uv run pytest engine/tests/` |
| **Estimated runtime** | ~30 seconds |

---

## Sampling Rate

- **After every task commit:** Run the specific new test file(s) for that task
- **After every plan wave:** Run `uv run pytest engine/tests/`
- **Before `/gsd-verify-work`:** Full suite must be green, plus a real (non-mocked) `claude -p --agent a2 ...` dry run against a fixture ticker, asserting `permission_denials == []` and `is_error: false` — the literal Spike-3-in-context proof Phase 9's Success Criteria #1 demands.
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 09-XX-XX | TBD | TBD | PIPE-01 | — | Empty trigger set dispatches nothing, spends nothing | unit | `pytest engine/tests/test_daily_engine.py::test_llm_step_skipped_when_no_triggers -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-02 | — | Trigger class routes to analyst via `routing.yml`, data-only | unit | `pytest engine/tests/test_routing.py -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-03 | — | ≤2 analysts/ticker; >2 escalates | unit | `pytest engine/tests/test_routing.py::test_escalation_cap -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-04 | T-9-01 | Analysts isolated, cannot read siblings | integration (process-boundary + tool-allowlist assertion) | `pytest engine/tests/test_agent_isolation.py -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-05/07 | T-9-01 | Rating vocabulary / empty data_gaps rejected | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_rejects_rating_vocabulary -x` / `::test_rejects_empty_data_gaps -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-06 | — | Every figure carries `data_asof` | unit (schema) | `pytest engine/tests/test_write_analysis_artifact.py::test_requires_data_asof -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-08/09 | — | Citations resolved against source values | unit | `pytest engine/tests/test_citation_resolver.py -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-10 | — | Disconfirming-evidence mandatory, non-empty | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_r3_requires_disconfirming_evidence -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-11/13 | — | INTACT appends event, no rating change | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_intact_appends_review_event -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-12 | — | Status change with no D-tier → `PENDING_DECISION` | unit | `pytest engine/tests/test_pending_decision.py -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-14 | — | No action within 5 trading days unless always-escalating | unit (reuses Phase 5's calendar oracle) | `pytest engine/tests/test_cooling_off.py -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-15 | T-9-03 | Token spend checked pre-run, aborts on breach | unit | `pytest engine/tests/test_budget_gate.py -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-16 | — | Sustained high escalation rate → miscalibration report, not escalation | unit | `pytest engine/tests/test_miscalibration.py -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-17 | — | Journal unreachable aborts before spend | unit | `pytest engine/tests/test_daily_engine.py::test_pipe17_preflight_abort -x` | ❌ W0 | ⬜ pending |
| 09-XX-XX | TBD | TBD | PIPE-18 | — | Rerun overwrites, date-stamped paths | unit | `pytest engine/tests/test_write_analysis_artifact.py::test_rerun_overwrites -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*
*Task IDs and wave/plan assignments are TBD — the planner fills these in against the actual plan/task breakdown.*

---

## Wave 0 Requirements

- [ ] `engine/tests/test_routing.py` — covers PIPE-02/03
- [ ] `engine/tests/test_write_analysis_artifact.py` — covers PIPE-05/06/07/10/18
- [ ] `engine/tests/test_citation_resolver.py` — covers PIPE-08/09
- [ ] `engine/tests/test_pending_decision.py` — covers PIPE-12
- [ ] `engine/tests/test_cooling_off.py` — covers PIPE-14
- [ ] `engine/tests/test_budget_gate.py` — covers PIPE-15
- [ ] `engine/tests/test_miscalibration.py` — covers PIPE-16
- [ ] `engine/tests/test_agent_isolation.py` — covers PIPE-04
- [ ] `.claude/agents/{a2,a4,a5,r3}.md` and `.claude/mcp-configs/{a-tier,r3}.json` — needed before the real subprocess dry run in the phase gate can run at all

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|--------------------|
| Spike 3 real-world proof — a scheduled `launchd` run reaches both MCP servers and lands a signed commit with no blocking approval prompt | PIPE (Success Criteria #1) | Requires an actual `launchd`-triggered invocation on the production host, not just a `claude -p` dry run in CI/dev | Wait for (or manually trigger) a real scheduled run; inspect its git commit and confirm no interactive approval was required |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
