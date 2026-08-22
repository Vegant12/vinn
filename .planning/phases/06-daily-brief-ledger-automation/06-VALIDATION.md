---
phase: 06
slug: daily-brief-ledger-automation
status: reconciled
nyquist_compliant: true
wave_0_complete: true
created: 2026-08-22
---

# Phase 06 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 (per `pyproject.toml`), config in `[tool.pytest.ini_options]` |
| **Config file** | `pyproject.toml` (`testpaths = ["engine/tests"]`, `addopts = "-q --strict-markers"`, `integration` marker for live-Postgres tests) |
| **Quick run command** | `uv run pytest engine/tests/test_<new_module>.py -x` |
| **Full suite command** | `uv run pytest` (unit); `uv run pytest --run-integration` for live-DB tests |
| **Estimated runtime** | ~10-30 seconds (unit); live-DB integration tests add ~10-60s depending on fixture size |

---

## Sampling Rate

- **After every task commit:** Run the targeted `uv run pytest engine/tests/test_<module>.py -x`
- **After every plan wave:** Run `uv run pytest` (full unit suite; skip `integration`-marked tests unless a live DSN is set, matching existing CI job split)
- **Before `/gsd-verify-work`:** Full suite green (including a new phase-coverage test analogous to `engine/tests/test_phase5_coverage.py`, scoped to Phase 6's live-Postgres/git artifacts)
- **Max feedback latency:** 30 seconds per task

---

## Per-Task Verification Map

*Reconciled against the final PLAN.md files, 2026-08-22.*

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 06-01-01 | 01 | 1 | OVR-01/02 | T-06-01 | Free-text reason enforced at schema level; no Literal on `reason` | unit | `uv run pytest engine/tests/test_record_override.py -x` | created by task (tdd) | ⬜ pending |
| 06-01-02 | 01 | 1 | OVR-01/03 | T-06-02/03/05 | argv-list subprocess; append-only JSONL; never writes muted_triggers.yml | unit + git scratch repo | `uv run pytest engine/tests/test_record_override.py -x` | created by task (tdd) | ⬜ pending |
| 06-01-03 | 01 | 1 | OVR-03 | — | Override log documented, incl. no-mutation rule | doc grep | `uv run pytest engine/tests/test_policy_docs.py -q` | ✅ exists | ⬜ pending |
| 06-02-01 | 02 | 1 | LEDGER-04 | T-06-06/09 | Graded-fields whitelist; regrading refused; validate-then-write | unit | `uv run pytest engine/tests/test_ledger_store.py -x` | created by task (tdd) | ⬜ pending |
| 06-02-02 | 02 | 1 | LEDGER-04 | T-06-07/08/10 | Bound SQL params; no substituted price; per-row error containment | unit + integration | `uv run pytest engine/tests/test_daily_grading.py -x` | created by task (tdd) | ⬜ pending |
| 06-03-01 | 03 | 1 | BRIEF-08 | T-06-13 | Field-dependency map exhaustive over TRIGGER_IDS | unit | `uv run pytest engine/tests/test_brief_gaps.py -x` | created by task (tdd) | ⬜ pending |
| 06-03-02 | 03 | 1 | BRIEF-08/09 | T-06-11/12/14 | Structural retained-but-hidden; blocking only on the fired trigger's own fields | unit | `uv run pytest engine/tests/test_brief_gaps.py -x` | created by task (tdd) | ⬜ pending |
| 06-04-01 | 04 | 2 | LEDGER-05/06 | T-06-15 | Threshold read from conviction-scale.yml, never a literal | unit | `uv run pytest engine/tests/test_scorecard.py -x` | created by task (tdd) | ⬜ pending |
| 06-04-02 | 04 | 2 | LEDGER-05/06 | T-06-16/17 | GOV-05 header; FORBIDDEN_WORDS vocabulary gate | unit + artifact grep | `uv run pytest engine/tests/test_scorecard.py -x` | created by task (tdd) | ⬜ pending |
| 06-05-01 | 05 | 2 | LEDGER-07 | T-06-19/20/21 | security_id matching; HOLDING filter; parse errors annotated not raised | unit | `uv run pytest engine/tests/test_ledger_coverage.py -x` | created by task (tdd) | ⬜ pending |
| 06-05-02 | 05 | 2 | LEDGER-07 | T-06-22 | Warning visible in CI; `--strict` promotion path exists | CI wiring | `uv run python -m engine.checks.ledger_coverage` | ✅ after 06-05-01 | ⬜ pending |
| 06-06-01 | 06 | 2 | BRIEF-03/04 | T-06-27 | Tracked-universe label; decisions/no-action partition | unit | `uv run pytest engine/tests/test_brief_render.py -x` | created by task (tdd) | ⬜ pending |
| 06-06-02 | 06 | 2 | BRIEF-02/03/04/05 | T-06-23/24/26 | Evidence verbatim; pre-formatted risk units untouched; GOV-05 header | unit | `uv run pytest engine/tests/test_brief_render.py -x` | created by task (tdd) | ⬜ pending |
| 06-06-03 | 06 | 2 | BRIEF-06/07/08/09 | T-06-25 | Structural gaps unrenderable via `gaps.visible`; refusal block explicit | unit + golden snapshot | `uv run pytest engine/tests/test_brief_render.py -x` | created by task (tdd) | ⬜ pending |
| 06-07-01 | 07 | 3 | BRIEF-03/06/08 | T-06-30/31 | Bound params only; tracked scope reported with the number; degrade to None | integration | `uv run pytest engine/tests/test_brief_load.py -x --run-integration` | created by task (tdd) | ⬜ pending |
| 06-07-02 | 07 | 3 | BRIEF-05/07 | T-06-28/29/32 | Schema-derived column lists; regeneration cannot fabricate a refusal | integration | `uv run pytest engine/tests/test_brief_load.py -x --run-integration` | created by task (tdd) | ⬜ pending |
| 06-08-01 | 08 | 4 | BRIEF-01/02, LEDGER-04/05 | T-06-33..37/39 | Explicit `git add` paths; no empty commit; no LLM/MCP import; step containment | integration + git | `uv run pytest engine/tests/test_daily_engine.py -x --run-integration` | created by task (tdd) | ⬜ pending |
| 06-08-02 | 08 | 4 | BRIEF-01/02, LEDGER-05/06 | T-06-38 | ROADMAP criteria asserted against real artifacts, skip-when-absent | integration | `uv run pytest engine/tests/test_phase6_coverage.py -q --run-integration` | created by task (tdd) | ⬜ pending |
| 06-08-03 | 08 | 4 | — | — | Operating procedures and honest limits recorded | doc grep | `uv run python -m engine.checks.repo_hygiene` | ✅ exists | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

**Wave 0 note:** no separate Wave 0 plan was created. Every code-producing task carries
`tdd="true"` with an explicit `<behavior>` block and creates its own test file in the same task,
so each task's `<automated>` command is runnable at verification time. Splitting the test stubs
into a standalone Wave 0 plan would have produced a file conflict with every downstream plan
(each would touch the same test file) for no sampling benefit.

## Manual-Only Verifications

*None identified — all phase behaviors (brief rendering, grading wiring, scorecard, override log, CI check) are unit/integration testable against fixtures or a live-but-local Postgres/git state. If the planner identifies a genuinely manual step (e.g. operator visually reviewing the first real brief), it should be added here rather than left unverified.*

---

## Validation Sign-Off

- [x] All 19 tasks have an `<automated>` verify command
- [x] Sampling continuity: every task carries its own automated command; no gaps
- [x] Wave 0 covered in-plan by `tdd="true"` tasks that create their own test files
- [x] No watch-mode flags
- [x] Feedback latency < 30s (targeted per-module pytest runs)
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** reconciled against the eight final PLAN.md files, 2026-08-22
