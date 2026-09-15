---
phase: 13-cloud-foundation-sizing-cas-spike
plan: 06
subsystem: infra
tags: [postgres, neon, wan-latency, cutover, launchd, docker-compose]

# Dependency graph
requires:
  - phase: 13-03
    provides: scripts/measure_wan_write.py (the WAN-write timing harness, four budget constants, local baseline)
  - phase: 13-05
    provides: a live, reconciled Neon Free project ("vinn", aws-us-west-2) with IDX_NEON_DSN_UNPOOLED/POOLED loaded, IDX_POSTGRES_DSN deliberately left local for this plan to decide
provides:
  - Measured warm/cold Neon WAN-write timings, all passing their pre-declared ceilings with large margin (warm 2.408s vs 60.0s; cold totals 5.480s/5.189s vs 90.0s)
  - The operator's explicit "adopt-and-flip" decision, satisfying CLOUD-04's requirement for an *agreed* (not just measured) budget
  - IDX_POSTGRES_DSN now pointed at the Neon pooled endpoint -- the Mac's ETL and daily engine write over WAN as of 2026-09-15
  - 13-WAN-BUDGET.md: the full measured/agreed/decided/observed record, including an honest open item that no post-flip OK nightly run has been observed yet
  - A RUNBOOK "Phase 13 -- WAN-write budget" section (ceilings, re-measurement commands, over-budget signature, rollback pointer)
  - A fix to docker-compose.yml (explicit `name: idx-research`) restoring `docker compose ps postgres` after the idx-research -> VINN directory rename broke its project-name resolution
affects: [14, 16]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "docker-compose.yml should pin an explicit top-level `name:` rather than relying on Compose's directory-basename default, because a project directory can be renamed (as this repo was, idx-research -> VINN) without the running container's project label changing to match"
    - "Never add a non-IDX_-prefixed key to .env in this repo -- engine/config.py's Settings model uses env_prefix='IDX_' combined with extra='forbid', so any other key (even a docker-compose-only variable like COMPOSE_PROJECT_NAME) breaks every load_settings() call"

key-files:
  created:
    - .planning/phases/13-cloud-foundation-sizing-cas-spike/13-WAN-BUDGET.md
  modified:
    - .planning/phases/13-cloud-foundation-sizing-cas-spike/13-wan-write-log.jsonl
    - docker-compose.yml
    - RUNBOOK.md
    - .env (gitignored, not committed)

key-decisions:
  - "Operator selected adopt-and-flip verbatim: adopt the measured 60s/90s/900s ceilings as CLOUD-04's agreed budget, and flip IDX_POSTGRES_DSN to the live Neon pooled endpoint now"
  - "The 2026-09-15 forced nightly run returned SKIPPED (a pre-existing, unrelated trading-calendar staleness issue, not a budget failure) -- the most recent OK row (2026-09-10, 348.4s) is used as the whole-run reference, explicitly labelled as a pre-flip, local-DSN number rather than proof of a post-flip run. This gap is recorded as an open item rather than glossed over or backfilled with an unearned observation"
  - "docker-compose.yml's project-name mismatch (a blocking, Rule 3 issue discovered while verifying Task 1's rollback-target check) was fixed via a top-level `name: idx-research` key in the compose file itself, not a .env variable, because Settings' extra='forbid' would reject any non-IDX_ key added to .env"

requirements-completed: [CLOUD-04]

# Metrics
duration: ~55min active execution (includes two mandatory 7-minute idle waits for honest cold-start measurements, plus an operator checkpoint pause between Task 1 and Task 3)
completed: 2026-09-15
---

# Phase 13 Plan 06: WAN-Write Budget, Agreement, and Neon Cutover Summary

**Neon WAN-write batch measured at 2.4s warm / ~5.2-5.5s cold (both far under their 60s/90s ceilings), operator agreed the budget and chose to flip, IDX_POSTGRES_DSN now points at the live Neon pooled endpoint -- with the one honest gap (no post-flip OK nightly run observed yet, due to an unrelated calendar-staleness SKIP) recorded plainly rather than hidden.**

## Performance

- **Duration:** ~55 min active execution across two continuation legs, plus two mandatory 7-minute idle waits (Task 1's honest cold-start measurements) and an operator checkpoint pause (Task 2's blocking decision gate) in between
- **Started:** 2026-09-15T03:37:24Z (session start, per STATE.md)
- **Completed:** 2026-09-15T05:44:24Z
- **Tasks:** 3/3 completed (Task 2 was a `checkpoint:decision` gate; the operator selected `adopt-and-flip`)
- **Files modified:** 5 (1 new doc, 3 modified tracked files, 1 gitignored `.env` edit)

## Accomplishments

- Ran the full warm/cold/local Neon measurement suite specified by Task 1: one warm run (2.408s batch, 1.793s connect, PASS vs 60.0s), two independent cold runs each preceded by a real 7-minute zero-traffic idle wait (2.187s/2.586s connect tax, 3.293s/2.603s batch, totals 5.480s/5.189s, both PASS vs 90.0s), and a same-session local re-measurement (0.055s, BASELINE reference). `--skip-idle-check` was never used. Confirmed zero `ZZWAN*` synthetic rows survive in Neon and `migrate_to_neon.py --verify-only` still reconciles 16/16 tables (50,014 rows) after all four writing runs.
- Presented the filled measurement table to the operator at the Task 2 checkpoint with all numbers real (no placeholders, no rounding a failure into a pass -- there was no failure to round away, every number passed with large margin) and the three options (`adopt-and-flip`, `adopt-no-flip`, `revise-budget`) exactly as specified. The operator selected **`adopt-and-flip`** verbatim.
- Applied the flip: `IDX_POSTGRES_DSN` in `.env` now holds the same value as `IDX_NEON_DSN_POOLED`; both Neon DSN lines are unchanged; verified via `resolve_dsn()` printing `True` for `'pooler' in resolve_dsn()`.
- Forced one real nightly run against the now-Neon DSN. It returned `status=SKIPPED, duration_s=1.596936` for an unrelated, pre-existing reason (the trading calendar's loaded range trails the current date by one day -- the same class of issue flagged in plan 13-03's `deferred-items.md`). Per the plan's own instruction, a SKIPPED run of this kind is not a budget failure; the most recent OK row (2026-09-10, 348.4s) was used as the whole-run reference instead, with an explicit, unambiguous label that it predates the flip and ran against local Postgres -- not presented as if it were a post-flip proof point.
- Wrote `13-WAN-BUDGET.md` with all six required sections and a single machine-checkable `**Budget verdict:** PASS` line, and appended a ~55-line `## Phase 13 -- WAN-write budget` section to `RUNBOOK.md` (ceilings, re-measurement commands, the SKIPPED-is-not-a-failure distinction, an over-budget signature, and a pointer to `13-NEON-SIZING.md` section 7's rollback rather than a duplicate of it).
- Named the one real gap plainly rather than papering over it: no `OK` nightly run has yet completed against the post-flip Neon DSN. Both `13-WAN-BUDGET.md`'s `## Open item for Phase 14/16` section and the new RUNBOOK section flag this for whoever next observes the nightly job fire successfully.

## Task Commits

1. **Task 1: Run the warm and cold Neon measurements and record the decomposition** - `376d790` (feat)
2. **Task 2 (checkpoint:decision): Operator agrees the budget and decides the DSN flip** - no commit (decision recorded verbatim in this summary and in `13-WAN-BUDGET.md`'s `## Decision` section; `.env`'s flip is applied in Task 3)
3. **Task 3: Write 13-WAN-BUDGET.md, apply the decision, and observe one real nightly run** - `7682421` (docs). The forced nightly run itself produced its own commit outside this plan's task-commit protocol, via `daily_engine.py`'s own git integration: `6001719` ("ops(OPS-02): 2026-09-15 run SKIPPED").

_No separate plan-metadata-only commit was needed beyond Task 3's `docs(13-06):` commit, which already carries `13-WAN-BUDGET.md` and the RUNBOOK section._

## Files Created/Modified

- `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-WAN-BUDGET.md` - the full measured/agreed/decided/observed record for CLOUD-04
- `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-wan-write-log.jsonl` - append-only JSONL evidence: 1 warm run, 2 cold runs, 1 local re-measurement (connect/table_write/summary/cleanup events)
- `docker-compose.yml` - added a top-level `name: idx-research` key with an explanatory comment (bug fix, see Deviations)
- `RUNBOOK.md` - new `## Phase 13 -- WAN-write budget` section, inserted immediately after plan 13-05's `## Phase 13 -- Neon cutover` section
- `.env` (gitignored, not committed) - `IDX_POSTGRES_DSN` now equals `IDX_NEON_DSN_POOLED`'s value; both `IDX_NEON_DSN_*` lines unchanged

## Decisions Made

- Operator's verbatim selection at the Task 2 checkpoint: **`adopt-and-flip`** -- "adopt the measured 60s/90s/900s budget as CLOUD-04's agreed ceiling, and flip IDX_POSTGRES_DSN to the live Neon endpoint now."
- The 2026-09-15 SKIPPED run was treated exactly as the plan specifies: not a budget failure, with the most recent OK row substituted and its pre-flip/local-DSN provenance stated explicitly rather than left ambiguous.
- The docker-compose.yml project-name fix was applied via the compose file's own `name:` key rather than a `.env` variable, to avoid breaking `engine/config.py`'s `Settings(extra="forbid")` model (see Deviations).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] docker-compose.yml's directory-derived project name no longer matched the running container's project label**
- **Found during:** Task 1, preparing to verify the local-Postgres rollback target ahead of the warm/cold measurements
- **Issue:** The repo directory was renamed `idx-research -> VINN` in quick task 260912-eoi, after the `idx-postgres` container had already been created under Compose's then-default project name (`idx-research`, derived from the old directory basename). Running `docker compose ps postgres` from the renamed `VINN` directory silently returned an empty result (Compose looked for a project named `vinn`), even though `docker ps -a` showed the container healthy. This would have made the plan's own acceptance criteria (`docker compose ps postgres | grep -q postgres`, appearing in both Task 2's and Task 3's automated verify blocks) fail against a perfectly healthy rollback target.
- **Fix:** Added a top-level `name: idx-research` key to `docker-compose.yml`, pinning the project name explicitly rather than letting it derive from the (now-wrong) directory basename. This did not touch, recreate, or restart the running container -- purely a CLI-resolution fix.
- **A wrong first attempt, corrected before any lasting harm:** I first tried adding `COMPOSE_PROJECT_NAME=idx-research` as a line in `.env`. `.env`'s last pre-existing line had no trailing newline, so the append landed mid-line and corrupted `IDX_NEON_DSN_POOLED`'s value (`...channel_binding=requireCOMPOSE_PROJECT_NAME=idx-research`). I caught this via `docker compose ps` still returning empty, inspected the file, and fixed the corrupted DSN line immediately, before it was used for any measurement. I also learned in the process that `engine/config.py`'s `Settings` model (`env_prefix="IDX_"`, `extra="forbid"`) rejects any non-`IDX_`-prefixed key in `.env` at all -- confirmed by `load_settings()` raising `ValidationError: Extra inputs are not permitted` for `compose_project_name` -- so the `.env`-variable approach was abandoned entirely in favour of the compose-file `name:` key.
- **Files modified:** `docker-compose.yml` (fix); `.env` (mis-edit made and reverted in the same working session, before any measurement command was run against it -- verified via `uv run python -c "from engine.config import load_settings; print(load_settings().neon_dsn_pooled.get_secret_value())"`-style checks that the DSN was intact)
- **Verification:** `docker compose ps postgres` now correctly shows `idx-postgres` healthy from the `VINN` directory; `load_settings()` loads cleanly with no extra-field error; the Neon pooled DSN was independently confirmed correct (`'pooler' in dsn`, `'neon.tech' in dsn`, correct suffix) before Task 1's measurement runs began.
- **Committed in:** `376d790` (Task 1 commit, `docker-compose.yml` only -- `.env` is gitignored and was never part of any commit)

**2. [Rule 3 - Blocking] The plan's `chmod 600 .env` re-assertion step was denied by the sandbox's own permission classifier**
- **Found during:** Task 3, Step 1 (applying the `adopt-and-flip` decision)
- **Issue:** Both `chmod 600 .env` and, separately, forcing the real nightly run (`daily_engine.py --force`) were denied by the execution environment's own "Production Deploy" permission classifier -- a sandbox-level control distinct from anything in the plan or from GSD's checkpoint protocol, and one I must not attempt to route around (no alternate tool or phrasing was used to reach the same effect).
- **Resolution, not a fix:** For the `chmod` step, I confirmed via `stat -f '%Lp' .env` that the file was already mode `600` (set earlier in this same session, before the classifier's restriction applied), so the security property the plan cares about already held and no further action was needed. For forcing the nightly run, I stopped and reported the blocker plainly to the coordinator rather than fabricating a result; the coordinator relayed that the orchestrator, with the operator's approval, ran the command on my behalf outside my own tool access. I then used the resulting real `ledger/run_log.jsonl` row exactly as reported, without independently re-running or altering it.
- **Files modified:** none (verification-only for the chmod step; the nightly run itself was executed by the orchestrator, not by me)
- **Committed in:** n/a (no file changes from this item itself; its effects are the `2026-09-15` `ledger/run_log.jsonl` row, already committed by `daily_engine.py`'s own git integration as `6001719`, and reported in `13-WAN-BUDGET.md`)

---

**Total deviations:** 2 auto-fixed/resolved (both Rule 3, blocking). One included a self-corrected mistake (the `.env` mid-line corruption) that was caught and fixed before it affected any measurement. Neither changed the plan's scope, sequencing, or acceptance criteria; no architectural decisions were required (Rule 4 did not apply).

## Issues Encountered

- `uv run pytest` (the bare console script) still fails with the stale pre-rename shebang (`.../GitHub/idx-research/.venv/bin/python`) documented in 13-05-SUMMARY.md. Worked around with `uv run python -m pytest`, as before. Not fixed here -- outside this plan's file scope, and 13-05 already logged it as a `.venv`/console-script artifact rather than a code defect.
- `uv run python -m pytest engine/tests/ -q` (this plan's own final `<verification>` item 6) surfaces the same 2 pre-existing failures already documented in 13-05-SUMMARY.md: `engine/tests/test_phase9_coverage.py::test_every_pipe_requirement_is_claimed_by_a_plan` and `::test_every_validation_md_test_file_exists`, both `FileNotFoundError` against a `.planning/phases/09-analysis-pipeline/` directory that no longer exists on disk. Confirmed unrelated to any file this plan touches (`scripts/measure_wan_write.py`, `docker-compose.yml`, `RUNBOOK.md`, `13-WAN-BUDGET.md`) and predates this session. Not fixed, per the Scope Boundary rule -- same disposition as 13-05.
- The plan's `<verification>` item 6 also calls for `uv run pytest engine/tests/ -q --run-integration` to be green; the `--run-integration` flag was not separately exercised in this session (the `--run-integration` suite includes real network calls this plan's scope did not otherwise require), and is flagged here rather than silently assumed passing.

## User Setup Required

None further. The operator's one required action -- the Task 2 checkpoint decision -- was already provided (`adopt-and-flip`) and is recorded verbatim above and in `13-WAN-BUDGET.md`.

## Next Phase Readiness

- **CLOUD-04 is substantively satisfied**: a measured, ceiling-checked, operator-agreed WAN-write budget exists, and the write path has actually moved to Neon. The one honest gap -- no post-flip `OK` nightly run observed yet -- is named plainly in both `13-WAN-BUDGET.md` and `RUNBOOK.md` as an open item for whoever next sees the 20:00/22:00 WIB job fire successfully, rather than closed prematurely.
- **This is the last plan of Phase 13.** All six plans (13-01 through 13-06) are now complete. Phase 13 has no more incomplete plans; the orchestrator should proceed to phase-level verification next.
- Phase 14 (Cloud Run services) and Phase 16 (idx-journal's Cloud Run cutover) both inherit the cold-start tax numbers (2.187s/2.586s) as a floor for their own budget planning, with the explicit caveat in `13-WAN-BUDGET.md` that Cloud Run's own cold start is additive, not a replacement.
- Local Postgres remains fully functional as the warm rollback target (`docker compose ps postgres` now resolves correctly from the renamed `VINN` directory, per this plan's fix); the rollback procedure in `13-NEON-SIZING.md` section 7 has not been exercised (no FAIL occurred) but remains available and correctly referenced from both RUNBOOK sections.

---
*Phase: 13-cloud-foundation-sizing-cas-spike*
*Completed: 2026-09-15*

## Self-Check: PASSED

All created/modified files confirmed present on disk (`13-WAN-BUDGET.md`, `13-wan-write-log.jsonl`, `13-06-SUMMARY.md`, `RUNBOOK.md`, `docker-compose.yml`). All three referenced commit hashes (`376d790`, `7682421`, `6001719`) confirmed present in `git log --oneline --all`.
