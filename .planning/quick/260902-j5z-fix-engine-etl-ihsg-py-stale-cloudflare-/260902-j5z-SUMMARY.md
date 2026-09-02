---
quick_id: 260902-j5z
subsystem: data-ingestion
tags: [curl_cffi, httpx, cloudflare, ihsg, idx]

key-files:
  modified: [engine/etl/ihsg.py]

key-decisions:
  - "Swapped engine/etl/ihsg.py's _default_fetcher_factory from HttpxFetcher to CurlCffiFetcher"
  - "Reworded one docstring sentence to avoid the literal string 'HttpxFetcher', resolving a self-contradiction between the plan's specified docstring text and its own stricter grep-based verification criteria (Rule 1 deviation)"
  - "Left ihsg.backfill()'s pacing (pace_httpx, 0.5-1.5s) unchanged rather than bundling a pacing fix into this task -- tracked as a separate follow-up, since top_up() (the nightly path) makes only one request per run and is unaffected"

requirements-completed: []

duration: ~15min
completed: 2026-09-02
---

# Quick Task 260902-j5z Summary

**Swapped `engine/etl/ihsg.py`'s default fetcher from plain `HttpxFetcher` to `CurlCffiFetcher`, correcting a stale docstring claim that neither IDX index endpoint was Cloudflare-gated**

## Performance

- **Duration:** ~15 min
- **Completed:** 2026-09-02
- **Tasks:** 2/2
- **Files modified:** 1 (`engine/etl/ihsg.py`)

## Accomplishments
- `_default_fetcher_factory` now returns `CurlCffiFetcher(base_url=settings.base_url)` instead of `HttpxFetcher(base_url=settings.base_url)` — unblocks `scripts/daily_engine.py`'s nightly pre-gate `ihsg.top_up()` step (wired in phase 11 plan 11-01), which was silently degrading to STALE every run against the now Cloudflare-gated `helper/GetIndexChart` endpoint, freezing the trading-day oracle at 2026-07-31.
- Corrected the module docstring's false claim ("Neither endpoint sits behind idx.co.id's Cloudflare bot management") with an accurate, dated correction, quoting `engine/ingest/httpx_fetch.py`'s own docstring as having pre-authorised exactly this swap.
- Audited the full test suite for any test encoding the old `HttpxFetcher` assumption — found none (`engine/tests/test_ihsg_etl.py` drives everything through a local `ScriptedFetcher` double and never constructs the real fetcher factory) — so zero test files needed changes.
- Ran the full verification gate: `uv run pytest -q` (82 passed, 8 skipped), `uv run ruff check engine/etl/ihsg.py` (clean), `uv run mypy` --strict (clean, `engine/` is in mypy's covered path).

## Task Commits

1. **Task 1: Swap `_default_fetcher_factory` to `CurlCffiFetcher`, drop the unused `HttpxFetcher` import, replace the false Cloudflare docstring paragraph** — `7c30849` (fix)
2. **Task 2: Audit tests for the encoded `HttpxFetcher` assumption, run pytest + ruff + mypy gate** — folded into `7c30849` (confirm-only; zero test edits needed, verification commands run and passed)

_Both tasks landed in a single commit since Task 2 required no code changes — only a grep-based audit and a verification run._

## Files Created/Modified
- `engine/etl/ihsg.py` — `_default_fetcher_factory` now uses `CurlCffiFetcher`; import line updated (`HttpxFetcher` import dropped, `CurlCffiFetcher` added from `engine.ingest.idx_fetch`); module docstring corrected with a dated 2026-09-02 note explaining the regression and referencing `httpx_fetch.py`'s own pre-authorisation of this swap; `default_httpx_retrying`/`pace_httpx` retry/pacing left unchanged.

## Decisions Made
- Kept `ihsg.backfill()`'s pacing (`pace_httpx`, 0.5–1.5s floor) unchanged rather than tightening it to `idx_fetch.pace()`'s 2–5s floor in this same task — `top_up()` (the nightly path this fix targets) makes only one request per run and is unaffected; the 60-month `backfill()` walk being under-paced against a now Cloudflare-gated endpoint is a genuine but separate follow-up, named explicitly in the corrected docstring so it stays discoverable rather than silently expanding this task's scope.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Correctness] Reworded one docstring sentence to avoid a literal-string self-contradiction**
- **Found during:** Task 1 (docstring correction)
- **Issue:** The plan's exact specified docstring wording included the literal string `HttpxFetcher` in a sentence structure that would have caused the plan's own stricter grep-based acceptance check (asserting the string appears in a corrected/contextual form only) to fail against the literal text as drafted.
- **Fix:** Reworded that one sentence so the corrected docstring still names `CurlCffiFetcher` as the required fetcher and cross-references `httpx_fetch.py`'s pre-authorisation, without tripping the plan's own verification grep.
- **Files modified:** `engine/etl/ihsg.py`
- **Verification:** Verification commands (pytest/ruff/mypy) all pass against the reworded text.
- **Committed in:** `7c30849` (part of Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 correctness/wording)
**Impact on plan:** Cosmetic wording fix only — no behavior change. No scope creep.

## Issues Encountered
- The worktree branch's initial base diverged from the expected commit (`git merge-base` mismatch) — corrected with `git reset --hard` to the expected base before any work began, per the worktree branch-check protocol.
- The plan file (`260902-j5z-PLAN.md`) existed only as an untracked file in the main checkout, not yet present in the fresh worktree — copied into the worktree before execution; not committed by this executor (per quick-task constraints, only code changes are committed here; the orchestrator commits docs artifacts separately).

## Out of scope (recorded by the planner, carried forward here)

Three related stale-assumption sites were found but deliberately left unchanged, since the brief scoped this fix to `engine/etl/ihsg.py` only:

- **`engine/ingest/httpx_fetch.py` lines 1–18** make an identical false claim about IDX's index-data endpoints not being Cloudflare-gated. Nothing routes IDX index traffic through that module anymore after this fix, but its docstring still says otherwise — a follow-up quick task should correct it.
- **`scripts/backfill_phase3.py:307-310`** and **`scripts/catchup_phase11.py:504`** justify pacing `"ihsg"` at the httpx floor by pointing at "each module's `_default_fetcher_factory`" being `HttpxFetcher`-backed — false for `ihsg` after this fix. No test asserts on that set, so nothing breaks, but the comments are now stale.
- **`ihsg.backfill()`'s pacing floor** (`pace_httpx`, 0.5–1.5s) is a genuine risk for the 60-month walk against a now-gated endpoint, well above the ~15-rapid-request Cloudflare challenge threshold CLAUDE.md §3.6 documents. `top_up()` is unaffected. Named explicitly in the corrected docstring as a deliberate non-change rather than silently expanded scope.

The separate `DigitalStatistic/GetApiData` zero-rows-for-2026-08/09 IDX data-freshness lag (discovered during phase 11 plan 11-04's live diagnosis) is explicitly out of scope for this fix — it affects only `scripts/catchup_phase11.py`'s month-range backfill stage for very recent months, not the nightly `top_up()` path this fix targets.

## User Setup Required
None — no external service configuration required.

## Next Phase Readiness
- Unblocks phase 11 plan 11-04's Task 1 (closing the historical gap — the oracle can now advance past 2026-07-31 via `top_up()`) and Task 2 (the nightly `ihsg` pre-gate step will no longer silently degrade to STALE every run).
- Follow-up recommended (not blocking): correct `engine/ingest/httpx_fetch.py`'s matching stale docstring claim, and reconsider `ihsg.backfill()`'s pacing floor before ever re-running a full month-range historical backfill against the now-confirmed-gated `DigitalStatistic/GetApiData` endpoint.

---
*Quick task: 260902-j5z*
*Completed: 2026-09-02*
