---
phase: 02
slug: idx-access-host-foundation
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-08-10
---

# Phase 02 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 9.1.1+ (already configured, `testpaths = ["engine/tests"]` in `pyproject.toml`) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `uv run pytest engine/tests/test_idx_fetch.py engine/tests/test_classify.py -x` |
| **Full suite command** | `uv run pytest -q` |
| **Estimated runtime** | ~10 seconds (no network, fixture-based) |

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest engine/tests/test_idx_fetch.py engine/tests/test_classify.py -x`
- **After every plan wave:** Run `uv run pytest -q` (matches CI's `tests` job exactly)
- **Before `/gsd-verify-work`:** Full suite must be green, **plus** both spikes' pass/fail verdicts recorded in `STATE.md`/`RUNBOOK.md` — the spikes require live network access to a Cloudflare-gated host under a specific egress-IP condition CI cannot reproduce, so they stay manual by design.
- **Max feedback latency:** ~10 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 02-01-01 | 01 | 1 | ACCESS-01 | — | Warmed session + `Referer` produce the expected request shape | unit (mock `curl_cffi.Session`) | `pytest engine/tests/test_idx_fetch.py::test_warm_up_precedes_fetch -x` | ❌ W0 | ⬜ pending |
| 02-01-02 | 01 | 1 | ACCESS-02 | — | Retry is paced, jittered, and bounded | unit (`tenacity` with a fake clock/attempt counter) | `pytest engine/tests/test_idx_fetch.py::test_retry_bounded -x` | ❌ W0 | ⬜ pending |
| 02-01-03 | 01 | 1 | ACCESS-03 | — | A saved challenge-page HTML fixture never reaches `json.loads` unguarded | unit (fixture-based, no network) | `pytest engine/tests/test_classify.py::test_challenge_page_classified_not_parsed -x` | ❌ W0 | ⬜ pending |
| 02-01-04 | 01 | 1 | ACCESS-04 | — | Exhausted retries return `StaleData` naming the feed, never raise | unit | `pytest engine/tests/test_idx_fetch.py::test_exhausted_retries_degrade -x` | ❌ W0 | ⬜ pending |
| 02-01-05 | 01 | 1 | ACCESS-05 | — | `PlaywrightFetcher.fetch_json` raises `NotImplementedError` with a clear message | unit | `pytest engine/tests/test_idx_fetch.py::test_playwright_stub_not_implemented -x` | ❌ W0 | ⬜ pending |
| 02-02-01 | 02 | — | ACCESS-06 | T-1 | Manual-entry script validates input via Pydantic and appends + commits | integration (reuses `scratch_repo` fixture) | `pytest engine/tests/test_manual_disclosure_entry.py -x` | ❌ W0 | ⬜ pending |
| 02-03-01 | 03 | — | OPS-08 | T-1, T-2 | `.env` loads into typed settings; a missing required var fails loudly at startup, not at first use | unit | `pytest engine/tests/test_settings.py::test_missing_env_var_fails_fast -x` | ❌ W0 | ⬜ pending |
| 02-spike-1 | — | — | Spike 1 | — | One paced session against the actual candidate host completes without persistent challenge | manual-only, single execution (D-03) | N/A — operator runs the fetch module live, records outcome in `STATE.md`/`RUNBOOK.md` | — | ⬜ pending |
| 02-spike-2 | — | — | Spike 2 | — | `Remarks` decode agrees with the notasi khusus page for a dozen known-flagged tickers | manual-only, single execution | N/A — operator runs decode against live data, records agreement/disagreement | — | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

*Task IDs above are provisional (plan/wave numbers not yet assigned by the planner) — the planner should reconcile these against actual plan/task numbering once PLAN.md files exist.*

---

## Wave 0 Requirements

- [ ] `engine/tests/test_idx_fetch.py` — stubs for ACCESS-01, ACCESS-02, ACCESS-04, ACCESS-05
- [ ] `engine/tests/test_classify.py` — stubs for ACCESS-03; needs two fixture files (a saved real `GetStockSummary` JSON response, a saved Cloudflare challenge-page HTML body) — capture these live during Spike 1 execution rather than fabricating them, so the fixture matches what production actually returns
- [ ] `engine/tests/test_manual_disclosure_entry.py` — stubs for ACCESS-06; reuse the existing `scratch_repo`/`scratch_remote` fixtures from `engine/tests/conftest.py`, no new fixture infrastructure needed
- [ ] `engine/tests/test_settings.py` — stubs for OPS-08
- [ ] Framework install: none — pytest already configured and working (Phase 1's CI `tests` job runs it)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Egress-IP/Cloudflare durability | Spike 1 (roadmap success criterion 1) | Requires live network access to a Cloudflare-gated host from a specific real egress IP; CI runners are datacenter IPs that would give a false negative | Run the paced fetch module from the operator's own machine (per CONTEXT.md D-01); record pass/fail as a single-session verdict (D-03) in `STATE.md` and `RUNBOOK.md` |
| `Remarks` field decode accuracy | Spike 2 (roadmap success criterion 2) | Requires cross-referencing live decoded output against the notasi khusus page (`idx.co.id/id/perusahaan-tercatat/notasi-khusus`) for a dozen known-flagged tickers — not automatable without a maintained golden fixture of current flagged tickers | Operator fetches both the summary endpoint and the notasi khusus page live, compares decode against a dozen known-flagged tickers, records agreement/disagreement in `STATE.md`/`RUNBOOK.md` |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
