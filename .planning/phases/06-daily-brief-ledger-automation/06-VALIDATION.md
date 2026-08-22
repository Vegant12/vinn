---
phase: 06
slug: daily-brief-ledger-automation
status: draft
nyquist_compliant: false
wave_0_complete: false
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

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 06-01-01 | 01 | 1 | BRIEF-01/02 | V5 / — | Quiet-day brief written+committed, zero-token | unit + integration | `uv run pytest engine/tests/test_brief_render.py -x` | ❌ W0 | ⬜ pending |
| 06-01-02 | 01 | 1 | BRIEF-03..09 | V5 / — | Section content correctness per data-gap tier, tracked-universe wording (D-14) | unit, golden-file | `uv run pytest engine/tests/test_brief_render.py -x` | ❌ W0 | ⬜ pending |
| 06-02-01 | 02 | 2 | LEDGER-04 | — / — | Grading wiring calls `grade()` correctly on matured rows | unit (mock) + integration (real `ohlcv`/`index_daily`) | `uv run pytest engine/tests/test_daily_grading.py -x` | ❌ W0 | ⬜ pending |
| 06-02-02 | 02 | 2 | LEDGER-05/06 | — / — | Scorecard aggregation, UNCALIBRATED banner reads `conviction-scale.md`/`.yml` (D-13 revised) | unit, golden-file over fixed `predictions.jsonl` fixture | `uv run pytest engine/tests/test_scorecard.py -x` | ❌ W0 | ⬜ pending |
| 06-02-03 | 02 | 2 | LEDGER-07 | V5 / — | CI warns on HELD position with no open prediction | unit, pure function over fixture positions+ledger | `uv run pytest engine/tests/test_ledger_coverage.py -x` | ❌ W0 | ⬜ pending |
| 06-03-01 | 03 | 3 | OVR-01..03 | V5 / Tampering mitigation (free-text reason enforcement) | Override schema validation, append, commit, all 3 categories | unit (mirrors `test_manual_ca_entry.py`) | `uv run pytest engine/tests/test_record_override.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

*Task IDs above are illustrative — the planner assigns actual plan/wave/task numbers; this map should be reconciled against the final PLAN.md files.*

---

## Wave 0 Requirements

- [ ] `engine/tests/test_brief_render.py` — stubs for BRIEF-01..09
- [ ] `engine/tests/test_daily_grading.py` — stubs for LEDGER-04
- [ ] `engine/tests/test_scorecard.py` — stubs for LEDGER-05/06
- [ ] `engine/tests/test_ledger_coverage.py` — stubs for LEDGER-07
- [ ] `engine/tests/test_record_override.py` — stubs for OVR-01..03 (mirror `engine/tests/test_manual_ca_entry.py`'s existing test structure and injectable-input fixture pattern)
- [ ] Optionally `engine/tests/test_phase6_coverage.py` — live-DB assertions mirroring `test_phase5_coverage.py`'s "skip when table empty, assert real ROADMAP criteria when populated" pattern

No new pytest fixtures/framework install needed — `engine/tests/conftest.py`'s existing `pg_conn` fixture and the `integration` marker registration in `pyproject.toml` already cover what this phase's tests will need.

---

## Manual-Only Verifications

*None identified — all phase behaviors (brief rendering, grading wiring, scorecard, override log, CI check) are unit/integration testable against fixtures or a live-but-local Postgres/git state. If the planner identifies a genuinely manual step (e.g. operator visually reviewing the first real brief), it should be added here rather than left unverified.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
