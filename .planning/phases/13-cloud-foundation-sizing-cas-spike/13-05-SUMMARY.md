---
phase: 13-cloud-foundation-sizing-cas-spike
plan: 05
subsystem: infra
tags: [postgres, neon, pg_dump, pg_restore, launchd, cloud-migration]

# Dependency graph
requires:
  - phase: 13-01
    provides: scripts/migrate_to_neon.py (dump/restore/verify modes, -pooler. guard, typed Settings for both Neon DSNs)
  - phase: 13-03
    provides: scripts/measure_wan_write.py and the local WAN-write baseline (feeds 13-06's budget discussion alongside this plan's RTT numbers)
provides:
  - A live Neon Free Postgres project ("vinn", aws-us-west-2/Oregon) with local Postgres fully dumped, restored, and reconciled into it
  - A committed per-table row-count reconciliation proving CLOUD-05 (16/16 tables, 50014/50014 rows, zero MISMATCH)
  - The recorded aws-us-west-2 <-> us-west1 region pairing for Phase 14's Cloud Run deployment to inherit
  - The screener's universe-wide storage budget (Hybrid, ~150-200 MB of 500 MB) recorded against Neon Free's measured ceiling
  - A RUNBOOK Phase 13 Neon cutover section (DSN roles, re-run/rollback procedure)
  - A bug fix in scripts/migrate_to_neon.py (pg_restore now passes --dbname)
affects: [13-06, 14]

# Tech tracking
tech-stack:
  added: []
  patterns: ["pg_restore requires --dbname (bare db name only, never a full DSN) — it has no default PGDATABASE fallback the way pg_dump does"]

key-files:
  created:
    - .planning/phases/13-cloud-foundation-sizing-cas-spike/13-neon-reconciliation.txt
    - .planning/phases/13-cloud-foundation-sizing-cas-spike/13-NEON-SIZING.md
  modified:
    - scripts/migrate_to_neon.py
    - RUNBOOK.md
    - .planning/phases/13-cloud-foundation-sizing-cas-spike/deferred-items.md

key-decisions:
  - "Neon Free project 'vinn' provisioned in aws-us-west-2 (Oregon), paired with Cloud Run's future us-west1 (The Dalles, Oregon) for Phase 14 — Neon runs on AWS and Cloud Run's free tier is GCP-only, so metro proximity is the available proxy for 'same region'"
  - "Measured Jakarta-to-Neon connect RTT: 1.46-1.69s across 5 samples, median 1.50s — closes Assumption A1 empirically, well under the 2.0s flag threshold"
  - "IDX_POSTGRES_DSN deliberately left pointed at local Postgres — the DSN flip is plan 13-06's decision, not this one's"
  - "pg_restore's missing --dbname argument was a genuine blocking bug in scripts/migrate_to_neon.py (built in 13-01), not a plan deviation — fixed under Rule 1/3, preserving the password-never-in-argv guarantee"

requirements-completed: [CLOUD-05]

# Metrics
duration: ~30min active execution (plus an operator checkpoint pause for Neon console provisioning)
completed: 2026-09-15
---

# Phase 13 Plan 05: Neon Provisioning, Cutover, and Sizing Summary

**Local Postgres dumped and restored into a real Neon Free project in aws-us-west-2, proven by an independent per-table row-count diff (16/16 tables, 50,014 rows, zero MISMATCH) — not by pg_restore's exit code.**

## Performance

- **Duration:** ~30 min of active execution, plus an operator checkpoint pause (Neon console project creation + both DSNs into `.env`) between Task 1 and Task 2
- **Started:** 2026-09-15T03:08:01Z
- **Completed:** 2026-09-15T03:34:41Z
- **Tasks:** 3/3 completed
- **Files modified:** 5 (1 script fix, 2 new docs, 1 RUNBOOK edit, 1 deferred-items log)

## Accomplishments

- A real Neon Free Postgres project ("vinn") now exists in `aws-us-west-2`, with both `IDX_NEON_DSN_UNPOOLED` and `IDX_NEON_DSN_POOLED` loading through typed `Settings` from a gitignored, `chmod 600` `.env`.
- Local Postgres was dumped (1,467,468 bytes), restored into Neon, and independently reconciled: `OK: all 16 tables reconcile (50014 rows)`, zero `MISMATCH` — the CLOUD-05 proof.
- The nightly `com.idxresearch.dailyengine` launchd job was paused (`bootout`) before the dump and provably resumed (`bootstrap` + `print` resolving again) after reconciliation, with no run firing in between.
- The first real Jakarta-to-Oregon connect RTT numbers for this project are recorded: 1.46s-1.69s across 5 samples, median 1.50s — closing Assumption A1 (13-RESEARCH.md) empirically rather than by geographic inference.
- `13-NEON-SIZING.md` records the region pairing (`aws-us-west-2` / `us-west1`), measured sizing against the 0.5 GB Free ceiling (26 MB local / 19 MB Neon, 16/16 tables), the pre-decided Hybrid screener-storage budget (quoted verbatim from `REQUIREMENTS.md`, sized to ~150-200 MB), the Launch upgrade trigger (400 MB / 80 CU-h, not provisioned), the cutover record, and the rollback procedure.
- `RUNBOOK.md` gained a `## Phase 13 — Neon cutover` section (DSN roles, re-running the migration tool, launchd pause/resume, rollback).
- `IDX_POSTGRES_DSN` was verified unchanged (`127.0.0.1:5433`) throughout — local Postgres remains the engine's write target; the flip is plan 13-06's decision.

## Task Commits

1. **Task 1 (checkpoint:human-action): Operator creates the Neon Free project and supplies both DSNs** — no commit (operator-only console action + `.env` edit; `.env` is gitignored and stays untracked). Independently re-verified every acceptance criterion after the operator's "approved" signal: both DSN lines present, `-pooler.` only on the pooled line, `us-west-2.aws.neon.tech` in both, `.env` mode `600`, `IDX_POSTGRES_DSN` unchanged, both DSNs load through `load_settings()`, `.env` untracked by git.
2. **Bug fix (found during Task 2): pg_restore missing --dbname** - `f08947a` (fix)
3. **Task 2: Measure connect RTT, pause the nightly job, run the reconciled cutover** - `15477cd` (feat)
4. **Task 3: Write 13-NEON-SIZING.md and the RUNBOOK cutover/rollback section** - `8516a2f` (docs)

_No plan-metadata-only commit was needed beyond Task 3's `docs(13-05):` commit, which already carries both new/modified planning artifacts._

## Files Created/Modified

- `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-neon-reconciliation.txt` - three labelled blocks (`BEFORE RESTORE`, `AFTER RESTORE`, `CONNECT RTT`) plus a cutover timeline, Neon-side size measurement, and a deviation note
- `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-NEON-SIZING.md` - region record, measured sizing, screener budget, Launch trigger, cutover record, rollback
- `scripts/migrate_to_neon.py` - `restore_neon()` now passes `--dbname <bare db name>` to `pg_restore` (bug fix, see Deviations)
- `RUNBOOK.md` - new `## Phase 13 — Neon cutover` section after `## Phase 3 — the data plane`
- `.planning/phases/13-cloud-foundation-sizing-cas-spike/deferred-items.md` - appended two out-of-scope observations (local Postgres container was stopped at session start, fixed inline; `test_phase9_coverage.py` fails against a since-deleted `.planning/phases/09-analysis-pipeline/` directory, unrelated to this plan)

## Decisions Made

- Region pairing `aws-us-west-2` / `us-west1` recorded as Phase 14's inherited decision per D-03; Free was confirmed available in that region (Assumption A3 closed, no fallback to `aws-us-east-1` needed).
- `IDX_POSTGRES_DSN` intentionally left untouched — confirmed by acceptance criteria at both Task 1 and Task 2, and again in the final overall verification.
- The Neon-side database size (19 MB) is smaller than local (26 MB) purely from `pg_restore` rebuilding indexes without local's accumulated bloat — same 50,014 rows, documented in `13-NEON-SIZING.md` to avoid it reading as a discrepancy.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Local Postgres container was stopped, blocking Task 2's pre-cutover baseline**
- **Found during:** Task 2, Step 3 (pre-cutover `--verify-only` capture)
- **Issue:** `idx-postgres`'s docker container had exited 17 hours earlier (unrelated to this plan); `psql`/`pg_dump` against `127.0.0.1:5433` failed with connection refused.
- **Fix:** `docker start idx-postgres`, waited for the healthcheck to report `healthy`, confirmed with a direct `psql` connect.
- **Files modified:** none (runtime/environment state only)
- **Verification:** `docker inspect --format='{{.State.Health.Status}}' idx-postgres` returned `healthy`; subsequent `--verify-only` connected successfully.
- **Committed in:** n/a (no file changes)

**2. [Rule 1 - Bug] pg_restore was missing `--dbname`, causing every restore attempt to fail before connecting**
- **Found during:** Task 2, Step 4 (`--restore`)
- **Issue:** `scripts/migrate_to_neon.py`'s `restore_neon()` (built in plan 13-01) never passed `-d`/`--dbname` to `pg_restore`. Unlike `pg_dump`, `pg_restore` has no default "connect via `PGDATABASE`" mode — without `-d`/`-f` it refuses to connect at all: `pg_restore: error: one of -d/--dbname and -f/--file must be specified`. The first `--restore` attempt failed with this error; `--single-transaction --exit-on-error` meant nothing was ever written, so Neon stayed empty and safe (no partial-restore risk).
- **Fix:** Added `--dbname <bare database name pulled from pg_env>` to the `pg_restore` argument list — never a full DSN/conninfo string, so the password still only reaches `pg_restore` via `PGPASSWORD` in the environment, never argv.
- **Files modified:** `scripts/migrate_to_neon.py`
- **Verification:** `uv run python -m pytest engine/tests/test_migrate_to_neon.py -q` stayed green (10 passed, 1 skipped integration test), including `test_password_never_reaches_argv`. `--restore` was re-run and succeeded; `--verify-only` then proved `OK: all 16 tables reconcile (50014 rows)`.
- **Committed in:** `f08947a` (separate fix commit, ahead of the Task 2 feat commit)

---

**Total deviations:** 2 auto-fixed (1 blocking/environment, 1 bug in prior-plan code)
**Impact on plan:** Both were necessary to complete the cutover at all; neither changed the plan's scope, sequencing, or acceptance criteria. No architectural decisions were required (Rule 4 did not apply).

## Issues Encountered

- `uv run pytest` (the bare console script) fails with a shebang pointing at a stale pre-rename path (`.../GitHub/idx-research/.venv/bin/python`) — a leftover from the 2026-09-12 project rename to VINN. Worked around by using `uv run python -m pytest` instead, which resolves correctly. Not fixed here: it is a `.venv`/console-script artifact outside this plan's file scope (`scripts/migrate_to_neon.py`, the two new docs, `RUNBOOK.md`), and reinstalling the venv is a heavier operation than this plan's task boundaries justify. Logged for awareness; did not block any acceptance criterion since `uv run python -m pytest` and `uv run python scripts/migrate_to_neon.py ...` (both used throughout this plan) work correctly.
- `uv run pytest engine/tests/ -q` (the plan's own final `<verification>` item 7) surfaced 2 pre-existing failures in `engine/tests/test_phase9_coverage.py`, both `FileNotFoundError` against a `.planning/phases/09-analysis-pipeline/` directory that no longer exists on disk. Confirmed unrelated to any file this plan touches and predates this session (see `deferred-items.md` for full detail). Not fixed, per the Scope Boundary rule.

## User Setup Required

None further — Task 1's operator setup (Neon console project creation, both DSNs into `.env`) was completed and independently re-verified before Task 2 proceeded. No additional external configuration is required for this plan.

## Next Phase Readiness

- Plan 13-06 can now measure the WAN-write budget against the real Neon endpoint and decide whether to flip `IDX_POSTGRES_DSN`, using this plan's RTT samples (median 1.50s) and the Neon-side size measurement (19 MB) as inputs.
- Phase 14's Cloud Run deployment has an explicit, recorded region to target (`us-west1`) rather than re-deciding it.
- The screener phase (23) inherits a sized, budgeted storage decision (~150-200 MB of 500 MB) rather than needing to re-derive one.
- No blockers: local Postgres remains fully functional and is the live write target; Neon is a proven, reconciled read-capable replica as of this cutover, ready for 13-06's WAN-budget decision.

---
*Phase: 13-cloud-foundation-sizing-cas-spike*
*Completed: 2026-09-15*

## Self-Check: PASSED

All created files confirmed present on disk (`13-neon-reconciliation.txt`, `13-NEON-SIZING.md`, `13-05-SUMMARY.md`, `scripts/migrate_to_neon.py`, `RUNBOOK.md`, `deferred-items.md`). All three task commit hashes (`f08947a`, `15477cd`, `8516a2f`) confirmed present in `git log --oneline --all`.
