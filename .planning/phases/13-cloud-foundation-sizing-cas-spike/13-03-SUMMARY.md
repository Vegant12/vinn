---
phase: 13-cloud-foundation-sizing-cas-spike
plan: 03
subsystem: infra
tags: [postgres, neon, wan-latency, cas-spike-adjacent, cloud-04, psycopg]

# Dependency graph
requires:
  - phase: 13-01
    provides: "engine.config.Settings.neon_dsn_pooled/neon_dsn_unpooled fields and the local IDX_POSTGRES_DSN/IDX_POSTGRES_TEST_DSN convention this harness reuses"
provides:
  - "scripts/measure_wan_write.py -- a reusable WAN-write timing harness with --baseline/--local/--warm/--cold modes"
  - "CLOUD-04's wall-clock budget as concrete, derived module constants (WARM 60s, COLD 90s, RUN_TOTAL 900s)"
  - "The real local baseline (median 348.42357s over 3 OK nightly runs; 1,847-row representative batch writes in 0.071s locally), committed as JSONL evidence"
affects: [13-06, 14, 16]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Synthetic-row tagging convention for safe-to-run-against-production measurement harnesses: a reserved ticker prefix (ZZWAN*) plus a reserved source tag (wan_measure) plus an out-of-range date (year 1900), cleaned up in a finally: block with a post-cleanup leftover count as a hard failure gate"
    - "Cold/warm/local phase decomposition for any future Neon-latency-sensitive measurement (reused verbatim by Phase 14/16 for Cloud Run's own cold-start-on-top-of-Neon-cold-start question)"

key-files:
  created:
    - scripts/measure_wan_write.py
    - engine/tests/test_measure_wan_write.py
  modified: []

key-decisions:
  - "Import block from the plan's literal spec used comma-joined single-line imports; split to one-per-line to satisfy ruff's E401/I001 (the project's own CI gate) -- a Rule 1 auto-fix, not a design deviation"
  - "connect_timing/build_batch/run_batch signatures extended with an optional log_path parameter (not shown in the plan's terse signatures) so JSONL logging composes without a second connection-timing code path"

patterns-established:
  - "Any future harness that must write real rows into production tables for timing/testing purposes should follow this file's tagging + finally:-cleanup + post-cleanup leftover-count-as-hard-failure pattern rather than inventing a new one"

requirements-completed: [CLOUD-04]

# Metrics
duration: 45min
completed: 2026-09-14
---

# Phase 13 Plan 03: WAN-Write Timing Harness Summary

**`scripts/measure_wan_write.py` — a synthetic-row, cold/warm/local-decomposed WAN-write timing harness that encodes CLOUD-04's wall-clock budget (60s warm / 90s cold / 900s whole-run) as derived module constants and has already recorded the real local baseline (median 348.42357s) as committed JSONL evidence, with zero Neon numbers fabricated.**

## Performance

- **Duration:** ~45 min
- **Started:** 2026-09-14T10:47:00+07:00 (approx, worktree session start)
- **Completed:** 2026-09-14T11:32:00+07:00 (approx)
- **Tasks:** 3 completed
- **Files modified:** 3 (2 created, 1 evidence log created)

## Accomplishments

- Built a representative ~1,850-row, five-table synthetic batch (`ohlcv`/`flow`/`ticker_flags`/`indicators`/`etl_run_log`) sized from real `etl_run_log` counts with documented floors, generated deterministically with zero randomness and zero wall-clock reads, satisfying every schema `CHECK` constraint (`adtv20_provenance_complete`, `flow.foreign_net` never written since it's `GENERATED`)
- Encoded the CLOUD-04 wall-clock budget as concrete, derived constants: `WARM_BUDGET_SECONDS = 60.0`, `COLD_BUDGET_SECONDS = 90.0` (implying a 30s cold-start tax budget), `COLD_IDLE_MINUTES = 6.0`, `RUN_TOTAL_BUDGET_SECONDS = 900.0` — all traced back to the real 2026-09-10 348.4s local run and the 20:00/22:00 WIB `launchd` schedule
- Implemented cold/warm decomposition per Pitfall 4: `--cold` refuses to run (exit 1, explicit message naming the idle requirement and Neon's 5-minute autosuspend) unless the JSONL log's own newest Neon-activity timestamp is at least `COLD_IDLE_MINUTES` old, or `--skip-idle-check` is explicitly passed
- Every writing mode (`--local`/`--warm`/`--cold`) calls `cleanup()` in a `finally:` block and then independently re-counts every synthetic row across all five tables; a non-zero leftover count is a hard exit-1 failure, never a warning
- Ran the harness for real against local Postgres: `--baseline` reports the real local median (348.42357s over 3 OK runs), `--local` writes and cleans a 1,847-row batch in 0.071s total, and the resulting JSONL evidence trail is committed containing exactly one `baseline`, five `table_write`, one `cleanup`, and one `summary` row — and zero `warm`/`cold` phase rows, since no Neon project exists yet at this point in the phase

## Measured local baseline

- **Local full-run median wall-clock** (from `ledger/run_log.jsonl`, last 3 OK runs — 2026-06-15, 2026-08-24, 2026-09-10): **348.42357 s** (max 717.946327s, latest OK date 2026-09-10)
- **Representative batch `--local` `total_elapsed_s`**: **0.071 s** (5 tables, one `upsert_many` call each; connect elapsed 0.037s)
- **Batch `total_rows`**: **1,847** (7 ohlcv + 7 flow + 7 ticker_flags + 1,820 indicators + 6 etl_run_log)

This confirms the plan's own framing: the real nightly run is dominated by paced IDX fetches, not by database writes — local Postgres writes are three orders of magnitude faster than the whole-run wall-clock, which is exactly why the WAN hop to Neon (not yet measured — no Neon project exists at this point in the phase) is the number that matters for CLOUD-04, not the local write time itself.

## Task Commits

1. **Task 1: Baseline reader, budget constants, and the synthetic representative batch** - `2cede5d` (feat)
2. **Task 2: Timing modes, JSONL evidence log, and the budget verdict** - `9560ce3` (feat)
3. **Task 3: Record the real local baseline and prove the harness end to end against local Postgres** - `4db3183` (docs)

**Plan metadata:** (this commit)

## Files Created/Modified

- `scripts/measure_wan_write.py` — the WAN-write timing harness: `resolve_target_dsn`, `local_baseline`, `db_baseline`, `batch_sizes`, `build_batch`, `cleanup`, `run_batch`, `connect_timing`, `verdict`, `_parse_args`, `main`
- `engine/tests/test_measure_wan_write.py` — offline unit coverage (baseline filtering, floor sizing, deterministic/schema-satisfying batch rows, verdict thresholds, the cold-idle-refusal path) plus one `@pytest.mark.integration` test proving a 37-row batch round-trips and cleans to zero against local Postgres
- `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-wan-write-log.jsonl` — committed JSONL evidence trail: one `baseline` row, five `table_write` rows, one `cleanup` row, one `summary` row; no `warm`/`cold` phase rows

## Decisions Made

- Split the plan's literal comma-joined single-line import statement into one-import-per-line: the project's own `uv run ruff check` gate (E401/I001) rejects the combined form, and the plan's own Task 1/2 verification step requires `ruff check` to exit 0. This is a mechanical Rule 1 fix with zero behavioral difference, not a design choice.
- Added an optional `log_path: Path | None = None` parameter to `connect_timing` (not shown in the plan's terse signature list) so the same function serves both the logged writing-mode path and any future silent/offline caller without a second code path.
- `_run_writing_mode` and `_count_leftover_synthetic_rows` are private helpers not named in the plan's `<behavior>`/interface lists; they exist purely to keep `main()`'s CLI dispatch readable and to give the "leftover synthetic row is a hard failure" requirement an independently-verifiable check (re-query after `cleanup()`, not just trust `cleanup()`'s own returned delete counts).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Split the plan's literal comma-joined import line to satisfy the project's ruff gate**
- **Found during:** Task 1 (initial `uv run ruff check` run)
- **Issue:** The plan's literal "use this text" import block (`import argparse, datetime as dt, json, re, statistics, sys, time`) fails `ruff check` under this project's own `pyproject.toml` lint config (`E401` multiple imports on one line, `I001` unsorted import block) — and the plan's own Task 1/2 verify steps require `ruff check ... ` to exit 0.
- **Fix:** Split into one `import` statement per module, alphabetically ordered, matching every other script in this repo (e.g. `scripts/spike_idx_access.py`).
- **Files modified:** `scripts/measure_wan_write.py`
- **Verification:** `uv run ruff check scripts/measure_wan_write.py engine/tests/test_measure_wan_write.py` — All checks passed.
- **Committed in:** `2cede5d` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1)
**Impact on plan:** Zero behavioral difference; required to satisfy the plan's own stated verification command. No scope creep.

## Issues Encountered

- This worktree had no `.env` file (gitignored, worktree-local). Copied the operator's existing `.env` from the main repo checkout (`IDX_POSTGRES_DSN`/`IDX_POSTGRES_TEST_DSN`/`IDX_EGRESS_LABEL`/`IDX_POSTGRES_PASSWORD`, all already-known local-only values, no new secrets created) so `--baseline`/`--local` and the integration test suite could run against the already-running shared `idx-postgres` Docker container. This file remains untracked and gitignored; it is not part of any commit.
- `docker compose up -d postgres` reported a container-name conflict because another worktree/session's compose project already owns the long-lived `idx-postgres` container on port 5433 (healthy, up 2+ days). Used the already-running container directly (`docker exec idx-postgres ...`) rather than starting a second one — this is the same shared local Postgres the DSN in `.env` already points at, so no schema/data mismatch risk.
- Ran the full `engine/tests/ -q` suite once as a scope check: all tests pass (exit 0); a pre-existing, already-diagnosed `1 snapshot failed. N snapshots passed.` syrupy report line appears, tracked separately in `STATE.md`'s Deferred Items as `indicators-golden-snapshot-failure` (already marked resolved/diagnosed before this plan started) — unrelated to this plan's files, out of scope per the Scope Boundary rule, not touched.
- Ran `engine/tests/ -q --run-integration` twice (once with only `IDX_POSTGRES_TEST_DSN` set, once with both DSNs set) against the shared local docker-compose Postgres to double-check no regression. Each run produced a different set of failures across `test_brief_load.py`, `test_indicators.py`, `test_journal_lock_retrofit.py`, `test_miscalibration.py`, `test_phase3_coverage.py`, `test_phase6_coverage.py`, `test_phase999_1_coverage.py`, and `test_settings.py` — none in `scripts/measure_wan_write.py` or its test file. Root-caused (not fixed, per Scope Boundary): `test_settings.py`'s failure was self-inflicted by exporting `IDX_POSTGRES_DSN`/`IDX_POSTGRES_TEST_DSN` as shell env vars for the manual verification run (pydantic-settings reads `os.environ` regardless of `_env_file=None`); the rest read from `IDX_POSTGRES_DSN`'s real `idx` database via a dedicated `live_conn` fixture that this plan's own `pg_conn`-based integration test never touches (`pg_conn` only ever targets the disposable `idx_test` database), and the differing failure sets between the two runs are consistent with either concurrent sibling worktree-agent activity on the one shared docker Postgres instance, or the already-documented calendar-oracle staleness now that real wall-clock time has passed the previously-loaded IHSG window. Logged in full in `.planning/phases/13-cloud-foundation-sizing-cas-spike/deferred-items.md`; not re-run further per the Scope Boundary rule ("do not re-run builds hoping they resolve themselves").

## User Setup Required

None — no external service configuration required. (No Neon project exists yet at this point in the phase; provisioning it is a separate task elsewhere in Phase 13.)

## Next Phase Readiness

- `scripts/measure_wan_write.py --warm` and `--cold` are ready to run the moment a Neon project and `IDX_NEON_DSN_POOLED` exist — no code changes needed, per the plan's explicit scope boundary ("no Neon project exists yet at this point in the phase").
- Plan 13-06 (or wherever the Neon cutover measurement lands) should run `--warm` immediately after provisioning, then wait `>= COLD_IDLE_MINUTES` (or use a real overnight gap) before `--cold`, and compare both against `WARM_BUDGET_SECONDS`/`COLD_BUDGET_SECONDS` — the harness already prints and logs `VERDICT: PASS`/`FAIL` for that comparison.
- The committed `13-wan-write-log.jsonl` currently holds only local evidence; future `--warm`/`--cold` runs append to the same file rather than replacing it, so the full local→warm→cold evidence trail accumulates in one place.

---
*Phase: 13-cloud-foundation-sizing-cas-spike*
*Completed: 2026-09-14*

## Self-Check: PASSED

- FOUND: `scripts/measure_wan_write.py`
- FOUND: `engine/tests/test_measure_wan_write.py`
- FOUND: `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-wan-write-log.jsonl`
- FOUND commit: `2cede5d`
- FOUND commit: `9560ce3`
- FOUND commit: `4db3183`
