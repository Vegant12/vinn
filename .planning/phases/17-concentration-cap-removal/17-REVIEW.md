---
phase: 17-concentration-cap-removal
reviewed: 2026-10-02T00:00:00Z
depth: standard
files_reviewed: 28
files_reviewed_list:
  - engine/brief/load.py
  - engine/brief/render.py
  - engine/risk/book.py
  - engine/risk/checks.py
  - engine/risk/engine.py
  - engine/risk/limits.py
  - engine/risk/portfolio.py
  - engine/risk/version.py
  - engine/schema/override.py
  - engine/schema/risk_verdict.py
  - engine/triggers/positions.py
  - mcp_servers/idx_journal/tools/reads.py
  - scripts/record_override.py
  - infra/schema.sql
  - .github/workflows/ci.yml
  - .pre-commit-config.yaml
  - policy/IPS.md
  - engine/tests/test_brief_load.py
  - engine/tests/test_brief_render.py
  - engine/tests/test_risk_checks.py
  - engine/tests/test_risk_engine.py
  - engine/tests/test_risk_verdict_schema.py
  - engine/tests/test_record_override.py
  - engine/tests/test_policy_docs.py
  - engine/tests/test_journal_lock_retrofit.py
  - engine/tests/test_phase5_coverage.py
  - engine/tests/test_trigger_replay.py
  - engine/tests/test_daily_engine.py
findings:
  critical: 0
  warning: 1
  info: 3
  total: 4
status: issues_found
---

# Phase 17: Code Review Report

**Reviewed:** 2026-10-02
**Depth:** standard
**Files Reviewed:** 28
**Status:** issues_found

## Summary

The cap removal is clean in the live engine path. `checks.py`, `engine.py`, `limits.py`, `book.py`, `risk_verdict.py` and `override.py` no longer reference the retired checks, and the liquidity fail-closed branch is intact. The stale-row DELETE in `write_date` and the loader in `brief/load.py` are both scoped to `CHECK_IDS` with bound parameters, so retired history is preserved and the strict `RiskVerdictRow` model never sees a retired id. `ledger/overrides.jsonl` is empty, so tightening `OverrideEntry.check_id` to the live set breaks no stored data. The schema CHECK list correctly still admits retired ids. I found one cross-module inconsistency that this phase left behind and a few minor items.

Test files were skimmed only for reliability issues; none found. The only remaining retired-id fixtures are in `engine/tests/test_idx_data_tools.py` (outside the review scope), where they are deliberately historical rows.

## Warnings

### WR-01: `get_risk_report` MCP tool does not scope to live check ids

**File:** `mcp_servers/idx_data/tools/triggers_risk.py:139-190` (consumer of the table changed here)
**Issue:** Phase 17 scoped the brief loader (`engine/brief/load.py::load_risk_verdicts`) and the `write_date` DELETE to `CHECK_IDS`, but the `idx-data` MCP tool `get_risk_report` still does `SELECT ... FROM risk_verdicts WHERE ts = %(ts)s` with no check_id filter. Consequences:
1. `get_risk_report()` with no date resolves `max(ts)`. For any date evaluated before Phase 17, or any date re-run after it (retired rows are deliberately never deleted), the report mixes retired `single_position`/`sector`/`top5_concentration` rows, including grandfathered WARNs, with live rows. The `blocks`/`warns`/`passes` counts then include retired checks.
2. The brief and the MCP report disagree for the same date, which is the exact double-source drift the project's architecture rules warn about.
3. `ruleset_ver = rows[0][7]` is taken from an arbitrary row. After a re-run of a historical date this can be a `1.x` version beside `2.0.0` rows.

**Fix:** Filter to the live set in the query, and take the version from the live rows.
```python
from engine.schema.risk_verdict import CHECK_IDS
rows = fetch_all(
    ctx,
    "SELECT check_id, subject, verdict, limit_value, observed_value, "
    "grandfathered, evidence, ruleset_ver, as_of FROM risk_verdicts "
    "WHERE ts = %(ts)s AND check_id = ANY(%(live)s::text[]) ORDER BY check_id, subject",
    {"ts": ts, "live": list(CHECK_IDS)},
)
```
If exposing history through this tool is intended, add an explicit `include_retired` parameter rather than mixing silently.

## Info

### IN-01: Stale and now-dead assertions in `test_criterion_4`

**File:** `engine/tests/test_phase5_coverage.py:151-185`
**Issue:** The docstring was patched with a parenthetical in the middle of a sentence and now reads awkwardly. The comment at line 168 says correlated_cluster writes only when "measure_correlation finds >= 2 tickers", but `CORRELATION_MIN_CLUSTER` is 3. The grandfathered-rows assertion (lines 174-185) can no longer fail for live rows, because live code always writes `grandfathered=False`. It only inspects historical rows.
**Fix:** Rewrite the docstring cleanly, correct "2" to "3 (CORRELATION_MIN_CLUSTER)", and either drop the grandfathered block or assert that live check ids never carry `grandfathered=True`.

### IN-02: `version.py` bump-rule example references a retired concept

**File:** `engine/risk/version.py:5-7`
**Issue:** The minor-bump example reads "(e.g. an IPS.md sizing cap)", but no sizing cap exists any more. The remaining limit constants are the liquidity multiple/divisor and the correlation threshold, window and min-cluster size.
**Fix:** Change the example to "(e.g. the liquidity multiple or correlation threshold)".

### IN-03: Remaining `grandfathered` plumbing is retained, but no live producer sets it

**File:** `engine/schema/risk_verdict.py:56,67-71`, `engine/checks.py` (all `grandfathered=False` call sites)
**Issue:** Every live check hard-codes `grandfathered=False`, so the `RiskVerdictRow` validator branch is only reachable from historical or test data. This is intentional (D-05) and documented, so it is not a defect. Note it so a later cleanup phase does not remove the column and break replay of stored rows.
**Fix:** None required. Optionally add a one-line comment on the field noting that it is history-only.

---

_Reviewed: 2026-10-02_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
