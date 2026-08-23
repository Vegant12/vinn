---
phase: 07
slug: scheduling-delivery-operations
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-08-23
---

# Phase 07 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (existing project standard, per CLAUDE.md Development Tools) |
| **Config file** | existing `pyproject.toml`/`pytest.ini` — not modified by this phase |
| **Quick run command** | `uv run pytest engine/tests/test_run_log*.py engine/tests/test_ack_callback.py -x` |
| **Full suite command** | `uv run pytest` |
| **Estimated runtime** | ~10-20 seconds (small, no I/O-heavy fixtures) |

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest engine/tests/test_run_log*.py engine/tests/test_ack_callback.py -x`
- **After every plan wave:** Run `uv run pytest`
- **Before `/gsd-verify-work`:** Full suite must be green, PLUS a manual one-time end-to-end smoke test (see Manual-Only Verifications below) — `launchd`, `pmset`, and `alerter` are OS-level integrations no unit test can exercise.
- **Max feedback latency:** ~20 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 07-01-01 | 01 | 0 | OPS-02 | — | `RunLogRow` schema validates required fields (status, timing, tickers, token_usage) | unit | `pytest engine/tests/test_run_log_schema.py -x` | ❌ W0 | ⬜ pending |
| 07-01-02 | 01 | 0 | OPS-05 | — | `PARTIAL` run status classified distinctly from `OK`, never silently folded into success | unit | `pytest engine/tests/test_run_log_schema.py::test_partial_status_derivation -x` | ❌ W0 | ⬜ pending |
| 07-02-01 | 02 | 1 | OPS-03 | — | Rerunning `daily_engine.py --date` for an already-run date does not duplicate the run-log row | unit | `pytest engine/tests/test_daily_engine_idempotent.py -x` | ❌ W0 | ⬜ pending |
| 07-02-02 | 02 | 1 | OPS-06 / D-07 | — | Alert-worthiness gate fires only for {no-run, partial, blocking-gap}, never for STRUCTURAL/DEGRADED-only days | unit | `pytest engine/tests/test_alert_gate.py -x` | ❌ W0 | ⬜ pending |
| 07-03-01 | 03 | 1 | DELIV-04 | — | `ack_callback.py` patches exactly `ack_at` on the matching run-log row and rejects any other field mutation | unit | `pytest engine/tests/test_ack_callback.py -x` | ❌ W0 | ⬜ pending |
| 07-04-01 | 04 | 1 | OPS-04 | — | GH Actions watchdog decision logic ("did today's run land cleanly") is isolated as a pure, unit-testable function | unit | `pytest engine/tests/test_watchdog_logic.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `engine/schema/run_log.py` — `RunLogRow` Pydantic model, mirrors `engine/schema/override.py` conventions (schema-versioned, fixed key order, single designated writer)
- [ ] `engine/tests/test_run_log_schema.py` — schema + status-derivation unit tests
- [ ] `engine/tests/test_daily_engine_idempotent.py` — rerun-same-date behavior for the new run-log step specifically (existing brief-overwrite idempotency from Phase 6 is already covered — do not re-test that)
- [ ] `engine/tests/test_alert_gate.py` — pure-function test of the D-07 alert-worthiness gate
- [ ] `engine/tests/test_ack_callback.py` — ack-patch mutation guard
- [ ] `engine/tests/test_watchdog_logic.py` — extracted pure-function version of the GH Actions decision logic
- [ ] `brew install vjeantet/tap/alerter` — tool install (not a test file), blocks any notification-behavior verification

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|--------------------|
| `launchd` job fires `daily_engine.py` unattended at the scheduled weekday time | OPS-01 | OS-level scheduler; no unit test can exercise real wall-clock/wake behavior | Install the plist via `launchctl load`, set a near-future test time, confirm the run fires and produces a `reports/daily/{date}.md` commit without manual intervention |
| `pmset repeat wakeorpoweron` wakes the Mac shortly before the scheduled run if asleep | OPS-01 | Requires physically observing sleep/wake behavior on real hardware | Put the Mac to sleep before the scheduled wake time, confirm it wakes unattended and the subsequent `launchd` job fires |
| `alerter` posts a notification with a working "Acknowledge" action button that triggers the callback script | DELIV-04 | macOS notification UI interaction cannot be scripted/asserted in a unit test | Trigger a test notification, click "Acknowledge", confirm `ack_at` is stamped in the run-log row within seconds |
| GitHub Actions watchdog workflow actually reaches the operator (fails visibly / notifies) when no run lands | OPS-04 | Depends on the operator's personal GitHub notification settings, which cannot be verified from within the repo | Simulate a missed day (e.g. temporarily point the workflow at a fixture with no commit for "today"), confirm the workflow run fails and a GitHub notification (email/app) arrives |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 20s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
