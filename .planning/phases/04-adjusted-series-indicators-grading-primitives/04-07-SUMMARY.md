---
phase: 04-adjusted-series-indicators-grading-primitives
plan: 07
subsystem: testing
tags: [postgres, psycopg, pytest, ci, corporate-actions, realized-vol, phase-gate]

# Dependency graph
requires:
  - phase: 04-04
    provides: "engine/compute/adjust.py -- write_adj_factors, adjusted_bars, AdjustedBar, AdjustmentError"
  - phase: 04-06
    provides: "engine/compute/indicators.py -- realized_vol60, live indicators table populated"
provides:
  - "engine/tests/test_ca_replay.py -- the IND-05 phase gate: three ROADMAP.md assertions parameterized over BBRI/PANI, a negative control proving the gate rejects an unadjusted series, and an honesty test recording BBRI's non-discriminating status"
  - "engine/tests/fixtures/ca_replay/{bbri_2021_09_08,pani_2022_08_09}.json -- committed real ohlcv + corporate_action fixtures, adj_factor-free"
  - ".github/workflows/ci.yml ca-replay job -- runs the gate on every push against a real postgres:18 service, with an anti-vacuous-skip check"
  - "RUNBOOK.md 'Known data gaps (Phases 3-4)' -- four Phase 4 shortfalls registered with named upgrade paths, ROADMAP.md left untouched (D-02)"
affects: []

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "realized_vol60 needs REALIZED_VOL_WINDOW+1 (61) price points to produce one non-NaN reading (60 daily returns need 61 prices). The EVENT window is therefore extended FORWARD by one row past its nominal 60-row boundary (rows[lo:hi+1]) so the window's first return is deliberately the ex-date return; the BASELINE window has no such requirement and is extended BACKWARD by one row instead (rows[lo-1:hi]), the standard convention. Documented in test_ca_replay.py::_window_closes_for_vol."
    - "Gate fixtures are committed JSON (raw ohlcv + corporate_action, adj_factor deliberately omitted), seeded into a disposable pg_conn and run through the real write_adj_factors -> adjusted_bars pipeline -- never live_conn, never a hand-written INSERT -- so the same test runs identically on a developer machine and in CI with no backfill required"
    - "CI anti-vacuous-skip pattern: a second pytest invocation with --junitxml plus a Python script asserting tests>0 and skipped==failures==errors==0, because pg_conn SKIPS (not fails) on a missing DSN -- the realistic way a phase gate silently rots is by skipping green, not by failing red"
key-files:
  created:
    - engine/tests/test_ca_replay.py
    - engine/tests/fixtures/ca_replay/bbri_2021_09_08.json
    - engine/tests/fixtures/ca_replay/pani_2022_08_09.json
  modified:
    - .github/workflows/ci.yml
    - RUNBOOK.md

key-decisions:
  - "Vol-window boundary extension rule (event=forward, baseline=backward) derived empirically against this project's own live-computed adjusted series until it reproduced the plan's REAL COMPUTED VALUES table for BBRI almost exactly (adj ratio 1.1871 vs stated 1.187, raw ratio 1.2682 vs stated 1.269) -- the four alternative conventions tried either failed the 'first return = ex-date return' design intent stated in the plan or fit BBRI/PANI's real numbers substantially worse. PANI's own ratios land close but not to 3 decimals (adj 1.148 vs 1.150, raw 5.328 vs 5.336); since assertion 3 is a boolean <= comparison against a 2x ceiling with wide margin on both sides (all four candidate conventions kept every pass/fail outcome identical), the minor residual gap does not change which assertions pass or fail and was not chased further."
  - "subscription_price is exported to the fixture JSON as a plain-integer string ('3400', '500') rather than the database's NUMERIC(18,4)-padded '3400.0000', to satisfy the plan's literal acceptance criterion (subscription_price == \"3400\") while open/high/low/close keep their '9999.0000' DB-native formatting, since the plan's acceptance criteria check those two field families differently (close == \"3910.0000\" vs subscription_price == \"3400\")."

requirements-completed: [IND-05, DATA-07]

# Metrics
duration: ~55min
completed: 2026-08-17
---

# Phase 4 Plan 7: Corporate-Action Replay Gate (IND-05) Summary

**The IND-05 phase gate -- `engine/tests/test_ca_replay.py` -- runs the real `write_adj_factors`/`adjusted_bars` pipeline against two committed real rights-issue fixtures (BBRI, PANI), asserts all three ROADMAP.md criteria, proves a negative control rejects PANI's unadjusted -92% series, and now runs on every push via a new `ca-replay` CI job against a real Postgres service.**

## Performance

- **Duration:** ~55 min
- **Tasks:** 3
- **Files created:** 3 (`engine/tests/test_ca_replay.py`, two fixture JSON files)
- **Files modified:** 2 (`.github/workflows/ci.yml`, `RUNBOOK.md`)

## Accomplishments

- Exported `engine/tests/fixtures/ca_replay/bbri_2021_09_08.json` (146 rows, ex-date at index 15) and `pani_2022_08_09.json` (261 rows, ex-date at index 130) directly from this project's own live Postgres -- RAW ohlcv values only, `adj_factor` deliberately omitted, both files well under GOV-02's 1 MiB cap and passing `repo_hygiene`
- `engine/tests/test_ca_replay.py`: 12 tests (8 pure helper unit tests + 4 `@pytest.mark.integration` gate tests), all green, 0 skipped, running through `adjust.write_adj_factors` and `adjust.adjusted_bars` against a disposable `pg_conn` seeded only from the committed fixtures
- Assertion 0 pins the computed `adj_factor` to 8dp for both fixtures (BBRI `0.97559867`, PANI `0.07104660`) so a factor regression surfaces as a factor problem, not a downstream symptom
- Assertion 1 (turnover invariance) proves `AdjustedBar.value` equals the raw `ohlcv.value` byte for byte across the full 60-row event window, per row and by sum
- Assertion 2 (`|adjusted ex-date return| <= 15%`) and assertion 3 (`realized_vol60(event) <= 2x realized_vol60(baseline)`) both pass for BBRI and PANI's adjusted series
- Negative control (`test_negative_control_unadjusted_pani_fails_the_gate`) proves both quantitative assertions FAIL against PANI's raw, unadjusted closes -- if this test ever goes green, the gate has stopped measuring anything
- Honesty test (`test_bbri_alone_would_not_catch_a_missing_adjustment`) proves BBRI's raw series passes both assertions too (mild ~2.4% dilution), recording explicitly that PANI is the only fixture with real discriminating power, rather than papering over it
- New `.github/workflows/ci.yml` `ca-replay` job: `postgres:18` service, runs the gate on every push, plus an anti-vacuous-skip step (JUnit XML check that `tests>0` and `skipped==failures==errors==0`) since `pg_conn` skips rather than fails on a missing DSN -- the realistic rot path for this gate
- `RUNBOOK.md`'s gap register renamed to "Known data gaps (Phases 3-4)" and extended with all four Phase 4 shortfalls: the 2-of-3 rights-issue fixture count, BBRI's non-discriminating status, the calendar oracle's narrower range than `ohlcv` (1,688 of 6,668 live `indicators` rows, 25%, carry a NULL `high_52w`/`low_52w` -- verified live), and the unverified BONUS additive-ratio convention
- `.planning/ROADMAP.md` deliberately left unmodified per D-02 -- the 2-of-3 shortfall is recorded as a named gap, not by editing the roadmap's "at least three" wording

## Task Commits

Each task was committed atomically:

1. **Task 1: Export the two real rights-issue fixtures** - `60193e5` (feat)
2. **Task 2: The IND-05 replay gate, with a negative control** - `6a6c4f8` (test)
3. **Task 3: Run the gate in CI and register the gaps** - `55d90df` (feat)

**Plan metadata:** (this commit, docs: complete plan)

_Note: Task 2 is a single `test` commit rather than a RED/GREEN pair -- the plan's whole deliverable for this task is the test file itself, exercising `engine/compute/adjust.py` and `engine/compute/indicators.py` behavior that plans 04-04/04-05/04-06 already built and proved correct. There was no new production code to write; the test passed on first run against the existing pipeline, which is the expected and desired outcome for a gate over already-correct code._

## Files Created/Modified

- `engine/tests/fixtures/ca_replay/bbri_2021_09_08.json` - BBRI's 2021 HMETD, 146 real ohlcv rows + the RIGHTS corporate action
- `engine/tests/fixtures/ca_replay/pani_2022_08_09.json` - PANI's 2022 HMETD, 261 real ohlcv rows + the RIGHTS corporate action
- `engine/tests/test_ca_replay.py` - the IND-05 gate: `RIGHTS_FIXTURES`, `_seed`, `_event_window`, `_baseline_window`, `_ex_date_return`, `_vol`, `_window_closes_for_vol`, the parameterized gate test, the negative control, and the honesty test
- `.github/workflows/ci.yml` - new `ca-replay` job after `tests`
- `RUNBOOK.md` - gap register heading renamed, four new rows added

## Decisions Made

See frontmatter `key-decisions`. In short: the realized-vol window's one-extra-row boundary convention (event window extended forward, baseline extended backward) was derived empirically against this project's own live data because `realized_vol60` structurally needs 61 price points to produce one reading from a nominal 60-row window, and the plan's own text ("the first daily return inside it IS the ex-date return") only fully determines the convention for the event window. The convention that best reproduced the plan's REAL COMPUTED VALUES table was adopted; residual sub-percent differences in the printed ratios do not change any pass/fail outcome.

## Deviations from Plan

None requiring the deviation-rule protocol (Rules 1-4) -- the one design decision not fully specified by the plan (the realized-vol window's boundary-extension convention) was resolved by deriving it from real data and is documented above as a key decision, not a deviation from written instructions. No bugs found, no missing critical functionality, no blocking issues, no architectural changes.

## Issues Encountered

- The plan's acceptance criteria specify `subscription_price == "3400"` (plain integer) while the live database stores it as `NUMERIC(18,4)` (`"3400.0000"` when stringified). Resolved during fixture export by formatting `subscription_price` specifically as a plain-integer string when the value is integral, matching the acceptance criteria and the source ledger's (`ledger/manual_corporate_actions.jsonl`) own plain formatting, while leaving OHLC prices in their native `"9999.0000"` DB format (also required by the acceptance criteria, e.g. `close == "3910.0000"`).
- Running `uv run pytest -q --run-integration` against the shared `idx_test` database surfaced three pre-existing, unrelated failures (`test_window_52w_is_not_252`, `test_twenty_row_window_spans_more_than_twenty_weekdays`, `test_lebaran_closure_has_no_trading_days`) caused by `idx_test`'s `index_daily` table being empty (`SELECT count(*) FROM index_daily` returns 0). Reproduced in isolation with `engine/tests/test_ca_replay.py` not even collected, confirming this plan's changes are unrelated -- `adjust.py` and `test_ca_replay.py` never read `index_daily`/`trading_days`. Logged to `deferred-items.md` (Scope Boundary), not fixed. The already-known `test_postgres_and_raw_data_settings_default_safely` `.env`-presence artifact (documented since `04-03-SUMMARY.md`) also reappeared under `--run-integration`, as expected.
- The full offline suite (`uv run pytest -q`, `.env` absent) is 100% green except for the same pre-existing `test_formula_change_without_version_bump_is_caught` snapshot artifact already documented in `04-06-SUMMARY.md` (by design, has no committed second `.ambr` entry).

## User Setup Required

None -- no external service configuration required. The operator's own `.env` (copied into this worktree from the parent repo, same precedent as plans 04-04/04-06, gitignored, not part of any commit) and the shared `idx-postgres` container's `idx`/`idx_test` databases were sufficient.

## Next Phase Readiness

- IND-05, the phase's own completion gate, is closed: it runs the real pipeline, proves it has teeth via a negative control, states its own limits honestly, and now runs in CI on every push.
- All four Phase 4 shortfalls this plan is aware of are registered in `RUNBOOK.md` with named upgrade paths; the 2-of-3 rights-issue count is deliberately left for `/gsd-verify-work` to formally accept as a `04-VERIFICATION.md` override (D-02), following the `01-VERIFICATION.md` GOV-04 precedent -- not resolved here.
- No blockers. This is the final plan of Phase 04 per `04-PATTERNS.md`'s wave structure (wave 6, depends_on 04-04 and 04-06, both complete).

---
*Phase: 04-adjusted-series-indicators-grading-primitives*
*Completed: 2026-08-17*

## Self-Check: PASSED

All 7 created/modified files verified present on disk
(`engine/tests/fixtures/ca_replay/bbri_2021_09_08.json`,
`engine/tests/fixtures/ca_replay/pani_2022_08_09.json`,
`engine/tests/test_ca_replay.py`, `.github/workflows/ci.yml`, `RUNBOOK.md`,
this SUMMARY.md, `deferred-items.md`). All 3 task commits (`60193e5`,
`6a6c4f8`, `55d90df`) confirmed present in `git log`.
