---
phase: 4
slug: adjusted-series-indicators-grading-primitives
status: draft
nyquist_compliant: false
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
| TBD | TBD | 0 | DATA-06 | — / — | Adjustment factor computed and stored, never copied | unit | `pytest engine/tests/test_adjust.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | DATA-07 | — / — | Adjusted series correct across all 4 action types | unit + golden | `pytest engine/tests/test_adjust.py engine/tests/test_indicators.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | IND-01 | — / — | Full indicator set computed daily per ticker | golden (syrupy) | `pytest engine/tests/test_indicators.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | IND-02 | — / — | `adtv20_idr` median with provenance | unit | `pytest engine/tests/test_indicators.py -k adtv -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | IND-03 | — / — | Formula change without version bump fails CI | golden (syrupy, engine_ver guard) | `pytest engine/tests/test_indicators.py -k engine_ver -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | IND-04 | — / — | Golden-file test per indicator | golden (syrupy) | `pytest engine/tests/test_indicators.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | IND-05 | — / — | Corporate-action replay gate (the phase gate) | integration | `pytest --run-integration engine/tests/test_ca_replay.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | IND-06 | — / — | Rolling windows use calendar oracle, not weekdays | unit | `pytest engine/tests/test_indicators.py -k rolling_window -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | IND-07 | — / — | Lot/tick-size utilities with golden tests | unit + golden | `pytest engine/tests/test_lot_tick.py -x` | ❌ W0 | ⬜ pending |
| TBD | TBD | 0 | LEDGER-03 | — / — | Grader is a pure function, no DB | unit | `pytest engine/tests/test_grader.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky. Task/Plan/Wave columns are placeholders — the planner assigns real IDs.*

---

## Wave 0 Requirements

- [ ] `engine/tests/test_adjust.py` — covers DATA-06/07, needs BBCA-split and PTRO-split fixtures (both already in the database per D-03) plus the two RIGHTS fixtures (BBRI, PANI)
- [ ] `engine/tests/test_ca_replay.py` — covers IND-05, the phase gate, parameterized per D-02 (2 fixtures now, extensible to a third later)
- [ ] `engine/tests/test_indicators.py` — covers IND-01/02/03/04/06, needs a fixed ticker/date-range snapshot fixture (recommend BBCA, a date range with no corporate actions, for a clean first snapshot)
- [ ] `engine/tests/test_lot_tick.py` — covers IND-07
- [ ] `engine/tests/test_grader.py` — covers LEDGER-03, no DB fixture needed at all
- [ ] `syrupy` install: `uv add --dev syrupy` — not present in `pyproject.toml` today
- [ ] `ta-lib` install: `uv add ta-lib` — not present in `pyproject.toml` today; smoke-test the wheel installs cleanly on the actual dev/CI platform before relying on it
- [ ] `engine/schema/corporate_action.py` — add `subscription_price` field (research-flagged schema gap for TERP calculation); modifies an existing Phase-3 file, needs its own task with its own tests (`engine/tests/test_corporate_action_schema.py` already exists and will need new cases)

---

## Manual-Only Verifications

*None — all phase behaviors have automated verification per the Phase Requirements → Test Map above.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
