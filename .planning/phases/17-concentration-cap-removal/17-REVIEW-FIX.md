---
phase: 17
fixed_at: 2026-10-02T00:00:00Z
review_path: .planning/phases/17-concentration-cap-removal/17-REVIEW.md
iteration: 1
findings_in_scope: 1
fixed: 1
skipped: 0
status: all_fixed
---

# Phase 17: Code Review Fix Report

**Fixed at:** 2026-10-02
**Source review:** .planning/phases/17-concentration-cap-removal/17-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 1
- Fixed: 1
- Skipped: 0

## Fixed Issues

### WR-01: `get_risk_report` MCP tool does not scope to live check ids

**Files modified:** `mcp_servers/idx_data/tools/triggers_risk.py`, `engine/tests/test_idx_data_tools.py`
**Commit:** 1321058
**Applied fix:** Both the `max(ts)` lookup and the verdict SELECT now filter `check_id = ANY(CHECK_IDS)`. As a result `ruleset_ver` and the block/warn/pass counts come only from live rows. Existing integration tests used the retired `single_position` id as a "live" fixture, so they were switched to `ticker_flag`. A new test, `test_get_risk_report_excludes_retired_check_ids`, was added. All 52 tests in test_idx_data_tools.py pass with `--run-integration`.

---

_Fixed: 2026-10-02_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
