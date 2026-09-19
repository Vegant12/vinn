---
status: awaiting_human_verify
trigger: |
  While checking the ledger on 2026-09-19, found that engine/etl/ihsg.py::top_up keys its
  run on 'chart:{as_of}' with skip_if_done=True, so once ANY invocation on a given date logs
  status=OK (even one made before the market closed / before IDX published that day's
  bar), every later same-day invocation is a no-op SKIPPED and never refetches. On
  2026-09-17 a manual 09:09 WIB launchctl kickstart logged chart:2026-09-17 OK (21 rows, no
  09-17 bar yet); the 20:00/22:00 WIB fires then skipped the fetch, so the calendar range
  stayed at 2026-09-16 and 09-17 was never ingested. Suspected to also defeat the
  same-evening 22:00 fallback fire (quick task 260909-ubs) whenever the 20:00 fire logs an
  OK top-up before the IHSG chart publishes.
created: 2026-09-19T14:30:00+07:00
updated: 2026-09-19T15:10:00+07:00
---

# Debug Session: ihsg-topup-skips-refetch

## Symptoms

- **Expected**: The daily pipeline's IHSG top-up (`scripts/daily_engine.py::_data_step_ihsg`
  -> `engine/etl/ihsg.py::top_up`) should keep refreshing index_daily until the target
  date's bar is actually present, so a later fire on the same date (22:00 WIB fallback)
  can pick up a chart that was not yet published at 20:00 WIB.
- **Actual**: `top_up` uses `run_key = f"chart:{as_of.isoformat()}"` and
  `run_log.run(..., skip_if_done=not force)`. Any earlier `OK` for that run_key (even one
  that wrote rows but no bar for `as_of`) makes later same-day calls return SKIPPED without
  fetching. `daily_engine.run_date` treats SKIPPED as `oracle_refreshed=True` (see the
  comment near "'SKIPPED' means engine/etl/run_log.already_done() already saw an OK run"),
  so the day is logged SKIPPED ("market did not trade, or chart had not published") even
  though the oracle was never refreshed after the first fetch.
- **Evidence so far** (Neon etl_run_log): `ihsg | chart:2026-09-17 | OK | 2026-09-17
  02:09 GMT (09:09 WIB, manual kickstart) | rows_written=21`. Both unattended fires that
  evening logged "skipped: ... no index_daily row after the ihsg top-up"; loaded max
  stayed 2026-09-16. Separately `chart:2026-09-18 | STALE | reason=http_error` at 22:00 WIB
  (transient fetch failure; STALE does not block retry).
- **Timeline**: Design dates from Phase 11 (top-up before trading-day gate) and quick task
  260909-ubs (22:00 fallback + `skip_if_complete`). On 2026-09-09 the 20:00 fire was
  SKIPPED and chart was available by 21:47 - unclear whether the 22:00 fallback would have
  refetched had the 20:00 fire logged an OK top-up.
- **Reproduction**: In a scratch/test DB, call `ihsg.top_up(conn, fetcher, as_of=D)` with a
  fake fetcher returning a chart without D's bar (status OK), then call it again with a
  fetcher whose chart now includes D. Expect second call to fetch and upsert D; suspected
  actual: SKIPPED, D never ingested.

## Current Focus

hypothesis: top_up gates on run_log.already_done (status=OK for chart:{as_of}). OK only proves the
  fetch/parse succeeded, not that IDX had published as_of's bar, so an early OK (fetch returned a
  chart ending at as_of-1) permanently short-circuits every later same-day fire.
test: DONE - regression test red on unfixed code, green after the fix (see Resolution.verification).
expecting: user confirms the next unattended 20:00/22:00 fire re-fetches when an earlier same-day
  top_up logged OK without the day's bar.
next_action: commit locally (no push), then await user "confirmed fixed"; on confirmation move this
  file to .planning/debug/resolved/ and append the knowledge-base entry.
reasoning_checkpoint:
  hypothesis: "top_up's skip_if_done=not force treats 'an OK run exists for chart:{as_of}' as 'job
    done', but the job's actual goal is 'index_daily has as_of's bar'. An OK top-up made before IDX
    publishes the bar (manual 09:09 WIB kickstart on 09-17) therefore blocks the 20:00/22:00 fires
    from ever fetching again."
  confirming_evidence:
    - "Neon etl_run_log: ihsg|chart:2026-09-17|OK|started 2026-09-17 02:09 GMT (09:09 WIB)|rows=21;
      no later start_run for that key (a refetch would have rewritten started_at) even though the
      20:00 and 22:00 fires ran."
    - "index_daily max(ts)=2026-09-16, and the 22:00 WIB ledger row for 09-17 says 'outside the
      loaded range 2021-12-01..2026-09-16' + SKIPPED (oracle_refreshed=True via top_up SKIPPED)."
    - "Code: engine/etl/ihsg.py:316 skip_if_done=not force -> run_log.already_done() is OK-only and
      knows nothing about index_daily; scripts/daily_engine.py:794 counts SKIPPED as refreshed."
    - "Same pattern 2026-09-15: chart:2026-09-15 OK at 12:14 WIB (19 rows, ledger at that moment
      says range ends 09-14); 09-15's bar only landed via the 09-17 manual run (as_of=09-17 on that
      index_daily row)."
  falsification_test: "If a second same-date top_up after an OK-without-bar DID fetch on current
    code, the hypothesis is wrong. The regression test asserts exactly that and must be red first."
  fix_rationale: "Make the skip condition match the job's goal: skip only when the OK run exists AND
    index_daily already holds as_of. Keeps DATA-17 idempotency once the bar is in (zero fetches),
    keeps status OK/STALE semantics so daily_engine's oracle_refreshed / holiday SKIPPED path is
    unchanged, and touches no shared run_log code."
  blind_spots: "A provisional intraday bar for as_of (if IDX ever serves one mid-session) would
    satisfy the bar check and freeze a non-final close; evidence says no bar at 09:09 or 12:14 and
    scheduled fires are post-close, so accepted. Weekend/holiday as_of never has a bar, so every
    fire refetches (1 request/fire) - cheap and idempotent."
  candidate_causes:
    - "code: skip criterion ignores whether as_of's bar exists (confirmed, fixed here)"
    - "data/environment: IDX GetIndexChart publishes after the 20:00 WIB fire and is unavailable
      pre-market (necessary trigger, not controllable - the 22:00 fallback exists to absorb it)"
    - "config: 20:00 primary + 22:00 fallback launchd schedule plus an operator manual kickstart
      created the early-OK precondition (behaviour is intended; not a defect)"
  and_gate: "yes - failure needs BOTH (a) an OK top-up before the bar is published (env/data/manual
    run) AND (b) the OK-only skip on later fires (code). Only (b) is fixable; fixing it restores the
    22:00 fallback's purpose."
tdd_checkpoint: null

## Evidence

- timestamp: 2026-09-19T14:40+07:00
  checked: engine/etl/ihsg.py::top_up, engine/etl/run_log.py::run/already_done
  found: top_up calls run_log.run(..., skip_if_done=not force). already_done() is a bare
    `SELECT 1 FROM etl_run_log WHERE source,run_key AND status='OK'`; it never looks at index_daily.
    Statuses PARTIAL/FAILED/STALE do not skip; OK always does.
  implication: any OK for chart:{as_of} (even one whose chart lacked as_of) blocks refetch forever.

- timestamp: 2026-09-19T14:42+07:00
  checked: scripts/daily_engine.py::run_date lines 786-797 and 843-863
  found: ihsg outcome status in ("OK","SKIPPED") -> oracle_refreshed=True; a CalendarRangeError with
    oracle_refreshed=True is logged as SKIPPED "market did not trade, or chart had not published".
  implication: the skipped top_up is mislabelled as a fresh oracle, so the day is silently SKIPPED
    instead of FAILED/retried - the defect is invisible in the ledger.

- timestamp: 2026-09-19T14:45+07:00
  checked: Neon (read-only) etl_run_log source='ihsg' and index_daily tail
  found: chart:2026-09-17 OK 02:09 GMT rows=21 (only start_run for that key -> no refetch after);
    chart:2026-09-15 OK 05:14 GMT rows=19; chart:2026-09-18 STALE http_error 15:00 GMT (22:00 WIB);
    index_daily max ts 2026-09-16, rows 09-14..09-16 carry as_of=2026-09-17 (written only by the
    09:09 run).
  implication: confirms 09-17 outcome and shows 09-15 had the same failure shape. 09-18 STALE is a
    separate transient (STALE never blocks retry) - not part of this defect.

- timestamp: 2026-09-19T14:48+07:00
  checked: callers of top_up / run_log.run (grep engine, scripts, tests)
  found: top_up is called only by scripts/daily_engine.py::_data_step_ihsg and the ihsg.py CLI
    --top-up. run_log.run has ~10 other callers (ohlcv_flow, ticker_flags, ownership, macro,
    financials, announcements, corporate_actions, reconcile, ihsg.run_for_month, daily_engine adjust/
    indicators). Date-keyed ETL jobs (ohlcv_flow, ticker_flags) run AFTER the trading-day gate, i.e.
    only once the bar exists, so they do not share this failure mode.
  implication: fix belongs in top_up (the only job that runs before, and produces, the gate's
    precondition); changing run_log.run would alter every other job's idempotency for no reason.

## Eliminated

- hypothesis: run_log.run / already_done is wrong in general (should treat more than OK specially)
  evidence: already_done is deliberately OK-only per DATA-17 and correct for jobs whose OK means the
    target data is present (ohlcv_flow etc. after the gate). Only top_up's "done" needs a second
    condition; changing shared run_log semantics would touch 10 callers for no gain.
  timestamp: 2026-09-19T14:48+07:00

- hypothesis: mark the top_up PARTIAL when as_of's bar is missing so already_done() returns False
  evidence: daily_engine.py:794 counts only OK/SKIPPED as oracle_refreshed, and every weekend/holiday
    as_of legitimately has no bar - PARTIAL would turn every non-trading day into a FAILED +
    notification instead of the silent SKIPPED path (D-06), and would need a daily_engine change too.
  timestamp: 2026-09-19T14:50+07:00

## Resolution

root_cause: >
  engine/etl/ihsg.py::top_up used run_log.run(skip_if_done=not force), i.e. "done" == "an OK
  etl_run_log row exists for chart:{as_of}". OK only means the fetch+parse succeeded, not that IDX
  had published as_of's bar (a 09:09 WIB manual run fetched a chart ending 09-16 and logged OK,
  rows=21). Every later same-day fire (20:00 primary, 22:00 fallback) was therefore SKIPPED with
  zero fetches, and scripts/daily_engine.py counted that SKIPPED as oracle_refreshed=True, so the
  day was silently logged SKIPPED ("market did not trade, or chart had not published") instead of
  being retried. AND-gate: needs an early OK (env: bar unpublished / operator kickstart) plus the
  OK-only skip (code); only the code half is fixable and is what defeated the 22:00 fallback.
fix: >
  top_up now skips only when `not force AND index_daily already holds as_of's bar`
  (new ihsg._has_bar; passed as run_log.run's skip_if_done). OK-without-bar reruns and refetches;
  OK-with-bar stays a zero-fetch SKIPPED (DATA-17 idempotency kept). Status semantics (OK/STALE)
  and run_log.run are untouched, so daily_engine's oracle_refreshed / holiday SKIPPED path and the
  other ~10 run_log.run callers are unaffected. Comment in daily_engine.py updated to match.
verification:
  guardrail_verdict: accepted
  target_test:
    result: pass
    detail: >
      engine/tests/test_ihsg_etl.py::test_top_up_refetches_same_day_until_the_as_of_bar_lands
      RED on unfixed code (2nd same-day call returned SKIPPED, bar never fetched), GREEN after fix.
  mutation_check:
    result: pass
    mutant_killed: true
    detail: >
      Stryker is JS-only; manual stand-in swapped ihsg._has_bar for constant True (== the old bug)
      and constant False (idempotency lost) - the regression test failed under both mutants.
  no_op_deletion:
    result: pass
    deletion_justified_by_rca: false
    detail: additive change (helper + one extra skip condition); nothing removed or weakened.
  adjacent_tests:
    result: pass
    detail: >
      test_ihsg_etl, test_etl_run_log, test_daily_engine, test_daily_engine_idempotent,
      test_daily_pipeline_steps, test_brief_load, test_catchup_phase11 all green. Full engine suite:
      3 failures + 1 snapshot failure (test_phase9_coverage x2, test_spike_idx_access resume test,
      indicators golden snapshot) are identical with the fix stashed -> pre-existing, unrelated.
  revert_and_reconfirm:
    result: pass
    detail: >
      Test was run against unmodified ihsg.py first (red, bug reproduced), then with the fix
      (green); ruff check clean, mypy clean on ihsg.py + test_ihsg_etl.py.
  live_sanity: >
    Read-only Neon check: _has_bar(2026-09-16)=True, (09-17)=False, (09-18)=False - SQL valid against
    the real schema. No live etl_run_log / index_daily rows were written or modified.
  oracle_type: derived   # contract: "OK top-up + bar absent => next same-day call refetches"
  boundary_neighbors: >
    bar absent -> refetch; bar present + OK -> SKIPPED with zero fetches (ScriptedFetcher([]) raises
    if called). Weekend/holiday as_of never has a bar -> refetches each fire (accepted, 1 request).
files_changed:
  - engine/etl/ihsg.py
  - engine/tests/test_ihsg_etl.py
  - scripts/daily_engine.py
