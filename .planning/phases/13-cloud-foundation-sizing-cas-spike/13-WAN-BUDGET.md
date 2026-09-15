# Phase 13 — WAN-Write Budget

**Date:** 2026-09-15
**Requirement:** CLOUD-04
**Budget verdict:** PASS

## Measured numbers

All numbers below are real measurements taken in this session (2026-09-15) with
`scripts/measure_wan_write.py`, against the live Neon Free project (`vinn`, `aws-us-west-2`) and
local Postgres, using a representative ~1,847-row / five-table batch sized from real
`etl_run_log` counts (never a `SELECT 1`). Full JSONL evidence is in
`.planning/phases/13-cloud-foundation-sizing-cas-spike/13-wan-write-log.jsonl`.

| Measurement | Observed | Ceiling | Verdict |
|---|---|---|---|
| Local batch (same session) | 0.055 s (connect 0.014 s) | reference only | BASELINE |
| Neon warm batch | 2.408 s (connect 1.793 s) | 60.0 s | PASS |
| Neon cold connect tax (2 samples) | 2.187 s, 2.586 s | 30.0 s implied | PASS |
| Neon cold total (batch + connect, 2 samples) | 5.480 s, 5.189 s | 90.0 s | PASS |
| Last full local nightly run (ledger/run_log.jsonl, 2026-09-10) | 348.4 s | 900.0 s whole-run | reference |
| Jakarta->Oregon connect RTT median (13-NEON-SIZING.md) | 1.50 s | no ceiling, context only | — |

**WAN multiplier (Neon warm batch / local batch): ~43.8x** — recorded as context, not a gate. A
relative multiplier would produce false failures whenever the local number happens to be very
small (0.055 s here), which is exactly what happened; the multiplier is large purely because the
local baseline is tiny, not because Neon is slow in absolute terms.

Every measurement passed its pre-declared ceiling with large margin: the warm batch used ~4% of
its 60 s budget; the worse of the two cold totals used ~6% of its 90 s budget. Two independent
cold samples were taken (not one), each preceded by a real 7-minute idle wait with zero Neon
traffic (never `--skip-idle-check`), and Neon held zero `ZZWAN*` synthetic rows after every run —
`scripts/migrate_to_neon.py --verify-only` still reconciled 16/16 tables (50,014 rows) afterward.

## The agreed budget

The operator adopted the proposed ceilings as written, unchanged:

- **Warm batch ceiling: 60.0 s.** The representative nightly write batch (~1,850 rows across five
  tables) against Neon's pooled endpoint while the compute branch is already warm. Measured at
  2.408 s — over 24x margin.
- **Cold ceiling: 90.0 s**, implying a 30 s cold-start-tax budget on top of the same batch, because
  Neon Free autosuspends its compute branch after 5 minutes of inactivity and the first query after
  that must pay a wake-up cost. Measured cold-start tax was 2.187 s and 2.586 s — an order of
  magnitude under the 30 s implied budget.
- **Whole-run ceiling: 900.0 s**, derived from the observed 348.4 s local reference run
  (2026-09-10, dominated by paced IDX fetches, not database writes) plus the launchd schedule's
  20:00 WIB primary fire with a 22:00 WIB same-evening fallback and a 23:20 WIB watchdog cutoff —
  a ~2 hour window. Adding even the full 90 s cold-DB tax to the 348.4 s reference leaves over 100
  minutes of margin inside that window.

## Cold vs warm decomposition

The cold-start tax is reported separately from batch time, not blended into it, per
13-RESEARCH.md Pitfall 4:

| Sample | Connect (cold-start tax) | Batch (5-table write) | Total |
|---|---|---|---|
| Cold run 1 | 2.187 s | 3.293 s | 5.480 s |
| Cold run 2 | 2.586 s | 2.603 s | 5.189 s |

Both samples were taken after an honest, harness-enforced >= 6 minute idle wait (this session
waited a full 7 minutes each time) with zero Neon traffic in between — the harness refuses a
`--cold` run otherwise, and `--skip-idle-check` was never invoked (confirmed by grepping the
evidence log).

**This number matters beyond this plan.** Phase 14 (Cloud Run services calling Neon) and Phase 16
(idx-journal's Cloud Run cutover) will both need this cold-start tax again, because Cloud Run's
own cold start (a separate, additional cost — container start, Python import, connection pool
init) stacks on top of Neon's autosuspend wake-up rather than replacing it. A ~2.2-2.6 s Neon-side
tax measured from a Jakarta residential connection is a reasonable floor to plan Cloud Run's own
budget against; it should not be assumed to shrink just because Cloud Run's `us-west1` region is
metro-close to Neon's `aws-us-west-2` — the two cold-start costs are independent and additive.

## Decision

**Operator's verbatim selection: `adopt-and-flip`** — "adopt the measured 60s/90s/900s budget as
CLOUD-04's agreed ceiling, and flip IDX_POSTGRES_DSN to the live Neon endpoint now." Recorded
2026-09-15.

What was changed in `.env`: `IDX_POSTGRES_DSN` now holds the same value as
`IDX_NEON_DSN_POOLED` (the pooled endpoint — the unpooled endpoint remains migrations-only).
`IDX_NEON_DSN_UNPOOLED` and `IDX_NEON_DSN_POOLED` were left in place unchanged. Verified with
`uv run python -c "from engine.etl.db import resolve_dsn; print('pooler' in resolve_dsn())"`,
which printed `True`. `.env` remains gitignored, mode 600, and untracked by git — this document
and the RUNBOOK section quote timings and table names only, never the DSN string itself.

Local Postgres (`docker compose ps postgres` -> `idx-postgres`, healthy) was **not** torn down and
remains the warm rollback target described in `13-NEON-SIZING.md` section 7 and in the RUNBOOK
section below.

## Post-decision nightly run

A real nightly run was forced against the now-Neon `IDX_POSTGRES_DSN`:

```
uv run python scripts/daily_engine.py --date 2026-09-15 --force
```

Result: **`status=SKIPPED`, `duration_s=1.596936`** (see `ledger/run_log.jsonl`, `date=2026-09-15`).
The skip reason is `"2026-09-15 has no index_daily row after the ihsg top-up -- the market did not
trade, or the IHSG chart had not published at run time"`, with the underlying error
`"calendar: 2026-09-15 is outside the loaded range 2021-12-01..2026-09-14"`. This is a **pre-existing,
unrelated known limitation** — the trading calendar's loaded range trailing the current date by one
day, the same calendar-staleness issue already flagged in plan 13-03's `deferred-items.md`. It has
nothing to do with the DSN flip or the WAN-write budget, and per this plan's own Task 3 instructions
a SKIPPED status of this kind is not a budget failure.

Per the plan's fallback, the most recent **OK** row is used as the whole-run reference instead:

```
{"date":"2026-09-10","duration_s":348.42357,"status":"OK","tickers_covered":["BBCA","BBRI","CBDK"],"committed":true,"commit_sha":"c04ed0d"}
```

**This number's source must be stated precisely.** The 2026-09-10 run happened five days before
the DSN flip in this plan and ran entirely against **local Postgres**, not Neon. 348.4 s is well
inside the 900.0 s whole-run ceiling and remains a valid reference for what an unattended run costs
when dominated by paced IDX fetches, but it is **not** proof that a full nightly run completes
inside budget once every write goes over WAN to Neon. No OK run has yet been observed against the
post-flip Neon DSN, because today's only real attempt hit the unrelated calendar-staleness SKIP
before reaching any database write.

What *has* been proven against Neon, independently, is the individual write-path timing: Task 1 of
this plan (and plan 13-03's local baseline before it) measured the same five-table batch completing
in 2.4-5.5 s against Neon across four separate runs (one warm, two cold, plus the local reference).
If those per-batch numbers hold during a real nightly run, the whole-run total would be
348.4 s (paced IDX fetches, unaffected by the DSN) plus a few seconds of Neon write time in place of
milliseconds of local write time — comfortably inside 900.0 s. But this is an extrapolation from
component measurements, not an observed end-to-end post-flip run, and is named as such rather than
presented as equivalent to one.

## Open item for Phase 14/16

Two open items, not one:

1. **The first real post-flip nightly OK run remains unobserved.** Today's forced attempt hit the
   pre-existing calendar-staleness SKIP before any write occurred. Whoever next runs or monitors
   the 20:00/22:00 WIB nightly fire should confirm the first post-flip `OK` row's `duration_s`
   against the 900.0 s ceiling and update this document (or file a follow-up) if it does not hold.
   This is the honest state of CLOUD-04 today: the budget is measured and agreed, and the write
   path is flipped, but the first unsupervised real-world nightly WAN write has not yet completed
   and been checked.
2. **Neon Free's autosuspend cannot be disabled on Free.** A wake-ping a few minutes before the
   20:00 WIB fire is a known available mitigation (13-RESEARCH.md Open Question 1) and is
   deliberately **not** built in this phase. Based on the numbers measured here — a 2.2-2.6 s
   cold-start tax against a 900 s whole-run ceiling with over 100 minutes of margin even at the
   full 90 s cold-budget assumption — this mitigation is **not yet necessary**. Revisit only if a
   future measured cold-start tax approaches the 30 s implied budget, which the two samples in this
   plan are nowhere close to.
