---
phase: 25
slug: a2-integration-with-ta-evidence
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-10-12
---

# Phase 25 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest + syrupy; `pytest.mark.integration` for DB tests |
| **Config file** | `pyproject.toml`, `engine/tests/conftest.py` |
| **Quick run command** | `uv run pytest engine/tests -q -k "technical or ta_catalog or a2 or analysis_artifact or citation or agent_definitions"` |
| **Full suite command** | `uv run pytest -q` (plus `uv run ruff check engine/ mcp_servers/` and `uv run mypy`) |
| **Estimated runtime** | ~120 seconds |

## Sampling Rate

- **After every task commit:** quick run command
- **After every plan wave:** full suite + `uv run python -m engine.checks.analysis_artifacts`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 120 seconds

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------------|-----------|-------------------|-------------|--------|
| TBD (planner fills) | — | — | PIPE-19 | Only A2 holds tools; bounded projection; `data=None` on stale | unit/integration | `uv run pytest engine/tests/test_agent_definitions.py engine/tests/test_technical_tools.py -q` | ❌ W0 | ⬜ pending |
| TBD | — | — | PIPE-20 | Numeric Decimal equality per TA evidence type; tamper → MISMATCH | unit | `uv run pytest engine/tests/test_ta_catalog.py engine/tests/test_ta_evidence_check.py -q` | ❌ W0 | ⬜ pending |
| TBD | — | — | PIPE-21 | No rating/valuation vocabulary reachable | unit | `uv run pytest engine/tests/test_a2_ta_discipline.py -q` | ❌ W0 | ⬜ pending |
| TBD | — | — | PIPE-22 | Length/hedge caps reject synthetic violations; maximal conforming artifact accepted | unit | same | ❌ W0 | ⬜ pending |

## Wave 0 Requirements

- [ ] `engine/tests/test_ta_catalog.py`, `test_ta_evidence_check.py`, `test_technical_tools.py`, `test_a2_ta_discipline.py`
- [ ] Update `_real_server_tool_names` mirror in `test_agent_definitions.py`; add `test_only_a2_holds_technical_tools`
- [ ] A2 threshold constants decided before boundary tests are written

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Cap thresholds sane on real runs | PIPE-22 | Needs real A2 runs | Run A2 on a few tickers; confirm no false rejects |

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 120s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
