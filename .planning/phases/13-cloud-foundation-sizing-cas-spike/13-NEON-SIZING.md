# Phase 13 — Neon Sizing and Region Record

**Date:** 2026-09-15
**Requirements:** CLOUD-05
**Status:** cutover reconciled

## Region decision (D-03, recorded for Phase 14 to inherit)

| Component | Region | Provider | Rationale |
|---|---|---|---|
| Neon Postgres | `aws-us-west-2` (Oregon) | AWS | Closest metro match to a GCP free-tier-eligible region |
| Cloud Run (Phase 14, not yet deployed) | `us-west1` (The Dalles, Oregon) | GCP | Free-tier-eligible and same metro as the Neon region |

Neon runs on AWS and Cloud Run's free tier is GCP-only, so a literal "same region" pairing does
not exist between the two — metro proximity (both in Oregon, roughly 250 km apart) is the
available proxy, not an exact match. This pairing optimises the interactive Cloud-Run-to-Neon hop,
because Phase 14's engine and MCP services will run in `us-west1` and query Neon on every request.
The Mac-to-Neon hop measured below is long-haul from Jakarta regardless of which AWS region is
chosen, since no AWS or GCP region sits anywhere near Indonesia's free-tier options — that hop is
not what this pairing decision optimises for.

**Empirical check on Assumption A1** (13-RESEARCH.md flagged Oregon-to-Oregon proximity as a
geographic inference, not a measured RTT): five bare `psql -c "select 1"` connect-and-query round
trips from the operator's Jakarta residence to the Neon unpooled endpoint:

- sample 1: real 1.50s
- sample 2: real 1.69s
- sample 3: real 1.51s
- sample 4: real 1.49s
- sample 5: real 1.46s
- **median: 1.50s**

All five samples fall well under the 2.0s flag threshold. Full samples are in
`13-neon-reconciliation.txt`'s `=== CONNECT RTT ===` block. This is a full TLS handshake + auth +
query per sample (a cold connection), not a warmed pooled
connection, so it is a conservative worst-case number for the Mac-to-Neon leg; interactive
Cloud-Run-to-Neon traffic in the same metro will be materially faster once Phase 14 ships.

## Measured sizing against Neon Free

| Metric | Local (measured 2026-09-14) | Neon (measured post-restore, 2026-09-15) | Free-tier ceiling | Headroom |
|---|---|---|---|---|
| Total database size | 26 MB | 19 MB | 0.5 GB (500 MB) | ~96% free |
| Base table count (public schema) | 17 defined, 16 populated | 16 | n/a | all populated tables reconciled |

The Neon-side figure (19 MB) is smaller than local (26 MB) because `pg_restore` rebuilds indexes
and does not carry over local's accumulated bloat/fragmentation from repeated ETL writes — both
numbers describe the same 50,014 rows across 16 tables (see `13-neon-reconciliation.txt`'s
`OK: all 16 tables reconcile (50014 rows)` line).

The stale ~135 MB / 1.1M-row projection carried in `CLAUDE.md` and `PROJECT.md` (an early
universe-wide, five-year, ~900-ticker estimate) is superseded by this live measurement, which
reflects the actual watchlist-scoped dataset this phase actually operates on.

## Screener universe-wide storage budget (ROADMAP success criterion 1)

Pre-decided at requirements time (`.planning/REQUIREMENTS.md`, quoted verbatim — not re-opened
here):

> **Hybrid.** Materialise TA only for `positions/` + `watchlist/` (~10 MB); store 1–2 years of
> universe OHLCV (~64–128 MB); compute screener TA transiently and persist only rankings. Stays on
> Neon Free at ~150–200 MB of 500 MB. Trades instant historical threshold backtesting for zero
> monthly cost — recoverable, since TA is deterministic.

| Component | Approach | Estimated size | Cumulative |
|---|---|---|---|
| Current watchlist/positions baseline (measured) | already-loaded 16 tables | 26 MB (local) / 19 MB (Neon) | 19–26 MB |
| Materialised TA for `positions/` + `watchlist/` | typed indicator columns, watchlist-scoped only | ~10 MB | ~29–36 MB |
| 1–2 years of universe OHLCV | bulk price history for the full ~900-ticker universe | ~64–128 MB | ~93–164 MB |
| Screener TA | computed transiently at scan time, not stored | 0 MB | unchanged |
| Persisted screener rankings only | top-N results per run, not the full compute | <5 MB | ~98–169 MB |

Cumulative lands in the **150–200 MB range** against the 500 MB ceiling, consistent with the
requirements-time estimate — this decision was made at requirements time and is recorded here for
Phase 23's screener implementation to inherit, not re-decided.

## Launch upgrade trigger (D-02)

Free stays until **one** of these is measured, not predicted:

- Sustained database size above **400 MB** (80% of the 0.5 GB ceiling), or
- Monthly compute above **80 CU-h** (80% of the 100 CU-h/mo allowance), or
- A month in which Neon suspends compute for exceeding the allowance (a hard stop under Neon
  Free, not a throttle).

Launch cost basis: `$0.106/CU-h + $0.35/GB-mo`, realistically **~$1–6/mo** for this workload —
comfortably inside the project's $50/mo infra budget. Launch is **not provisioned now**; D-02
explicitly forbids speculative provisioning ahead of measured need.

## Cutover record

- **Pause began:** 2026-09-15T03:19:48Z (`launchctl bootout gui/$(id -u)/com.idxresearch.dailyengine`)
- **Dump byte size:** 1,467,468 bytes (`var/neon/vinn.dump`, custom-format `pg_dump`)
- **Restore:** `pg_restore --clean --if-exists --single-transaction --exit-on-error --no-owner
  --no-privileges --dbname <neon db>` — completed cleanly on the second attempt (see Deviations
  below for the first attempt's failure and fix)
- **Reconciliation result:** `OK: all 16 tables reconcile (50014 rows)` — every one of 16 public
  tables (`announcements`, `corporate_actions`, `etl_run_log`, `financials`, `flow`,
  `fundamental_ratios`, `index_daily`, `indicators`, `macro`, `ohlcv`, `ownership`,
  `price_reconciliation`, `risk_verdicts`, `ticker_flags`, `trigger_runs`, `triggers`) shows `OK`,
  zero `MISMATCH`
- **Resume completed:** 2026-09-15T03:28:45Z (`launchctl bootstrap gui/$(id -u)
  ~/Library/LaunchAgents/com.idxresearch.dailyengine.plist`; `launchctl print` resolved again
  immediately afterward)
- Full before/after reconciliation output and the RTT samples:
  `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-neon-reconciliation.txt`

**Deviation from the plan as written:** `scripts/migrate_to_neon.py`'s `restore_neon()` was
missing a `--dbname` argument. `pg_restore`, unlike `pg_dump`, has no default "connect via
`PGDATABASE`" mode — without `-d`/`--dbname` it refuses to connect at all and demands `-f` instead
(`one of -d/--dbname and -f/--file must be specified`). The first `--restore` attempt failed with
this error before writing anything (`--single-transaction --exit-on-error` meant no partial state
was ever created — Neon stayed empty and safe). Fixed by passing `--dbname <bare database name
from pg_env>`, never a full DSN/conninfo string, preserving the guarantee that the Neon password
only ever reaches `pg_restore` via `PGPASSWORD` in the environment, never argv
(`test_password_never_reaches_argv` stayed green). Committed separately before the retry.

## Rollback

If Neon proves unreachable or too slow after the DSN is eventually flipped (plan 13-06's
decision, not this one's):

1. Revert `IDX_POSTGRES_DSN` in `.env` back to `postgresql://idx:<password>@127.0.0.1:5433/idx`
   (it was never changed by this plan, so this step is only needed after 13-06 flips it).
2. Confirm `docker compose ps postgres` shows the `idx-postgres` container healthy.
3. Re-run `uv run python scripts/daily_engine.py --date <date> --force` to prove the engine writes
   locally again.
4. **Data-divergence caveat:** once writes go to Neon, any night's data written there is missing
   locally. A rollback must be followed by re-running those specific dates against the local DSN
   (`--force` re-processes a date whose `run_log` row is already `OK`) — the rollback restores the
   write target, it does not itself back-fill the gap.

Local Postgres is **not torn down** by this phase and therefore remains a warm rollback target for
as long as it keeps running.
