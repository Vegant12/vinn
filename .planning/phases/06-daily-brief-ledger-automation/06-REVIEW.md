---
phase: 06-daily-brief-ledger-automation
reviewed: 2026-08-22T00:00:00Z
depth: standard
files_reviewed: 13
files_reviewed_list:
  - engine/schema/override.py
  - scripts/record_override.py
  - engine/ledger/store.py
  - engine/ledger/grading.py
  - engine/brief/gaps.py
  - engine/brief/scorecard.py
  - engine/checks/ledger_coverage.py
  - engine/brief/contracts.py
  - engine/brief/render.py
  - engine/brief/load.py
  - scripts/daily_engine.py
  - engine/tests/test_daily_engine.py
  - .github/workflows/ci.yml
findings:
  critical: 0
  warning: 5
  info: 3
  total: 8
status: issues_found
---

# Phase 06: Code Review Report

**Reviewed:** 2026-08-22
**Depth:** standard (multi-angle: correctness, reuse, simplification, efficiency, altitude, CLAUDE.md conventions, removed-behavior)
**Files Reviewed:** 13
**Status:** issues_found

## Summary

The eight plans in Phase 6 are internally sound — every plan's own tests pass, mypy/ruff are
clean, and no CLAUDE.md architectural rule (dual-write, plane crossing, A/R-tier separation) is
violated. Two correctness findings are worth fixing before treating the daily engine as
production-ready: `load_stale_feeds` keys its `etl_run_log` lookup on a full `YYYY-MM-DD` date,
but at least the `ihsg` ETL source writes its run log keyed by `YYYY-MM` month — so a degraded
IHSG feed can never be detected by the brief's gap classifier, silently defeating BRIEF-08 for
that source. Separately, `--dry-run` on `scripts/daily_engine.py` does not actually prevent
`write_triggers`/`write_risk` from persisting rows to Postgres — only the ledger write and the
file/git-commit steps are gated — so a "preview" run mutates the database despite the flag's
documented behavior.

A third, lower-probability finding: `record_override.py` derives `recorded_at` from UTC rather
than Jakarta local time (unlike `daily_engine.py`, which correctly uses `JAKARTA_TZ`), which can
reject a legitimate same-day override near midnight WIB. The remaining findings are reuse/DRY
observations (a hand-copied `BOOK_CHECKS` frozenset that can drift from its source of truth,
several near-identical git-commit helpers across three scripts) and efficiency notes (the ledger
and conviction-scale files are parsed 2–3 times per daily run instead of once). None of these
block Phase 7; the two correctness findings should be fixed first since they affect what the
brief actually reports.

## Warnings

### WR-01: `load_stale_feeds` run_key format doesn't match all ETL sources' actual `etl_run_log` writes
**File:** `engine/brief/load.py:146`
**Issue:** `load_stale_feeds()` queries `etl_run_log WHERE run_key = %(run_key)s` using
`day.isoformat()` (a `YYYY-MM-DD` string) for every source. `engine/etl/ihsg.py` writes its
`etl_run_log` rows for `source='ihsg'` keyed by `f'{year:04d}-{month:02d}'` (a `YYYY-MM` month
string), not a day. A STALE/FAILED/PARTIAL `ihsg` run for the month therefore never matches this
lookup, so `'ihsg'` is never added to the stale-feed set and `FEED_TO_NAMESPACES`'s
`('ihsg' -> 'index_daily')` mapping never fires — the brief's Data-gaps section silently reports
`index_daily` as fine even when the feed is genuinely broken.
`engine/tests/test_brief_load.py::test_load_stale_feeds_excludes_ok_runs` masks this because it
seeds `_seed_etl_run_log(source='ihsg', run_key=DAY.isoformat(), ...)` — a `run_key` shape
production `ihsg.py` never actually writes.
**Fix:** Either normalize the lookup per-source (query by month for `ihsg`, by day for the
day-keyed sources), or standardize all ETL modules on one `run_key` granularity and update the
test fixture to match production's actual write shape.

### WR-02: `--dry-run` does not stop trigger/risk writes to Postgres
**File:** `scripts/daily_engine.py:130`
**Issue:** The `dry_run` check only guards the ledger write (line 139) and the file/git-commit
steps (line 170) — it does not wrap `write_triggers(conn, day=day)` / `write_risk(conn, day=day)`
at lines 130–133, which execute unconditionally and persist real `trigger`/`trigger_run`/
`risk_verdict` rows for the date. This contradicts the CLI help text's claim that `--dry-run`
"writes nothing."
**Fix:** Wrap the trigger/risk write calls in the same `dry_run` guard, or make them read-only
(evaluate without `write_date`'s DB write) when `--dry-run` is set.

### WR-03: `write_graded_fields` uses a bare relative ledger path instead of `repo_root`-joined
**File:** `scripts/daily_engine.py:142`
**Issue:** `store.write_graded_fields(store.LEDGER_PATH, ...)` resolves against the process's
current working directory, while the later `git add` check at line ~200 builds
`repo_root / store.LEDGER_PATH`. If `run_date()` is ever called with a `repo_root` that differs
from `cwd` (the parameter exists precisely to support that), the grade gets written to
`<cwd>/ledger/predictions.jsonl` while the commit step looks for it under `repo_root` — the
grading update silently never gets committed, and a rerun re-attempts grading against a ledger
that still shows the prediction ungraded. Masked in tests because `test_daily_engine.py`'s
`daily_repo` fixture always keeps `cwd == repo_root` via `monkeypatch.chdir`.
**Fix:** Build the ledger path as `repo_root / store.LEDGER_PATH` before passing it to
`write_graded_fields`, consistent with every other artifact path in `run_date`.

### WR-04: `record_override.py`'s `recorded_at` uses UTC instead of Jakarta local time
**File:** `scripts/record_override.py:103`
**Issue:** `recorded_at` is derived from `dt.datetime.now(dt.UTC).date()`, unlike
`scripts/daily_engine.py` which correctly uses `JAKARTA_TZ`. Near midnight WIB (UTC+7), the UTC
date is one day behind the local date. An operator recording a same-day override at, say, 00:30
WIB gets `recorded_at` dated the prior day, and `OverrideEntry._coherent` then rejects the entry
because `ts` (the overridden brief date) appears to be after `recorded_at`.
**Fix:** Use the same `JAKARTA_TZ`-aware `now()` pattern `daily_engine.py` already establishes.

### WR-05: Non-`step()`-wrapped brief/scorecard calls can suppress the entire brief on error
**File:** `scripts/daily_engine.py:151`
**Issue:** Unlike the trigger/risk/grading calls, `load_brief_inputs`, `compute_scorecard`, and
`render_scorecard` (lines 151–163) are not wrapped in the `step()` error-recording helper. An
exception here (e.g. a malformed `ledger/predictions.jsonl` line, or a missing
`policy/conviction-scale.yml`) propagates out of `run_date` entirely — `main()`'s per-date
try/except logs an error and moves to the next date, so **no brief file is written for that day
at all**, directly contradicting the module's own stated goal that "a day without a brief is
worse than a brief with a section saying the risk engine failed."
**Fix:** Wrap these calls in `step()` (or an equivalent) so a failure here still allows a
degraded brief to be committed, consistent with how the trigger/risk failure path already
behaves.

## Info

### INF-01: `BOOK_CHECKS` re-declares `risk_verdict.py`'s private check set by hand
**File:** `engine/schema/override.py:34`
**Issue:** `BOOK_CHECKS = frozenset({"top5_concentration", "correlated_cluster"})` duplicates
`engine/schema/risk_verdict.py`'s private `_BOOK_SUBJECT_CHECKS`, justified only by that name
being private. If a third whole-book check is ever added to `risk_verdict.py`, this copy goes
stale silently, letting an override for the new check validate against the wrong subject shape.
**Fix:** Export a public constant from `risk_verdict.py` and import it here instead of
re-declaring the set.

### INF-02: Ledger and conviction-scale files are re-parsed 2–3× per daily run
**Files:** `scripts/daily_engine.py:135,147,161`, `engine/brief/load.py:339,341`
**Issue:** `ledger/predictions.jsonl` is fully read and Pydantic-validated up to three times per
run (initial read, post-grading re-read, and again inside `load_brief_inputs`), and
`policy/conviction-scale.yml` is parsed twice (once for the scorecard, once inside
`load_brief_inputs`). The ledger is append-only and only grows, so this cost scales linearly with
history size on every single invocation.
**Fix:** Thread the already-loaded rows/scale through as parameters instead of having
`load_brief_inputs` re-read them.

### INF-03: Dead `tickers_by_security` dict build-then-discard in `ledger_coverage.py`
**File:** `engine/checks/ledger_coverage.py:82`
**Issue:** `find_uncovered` builds a full dict comprehension over all predictions and immediately
`del`s it a few lines later, with a comment claiming it aids "readability/documentation" — it is
never read.
**Fix:** Remove the dead build entirely.

## Removed-Behavior Audit

No prior-phase behavior was removed or weakened by this phase's changes.

## CLAUDE.md Conventions Audit

No violations found. No dual-write, no plane-boundary crossing, no A-tier rating emission, no
banned libraries, no PyYAML round-trip use for frontmatter-adjacent files.
