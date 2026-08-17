---
phase: 05
slug: trigger-risk-engine
status: planned
nyquist_compliant: true
wave_0_complete: true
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

| Plan | Wave | Requirements | Test Type | Automated Command | File Exists | Status |
|------|------|--------------|-----------|-------------------|-------------|--------|
| 05-01 (row contracts + DDL) | 1 | TRIG-01, TRIG-03, RISK-06 | unit | `pytest engine/tests/test_trigger_schema.py engine/tests/test_risk_verdict_schema.py engine/tests/test_schema_sql.py -q && ruff check engine/ && mypy engine/` | ❌ W0 | ⬜ pending |
| 05-02 (portfolio value + grandfather YAML) | 1 | RISK-02, RISK-04 | unit | `pytest engine/tests/test_portfolio_value.py engine/tests/test_grandfathered.py engine/tests/test_policy_docs.py -q && mypy engine/` | ❌ W0 | ⬜ pending |
| 05-03 (mutes) | 2 | TRIG-07 | unit | `pytest engine/tests/test_mutes.py -q && ruff check engine/ && mypy engine/` | ❌ W0 | ⬜ pending |
| 05-04 (floors + 9 rules) | 2 | TRIG-01, TRIG-03, TRIG-04 | unit | `pytest engine/tests/test_trigger_context.py engine/tests/test_trigger_floors.py engine/tests/test_trigger_rules.py -q && ruff check engine/ && mypy engine/` | ❌ W0 | ⬜ pending |
| 05-07 (risk checks) | 2 | RISK-01, RISK-02, RISK-03, RISK-04, RISK-06 | unit | `pytest engine/tests/test_risk_checks.py -q && ruff check engine/ && mypy engine/` | ❌ W0 | ⬜ pending |
| 05-05 (8 rules + registry) | 3 | TRIG-01, TRIG-02, TRIG-03 | unit | `pytest engine/tests/test_trigger_rules.py -q && ruff check engine/ && mypy engine/` | ❌ W0 | ⬜ pending |
| 05-08 (correlation + risk orchestrator) | 3 | RISK-01..06 | integration | `pytest engine/tests/test_risk_correlation.py engine/tests/test_risk_checks.py -q && ruff check engine/ && mypy engine/`; `--run-integration engine/tests/test_risk_correlation.py engine/tests/test_risk_engine.py` | ❌ W0 | ⬜ pending |
| 05-06 (trigger orchestrator + TRIG-05 proof) | 4 | TRIG-01, TRIG-02, TRIG-03, TRIG-05, TRIG-07 | integration (git-only, no DB, for TRIG-05) | `pytest engine/tests/test_triggers_git_only.py -q && mypy engine/`; `--run-integration engine/tests/test_trigger_engine.py` | ❌ W0 (template: `test_ca_replay.py`) | ⬜ pending |
| 05-09 (replay fixtures + TRIG-06 gate) | 5 | TRIG-06 | integration | `scripts/capture_replay_fixtures.py --verify`; `--run-integration engine/tests/test_trigger_replay.py` | ❌ W0 | ⬜ pending |
| 05-10 (D-04 tuning + ruleset lock) | 6 | TRIG-04, TRIG-06 | integration | `--run-integration engine/tests/test_trigger_replay.py -q`; `pytest engine/tests/test_ruleset_ver.py -q && python -m engine.checks.ruleset_lock && mypy engine/` | ❌ W0 | ⬜ pending |
| 05-11 (CI gates + RUNBOOK + coverage tests) | 7 | TRIG-03, TRIG-05, TRIG-06, RISK-06 | unit + integration | `scripts/check_ci_phase5.py`; `pytest engine/tests/test_phase5_coverage.py -q`; `--run-integration engine/tests/test_phase5_coverage.py` | ❌ W0 | ⬜ pending |
| 05-12 (operator sign-off, checkpoint) | 8 | TRIG-04, TRIG-06, RISK-04 | integration + manual checkpoint | `--run-integration engine/tests/test_trigger_replay.py -q && python -m engine.checks.ruleset_lock && python -m engine.checks.validate_positions && grep -q "^## Operator sign-off$" 05-CALIBRATION.md` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky. Populated from the 12 finalized PLAN.md files (05-01..05-12) after `/gsd-plan-phase 5`'s checker pass (0 blockers, 2 doc-hygiene warnings, both resolved).*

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

- [x] All tasks have `<automated>` verify or Wave 0 dependencies — confirmed by gsd-plan-checker across all 12 plans
- [x] Sampling continuity: no 3 consecutive tasks without automated verify — every `type="auto"` task carries a concrete `<automated>` command
- [x] Wave 0 covers all MISSING references — all test/schema files are net-new, created by their own plan's tasks (no forward references to undelivered files)
- [x] No watch-mode flags — confirmed, all commands are one-shot `pytest -q` / scripted checks
- [x] Feedback latency < 90s — unit suites run in seconds; integration suites (incl. TRIG-06 replay) estimated ~90s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-08-17 (via `/gsd-plan-phase 5` checker pass)
