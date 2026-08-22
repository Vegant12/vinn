# Deferred items — Phase 6

Out-of-scope discoveries logged during plan execution but not fixed (per executor SCOPE BOUNDARY).

## 06-04

- `engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates` fails
  pre-existing, unrelated to `engine/brief/scorecard.py` or this plan's files. Confirmed failing
  identically on `b168dd2` (the plan's base commit, before any 06-04 changes). Not touched.

## 06-08

- `uv run ruff check engine/` reports 5 pre-existing lint errors in
  `engine/tests/test_scorecard.py` (unused `UNCALIBRATED_BANNER`/`ScorecardStats` imports,
  ambiguous variable name `l`). Introduced by plan 06-04 (`5e5647a`), not touched by
  06-08 — `scripts/daily_engine.py`, `engine/tests/test_daily_engine.py` and
  `engine/tests/test_phase6_coverage.py` are individually ruff-clean.
