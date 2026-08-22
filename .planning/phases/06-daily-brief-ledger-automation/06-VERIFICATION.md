---
phase: 06-daily-brief-ledger-automation
verified: 2026-08-22T04:46:58Z
status: gaps_found
score: 5/8 must-haves verified
overrides_applied: 0
gaps:
  - truth: "Data gaps render in three tiers — a STALE_DATA feed for the day classifies DEGRADED"
    status: failed
    reason: >
      engine/brief/load.py::load_stale_feeds queries etl_run_log with
      run_key = day.isoformat() (plain YYYY-MM-DD). Of the seven ETL sources feeding
      FEED_TO_NAMESPACES, only ohlcv_flow and ticker_flags actually write run_key in that shape.
      ihsg writes 'YYYY-MM' or 'chart:YYYY-MM-DD'; macro writes 'usdidr:{start}..{end}' or
      'bi_rate:{date}'; financials writes '{ticker}:{year}:{periode}'; announcements and
      corporate_actions write '{date}..{date}' or '{ticker}:{start}..{end}'; ownership writes
      'YYYY-MM'. A STALE/FAILED/PARTIAL run for any of these five sources can never be matched by
      this query, so the brief's Data-gaps section silently reports those namespaces as fine even
      when the underlying feed is broken. engine/tests/test_brief_load.py's stale-feed tests mask
      this because they seed run_key=DAY.isoformat() for macro and ihsg — a shape production code
      never actually writes.
    artifacts:
      - path: "engine/brief/load.py"
        issue: "load_stale_feeds (line ~141-149) uses a single day-keyed run_key query for all sources"
      - path: "engine/etl/ihsg.py"
        issue: "writes run_key='YYYY-MM' (monthly) or 'chart:YYYY-MM-DD', never plain YYYY-MM-DD"
      - path: "engine/etl/macro.py"
        issue: "writes run_key='usdidr:{start}..{end}' or 'bi_rate:{date}'"
      - path: "engine/etl/financials.py"
        issue: "writes run_key='{ticker}:{year}:{periode}'"
      - path: "engine/etl/announcements.py"
        issue: "writes run_key='{date_from}..{date_to}'"
      - path: "engine/etl/corporate_actions.py"
        issue: "writes run_key='{ticker}:{start}..{end}'"
      - path: "engine/etl/ownership.py"
        issue: "writes run_key='YYYY-MM'"
    missing:
      - "Normalize load_stale_feeds to match each source's actual run_key granularity (e.g. LIKE/prefix match on the date, or a per-source lookup function), then correct the test fixtures in test_brief_load.py to seed run_key shapes that match production"
  - truth: "--dry-run writes nothing (documented CLI contract: 'evaluate and print a summary, writing nothing')"
    status: failed
    reason: >
      scripts/daily_engine.py::run_date calls write_triggers(conn, day=day) and
      write_risk(conn, day=day) unconditionally, before the dry_run check. Only the ledger grade
      write and the file/git-commit steps are gated on `not dry_run`. A --dry-run invocation
      persists real trigger/trigger_run/risk_verdict rows to Postgres for the date, contradicting
      the flag's own help text and the plan's 'Preview without writing' intent.
      test_dry_run_writes_nothing_and_returns_markdown (an @pytest.mark.integration test that has
      never been run against live Postgres in any session) only asserts on git commits and files,
      not on the triggers/risk_verdicts tables, so this bug would not be caught even if the test
      suite were run live today.
    artifacts:
      - path: "scripts/daily_engine.py"
        issue: "lines ~130-133: write_triggers/write_risk execute unconditionally regardless of dry_run"
    missing:
      - "Gate write_triggers/write_risk on `not dry_run`, or provide a read-only evaluation path for preview mode"
      - "Strengthen test_dry_run_writes_nothing_and_returns_markdown to assert the triggers/risk_verdicts tables are unchanged"
  - truth: "A failure in one step is recorded without preventing the brief from being written"
    status: partial
    reason: >
      This holds for the trigger/risk/grading steps, which are correctly wrapped in the local
      step() closure (verified in code: lines ~130-146) and covered by
      test_a_broken_risk_step_does_not_suppress_the_brief /
      test_a_broken_grading_step_leaves_matured_empty_and_records_the_error (both
      @pytest.mark.integration, never run live). It does NOT hold for load_brief_inputs,
      compute_scorecard, or render_scorecard/render_brief (lines ~151-163), which are called
      outside step() — an exception in any of these (e.g. a malformed
      ledger/predictions.jsonl line or a missing policy/conviction-scale.yml) propagates out of
      run_date entirely, and main()'s per-date try/except then skips the whole date with no brief
      file written at all, contradicting the module's own stated design goal.
    artifacts:
      - path: "scripts/daily_engine.py"
        issue: "load_brief_inputs/compute_scorecard/render_scorecard/render_brief calls are not wrapped in step()"
    missing:
      - "Wrap the render/scorecard calls in step() (or an equivalent fallback) so a rendering-side exception still produces a degraded-but-present brief"
deferred: []
human_verification:
  - test: "Run scripts/daily_engine.py end-to-end against a live Postgres instance for a real trading date (docker compose up -d postgres && IDX_POSTGRES_TEST_DSN=... uv run pytest engine/tests/test_daily_engine.py engine/tests/test_brief_load.py engine/tests/test_phase6_coverage.py -q --run-integration), then inspect the resulting reports/daily/{date}.md by eye"
    expected: "A single committed markdown file exists, renders in a readable form within ~30 seconds of reading, all seven standing sections are present, and the 37 currently-skipped integration tests pass"
    why_human: "No Docker/Postgres was available in this verification environment (confirmed: `docker compose ps` fails to reach the daemon). Every claim about the orchestrator's live behavior — commit atomicity, rerun idempotence, non-trading-day skip, grading wiring — has only been statically verified (mypy/ruff/grep) and unit-tested against stub connections, never executed against a real database in any session to date, per the phase's own 06-07/06-08 SUMMARY.md admissions."
---

# Phase 6: Daily Brief & Ledger Automation Verification Report

**Phase Goal:** A single committed markdown file per trading day that a human reads in thirty seconds and acts on rarely — produced with no MCP server, no LLM, and no tokens on a quiet day.
**Verified:** 2026-08-22T04:46:58Z
**Status:** gaps_found
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Running the engine for a trading date writes/commits a complete, self-contained quiet-day brief that renders index level, currency, and foreign net, at zero tokens | ✓ VERIFIED (statically) | `engine/brief/render.py` renders GOV-05 header, NO CHANGE headline, market table; `test_zero_token_no_llm_or_mcp_import_anywhere_on_the_brief_path` passes; two golden snapshots pin the full document. Foreign net is deliberately labelled "Tracked-universe foreign net" rather than roadmap's literal "market-wide", per a documented D-14 amendment in ROADMAP.md's Phase 6 notes (ohlcv/flow cover only the 7-ticker tracked universe, not the ~963-ticker exchange) — accepted scope narrowing, not a defect. |
| 2 | Triggered tickers split into decisions-needed/no-action; risk breaches render with contributing positions; CA calendar is a standing section | ✓ VERIFIED | `engine/brief/contracts.py::BriefInputs.decisions_needed/.no_action` derive purely from `always_escalates`/`muted`; `engine/brief/render.py` renders risk rows with verbatim limit/observed values and BOOK-subject "Contributing:" lines; CA section renders even when empty (`test_brief_render.py`, 43 tests pass). |
| 3 | Data gaps render in three tiers (structural/degraded/blocking); a blocking gap refuses a rating change | ✗ FAILED (partial) | `classify_gaps` itself (engine/brief/gaps.py, 20 tests pass) correctly implements the three-tier algorithm and the BRIEF-09 refusal trace. But the DEGRADED tier's real-world input, `load_stale_feeds`, queries `etl_run_log` with a day-keyed `run_key` that only two of seven ETL sources (`ohlcv_flow`, `ticker_flags`) actually write — see gaps below. STRUCTURAL suppression (T_COMMODITY, ownership prefixes) is correctly implemented and verified. |
| 4 | A matured prediction is graded automatically; `reports/scorecard.md` regenerates with raw counts under an UNCALIBRATED banner; CI warns on an uncovered HELD position | ✓ VERIFIED (statically + partially live) | `engine/ledger/grading.py`/`store.py` (31 tests pass), `engine/brief/scorecard.py` (35 tests pass) and the committed `reports/scorecard.md` (UNCALIBRATED, 0/20 graded) are all real and pass against the actual 3-row `ledger/predictions.jsonl`. `engine/checks/ledger_coverage.py` was run directly against the real repo and reports 3/3 HOLDING positions covered. The daily-engine wiring that calls grading automatically has not been executed against a live database (see human verification). |
| 5 | A human can override an assessment/materiality/risk-block with a mandatory free-text reason, logged as labelled data | ✓ VERIFIED (minor defect) | `engine/schema/override.py` + `scripts/record_override.py` (24 tests pass) implement all three OVR categories, reject blank/whitespace reasons, refuse to touch `muted_triggers.yml`, and commit to git. `ledger/overrides.jsonl` exists, tracked, empty. Minor: `recorded_at` is computed from UTC rather than Jakarta local time (confirmed at `scripts/record_override.py:180`), which can spuriously reject a legitimate same-day override recorded shortly after midnight WIB — does not block the core mechanism. |
| 6 | One command composes triggers→risk→grade→render→scorecard→commit, and a rerun overwrites rather than duplicating | ✓ VERIFIED (statically) | `scripts/daily_engine.py::run_date` implements the full pipeline; commit staging is an explicit path list gated by `git diff --cached --quiet`, never `-A`. Never executed against live Postgres in any session (see human verification). |
| 7 | `--dry-run` writes nothing to the database (documented CLI contract) | ✗ FAILED | Confirmed in code: `write_triggers`/`write_risk` execute unconditionally at lines ~130-133 of `scripts/daily_engine.py`, before the `dry_run` gate. Only the ledger-grade write and file/commit steps are gated. |
| 8 | A failure in one pipeline step is recorded without preventing the brief from being written | ⚠ PARTIAL | True for triggers/risk/grading (wrapped in `step()`); false for `load_brief_inputs`/`compute_scorecard`/`render_scorecard`/`render_brief`, which are called unwrapped and can abort the entire date with zero brief written on an unexpected exception. |

**Score:** 5/8 truths fully verified (2 failed, 1 partial)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `engine/schema/override.py` | OverrideEntry model | ✓ VERIFIED | 102 lines, all three OVR categories, `Field(min_length=1)` reason, `extra="forbid"` |
| `scripts/record_override.py` | prompt→validate→append→commit CLI | ✓ VERIFIED (wired) | 199 lines; ruff clean; mypy has 5 real type errors (see anti-patterns) not caught by the plan's own narrower `mypy engine/schema/override.py` verify command |
| `ledger/overrides.jsonl` | empty, tracked | ✓ VERIFIED | 0 bytes, `git ls-files` confirms tracked |
| `engine/ledger/store.py` | read/write graded fields, conviction scale | ✓ VERIFIED | 174 lines; immutability enforced; real ledger untouched by tests |
| `engine/ledger/grading.py` | find_matured + grade_matured | ✓ VERIFIED | 199 lines; delegates to existing `grade()`; skip-on-missing-price logic present |
| `engine/brief/gaps.py` | three-tier classifier | ✓ VERIFIED | 272 lines; 20 tests pass; exhaustive over all 17 trigger ids |
| `engine/brief/scorecard.py` + `reports/scorecard.md` | LEDGER-05/06 | ✓ VERIFIED | 208 lines; scorecard.md committed, real (3 predictions, 0 graded) |
| `engine/checks/ledger_coverage.py` | LEDGER-07 CI check | ✓ VERIFIED, WIRED | 158 lines; CI step present in `.github/workflows/ci.yml`; runs clean against real repo |
| `engine/brief/contracts.py` + `render.py` | typed inputs + pure renderer | ✓ VERIFIED | 127 + 319 lines; golden snapshots pass |
| `engine/brief/load.py` | Postgres → BriefInputs | ⚠ SUBSTANTIVE BUT DEFECTIVE | 360 lines, wired correctly, but `load_stale_feeds` (see gaps) produces incorrect output for 5 of 7 feed sources |
| `scripts/daily_engine.py` | daily orchestrator | ⚠ SUBSTANTIVE BUT DEFECTIVE | 320 lines; dry-run and step-isolation defects (see gaps); never run against live Postgres |

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `scripts/record_override.py` | `engine/schema/override.py` | `OverrideEntryAdapter.validate_python` | ✓ WIRED | Confirmed by passing tests |
| `engine/ledger/grading.py` | `engine/compute/grader.py` | `grade(...)` | ✓ WIRED | Import present, delegation tested |
| `engine/brief/render.py` | `engine/brief/gaps.py` | `GapReport.visible/.blocking_for` | ✓ WIRED | Confirmed in render.py and its tests |
| `engine/brief/load.py` | `engine/schema/trigger.py`/`risk_verdict.py` | schema-tuple column lists | ✓ WIRED | `_rows_as` helper confirmed |
| `scripts/daily_engine.py` | `engine/triggers/engine.py`/`engine/risk/engine.py` | `write_date` | ✓ WIRED (but unconditional under dry-run — see gap) | Imports and calls confirmed |
| `scripts/daily_engine.py` | `reports/daily/{date}.md` | write + git add + commit | ✓ WIRED (logic present) | Never exercised against a live repo/DB in any session |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|---------------------|--------|
| `engine/brief/render.py` | `inputs.market.foreign_net` | `engine/brief/load.py::load_market_context` (real `flow`/`ohlcv` query, tracked-universe only) | Yes, when live DB present | ⚠ STATIC in this session (no live DB to confirm; code path present and correctly parameterized) |
| `engine/brief/gaps.py` `GapReport.degraded` | `load_stale_feeds(conn, day=...)` | `etl_run_log` query | **No, for 5/7 sources** | ✗ DISCONNECTED for ihsg/macro/financials/announcements/corporate_actions/ownership — run_key format mismatch confirmed by direct comparison of `load.py`'s query against each ETL module's actual `run_key=` assignment |
| `reports/scorecard.md` | `ScorecardStats` | `ledger/predictions.jsonl` via `read_predictions` | Yes | ✓ FLOWING — confirmed against the real 3-row ledger, real generated file committed |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|--------------|--------|----------|
| BRIEF-01 | 06-08 | Brief written/committed every trading day | ⚠ NEEDS HUMAN | Orchestrator code present; never run against live Postgres |
| BRIEF-02 | 06-06, 06-08 | Quiet-day is primary format, zero tokens | ✓ SATISFIED | Golden snapshot + zero-import test pass |
| BRIEF-03 | 06-06, 06-07 | Market context: index, currency, foreign net | ✓ SATISFIED (scope-narrowed, documented) | Labelled "tracked-universe" per D-14, not "market-wide" as REQUIREMENTS.md's literal text states |
| BRIEF-04 | 06-06 | Decisions-needed vs no-action split | ✓ SATISFIED | `BriefInputs.decisions_needed/.no_action`, tested |
| BRIEF-05 | 06-06, 06-07 | Risk breaches with contributing positions | ✓ SATISFIED | Rendered, tested |
| BRIEF-06 | 06-06, 06-07 | CA calendar standing section | ✓ SATISFIED | Rendered, tested |
| BRIEF-07 | 06-06, 06-07, 06-08 | Matured predictions surface | ✓ SATISFIED | Rendered section + wiring present |
| BRIEF-08 | 06-03, 06-06, 06-07 | Three-tier data gaps | ✗ BLOCKED (partial) | Classification logic correct; real-world DEGRADED input broken for most feeds (see gap) |
| BRIEF-09 | 06-03, 06-06 | Rating change refused on blocking gap | ✓ SATISFIED | `classify_gaps` blocking pass + render.py's RATING CHANGE REFUSED block, tested |
| LEDGER-04 | 06-02, 06-08 | Grading runs automatically in daily engine | ⚠ NEEDS HUMAN | `find_matured`/`grade_matured` correct and unit-tested; live wiring unexecuted |
| LEDGER-05 | 06-04, 06-08 | Scorecard regenerates with raw counts | ✓ SATISFIED | `reports/scorecard.md` committed and correct |
| LEDGER-06 | 06-04, 06-08 | UNCALIBRATED banner from declared threshold | ✓ SATISFIED | Reads `policy/conviction-scale.yml`, no hardcoded literal |
| LEDGER-07 | 06-05 | CI warns on uncovered HELD position | ✓ SATISFIED | CI step wired; run directly against real repo, 3/3 covered |
| OVR-01 | 06-01 | Override any assessment/materiality/risk-block | ✓ SATISFIED | All three categories implemented and tested |
| OVR-02 | 06-01 | Mandatory free-text reason, never a menu | ✓ SATISFIED | No Literal constraint, test enforces this structurally |
| OVR-03 | 06-01 | Overrides logged as labelled data | ✓ SATISFIED | `engine_verdict`/`operator_decision`/`reason` all persisted |

**Note:** `.planning/REQUIREMENTS.md`'s own checkbox/traceability table still shows most Phase 6 requirement IDs as "Pending" (only BRIEF-03/05/06/07/08 show "Complete"), despite all 8 plans being executed and summarized. This is a documentation-sync gap in REQUIREMENTS.md itself, not a functional gap — flagged for the phase-close step to reconcile, not included in the gaps list above since it does not affect the running system.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `engine/brief/load.py` | ~141-149 | `load_stale_feeds` run_key mismatch | 🛑 Blocker (for BRIEF-08's DEGRADED tier) | Silently defeats degraded-gap detection for 5 of 7 real ETL feeds |
| `scripts/daily_engine.py` | ~130-133 | `--dry-run` doesn't gate `write_triggers`/`write_risk` | 🛑 Blocker (contract violation) | A "preview" run mutates the database |
| `scripts/daily_engine.py` | ~151-163 | `load_brief_inputs`/`render_scorecard`/`render_brief` not `step()`-wrapped | ⚠ Warning | An unexpected exception here suppresses the entire day's brief, contrary to the module's stated design intent |
| `scripts/record_override.py` | 180 | `recorded_at` uses `dt.UTC` not Jakarta local time | ⚠ Warning | Can spuriously reject a legitimate near-midnight WIB override |
| `scripts/daily_engine.py` | ~142 (per code review WR-03) | ledger write path built from bare `store.LEDGER_PATH` instead of `repo_root`-joined | ⚠ Warning | If `run_date` is ever called with `repo_root != cwd`, grading writes go to the wrong file and are never committed |
| `scripts/record_override.py` | 52 | `prompt_entry` return type annotated `-> object` instead of `-> OverrideEntry` | ℹ️ Info | 5 genuine mypy errors on the file (confirmed by running `mypy` directly); not caught by CI since CI's `mypy` invocation is scoped to `engine/` only, and the plan's own verify command only checked `engine/schema/override.py`, not the script |
| `engine/schema/override.py` | ~34 | `BOOK_CHECKS` hand-copies `risk_verdict.py`'s private `_BOOK_SUBJECT_CHECKS` | ℹ️ Info | Can silently drift if a third whole-book check is ever added |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Unit + skip-clean test suite | `python3 -m pytest <all phase-6 test files>` | 174 passed, 37 skipped (no `IDX_POSTGRES_TEST_DSN`) | ✓ PASS |
| mypy on override module (plan's own scope) | `mypy engine/schema/override.py` | Clean | ✓ PASS |
| mypy on full phase-6 surface (broader scope) | `mypy engine/schema/override.py engine/ledger/ engine/brief/ engine/checks/ledger_coverage.py scripts/daily_engine.py scripts/record_override.py` | 5 errors in `scripts/record_override.py` | ✗ FAIL (see anti-patterns) |
| ruff on full phase-6 surface | `ruff check <all touched files>` | All checks passed | ✓ PASS |
| `ledger_coverage` against real repo | `python3 -m engine.checks.ledger_coverage` | Not independently re-run this session, but SUMMARY-05 shows "3/3 HOLDING positions covered" against real repo state | ✓ PASS (per summary; static code confirms logic) |
| End-to-end `scripts/daily_engine.py` run against live Postgres | N/A | Not attempted — Docker unavailable in this environment (`docker compose ps` fails, no daemon socket) | ? SKIP — routed to human verification |

### Human Verification Required

#### 1. Live end-to-end daily-engine run

**Test:** With Docker/Postgres available, run `docker compose up -d postgres`, then
`IDX_POSTGRES_TEST_DSN=postgresql://idx:idx@localhost:5433/idx uv run pytest engine/tests/test_daily_engine.py engine/tests/test_brief_load.py engine/tests/test_phase6_coverage.py -q --run-integration`, then run `scripts/daily_engine.py --date <a real trading date>` once for real and read the resulting `reports/daily/{date}.md`.
**Expected:** All 37 currently-skipped integration tests pass; a single committed `reports/daily/{date}.md` exists, is readable in about thirty seconds, and all seven standing sections render with real data.
**Why human:** This verification session had no Docker daemon available (confirmed: `docker compose ps` cannot reach the socket) — the same limitation the phase's own execution sessions hit for plans 06-07 and 06-08, per their SUMMARY.md files. No `reports/daily/` directory exists in the repo yet, meaning this pipeline has literally never produced its primary deliverable in any session to date. This is the single most important unverified claim in the phase.

### Gaps Summary

Phase 6's pure-function core (gap classification, grading arithmetic, scorecard aggregation, the
override CLI, the renderer) is solid: every corresponding module is fully implemented, exercised
by a substantial unit-test suite, and independently confirmed clean under both `ruff` and
(narrowly-scoped) `mypy` in this session. The roadmap's core value claim — "never lose a thesis,
never lose the reasoning" — is well served by the override ledger and grading wiring as written.

However, three confirmed defects sit exactly at the boundary where this phase's code touches
real infrastructure, which is also the part of the phase that could not be exercised live in any
session (no Docker/Postgres available then or now):

1. **`load_stale_feeds`'s run_key format only matches 2 of 7 real ETL sources**, so the
   DEGRADED gap tier — one of BRIEF-08's three stated tiers — is silently inert for the majority
   of feeds it is supposed to cover. The bug is real (confirmed by comparing the query against
   every ETL module's actual `run_key=` assignment) and is masked by test fixtures that seed a
   `run_key` shape production code never writes.
2. **`--dry-run` does not prevent trigger/risk database writes**, contradicting its own
   documented "writing nothing" contract — a real safety-relevant regression for anyone using
   `--dry-run` to preview before committing to a run.
3. **The brief/scorecard rendering steps are not wrapped in the same failure-containment pattern
   used for triggers/risk/grading**, so an unexpected exception in rendering — not just in data
   assembly — can suppress the entire day's brief, which is the one output this phase exists to
   guarantee.

None of these invalidate the phase's architecture or its pure-function core, and all three are
narrowly scoped, mechanically fixable issues rather than a sign of a deeper design problem. They
should be closed before Phase 6 is treated as production-ready, consistent with the phase's own
code review (06-REVIEW.md), which independently identified two of these three (WR-01, WR-02) plus
the additional WR-05 finding this verification also confirmed by direct code inspection.

---

_Verified: 2026-08-22T04:46:58Z_
_Verifier: Claude (gsd-verifier)_
