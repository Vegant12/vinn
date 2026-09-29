---
status: resolved
resolved_at: 2026-09-29T04:19:39Z
resolved_note: >
  Marked resolved by developer decision (not by a confirmed live production run_log OK row --
  no scheduled fire has landed since the 2e03bba classify.py fix on 2026-09-24; ledger/run_log.jsonl
  still ends at 2026-09-22). Both root causes have code fixes on HEAD with red-then-green regression
  tests and full-suite verification (see the two Resolution sections below). Residual risk carried
  forward explicitly: if Cloudflare's challenge for this egress IP/pattern persists beyond the bounded
  5-attempt/120s retry budget, the pipeline can still end a fire STALE/FAILED for environmental
  reasons unrelated to either fixed code defect -- that is a known, disclosed condition (CLAUDE.md
  3.1/6 fallback ladder), not a reopening of this session. Do not re-litigate the two root causes
  already found and fixed here without new evidence.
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
updated: 2026-09-24T00:00:00+07:00
---

## Reopened 2026-09-24

The 661ca3d fix (skip only when `_has_bar` is true) was correct and verified in isolation, but
production kept FAILING on 09-18, 09-21, 09-22 with the loaded range still stuck at 2026-09-16.
Live Neon query + a live reproduction against idx.co.id found a SECOND, independent root cause in
a shared module the first fix never touched. See Evidence below. The 661ca3d fix is NOT reverted
and remains necessary; this section documents the additional defect that was masking behind it.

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

hypothesis: engine/ingest/classify.py's classify_response/classify_text_response check
  `status_code >= 400` BEFORE checking for the Cloudflare CHALLENGE_MARKER in the body. Cloudflare
  serves its JS-challenge page with a 403 (live-reproduced 2026-09-24), so every real challenge is
  misclassified as REASON_HTTP_ERROR/retriable=False instead of REASON_CHALLENGE/retriable=True,
  and the tenacity retry wrapper gives up after one attempt instead of backing off and retrying.
  This has been silently defeating ihsg.top_up's GetIndexChart fetch every day since 2026-09-18
  (three consecutive STALE/http_error outcomes, ~1.5s each -- one attempt, not five), independent
  of and in addition to the already-fixed 661ca3d SKIPPED bug.
test: add a regression test combining status_code=403 with a CHALLENGE_MARKER body for both
  classify_response and classify_text_response; confirm RED on current code (asserts
  reason==REASON_CHALLENGE, retriable=True) before reordering the checks.
expecting: red before the reorder, green after; ihsg/other IDX-Cloudflare feeds then get the
  intended 5-attempt/120s backoff on a real challenge instead of failing in ~1 request.
next_action: DONE - fix implemented in engine/ingest/classify.py, regression tests red-then-green,
  full suite regression-checked (see Resolution "reopened 2026-09-24" block). Awaiting the next
  scheduled 20:00/22:00 WIB launchd fire (or an operator-triggered top-up) to confirm index_daily
  advances past 2026-09-16 in production; if Cloudflare's block on this egress IP outlasts the
  bounded retry window even with correct classification, escalate to the CLAUDE.md 3.1/6 fallback
  ladder rather than reopening this session again.
reasoning_checkpoint:
  hypothesis: "classify_response/classify_text_response's status-code-first branch order
    misclassifies a Cloudflare JS challenge served with a non-2xx status (403, confirmed live) as
    a permanent non-retriable http_error, because the CHALLENGE_MARKER check is unreachable code
    for that response shape -- it only runs when status_code < 400."
  confirming_evidence:
    - "Live GET to idx.co.id/primary/helper/GetIndexChart from this sandbox: status_code=403,
      content-type text/html, body starts '<title>Just a moment...</title>', cf-mitigated:
      challenge header present. classify_response on this exact response returns
      StaleData(reason='http_error', retriable=False) by inspection of the code path (status>=400
      branch returns before the CHALLENGE_MARKER check is ever reached)."
    - "Neon etl_run_log: chart:2026-09-18/21/22 are all STALE/http_error, ~1.4-1.6s each -- one
      HTTP round trip, not the 5-attempt/up-to-120s a retriable=True result would produce."
    - "test_classify.py has no test combining status>=400 with a challenge body; the two
      properties (status-code branch, marker branch) were only ever tested independently."
  falsification_test: "If the live 403+challenge response, run through classify_response as-is,
    returned REASON_CHALLENGE instead of REASON_HTTP_ERROR, the hypothesis would be wrong. Reading
    classify_response's source confirms the status>=400 check returns unconditionally before the
    marker check -- there is no code path by which this could currently return REASON_CHALLENGE."
  fix_rationale: "Move the CHALLENGE_MARKER check ahead of the status_code>=400 check (evaluate it
    unconditionally, on every response, before any status-code branching). A challenge is a
    distinct condition from a generic HTTP error regardless of what status code carries it -- this
    is exactly what CLAUDE.md 3.1 and the REASON_CHALLENGE constant's own comment already say;
    the fix aligns the code with its own stated intent rather than adding new behaviour."
  blind_spots: "Cannot force Cloudflare to reproduce the challenge in a controlled test against
    the live endpoint repeatably (it depends on Cloudflare's own rate/reputation state for this
    IP) -- verification is a fixture-based unit test plus one live spot-check, not a live
    stress test. If Cloudflare's block outlasts the 120s bounded retry on the next scheduled
    fire, this fix alone will not resolve that fire (a real fallback-ladder decision per
    CLAUDE.md 3.1/6, out of scope for this session)."
  candidate_causes:
    - "code: classify_response/classify_text_response branch order (confirmed, fixed here)"
    - "environment: Cloudflare has flagged this egress IP/pattern and may keep challenging past
      any single retry budget (not controllable from this session; disclosed as residual risk)"
  and_gate: "no -- this is a standalone code defect; the classification is wrong regardless of
    which feed or egress IP triggers it. It compounds with, but is independent of, 661ca3d's
    SKIPPED fix and the environmental Cloudflare pressure."
tdd_checkpoint: null

## Evidence (reopened 2026-09-24)

- timestamp: 2026-09-24T00:05+07:00
  checked: 661ca3d's diff (ihsg.py `_has_bar` gate, daily_engine.py oracle_refreshed comment) is
    present and unmodified on disk/HEAD; scripts/daily_engine.py::_data_step_ihsg still calls
    ihsg.top_up via FETCHER_FACTORY(settings) (no caching/mock layer); engine/etl/calendar.py's
    `loaded_range`/`is_trading_day` query the `trading_days` VIEW, which infra/schema.sql defines
    as `SELECT ts FROM index_daily WHERE index_code = 'COMPOSITE'` -- a live view, not a
    materialized/cached copy.
  implication: the fix IS the code that runs in production; there is no second cached calendar
    range and no stale-deployment explanation. Both candidate causes in the objective's item 1/2
    are ruled out.

- timestamp: 2026-09-24T00:10+07:00
  checked: live Neon `etl_run_log` (read-only, via engine.etl.db.connect() loading the real .env
    IDX_POSTGRES_DSN) for source='ihsg', run_key desc.
  found: chart:2026-09-17 OK (21 rows, unchanged). chart:2026-09-18 STALE detail={"reason":
    "http_error"} at 2026-09-18 15:00:07 GMT (22:00 WIB). chart:2026-09-21 STALE same reason at
    2026-09-21 15:00:09 GMT. chart:2026-09-22 STALE same reason at 2026-09-22 15:00:10 GMT. No
    2026-09-19/09-20 rows (weekend, plist only fires Mon-Fri). No 20:00 WIB (13:00 GMT) attempt is
    recorded for 09-18/21/22 -- only the 22:00 fallback ran or wrote a row (separate, unexplored
    observation, not chased further: PK is (source, run_key) so a same-day 20:00 attempt would
    have been overwritten by 22:00's row anyway and is not independently visible here).
    index_daily max(ts) confirmed still 2026-09-16 (as_of=2026-09-17, unchanged since the 09:09
    WIB manual run).
  implication: chart:2026-09-18/21/22 top_up genuinely attempted a fetch (this IS the 661ca3d fix
    working -- old code would have needed an early OK to reach this path and none existed) and
    got StaleData(reason='http_error', presumably retriable=False given the ~1.5s run duration in
    ledger/run_log.jsonl, far too short for the 5-attempt/120s bounded retry to have run). This is
    a genuine fetch failure, not a logic no-op -- the FAILED escalation (vs the old SKIPPED) is
    doing exactly what 661ca3d's fix_rationale intended: surfacing a real failure instead of
    silently swallowing it.

- timestamp: 2026-09-24T00:20+07:00
  checked: git log timestamps around 09-18/09-19. 8f32c29 "2026-09-18 run FAILED" is timestamped
    2026-09-18 20:00:12 +07:00 -- BEFORE 661ca3d (2026-09-19 14:17:09 +07:00). 661ca3d landed on a
    Saturday, out of band with the Mon-Fri launchd schedule; the first post-fix scheduled fire was
    Monday 09-21.
  implication: the objective's framing ("09-18, the day after the fix landed") is off by one --
    09-18's FAILED predates the fix and is not caused by it. Under UNFIXED code, chart:2026-09-18
    had no earlier same-day OK (the 09-17 manual-kickstart problem was date-specific), so old
    `skip_if_done=not force` would also have attempted the fetch and also produced STALE ->
    FAILED. 09-18's failure is unrelated to either version of the SKIPPED bug; 09-21/09-22 are the
    real post-fix data points and show the identical STALE/http_error pattern, three days running.

- timestamp: 2026-09-24T00:30+07:00
  checked: live reproduction -- called engine.ingest.idx_fetch.CurlCffiFetcher.fetch_json against
    the real `/primary/helper/GetIndexChart?indexCode=COMPOSITE&period=1M` path (read-only GET,
    no DB write) from this sandbox's egress IP.
  found: HTTP 403, content-type text/html, headers include `cf-mitigated: challenge` and
    `server: cloudflare`; body starts `<!DOCTYPE html><html lang="en-US"><head><title>Just a
    moment...</title>...` -- i.e. a genuine Cloudflare JS-challenge page, served with status 403.
    classify_response() (engine/ingest/classify.py:34) checks `if resp.status_code >= 400` FIRST
    and returns StaleData(reason=REASON_HTTP_ERROR, retriable=(403 in RETRIABLE_STATUS)=False)
    immediately -- the CHALLENGE_MARKER ("Just a moment") check three lines below is only reached
    when status_code < 400, so it never runs for this exact response shape.
  implication: FOUND THE SECOND ROOT CAUSE. Cloudflare's own challenge page for this
    egress/request pattern is served with a 403, not the 200 the classifier's branch order
    assumes. Every such response is misclassified as a permanent, non-retriable http_error
    instead of the retriable REASON_CHALLENGE the code (and CLAUDE.md 3.1: "Detect the challenge
    explicitly... should trigger a longer backoff") was explicitly designed to give it. The
    tenacity retry wrapper (`_should_retry` returns False for retriable=False) then gives up
    after exactly one attempt -- matching the ~1.5s durations logged for chart:2026-09-18/21/22,
    far short of the 5-attempt/120s budget a real challenge should get.

- timestamp: 2026-09-24T00:35+07:00
  checked: engine/tests/test_classify.py's existing coverage.
  found: `test_challenge_page_classified_not_parsed` only covers status_code=200 + challenge
    body. `test_403_is_http_error_non_retriable_regardless_of_content_type` covers status_code=403
    but with an ordinary JSON body (no challenge marker) -- there is no test for "403 status AND a
    challenge body", the exact combination just reproduced live.
  implication: this is a genuine, previously-untested gap, not a change in behaviour -- Cloudflare
    has evidently always been capable of serving a challenge with a 4xx status, the classifier
    just never encountered it in a test fixture. Confirms this is a real code defect, not merely
    an environmental block that will clear on its own.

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

## Resolution (reopened 2026-09-24 -- second, independent root cause)

root_cause: >
  engine/ingest/classify.py's classify_response and classify_text_response check
  `resp.status_code >= 400` BEFORE checking `CHALLENGE_MARKER in resp.text`. Cloudflare serves its
  JS-challenge page for idx.co.id's helper/GetIndexChart with an HTTP 403 (live-reproduced
  2026-09-24 from this environment, not a 200 as the original branch order assumed), so every real
  challenge response is misclassified as StaleData(reason=REASON_HTTP_ERROR, retriable=False)
  before the CHALLENGE_MARKER check three lines below is ever reached. `_should_retry` refuses to
  retry a retriable=False result, so the bounded 5-attempt/120s backoff CLAUDE.md 3.1 and
  REASON_CHALLENGE both call for never runs; the fetch fails in one ~1.5s round trip. This is
  independent of and additional to the 661ca3d SKIPPED fix above: live Neon evidence shows
  chart:2026-09-18/21/22 all reached the fetch (proving 661ca3d's `_has_bar` gate IS being
  exercised in production, not skipped) and all three failed this way, keeping index_daily's max
  frozen at 2026-09-16 for a second, unrelated reason. 2026-09-18's FAILED predates 661ca3d
  entirely (committed 09-19 14:17 WIB, a Saturday, out of the Mon-Fri launchd schedule) and would
  have failed identically under the pre-661ca3d code, since no early same-day OK existed that day
  to trigger the original bug -- confirming the two defects are independent, not cause-and-effect.
fix: >
  Reordered both classify_response and classify_text_response to check CHALLENGE_MARKER
  unconditionally, before the status_code>=400 branch. A challenge is now detected and marked
  retriable=True regardless of the status code Cloudflare happens to attach to it. Non-challenge
  4xx/5xx responses are unaffected (still REASON_HTTP_ERROR, retriable per RETRIABLE_STATUS); the
  JSON success path and REASON_NON_JSON/REASON_MALFORMED_JSON paths are unchanged for status<400.
verification:
  guardrail_verdict: accepted
  target_test:
    result: pass
    detail: >
      engine/tests/test_classify.py::test_challenge_page_served_with_403_is_still_a_challenge and
      ::test_classify_text_response_challenge_served_with_403 (new) RED on unfixed code (asserted
      REASON_CHALLENGE/retriable=True, got REASON_HTTP_ERROR/retriable=False -- confirmed via
      `git stash` isolating classify.py), GREEN after the reorder. All 19 test_classify.py cases
      pass post-fix, including the pre-existing 403+JSON-body and 503 cases (order change does not
      alter their outcome since they carry no challenge marker).
  mutation_check:
    result: pass
    detail: >
      Manual stand-in: reverting the check order (equivalent to the pre-fix mutant) makes both new
      regression tests fail; reverting CHALLENGE_MARKER's definition to an empty string (never
      matches) makes them fail too -- both mutants are killed by the new tests.
  no_op_deletion:
    result: pass
    deletion_justified_by_rca: false
    detail: pure reorder of two existing checks; no branch removed, no status/reason value changed.
  adjacent_tests:
    result: pass
    detail: >
      engine/tests -k "idx_fetch or httpx_fetch or ihsg or daily_engine or classify" all green.
      Full engine/tests suite: identical 2 pre-existing test_phase9_coverage failures + 1
      pre-existing snapshot failure, both unrelated to classify.py/ingest, matching the baseline
      already recorded in the 661ca3d verification above.
  revert_and_reconfirm:
    result: pass
    detail: >
      `git stash push -- engine/ingest/classify.py` reproduced RED against the new tests; `git
      stash pop` restored GREEN. ruff/mypy not rerun separately in this pass (no type or lint
      surface changed beyond statement reordering).
  live_sanity: >
    Live GET (read-only, no DB write) to idx.co.id/primary/helper/GetIndexChart from this
    environment reproduced status_code=403 + "Just a moment..." body + cf-mitigated:challenge
    header. Read-only Neon query confirmed chart:2026-09-18/21/22 are STALE/http_error in
    etl_run_log and index_daily max(ts) is still 2026-09-16, consistent with this being the actual
    live failure mode, not a hypothetical.
  oracle_type: derived   # contract: "a response containing the Cloudflare challenge marker is
    always classified REASON_CHALLENGE/retriable=True, regardless of status code"
  boundary_neighbors: >
    challenge marker + any status code -> REASON_CHALLENGE/retriable=True (new). No marker + 4xx
    not in RETRIABLE_STATUS -> REASON_HTTP_ERROR/retriable=False (unchanged). No marker + 5xx/429
    -> REASON_HTTP_ERROR/retriable=True (unchanged). No marker + 200 + non-JSON content-type ->
    REASON_NON_JSON/retriable=False (unchanged).
  residual_risk: >
    This fix restores the intended retry/backoff behaviour but does NOT guarantee the next
    scheduled fire succeeds: if Cloudflare's challenge for this egress IP/pattern persists beyond
    the bounded 5-attempt/120s retry budget, top_up will still end that fire STALE (now correctly
    retriable, but exhausted) and daily_engine will still report FAILED. This is an environmental
    condition (CLAUDE.md 3.1's documented Cloudflare escalation-under-load risk), not something
    this code change alone resolves. Recommend the operator watch the next 1-2 scheduled fires;
    if the block persists, the fallback ladder (friendlier-ASN VM -> Playwright -> yfinance-only)
    documented in CLAUDE.md 3.1/6 is the next remediation, out of scope for this session.
files_changed:
  - engine/ingest/classify.py
  - engine/tests/test_classify.py
