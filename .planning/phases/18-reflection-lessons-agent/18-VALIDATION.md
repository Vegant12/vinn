---
phase: 18
slug: reflection-lessons-agent
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-10-03
---

# Phase 18 — Validation Strategy

> Per-phase validation contract. Full test map lives in 18-RESEARCH.md § Validation Architecture.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest, ruff, mypy strict on `engine/` |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `uv run pytest engine/tests/test_lessons_*.py engine/tests/test_policy_docs.py -q` |
| **Full suite command** | `uv run pytest -q && uv run ruff check engine/ mcp_servers/ && uv run mypy` |

## Sampling Rate

- **After every task commit:** quick run
- **After every plan wave:** full suite
- **Before `/gsd-verify-work`:** full suite green

## Per-Task Verification Map

| Req | Test | Command | Status |
|-----|------|---------|--------|
| REFL-01 | evidence gatherer, write_lessons CAS | `pytest engine/tests/test_lessons_evidence.py engine/tests/test_lessons_write.py` | ⬜ pending |
| REFL-02 | get_lessons filter/cap, r3 allowlist | `pytest engine/tests/test_lessons_select.py engine/tests/test_agent_definitions.py` | ⬜ pending |
| REFL-05 | lesson schema separation + citation | `pytest engine/tests/test_lesson_schema.py` | ⬜ pending |
| REFL-06 | floor from IPS | `pytest engine/tests/test_lesson_schema.py engine/tests/test_policy_docs.py` | ⬜ pending |
| REFL-07 | banner count, banned terms | `pytest engine/tests/test_lessons_policy.py` | ⬜ pending |

## Wave 0 Requirements

- [ ] test files above, temp-git-repo fixture helper, fixture lessons files (valid, floor-violating, banned-term, stale banner)
- [ ] update pinned tool-list and agent-roster tests

## Manual-Only Verifications

None planned.

## Validation Sign-Off

- [ ] All tasks have automated verify or Wave 0 dependencies
- [ ] `nyquist_compliant: true` set after plan check

**Approval:** pending
