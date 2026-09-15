---
phase: 13-cloud-foundation-sizing-cas-spike
fixed_at: 2026-09-15T06:13:03Z
review_path: .planning/phases/13-cloud-foundation-sizing-cas-spike/13-REVIEW.md
iteration: 1
findings_in_scope: 3
fixed: 3
skipped: 0
status: all_fixed
---

# Phase 13: Code Review Fix Report

**Fixed at:** 2026-09-15T06:13:03Z
**Source review:** .planning/phases/13-cloud-foundation-sizing-cas-spike/13-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 3 (1 critical, 2 warning; 3 info findings excluded by `fix_scope: critical_warning`)
- Fixed: 3
- Skipped: 0

## Fixed Issues

### CR-01: Scratch repo is not deleted if the post-create visibility check fails

**Files modified:** `scripts/spike_graphql_cas.py`
**Commit:** 8f31cc8
**Applied fix:** `create_scratch_repo()` now makes a best-effort attempt to delete the
just-created repo (via the existing `delete_scratch_repo()`) before raising `SystemExit` when
the post-create visibility check does not come back `{"visibility": "PRIVATE"}`. The
`delete_scratch_repo()` call is wrapped in its own `try/except subprocess.CalledProcessError`
so a failed cleanup attempt cannot mask the original visibility problem or replace the
`SystemExit`; the abort message reports whether the cleanup succeeded or failed and, on
failure, tells the operator to run `gh repo delete` manually immediately. No existing test
exercises `create_scratch_repo`/`delete_scratch_repo` (both invoke the real `gh` CLI), so this
is a targeted, low-risk change. Verified: `python -m ast.parse`, `ruff check` clean, and all 26
tests in `engine/tests/test_spike_graphql_cas.py` still pass.

### WR-01: `measure_wan_write.py`'s "real db count" sizing never actually fires — batch is always floor-sized

**Files modified:** `scripts/measure_wan_write.py`, `engine/tests/test_measure_wan_write.py`
**Commit:** d1b3e8d
**Applied fix:** Added `SOURCE_TO_TABLES` (mapping `etl_run_log.source` values, confirmed via
each ETL module's own `ETL_SOURCE` constant, to the physical table(s) they populate —
`ohlcv_flow` → `ohlcv`+`flow`, `ticker_flags` → `ticker_flags`) and a new
`_table_counts_from_sources()` helper that translates `db_baseline()`'s source-keyed row
counts into table-keyed counts before they reach `batch_sizes()`. The call site in
`_run_writing_mode()` now does `batch_sizes(_table_counts_from_sources(db_counts))` instead of
`batch_sizes(db_counts)`. `batch_sizes()` itself and `FLOOR` are untouched (as instructed) —
tables with no known `etl_run_log.source` (`indicators`, `etl_run_log`) still fall back to
FLOOR exactly as before, while `ohlcv`/`flow`/`ticker_flags` now pick up a real production
count when one exceeds the floor. Kept the existing `test_batch_sizes_uses_floor` test
(which exercises `batch_sizes()` in isolation with table-keyed input) unchanged and added two
new regression tests — `test_table_counts_from_sources_maps_ohlcv_flow_to_both_tables` and
`test_db_baseline_shaped_input_beats_floor_through_batch_sizes` — that exercise the
`db_baseline()`-shaped (source-keyed) path end to end through `batch_sizes()`, per REVIEW.md's
explicit fix suggestion, so this key mismatch cannot silently recur. Verified: `ast.parse`,
`ruff check` clean, and `engine/tests/test_measure_wan_write.py` passes (13 passed, 1 skipped
integration test unaffected).

### WR-02: A mid-batch exception skips the "leftover synthetic rows" diagnostic and risks an unclosed connection

**Files modified:** `scripts/measure_wan_write.py`
**Commit:** b3f78fa
**Applied fix:** Nested the `cleanup(conn)` / `_log_row(...)` / `_count_leftover_synthetic_rows(conn)`
/ `print("FAIL: ...")` sequence inside its own `try/finally` within `_run_writing_mode()`'s
outer `finally` block, with `conn.close()` moved into the innermost `finally`. This guarantees
the "FAIL: cleanup left N synthetic rows behind" diagnostic still has a chance to print before
an exception from `run_batch()` (or elsewhere in the `try` body) propagates out of the
function, and guarantees `conn.close()` runs even if `cleanup(conn)` or the leftover count
itself raises (e.g. from the same network blip that killed the batch) — closing the "leaked
connection with no diagnostic" gap the review flagged. The `if leftover: return 1` logic after
the `try/finally` statement is unchanged and only reached on the non-exception path. Verified:
`ast.parse`, `ruff check` clean, and `engine/tests/test_measure_wan_write.py` passes (13
passed, 1 skipped integration test unaffected).

## Skipped Issues

None — all in-scope findings were fixed.

---

_Fixed: 2026-09-15T06:13:03Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
