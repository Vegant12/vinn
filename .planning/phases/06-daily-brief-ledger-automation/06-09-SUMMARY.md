---
phase: 06-daily-brief-ledger-automation
plan: 09
subsystem: brief
tags: [gap-closure, brief-08, degraded-tier, run-key]
dependency-graph:
  requires: ["engine/brief/gaps.py::FEED_TO_NAMESPACES", "engine/etl/run_log.py"]
  provides: ["engine/brief/load.py::_SOURCE_MATCHERS", "engine/brief/load.py::load_stale_feeds (fixed)"]
  affects: ["engine/brief/load.py", "engine/tests/test_brief_load.py"]
tech-stack:
  added: []
  patterns:
    - "per-source run_key matcher dict (_SOURCE_MATCHERS): each ETL module's own run_key
      convention gets a small (run_key: str, day: date) -> bool function that fails closed
      (returns False, never raises) on a malformed key, and SQL filtering moves to Python
      because no single WHERE predicate can express eight different string shapes"
key-files:
  created: []
  modified:
    - engine/brief/load.py
    - engine/tests/test_brief_load.py
decisions:
  - "Unknown-source fallback in _SOURCE_MATCHERS.get(source, _match_exact_day) preserves
    pre-fix behavior for any source not in the mapping, making this a strict widening of
    detection rather than a narrowing -- matches the plan's explicit requirement."
metrics:
  duration: "~20 minutes"
  completed: "2026-08-22"
---

# Phase 6 Plan 09: Per-source run_key matchers for load_stale_feeds Summary

Fixed `engine/brief/load.py::load_stale_feeds` so BRIEF-08's DEGRADED gap tier detects a
broken feed for all eight `etl_run_log` sources, not just the two (`ohlcv_flow`,
`ticker_flags`) whose `run_key` happens to be a plain `YYYY-MM-DD` string.

## What was built

**`engine/brief/load.py`** — Added eight small matcher functions (`_match_exact_day`,
`_match_month`, `_match_ihsg`, `_range_contains` + `_match_macro`/`_match_date_range`/
`_match_ticker_date_range`, `_match_financials`), one per real `run_key` shape documented in
each ETL module (`ihsg.py`, `macro.py`, `announcements.py`, `corporate_actions.py`,
`ownership.py`, `financials.py`). Each takes `(run_key: str, day: date) -> bool` and wraps every
`dt.date.fromisoformat` call in `try/except ValueError`, returning `False` on a malformed key
instead of raising — a corrupt row degrades to "not matched," never crashes the brief.
`_SOURCE_MATCHERS: dict[str, Callable[[str, dt.date], bool]]` maps all eight `etl_run_log.source`
values (`ohlcv_flow`, `ticker_flags`, `ihsg`, `ownership`, `macro`, `announcements`,
`corporate_actions`, `financials`) to their matcher.

`load_stale_feeds` was rewritten to drop the `run_key = %(run_key)s` SQL predicate entirely,
fetching `DISTINCT source, run_key` for every bad-status row instead, then filtering in Python:
`_SOURCE_MATCHERS.get(source, _match_exact_day)(run_key, day)`. The unknown-source fallback to
`_match_exact_day` preserves prior behavior for any source not in the mapping, so the change is a
strict widening of what gets detected, never a narrowing.

**`engine/tests/test_brief_load.py`** — Rewrote `test_load_stale_feeds_excludes_ok_runs` to seed
production-accurate shapes (`macro` as `bi_rate:{day}`, `ihsg` as `YYYY-MM`, `announcements` as a
`{day}..{day}` range) instead of the uniform `day.isoformat()` that previously masked the bug;
the expected outcome (`frozenset({"ohlcv_flow", "macro", "ihsg"})`) is unchanged, only the seeded
shapes changed. Added seven new integration tests, one per previously-broken source
(`test_load_stale_feeds_matches_ihsg_chart_shape`, `_matches_macro_usdidr_range`,
`_matches_announcements_range`, `_matches_corporate_actions_ticker_range`,
`_matches_ownership_month`, `_matches_financials_year`) plus a negative case
(`test_load_stale_feeds_out_of_range_row_does_not_match`) proving an out-of-range `usdidr:` row
does not falsely match, so the fix does not trade false negatives for false positives.

## Deviations from Plan

None — plan executed exactly as written.

### Not investigated further (environment limitation, not a deviation)

This sandbox has no running Docker/Postgres daemon (`docker ps` fails to reach the daemon
socket) and `IDX_POSTGRES_TEST_DSN` is unset, so none of the `@pytest.mark.integration` tests in
`engine/tests/test_brief_load.py` (including all 8 stale-feeds tests) could be executed against a
live Postgres in this environment. They were verified statically: the file imports cleanly,
`uv run pytest engine/tests/test_brief_load.py -k "not integration" -q` passes with zero
failures, and every new matcher was hand-traced against the `<behavior>` examples in the plan
(chart-prefix/month/range/ticker-range/year matching, malformed-key fail-closed, out-of-range
rejection). They should be run with a live `IDX_POSTGRES_TEST_DSN` (e.g.
`docker compose up -d postgres`) before being trusted as green in CI.

## Known Stubs

None. No hardcoded empty value, placeholder text, or unwired data source was introduced.

## Threat Flags

None. `engine/brief/load.py::load_stale_feeds` implements exactly the mitigation already named
in the plan's `<threat_model>` (T-06-09-01, T-06-09-02) — no new network endpoint, auth path,
file-access pattern, or schema change at a trust boundary was introduced. All matcher inputs
remain internally-produced `etl_run_log` rows, never external/user input.

## Self-Check: PASSED

- FOUND: engine/brief/load.py
- FOUND: engine/tests/test_brief_load.py
- FOUND: commit 0470b49 (fix(06-09): per-source run_key matchers in load_stale_feeds)
- FOUND: commit c93f90a (test(06-09): replace masking fixture, add per-source stale-feed coverage)
- `grep -n "_SOURCE_MATCHERS" engine/brief/load.py` shows the mapping definition and both usage
  sites (docstring reference + `.get()` call)
- `grep -n "run_key.*day.isoformat" engine/brief/load.py` only matches inside docstrings/comments,
  never inside the SQL `WHERE` clause of `load_stale_feeds`
- `grep -c "def test_load_stale_feeds" engine/tests/test_brief_load.py` returns 8
- `uv run pytest engine/tests/ -k "brief" -q` passes with zero failures (integration tests skip
  cleanly, no DSN configured)
