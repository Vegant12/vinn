---
phase: 11-schedule-data-compute-pipeline
plan: 02
subsystem: brief-gap-taxonomy
tags: [brief, gaps, alert-gate, ops, data-quality]
dependency-graph:
  requires: []
  provides:
    - "FEED_TO_NAMESPACES entries for the two Phase 11 compute sources (adjust, indicators) and the reconcile cross-check"
  affects:
    - engine/brief/gaps.py::classify_gaps
    - engine/brief/load.py::load_stale_feeds (consumer, unchanged)
    - engine/checks/alert_gate.py::alert_reasons (consumer, unchanged)
tech-stack:
  added: []
  patterns:
    - "Empty-tuple FEED_TO_NAMESPACES entry as an explicit no-op signal, distinct from an absent key (which falls through to the source's own name)"
key-files:
  created: []
  modified:
    - engine/brief/gaps.py
    - engine/tests/test_brief_gaps.py
decisions:
  - "adjust maps to (\"ohlcv\",), not its own \"adjust\" namespace -- a failed adj_factor recompute degrades the price series itself, so a fired level trigger reading ohlcv.* escalates to BLOCKING (D-05, T-11-08)"
  - "reconcile maps to () -- a routine IDX-vs-yfinance divergence report is a cross-check, never a source of record, and must never manufacture a gap or erode the OPS-06 alert budget (D-06, T-11-09/T-11-10)"
metrics:
  duration: "~15 min"
  completed: 2026-09-02
---

# Phase 11 Plan 02: FEED_TO_NAMESPACES mapping for adjust/indicators/reconcile Summary

Mapped the two Phase 11 compute sources (`adjust`, `indicators`) and the `reconcile` cross-check
into `engine/brief/gaps.py`'s `FEED_TO_NAMESPACES` constant so an ETL/compute failure surfaces in
exactly the two channels D-05 specifies -- a gap tier in the brief always, and an ops alert only
when a fired trigger is refused a rating change -- with `reconcile` deliberately excluded from
manufacturing any gap at all.

## What Changed

**Task 1 (`engine/brief/gaps.py`):** Added `"adjust": ("ohlcv",)` and `"reconcile": ()` to
`FEED_TO_NAMESPACES`, each with the plan's verbatim rationale comment, plus one added sentence to
the constant's docstring explaining that an empty-tuple entry is a deliberate no-op distinct from
an absent key. `"indicators": ("indicators",)` was left unchanged (already declared, per plan).
No change to `classify_gaps`, no new tier, no new constant, no change to
`engine/brief/load.py::_SOURCE_MATCHERS`.

**Task 2 (`engine/tests/test_brief_gaps.py`):** Appended seven tests under a `Phase 11 / D-05,
D-06` header, pinning:
1. A stale `adjust` source alone -> one DEGRADED `ohlcv.*` gap, no blocking.
2. A stale `adjust` source with a FIRED `T_STOP` (required fields start with `ohlcv.`) ->
   BLOCKING, `rating_change_refused("BBRI")` is `True`.
3. A stale `indicators` source with a FIRED `T_RSI` (sole required field `indicators.rsi14`) ->
   BLOCKING.
4. A stale `reconcile` source, even alongside a FIRED trigger -> zero gap items whose field
   starts with `"reconcile"`, `blocking_for("BBRI")` empty.
5. `alert_reasons` on an OK-status day with `blocking_gap=False` -> `[]`.
6. `alert_reasons` on `blocking_gap=True` -> contains `"BRIEF-09"`; on a PARTIAL run -> contains
   `"OPS-05"`.
7. `run_status(skipped=False, committed=True, errors=())` -> `"OK"` (the mechanical basis of
   D-06's "quiet ETL hiccup" case).

The trigger choices are named in module-level constants (`OHLCV_TRIGGER = "T_STOP"`,
`INDICATORS_TRIGGER = "T_RSI"`) with a comment stating which `TRIGGER_REQUIRED_FIELDS` entry
drove each choice, per the plan's instruction not to hardcode a guess. The `RunLogRow` builder
(`_run_row`) reuses the field set and shape from `engine/tests/test_alert_gate.py::_row` as
instructed. No test is marked `@pytest.mark.integration`; all run with no database and no network.

## Verification

- `uv run pytest engine/tests/test_brief_gaps.py -q` -- 28 tests, all pass.
- `uv run pytest engine/tests/test_brief_load.py engine/tests/test_brief_render.py
  engine/tests/test_alert_gate.py -q` -- no regression.
- `uv run pytest -q` (whole suite) -- exit code 0. The report line "1 snapshot failed. 13
  snapshots passed" is `syrupy`'s own summary noise from a test that intentionally exercises a
  simulated failure path (consistent with exit code 0 and zero `FAILED` entries in the run);
  confirmed unrelated to this plan by reproducing it identically before Task 2's changes were
  applied (`git stash` + rerun).
- `uv run ruff check .` -- all checks passed.
- `uv run mypy engine/brief/gaps.py` and `uv run mypy engine/tests/test_brief_gaps.py`
  (individually) -- clean.
- `uv run mypy` (whole repo) -- 371 pre-existing errors in 11 unrelated files (`test_phase9_coverage.py`,
  `test_miscalibration.py`, `mcp_servers/idx_data/tools/peers.py`, `test_agent_definitions.py`).
  None reference `engine/brief/gaps.py` or `engine/tests/test_brief_gaps.py`. Confirmed
  pre-existing by `git stash`-ing this plan's Task 2 changes and re-running mypy against the
  identical Task-1-only state: same 371 errors, same files. Out of scope per the deviation
  rules' scope boundary (pre-existing failures in unrelated files) -- not fixed.
- `git diff --stat` against the plan's base commit shows exactly two files changed:
  `engine/brief/gaps.py` and `engine/tests/test_brief_gaps.py`, matching the plan's
  `<verification>` requirement.
- All Task 1 and Task 2 acceptance-criteria greps/asserts (literal `"adjust": ("ohlcv",),`,
  literal `"reconcile": (),`, `FEED_TO_NAMESPACES` value checks, `adjust`/`reconcile`/
  `alert_reasons`/`D-06` occurrence counts, no new `pytest.mark.integration`) were run
  individually and all pass.

## Deviations from Plan

None -- plan executed exactly as written. Both tasks' `<action>` blocks were followed verbatim,
including the required comment text.

## Threat Flags

None. This plan only edits a pure mapping constant (`FEED_TO_NAMESPACES`) and its tests -- no new
network endpoint, auth path, file access pattern, or schema change at a trust boundary. The
plan's own `<threat_model>` (T-11-08 through T-11-12) is the complete accounting; nothing beyond
it was introduced.

## Self-Check: PASSED

- `engine/brief/gaps.py` -- FOUND, contains `"adjust": ("ohlcv",),` and `"reconcile": (),`.
- `engine/tests/test_brief_gaps.py` -- FOUND, contains the seven new Phase 11 tests.
- Commit `64cfc7d` (Task 1) -- FOUND in `git log`.
- Commit `0b9dc2e` (Task 2) -- FOUND in `git log`.
