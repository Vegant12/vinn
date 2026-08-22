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

## 06-10: test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it (pre-existing failure)

Fails identically on base commit `bb124a680fd5854d1ca8495a1882956a33f08428` (before this plan's
changes), with `outcome.graded == 0` instead of `1` and `skipped_grades == 1`. Not caused by
plan 06-10's changes (verified via `git stash` + re-run against unmodified files). Out of scope
per the deviation rules' scope boundary -- left unfixed. Root cause not investigated in depth;
likely `_close_on_or_before` in `engine/ledger/grading.py` failing to resolve a benchmark/close
price in this environment.

## 06-10: test_main_with_start_end_iterates_and_continues_past_a_failing_date pollutes the real repo

`main()` in `scripts/daily_engine.py` calls `run_date(conn, day=day, dry_run=args.dry_run)`
without passing `repo_root`, so it defaults to the module-level `REPO_ROOT` constant (the actual
script's real repo location) rather than any test-scratch directory. This test invokes `main()`
directly, which — during a `--run-integration` run — writes and commits real files
(`reports/daily/2026-06-15.md`, `reports/scorecard.md`) directly into whatever repo the test
suite happens to run from. This is a pre-existing bug in `main()`'s CLI wiring (no `--repo-root`
override, no test isolation), unrelated to plan 06-10's scope (only `run_date`'s dry_run/render
paths). Confirmed this pollutes the real worktree when run outside a fully isolated CI sandbox.
Flagged here rather than fixed — a CLI `--repo-root` flag or dependency-injection fix belongs to
a future plan; this plan intentionally avoided running that specific test to prevent further
repo pollution during verification.

## 06-10: test_non_trading_date_is_a_clean_skip (pre-existing failure, order-dependent)

Also fails identically on the post-Task-1 base commit with `outcome.skipped == False` instead
of `True` for `2026-01-01` when run as part of the full `--run-integration` suite (passes in
isolation via `-k dry_run`). Likely `calendar.is_trading_day`'s cache or the shared `pg_conn`
picking up state from an earlier test in the same session/transaction. Not caused by plan
06-10's changes -- reproduces with `git stash` against the unmodified Task-1 commit. Out of
scope per the deviation rules' scope boundary; left unfixed.
