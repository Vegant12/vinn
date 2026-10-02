---
phase: 17
slug: concentration-cap-removal
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-10-02
---

# Phase 17 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution. Source: 17-RESEARCH.md "Validation Architecture".

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1+, syrupy 5.5+ (golden), mypy strict, ruff |
| **Config file** | `pyproject.toml` (`testpaths=["engine/tests"]`, `--strict-markers`; `integration` needs `--run-integration`) |
| **Quick run command** | `uv run pytest engine/tests/test_risk_checks.py engine/tests/test_risk_verdict_schema.py engine/tests/test_brief_render.py engine/tests/test_record_override.py engine/tests/test_policy_docs.py -q` |
| **Full suite command** | `uv run pytest && uv run ruff check engine/ mcp_servers/ && uv run mypy` |
| **Estimated runtime** | ~60 seconds |

---

## Sampling Rate

- **After every task commit:** Run the quick run command plus ruff and mypy
- **After every plan wave:** Run the full suite command
- **Before `/gsd-verify-work`:** Full suite green; `pytest --collect-only` shows zero archive items
- **Max feedback latency:** 90 seconds

---

## Per-Task Verification Map

| Req | Behavior | Test Type | Automated Command | File Exists | Status |
|-----|----------|-----------|-------------------|-------------|--------|
| RISK-07 | `CHECK_ORDER` is the 3 live ids; no retired ids emitted | unit | `uv run pytest engine/tests/test_risk_checks.py -k "check_order or run_checks"` | ❌ W0 | ⬜ pending |
| RISK-07 | `write_date` writes 7 rows for the seeded 3-position book | integration | `uv run pytest engine/tests/test_risk_engine.py --run-integration` | rework | ⬜ pending |
| RISK-08 | grandfather modules not importable; `RISK_RULESET_VER == "2.0.0"` | unit | `uv run pytest engine/tests/test_risk_checks.py engine/tests/test_risk_verdict_schema.py` | ❌ W0 | ⬜ pending |
| RISK-08 | Retired rows survive a same-date rerun; loader filters them | integration | `uv run pytest engine/tests/test_risk_engine.py engine/tests/test_brief_load.py -k retired --run-integration` | ❌ W0 | ⬜ pending |
| RISK-09 | IPS.md removal section, dated, no cap table; Portfolio Value still parses | unit | `uv run pytest engine/tests/test_policy_docs.py` | rework | ⬜ pending |
| RISK-10 | Pre-removal annotation present; CI gate `skipped == 1` unchanged | unit | `uv run pytest engine/tests/test_policy_docs.py -k preremoval` | ❌ W0 | ⬜ pending |
| RISK-11 | Archive dir + README exist; collect-only collects none | unit | `uv run pytest --collect-only -q \| grep -c archive` (expect 0) | ❌ W0 | ⬜ pending |
| SC#4 | Brief render/is_quiet/notify degrade with empty or live-only risk rows | unit | `uv run pytest engine/tests/test_brief_render.py engine/tests/test_brief_gaps.py engine/tests/test_notify_daily.py` | rework | ⬜ pending |
| RISK-12 | liquidity / ticker_flag / correlated_cluster behaviour unchanged | unit | existing `test_check_liquidity_*`, `test_ticker_flag_*`, correlation tests | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] Brief absence/degradation test (empty and live-only risk rows), written BEFORE deletion
- [ ] Pin test: `RISK_RULESET_VER == "2.0.0"` and 3-id `CHECK_ORDER`
- [ ] Retired-row-survives-rerun and loader-filter integration tests
- [ ] Live IPS removal-section test; pre-removal annotation presence test
- [ ] Archive layout `docs/archive/phase-17-retired-caps/` with README

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Integration tests run against a real DB | RISK-07, RISK-08 | Needs `IDX_POSTGRES_TEST_DSN` | Set DSN, run with `--run-integration` |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 90s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
