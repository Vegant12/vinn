---
phase: 20
slug: ta-foundation-confirmed-pivots-timeframes-test-harness
status: complete
nyquist_compliant: true
wave_0_complete: true
created: 2026-10-06
---

# Phase 20 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 + syrupy 5.x |
| **Config file** | pyproject.toml `[tool.pytest.ini_options]`, testpaths `engine/tests` |
| **Quick run command** | `uv run pytest engine/tests/test_ta_pivots.py engine/tests/test_ta_timeframes.py engine/tests/test_ta_walk_forward.py engine/tests/test_ta_engine_ver.py -q` |
| **Full suite command** | `uv run pytest -q` (add `--run-integration` with Postgres) |
| **Estimated runtime** | ~30 seconds |

---

## Sampling Rate

- **After every task commit:** Run the quick run command
- **After every plan wave:** Run the full suite command
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 60 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 20-04-T1 | 20-04 | 4 | TA-01 | — | confirmed_date = bar i+2 date; unconfirmed pivots absent from accessor | unit + integration | `pytest engine/tests/test_ta_pivots.py` | ✅ | ✅ green |
| 20-04-T2 | 20-04 | 4 | TA-01 | — | no module reads formation_date outside allowlist | source scan | `pytest engine/tests/test_ta_pivots.py::test_formation_date_only_in_allowlist` | ✅ | ✅ green |
| 20-03-T1 | 20-03 | 3 | TA-06 | — | partial week/month excluded, incl. oracle truncated mid-week | unit | `pytest engine/tests/test_ta_timeframes.py` | ✅ | ✅ green |
| 20-03-T2 | 20-03/20-05 | 3-5 | TA-06 | — | mid-week-holiday week, one-day week, ISO year boundary, Lebaran month; adj-regime and raw-summed value | golden/fixture | `pytest engine/tests/test_ta_timeframes.py` | ✅ | ✅ green |
| 20-07-T1 | 20-07 | 5 | TA-24 | — | walk-forward passes real fn, FAILS each mutant | unit | `pytest engine/tests/test_ta_walk_forward.py` | ✅ | ✅ green |
| 20-08-T1 | 20-08 | 5 | TA-23 | — | version snapshot + payload snapshot + tamper test | snapshot | `pytest engine/tests/test_ta_engine_ver.py` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `engine/tests/walk_forward.py` — harness (TA-24)
- [x] `engine/tests/test_ta_pivots.py`, `test_ta_timeframes.py`, `test_ta_walk_forward.py`, `test_ta_engine_ver.py`
- [x] `engine/tests/fixtures/ta/` — fixtures (capture script + one-off DB export)
- [x] `TA_ENGINE_VER`, `ta_pivots` DDL, conftest TRUNCATE entry
- [x] `.ambr` snapshots generated once with `--snapshot-update` (never for the tamper test)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real BBCA/BBRI/CBDK fixture export; confirm mid-week-holiday weeks against `trading_days` | TA-06 | Needs credentialed live-DB access (`IDX_POSTGRES_TEST_DSN` unset locally) | Export compact arrays (<1 MiB each, GOV-02) and verify candidate holiday weeks | DONE 2026-10-06 (plan 20-09): fixtures committed; 2024-W52 yes, 2025-W22 no |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 60s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved 2026-10-06
