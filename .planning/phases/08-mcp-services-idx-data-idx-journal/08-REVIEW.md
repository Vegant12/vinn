---
phase: 08-mcp-services-idx-data-idx-journal
status: issues-found
reviewed: 2026-08-25
scope: full phase diff (waves 1-7, plans 08-01 through 08-09)
---

# Phase 08 Code Review

No correctness bugs found in application code. One real bug found in CI tooling added by this phase; the rest are cleanup/reuse/efficiency findings, all low severity and non-blocking.

## Findings

### 1. CI: `set -e` swallows diagnostic output on real DSVC-04 failure (correctness)
**File:** `.github/workflows/ci.yml:313`
GitHub Actions' default shell runs with `bash -eo pipefail`. `OUT=$(uv run pytest ... 2>&1)` aborts the script immediately if pytest exits non-zero for a genuine test failure (not the "silently skipped" case this step exists to catch) — before `echo "$OUT"` or the `::error` annotations run. The job still fails (red X), but with no pytest output and no `DSVC-04` annotation, defeating the step's stated diagnostic purpose.
**Fix:** `OUT=$(uv run pytest engine/tests/test_idx_data_cold_start.py -q --run-integration 2>&1) || true` before the grep-based branching.

### 2. Test helper duplication: `_list_tools()` (reuse)
**File:** `engine/tests/test_phase8_coverage.py:44` (and 3 other test files)
The same `anyio.run(...list_tools)` helper is now privately redefined a 4th time across `test_idx_data_no_general_query.py`, `test_idx_journal_reads.py`, `test_commit_decision.py`, and this file. None live in `conftest.py`. A future FastMCP calling-convention change requires updating all four in lockstep.
**Fix:** Promote to a shared `engine/tests/conftest.py` helper.

### 3. Test helper duplication: heading-boundary slicing (reuse)
**File:** `engine/tests/test_phase8_coverage.py:146-156`
`_mcp_services_section()` is a third independent implementation of "slice to the next `## ` heading," alongside `engine/risk/portfolio.py`'s `_section_slice` and `test_phase6_coverage.py`'s inline variant — three different regexes that could silently diverge on edge cases (e.g. a `###` sub-heading).
**Fix:** Factor into one shared helper.

### 4. CI job Postgres service block duplicated a 4th time (reuse/efficiency)
**File:** `.github/workflows/ci.yml:264-273`
The new `mcp-servers` job's `services:` block is byte-identical to the one already repeated in `ca-replay`, `trigger-replay`, and `daily-engine`. Consistent with this file's existing (uncomposited) convention, but compounds drift risk on any future tweak (e.g. health-check retries).
**Fix (optional, larger scope):** A `.github/actions/pg-service` composite action.

### 5. `test_idx_data_cold_start.py` runs twice per CI push (efficiency)
**File:** `.github/workflows/ci.yml:296,313`
Runs once batched in "Phase 8 suites," then again alone in the DSVC-04 step purely to grep its stdout. Doubles that suite's Postgres round-trips for no added coverage.
**Fix:** Have the suite itself hard-fail (not skip) when `IDX_POSTGRES_TEST_DSN` is unset, and drop the second invocation.

### 6. `ruff` scope hardcoded in CI while `mypy` reads from `pyproject.toml` (consistency)
**File:** `.github/workflows/ci.yml:106` vs `:110`
mypy was deliberately made config-driven ("CI and config cannot drift apart"), but the adjacent `ruff check engine/ mcp_servers/` still hardcodes its path list with no matching `[tool.ruff]` include. A renamed/added top-level package needs a manual `ci.yml` edit for ruff but not mypy.
**Fix:** Add `include`/`extend-include` to `[tool.ruff]` in `pyproject.toml`, or accept the asymmetry as intentional and note why.

### 7. `print()` AST guard narrower than its claimed guarantee (coverage gap)
**File:** `engine/tests/test_phase8_coverage.py:211-222`
Only matches `ast.Call` where `func` is a bare `ast.Name(id="print")`. Misses `builtins.print(...)`, `from builtins import print as p`, or any indirection — all of which would corrupt the stdio JSON-RPC stream exactly as RUNBOOK.md warns against.
**Fix:** Document the narrower scope in the test docstring, or extend the AST match to catch attribute-access and aliased-import forms.

### 8. `RUNBOOK.md` re-read/re-parsed 5x per test run (efficiency)
**File:** `engine/tests/test_phase8_coverage.py:142-156`
`_runbook_text()`/`_mcp_services_section()` re-read the 800+ line file from disk on every call, invoked by 5 separate test functions.
**Fix:** `functools.lru_cache` or a module-scoped fixture.

### 9. Redundant re-explanation of the mypy `import X as X` idiom (consistency)
**File:** `engine/schema/override.py:426-430`
A new 5-line comment re-derives the rationale for the same idiom already used unremarked in `engine/etl/idx_sources.py` and `engine/etl/corporate_actions.py`.
**Fix:** Point back at the existing precedent instead of re-explaining from scratch.

## Recommendation

Fix #1 (CI `set -e`) directly — it's a genuine, cheap, high-confidence fix to phase 8's own new CI file. The rest are advisory cleanup items; address via `/gsd-code-review-fix 08` at leisure, or defer.
