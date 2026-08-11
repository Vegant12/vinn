---
phase: 02-idx-access-host-foundation
plan: 05
subsystem: infra
tags: [curl_cffi, cloudflare, spike, pytest, hosting-decision]

# Dependency graph
requires:
  - phase: 02-idx-access-host-foundation
    provides: "engine/ingest/idx_fetch.py (CurlCffiFetcher, fetch_with_retry, pace), engine/ingest/classify.py, engine/config.py:load_settings (plans 02-03, 02-04)"
provides:
  - "Spike 1 resolved PASS: a real, paced, 1250-request backfill-scale session against IDX from a candidate production host (the operator's own MacBook, home network) completed with zero challenge/block outcomes"
  - "The hosting decision: no VM provisioned; the operator's own machine is the candidate production host; D-02's Hetzner CX22 fallback remains unspent"
  - "scripts/spike_idx_access.py: reusable, resumable, paced Spike 1 runner built on the production Fetcher (not a throwaway)"
  - "A real, trimmed GetStockSummary fixture (engine/tests/fixtures/idx_stock_summary_sample.json) proven to carry Value/Frequency/ForeignBuy/ForeignSell/Remarks -- the fields yfinance cannot provide"
  - "engine/tests/test_live_fixtures.py: classifier fidelity tests against the real captured body"
  - ".planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md: the verdict, evidence and hosting decision, permanently recorded"
affects: [phase-03]

# Tech tracking
tech-stack:
  added: []  # no new dependencies -- reuses curl_cffi/tenacity/pydantic-settings from 02-01/02-03/02-04
  patterns:
    - "Spike verdicts recorded as a standalone phase-record markdown file (VERDICT: PASS|FAIL line, Evidence table, Hosting decision, What this does/does not settle, Re-run recipe) rather than only in STATE.md prose -- gives future re-runs (production reliability degrading) a place to append a dated row"
    - "Fidelity tests over live-captured fixtures use pytest.mark.skipif keyed on fixture-file existence, never xfail -- a fixture that was legitimately never produced (a clean pass yields no challenge page) must read as 'not applicable', not as a failure"

key-files:
  created:
    - .planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md
    - .planning/phases/02-idx-access-host-foundation/spike1-log.jsonl
    - engine/tests/fixtures/idx_stock_summary_sample.json
    - engine/tests/test_live_fixtures.py
    - scripts/spike_idx_access.py
    - engine/tests/test_spike_idx_access.py
  modified:
    - RUNBOOK.md
    - engine/ingest/idx_fetch.py

key-decisions:
  - "Spike 1 VERDICT: PASS on the first attempt -- 1250/1250 requests ok, zero challenge/hard_block/http_error/exhausted outcomes, longest_consecutive_failure_streak 0, cf-ray edge CGK (Jakarta) throughout. D-04's fallback ladder was never walked; D-02's Hetzner CX22 rung remains unspent."
  - "The challenge-page fixture (idx_challenge_page.html) was never captured because the run never produced a challenge outcome -- documented as an expected, correct result in 02-SPIKE-1-RECORD.md rather than treated as a gap. The two fidelity tests that depend on it skip via skipif."
  - "The auto-captured stock-summary fixture's first 'ok' response happened to land on 2026-08-11 (queried before IDX publishes the EOD summary for the current day), producing a useless recordsTotal:0 payload. Recaptured with one throwaway single-request run against 2026-08-04 (a date already confirmed in CLAUDE.md 3.1 to return 963 records) to get a real, non-empty fixture -- the official spike1-log.jsonl evidence from the 1250-request run was left untouched."

patterns-established:
  - "Spike verdict record template (VERDICT line + Evidence table + Hosting decision + What this does/does not settle + re-run recipe) -- reusable for Spike 2 (plan 02-06) and Spike 3 (Phase 9)"

requirements-completed: [ACCESS-01, ACCESS-02, ACCESS-04]

# Metrics
duration: 6h35m (Task 1: 2026-08-10 20:56-20:57 WIB; Task 2 operator session: 2026-08-11 03:22-04:43 UTC / 10:22-11:43 WIB; Task 3: 2026-08-11 13:2x-13:31 WIB)
completed: 2026-08-11
---

# Phase 2 Plan 5: Spike 1 -- IDX Access Durability Resolved (PASS) Summary

**A real 1250-request paced session against IDX from the operator's own MacBook completed 1250/1250 ok with zero Cloudflare challenges, resolving the project's single highest-risk engineering question and setting the hosting decision: no VM needed.**

## Performance

- **Duration:** Task 1 (build) ~1 min on 2026-08-10; Task 2 (operator's live run) ~72 min on 2026-08-11; Task 3 (record + fidelity tests, this session) ~10 min on 2026-08-11
- **Started:** 2026-08-10T20:56:46+07:00 (Task 1 first commit)
- **Completed:** 2026-08-11T13:31:50+07:00 (Task 3 final commit)
- **Tasks:** 3 (Task 1 auto/TDD, Task 2 blocking human-action checkpoint, Task 3 auto)
- **Files modified:** 8 across the whole plan (6 created, 2 modified in Task 3 alone: RUNBOOK.md, and idx_fetch.py's `last_response_headers` addition landed in Task 1)

## Accomplishments

- **Task 1:** Built `scripts/spike_idx_access.py` -- a resumable, paced, JSONL-logging Spike 1 runner wrapping the production `engine/ingest/idx_fetch.py` module (not a throwaway), with 12+ offline unit tests covering `candidate_dates`, `already_ok`, `redact_challenge_body`, `trim_summary_payload`, `summarise`, `verdict`, and the full `main()` loop via an injected fetcher/sleep seam. Added `CurlCffiFetcher.last_response_headers`/`last_response_text` to `engine/ingest/idx_fetch.py` so the runner could log `cf-ray` edges and capture fixture bodies.
- **Task 2 (operator, live):** The operator ran a 10-request smoke test (clean PASS) then the full `--requests 1250 --resume` session from their own MacBook on their home network. Result: 1250/1250 `ok`, zero `challenge`/`hard_block`/`http_error`/`exhausted`, `longest_consecutive_failure_streak: 0`, `cf_ray_edge` = `CGK` (Jakarta) on every single request, `VERDICT: PASS` printed by the script itself. Evidence: `spike1-log.jsonl` (1251 lines).
- **Task 3 (this session):** Recorded the verdict and hosting decision in `.planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md`; added an ~8-line pointer section to `RUNBOOK.md`; committed the evidence log and the recaptured, real (963-record, trimmed to 20) `idx_stock_summary_sample.json` fixture; wrote `engine/tests/test_live_fixtures.py` with 4 fidelity tests proving the classifier handles the real captured body correctly and that it carries every field Phase 3 needs (`Close`, `Volume`, `Value`, `Frequency`, `ForeignBuy`, `ForeignSell`, `ListedShares`, `Remarks`) -- the two tests dependent on a captured challenge page skip cleanly since the run never produced one.

## Task Commits

1. **Task 1 RED: failing tests for Spike 1 runner** - `b67e438` (test)
2. **Task 1 GREEN: implement resumable, paced Spike 1 runner** - `923e58b` (feat)
3. **Task 1 cleanup: drop executable bit on spike_idx_access.py** - `bd3a778` (chore)
4. **Task 2: operator's live 1250-request session** - no commit (checkpoint; evidence produced as untracked files, committed in Task 3)
5. **Task 3: record verdict, hosting decision, add fidelity tests** - `9d6ebdf` (docs)
6. **Task 3 fix: remove literal 'xfail' string tripping the plan's own acceptance grep** - `3cb84aa` (fix)

**Plan metadata:** committed together with this SUMMARY.md (see final commit below).

_Note: TDD applied to Task 1 only (RED `b67e438` -> GREEN `923e58b`); Task 3 was `type="auto"` (non-TDD)._

## Files Created/Modified

- `scripts/spike_idx_access.py` - resumable, paced Spike 1 runner (Task 1)
- `engine/tests/test_spike_idx_access.py` - offline tests for the runner (Task 1)
- `engine/ingest/idx_fetch.py` - added `last_response_headers`/`last_response_text` to `CurlCffiFetcher` (Task 1)
- `.planning/phases/02-idx-access-host-foundation/spike1-log.jsonl` - the operator's 1251-row evidence log (Task 2 output, committed in Task 3)
- `engine/tests/fixtures/idx_stock_summary_sample.json` - real, trimmed (20-of-963) GetStockSummary payload, recaptured against 2026-08-04 (Task 2 output, recaptured and committed in Task 3)
- `.planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md` - the verdict, evidence table, and hosting decision (Task 3)
- `RUNBOOK.md` - new "Spike 1 -- IDX access verdict" section (Task 3)
- `engine/tests/test_live_fixtures.py` - 4 classifier fidelity tests over the real captured fixtures (Task 3)

## Decisions Made

- Spike 1 PASS on the first attempt from the operator's own machine (`operator-macbook-home`) -- no fallback ladder rung (D-04) needed. The hosting decision is: no VM provisioned for now; the operator's own machine is the candidate production host.
- The challenge-page fixture was never captured (a clean 1250/1250 pass produces no challenge outcome by definition) -- recorded explicitly in `02-SPIKE-1-RECORD.md` as an expected result, not fabricated, and the two dependent fidelity tests skip rather than fail.
- The stock-summary fixture required one throwaway recapture (single request against 2026-08-04, a date already confirmed to return the full 963-record universe) because the 1250-request run's first `ok` outcome happened to be for the current day queried before IDX's EOD publish, yielding an empty payload unsuitable as a fixture. `spike1-log.jsonl` itself was left untouched by this recapture.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Literal string "xfail" in a docstring tripped the plan's own acceptance-criteria grep**
- **Found during:** Task 3 self-verification of acceptance criteria
- **Issue:** `test_live_fixtures.py`'s module docstring explained "Uses skipif, never xfail" -- correct in substance (no `@pytest.mark.xfail` is used anywhere in the file), but the acceptance criterion `grep -c 'xfail' engine/tests/test_live_fixtures.py` returns 0 is a literal string match, and the explanatory prose itself contained the word.
- **Fix:** Reworded the docstring to describe the marker without using the literal string ("the expected-failure marker" instead of "xfail").
- **Files modified:** `engine/tests/test_live_fixtures.py`
- **Verification:** `grep -c 'xfail' engine/tests/test_live_fixtures.py` now returns 0; `uv run pytest engine/tests/test_live_fixtures.py -q -rs` still passes with the same 2 pass / 2 skip result.
- **Committed in:** `3cb84aa`

---

**Total deviations:** 1 auto-fixed (Rule 1, a plan-verification-tooling mismatch, not a behavioral bug).
**Impact on plan:** None on scope or behavior -- purely a docstring wording fix to satisfy a literal grep the plan itself specifies.

## Issues Encountered

None beyond the one auto-fixed item above. The full verification suite (`uv run pytest -q`, `uv run mypy engine/`, `uv run ruff check engine/ scripts/`, `uv run python -m engine.checks.repo_hygiene`, `gitleaks git . --no-banner --redact --exit-code 1`) passes clean after Task 3's commits.

## User Setup Required

None. Task 2's live run was the operator's own action (per D-01, this could not be automated from an agent sandbox), already completed before this Task 3 execution began.

## Next Phase Readiness

- **Roadmap success criterion 1 is satisfied.** Phase 3's backfill design may proceed on the assumption that paced `curl_cffi` access from `operator-macbook-home` works at 1250-request/backfill scale -- no fallback ladder rung, no Playwright implementation, no VM provisioning needed as a Phase 3 prerequisite.
- `engine/tests/fixtures/idx_stock_summary_sample.json` is now available as a real fixture for any Phase 3 test that needs a representative `GetStockSummary` payload shape, already proven to carry `Value`/`Frequency`/`ForeignBuy`/`ForeignSell`/`Remarks`.
- `engine/tests/fixtures/idx_challenge_page.html` does **not** exist. Any future test that wants to exercise the classifier against a real challenge body will need its own live capture (e.g. during Spike 2's execution in plan 02-06, which hits the same Cloudflare-gated domain) -- `test_live_fixtures.py`'s two challenge-dependent tests will start running instead of skipping the moment that file appears, with no code change required.
- Spike 2 (`Remarks` field decode, plan 02-06) and Spike 3 (MCP-in-a-routine, Phase 9) remain open per `.planning/PROJECT.md`'s Open Spikes table -- unaffected by this plan.
- No blockers for downstream plans in this wave.

---
*Phase: 02-idx-access-host-foundation*
*Completed: 2026-08-11*

## Self-Check: PASSED

All 9 claimed files found on disk (scripts/spike_idx_access.py, engine/tests/test_spike_idx_access.py,
engine/ingest/idx_fetch.py, spike1-log.jsonl, idx_stock_summary_sample.json,
02-SPIKE-1-RECORD.md, RUNBOOK.md, test_live_fixtures.py, this SUMMARY.md). All 5 claimed
commit hashes (b67e438, 923e58b, bd3a778, 9d6ebdf, 3cb84aa) found in `git log --oneline --all`.
