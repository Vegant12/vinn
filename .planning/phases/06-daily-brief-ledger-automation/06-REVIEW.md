---
phase: 06-daily-brief-ledger-automation
reviewed: 2026-08-22T06:14:00Z
depth: standard
files_reviewed: 15
files_reviewed_list:
  - engine/schema/override.py
  - engine/schema/risk_verdict.py
  - scripts/record_override.py
  - engine/ledger/store.py
  - engine/ledger/grading.py
  - engine/brief/gaps.py
  - engine/brief/scorecard.py
  - engine/brief/render.py
  - engine/brief/load.py
  - engine/brief/contracts.py
  - engine/checks/ledger_coverage.py
  - engine/risk/checks.py
  - scripts/daily_engine.py
  - engine/tests/test_daily_engine.py
  - .github/workflows/ci.yml
findings:
  critical: 0
  warning: 4
  info: 5
  total: 9
status: issues_found
---

# Phase 06: Code Review Report (post gap-closure re-review)

**Reviewed:** 2026-08-22
**Depth:** standard (multi-angle: line-by-line diff, removed-behavior audit, cross-file trace, simplification, efficiency, reuse, altitude, CLAUDE.md conventions)
**Files Reviewed:** 15
**Status:** issues_found

## Summary

This re-review covers Phase 06 after the 06-09/06-10/06-11 gap-closure wave. All five prior
warnings (WR-01 stale-feed run_key mismatch, WR-02 dry-run DB writes, WR-03 ledger path join,
WR-04 UTC-vs-Jakarta `recorded_at`, WR-05 unwrapped brief/scorecard calls) and one info item
(INF-01 hand-copied `BOOK_CHECKS`) from the original 06-REVIEW.md are confirmed fixed and intact
on HEAD — verified independently by a removed-behavior audit and a line-by-line diff scan.

The gap-closure fixes also exposed residual issues that weren't visible before: **WR-03 only
fixed the write side** of the ledger-path bug — `read_predictions()` and `load_conviction_scale()`
still default to cwd-relative paths in three call sites, so the read/write asymmetry persists
whenever `repo_root != cwd`. Two independent verification passes also surfaced a genuine
correctness bug in the new override schema (whole-book/`sector` overrides can never validate) and
a silent evidence-rendering gap for `correlated_cluster` risk breaches. Two prior info items
(INF-02 re-parsing, INF-03 dead `tickers_by_security` build) remain open — neither was in scope
for the gap-closure plans.

None of these block Phase 7, but WA-01 (override validation) should be fixed before an operator
relies on whole-book overrides in production, since it silently rejects a documented use case.

## Warnings

### WA-01: Whole-book override subjects (`sector` checks, `T_MACRO`/`T_COMMODITY` triggers) can never validate
**File:** `engine/schema/override.py:82`
**Issue:** `OverrideEntry._coherent` only exempts `check_id`s in `risk_verdict.py`'s
`BOOK_SUBJECT_CHECKS` from the "subject must be a 4-letter uppercase ticker" rule. Two cases fall
through with no carve-out:
1. `risk_verdict.py`'s own `sector` check takes a free-text sector name subject (e.g.
   `"Financials"`), not a ticker or `BOOK` — validating `{"check_id": "sector", "subject":
   "Financials", ...}` raises `ValidationError`, yet `record_override.py`'s RISK_BLOCK prompt
   explicitly offers `sector` as a selectable check_id.
2. Portfolio-wide triggers (`T_MACRO`, `T_COMMODITY`, per `engine/brief/gaps.py`'s own
   `TRIGGER_REQUIRED_FIELDS` comment) have `check_id=None` for a `MATERIALITY`/`GAP_REFUSAL`
   override, so `None not in BOOK_SUBJECT_CHECKS` is always true — the validator forces a ticker
   subject even though `subject="BOOK"` is the natural, documented sentinel for a whole-book
   trigger override.
Neither case is exercised by `engine/tests/test_record_override.py`.
**Fix:** Add an explicit whole-book carve-out: accept `subject == "BOOK"` (or free text) whenever
`check_id == "sector"` or `check_id is None` and the trigger_id is portfolio-wide, mirroring the
existing `BOOK_SUBJECT_CHECKS` mechanism instead of only covering per-ticker check_ids.

### WA-02: `render.py`'s `_CONTRIBUTOR_KEYS` omits `'clusters'`, so correlated-cluster breaches never show their member tickers
**File:** `engine/brief/render.py:36`
**Issue:** `_CONTRIBUTOR_KEYS = ('contributors', 'tickers', 'members')` is used by
`_contributing_line` for every BOOK_SUBJECT WARN/BLOCK row, including `correlated_cluster`
(render.py:168-169). But `engine/risk/checks.py::check_correlated_cluster` always stores its
evidence under the key `'clusters'` (a list of lists), which isn't in `_CONTRIBUTOR_KEYS`. A real
`correlated_cluster` WARN/BLOCK falls through to "Contributing: not recorded in evidence" even
though the real cluster membership is present in the evidence dict.
`test_brief_render.py::test_book_subject_breach_no_contributing_data` tests this exact code path
but with `evidence={}`, which masks the bug since both the buggy and fixed version produce the
same "not recorded" output for empty evidence.
**Fix:** Add `'clusters'` to `_CONTRIBUTOR_KEYS` (or give `_contributing_line` a per-check_id key
map), and add a regression test using `check_correlated_cluster`'s real evidence shape.

### WA-03: Ledger read paths still default to cwd-relative, unlike the now-fixed write path (residual of WR-03)
**File:** `engine/ledger/store.py:29` (defaults); consumed at `scripts/daily_engine.py:168,201` and `engine/brief/load.py:441,443`
**Issue:** WR-02's fix (commit `27b29af`) correctly joins `ledger_path = repo_root /
store.LEDGER_PATH` before calling `write_graded_fields`. But `store.read_predictions()` (called at
`daily_engine.py:168` and inside `load_brief_inputs` at `load.py:441`) and
`store.load_conviction_scale()` (called at `daily_engine.py:201` and `load.py:443`) are still
called with no path argument, defaulting to bare cwd-relative paths. Whenever `run_date` is
invoked with `repo_root != cwd` (a legitimate case the function's own `repo_root` parameter exists
to support — e.g. a cron job started from a different working directory), the read side silently
sees a different, possibly-empty ledger than the one the write side just updated.
`test_daily_engine.py`'s `daily_repo` fixture always `chdir`s to match `repo_root`, so this
divergence is never exercised. `engine/checks/ledger_coverage.py:125` has the same cwd-relative
default and is not exercised at a mismatched cwd either.
**Fix:** Thread `repo_root`-joined paths into `read_predictions()`/`load_conviction_scale()` at
every call site, the same way the write path was fixed.

### WA-04: `--dry-run` brief/scorecard sections can render stale or internally inconsistent data
**File:** `scripts/daily_engine.py:159,198`
**Issue:** Two related staleness gaps survive WR-02's write-gating fix:
1. Under `--dry-run`, triggers/risk are evaluated in-memory but never written; `load_brief_inputs`
   still calls `load_triggers`/`load_risk_verdicts` against Postgres for that date, so the
   rendered dry-run brief's Decisions/Risk sections reflect whatever (possibly stale or empty) rows
   already exist in the DB, not the evaluation that was just run.
2. The scorecard step (`compute_scorecard(rows=ledger_rows, ...)`) uses the pre-grading ledger
   snapshot when `dry_run` skips the post-grading re-read, while `render_brief`'s "Predictions
   matured" section is built directly from `grading_outcome` regardless of `dry_run` — a
   just-matured prediction can appear as a hit in the brief while the same run's scorecard totals
   don't count it as scored.
Neither `test_dry_run_writes_nothing_and_returns_markdown` nor
`test_dry_run_writes_no_trigger_or_risk_rows_to_postgres` sets up a matured prediction or
pre-existing DB rows, so neither divergence is asserted.
**Fix:** For (1), thread the in-memory evaluation results into the brief render instead of
re-reading from Postgres when `dry_run` is set. For (2), compute the scorecard from the same
post-grading view `render_brief` uses, even in dry-run mode (grading itself is already
non-persisting under dry-run — only the *view* needs to agree, not the DB write).

## Info

### IN-01: `## ACTION REQUIRED` headline can show "0 decision(s)" when the reason is a blocking data gap
**File:** `engine/brief/render.py:72`
**Issue:** The headline count sums only `decisions_needed` and `breaches`, but `is_quiet` also
turns `False` when `gaps.blocking` is non-empty (BRIEF-09). A muted, non-escalating trigger with a
stale required-evidence field produces `is_quiet=False` with zero decisions and zero breaches,
rendering the self-contradictory "## ACTION REQUIRED — 0 decision(s)" instead of surfacing the
actual reason (a rating-change refusal / data gap).
**Fix:** Include `len(gaps.blocking)` in the headline count, or give the blocking-gap-only case its
own headline text.

### IN-02 (carried over, still open): Ledger and conviction-scale files are re-parsed 2-3x per daily run
**Files:** `scripts/daily_engine.py:168,180,201`, `engine/brief/load.py:441,443`
**Issue:** Unchanged since the original review — `ledger/predictions.jsonl` is read and
Pydantic-validated up to three times per `run_date` call (pre-grading, post-grading, and again
inside `load_brief_inputs`), and `policy/conviction-scale.yml` is parsed twice. Cost scales
linearly with ledger history on every invocation.
**Fix:** Thread the already-loaded rows/scale through as parameters (the same pattern already used
for `grading`/`rule_results` in `load_brief_inputs`) instead of re-reading independently.

### IN-03 (carried over, still open): Dead `tickers_by_security` dict build-then-discard in `ledger_coverage.py`
**File:** `engine/checks/ledger_coverage.py:51,82-84`
**Issue:** Unchanged since the original review — `find_uncovered` builds a dict comprehension over
all predictions and `del`s it a few lines later, justified only by a "readability/documentation"
comment. Never read.
**Fix:** Remove the dead build; the `ticker_match` check a few lines below already does its own
scan for the same purpose.

### IN-04: Duplicated git-commit plumbing across `record_override.py` and `daily_engine.py`
**Files:** `scripts/record_override.py:42,143-151`, `scripts/daily_engine.py:196-224`
**Issue:** The `git add`/`git commit`/`git rev-parse` sequence is hand-implemented independently in
both scripts (and already duplicated a third time in `manual_disclosure_entry.py` /
`manual_ca_entry.py` from earlier phases). `record_override.py` is also missing the empty-diff
no-op-commit guard `daily_engine.py` already has.
**Fix:** Extract a shared `git_add_and_commit(repo_root, paths, subject) -> str | None` helper used
by all scripts that commit to the journal repo.

### IN-05: Duplicated price-lookup SQL in `grading.py`
**File:** `engine/ledger/grading.py:83-101`
**Issue:** `_close_on_or_before` and `_index_close_on_or_before` are the same "search back
`MAX_PRICE_LOOKBACK_DAYS`, take the latest close on-or-before day" query copy-pasted with the
table/key column swapped. A future change to the lookback/rounding rule has to be made twice.
**Fix:** Parametrize a single `_price_on_or_before(conn, *, table, key_col, key_val, day)` helper.

## Removed-Behavior Audit

All five prior-round fixes (WR-01 stale-feed matchers, WR-02 dry-run write gate, WR-03 ledger path
join for writes, WR-04 Jakarta-local `recorded_at`, WR-05 step()-wrapped brief/scorecard calls) and
INF-01 (`BOOK_SUBJECT_CHECKS` export) are confirmed intact at HEAD and not reverted by the wave-1
worktree merges. No prior-phase behavior was removed or weakened.

## CLAUDE.md Conventions Audit

No violations found. No LLM/MCP client imported anywhere in `engine/brief/`, `engine/ledger/`, or
`scripts/daily_engine.py` (the module's own docstring asserts zero-token operation on a quiet
day). `ledger/README.md` explicitly documents the JSONL ledger as git-only authoritative — no
Postgres mirror, no dual-write. `store.py` uses `ruamel.yaml`, not PyYAML. `overrides.jsonl` is
opened in true append (`"a"`) mode.
