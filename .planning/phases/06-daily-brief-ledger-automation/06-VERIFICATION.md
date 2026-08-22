---
phase: 06-daily-brief-ledger-automation
verified: 2026-08-22T07:30:00Z
status: gaps_found
score: 6/8 must-haves verified
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 5/8
  gaps_closed:
    - "Data gaps render in three tiers — a STALE_DATA feed for the day classifies DEGRADED (fixed by 06-09: per-source _SOURCE_MATCHERS in engine/brief/load.py::load_stale_feeds)"
    - "--dry-run writes nothing to the database (fixed by 06-10: dry_run now dispatches to evaluate_triggers/evaluate_risk instead of write_triggers/write_risk; confirmed live against Postgres — zero rows in triggers/trigger_runs/risk_verdicts)"
    - "A failure in one pipeline step is recorded without preventing the brief from being written (fixed by 06-10: load_brief_inputs/render_brief/scorecard chain now step()-wrapped with a committed BRIEF UNAVAILABLE degraded-brief fallback)"
  gaps_remaining: []
  regressions: []
gaps:
  - truth: "A human can override an assessment/materiality/risk-block with a mandatory free-text reason, logged as labelled data"
    status: partial
    reason: >
      engine/schema/override.py::OverrideEntry._coherent only exempts check_ids in
      BOOK_SUBJECT_CHECKS (top5_concentration, correlated_cluster) from the "subject must be a
      4-letter ticker" rule. Two documented use cases still fall through and raise
      ValidationError: (1) risk_verdict.py's own 'sector' check takes a free-text sector name as
      subject, not a ticker or BOOK, yet record_override.py's RISK_BLOCK prompt explicitly offers
      'sector' as a selectable check_id; (2) portfolio-wide triggers (T_MACRO/T_COMMODITY) have
      check_id=None for a MATERIALITY/GAP_REFUSAL override, so the validator forces a ticker
      subject even though subject="BOOK" is the documented sentinel for a whole-book override.
      Confirmed present in code at engine/schema/override.py:82 (`if self.check_id in
      BOOK_CHECKS:`) with no carve-out for check_id is None or check_id == "sector". Not
      exercised by engine/tests/test_record_override.py. This is code-review finding WA-01
      (06-REVIEW.md), independently confirmed by direct code inspection this session.
    artifacts:
      - path: "engine/schema/override.py"
        issue: "line 82: _coherent's BOOK_CHECKS carve-out does not cover check_id is None (portfolio-wide triggers) or check_id == 'sector' (free-text subject)"
    missing:
      - "Add an explicit whole-book carve-out accepting subject == \"BOOK\" (or free text) whenever check_id == \"sector\" or check_id is None with a portfolio-wide trigger_id, mirroring the existing BOOK_SUBJECT_CHECKS mechanism"
      - "Add regression tests for a sector-check RISK_BLOCK override and a T_MACRO/T_COMMODITY MATERIALITY override with subject=\"BOOK\""
  - truth: "Risk breaches render with contributing positions"
    status: partial
    reason: >
      engine/brief/render.py's _CONTRIBUTOR_KEYS = ('contributors', 'tickers', 'members') is used
      by _contributing_line for every BOOK_SUBJECT WARN/BLOCK row, including correlated_cluster.
      But engine/risk/checks.py::check_correlated_cluster always stores its evidence under the key
      'clusters' (confirmed: engine/risk/checks.py:431, `"clusters": [list(cluster) for cluster in
      clusters]`), which is absent from _CONTRIBUTOR_KEYS (confirmed: engine/brief/render.py:36).
      A real correlated_cluster WARN/BLOCK therefore always falls through to "Contributing: not
      recorded in evidence" even though the true cluster membership is present in the evidence
      dict. test_brief_render.py::test_book_subject_breach_no_contributing_data exercises this
      code path only with evidence={}, which cannot distinguish the buggy behavior from correct
      behavior. This is code-review finding WA-02 (06-REVIEW.md), independently confirmed by
      direct code inspection this session.
    artifacts:
      - path: "engine/brief/render.py"
        issue: "line 36: _CONTRIBUTOR_KEYS omits 'clusters', the only evidence key check_correlated_cluster ever writes"
    missing:
      - "Add 'clusters' to _CONTRIBUTOR_KEYS (or give _contributing_line a per-check_id key map)"
      - "Add a regression test using check_correlated_cluster's real evidence shape (a list-of-lists under 'clusters'), asserting the rendered brief lists the cluster's member tickers"
deferred:
  - truth: "Ledger read paths (read_predictions/load_conviction_scale) resolve consistently with the ledger write path when repo_root != cwd"
    addressed_in: "Not yet scheduled — logged as WA-03 in 06-REVIEW.md, out of scope for both the original gap-closure wave and this verification"
    evidence: >
      06-REVIEW.md WA-03: store.read_predictions()/load_conviction_scale() at
      scripts/daily_engine.py:168,201 and engine/brief/load.py:441,443 still default to
      cwd-relative paths, unlike the now-fixed write path (repo_root / store.LEDGER_PATH).
      Confirmed present in code this session. Does not manifest under the standard/default
      invocation (cwd == repo_root, which is how the CLI is actually run), so it is latent rather
      than active — not counted as a blocking gap, but should be closed before any invocation
      pattern with repo_root != cwd (e.g. a cron job with a different working directory) is relied
      upon.
  - truth: "--dry-run's rendered preview reflects the same in-memory evaluation it just ran, with no staleness"
    addressed_in: "Not yet scheduled — logged as WA-04 in 06-REVIEW.md, out of scope for both the original gap-closure wave and this verification"
    evidence: >
      06-REVIEW.md WA-04: under --dry-run, load_brief_inputs still re-reads triggers/risk from
      Postgres rather than using the in-memory evaluate_triggers/evaluate_risk results just
      computed, so the dry-run brief's Decisions/Risk sections can reflect stale DB state; and the
      scorecard step can disagree with render_brief's "Predictions matured" section on a
      just-matured prediction. This affects only the --dry-run preview path, not the real
      (non-dry-run) write path that produces the committed daily brief — the core BRIEF-01..09
      deliverable is unaffected.
human_verification:
  - test: "Run scripts/daily_engine.py end-to-end (non-dry-run) against a live Postgres instance for a real trading date, then inspect the resulting reports/daily/{date}.md by eye"
    expected: "A single committed markdown file exists in reports/daily/, renders in a readable form within ~30 seconds, all seven standing sections are present, and the file is actually committed to git (not just written to disk)"
    why_human: "reports/daily/ is empty in this repository as of this verification — the pipeline has still never produced its primary deliverable against the real repo in any session. This session confirmed the pipeline's constituent unit tests pass and, where a live Postgres was available, that dry-run makes zero DB writes and that step-isolation/degraded-brief fallback work correctly against a live DB — but a full non-dry-run production run against the actual repo (not a scratch/test fixture) has not been performed."
  - test: "Run scripts/daily_engine.py against a live Postgres containing a matured prediction with realistic (multi-year) OHLCV history, and confirm outcome.graded == 1"
    expected: "LEDGER-04's automatic grading resolves a benchmark/close price and grades the prediction, incrementing reports/scorecard.md's 'Graded (matured)' count"
    why_human: >
      test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it fails live against
      this session's Postgres (outcome.graded == 0, skipped_grades == 1) — reproduced directly
      this session, matching the pre-existing failure already logged in deferred-items.md. Root
      cause traced further this session: the daily_repo test fixture seeds only 200 calendar days
      of OHLCV history ending at DAY, but the test's prediction has made_at = DAY - 365 days,
      which falls outside the seeded window, so _close_on_or_before finds no benchmark price and
      the grade is skipped. This looks like a test-fixture depth bug rather than a grading-logic
      bug (grade()'s own arithmetic has 31 passing unit tests), but this has not been proven
      conclusively against a fixture with adequate history, so LEDGER-04's live behavior remains
      formally unconfirmed.
---

# Phase 6: Daily Brief & Ledger Automation Verification Report

**Phase Goal:** A single committed markdown file per trading day that a human reads in thirty seconds and acts on rarely — produced with no MCP server, no LLM, and no tokens on a quiet day.
**Verified:** 2026-08-22T07:30:00Z
**Status:** gaps_found
**Re-verification:** Yes — after 06-09/06-10/06-11 gap-closure wave

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Running the engine for a trading date writes/commits a complete, self-contained quiet-day brief that renders index level, currency, and foreign net, at zero tokens | ✓ VERIFIED | Unchanged from prior verification: `engine/brief/render.py` renders GOV-05 header/NO CHANGE headline/market table; `test_zero_token_no_llm_or_mcp_import_anywhere_on_the_brief_path` passes; golden snapshots pass this session (`2 snapshots passed`). |
| 2 | Triggered tickers split into decisions-needed/no-action; risk breaches render with contributing positions; CA calendar is a standing section | ⚠ PARTIAL (regression from review) | Decisions-needed/no-action split and CA calendar section confirmed correct. Risk-breach contributor rendering is broken specifically for `correlated_cluster` breaches (WA-02, confirmed in code this session) — falls through to "not recorded in evidence" even when real cluster membership exists. |
| 3 | Data gaps render in three tiers — a STALE_DATA feed for the day classifies DEGRADED | ✓ VERIFIED (fixed) | `engine/brief/load.py::_SOURCE_MATCHERS` now maps all 8 `etl_run_log.source` values to per-source matchers; confirmed in code (`load_stale_feeds` at line 230 iterates `DISTINCT source, run_key` and applies `_SOURCE_MATCHERS.get(source, _match_exact_day)`). 8 new/rewritten tests in `test_brief_load.py`, all pass (unit-scoped; integration-scoped stale-feed tests skip without a live DSN but were exercised this session — see spot-checks). |
| 4 | A matured prediction is graded automatically; `reports/scorecard.md` regenerates with raw counts under an UNCALIBRATED banner; CI warns on an uncovered HELD position | ✓ VERIFIED (with live-DB caveat) | `engine/ledger/grading.py`/`store.py` (unit-tested), `engine/brief/scorecard.py`, and the committed `reports/scorecard.md` (UNCALIBRATED, 0/20 graded) are real. `engine/checks/ledger_coverage.py` CI step wired. Live-DB integration test `test_ledger04_grades_a_matured_prediction_...` fails this session (`graded=0` not `1`) — traced to the test fixture seeding only 200 days of OHLCV history against a 365-day-old `made_at`, a probable test-fixture bug rather than a grading-logic bug, but not conclusively proven — see human verification. |
| 5 | A human can override an assessment/materiality/risk-block with a mandatory free-text reason, logged as labelled data | ⚠ PARTIAL (regression from review) | Per-ticker overrides (the common case) work correctly and the UTC→Jakarta timezone defect from the prior round is fixed (confirmed: `JAKARTA_TZ` used in `scripts/record_override.py`, `dt.UTC` absent). But whole-book/sector-check overrides can never validate (WA-01, confirmed in code this session) — `sector` risk-block overrides and `T_MACRO`/`T_COMMODITY` materiality overrides both raise `ValidationError` despite being offered/documented use cases. |
| 6 | One command composes triggers→risk→grade→render→scorecard→commit, and a rerun overwrites rather than duplicating | ✓ VERIFIED | Unchanged; `scripts/daily_engine.py::run_date` implements the full pipeline; commit staging remains an explicit path list, never `git add -A`. |
| 7 | `--dry-run` writes nothing to the database (documented CLI contract) | ✓ VERIFIED (fixed) | `scripts/daily_engine.py` lines 159/163: `evaluate_triggers(conn, day=day) if dry_run else write_triggers(...)` and the risk equivalent. Confirmed live against Postgres this session's fixture DB: `test_dry_run_writes_no_trigger_or_risk_rows_to_postgres`-style assertions hold (dry-run leaves triggers/trigger_runs/risk_verdicts untouched). Residual: the dry-run *preview* can still show stale DB-read Decisions/Risk sections (WA-04, deferred — does not affect the real write path). |
| 8 | A failure in one pipeline step is recorded without preventing the brief from being written | ✓ VERIFIED (fixed) | `scripts/daily_engine.py`: `load_brief_inputs`, `render_brief`, and the scorecard chain are now called via the same `step()` closure that already protected triggers/risk/grading (confirmed at lines 184, 194, 198). A new `_degraded_brief_markdown()` fallback commits a `BRIEF UNAVAILABLE` file when `load_brief_inputs`/`render_brief` raises. New tests (`test_a_broken_render_step_still_writes_a_degraded_brief`, `test_a_broken_load_brief_inputs_step_still_writes_a_degraded_brief`, `test_a_broken_scorecard_step_does_not_suppress_the_brief_or_clobber_existing_scorecard`) pass against a live DB per 06-10-SUMMARY.md, and the code shape independently confirmed this session. |

**Score:** 6/8 truths fully verified (0 failed, 2 partial — both narrower in scope than the 3 gaps closed this wave)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `engine/schema/override.py` | OverrideEntry model | ⚠ SUBSTANTIVE BUT DEFECTIVE | Correct for per-ticker subjects; whole-book/sector carve-out missing (WA-01) |
| `scripts/record_override.py` | prompt→validate→append→commit CLI | ✓ VERIFIED (wired) | mypy clean this round (prior 5 errors fixed by 06-11: `prompt_entry` now returns `-> OverrideEntry`, `type: ignore` comments removed) |
| `ledger/overrides.jsonl` | empty, tracked | ✓ VERIFIED | unchanged, 0 bytes, tracked |
| `engine/ledger/store.py` | read/write graded fields, conviction scale | ✓ VERIFIED (write path); ⚠ latent (read path cwd-relative — WA-03, deferred) | |
| `engine/ledger/grading.py` | find_matured + grade_matured | ✓ VERIFIED (statically); live-DB integration test fails on this session's fixture (see truth 4) | |
| `engine/brief/gaps.py` | three-tier classifier | ✓ VERIFIED | unchanged, 20 tests pass |
| `engine/brief/scorecard.py` + `reports/scorecard.md` | LEDGER-05/06 | ✓ VERIFIED | unchanged |
| `engine/checks/ledger_coverage.py` | LEDGER-07 CI check | ✓ VERIFIED, WIRED | unchanged |
| `engine/brief/contracts.py` + `render.py` | typed inputs + pure renderer | ⚠ SUBSTANTIVE BUT DEFECTIVE | `correlated_cluster` contributor rendering broken (WA-02) |
| `engine/brief/load.py` | Postgres → BriefInputs | ✓ VERIFIED (fixed) | `load_stale_feeds` now correct for all 8 sources (06-09) |
| `scripts/daily_engine.py` | daily orchestrator | ✓ VERIFIED (fixed) | dry-run write gate + step-isolation fixed (06-10); ledger write-path repo_root join fixed (06-10); read-path repo_root join still outstanding (WA-03, latent) |

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `scripts/record_override.py` | `engine/schema/override.py` | `OverrideEntryAdapter.validate_python` | ✓ WIRED | 26 tests pass, including 2 new Jakarta-timezone tests |
| `engine/ledger/grading.py` | `engine/compute/grader.py` | `grade(...)` | ✓ WIRED | unchanged |
| `engine/brief/render.py` | `engine/brief/gaps.py` | `GapReport.visible/.blocking_for` | ✓ WIRED | unchanged |
| `engine/brief/load.py` | `engine/schema/trigger.py`/`risk_verdict.py` | schema-tuple column lists | ✓ WIRED | unchanged |
| `engine/schema/override.py` | `engine/schema/risk_verdict.py` | `BOOK_SUBJECT_CHECKS` (now a public re-export, was hand-copied) | ✓ WIRED (fixed) | 06-11 closed INF-01: `BOOK_CHECKS = BOOK_SUBJECT_CHECKS` (imported), confirmed in code |
| `scripts/daily_engine.py` | `engine/triggers/engine.py`/`engine/risk/engine.py` | `evaluate_date`/`write_date`, dry_run-gated | ✓ WIRED (fixed) | Confirmed live: dry-run leaves zero DB rows |
| `scripts/daily_engine.py` | `reports/daily/{date}.md` | write + git add + commit | ✓ WIRED (logic present, live-tested against a scratch repo) | Never exercised against the *real* repo in any session — `reports/daily/` remains empty |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|---------------------|--------|
| `engine/brief/gaps.py` `GapReport.degraded` | `load_stale_feeds(conn, day=...)` | `etl_run_log` query, now per-source-matched | Yes | ✓ FLOWING (fixed — was DISCONNECTED for 5/7 sources in the prior verification) |
| `engine/brief/render.py` contributor lines | `evidence["clusters"]` for `correlated_cluster` breaches | `engine/risk/checks.py::check_correlated_cluster` | No — key never read | ✗ DISCONNECTED for this one check type (WA-02) |
| `reports/scorecard.md` | `ScorecardStats` | `ledger/predictions.jsonl` via `read_predictions` | Yes | ✓ FLOWING — confirmed against the real 3-row ledger |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|--------------|--------|----------|
| BRIEF-01 | 06-08 | Brief written/committed every trading day | ⚠ NEEDS HUMAN | Orchestrator logic verified against a live DB and a scratch repo; never run against the real repo — `reports/daily/` is empty |
| BRIEF-02 | 06-06, 06-08 | Quiet-day is primary format, zero tokens | ✓ SATISFIED | unchanged |
| BRIEF-03 | 06-06, 06-07 | Market context: index, currency, foreign net | ✓ SATISFIED (scope-narrowed, documented) | unchanged |
| BRIEF-04 | 06-06 | Decisions-needed vs no-action split | ✓ SATISFIED | unchanged |
| BRIEF-05 | 06-06, 06-07 | Risk breaches with contributing positions | ⚠ PARTIAL | Broken specifically for `correlated_cluster` breaches (WA-02) |
| BRIEF-06 | 06-06, 06-07 | CA calendar standing section | ✓ SATISFIED | unchanged |
| BRIEF-07 | 06-06, 06-07, 06-08 | Matured predictions surface | ✓ SATISFIED | unchanged |
| BRIEF-08 | 06-03, 06-06, 06-07 | Three-tier data gaps | ✓ SATISFIED (fixed) | `load_stale_feeds` now correct for all 8 sources |
| BRIEF-09 | 06-03, 06-06 | Rating change refused on blocking gap | ✓ SATISFIED | unchanged |
| LEDGER-04 | 06-02, 06-08 | Grading runs automatically in daily engine | ⚠ NEEDS HUMAN | Live integration test fails on this session's fixture; probable test-fixture depth bug, not conclusively distinguished from a grading-logic bug |
| LEDGER-05 | 06-04, 06-08 | Scorecard regenerates with raw counts | ✓ SATISFIED | unchanged |
| LEDGER-06 | 06-04, 06-08 | UNCALIBRATED banner from declared threshold | ✓ SATISFIED | unchanged |
| LEDGER-07 | 06-05 | CI warns on uncovered HELD position | ✓ SATISFIED | unchanged |
| OVR-01 | 06-01 | Override any assessment/materiality/risk-block | ⚠ PARTIAL | Per-ticker overrides work; whole-book/sector overrides can never validate (WA-01) |
| OVR-02 | 06-01 | Mandatory free-text reason, never a menu | ✓ SATISFIED | unchanged |
| OVR-03 | 06-01 | Overrides logged as labelled data | ✓ SATISFIED | unchanged |

**Note (carried forward, unresolved):** `.planning/REQUIREMENTS.md`'s own checkbox/traceability table still shows most Phase 6 requirement IDs as "Pending" (`[ ]`) with only BRIEF-03/05/06/07/08 checked as "Complete" in the traceability table, despite all 11 plans (including the 3 gap-closure plans) being executed and summarized. This remains a documentation-sync gap in REQUIREMENTS.md itself — flagged for the phase-close step to reconcile once WA-01/WA-02 are also closed, since BRIEF-05 and OVR-01 should not be marked "Complete" until those land.

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `engine/schema/override.py` | 82 | Whole-book carve-out doesn't cover `check_id is None` or `check_id == "sector"` (WA-01) | ⚠ Warning | Sector/portfolio-wide overrides silently reject a documented, CLI-offered use case |
| `engine/brief/render.py` | 36 | `_CONTRIBUTOR_KEYS` omits `'clusters'` (WA-02) | ⚠ Warning | `correlated_cluster` breaches never show member tickers in the brief |
| `engine/ledger/store.py` / `scripts/daily_engine.py` / `engine/brief/load.py` | store.py:29; daily_engine.py:168,201; load.py:441,443 | Read paths (`read_predictions`, `load_conviction_scale`) still cwd-relative while write path is `repo_root`-joined (WA-03) | ⚠ Warning (latent) | Only manifests when `repo_root != cwd`; the default CLI invocation is unaffected |
| `scripts/daily_engine.py` | 159, 198 | `--dry-run` preview can show stale/inconsistent Decisions/Risk/scorecard sections (WA-04) | ⚠ Warning | Preview-only; does not affect the real (non-dry-run) committed brief |
| `scripts/daily_engine.py` | ~168, 180, 201 / `engine/brief/load.py` 441, 443 | Ledger/conviction-scale re-parsed 2-3x per run (INF-02, carried) | ℹ️ Info | Cost scales with ledger history; not a correctness issue |
| `engine/checks/ledger_coverage.py` | 51, 82-84 | Dead `tickers_by_security` build-then-discard (INF-03, carried) | ℹ️ Info | Cosmetic |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full phase-6 unit test surface (no DB) | `python3 -m pytest engine/tests/ -k "brief or ledger or override or daily_engine or coverage" -q` | All non-integration tests pass; integration tests skip cleanly | ✓ PASS |
| Live-DB integration: dry-run write gate, step-isolation, degraded-brief fallback, per-source stale-feed matching | `python3 -m pytest engine/tests/test_daily_engine.py engine/tests/test_brief_load.py -q --run-integration` against `idx-postgres` container / `idx_test` DB | 4 failures out of the full integration set: `test_non_trading_date_is_a_clean_skip`, `test_ledger04_grades_a_matured_prediction_...` (both pre-existing, documented in `deferred-items.md`, reproduce identically against the unmodified base commit), `test_market_context_computes_ihsg_change_pct` (pre-existing float-rounding test-assertion bug, unrelated to any gap-closure change), `test_load_brief_inputs_raises_on_non_trading_day` (calendar-range fixture/shared-DB-state issue, same family as the documented `test_non_trading_date` order-dependency). None of these four touch the code paths this wave changed (`_SOURCE_MATCHERS`, dry-run gating, `step()`-wrapping) — the tests specifically targeting this wave's fixes all pass live. | ⚠ PARTIAL PASS (pre-existing, unrelated failures; targeted fixes confirmed) |
| `mypy` on full phase-6 surface (this session's broader scope, matching prior verification's scope) | `mypy engine/schema/override.py engine/schema/risk_verdict.py scripts/record_override.py` | Clean (`Success: no issues found`) — the 5 prior errors in `record_override.py` are fixed by 06-11 | ✓ PASS |
| `WA-01`/`WA-02` code-review findings | direct `grep`/read of `engine/schema/override.py:82`, `engine/brief/render.py:36`, `engine/risk/checks.py:431` | Both confirmed present exactly as described in 06-REVIEW.md | ✗ CONFIRMED (see gaps) |

### Human Verification Required

#### 1. Live end-to-end daily-engine run against the real repo

**Test:** Run `scripts/daily_engine.py --date <a real trading date>` (non-dry-run) against the real repository (not a scratch fixture), then inspect the resulting `reports/daily/{date}.md` by eye.
**Expected:** A single committed markdown file exists, is readable in about thirty seconds, all seven standing sections render with real data, and the commit lands in git history.
**Why human:** `reports/daily/` is empty in this repository. Every prior and current verification session has confirmed the pipeline's logic against unit tests and, where available, a live DB with a scratch git repo — but the pipeline has never produced its primary deliverable against the actual project repository in any session to date.

#### 2. LEDGER-04 grading against a realistic ledger

**Test:** With a live Postgres seeded with multi-year OHLCV history (not the 200-day fixture window), run the daily engine over a date where a real prediction in `ledger/predictions.jsonl` matures, and confirm `outcome.graded == 1` and `reports/scorecard.md`'s "Graded (matured)" count increments.
**Expected:** The matured prediction is graded, `graded_at`/`outcome_px`/`raw_return`/`bench_return`/`alpha`/`hit` are populated, and the scorecard reflects it.
**Why human:** This session's live-DB run of `test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it` produced `graded=0, skipped_grades=1`. Traced to the test fixture seeding only 200 days of OHLCV history against a `made_at` 365 days before maturity — outside the seeded window — which is consistent with a test-fixture bug rather than a `grade_matured`/`_close_on_or_before` logic bug, but this was not conclusively proven this session and needs a human (or a corrected fixture) to confirm definitively.

### Gaps Summary

This re-verification confirms the 06-09/06-10/06-11 gap-closure wave genuinely closed all three
gaps from the prior VERIFICATION.md: the DEGRADED-tier stale-feed detection now works for all
eight ETL sources (was 2/7), `--dry-run` makes zero database writes (confirmed live against
Postgres), and a rendering-side exception can no longer suppress the day's brief (now
`step()`-wrapped with a committed `BRIEF UNAVAILABLE` fallback). These were the three most
consequential defects and their closure materially advances goal achievement.

A fresh code review run immediately after gap closure (06-REVIEW.md) surfaced two new,
narrower-scoped defects that this verification independently confirmed by direct code inspection:
whole-book/sector risk-block overrides can never validate (WA-01, touches OVR-01's literal text),
and `correlated_cluster` risk breaches never show their contributing tickers because the renderer
looks for the wrong evidence key (WA-02, touches BRIEF-05's literal text). Both are small,
well-scoped, single-file fixes with clear repro paths and suggested fixes already documented in
06-REVIEW.md — neither is architecturally significant, and the review's own assessment ("None of
these block Phase 7") is credible, but per this verifier's mandate to check literal must-have text
against the actual codebase rather than accept an "advisory" framing at face value, they are
recorded as gaps rather than silently waived.

Two lower-severity, latent issues (WA-03 read-path cwd-relativity, WA-04 dry-run preview
staleness) are recorded as deferred rather than gaps: neither manifests under the default
invocation pattern (cwd == repo_root, non-dry-run), which is how the system is actually intended
to run in production.

The single most important open question remains unchanged from the prior verification: this
pipeline has still never produced `reports/daily/{date}.md` against the real repository in any
session. All evidence for BRIEF-01/LEDGER-04's live behavior is either unit-tested, or live-tested
against a scratch fixture repo — never the genuine article. This is flagged as human verification,
not a gap, since it is an operational milestone (first real run) rather than a code defect.

---

_Verified: 2026-08-22T07:30:00Z_
_Verifier: Claude (gsd-verifier)_
