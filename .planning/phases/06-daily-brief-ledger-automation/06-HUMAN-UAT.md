---
status: diagnosed
phase: 06-daily-brief-ledger-automation
source: [06-VERIFICATION.md]
started: 2026-08-22T09:00:00Z
updated: 2026-08-22T09:35:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Live end-to-end daily-engine run against the real repo
expected: Running `scripts/daily_engine.py --date <a real trading date>` (non-dry-run) against the real repository writes and commits a single markdown file to `reports/daily/{date}.md`, readable in about thirty seconds, with all seven standing sections rendering real data, and the commit lands in git history.
result: issue
reported: "File written, committed, all 7 sections present with real data -- core mechanics work. But: (1) confused by 'ACTION REQUIRED -- 7 decision(s)' headline when only 1 item appears under 'Decisions needed'; (2) 'CBDK -- T_MACRO (Macro)' trigger label unclear without evidence context; (3) most of the Data gaps section is dominated by AdjustmentError cascades from a NULL adj_factor."
severity: minor
note: |
  First attempt (`python3 scripts/daily_engine.py --date 2026-08-20`) failed with
  `ModuleNotFoundError: No module named 'psycopg'` -- resolved by re-running under
  `uv run` (system python3 vs. project-managed venv, not a code defect).
  Second attempt at 2026-08-20 failed with `CalendarRangeError: 2026-08-20 is outside
  the loaded range 2024-08-01..2024-08-30` -- see calendar-backfill gap below; not a
  defect in this run, `trading_days` just isn't backfilled past Aug 2024 locally.
  Re-ran against `--date 2024-08-20` (inside the loaded range): exit output
  `2024-08-20 quiet=False decisions=7 graded=0 skipped_grades=0 committed=True errors=0`.
  Verified independently: `reports/daily/2024-08-20.md` written (15090 bytes), committed
  as `ddebbc3 brief(BRIEF-01): 2024-08-20 ACTION REQUIRED (7)`, all seven sections present.
  Investigated user's 4 questions:
    (1) headline count = len(decisions_needed) + len(breaches) (engine/brief/render.py:76,
        contracts.py breaches property) -- 1 decision + 6 risk WARN/BLOCK rows = 7. The 6
        breaches ARE rendered, but under "## Risk", not "## Decisions needed" -- correct by
        design (BRIEF-04/D-06) but the headline label doesn't say where to look for them.
    (2) CBDK T_MACRO fired because usdidr moved 2.33% (fx_move_pct) past the 2.0% threshold
        over 5 trading days -- rendered correctly, just terse/no glossary.
    (3) Confirmed via direct query: adj_factor is NULL for 100% of ohlcv rows for BBCA
        (527/527), BBRI (527/527), and CBDK (375/375) in this local dev DB -- not specific
        to 2024-06-03 (that's each ticker's earliest loaded bar, where the AdjustmentError
        walk starts). The adjustment backfill script (engine/compute/adjust.py, DATA-06/07)
        has never been run against this DB. This cascades into most of the "Data gaps"
        section. Root cause is environment setup, not a Phase 06 render/engine defect.
    (4) STALE_DATA warnings on ohlcv/financials/flow are a same-day-freshness check
        (not re-fetched "today" for this historical --date) -- expected for a backdated
        run against a dev DB, not a live daily pipeline.

### 2. LEDGER-04 grading against a realistic ledger
expected: With a live Postgres seeded with multi-year OHLCV history (not the ~200-day test fixture window), running the daily engine over a date where a real prediction in `ledger/predictions.jsonl` matures grades that prediction (`outcome.graded == 1`, `graded_at`/`outcome_px`/`raw_return`/`bench_return`/`alpha`/`hit` populated) and `reports/scorecard.md`'s "Graded (matured)" count increments.
result: skipped
reason: "No maturing prediction to test against right now. ledger/predictions.jsonl has 3 predictions, all with null grading outcomes; earliest maturity is BBCA on 2026-12-19 -- months out from any currently loaded/testable date."

## Summary

total: 2
passed: 0
issues: 1
pending: 0
skipped: 1
blocked: 0

## Gaps

- truth: "The local dev environment can run the daily engine against recent/current trading dates"
  status: failed
  reason: "trading_days (the trading-day oracle table) is loaded only 2024-08-01..2024-08-30 (22 rows), while ohlcv itself has data through 2026-08-18 (1429 rows). Any --date after 2024-08-30 raises CalendarRangeError even though price data exists for it."
  severity: minor
  test: N/A
  root_cause: "trading_days backfill (DATA-08 / calendar oracle) was never extended past the initial Aug 2024 load; likely an ETL/ingestion gap from Phase 3, not a Phase 06 engine defect."
  artifacts:
    - path: "engine/etl/calendar.py"
      issue: "loaded_range()/is_trading_day() correctly enforce the loaded window and raise CalendarRangeError -- behaving as designed. The gap is upstream: nothing has backfilled trading_days rows past 2024-08-30."
  missing:
    - "Backfill trading_days (IHSG rows) from the IDX GetStockSummary feed for 2024-09-01 through the current date, so the daily engine can run against real recent dates in this dev environment."
  debug_session: ""

- truth: "adj_factor is populated for tracked tickers so the daily brief renders real adjusted data instead of cascading Data-gaps errors"
  status: failed
  reason: "adj_factor is NULL for 100% of ohlcv rows for BBCA (527/527), BBRI (527/527), and CBDK (375/375) in the local dev DB. Every derived field for BBCA/BBRI (indicators, positions, ticker_flags, macro, financials, corporate_actions) degrades to an AdjustmentError line in Data gaps as a result."
  severity: minor
  test: 1
  root_cause: "engine/compute/adjust.py (DATA-06/07, the corporate-action adjustment backfill script) has never been run against this local dev database."
  artifacts:
    - path: "engine/compute/adjust.py"
      issue: "Standalone backfill script exists and is correctly documented (module docstring) but was never executed here -- adj_factor stays NULL by design until this runs (engine/etl/ohlcv_flow.py:11)."
  missing:
    - "Run engine/compute/adjust.py against the local dev DB for BBCA/BBRI/CBDK to populate adj_factor, then re-verify the daily brief's Data gaps section shrinks to genuinely missing data only."
  debug_session: ""

- truth: "The 'ACTION REQUIRED -- N decision(s)' headline is self-explanatory about where all N items are rendered"
  status: failed
  reason: "Headline count = len(decisions_needed) + len(breaches) (engine/brief/render.py:76). On 2024-08-20 this produced '7 decision(s)' but only 1 item appears under '## Decisions needed' -- the other 6 are risk WARN/BLOCK rows rendered under '## Risk' instead. Correct by design (BRIEF-04/D-06: section placement is the classification) but the label doesn't tell the reader where to find the other 6, causing exactly the confusion reported."
  severity: minor
  test: 1
  root_cause: "engine/brief/render.py:76 (_headline) sums decisions_needed + breaches into a single count without distinguishing which section each lives in; engine/brief/contracts.py's breaches property (WARN/BLOCK risk rows) is the source of the 6 unlisted items."
  artifacts:
    - path: "engine/brief/render.py"
      issue: "_headline() (line 76) and ACTION_HEADLINE (line 33) don't hint that some counted items are in the Risk table, not Decisions needed."
  missing:
    - "Either split the headline into two counts (e.g. '1 decision, 6 risk breaches') or add a one-line pointer under the headline to the Risk section when breaches > 0."
  debug_session: ""

## Gaps

- truth: "Running scripts/daily_engine.py --date <date> against the real repository writes and commits reports/daily/{date}.md"
  status: failed
  reason: "User reported: ModuleNotFoundError: No module named 'psycopg' -- Traceback at scripts/daily_engine.py line 38, running `python3 scripts/daily_engine.py --date 2026-08-20`"
  severity: blocker
  test: 1
  root_cause: ""
  artifacts: []
  missing: []
  debug_session: ""
