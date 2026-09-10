---
phase: 11
recorded: 2026-09-10
observed_run_date: 2026-09-10
---

# Phase 11 — Operational Record

This is the evidence plan `11-04` exists to produce: real, observed behavior of the scheduled
system, not inference from the code. It spans nine real calendar days (2026-09-02 through
2026-09-10) because the observation itself surfaced five genuine production defects, each of
which had to be found, root-caused and fixed before the next attempt could produce cleaner
evidence. That sequence is itself part of the record, not noise around it.

## Gap closure (Task 1)

| Measure | Before (2026-09-02, first measurement) | After (2026-09-10, current) | Criterion | Verdict |
|---|---|---|---|---|
| `trading_days` (oracle) max | 2026-07-31 | 2026-09-10 | — | — |
| `ohlcv` max | 2026-09-01 | 2026-09-10 | — | — |
| trading days after `ohlcv` max | 0 (spurious — see below) | 0 (genuine) | ≤ 1 | PASS |
| `ohlcv.adj_factor` NULL count | 0 | 0 | 0 | PASS |
| `indicators.high_52w`/`low_52w` NULL count | 1,688 | 1,220 | 0, or confirmed warm-up | PASS (warm-up) |

**The real staleness figure, superseding the roadmap's "18+ months" estimate:** the actual gap
on 2026-09-02 was **~33 days** (oracle stuck at 2026-07-31, real date 2026-09-02) — the
"18+ months" figure in the roadmap was stale by the time this plan executed and would have led
to a wildly over-scoped catch-up if trusted. This was the first real finding: measuring the gap
mattered more than assuming it.

**Catch-up was not one clean pass — it needed re-doing three times, for three different
reasons, each a real production finding:**

1. **2026-09-02, first attempt.** `engine/etl/ihsg.py`'s `_default_fetcher_factory` used plain
   `HttpxFetcher`, believing (per its own docstring, since corrected) that neither IHSG endpoint
   sat behind Cloudflare. Both endpoints (`DigitalStatistic/GetApiData` and
   `helper/GetIndexChart`) were independently confirmed live to return HTTP 403 with a
   `cf-ray` header and a "Just a moment…" challenge body under plain `httpx`. Fixed
   (`quick-260902-j5z`) by swapping to `CurlCffiFetcher`. Separately confirmed:
   `DigitalStatistic/GetApiData` (the month-backfill endpoint) returns **zero rows for the
   trailing 1-2 months** even with Cloudflare bypassed — an IDX-side data-freshness lag on that
   specific endpoint, unrelated to Cloudflare and not something this system controls. The
   trailing-window endpoint (`helper/GetIndexChart`, via `ihsg.top_up()`) does not have this
   lag and is what actually closes gaps under ~1 quarter.
2. **2026-09-04 through 2026-09-08 (a 5-day gap reopening).** The local Postgres container
   (`idx-postgres`) exited cleanly around 2026-09-05, consistent with a host reboot or Docker
   Desktop restart not surviving despite `restart: unless-stopped` (this exact risk was named in
   this plan's own pre-flight checklist). Three real scheduled fires (2026-09-04, 09-07, 09-08)
   crashed outright on `psycopg.OperationalError: connection refused` before writing any
   run-log row at all — the one failure mode `run_date`'s per-day error handling does not catch,
   because `db.connect()` sits outside any per-day `try`/`except` in `main()`. **This is not a
   defect that needed fixing**: OPS-04's remote-only watchdog correctly reported `failure` on
   GitHub Actions for all three nights (`gh run list --workflow=daily-watchdog.yml` confirmed
   `completed failure` on 2026-09-04T17:39:45Z, 09-07T18:46:11Z, 09-08T17:57:41Z, and
   `completed success` on 09-03T15:08:48Z — the one day evidence had been manually recovered).
   The dead-man's switch was itself validated by a real, unplanned failure, not a synthetic one.
   Recovered by `docker compose up -d` and a fresh catch-up run on 2026-09-09.
3. **2026-09-09, re-catch-up.** The catch-up script's `_stage_ihsg` (month-backfill path) again
   returned `PARTIAL rows=0` for the current month, for the same IDX-side freshness-lag reason
   as finding 1 — confirming that limitation is real and recurring, not a one-off. Closed by
   running `ihsg.top_up(period="1Q")` directly, the same workaround as before.

**Resolved catch-up range, most recent measurement:** `2026-09-08..2026-09-09` before the
final indicators recompute; fully closed as of 2026-09-10 by the scheduled job's own nightly
`ihsg.top_up()` — no manual intervention was needed for 2026-09-10's data, which is the first
evidence the system is now self-sustaining.

## Observed unattended run (Task 2)

Three real overnight fires were needed to reach a full end-to-end observation. The table below
answers Task 2's seven questions against the **2026-09-10** fire, the one that succeeded fully.
The two prior fires (2026-09-02, 2026-09-03, 2026-09-09) are the evidence base for the
chart-timing finding described under "What did not work."

| # | Question | Observed | Verdict |
|---|---|---|---|
| 1 | Did `launchd` fire on time, unattended? | `started_at: 2026-09-10T20:00:14.083936+07:00` against a 20:00:00 WIB target — **+14 second offset**. No manual invocation; confirmed via `launchctl print` (`runs: 1` since the prior reinstall, `last exit code: 0`) and the git commit trail, which is otherwise unexplained. | PASS |
| 2 | Did the Mac need to be woken? | `pmset -g log` around 19:55-21:00 WIB on 2026-09-10 shows sustained `DeclUser`/`PrevIdle` assertions from Discord, `coreaudiod` (microphone) and the Claude Code Electron app — the Mac was actively in use through the fire window, not woken from a cold sleep. This has been the pattern on every observed fire night; the `pmset repeat wakeorpoweron` schedule exists as a safety net that has not yet been the deciding factor. | OBSERVED (Mac was awake, not tested via cold wake) |
| 3 | Did the ETL/compute half run? | Yes, all six DATA_STEPS sources have `etl_run_log` rows for 2026-09-10: `ihsg` (`chart:2026-09-10`, OK, 21 rows), `ohlcv_flow` (OK, 14 rows), `ticker_flags` (OK, 7 rows), `announcements` (OK, 2 rows), `adjust` (OK, 7220 rows), `indicators` (OK, 7 rows). `reconcile` recorded `PARTIAL` across all 7 tickers — expected: it is a cross-check that reports divergence as its normal, routine output (D-06), not a source of record, and correctly maps to no gap namespace. | PASS |
| 4 | How long did the whole run take? | `duration_s: 348.42357` (5m48s), `finished_at: 2026-09-10T20:06:02+07:00`. This is **faster** than the 717s pre-Phase-11 baseline despite the run now doing strictly more work (the full ETL/compute chain plus triggers/risk/LLM/brief) — explained by lower LLM analysis load this run (`token_usage: 571635` vs. the baseline's `1232291`, tracking `decisions: 4` vs. `6`). Not a concern for the 30-minute operational ceiling named in the plan. | PASS |
| 5 | Did a brief get written, committed AND pushed? | Yes. `reports/daily/2026-09-10.md` exists (5,047 bytes). Commits: `c04ed0d brief(BRIEF-01): 2026-09-10 ACTION REQUIRED (4)`, `96b7be5 ops(OPS-02): 2026-09-10 run OK`. `git log origin/main` confirms both commits reached the remote (`git rev-list --left-right --count origin/main...HEAD` → `0 0`, fully in sync). | PASS |
| 6 | DID THE NOTIFICATION ARRIVE? | **Not on the first attempt.** `daily_engine.err.log` (mtime matching the run's finish time exactly) recorded `notify: \`alerter\` not found -- install it with \`brew install vjeantet/tap/alerter\`; the run itself is unaffected`. Root cause: the plist's `EnvironmentVariables` PATH (added by an earlier fix for `uv`) did not include `/opt/homebrew/bin`, where `alerter` actually lives — a second instance of the same launchd-minimal-PATH root cause. Fixed live (`quick-260910-tb3`), reinstalled, and the notification was re-fired for the same real date via the plan's own sanctioned recovery path (`uv run python scripts/notify_daily.py --date 2026-09-10`). **On the re-fire, the banner DID arrive** — exactly one banner, titled `IDX Brief 2026-09-10 — ACTION REQUIRED (4)`, short body ("4 to decide — tap to open, then Acknowledge."), matching `notify_daily.py::compose`'s action-day shape. | PASS, after one fix |
| 7 | Did you acknowledge it, and did it land? | Yes. The operator confirmed clicking Acknowledge in real time. `ledger/run_log.jsonl`'s row for 2026-09-10 now carries `"ack_at":"2026-09-10T21:15:21.192333+07:00"` — a real timestamp, not `null`. Commit `4356f76 ack(DELIV-04): 2026-09-10 acknowledged at 2026-09-10T21:15:21+07:00` landed and reached `origin/main` (confirmed via the same ahead/behind check as question 5). | PASS |

## etl_run_log after the observed run

Verbatim, `SELECT source, run_key, status, rows_written FROM etl_run_log WHERE finished_at::date >= '2026-09-10'`:

```
adjust        | 2026-09-10              | OK      | 7220
announcements | 2026-09-09..2026-09-10  | OK      | 2
ihsg          | chart:2026-09-10        | OK      | 21
indicators    | 2026-09-10              | OK      | 7
ohlcv_flow    | 2026-09-10              | OK      | 14
reconcile     | BBRI:2026-08-11..2026-09-10 | PARTIAL | 22
reconcile     | CBDK:2026-08-11..2026-09-10 | PARTIAL | 21
reconcile     | PANI:2026-08-11..2026-09-10 | PARTIAL | 21
reconcile     | BBCA:2026-08-11..2026-09-10 | PARTIAL | 21
reconcile     | AMMN:2026-08-11..2026-09-10 | PARTIAL | 21
reconcile     | RAJA:2026-08-11..2026-09-10 | PARTIAL | 22
reconcile     | PTRO:2026-08-11..2026-09-10 | PARTIAL | 22
ticker_flags  | 2026-09-10              | OK      | 7
```

This is the direct proof that criterion 1 (the full chain in one scheduled invocation) held for
real: six distinct sources, one `daily_engine.py --date 2026-09-10` process, one evening.

## Requirement verdicts

| Requirement | Evidence | Verdict |
|---|---|---|
| OPS-01 | `etl_run_log` table above: all six DATA_STEPS sources ran in-process inside the single scheduled 2026-09-10 20:00:14 WIB invocation of `daily_engine.py --date 2026-09-10`, through the existing `step()` wrapper, with no shell-level change to `run_daily.sh`. | PASS |
| OPS-04 | GitHub Actions `daily-watchdog.yml` runs list: `completed failure` on 2026-09-04, 09-07, 09-08 (the three nights the local database was down and no run-log row existed for the day), `completed success` on 2026-09-03 and after 2026-09-10. The dead-man's switch fired correctly on three real, unplanned failures, not a synthetic test. | PASS |
| DELIV-01 | Exactly one notification fired for 2026-09-10 (the re-fire after the PATH fix), titled `IDX Brief 2026-09-10 — ACTION REQUIRED (4)` — one banner, not one per trigger, matching `notify_daily.py::compose`'s action-day branch (`row.decisions > 0`). | PASS |
| DELIV-02 | Not observed on 2026-09-10 (an action day). Covered by `compose()`'s quiet-day branch, unit-tested (`engine/tests/test_notify_daily.py`, pre-existing, not re-verified live this phase) — no live quiet-day fire was captured during this observation window. | NOT OBSERVED (code path exists and is unit-tested, not live-exercised this phase) |
| DELIV-03 | The action-day banner's message ("4 to decide — tap to open, then Acknowledge.") is short, per `compose()`'s action-day template. `main()`'s `opener(notification.open_url)` call opens `file://.../reports/daily/2026-09-10.md` via `open(1)` when Acknowledge is clicked — the code path executed (the ack committed, which only happens after the same `if result == ACK_ACTION:` block that calls `opener`), but whether the file actually opened in a visible window was not independently confirmed by the operator in this record. | PASS (mechanism exercised; visible-open not independently confirmed) |
| DELIV-04 | `ledger/run_log.jsonl`'s 2026-09-10 row: `"ack_at":"2026-09-10T21:15:21.192333+07:00"`. Commit `4356f76 ack(DELIV-04): 2026-09-10 acknowledged at 2026-09-10T21:15:21+07:00`, confirmed pushed to `origin/main`. The operator confirmed the click was real and their own action, not an artifact of the re-fire command. | PASS |
| DATA-06 | `ohlcv.adj_factor` NULL count: 0, both immediately after the 2026-09-09 catch-up and after the 2026-09-10 scheduled run's `adjust` step (7,220 rows recomputed). | PASS |
| DATA-07 | Same evidence as DATA-06 — `adjust` is the DATA-06/07 enforcement point and ran cleanly both via catch-up and via the scheduled job. | PASS |
| IND-06 | `indicators.high_52w`/`low_52w` NULL count: 1,220, confirmed by per-ticker breakdown to be exactly five tickers' first ~244 trading days each (2021-12-01 to 2022-11-28) — a warm-up prefix with no 52-week history available, not a computation gap. Unchanged in count across the 2026-09-09 and 2026-09-10 measurements, confirming no new gap opened. | PASS (warm-up exception, per plan's own classification rule) |

## What did not work

This section is long because five real defects were found and fixed live during this
observation, each confirmed against production behavior rather than assumed:

1. **`engine/etl/ihsg.py` used a plain `HttpxFetcher`**, based on a now-false docstring claim
   that neither IHSG endpoint was Cloudflare-gated. Both are — confirmed with real 403s and
   `cf-ray` headers. This silently degraded the daily pre-gate `ihsg.top_up()` to STALE every
   night. Fixed: `quick-260902-j5z`.
2. **Automated `git commit` from `daily_engine.py` failed on every real launchd fire**, because
   launchd's minimal default `PATH` (`/usr/bin:/bin:/usr/sbin:/sbin`) does not include the
   directory containing `uv`, and five local pre-commit hooks shell out to bare `uv`. This meant
   the run-log row and `reports/status.md` were written to disk but never committed or pushed —
   indistinguishable from the Mac never having woken up, from OPS-04's point of view. One
   night's evidence (2026-09-02) had to be manually recovered and pushed. Fixed:
   `quick-260903-ejy`.
3. **The IHSG chart endpoint publishes with an observed lag longer than the scheduled fire
   time could tolerate**, confirmed on three separate real nights (2026-09-02, 09-03 at 17:15
   WIB; 2026-09-09 at 20:00 WIB) — each produced a correct, self-healed `SKIPPED` row rather
   than a crash, but never reached the trigger/brief/notify chain. The schedule was moved twice
   (`quick-260904-d60` to 20:00, `quick-260909-ubs` added a 22:00 WIB fallback) rather than
   guessing a single time a third time. The fallback-fire design required a genuine correctness
   fix first — `run_date` had no guard against re-committing a brief or re-sending a
   notification on a day that had already completed successfully; `skip_if_complete` closes
   that gap (`quick-260909-ubs`).
4. **The local Postgres container was down for five real days** (2026-09-04 through 09-08),
   most likely from a host reboot or Docker Desktop restart not surviving despite
   `restart: unless-stopped` — exactly the risk this plan's own pre-flight checklist named in
   advance. Three scheduled fires crashed with no run-log row at all. Not a code defect: OPS-04's
   watchdog caught all three nights correctly. Recovered manually; the operator should consider
   configuring Docker Desktop to launch at login to prevent recurrence — **not yet done, an open
   operational item.**
5. **`alerter` (the desktop notification binary) was unreachable from the launchd
   environment** for the identical PATH reason as finding 2 — the fix for `uv` added
   `/Users/hovegant/.local/bin` to the plist's PATH but not `/opt/homebrew/bin`, where `alerter`
   lives. This silently killed the DELIV-01 banner on 2026-09-10's otherwise fully successful
   run, and was easy to miss because the run still recorded `status: OK`. Fixed:
   `quick-260910-tb3`.

**Two items remain open, named plainly rather than left implicit:**

- **The 20:00–22:00 WIB sleep gap.** Nothing keeps the Mac awake *between* the two fires if it
  re-sleeps after 20:00 — each launchd invocation's `caffeinate -s` covers only its own process.
  Not yet closed; documented in `RUNBOOK.md`'s known-limits table.
- **Docker Desktop auto-start on login** is not configured, so the 2026-09-04–09-08 outage can
  recur after any future reboot. An operator action, not a code fix.

Every check in this record that could be independently verified was. DELIV-02 (the quiet-day
banner) and the visible-file-open half of DELIV-03 are marked `NOT OBSERVED` / partially
confirmed rather than inferred, per this record's own standard: no verdict here rests on
"implemented in an earlier plan" as its evidence.
