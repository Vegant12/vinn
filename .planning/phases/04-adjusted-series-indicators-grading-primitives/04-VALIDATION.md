---
phase: 4
slug: adjusted-series-indicators-grading-primitives
status: planned
nyquist_compliant: true
wave_0_complete: false
created: 2026-08-17
---

# Phase 4 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | `pytest` 9.1.1 (already pinned in `pyproject.toml`) + `syrupy` 5.5.3 (new dev dependency, D-08) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` — `testpaths = ["engine/tests"]`, `addopts = "-q --strict-markers"` — no changes needed for syrupy (auto-detected as a pytest plugin) |
| **Quick run command** | `uv run pytest engine/tests/test_adjust.py engine/tests/test_lot_tick.py engine/tests/test_grader.py -q` |
| **Full suite command** | `uv run pytest --run-integration -q` |
| **Estimated runtime** | ~5s quick / ~30-60s full (includes DB-backed `test_ca_replay.py`) |

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest engine/tests/test_adjust.py engine/tests/test_lot_tick.py engine/tests/test_grader.py -q`
- **After every plan wave:** Run `uv run pytest --run-integration -q`
- **Before `/gsd-verify-work`:** Full suite must be green — IND-05's replay test green is the explicit phase-completion gate per ROADMAP.md and 04-CONTEXT.md's Notes
- **Max feedback latency:** 60 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 04-01-T1 | 04-01 | 1 | IND-01 | T-04-01 | Pinned, locked dependency versions; `uv sync --frozen` in CI | smoke | `uv run python -c "import talib, syrupy"` | creates | pending |
| 04-01-T2 | 04-01 | 1 | IND-01/02/03, DATA-07 | T-04-02 | Idempotent additive DDL; no destructive rewrite of the live backfill | unit (SQL text) | `uv run pytest engine/tests/test_schema_sql.py -q` | creates | pending |
| 04-01-T3 | 04-01 | 1 | IND-01/02/03 | T-04-03 | `extra="forbid"` + adtv provenance coherence, in Pydantic and in the DDL | unit | `uv run pytest engine/tests/test_indicator_schema.py -q` | creates | pending |
| 04-02-T1 | 04-02 | 1 | IND-07 | T-04-06, T-04-07 | Decimal-only tick rounding; named error on a non-whole-lot share count | unit | `uv run pytest engine/tests/test_lot_tick.py -q` | creates | pending |
| 04-02-T2 | 04-02 | 1 | LEDGER-03 | T-04-05 | Positive-price guards; provably no DB access | unit | `uv run pytest engine/tests/test_grader.py -q` | creates | pending |
| 04-03-T1 | 04-03 | 2 | DATA-07 | T-04-03 | RIGHTS-only `subscription_price`, per-rule negative tests | unit | `uv run pytest engine/tests/test_corporate_action_schema.py -q` | extends | pending |
| 04-03-T2 | 04-03 | 2 | DATA-07 | T-04-12 | Cited provenance + own-data TERP cross-check recorded in `evidence` | unit | `uv run pytest engine/tests/test_manual_ca_entry.py -q` | extends | pending |
| 04-03-T3 | 04-03 | 2 | DATA-06, DATA-07 | T-04-09, T-04-10, T-04-11 | `db.upsert_many` only; per-line validation with line numbers; no silent skip | integration | `uv run pytest engine/tests/test_corporate_actions_etl.py -q --run-integration` | extends | pending |
| 04-04-T1 | 04-04 | 3 | DATA-06, DATA-07 | T-04-15 | Decimal-only TERP/ratio/compounding, never-float source guard | unit | `uv run pytest engine/tests/test_adjust.py -q` | creates | pending |
| 04-04-T2 | 04-04 | 3 | DATA-06, DATA-07 | T-04-14, T-04-16, T-04-17, T-04-18 | Bound parameters only; NULL factor raises; `value` never adjusted | integration | `uv run pytest engine/tests/test_adjust.py -q --run-integration` | creates | pending |
| 04-04-T3 | 04-04 | 3 | DATA-07 | T-04-19 | Live backfill asserted row-count-preserving; three real splits proven adjusted | integration | `uv run pytest engine/tests/test_adjust.py -q --run-integration -k live` | creates | pending |
| 04-05-T1 | 04-05 | 4 | IND-01 | T-04-20, T-04-21, T-04-22, T-04-23 | NaN guard before TA-Lib; warm-up is None not zero; no `set_unstable_period` | integration | `uv run pytest engine/tests/test_indicators.py -q --run-integration` | creates | pending |
| 04-05-T2 | 04-05 | 4 | IND-02, IND-06 | T-04-24, T-04-25 | 52w window from the calendar oracle (239/235/238, never 252); adtv20 on raw `value` | integration | `uv run pytest engine/tests/test_indicators.py -q --run-integration -k "window or adtv or lebaran"` | creates | pending |
| 04-06-T1 | 04-06 | 5 | IND-01 | T-04-26, T-04-28, T-04-30 | `db.upsert_many` only; NOT NULL `engine_ver`; idempotent rerun | integration | `uv run pytest engine/tests/test_indicators.py -q --run-integration -k idempotent` | extends | pending |
| 04-06-T2 | 04-06 | 5 | IND-04 | T-04-29 | Hermetic committed fixture; GOV-02 size/extension clean | golden (syrupy) | `env -u IDX_POSTGRES_TEST_DSN -u IDX_POSTGRES_DSN uv run pytest engine/tests/test_indicators.py -q -k snapshot` | creates | pending |
| 04-06-T3 | 04-06 | 5 | IND-03 | T-04-27 | Two independent snapshots; failure path exercised, not asserted in prose | golden (syrupy) | `uv run pytest engine/tests/test_indicators.py -q -k engine_ver` | creates | pending |
| 04-07-T1 | 04-07 | 6 | IND-05 | T-04-29 | Real data committed as fixtures; no stored `adj_factor` to trust | fixture check | `uv run python -m engine.checks.repo_hygiene` | creates | pending |
| 04-07-T2 | 04-07 | 6 | IND-05, DATA-07 | T-04-31, T-04-33, T-04-34 | Real pipeline exercised; negative control proves the gate rejects a broken adjustment | integration | `uv run pytest engine/tests/test_ca_replay.py -q --run-integration` | creates | pending |
| 04-07-T3 | 04-07 | 6 | IND-05 | T-04-32, T-04-36 | CI job cannot pass by skipping; every shortfall registered in RUNBOOK.md | CI | `uv run pytest engine/tests/test_ca_replay.py -q --run-integration --junitxml=/tmp/ca.xml` | creates | pending |

*Task/Plan/Wave IDs assigned by the planner 2026-08-17. `Threat Ref` points into the per-plan `<threat_model>` STRIDE registers (T-04-01..T-04-36).*

---

## Wave 0 Requirements

- [x] `engine/tests/test_adjust.py` — **plan 04-04, tasks 1-3.** — covers DATA-06/07, needs BBCA-split and PTRO-split fixtures (both already in the database per D-03) plus the two RIGHTS fixtures (BBRI, PANI)
- [x] `engine/tests/test_ca_replay.py` — **plan 04-07, task 2** (seeded from committed fixtures via `pg_conn`, not `live_conn`, so the gate runs in CI).** — covers IND-05, the phase gate, parameterized per D-02 (2 fixtures now, extensible to a third later)
- [x] `engine/tests/test_indicators.py` — **plans 04-05 (compute) and 04-06 (writer + goldens).** — covers IND-01/02/03/04/06, needs a fixed ticker/date-range snapshot fixture (recommend BBCA, a date range with no corporate actions, for a clean first snapshot)
- [x] `engine/tests/test_lot_tick.py` — **plan 04-02, task 1.** — covers IND-07
- [x] `engine/tests/test_grader.py` — **plan 04-02, task 2.** — covers LEDGER-03, no DB fixture needed at all
- [x] `syrupy` install — **plan 04-01, task 1.**: `uv add --dev syrupy` — not present in `pyproject.toml` today
- [x] `ta-lib` install — **plan 04-01, task 1** (cp313 macOS-arm64 and manylinux-x86_64 wheels confirmed on PyPI 2026-08-17).: `uv add ta-lib` — not present in `pyproject.toml` today; smoke-test the wheel installs cleanly on the actual dev/CI platform before relying on it
- [x] `engine/schema/corporate_action.py` — **plan 04-03, task 1.** — add `subscription_price` field (research-flagged schema gap for TERP calculation); modifies an existing Phase-3 file, needs its own task with its own tests (`engine/tests/test_corporate_action_schema.py` already exists and will need new cases)

---

## Manual-Only Verifications

*None — all phase behaviors have automated verification per the Phase Requirements → Test Map above.*

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: all 19 tasks carry an `<automated>` command
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 60s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** planner-assigned 2026-08-17. Every Wave 0 requirement is an actual task in plan 04-01 (deps, DDL, `IndicatorRow`) or 04-03 (`subscription_price` schema + ledger backfill) — none is assumed. Every one of the 19 tasks carries an `<automated>` verify command.
