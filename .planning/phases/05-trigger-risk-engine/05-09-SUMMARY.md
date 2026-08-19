---
phase: 05-trigger-risk-engine
plan: 09
subsystem: testing
tags: [trigger-engine, replay-harness, calibration, postgres, pytest, phase-gate]

# Dependency graph
requires:
  - phase: 05-trigger-risk-engine
    provides: "plan 06 evaluate_date/write_date orchestrator, TriggerRunOutcome"
  - phase: 05-trigger-risk-engine
    provides: "plan 04/05 the seventeen trigger rule functions and thresholds.py constants"
  - phase: 05-trigger-risk-engine
    provides: "plan 03 floors_series (per-ticker expanding-window liquidity floors)"
provides:
  - "scripts/capture_replay_fixtures.py -- committed 252-trading-day fixture set under engine/tests/fixtures/trigger_replay/"
  - "engine/triggers/replay.py::replay_range/ReplayReport/format_report -- the reusable replay harness plan 05-10's tuning loop builds on"
  - "engine/tests/test_trigger_replay.py -- the TRIG-06 phase gate, currently xfail(strict=True) pending 05-10's tuning"
affects: [05-10 (threshold tuning loop -- starts from this plan's first-pass number), 09 (LLM tier dispatch depends on TRIG-06 clearing 80%)]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Columnar JSON fixture shape ({table, columns, rows}) for committed Postgres fixtures, replacing test_ca_replay.py's row-oriented dict shape for this plan's larger, multi-table fixture set"
    - "Capture-script column lists sourced from information_schema.columns (or the schema module's own typed tuple, e.g. INDICATOR_COLUMNS) rather than a hand-typed literal"
    - "Scope-bounded fixture capture: only the columns/rows the trigger engine actually reads are captured (ticker_flags trading-days-only; financials without its payload/unmapped_tags/xbrl_format JSONB), documented as an explicit scope boundary rather than left implicit"

key-files:
  created:
    - scripts/capture_replay_fixtures.py
    - engine/triggers/replay.py
    - engine/tests/test_trigger_replay.py
    - engine/tests/fixtures/trigger_replay/window.json
    - engine/tests/fixtures/trigger_replay/index_daily.json
    - engine/tests/fixtures/trigger_replay/ohlcv_BBCA.json
    - engine/tests/fixtures/trigger_replay/ohlcv_BBRI.json
    - engine/tests/fixtures/trigger_replay/ohlcv_CBDK.json
    - engine/tests/fixtures/trigger_replay/indicators_BBCA.json
    - engine/tests/fixtures/trigger_replay/indicators_BBRI.json
    - engine/tests/fixtures/trigger_replay/indicators_CBDK.json
    - engine/tests/fixtures/trigger_replay/ticker_flags_BBCA.json
    - engine/tests/fixtures/trigger_replay/ticker_flags_BBRI.json
    - engine/tests/fixtures/trigger_replay/ticker_flags_CBDK.json
    - engine/tests/fixtures/trigger_replay/announcements.json
    - engine/tests/fixtures/trigger_replay/corporate_actions.json
    - engine/tests/fixtures/trigger_replay/financials.json
    - engine/tests/fixtures/trigger_replay/macro.json
    - .planning/phases/05-trigger-risk-engine/05-09-backfill-log.jsonl
  modified: []

key-decisions:
  - "ticker_flags is captured for the window's exact trading days only, not a calendar BETWEEN range -- engine/etl/ticker_flags.py writes one row per weekday (holidays included), and the trigger engine only ever looks up exact trading-day ts values, so a BETWEEN capture pulled in ~130 unused rows per ticker and broke --verify's trading-day invariant"
  - "financials is captured without its payload/unmapped_tags/xbrl_format columns, replaced by a constant payload={} placeholder on reseed -- the trigger engine's _load_filings/_count_undated_filings never read them, and payload's full extracted-statement JSONB was the reason the first capture attempt exceeded GOV-02's 1 MiB cap (1.6 MB observed)"
  - "the negative control (test_negative_control_a_loosened_threshold_fails_the_gate) patches engine.triggers.rules.MOVE_SIGMA_MULTIPLE and engine.triggers.floors.FLOOR_PERCENTILE, not engine.triggers.thresholds's own attributes -- both consuming modules import the names directly at load time, binding local copies that a patch on thresholds.py itself would not reach"
  - "the gate test is marked xfail(strict=True) rather than left red or its threshold loosened, per D-04: this plan measures the quiet-day rate, it does not tune it -- that is plan 05-10's job"

requirements-completed: [TRIG-06]

# Metrics
duration: ~5h (majority spent backfilling and re-backfilling a fresh development database after repeated Docker/session interruptions in this execution sandbox; the three tasks' own code took under an hour)
completed: 2026-08-19
---

# Phase 05 Plan 09: TRIG-06 Replay Harness Summary

**Committed 252-trading-day fixture set (BBCA/BBRI/CBDK, 2025-07-15..2026-07-31) plus a reusable `replay_range`/`format_report` harness and the TRIG-06 phase-gate test; first-pass quiet-day rate measured at 22.62% (57/252), well below the 80% floor, gate marked `xfail(strict=True)` pending plan 05-10's threshold tuning.**

## Performance

- **Duration:** ~5 hours wall-clock, dominated by repeatedly backfilling a fresh Postgres dev database in this execution sandbox after the backfill process was killed three times by session/Docker-daemon restarts outside this plan's control. The three tasks' own code (capture script, replay harness, gate test) took under an hour to write and verify once real data was available.
- **Tasks:** 3
- **Files created:** 19 (1 script, 1 harness module, 1 test file, 14 fixture JSON files, 1 backfill narrative log, 1 SUMMARY)

## Accomplishments
- `scripts/capture_replay_fixtures.py` resolves a 252-trading-day window (end = latest `indicators.ts` common to all three HOLDING tickers, start = the 252nd trading day before that via the `trading_days` oracle), asserts `start >= RETENTION_FLOOR`, and captures ohlcv/indicators/ticker_flags/announcements/corporate_actions/financials/macro/index_daily as columnar JSON, every file under GOV-02's 1 MiB cap, with a `--verify` mode that cross-checks row counts and ts membership against the live database
- `engine/triggers/replay.py::replay_range` walks a trading-day range calling the REAL `write_date`/`evaluate_date` once per date with no-lookahead precomputed per-ticker floors (`floors_series`, computed once rather than once per date), and `ReplayReport`/`format_report` decompose the result into fired/muted/unevaluable/not_applicable per rule, per-ticker fires, always-escalating fires, and the busiest dates
- `engine/tests/test_trigger_replay.py` seeds the committed fixtures through `db.upsert_many` only and exercises eight integration tests: the gate itself, the `trigger_runs` denominator proof (D-07), always-escalating-never-muted at the database, `T_COMMODITY` UNEVALUABLE on every (ticker, date) pair (D-12), muting the busiest non-escalating rule strictly increases the quiet rate, a loosened `T_MOVE` threshold drops the rate at/below the floor (the negative control), determinism across two consecutive replays, and `format_report` never phrasing its output as a historical claim
- A fresh Postgres dev database in this execution sandbox was populated end-to-end (ETL backfill, adjustment factors, indicators) to make real fixture capture possible, since the sandbox started with no prior Phase 3/4 data

## Task Commits

1. **Task 1: Capture a year of replay fixtures from the live database** - `3ecbcae` (feat)
2. **Task 2: The replay harness -- replay_range and its report** - `8312ca0` (feat)
3. **Task 3: The TRIG-06 gate test and its negative control** - `05d21a7` (test)

**Plan metadata:** (this commit -- SUMMARY.md, committed in worktree mode; orchestrator finalizes STATE.md/ROADMAP.md)

## Files Created/Modified
- `scripts/capture_replay_fixtures.py` - one-shot capture of a year of ohlcv/indicators/flags/announcements/CA/financials/macro/index_daily from the live database into columnar JSON fixtures, plus `--verify`
- `engine/triggers/replay.py` - `ReplayReport`, `replay_range`, `format_report` -- the reusable replay harness for both this gate and plan 05-10's tuning loop
- `engine/tests/test_trigger_replay.py` - the TRIG-06 gate test suite (8 tests, `@pytest.mark.integration`)
- `engine/tests/fixtures/trigger_replay/*.json` (14 files) - the committed 252-trading-day fixture set for BBCA/BBRI/CBDK
- `.planning/phases/05-trigger-risk-engine/05-09-backfill-log.jsonl` - the narrative log of the sandbox-local ETL backfill run that populated the dev database this plan's fixtures were captured from (matches the Phase 3 precedent of committing this JSONL log)

## Decisions Made
- **ticker_flags captured trading-days-only, not calendar-range** -- see key-decisions above. Verified: `ticker_flags_{TICKER}.json` files each carry exactly 252 rows, matching `ohlcv`/`indicators`, and `--verify` passes.
- **financials captured without its heavy JSONB columns, with a placeholder `payload={}` on reseed** -- see key-decisions above. Verified: `financials.json` dropped from 1,599,084 bytes (over the 1,000,000-byte cap) to 7,783 bytes; the gate test's `_seed` helper successfully reseeds it (financials rows are only ever read for `period`/`statement`/`filed_at` by the trigger engine, never `payload`).
- **Negative control patches the consuming modules, not `engine.triggers.thresholds` itself** -- see key-decisions above. Verified: `test_negative_control_a_loosened_threshold_fails_the_gate` passes with this patch target; a first draft that patched `engine.triggers.thresholds` directly would have been a no-op (the already-bound local names in `rules.py`/`floors.py` would be unaffected), which the plan's own action text explicitly warned about.
- **Gate marked `xfail(strict=True)`, not tuned** -- D-04 assigns threshold tuning to plan 05-10 exclusively; mixing measurement with tuning in this plan would make the first-pass number unrecoverable. `strict=True` means 05-10's tuning work will make this xfail itself fail CI, forcing the marker's removal rather than letting it linger silently.

## First-Pass Quiet-Day Rate (TRIG-06 gate measurement)

**quiet_rate = 22.62% (57 quiet / 252 evaluated dates)** against `QUIET_RATE_FLOOR = 0.80`.

Window: 2025-07-15 .. 2026-07-31 (252 trading days), tickers BBCA/BBRI/CBDK, `ruleset_ver=1.0.0`.

Per-rule breakdown (fired / muted / unevaluable / not_applicable), from the actual first run:

| Rule | Fired | Muted | Unevaluable | Not Applicable | Notes |
|---|---|---|---|---|---|
| T_MOVE | 73 | 0 | 180 | 0 | second-largest contributor |
| T_GAP | 22 | 0 | 3 | 0 | |
| T_VOLUME | 19 | 0 | 180 | 0 | |
| T_VALUE_DRY | 0 | 0 | 0 | 0 | always-escalating, never fired in this window |
| T_ZONE_IN | 0 | 0 | 0 | 756 | `buy_zone: null` on all three positions |
| T_STOP | 0 | 0 | 0 | 756 | always-escalating, `stop: null` -- escalation path never exercised by this replay |
| T_TARGET | 0 | 0 | 0 | 756 | `targets: []` on all three positions |
| T_MA_CROSS | 3 | 0 | 90 | 0 | |
| T_RSI | 65 | 0 | 0 | 0 | third-largest contributor |
| T_ANNOUNCE | 16 | 0 | 0 | 0 | |
| T_FILING | 0 | 0 | 0 | 0 | quiet throughout -- no undated filings, no new filings landed on a window day |
| T_CA | 36 | 0 | 3 | 0 | fourth-largest contributor |
| T_FLAG | 0 | 0 | 3 | 0 | always-escalating, never fired |
| T_MACRO | 327 | 0 | 0 | 0 | **dominant contributor** -- portfolio-wide, fires for all 3 tickers on the same BI-rate/FX day |
| T_COMMODITY | 0 | 0 | 756 | 0 | D-12 stub, always UNEVALUABLE (252 x 3 tickers) |
| T_STALE | 0 | 0 | 0 | 0 | D-03 backward-projection artefact -- structurally always QUIET |
| T_AUTO_REJECT | 0 | 0 | 0 | 0 | always-escalating, never fired |

Fired by ticker (unmuted): BBCA 182, BBRI 172, CBDK 207.

**Reading this for plan 05-10:** `T_MACRO` alone accounts for more fires than every other rule combined, and it is portfolio-wide by design (one BI-rate change or 5-day FX move over 2% fires it identically for all three holdings on the same date), so it is the single highest-leverage rule to examine first. `T_MOVE`/`T_RSI`/`T_CA` are the next-largest contributors. No always-escalating rule fired at all in this window, meaning the escalation hard rule (T_VALUE_DRY/T_STOP/T_FLAG/T_AUTO_REJECT bypass suppression) was never actually exercised by this replay -- worth flagging as a real coverage gap, not just a rate problem.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Fresh execution sandbox had no prior Phase 3/4 data to capture fixtures from**
- **Found during:** Task 1, before writing the capture script
- **Issue:** The plan's Task 1 assumes "the live development database" is already populated (Phase 3 ETL + Phase 4 indicators). This execution sandbox's Postgres volume was empty -- no ohlcv, indicators, ticker_flags, announcements, corporate_actions, financials, or macro rows existed for any ticker.
- **Fix:** Applied `infra/schema.sql`, then ran `scripts/backfill_phase3.py --tickers BBCA,BBRI,CBDK --start 2024-06-01 --end 2026-08-18` (all 9 ETL stages: ihsg, ohlcv_flow, announcements, ticker_flags, ownership, macro, financials, corporate_actions, reconcile), followed by `engine.compute.adjust` and `engine.compute.indicators` to populate adjustment factors and indicators. This required live IDX API access, which -- contrary to a prior spike's note in `scripts/spike_idx_access.py`'s own docstring that this class of sandbox gets a hard 403 -- worked cleanly from this sandbox (verified empirically with a single test request before committing to the full backfill).
- **Files modified:** None (database state only; no plan-owned files touched by the backfill itself)
- **Verification:** `scripts/backfill_phase3.py`'s own coverage report confirmed `missing_trading_days=0` for all three tickers across the full window; `engine.compute.indicators`' own row counts matched the calendar-oracle-clamped range.
- **Committed in:** N/A (database population, not a file change; the resulting narrative log `.planning/phases/05-trigger-risk-engine/05-09-backfill-log.jsonl` is committed in `3ecbcae`)

**2. [Rule 1 - Bug] ticker_flags fixture capture pulled in non-trading-day rows, breaking --verify**
- **Found during:** Task 1, first capture run
- **Issue:** `engine/etl/ticker_flags.py` writes one row per WEEKDAY (809 rows for a ~2.2-year range), not one row per trading day. A `ts BETWEEN start AND end` capture therefore pulled in 382 rows per ticker against a 252-trading-day window -- 130 rows per ticker the trigger engine can never look up (it only ever queries exact trading-day ts values) -- and those extra rows would have failed `--verify`'s "every captured ts is a trading day" assertion.
- **Fix:** Changed the `ticker_flags` capture query to `ts = ANY(trading_days::date[])` instead of `BETWEEN`, and updated `--verify`'s live-count comparison for `ticker_flags` to use the same exact-date-set predicate rather than `BETWEEN`.
- **Files modified:** `scripts/capture_replay_fixtures.py`
- **Verification:** `ticker_flags_{TICKER}.json` now carries exactly 252 rows per ticker; `--verify` passes with no "ts value(s) not in window" errors.
- **Committed in:** `3ecbcae` (Task 1 commit)

**3. [Rule 1 - Bug] financials.json exceeded GOV-02's 1 MiB cap**
- **Found during:** Task 1, first capture run
- **Issue:** `financials.json` (all history, 55 rows across 3 tickers) came out at 1,599,084 bytes -- over the script's own 1,000,000-byte cap -- because the `payload` JSONB column carries a full extracted financial statement per row/period, and the trigger engine never reads it.
- **Fix:** Excluded `payload`/`unmapped_tags`/`xbrl_format` from the captured column set; the fixture instead carries a constant `payload: {}` placeholder appended at write time (never queried from the database) so the reseed step still satisfies `payload`'s NOT NULL constraint, while `unmapped_tags`/`xbrl_format` are omitted entirely and pick up their own Postgres defaults on reseed.
- **Files modified:** `scripts/capture_replay_fixtures.py`
- **Verification:** `financials.json` dropped to 7,783 bytes; the gate test's `_seed` helper reseeds it successfully (all 8 tests pass/xfail as expected, none error on the financials reseed).
- **Committed in:** `3ecbcae` (Task 1 commit)

**4. [Rule 1 - Bug] Two literal occurrences of the forbidden "would have fired/flagged/surfaced" phrasing in replay.py**
- **Found during:** Task 2 self-verification (the plan's own acceptance grep `grep -cEi "would have (fired|flagged|surfaced)"` must return 0)
- **Issue:** The module docstring and `format_report`'s own first-line string both originally read "...would have fired, flagged, or surfaced historically" while explaining what the module must NOT claim -- ironically matching the exact forbidden pattern the sentence was warning against, and (for the `format_report` string specifically) this would also have failed `test_report_never_claims_a_historical_simulation`'s runtime check on the rendered output.
- **Fix:** Reworded both passages to convey the same meaning ("no output may phrase the result as a claim about the system's actual past behavior") without containing the literal forbidden substrings.
- **Files modified:** `engine/triggers/replay.py`
- **Verification:** `grep -cEi "would have (fired|flagged|surfaced)" engine/triggers/replay.py` returns 0; `test_report_never_claims_a_historical_simulation` passes.
- **Committed in:** `8312ca0` (Task 2 commit)

---

**Total deviations:** 4 auto-fixed (1 blocking, 3 bugs)
**Impact on plan:** The database-population deviation was necessary infrastructure work to make any of this plan's real tasks possible in this sandbox; it touched no plan-owned files. The other three are correctness fixes within the plan's own stated scope (fixture capture correctness, forbidden-phrasing enforcement) -- no scope creep, no functionality added beyond what the plan specified.

## Issues Encountered

- **The backfill process was killed three separate times** during this session by session-limit resets and a Docker-daemon restart outside this plan's control (not caused by anything in this plan's own code). Each time, `scripts/backfill_phase3.py`'s own `etl_run_log`-gated resumability (DATA-17) meant restarting the identical command picked up exactly where it left off with zero duplicate network requests -- the mechanism worked as designed. The full backfill (9 stages, ~2.2 years x 3 tickers) ultimately completed cleanly on the final attempt.
- **`engine/tests/test_settings.py::test_postgres_and_raw_data_settings_default_safely` fails in this working tree**, but only because a real `.env` file was copied into this worktree (from the main repo checkout, gitignored, never committed) to make live-database access possible for Task 1. That test asserts `Settings(egress_label="t").postgres_dsn is None`, which only holds when no `.env` is present -- an assumption this plan's own infrastructure necessity broke locally. This is not a regression in any file this plan touches; `.env` is gitignored and will not persist past this worktree, so the test will pass again once this worktree is discarded. Flagged here rather than silently ignored.

## Known Stubs

None. `financials.json`'s `payload: {}` placeholder is a deliberate, documented scope boundary (the trigger engine never reads `payload`), not a stub standing in for missing functionality -- see the module docstring and Decision 2 above.

## Threat Flags

None. The capture script's only new surface (reading from the live database into committed JSON) is already covered by this plan's own threat register (T-05-45 through T-05-50): the labelling requirement, the negative control, the D-12 UNEVALUABLE guarantee, the no-lookahead expanding-window floors, and the GOV-02 size/extension gates are all exercised by the acceptance criteria and the test suite above.

## User Setup Required

None - no external service configuration required. (The live-database backfill this plan's fixtures depend on was a one-time, sandbox-local necessity, not a new standing requirement -- the committed fixtures are what future runs of this test suite actually depend on, not a live database.)

## Next Phase Readiness

- `engine/triggers/replay.py::replay_range`/`ReplayReport`/`format_report` are ready for plan 05-10's hand-tuning loop (D-04) to call directly, with no rework needed.
- Plan 05-10 should start from this plan's first-pass table above: examine `T_MACRO` first (327 fires, portfolio-wide, by far the largest contributor), then `T_MOVE`/`T_RSI`/`T_CA`, and separately consider whether the always-escalating rules' complete silence in this window (0 fires each) is itself worth a targeted synthetic check, since the escalation hard rule has no coverage in this replay as currently constituted.
- `test_trigger_replay_quiet_day_rate` is `xfail(strict=True)` -- plan 05-10 must remove that marker once its tuning clears the gate, or CI will fail on the xfail itself no longer failing.
- The committed fixture set (`engine/tests/fixtures/trigger_replay/`) is now the durable input for both this gate and 05-10's tuning iterations; no live database is required to re-run either.

---
*Phase: 05-trigger-risk-engine*
*Completed: 2026-08-19*

## Self-Check: PASSED

All 19 created files verified present via `git ls-files`: `scripts/capture_replay_fixtures.py`,
`engine/triggers/replay.py`, `engine/tests/test_trigger_replay.py`, all 14 files under
`engine/tests/fixtures/trigger_replay/`, and `.planning/phases/05-trigger-risk-engine/05-09-backfill-log.jsonl`.
All three task commits verified present in `git log`: `3ecbcae`, `8312ca0`, `05d21a7`.
