---
phase: 19
slug: backlog-seeds-manual-disclosure-quarterly-de-cumulation
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-10-04
---

# Phase 19 — Validation Strategy

> Full test map lives in 19-RESEARCH.md § Validation Architecture.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest + syrupy; ruff; mypy strict on `engine/` |
| **Config file** | `pyproject.toml` |
| **Quick run command** | `uv run python -m pytest engine/tests/test_manual_kpi*.py engine/tests/test_ratios*.py engine/tests/test_idx_data_no_general_query.py engine/tests/test_phase8_coverage.py engine/tests/test_agent_definitions.py -q` |
| **Full suite command** | `uv run python -m pytest -q` (3 known pre-existing failures: test_phase9_coverage x2, test_spike_idx_access resume) |

## Sampling Rate

- **After every task commit:** quick run
- **After every plan wave:** full suite
- **Before `/gsd-verify-work`:** full suite green apart from the known failures

## Per-Task Verification Map

| Req | Test | Command | Status |
|-----|------|---------|--------|
| DATA-19 | schema, CLI, ETL loader, MCP tool, pins | `pytest engine/tests/test_manual_kpi_schema.py engine/tests/test_manual_kpi_entry.py engine/tests/test_manual_kpis_etl.py engine/tests/test_idx_data_no_general_query.py engine/tests/test_phase8_coverage.py engine/tests/test_agent_definitions.py` | ⬜ pending |
| DATA-19 | CBDK first consumer | operator checkpoint, live `get_manual_kpis CBDK` | ⬜ manual |
| IND-08 | de-cumulation + golden identity + _q rows | `pytest engine/tests/test_ratios_decumulation.py engine/tests/test_ratios.py engine/tests/test_fundamental_ratios_schema.py` | ⬜ pending |

## Wave 0 Requirements

- [ ] test_manual_kpi_schema.py, test_manual_kpi_entry.py, test_manual_kpis_etl.py
- [ ] test_ratios_decumulation.py + compact real-payload JSON fixture + snapshot
- [ ] update pinned tool lists/counts and the A4-only allowlist test

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Instructions |
|----------|-------------|-----------|--------------|
| CBDK real pre-sales entry readable via get_manual_kpis | DATA-19 | needs real figure + source URL from operator | operator enters via CLI, then calls tool |

**Approval:** pending
