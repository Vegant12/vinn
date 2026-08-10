---
phase: 02-idx-access-host-foundation
plan: 01
subsystem: infra
tags: [curl_cffi, tenacity, pydantic-settings, dataclasses, typing.Protocol, uv]

# Dependency graph
requires: []
provides:
  - "engine/ingest package with result.py (Ok/TextOk/StaleData/FetchResult/TextFetchResult) and classify.py (classify_response/classify_text_response)"
  - "curl_cffi, tenacity, pydantic-settings locked as runtime deps; playwright locked but not installed (optional `browser` group)"
affects: [02-03, 02-05, 02-06]

# Tech tracking
tech-stack:
  added: [curl_cffi>=0.16.0, tenacity>=9.1.4, pydantic-settings>=2.15.0, "playwright>=1.62.0 (optional, not installed)"]
  patterns:
    - "Response classification happens BEFORE json.loads, never after -- content-type gate then challenge-marker check then json.loads guarded by JSONDecodeError"
    - "Degraded fetch outcomes are typed values (StaleData), never raised exceptions -- callers branch on isinstance, nothing propagates past the classifier"
    - "Named REASON_* string constants at module top, no inline literals at call sites (mirrors engine/checks/repo_hygiene.py's MAX_BYTES/FORBIDDEN_SUFFIXES convention)"
    - "typing.Protocol (HasHeadersAndText) for structural typing so classifier tests never construct a real curl_cffi.Response"

key-files:
  created:
    - engine/ingest/__init__.py
    - engine/ingest/result.py
    - engine/ingest/classify.py
    - engine/tests/test_classify.py
  modified:
    - pyproject.toml
    - uv.lock

key-decisions:
  - "mypy --strict passed cleanly against curl_cffi/tenacity with no [[tool.mypy.overrides]] needed -- both ship type information usable by mypy as installed, so the plan's conditional override block was not added"
  - "Wrapped the two plan-mandated module docstrings (result.py, classify.py) across multiple lines to fit the repo's ruff line-length=100 rule while preserving their exact specified text verbatim"

patterns-established:
  - "Fetch classification pattern: HTTP status >=400 short-circuits first (order is load-bearing), then content-type gate, then challenge-marker check, then guarded json.loads -- codified in classify.py for reuse by 02-03's retry wrapper and 02-05/02-06's live fetchers"

requirements-completed: [ACCESS-03, ACCESS-04]

# Metrics
duration: 8min
completed: 2026-08-10
---

# Phase 02 Plan 01: IDX Access Foundation -- Typed Fetch Results & Response Classifier Summary

**Typed `Ok`/`TextOk`/`StaleData` fetch-result vocabulary plus a pure `classify_response`/`classify_text_response` pair that makes the canonical Cloudflare-challenge-as-JSONDecodeError failure structurally unreachable, backed by curl_cffi/tenacity/pydantic-settings now locked into the project.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-08-10T20:26:00+07:00 (approx, first commit 20:27:11)
- **Completed:** 2026-08-10T20:29:43+07:00
- **Tasks:** 2 (Task 2 executed as TDD: RED then GREEN)
- **Files modified:** 6 (pyproject.toml, uv.lock, engine/ingest/__init__.py, engine/ingest/result.py, engine/ingest/classify.py, engine/tests/test_classify.py)

## Accomplishments
- `curl_cffi`, `tenacity`, `pydantic-settings` added as runtime dependencies and locked via `uv lock`; `playwright` declared in a new `browser` optional-dependency group (locked, not installed) per ACCESS-05/D-05
- `engine/ingest/` is now a real importable package (`__init__.py` replaces the placeholder `.gitkeep`)
- `engine/ingest/result.py` defines the frozen `Ok`/`TextOk`/`StaleData` dataclasses, five named `REASON_*` constants, and the `FetchResult`/`TextFetchResult` union aliases that plans 02-03, 02-05 and 02-06 will import directly
- `engine/ingest/classify.py` implements `classify_response` and `classify_text_response` with the load-bearing check order (HTTP error status first, then content-type/challenge-marker, then guarded `json.loads`) so a Cloudflare challenge page can never surface as an unhandled `JSONDecodeError`
- 16 tests in `engine/tests/test_classify.py` cover every `<behavior>` bullet in the plan, including the required `test_challenge_page_classified_not_parsed`
- Full repo suite (150 tests), `mypy --strict`, `ruff check`, and `engine.checks.repo_hygiene` all pass clean

## Task Commits

Each task was committed atomically:

1. **Task 1: Add curl_cffi, tenacity, pydantic-settings; create the engine.ingest package** - `aab76b0` (feat)
2. **Task 2 RED: Failing tests for typed fetch results and response classifier** - `ffa522e` (test)
3. **Task 2 GREEN: Implement response classifier (ACCESS-03, ACCESS-04)** - `4f981ea` (feat)

**Plan metadata:** (this commit, docs: complete plan)

_Note: Task 2 used the TDD flow (RED -> GREEN); no REFACTOR commit was needed, the GREEN implementation matched the plan's specified shape without further cleanup._

## Files Created/Modified
- `pyproject.toml` - added curl_cffi/tenacity/pydantic-settings to `[project].dependencies`; added `[project.optional-dependencies] browser = ["playwright>=1.62.0,<2"]`
- `uv.lock` - relocked; adds certifi, cffi, curl-cffi, greenlet, playwright, pycparser, pydantic-settings, pyee, python-dotenv, tenacity
- `engine/ingest/__init__.py` - empty package marker, replaces `engine/ingest/.gitkeep` (git recorded as a rename)
- `engine/ingest/result.py` - `Ok`, `TextOk`, `StaleData` frozen dataclasses; `REASON_CHALLENGE`/`REASON_NON_JSON`/`REASON_HTTP_ERROR`/`REASON_MALFORMED_JSON`/`REASON_RETRIES_EXHAUSTED`; `FetchResult`/`TextFetchResult` union aliases
- `engine/ingest/classify.py` - `HasHeadersAndText` Protocol, `CHALLENGE_MARKER`/`JSON_CONTENT_TYPE`/`RETRIABLE_STATUS` constants, `classify_response`, `classify_text_response`
- `engine/tests/test_classify.py` - `FakeResponse` stub + 16 fixture-driven tests, zero network access

## Decisions Made
- No `[[tool.mypy.overrides]]` block added for `curl_cffi`/`tenacity` -- `uv run mypy engine/` passed cleanly against both without one, and the plan explicitly said not to add an override for a module that type-checks cleanly.
- Both plan-specified module docstrings (`result.py`, `classify.py`) were reflowed across multiple lines rather than left as single lines, because the single-line form exceeded the repo's `ruff` `line-length = 100` setting (111 and 107 chars respectively). Text content is unchanged, only line breaks were added. This is a Rule 1 (auto-fix, lint compliance) deviation, not a scope change.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Lint compliance] Wrapped two plan-mandated module docstrings to satisfy ruff line-length=100**
- **Found during:** Task 2 (GREEN phase, `uv run ruff check engine/`)
- **Issue:** The exact single-line docstrings specified in the plan for `engine/ingest/result.py` and `engine/ingest/classify.py` are 111 and 107 characters respectively, exceeding the repo's `[tool.ruff] line-length = 100`.
- **Fix:** Reflowed each docstring across two lines (module path + requirement ID + purpose on line 1, remainder on line 2), preserving the exact wording.
- **Files modified:** `engine/ingest/result.py`, `engine/ingest/classify.py`
- **Verification:** `uv run ruff check engine/` reports "All checks passed!"
- **Committed in:** `4f981ea` (Task 2 GREEN commit)

**2. [Rule 1 - Type compliance] Typed `FakeResponse.headers` as `collections.abc.Mapping[str, str]` instead of `dict[str, str]`**
- **Found during:** Task 2 (GREEN phase, `uv run mypy engine/`)
- **Issue:** `mypy --strict` treats `Protocol` attribute matching invariantly for mutable members; a `dict[str, str]`-typed test fixture failed to satisfy `HasHeadersAndText.headers: Mapping[str, str]` across all 10 call sites in `test_classify.py`.
- **Fix:** Changed `FakeResponse.headers`'s declared type to `Mapping[str, str]` (still constructed via `dict` literal at each call site, which satisfies the wider annotation).
- **Files modified:** `engine/tests/test_classify.py`
- **Verification:** `uv run mypy engine/` reports "Success: no issues found in 34 source files"
- **Committed in:** `4f981ea` (Task 2 GREEN commit)

---

**Total deviations:** 2 auto-fixed (both Rule 1, lint/type compliance -- no logic or scope change)
**Impact on plan:** Neither fix altered behavior specified by the plan; both were required to satisfy the repo's existing `mypy --strict` / `ruff` gates that this plan's own `<verify>` blocks invoke.

## Issues Encountered
None beyond the two auto-fixed lint/type items above.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- `engine/ingest/result.py` and `engine/ingest/classify.py` are ready to be imported by plan 02-03 (the `tenacity`-wrapped `CurlCffiFetcher`), and by 02-05/02-06 (Spike 1 and Spike 2 execution scripts).
- `engine/tests/test_classify.py` intentionally does not include real captured fixture files (`idx_challenge_page.html`, `idx_stock_summary_sample.json`) per the plan and 02-RESEARCH.md -- those arrive from plan 02-05's live Spike 1 run.
- No blockers for downstream plans in this wave.

---
*Phase: 02-idx-access-host-foundation*
*Completed: 2026-08-10*

## Self-Check: PASSED

All 7 claimed files found on disk (pyproject.toml, uv.lock, engine/ingest/__init__.py,
engine/ingest/result.py, engine/ingest/classify.py, engine/tests/test_classify.py,
this SUMMARY.md). All 3 claimed commit hashes (aab76b0, ffa522e, 4f981ea) found in
`git log --oneline --all`.
