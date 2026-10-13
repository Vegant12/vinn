---
gsd_state_version: 1.0
milestone: v2.0
milestone_name: Cloud, Technical Depth & Idea Generation
status: executing
stopped_at: Completed 26-05-PLAN.md
last_updated: "2026-10-13T03:24:56.398Z"
last_activity: 2026-10-13
progress:
  total_phases: 15
  completed_phases: 13
  total_plans: 140
  completed_plans: 137
  percent: 98
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-08-05)

**Core value:** Never lose a thesis or the reasoning behind it — every position has a written, falsifiable rationale in git, and every rated call is logged so decision quality becomes measurable rather than remembered.
**Current focus:** Phase 26 — mobile-push-delivery

## Current Position

Phase: 26 (mobile-push-delivery) — EXECUTING
Plan: 4 of 8
Status: Ready to execute
Last activity: 2026-10-13

Blocker for CLOUD-07 (new finding, supersedes 14-09's "baseline unhealthy" framing): the ihsg
debug session was resolved by developer decision, but `launchctl print gui/$(id -u)/com.idxresearch.dailyengine`
reports the job is not loaded at all under this account, and no matching plist exists anywhere on
the Mac. This explains why ledger/run_log.jsonl has had zero rows since 2026-09-22 -- the pipeline
isn't firing, not merely failing. Needs launchd re-registration/diagnosis before 14-10 can be retried.

Progress: [████████░░] 80%

## Performance Metrics

**Velocity:**

- Total plans completed: 192
- Average duration: —
- Total execution time: 0.0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 01 | 11 | - | - |
| 02 | 7 | - | - |
| 07 | 6 | - | - |
| 08 | 10 | - | - |
| 09 | 14 | - | - |
| 999.1 | 7 | - | - |
| 10 | 3 | - | - |
| 11 | 4 | - | - |
| 12 | 4 | - | - |
| 15 | 5 | - | - |
| 16 | 13 | - | - |
| 17 | 4 | - | - |
| 18 | 8 | - | - |
| 19 | 7 | - | - |
| 20 | 9 | - | - |
| 21 | 12 | - | - |
| 22 | 16 | - | - |
| 24 | 15 | - | - |
| 25 | 11 | - | - |

**Recent Trend:**

- Last 5 plans: —
- Trend: —

*Updated after each plan completion*
| Phase 01 P10 | 35min | 3 tasks | 4 files |
| Phase 01 P11 | 12min | 3 tasks | 5 files |
| Phase 10 P01 | 2min | 2 tasks | 2 files |
| Phase 10 P02 | 3min | 2 tasks | 1 files |
| Phase 12 P04 | 25min | 3 tasks | 4 files |
| Phase 13 P05 | 30min | 3 tasks | 5 files |
| Phase 13 P06 | 55min | 3 tasks | 5 files |
| Phase 17 P01 | 20min | 2 tasks | 7 files |
| Phase 17 P02 | 15min | 2 tasks | 4 files |
| Phase 17 P03 | 40min | 3 tasks | 40 files |
| Phase 18 P01 | 15min | 2 tasks | 8 files |
| Phase 18 P02 | 15min | 2 tasks | 7 files |
| Phase 18 P03 | 20min | 2 tasks | 6 files |
| Phase 18 P04 | 25min | 2 tasks | 7 files |
| Phase 18 P05 | 8min | 2 tasks | 2 files |
| Phase 18 P06 | 10min | 2 tasks | 5 files |
| Phase 18 P07 | 25min | 2 tasks | 4 files |
| Phase 18 P08 | operator-gated | 2 tasks | 1 files |
| Phase 19 P01 | 10min | 2 tasks | 6 files |
| Phase 19 P02 | 15min | 2 tasks | 5 files |
| Phase 19 P03 | 8min | 2 tasks | 5 files |
| Phase 19 P04 | 15min | 2 tasks | 8 files |
| Phase 19 P05 | 15min | 2 tasks | 9 files |
| Phase 19 P06 | 15min | 2 tasks | 2 files |
| Phase 20 P01 | 15min | 2 tasks | 7 files |
| Phase 20 P02 | 12min | 2 tasks | 2 files |
| Phase 20 P03 | 15min | 2 tasks | 3 files |
| Phase 20 P04 | 12min | 2 tasks | 2 files |
| Phase 20 P05 | 10min | 2 tasks | 2 files |
| Phase 20 P06 | 15min | 2 tasks | 2 files |
| Phase 20 P07 | 10min | 2 tasks | 2 files |
| Phase 20 P08 | 15min | 2 tasks | 2 files |
| Phase 23 P11 | 20min | 2 tasks | 11 files |
| Phase 23 P12 | 20min | 2 tasks | 9 files |
| Phase 23 P13 | 20min | 2 tasks | 3 files |
| Phase 23 P14 | 10min | 2 tasks | 2 files |
| Phase 23 P15 | 20min | 2 tasks | 6 files |
| Phase 23 P16 | 10min | 2 tasks | 6 files |
| Phase 24 P12 | ~60min | 3 tasks | 12 files |
| Phase 24 P13 | 20min | 2 tasks | 3 files |
| Phase 24 P14 | 5min | 2 tasks | 2 files |
| Phase 24 P15 | 5min | 2 tasks | 2 files |
| Phase 25 P01 | 25min | 2 tasks | 3 files |
| Phase 25 P02 | 20min | 2 tasks | 2 files |
| Phase 25 P03 | 15min | 2 tasks | 4 files |
| Phase 25 P04 | 20min | 2 tasks | 4 files |
| Phase 25 P06 | 20min | 3 tasks | 5 files |
| Phase 25 P07 | ~45min | 2 tasks | 1 files |
| Phase 25 P08 | 10min | 2 tasks | 5 files |
| Phase 25 P09 | 15m | 2 tasks | 6 files |
**Per-Plan Metrics:**

| Plan | Duration | Tasks | Files |
|------|----------|-------|-------|
| Phase 25 P10 | 15min | 2 tasks | 5 files |
| Phase 26 P01 | 20min | 2 tasks | 4 files |
| Phase 26 P02 | 15min | 3 tasks | 9 files |
| Phase 26 P04 | 15min | 3 tasks | 9 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- [Roadmap v2.0]: 11 phases (13-23) derived from the 74 v2.0 requirements, following the ordering all four research files converged on rather than a feature-group-convenience grouping — the GraphQL CAS spike (Phase 13) is first and non-parallelizable, the Mac split-brain fix (Phase 15) lands before idx-journal's Cloud Run cutover (Phase 16), idx-data (Phase 14) ships before idx-journal, TA-01/TA-24 (confirmed-date pivots, walk-forward golden tests) are settled as Phase 20's first success criterion before Tier 1 ships, A2 integration (Phase 21) precedes the screener (Phase 23), and concentration-cap removal/reflection agent/backlog seeds (Phases 17-19) are called out as zero-dependency parallel-track work.

- [Roadmap]: Build order restructured away from the blueprint's M0–M6 list — mechanical prediction grading pulled forward, repo-visibility CI check moved to the front, trigger engine decoupled from the journal service.
- [Roadmap]: The deterministic daily brief (Phases 6–7) is treated as the true MVP; the MCP layer and LLM tier are additive and cannot block core value.
- [Roadmap]: Phase 8 (MCP services) runs in parallel with Phases 6–7, because the trigger engine reads position files from a shallow git clone (TRIG-05).
- [Research]: Plain PostgreSQL, not TimescaleDB — no permanent free tier, and the dataset does not need hypertables.
- [Research]: Journal writes via GitHub GraphQL `createCommitOnBranch` with `expectedHeadOid`, not a local clone plus lock. No production prior art — this design is invented, not adopted.
- [Phase 01]: D-06 resolved: all five per-position valuation/level fields (fair_value, fv_method, buy_zone, stop, targets) are null for BBCA/BBRI/CBDK -- operator had no levels in mind, null recorded honestly rather than invented
- [Phase 01]: first_covered on positions/*.md means research/coverage-start date, not purchase date -- plan 01-11 must interpret made_at/ref_price accordingly
- [Phase 01]: BBRI/CBDK invalidators kept unquantified (NIM 'meaningfully', net gearing 'materially') by explicit operator choice, not tightened despite RESEARCH Pitfall 5 flag
- [Phase 01]: ref_price used exactly as looked up (BBCA 8050, BBRI 2880, CBDK 5350) -- operator confirmed no rights issue (HMETD) occurred for any of the three names since first_covered
- [Phase 01]: CI tests job given fetch-depth: 0 -- shallow checkout could not resolve thesis_hash_commit, an ancestor commit, causing git show/rev-parse to fail only in CI
- [Phase 10]: Accept the 68.25% quiet-day rate as-is; no recalibration attempted (all three invalidation triggers unfired as of 2026-09-02)
- [Phase 17]: 2026-10-02 -- the 68.25% quiet-day rate is annotated PRE-REMOVAL (RISK-10). It is trigger-only (engine/triggers/replay.py, trigger_count == 0) so retiring the single-position/sector/top-5 caps does not change it; not re-measured (D-02). Brief-level is_quiet is expected to rise now the grandfathered WARNs are gone. 05-CALIBRATION.md is absent from the tree (removed a1cdad7; content at 01a94b3), so this line plus ci.yml and test_trigger_replay.py carry D-01's annotation.
- [Phase 10]: Phase 9 sequencing bypass named plainly in a new dated 05-CALIBRATION.md section rather than softened or hidden
- [Phase 10]: Operator approved the TRIG-06 re-sign-off text unchanged (verbatim response: 'approved'); Task 2's no-op branch applied, no file edits made
- [Phase quick-260903-ejy]: launchd EnvironmentVariables PATH gains a third install-time token, __UV_BIN_DIR__ (derived via dirname $(which uv), never hand-typed), fixing silent automated-commit failures caused by launchd's minimal default PATH not resolving bare uv in pre-commit hooks
- [Phase quick-260904-d60]: daily_engine launchd fire moved from 17:15 WIB to a provisional 20:00 WIB after two consecutive real overnight SKIPPED runs (2026-09-02, 2026-09-03) confirmed IDX's IHSG chart endpoint publishes with a ~1-day lag; watchdog cutoff moved with it (18:35 -> 21:20 WIB) to avoid a false OPS-04 alert every weekday; operator must still run sudo pmset repeat wakeorpoweron MTWRF 19:55:00 (interactive password required, cannot be automated)
- [Phase quick-260909-ubs]: 20:00 WIB alone still missed the chart on its first real test (2026-09-09: SKIPPED at 20:00, chart available by 21:47) -- rather than guess a fourth fixed time, added a second launchd fire at 22:00 WIB as a same-evening fallback. This required a real code change first: `run_date` had no already-done guard, so a second same-day fire would have re-committed the brief and re-sent the DELIV-01 notification. Added `skip_if_complete` (default False, resolved True only for a single non-dry-run date equal to today with no --force) that exits before any network call on a date whose run_log row is already status=OK; SKIPPED/PARTIAL/FAILED rows still retry in full (that retry is the self-heal the fallback exists for). Watchdog cutoff moved again (21:20 -> 23:20 WIB) to sit after the later fire. Residual risk named plainly in RUNBOOK: nothing keeps the Mac awake between 20:00 and 22:00 if it re-sleeps (each launchd fire's caffeinate only covers its own invocation) -- not yet closed.
- [Phase quick-260910-tb3]: The 2026-09-10 20:00 WIB fire was the first full OK-day chain to complete end-to-end (commit c04ed0d, decisions: 4, status: OK), but daily_engine.err.log ended with "notify: `alerter` not found" and ack_at stayed null -- the DELIV-01 banner never displayed on an ACTION REQUIRED day. Second instance of the same launchd-minimal-PATH root cause __UV_BIN_DIR__ was added for (260903-ejy): `alerter` lives at /opt/homebrew/bin/alerter and is invoked by bare name via subprocess.run in scripts/notify_daily.py, which was absent from the plist's PATH string. Appended /opt/homebrew/bin as a literal path (not a new install-time token) immediately after __UV_BIN_DIR__; documented in RUNBOOK Phase 11 and Phase 7 known-limits sections; live agent reinstalled and alerter resolution proved via `env -i PATH="<corrected>" which alerter` -> /opt/homebrew/bin/alerter. The DELIV-01 re-fire and the human Acknowledge-banner click are explicitly NOT done by this task -- left as the orchestrator's next deliberate follow-up before Phase 11 plan 11-04 Task 2's observation is complete.
- [Phase 12]: [Phase 12-04]: D-02 gates upsert_run_row's committed/commit_sha carry-forward on row.status != FAILED rather than reconciling status upward to PARTIAL -- a FAILED rerun's row now honestly reports committed=False/commit_sha=None even though the earlier commit still exists in git log, and alert_gate.py's ALERT_STATUSES still fires on FAILED regardless
- [Phase 12]: [Phase 12-04]: D-03 adds the FAILED-implies-not-committed invariant to RunLogRow._coherent as well as the upsert_run_row call-site gate -- confirmed live that pydantic v2's model_copy(update=...) does not re-run validators, so the schema invariant alone would not have caught the original bug at the call site; it is defence-in-depth for every other RunLogRow constructor path
- [Phase 13]: [Phase 13-05]: Neon Free project 'vinn' provisioned in aws-us-west-2, paired with Cloud Run's future us-west1 for Phase 14; measured Jakarta-to-Neon RTT median 1.50s closes Assumption A1; IDX_POSTGRES_DSN deliberately left local, the flip is plan 13-06's decision
- [Phase 13]: [Phase 13-05]: pg_restore's missing --dbname argument in scripts/migrate_to_neon.py (built in 13-01) was a genuine blocking bug, not a plan deviation -- fixed by passing the bare database name only, preserving the password-never-in-argv guarantee
- [Phase 13]: [Phase 13-06]: Operator selected adopt-and-flip -- adopted the measured 60s/90s/900s WAN-write budget as CLOUD-04's agreed ceiling and flipped IDX_POSTGRES_DSN to the live Neon pooled endpoint; the Mac's ETL and daily engine now write over WAN
- [Phase 13]: [Phase 13-06]: The 2026-09-15 forced nightly run returned SKIPPED for a pre-existing, unrelated calendar-staleness reason (not a budget failure); the most recent OK row (2026-09-10, 348.4s, pre-flip local DSN) was used as the whole-run reference and labelled explicitly as pre-flip -- no post-flip OK run has yet been observed, recorded as an open item rather than glossed over
- [Phase 13]: [Phase 13-06]: Fixed docker-compose.yml's project-name mismatch (broke docker compose ps after the idx-research -> VINN directory rename) via a top-level name: key in the compose file itself, not a .env variable, because engine/config.py's Settings(extra=forbid) rejects any non-IDX_-prefixed .env key
- [Phase 17]: Retired check ids kept as history: DDL unchanged, RISK_RULESET_VER 2.0.0
- [Phase 18]: Missing commit on local clone disambiguated via git cat-file so resolve_citation can return unverifiable
- [Phase 18]: Draft lesson status derived from IPS floor in code; existing lessons superseded, never deleted
- [Phase 18]: write_lessons re-derives floor/banner/citations at verified head; get_lessons omits citations
- [Phase 18]: reflect is a non-pipeline agent; AgentId/ANALYST_IDS/_AGENT_IDS unchanged
- [Phase 18]: reflect launched via existing dispatch.build_argv; no-prose runs write in-process without model spend
- [Phase 19]: Manual KPI ledger separate from ACCESS-06; cumulative YTD rejected at schema (D-01, D-03)
- [Phase 19]: RATIO_ENGINE_VER 1.1.0; _q ratio rows skipped on --periods-filtered runs
- [Phase 19]: get_manual_kpis allowlisted for A4 alone; idx-data surface is 16 tools
- [Phase 20]: A1: weekly/monthly period closes on last Mon-Fri weekday <= as_of (period_close_date); pending operator confirmation in 20-09
- [Phase 20]: 20-05: CRASH_FLOOR -0.50 for weekly/monthly replay; PANI is discriminating fixture
- [Phase 20]: ta_pivots written via per-ticker delete+upsert_many in one transaction; pivots_as_of single as-of reader; daily wiring deferred to Phase 21
- [Phase 20]: TA-23 gate: payload + {ta_engine_ver, engine_ver} snapshots; ENGINE_VER coupled to force TA decision
- [Phase 20]: A1 approved by operator (option-a): period closed iff last Mon-Fri weekday <= as_of
- [Phase 21]: 21-11: BRK-09 re-arm (REARM_MARGIN_ATR 0.5 ASSUMED) + BRK-10 same-bar collapse; TA_ENGINE_VER 1.1.1
- [Phase 23]: D-23-18: confirmed divergence live 10/4/3 bars after confirmation (ASSUMED, pending 23-14)
- [Phase 23]: D-23-19..21 (ASSUMED): CFL-04 developing-only with Tier 3 floor 1.0; CFL-05 live 10/4/3 bars with close-back check; TA_ENGINE_VER 1.4.1
- [Phase 23]: 23-14: operator approve-all; D-23-18..21 and remaining ASSUMED items APPROVED; live re-stamp deferred
- [Phase 24]: TA_ENGINE_VER 1.6.0 (minor: Setup.zone_distance_ratio_reason added) rather than 1.5.1; D-24-18 recorded
- [Phase 24]: D-24-18 approved; Sign-off 24-14 approve-all at TA_ENGINE_VER 1.6.0; re-stamp now via 24-15
- [Phase 25]: D-25-03/06/09: TA catalog is single home of citeable TA rows; TA findings prefixed 'TA '; zones ranked R/S/C
- [Phase 25]: D-25-07/08/10: A2 caps single-home tunable; status inflation adopted, number-equality rule not; TA findings A2-only
- [Phase 25]: D-25-01: TA evidence computed on demand in idx-data tools, nothing persisted
- [Phase 25]: D-25-02: stale/no-data TA maps to explicit null-envelope gap, never raises
- [Phase 25]: D-25-04: TA numeric equality exact Decimal; zero tolerance for TA citations
- [Phase 25]: A6: A2 calls get_technical_setup daily always; weekly/monthly only if a trigger needs it; get_technical_levels only for uncovered zones
- [Phase 25]: D-25-05 dispatch half: post-A2 check fails closed, flags and excludes A2 from R3
- [Phase 25]: D-25-11: pivot refresh ordering pinned; no-ingest gap flagged not fixed
- [Phase 25]: WR-03: compute ValueError/StalePivots = data gap; catalog-build ValueError = engine defect (CATALOG-ERROR / ToolError), never data=None
- [Phase 26]: D-04: CI list-only token keyed on client_id, hashed, ci_gate opt-in default off; A6 proven in-process
- [Phase 26]: idx-journal-ro omits write tools by construction; allowlist generated from code with drift test
- [Phase 26]: PHONE_PUSH_QUIET_DAYS=False default; phone push on action days and PARTIAL/FAILED only (operator confirms in Plan 08)

### Pending Todos

[From .planning/todos/pending/ — ideas captured during sessions]

**Phase 17 follow-ups (operator decision required; NOT done by Phase 17):**

- Thesis bodies `positions/BBCA.md:77`, `positions/BBRI.md:74`, `positions/CBDK.md:78` still say the freeze is in effect under IPS.md's Grandfathered Breaches. They are operator-authored, git-authoritative theses, so editing them is a thesis change: either leave as historical text or add a dated operator line noting the 2026-10-02 removal.
- `position_cap_pct` is now a dead required field (`engine/schema/position.py:55`, `engine/schema/watchlist.py`, `mcp_servers/idx_journal/tools/writes.py:117`, all positions, ~15 fixtures). Removing or making it optional is a schema change outside RISK-07..12.
- Cloud Run `idx-data` and `idx-journal` still run pre-Phase-17 code until redeployed (`scripts/deploy_cloud_run.py`). Remote `read_policy` still advertises `grandfathered-breaches` and will fail to read the moved file; `get_risk_report` is unaffected (str-typed). Redeploy is an operator action.
- `05-CALIBRATION.md` was not restored (removed in a1cdad7; content at 01a94b3). Restore under `.planning/milestones/v1.0-research/` only if the operator wants D-01's in-place annotation literally.
- Brief-level quiet rate (`BriefInputs.is_quiet`) is expected to rise now the grandfathered WARNs no longer fire; the 68.25% figure is trigger-only. Measuring the brief-level rate is a new measurement, not requested by RISK-10.

### Blockers/Concerns

**All v1.0 blockers are resolved** — Spikes 1/2/3 closed in Phases 2 and 9, IND-05's replay gate is CI-enforced on every push, TRIG-06 accepted as-is by dated operator sign-off 2026-09-02. Carried forward for v2.0:

- **Journal CAS loses its filesystem.** Moving `idx-journal` to Cloud Run removes the local clone and `flock` that Phase 8's compare-and-swap is built on. The replacement is the GitHub GraphQL `createCommitOnBranch` + `expectedHeadOid` design this project already specified in v1.0 and shelved — but that design has **no production prior art** and was never built. **Phase 13 spikes this first, non-parallelizable**, with the fallback (write path stays local, reads go cloud) already decided in advance — see `REQUIREMENTS.md`'s Operator Decisions table.
- **The Mac's own commit paths bypass CAS today.** `daily_engine.py`'s `_commit_brief`/`_persist_run_log`/`_write_graded` and `record_override.py` hold only the advisory flock, never `write_with_cas` — harmless while every writer shares one filesystem, a real split-brain bug once `idx-journal` writes remotely. **Phase 15 must land before Phase 16's cutover**, not after.
- **Cloudflare egress must not regress.** Phase 2's spike passed 1250/1250 only from the operator's residential IP. ETL deliberately stays on the Mac for this reason (out of scope, per `REQUIREMENTS.md`). No v2.0 phase proposes moving a fetch path to Cloud Run.
- **Neon Free is 0.5 GB.** The live database measures 26 MB (corrected from the stale ~135 MB/1.1M-row projection). **Phase 13** sizes and provisions Neon against this real baseline, including a budgeted decision on the screener's future universe-wide storage approach; Neon Launch (~$1–6/mo) is the documented fallback and fits the $50 budget.
- **`nothing_qualified` is a gate, not a metric.** The screener (**Phase 23**) must be able to return zero ideas. If the circuit breaker never fires in a realistic multi-week trial, the threshold is wrong — instrumented from the first run, not retrospectively; an empirical per-ticker compute-cost spike gates the cadence design first.
- **`ENGINE_VER` discipline holds across the TA work (Phase 20).** A third version stamp, `TA_ENGINE_VER`, ships sibling to `ENGINE_VER`/`RATIO_ENGINE_VER`. TA-01/TA-24 (confirmed-date pivots, walk-forward golden tests) are settled before Tier 1 ships so no later tier inherits a repainting bug.
- **Concentration-cap removal touches shipped, tested code (Phase 17).** RISK-01 and RISK-04 have passing test suites and calibration history built on them. Removing them is a deletion with blast radius into `05-CALIBRATION.md`'s quiet-day rate, the daily brief's risk section, and `policy/IPS.md` — the calibration re-check, defensive-rendering audit and policy rewrite must land in the same change as the code deletion, not staged after. **Landed 2026-10-02 (Phase 17-03):** code deletion, IPS rewrite, test archive and the pre-removal annotation shipped in one commit.

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 260902-j5z | Fix engine/etl/ihsg.py stale Cloudflare assumption: swap default fetcher from HttpxFetcher to CurlCffiFetcher, correct docstring | 2026-09-02 | 7c30849 | [260902-j5z-fix-engine-etl-ihsg-py-stale-cloudflare-](./quick/260902-j5z-fix-engine-etl-ihsg-py-stale-cloudflare-/) |
| 260903-ejy | Fix launchd PATH so uv resolves in scheduled pre-commit hooks: add __UV_BIN_DIR__ token + EnvironmentVariables dict to plist template, update RUNBOOK install sed and README | 2026-09-03 | 1c1e52c, 1bec549 | [260903-ejy-fix-launchd-path-uv-not-resolvable-in-sc](./quick/260903-ejy-fix-launchd-path-uv-not-resolvable-in-sc/) |
| 260904-d60 | Push daily_engine launchd fire time from 17:15 WIB to a provisional 20:00 WIB (IHSG chart publish lag confirmed on 2 consecutive nights); realign watchdog cutoff to 21:20 WIB and every dependent doc; reinstall live agent | 2026-09-04 | 03fc0f7, 3a5239f | [260904-d60-push-daily-engine-launchd-fire-time-from](./quick/260904-d60-push-daily-engine-launchd-fire-time-from/) |
| 260909-ubs | Add fallback launchd fire at 22:00 WIB alongside 20:00 (chart still not ready at 20:00 on first real test); added run_date's skip_if_complete guard so the second fire can't re-commit a brief or re-send DELIV-01's notification on an already-OK day; watchdog cutoff realigned to 23:20 WIB; live agent reinstalled with 10 calendar-interval entries | 2026-09-09 | 3570a22, 86db5c9 | [260909-ubs-add-fallback-launchd-fire-time-at-22-00-](./quick/260909-ubs-add-fallback-launchd-fire-time-at-22-00-/) |
| 260910-tb3 | Fix launchd plist PATH so alerter resolves (2026-09-10's first full OK-day chain silently never showed the DELIV-01 banner on an ACTION REQUIRED day): add /opt/homebrew/bin after __UV_BIN_DIR__ in EnvironmentVariables PATH, second instance of the 260903-ejy root cause; document in RUNBOOK Phase 11/Phase 7 known-limits; live agent reinstalled and alerter resolution proved under the corrected PATH | 2026-09-10 | 81bd398, d304202 | [260910-tb3-fix-launchd-plist-path-add-opt-homebrew-](./quick/260910-tb3-fix-launchd-plist-path-add-opt-homebrew-/) |
| 260912-eoi | Rename project from "IDX Research System"/idx-research to VINN: pyproject.toml name + uv.lock regenerated, RUNBOOK.md gh commands updated, display name in CLAUDE.md/PROJECT.md/ROADMAP.md/research-SUMMARY.md, GitHub repo renamed Vegant12/idx-research -> Vegant12/vinn with local remote updated. mcp_servers/idx_data/idx_journal, .mcp.json, the live launchd label, and IDX_RESEARCH_BLUEPRINT.md deliberately left unchanged (operator decision -- "idx" names the exchange domain, not the project brand) | 2026-09-12 | 451e646 | [260912-eoi-rename-the-project-from-idx-research-sys](./quick/260912-eoi-rename-the-project-from-idx-research-sys/) |
| 261005-h0j | Save Pluang Agentic Trading MCP vs VINN capability investigation to .planning/research/PLUANG-MCP.md (docs only): Pluang is a broker connector, not a research source — no flow/value/frequency/filings/XBRL/flags, OHLC not rights-adjusted, fundamentals YTD-as-quarter; use it read-only at the decision edge for live quote, order book, daily ARA/ARB band, fees. Raised: stale ARB regime (flat 15% implied), idx-data as_of stuck at 2026-09-10 | 2026-10-05 | 4c4ac12 | [261005-h0j-save-pluang-mcp-vs-vinn-capability-resea](./quick/261005-h0j-save-pluang-mcp-vs-vinn-capability-resea/) |

## Deferred Items

Items acknowledged and deferred at v1.0 milestone close on 2026-09-12 (see `.planning/v1.0-MILESTONE-AUDIT.md` for full detail; pre-close `audit-open` scan showed 13 open items after the `indicators-golden-snapshot-failure` debug session was marked resolved in this pass):

| Category | Item | Status | Deferred At |
|----------|------|--------|-------------|
| uat_gap | Phase 06 06-HUMAN-UAT.md | diagnosed, 0 pending scenarios; substantively superseded by Phase 10/11/12 fixes (calendar backfill, adj_factor) | 2026-09-12 |
| uat_gap | Phase 11 11-HUMAN-UAT.md | partial — DELIV-02 (quiet-day push) and DELIV-03 (deep-link visual confirmation) not yet observed; needs a real quiet trading day, not more engineering | 2026-09-12 |
| verification_gap | Phase 06 06-VERIFICATION.md | human_needed — its LEDGER-04 verdict is stale (superseded by 12-VERIFICATION.md, which independently re-ran the test live: 34/34 passed) | 2026-09-12 |
| verification_gap | Phase 11 11-VERIFICATION.md | human_needed — same DELIV-02/03 root cause as the UAT gap above | 2026-09-12 |
| verification_gap (process) | Phases 04, 05 have no VERIFICATION.md at all | orphaned per milestone audit; strong secondary evidence (UAT/REVIEW/passing tests, independently confirmed live-wired by the integration checker), low risk | 2026-09-12 |
| integration | scripts/build_ledger.py writes ledger/predictions.jsonl with no journal_lock | one-shot manual bootstrap CLI, not in any automated path; low practical risk | 2026-09-12 |
| tool false-positive | audit-open flags 5 quick-task dirs "missing" SUMMARY.md | scanner looks for a bare `SUMMARY.md`; actual files are `<slug>-SUMMARY.md` (naming-convention mismatch in the tool, not incomplete work — all 5 have real commits, see Quick Tasks Completed table above) | 2026-09-12 |
| tool false-positive | audit-open flags `.planning/debug/knowledge-base.md` as an open debug session ("unknown" status) | it's the resolved-sessions index file itself, not a session; directory-walk false positive | 2026-09-12 |
| seed (backlog) | SEED-001, SEED-002, SEED-003 | dormant, intentionally deferred to next milestone's backlog review | 2026-09-12 |

## Session Continuity

Last session: 2026-10-13T03:24:56.387Z
Stopped at: Completed 26-05-PLAN.md
Resume file: None

Next action: on the Mac, diagnose/re-register `com.idxresearch.dailyengine` (RUNBOOK Phase 7 alert
steps), let it fire unattended, confirm a weekday OK row lands in ledger/run_log.jsonl dated on or
after 2026-09-24, then resume 14-10 at Task 1.
