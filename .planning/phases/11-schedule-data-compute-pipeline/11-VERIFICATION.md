---
phase: 11-schedule-data-compute-pipeline
verified: 2026-09-10T21:49:00+07:00
status: human_needed
score: 8/9 requirements verified live; 2/9 (DELIV-02, DELIV-03) not fully closed by live observation
overrides_applied: 0
---

# Phase 11: Schedule the Data & Compute Pipeline — Verification Report

**Phase Goal:** The daily pipeline is unattended end to end — ingestion and compute run on the
same schedule as decide/persist/notify, not just the second half.
**Verified:** 2026-09-10T21:49:00+07:00
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths (ROADMAP Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | A single scheduled invocation runs the full chain (`ihsg`→`ohlcv_flow`/`ticker_flags`/`announcements`/`reconcile`→`adjust`→`indicators`→triggers/risk/brief), each step's failure surfaced through the existing run-log/alert machinery | ✓ VERIFIED | Code: `scripts/daily_engine.py` `DATA_STEPS` tuple (order `ohlcv_flow, ticker_flags, announcements, reconcile, adjust, indicators`), `ihsg` pre-gate via `_data_step_ihsg` before `is_trading_day`. Live: `etl_run_log` rows for all six sources dated 2026-09-10 (`11-OPS-RECORD.md` "etl_run_log after the observed run"), all in one `daily_engine.py --date 2026-09-10` process (`started_at`/`finished_at` in `ledger/run_log.jsonl`). |
| 2 | Calendar oracle and `ohlcv` stay within one trading day of each other; `ohlcv.adj_factor` non-NULL for every row a level trigger reads | ✓ VERIFIED | `11-OPS-RECORD.md` Gap closure table: trading days after `ohlcv` max = 0 (PASS), `ohlcv.adj_factor` NULL count = 0 (PASS), proven by the step-4 SQL specified in plan 11-04 and re-confirmed after the 2026-09-10 scheduled run's own `adjust` step (7,220 rows). |
| 3 | `high_52w`/`low_52w` non-NULL for every ticker-date the 52-week window should cover, once the oracle is current | ✓ VERIFIED (warm-up exception) | `11-OPS-RECORD.md`: 1,220 remaining NULLs confirmed by per-ticker breakdown to be exactly five tickers' first ~244 trading days (2021-12-01 to 2022-11-28) — a genuine warm-up prefix with no 52-week history available, not a computation gap. Unchanged in count across two consecutive measurements. |
| 4 | A full unattended run is observed reaching the push/notify step for real, at least once, closing OPS-04/DELIV-01..04's "never observed in production" gap | ⚠️ PARTIAL | OPS-04, DELIV-01, DELIV-04 and the *mechanism* of DELIV-03 were genuinely observed live and are independently corroborated (see below). **DELIV-02 (the quiet-day push) was never observed** — 2026-09-10 was an action day (4 decisions), and no quiet trading day occurred during the nine-day observation window. DELIV-03's file-open was exercised at the code-path level (the ack only lands after the `opener()` call) but the operator did not independently confirm the file visibly opened. Both gaps are self-declared in `11-OPS-RECORD.md`'s own verdict table (`NOT OBSERVED` / `PASS (mechanism exercised, visible-open not independently confirmed)`), and 11-04-SUMMARY.md's `requirements-completed` frontmatter itself omits DELIV-02 and DELIV-03 — the plan does not claim to have closed them. |

**Score:** 3/4 truths fully verified; 1/4 partially verified (criterion 4 — 2 of its named requirements not fully closed by live observation)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `scripts/daily_engine.py` | in-process ETL/compute half wired via `step()`, `DATA_STEPS`, resilient trading-day gate | ✓ VERIFIED | 1191 lines. `ingest: bool = False` param, `_resolve_ingest`, `BooleanOptionalAction`, `except calendar.CalendarRangeError`, `_finish_without_brief`, `oracle_refreshed` all present exactly as specified. `DATA_STEPS` tuple confirmed in exact documented order. |
| `engine/tests/test_daily_pipeline_steps.py` | unit proof of ordering, isolation, gate branches | ✓ VERIFIED | 362 lines, all tests pass (`uv run pytest` green). |
| `infra/schema.sql` | `etl_run_log.source` comment names `adjust`/`indicators` | ✓ VERIFIED | Comment updated as specified. |
| `engine/brief/gaps.py` | `FEED_TO_NAMESPACES["adjust"] == ("ohlcv",)`, `["reconcile"] == ()` | ✓ VERIFIED | Confirmed via direct Python import; matches plan spec exactly. |
| `engine/tests/test_brief_gaps.py` | tests pinning D-05/D-06 semantics | ✓ VERIFIED | All tests pass. |
| `scripts/catchup_phase11.py` | one-time historical catch-up orchestrator, `CATCHUP_STAGES` | ✓ VERIFIED | 838 lines. `CATCHUP_STAGES` present; stages `ihsg, ohlcv_flow, ticker_flags, announcements, adjust, indicators` in order (per test suite). |
| `engine/tests/test_catchup_phase11.py` | unit proof of gap-range resolution, stage ordering, dry-run plan | ✓ VERIFIED | 339 lines, all tests pass. |
| `RUNBOOK.md` | Phase 11 operator procedure + handover note | ✓ VERIFIED | Contains `## Phase 11 — closing the historical gap`, `### Known limits (Phase 11)`, `### Phase 11 handover — what a normal evening now looks like`, correctly updated for the 20:00/22:00 schedule that superseded the original 17:15 plan. |
| `.planning/phases/11-schedule-data-compute-pipeline/11-OPS-RECORD.md` | observed evidence for gap closure, launchd firing, push, notification ack | ✓ VERIFIED | All five sections present, no placeholder text, nine-row requirement verdict table, cites real command output, run-log fields, commit SHAs. Independently spot-checked: commit SHAs (`c04ed0d`, `96b7be5`, `4356f76`, `81bd398`, `3570a22`, `86db5c9`, `03fc0f7`) all exist in `git log` with matching messages and timestamps; `ledger/run_log.jsonl` rows for 2026-09-03/09/10 match the record verbatim; `.planning/STATE.md` decision log entries for all five quick-fix IDs corroborate the narrative independently. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `scripts/daily_engine.py` | `engine.etl.ihsg.top_up` | pre-gate `step()` call | ✓ WIRED | `_data_step_ihsg` called before `is_trading_day`; live `etl_run_log` row `ihsg \| chart:2026-09-10 \| OK \| 21`. |
| `scripts/daily_engine.py` | `engine.compute.adjust.write_adj_factors` | `DATA_STEPS` runner via `run_log.run(source='adjust')` | ✓ WIRED | Live row `adjust \| 2026-09-10 \| OK \| 7220`. |
| `scripts/daily_engine.py` | `engine.compute.indicators.write_indicators` | `DATA_STEPS` runner via `run_log.run(source='indicators')` | ✓ WIRED | Live row `indicators \| 2026-09-10 \| OK \| 7`. |
| `engine/brief/gaps.py` | `engine/brief/load.py::load_stale_feeds` | `FEED_TO_NAMESPACES` lookup | ✓ WIRED | Confirmed by import + unit tests; `_SOURCE_MATCHERS` correctly left untouched (fallback `_match_exact_day` applies). |
| `engine/brief/gaps.py` | `engine/checks/alert_gate.py` | `GapReport.blocking` → `blocking_gap` → `alert_reasons` | ✓ WIRED | Unit-tested; live 2026-09-10 run had `blocking_gap: false` (no fired trigger hit a stale namespace that day). |
| `.planning/.../11-OPS-RECORD.md` | `ledger/run_log.jsonl` | recorded row quoted verbatim | ✓ WIRED | Independently re-read `ledger/run_log.jsonl` — matches the record's quoted `ack_at` and `status` exactly. |

### Data-Flow Trace (Level 4)

Not applicable in the conventional sense — this phase's "data flow" is the ETL→compute→brief
pipeline itself, and Level 4 was effectively performed by the live production run: real IDX/KSEI
data flowed through `ohlcv_flow`→`adjust`→`indicators`→triggers→brief with non-synthetic values
(7,220 `adj_factor` rows recomputed, 4 real trigger decisions rendered in the 2026-09-10 brief,
`reports/daily/2026-09-10.md` present at 5,047 bytes). This is materially stronger evidence than
a static trace would provide.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full unit test suite (non-integration) | `uv run pytest -q -m "not integration"` | All tests pass except one pre-existing, unrelated snapshot warning (syrupy plugin summary; exit code 0, not a Phase 11 regression) | ✓ PASS |
| `ruff` clean on all Phase 11 files | `uv run ruff check scripts/daily_engine.py scripts/catchup_phase11.py engine/brief/gaps.py ...` | All checks passed | ✓ PASS |
| `FEED_TO_NAMESPACES` values | `python -c "from engine.brief.gaps import FEED_TO_NAMESPACES as F; ..."` | `('ohlcv',) () ('indicators',)` | ✓ PASS |
| Commit SHAs cited in OPS-RECORD exist | `git show --no-patch <sha>` × 7 | All resolve with matching subject/timestamp | ✓ PASS |
| `ledger/run_log.jsonl` matches OPS-RECORD claims | direct read | `ack_at`, `status`, `commit_sha` for 2026-09-10 match verbatim | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|---|---|---|---|---|
| OPS-01 | 11-01, 11-04 | Deterministic pipeline runs automatically after close on every trading day | ✓ SATISFIED | Live unattended fire 2026-09-10, all six DATA_STEPS ran in one process; three prior real fires also observed (some SKIPPED correctly, some crashed and were caught by the watchdog). |
| OPS-04 | 11-04 | External dead-man's switch alerts on absence of a successful run | ✓ SATISFIED | `daily-watchdog.yml` fired `completed failure` on three real unplanned nights (2026-09-04, 09-07, 09-08) when the local DB was down — validated by genuine failure, not a synthetic test. |
| DATA-06 | 11-01, 11-03 | Adjustment factors computed and stored by this system | ✓ SATISFIED | `ohlcv.adj_factor` NULL count = 0, confirmed by SQL against the live DB both after catch-up and after the scheduled run. |
| DATA-07 | 11-01, 11-02, 11-03 | Adjusted series correct across corporate actions | ✓ SATISFIED | Same evidence as DATA-06; `adjust` before `indicators` ordering enforced by test and by `AdjustmentError`'s NULL-guard contract. |
| IND-06 | 11-01, 11-03 | Rolling windows count trading days from the calendar oracle | ✓ SATISFIED | `high_52w`/`low_52w` NULL count reduced to a confirmed warm-up-only set (1,220 rows = 5 tickers' first ~244 days), stable across two measurements. |
| DELIV-01 | 11-04 | One consolidated push per day, never one per trigger | ✓ SATISFIED | Exactly one banner fired for 2026-09-10 (`IDX Brief 2026-09-10 — ACTION REQUIRED (4)`), matching the action-day `compose()` branch. |
| DELIV-02 | 11-04 | Quiet-day push is self-contained, requires no tap to read | ✗ NOT OBSERVED LIVE | No quiet trading day occurred during the nine-day observation window; 2026-09-10 (the only fully-successful fire) was an action day. Code path exists and is covered by pre-existing unit tests (`engine/tests/test_notify_daily.py`), not exercised live in this phase. Self-declared in `11-OPS-RECORD.md` and omitted from `11-04-SUMMARY.md`'s `requirements-completed`. |
| DELIV-03 | 11-04 | Action-day push is short and deep-links to the full report | ⚠️ PARTIAL | Message content confirmed short and correct. The deep-link `opener()` call is in the code path that must execute before an ack can be recorded (indirect evidence), but the operator did not independently confirm the linked file visibly opened. Also omitted from `11-04-SUMMARY.md`'s `requirements-completed`. |
| DELIV-04 | 11-04 | Action day requires acknowledgement, making read-rate measurable | ✓ SATISFIED | `ledger/run_log.jsonl`'s 2026-09-10 row: `ack_at: "2026-09-10T21:15:21.192333+07:00"`, commit `4356f76 ack(DELIV-04): ...` confirmed on `origin/main`. |

**Orphaned requirements check:** REQUIREMENTS.md maps exactly these 9 IDs to Phase 11 (lines 333-386); all 9 are claimed across the four plans' frontmatter (11-01: OPS-01/DATA-06/DATA-07/IND-06; 11-02: OPS-01/DATA-07; 11-03: DATA-06/DATA-07/IND-06; 11-04: OPS-01/OPS-04/DELIV-01..04). No orphans.

### Anti-Patterns Found

None blocking. `grep` for TODO/FIXME/PLACEHOLDER across all Phase 11 production files returned
nothing. `ruff check` clean on every modified file.

### Advisory: Code Review Findings (11-REVIEW.md, non-blocking)

Two high-severity findings from the independent code review are recorded here for visibility, per
the review's own disposition (deliberately not fixed in this phase, flagged for a follow-up cycle):

1. **Cross-ticker gap contamination** — `_data_step_adjust`/`_data_step_indicators` write one
   `etl_run_log` row per *day* covering the whole tracked universe. If one ticker's recompute
   fails, every other ticker's brief that day inherits a spurious `DEGRADED ohlcv.*` note and any
   fired trigger on an unrelated, successfully-adjusted ticker gets wrongly refused as BLOCKING.
   This does not contradict any must-have this phase declared (the stated truth — "a failed
   recompute produces a BLOCKING gap on a fired trigger" — is technically satisfied, just more
   broadly than intended), but it is a real correctness gap in BRIEF-09's per-ticker isolation
   guarantee and should be prioritized for a dedicated fix.
2. **`ihsg.backfill()`'s pacing still under-paces** (0.5-1.5s vs. the CLAUDE.md-mandated 2-5s)
   against a confirmed Cloudflare-gated endpoint — a direct CLAUDE.md §3.1 violation, independently
   flagged by 6 of 8 review angles.

Three medium-severity findings (`skip_if_complete` trusts the local row not the remote push;
catch-up's `adjust`/`indicators` stages write no `etl_run_log` row so are not resumable the way
every other stage is; `_stage_indicators` can silently report "OK, 0 rows" for an inverted range)
are also recorded but do not block any must-have this phase declared.

None of these findings were must-haves of any Phase 11 plan and none contradict a ROADMAP success
criterion, so they do not change this report's status — they are carried forward as known
technical debt exactly as `11-REVIEW.md` intends.

### Human Verification Required

### 1. Observe a live quiet-day notification (DELIV-02)

**Test:** Let the scheduled job fire naturally on the next trading day that produces zero
decisions (a quiet day — no triggers fired, nothing to review).
**Expected:** Exactly one banner appears, self-contained and readable without tapping, matching
`notify_daily.py::compose()`'s quiet-day template — and no `ack_at` requirement (quiet days don't
require acknowledgement per DELIV-04's own scope).
**Why human:** This cannot be scheduled or simulated per D-07 / this plan's own Task 2 rules — a
manual invocation for a test date would poison the `(source, run_key)` resumability gate and is
explicitly disallowed. It requires waiting for a real quiet trading day to occur naturally.

### 2. Confirm the deep-link visibly opens the brief (DELIV-03)

**Test:** On the next action-day fire, click the notification banner (not just Acknowledge) and
confirm `reports/daily/<date>.md` visibly opens in a viewer/editor window.
**Expected:** The file opens and is readable, confirming `opener(notification.open_url)`'s
`open(1)` call produces a real, visible result rather than just executing without error.
**Why human:** Requires visual confirmation on the operator's own machine; the code path executing
is necessary but not sufficient evidence that a window actually appeared.

### Gaps Summary

Phase 11's core engineering goal — wiring the ETL/compute half into the same scheduled process as
decide/persist/notify — is genuinely, verifiably done, at both the code level (all artifacts exist,
are substantive, are wired, and pass their tests) and the production level (a real unattended
`launchd` fire on 2026-09-10 ran the full six-source chain, committed and pushed a brief, and
produced a real human-acknowledged notification). The five production defects found and fixed
along the way are exactly the kind of evidence this Escalation-Gate-style phase was designed to
surface, and they are documented honestly rather than smoothed over.

The one open item is narrower than "gaps_found": two of the nine declared requirements — DELIV-02
(quiet-day push) and, to a lesser extent, DELIV-03 (visible deep-link confirmation) — were not
closed by live observation during this phase's nine-day window, for a reason outside anyone's
control (no quiet trading day occurred). The phase's own artifacts (`11-OPS-RECORD.md`,
`11-04-SUMMARY.md`) already self-report this honestly rather than claiming a false PASS, which is
exactly the behavior this verification process wants to see. This is not a code defect to fix — it
is a live-observation opportunity still pending, hence `human_needed` rather than `gaps_found`.

---

*Verified: 2026-09-10T21:49:00+07:00*
*Verifier: Claude (gsd-verifier)*
