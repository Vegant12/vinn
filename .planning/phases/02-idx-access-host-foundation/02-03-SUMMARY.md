---
phase: 02-idx-access-host-foundation
plan: 03
subsystem: infra
tags: [curl_cffi, tenacity, typing.Protocol, retry, ACCESS-01, ACCESS-02, ACCESS-04, ACCESS-05]

# Dependency graph
requires:
  - "engine/ingest/result.py (Ok/TextOk/StaleData/FetchResult/TextFetchResult) from plan 02-01"
  - "engine/ingest/classify.py (classify_response/classify_text_response/HasHeadersAndText) from plan 02-01"
provides:
  - "engine/ingest/idx_fetch.py: Fetcher protocol, CurlCffiFetcher, PlaywrightFetcher stub, pace(), default_retrying(), fetch_with_retry()"
affects: [02-05, 02-06, 02-07]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Fetcher runtime-checkable Protocol -- every IDX HTTP call goes through fetch_json/fetch_text, never a direct curl_cffi.Session() call inline in ETL code"
    - "_SessionLike structural Protocol isolates the CurlCffiFetcher from curl_cffi's TypedDict-kwargs stub shape, keeping mypy --strict clean with one documented type: ignore[assignment] at the single construction site"
    - "Exception boundary wraps both the warm-up GET and the data GET inside CurlCffiFetcher._get -- a socket timeout during warm-up degrades to StaleData exactly like a timeout on the data request, never propagates"
    - "tenacity Retrying composed via wait_random + wait_exponential (jittered pacing floor plus bounded backoff) and stop_after_attempt | stop_after_delay (double bound), with retry_error_callback returning a named StaleData instead of letting RetryError escape"

key-files:
  created:
    - engine/ingest/idx_fetch.py
    - engine/tests/test_idx_fetch.py

key-decisions:
  - "Implemented and verified Task 1 (Fetcher/CurlCffiFetcher/PlaywrightFetcher) and Task 2 (pace/default_retrying/fetch_with_retry) as a single RED-then-GREEN TDD cycle rather than two separate cycles -- both tasks extend the same file and the retry wrapper's types depend directly on Task 1's Fetcher protocol, so splitting the implementation into two artificial partial-file commits would not have produced a meaningfully more atomic history. One test(RED) commit followed by one feat(GREEN) commit covers both tasks' full behavior list."
  - "Added a _SessionLike structural Protocol (not specified verbatim in the plan) so CurlCffiFetcher's session attribute has a real static type instead of `object` -- required to satisfy mypy --strict on self._session.get(...) calls; this is Rule 1 (bug fix -- the plan's own <verify> block requires mypy --strict to exit 0, which the plan's literal `session_factory: Callable[[], object]` signature could not satisfy without either this Protocol or scattering type: ignore comments across every call site)"
  - "Wrapped both _warm_up() and the data GET inside the same try/except in CurlCffiFetcher._get, not just the data GET as the plan's action pseudocode literally shows -- Rule 1 fix: the plan's <behavior> bullet says 'a socket timeout or DNS failure is a degraded feed, not a crash' with no carve-out for the warm-up call, and a warm-up GET is exactly as capable of timing out as the data GET"
  - "fetch_json/fetch_text call classify_response/classify_text_response conditionally (isinstance check on the already-StaleData warm-up/GET failure) rather than unconditionally as the plan's pseudocode shows -- Rule 1 fix: passing a StaleData object into classify_response (which expects HasHeadersAndText) would crash on .status_code access; the isinstance guard is the only way to satisfy both the plan's literal 'fetch_json returns classify_response(self._get(...))' framing and its 'never raises' behavior requirement"

patterns-established:
  - "Structural _SessionLike Protocol as the seam between a strictly-typed wrapper and a loosely-typed third-party client stub -- reusable if a second curl_cffi-backed fetcher is ever added"

requirements-completed: [ACCESS-01, ACCESS-02, ACCESS-04, ACCESS-05]

# Metrics
duration: 15min
completed: 2026-08-10
---

# Phase 02 Plan 03: IDX Access Layer -- Fetcher Protocol, CurlCffiFetcher, Bounded Retry Summary

**A `Fetcher` protocol backed by a warmed, header-matched `curl_cffi` session and a `tenacity`-composed retry wrapper that is jittered, doubly bounded, and degrades to a named `StaleData` instead of ever raising past the module boundary -- with a wired-but-unimplemented `PlaywrightFetcher` satisfying the same protocol as the escape hatch.**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-08-10T20:26:00+07:00 (approx, first RED commit 20:38:54+07:00)
- **Completed:** 2026-08-10T20:42:40+07:00
- **Tasks:** 2 (executed as a single TDD RED -> GREEN cycle covering both)
- **Files modified:** 2 (engine/ingest/idx_fetch.py created, engine/tests/test_idx_fetch.py created)

## Accomplishments

- `engine/ingest/idx_fetch.py` defines the `@runtime_checkable Fetcher` Protocol (`fetch_json`/`fetch_text`) that all future IDX/KSEI HTTP calls must go through
- `CurlCffiFetcher` implements the verified CLAUDE.md 3.1 recipe: per-`referer_page` warm-up caching, the three impersonation headers (`Referer`, `X-Requested-With`, `Accept`), `/Portals/0` prefix stripping before every request, and a broad exception boundary around both the warm-up and data GET that degrades any socket/DNS failure to `StaleData(reason="http_error: <ExceptionType>", retriable=True)` rather than crashing
- `PlaywrightFetcher` exists as a real class satisfying `Fetcher` at runtime, raising `NotImplementedError` naming both ACCESS-05 and D-05 and the full fallback ladder, and imports nothing from the `playwright` package (which is deliberately not installed per D-05)
- `pace()` sleeps once for a jittered `[2.0, 5.0]`-second delay between distinct requests, injectable with a fake `sleep`/`rng` for zero-real-time tests
- `default_retrying()` composes `tenacity.Retrying` with `wait_random(2.0, 5.0) + wait_exponential(...)` for a jittered-floor-plus-bounded-backoff wait, `stop_after_attempt(5) | stop_after_delay(120.0)` for a double bound, and a `retry_error_callback` that returns `StaleData(reason=REASON_RETRIES_EXHAUSTED)` instead of letting `tenacity.RetryError` escape
- `fetch_with_retry()` is the single entry point downstream ETL will call, resolving `feed` from the explicit argument or falling back to `path`
- 21 tests in `engine/tests/test_idx_fetch.py`, all zero-network and zero-real-sleep (every retry/pace test injects a fake `sleep`), running in well under 1 second total
- `mypy --strict`, `ruff check`, and the full 183-test repo suite all pass clean

## Task Commits

Both tasks were executed as one TDD cycle (RED then GREEN), since Task 2 extends the exact file Task 1 creates and both share the `Fetcher`/`FetchResult` types directly:

1. **RED: failing tests for Fetcher protocol, retry, and pace** - `c5c7df2` (test)
2. **GREEN: implement Fetcher protocol, CurlCffiFetcher, and bounded retry** - `9ade620` (feat)

**Plan metadata:** (this commit, docs: complete plan)

## Files Created/Modified

- `engine/ingest/idx_fetch.py` - `Fetcher` Protocol, `_SessionLike` Protocol, `CurlCffiFetcher`, `PlaywrightFetcher`, `pace()`, `_should_retry()`, `_exhausted()`, `default_retrying()`, `fetch_with_retry()`, plus all module constants from the plan's `<interfaces>` block (`IDX_BASE_URL`, `STOCK_SUMMARY_PATH`, `STOCK_SUMMARY_REFERER`, `NOTASI_KHUSUS_PATH`, `PACE_MIN_SECONDS`, `PACE_MAX_SECONDS`, `BACKOFF_MAX_SECONDS`, `MAX_ATTEMPTS`, `MAX_TOTAL_SECONDS`)
- `engine/tests/test_idx_fetch.py` - `FakeSession`/`RaisingSession`/`ScriptedFetcher`/`_FakeRetryState` test doubles plus 21 tests covering every `<behavior>` bullet in both tasks, including the two plan-mandated exact names `test_warm_up_precedes_fetch`, `test_playwright_stub_not_implemented`, `test_retry_bounded`, and `test_exhausted_retries_degrade`

## Decisions Made

- Combined Task 1 and Task 2 into one RED/GREEN cycle rather than two -- see key-decisions above for the reasoning. Both tasks' full `<behavior>` lists are covered by named tests; nothing was skipped or deferred.
- Added `_SessionLike` as a structural Protocol not literally specified in the plan, to give `CurlCffiFetcher._session` a real static type rather than `object` (Rule 1: required for the plan's own `mypy --strict` verification gate to pass).
- Wrapped `_warm_up()` inside the same try/except as the data GET in `CurlCffiFetcher._get`, beyond what the plan's action pseudocode literally showed (Rule 1: the plan's `<behavior>` bullet does not carve out warm-up failures from "never raises").
- `fetch_json`/`fetch_text` guard with `isinstance(resp, StaleData)` before calling `classify_response`/`classify_text_response`, rather than always calling the classifier unconditionally as the plan's pseudocode literally shows (Rule 1: an unconditional call would crash `classify_response` on a `StaleData` object's missing `.status_code`/`.headers`/`.text`).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Exception boundary in `_get` must cover `_warm_up`, not only the data GET**
- **Found during:** Task 1 implementation, running `test_session_exception_degrades_to_stale_data`
- **Issue:** The plan's action pseudocode wraps only `self._session.get(...)` (the data request) in `try/except`, calling `self._warm_up(referer_page)` unguarded beforehand. A `RaisingSession` double (simulating a socket timeout) raised straight through `fetch_json` uncaught, violating ACCESS-04 ("never raised past this boundary").
- **Fix:** Moved `self._warm_up(referer_page)` inside the same `try` block as the data GET, so a failure during warm-up degrades to `StaleData` exactly like a failure on the data request.
- **Files modified:** `engine/ingest/idx_fetch.py`
- **Verification:** `test_session_exception_degrades_to_stale_data` passes; full suite green.
- **Committed in:** `9ade620` (GREEN commit)

**2. [Rule 1 - Type compliance] Added `_SessionLike` Protocol and a documented `type: ignore[assignment]` at the one `curl_cffi.Session` construction site**
- **Found during:** Task 1 implementation, `uv run mypy engine/`
- **Issue:** With `session_factory: Callable[[], object]` as the plan literally specifies, `self._session.get(...)` failed `mypy --strict` with `"object" has no attribute "get"`. Typing `self._session` as the real `curl_cffi.requests.Session[Response]` type instead made the *test* fixtures (`FakeSession`/`RaisingSession`) fail structural matching, because curl_cffi's own stubs type `Session.get` via a `**RequestParams` TypedDict unpack rather than explicit `headers`/`timeout` keywords -- a stub-shape mismatch, not a real runtime incompatibility.
- **Fix:** Defined a minimal structural `_SessionLike` Protocol with the exact `get(self, url, *, headers=..., timeout=...)` shape this module actually calls. `session_factory` and `self._session` are typed against `_SessionLike`, which the test doubles satisfy exactly. The one call site constructing a real `curl_cffi.requests.Session` gets a single documented `type: ignore[assignment]` explaining the stub-shape mismatch.
- **Files modified:** `engine/ingest/idx_fetch.py`
- **Verification:** `uv run mypy engine/` reports "Success: no issues found in 38 source files".
- **Committed in:** `9ade620` (GREEN commit)

**3. [Rule 1 - Bug] `fetch_json`/`fetch_text` guard against a `StaleData` already returned by `_get` before calling the classifier**
- **Found during:** Task 1 implementation, writing `test_session_exception_degrades_to_stale_data`
- **Issue:** The plan's action pseudocode is `fetch_json` returns `classify_response(self._get(path, referer_page=referer_page), feed=path)` unconditionally. Once `_get` can return either a real response or a `StaleData` (per fix #1 above), passing a `StaleData` object into `classify_response` -- which expects `HasHeadersAndText` -- would raise `AttributeError` on `.status_code`.
- **Fix:** `fetch_json`/`fetch_text` check `isinstance(resp, StaleData)` and return it directly, only calling the classifier on an actual response object.
- **Files modified:** `engine/ingest/idx_fetch.py`
- **Verification:** `test_session_exception_degrades_to_stale_data` and the full suite pass.
- **Committed in:** `9ade620` (GREEN commit)

---

**Total deviations:** 3 auto-fixed (all Rule 1 -- bug fixes required to satisfy the plan's own stated `<behavior>` guarantees and `<verify>` gates; no scope change, no architectural change)
**Impact on plan:** None of the three fixes change any public signature, constant, or test name specified in the plan's `<interfaces>` block. All plan-mandated exact test names (`test_warm_up_precedes_fetch`, `test_playwright_stub_not_implemented`, `test_retry_bounded`, `test_exhausted_retries_degrade`) exist and pass.

## Issues Encountered

None beyond the three auto-fixed items above.

## User Setup Required

None -- no external service configuration required. This plan does not make a live network call to idx.co.id; that is plan 02-05's Spike 1.

## TDD Gate Compliance

- RED gate: `c5c7df2` (`test(02-03): add failing tests for Fetcher protocol, retry, and pace`) -- confirmed failing at collection (`ModuleNotFoundError: No module named 'engine.ingest.idx_fetch'`) before implementation existed.
- GREEN gate: `9ade620` (`feat(02-03): implement Fetcher protocol, CurlCffiFetcher, and bounded retry`) -- all 21 tests pass after implementation.
- REFACTOR gate: not needed; no cleanup pass required after GREEN.

## Next Phase Readiness

- `engine/ingest/idx_fetch.py` exports exactly the surface plan 02-03's `<interfaces>` block promised: `IDX_BASE_URL`, `STOCK_SUMMARY_PATH`, `STOCK_SUMMARY_REFERER`, `NOTASI_KHUSUS_PATH`, pacing/retry constants, `Fetcher`, `CurlCffiFetcher`, `PlaywrightFetcher`, `pace`, `default_retrying`, `fetch_with_retry` -- ready for plans 02-05 (Spike 1 live execution), 02-06 (Spike 2, notasi khusus decode), and 02-07 to import directly.
- No blockers for downstream plans in this wave.

---
*Phase: 02-idx-access-host-foundation*
*Completed: 2026-08-10*

## Self-Check: PASSED

All 3 claimed files found on disk (engine/ingest/idx_fetch.py, engine/tests/test_idx_fetch.py,
this SUMMARY.md). Both claimed commit hashes (c5c7df2, 9ade620) found in
`git log --oneline --all`.
