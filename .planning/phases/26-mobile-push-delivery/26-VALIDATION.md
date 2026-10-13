---
phase: 26
slug: mobile-push-delivery
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-10-13
---

# Phase 26 — Validation Strategy

> Source of truth: `26-RESEARCH.md` § Validation Architecture.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1 (+ syrupy) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `uv run pytest engine/tests/test_notify_daily.py engine/tests/test_idx_journal_auth.py -x` |
| **Full suite command** | `uv run pytest` |

## Sampling Rate

- **After every task commit:** run the touched test file(s) with `-x`
- **After every plan wave:** `uv run pytest`
- **Before `/gsd-verify-work`:** full suite green, `tool-scope` workflow green against deployed service, probe and INT-03 evidence recorded

## Per-Task Verification Map

| Requirement | Behavior | Test Type | Automated Command | Status |
|-------------|----------|-----------|-------------------|--------|
| DELIV-05 | `to_phone` headline-only, None on SKIPPED, dispatch failure rc 0 | unit | `uv run pytest engine/tests/test_notify_phone.py -x` | ⬜ pending |
| DELIV-06 | probe builds per-channel request; production guard reads record file | unit | `uv run pytest engine/tests/test_push_probe.py -x` | ⬜ pending |
| DELIV-07 | `compose_weekly` None on quiet week; one combined push otherwise | unit | `uv run pytest engine/tests/test_notify_weekly.py -x` | ⬜ pending |
| DELIV-08 | ro server registers exactly the read tools; fails closed | unit | `uv run pytest engine/tests/test_idx_journal_ro.py -x` | ⬜ pending |
| DELIV-09 | CI token lists tools, cannot call; gate fails on extra/missing/empty | unit | `uv run pytest engine/tests/test_ci_token_scope.py engine/tests/test_check_tool_scope.py -x` | ⬜ pending |
| DELIV-09 | deployed service matches allowlist | live | `uv run python scripts/check_tool_scope.py` | ⬜ pending |

## Wave 0 Requirements

- [ ] `engine/tests/test_notify_phone.py`, `test_push_probe.py`, `test_notify_weekly.py`
- [ ] `engine/tests/test_idx_journal_ro.py`, `test_ci_token_scope.py`, `test_check_tool_scope.py`
- [ ] `policy/mobile-tool-allowlist.yml` plus a test deriving code-side tool names
- [ ] Mutation-style test: an added write tool fails the gate

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Real scheduled job reaches real iPhone, 2 days x 2 channels | DELIV-06 | no delivery receipt exists | record in `26-PUSH-CHANNEL-RECORD.md` |
| Ask VINN from Claude mobile and desktop; answer cites thesis, indicators, policy | INT-03 | requires Claude apps | fixed question; Cloud Logging tool-name lines plus screenshots |

## Validation Sign-Off

- [ ] All tasks have automated verify or Wave 0 dependencies
- [ ] No 3 consecutive tasks without automated verify
- [ ] `nyquist_compliant: true` set once confirmed

**Approval:** pending
