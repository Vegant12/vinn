---
phase: 02
slug: idx-access-host-foundation
status: complete
nyquist_compliant: true
wave_0_complete: true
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

| Task ID | Plan | Wave | Requirement | Automated Command | Status |
|---------|------|------|-------------|--------------------|--------|
| 02-01-02 | 01 | 1 | ACCESS-03, ACCESS-04 | `uv run pytest engine/tests/test_classify.py -x` | ✅ green |
| 02-02-01 | 02 | 1 | ACCESS-06 | `uv run pytest engine/tests/test_manual_disclosure_entry.py -x` | ✅ green |
| 02-02-02 | 02 | 1 | ACCESS-06 | `uv run pytest engine/tests/test_manual_disclosure_entry.py -x` | ✅ green |
| 02-03-01 | 03 | 2 | ACCESS-01, ACCESS-05 | `uv run pytest engine/tests/test_idx_fetch.py -x` | ✅ green |
| 02-03-02 | 03 | 2 | ACCESS-02, ACCESS-04 | `uv run pytest engine/tests/test_idx_fetch.py -x` | ✅ green |
| 02-04-01 | 04 | 2 | OPS-08 | `uv run pytest engine/tests/test_settings.py -x` | ✅ green |
| 02-04-02 | 04 | 2 | OPS-08 | `git check-ignore -q .env && ! git check-ignore -q .env.example` | ✅ green |
| 02-05-01 | 05 | 3 | ACCESS-01, ACCESS-02 | `uv run pytest engine/tests/test_spike_idx_access.py -x` | ✅ green |
| 02-05-02 | 05 | 3 | Spike 1 | manual — operator run, `02-SPIKE-1-RECORD.md` | ✅ PASS |
| 02-05-03 | 05 | 3 | ACCESS-03 | `uv run pytest engine/tests/test_live_fixtures.py -x` | ✅ green |
| 02-06-01 | 06 | 4 | Spike 2 | `uv run pytest engine/tests/test_remarks.py -x` | ✅ green |
| 02-06-02 | 06 | 4 | ACCESS-01, ACCESS-03 | `uv run pytest engine/tests/test_spike_remarks_decode.py -x` | ✅ green |
| 02-06-03 | 06 | 4 | Spike 2 | manual — operator run, `02-SPIKE-2-RECORD.md` | ❌ FAIL (fallback confirmed) |
| 02-07-02 | 07 | 5 | ACCESS-01..06, OPS-08 | `uv run pytest engine/tests/test_access_contract.py -x` | ✅ green |

*Status legend: green (✅) / red (❌) / flaky (⚠️). No row remains pending.*

---

## Wave 0 Requirements

- [x] `engine/tests/test_idx_fetch.py` — ACCESS-01, ACCESS-02, ACCESS-04, ACCESS-05
- [x] `engine/tests/test_classify.py` — ACCESS-03, synthetic `FakeResponse` fixtures by design so it is green before any spike runs
- [x] `engine/tests/test_live_fixtures.py` — the two real captured fixtures (a saved `GetStockSummary` JSON response, a saved Cloudflare challenge-page HTML body) captured live during Spike 1 execution in plan 02-05, exercised here rather than in `test_classify.py`
- [x] `engine/tests/test_manual_disclosure_entry.py` — ACCESS-06, reuses the existing `scratch_repo`/`scratch_remote` fixtures from `engine/tests/conftest.py`
- [x] `engine/tests/test_settings.py` — OPS-08
- [x] `engine/tests/test_remarks.py` — `decode_remarks`/`flags_from_listing_board` (plan 02-06)
- [x] `engine/tests/test_spike_idx_access.py` — Spike 1 harness (plan 02-05)
- [x] `engine/tests/test_spike_remarks_decode.py` — Spike 2 harness (plan 02-06)
- [x] `engine/tests/test_access_contract.py` — phase-level contract binding every ACCESS/OPS-08 requirement (plan 02-07)
- [x] Framework install: none — pytest already configured and working (Phase 1's CI `tests` job runs it)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions | Result |
|----------|-------------|------------|--------------------|--------|
| Egress-IP/Cloudflare durability | Spike 1 (roadmap success criterion 1) | Requires live network access to a Cloudflare-gated host from a specific real egress IP; CI runners are datacenter IPs that would give a false negative | Run the paced fetch module from the operator's own machine (per CONTEXT.md D-01); record pass/fail as a single-session verdict (D-03) in `STATE.md` and `RUNBOOK.md` | **PASS** — 1250/1250 requests `ok`, zero challenges, host `operator-macbook-home`. `.planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md` |
| `Remarks` field decode accuracy | Spike 2 (roadmap success criterion 2) | Requires cross-referencing live decoded output against the notasi khusus page (`idx.co.id/id/perusahaan-tercatat/notasi-khusus`) for a dozen known-flagged tickers — not automatable without a maintained golden fixture of current flagged tickers | Operator fetches both the summary endpoint and the notasi khusus page live, compares decode against a dozen known-flagged tickers, records agreement/disagreement in `STATE.md`/`RUNBOOK.md` | **FAIL** — roughly 0-3 of 12 tickers agreed. Fallback (`flags_from_listing_board` + `GetAnnouncement` filtering) confirmed as Phase 3's flag source. `.planning/phases/02-idx-access-host-foundation/02-SPIKE-2-RECORD.md` |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 10s
- [x] `nyquist_compliant` is `true` in frontmatter

**Approval:** complete
