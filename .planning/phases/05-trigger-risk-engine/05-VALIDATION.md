---
phase: 05
slug: trigger-risk-engine
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-08-17
---

# Phase 05 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 + syrupy 5.5.3 (golden-file), both already installed |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` — `testpaths = ["engine/tests"]`, `integration` marker requires `--run-integration` |
| **Quick run command** | `uv run pytest engine/tests/test_triggers.py engine/tests/test_risk.py -q` (unit-level, no DB) |
| **Full suite command** | `uv run pytest --run-integration -q` (requires `IDX_POSTGRES_TEST_DSN`, e.g. the local docker-compose Postgres at `127.0.0.1:5433`) |
| **Estimated runtime** | ~30s unit / ~90s full integration incl. TRIG-06 replay |

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest engine/tests/test_trigger_rules.py engine/tests/test_risk_checks.py engine/tests/test_mutes.py -q`
- **After every plan wave:** Run `uv run pytest --run-integration -q`
- **Before `/gsd-verify-work`:** Full suite must be green, including the TRIG-06 replay gate (>80% quiet-day rate)
- **Max feedback latency:** 90 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 05-XX-XX | TBD | 0 | TRIG-01 | — | 16 rules + auto-rejection each evaluate with evidence payload | unit | `pytest engine/tests/test_trigger_rules.py -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | TRIG-02 | — | Auto-rejection is a distinct trigger from `limit_hit`-derived move triggers | unit | `pytest engine/tests/test_trigger_rules.py::test_t_auto_reject -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | TRIG-03 | — | Always-escalating triggers flagged independent of LLM tier (denormalized column) | unit | `pytest engine/tests/test_trigger_rules.py::test_always_escalates_denormalized -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | TRIG-04 | — | Absolute floor AND ratio both required before `T_MOVE`/`T_VOLUME` fire | unit | `pytest engine/tests/test_trigger_rules.py::test_move_volume_floor -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | TRIG-05 | — | Reads `positions/*.md` HOLDING-only, no journal service reachable | integration (git only, no DB) | `pytest engine/tests/test_triggers_git_only.py -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | TRIG-06 | — | >80% quiet-day rate on synthetic replay, CI-gated permanently | integration | `pytest --run-integration engine/tests/test_trigger_replay.py -x` | ❌ W0 (template: `test_ca_replay.py`) | ⬜ pending |
| 05-XX-XX | TBD | 0 | TRIG-07 | — | Mute suppresses non-escalating trigger, expiry respected, always-escalating rejected at load | unit | `pytest engine/tests/test_mutes.py -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | RISK-01 | — | Concentration checks vs. `position_cap_pct` / IPS.md sector+top5 limits | unit | `pytest engine/tests/test_risk_checks.py::test_concentration -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | RISK-02 | — | Liquidity fails closed on NULL/derived ADTV; `position_value_idr` computed from D-11's portfolio value | unit | `pytest engine/tests/test_risk_checks.py::test_liquidity_fail_closed -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | RISK-03 | — | Any ticker flag blocks, no exceptions | unit | `pytest engine/tests/test_risk_checks.py::test_flag_blocks -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | RISK-04 | — | Grandfathered (YAML-listed) breach warns; equivalent new breach blocks | unit | `pytest engine/tests/test_risk_checks.py::test_grandfather -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | RISK-05 | — | Correlated cluster ≥3 positions @ >0.75 120d return corr warns | integration | `pytest --run-integration engine/tests/test_risk_correlation.py -x` | ❌ W0 | ⬜ pending |
| 05-XX-XX | TBD | 0 | RISK-06 | — | Verdict object written for every check/date — PASS is itself a recorded row | unit | `pytest engine/tests/test_risk_checks.py::test_pass_is_recorded -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `engine/tests/test_trigger_rules.py` — pure-function unit tests, one per rule (TRIG-01..04, incl. `T_COMMODITY` stub per D-12)
- [ ] `engine/tests/test_triggers_git_only.py` — proves TRIG-05 by running with the journal service absent, git-only, mirroring Success Criterion 5's demonstration requirement
- [ ] `engine/tests/test_trigger_replay.py` — the TRIG-06 CI gate, structurally following `test_ca_replay.py`'s fixture-seed + live-DB-assertion shape, `@pytest.mark.integration`
- [ ] `engine/tests/test_mutes.py` — TRIG-07, including the always-escalating-rejection validator
- [ ] `engine/tests/test_risk_checks.py` — RISK-01/02/03/04/06 unit tests
- [ ] `engine/tests/test_risk_correlation.py` — RISK-05, `@pytest.mark.integration` (needs real price history in the test DB)
- [ ] `infra/schema.sql` additions: `trigger_runs`, `triggers`, `risk_verdicts` tables
- [ ] `engine/tests/conftest.py`: add the three new table names to the `pg_conn` fixture's TRUNCATE list (avoids order-dependent integration test failures)

---

## Manual-Only Verifications

*None — all phase behaviors have automated verification per the map above.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 90s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
