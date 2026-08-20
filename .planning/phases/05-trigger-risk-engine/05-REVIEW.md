---
phase: 05-trigger-risk-engine
reviewed: 2026-08-20T00:00:00Z
depth: standard
files_reviewed: 20
files_reviewed_list:
  - .github/workflows/ci.yml
  - RUNBOOK.md
  - engine/tests/test_phase5_coverage.py
  - scripts/check_ci_phase5.py
  - engine/checks/ruleset_lock.py
  - engine/risk/engine.py
  - engine/risk/checks.py
  - engine/risk/book.py
  - engine/risk/grandfather.py
  - engine/risk/version.py
  - engine/triggers/engine.py
  - engine/triggers/positions.py
  - engine/triggers/mutes.py
  - engine/triggers/replay.py
  - engine/triggers/thresholds.py
  - engine/schema/mute.py
  - policy/grandfathered_breaches.yml
  - policy/IPS.md
  - infra/schema.sql
  - scripts/capture_replay_fixtures.py
findings:
  critical: 0
  warning: 4
  info: 8
  total: 12
status: issues_found
---

# Phase 05: Code Review Report

**Reviewed:** 2026-08-20
**Depth:** standard (multi-angle: correctness, reuse, simplification, efficiency, altitude, CLAUDE.md conventions, removed-behavior)
**Files Reviewed:** 20
**Status:** issues_found

## Summary

Phase 05's own gates (ruleset lock, TRIG-06 replay, RISK-04 grandfather logic) are sound in the
common case, but two findings are worth fixing before relying on them unattended: the new
append-only ruleset-lock CI step has no `pull_request`-vs-`push` guard, so on a PR it silently
compares the checked-out file to itself and passes even when an existing lock entry was edited or
deleted — exactly the tampering it exists to catch. Separately, `write_date` in both the risk and
trigger engines deletes/skips stale rows based on the live git HEAD's holdings rather than
point-in-time holdings, so rerunning either engine for a *past* date after a position has since
been sold can silently erase (risk engine) or permanently orphan (trigger engine) that position's
legitimately-produced historical rows — untested for the historical-backfill case, only for
same-day reruns. A third finding (`check_sector`'s case-sensitive grouping) could let a real
sector-concentration breach evade the cap if two holdings' `sector` strings differ only in case —
low-probability today with 3 positions and no such collision, but worth a one-line fix
(`.strip().lower()`, mirroring what `grandfather_for` already does).

The remaining findings are reuse/duplication and efficiency observations, all real but low-impact
for a personal, single-user, 3-position system: CLI driver logic and holdings-loading are
near-duplicated between `engine/risk/engine.py` and `engine/triggers/engine.py`; three call sites
hand-roll the same YAML-load-and-validate boilerplate; `_load_macro` reruns identical queries once
per ticker instead of once per date; and `policy/grandfathered_breaches.yml`/`policy/IPS.md`
record the same three exceptions with no automated parity check. None of these block Phase 6-7.

## Warnings

### WR-01: Ruleset-lock append-only CI check has no push/pull_request guard — FIXED
**File:** `.github/workflows/ci.yml:75`
**Status:** Fixed 2026-08-20 — added the same `if: github.event_name == 'push' &&
!github.event.created && !github.event.forced` guard already used by the STATE-07 event-log step
immediately above it. The check now skips (visibly, as `skipped` in the CI UI) on `pull_request`
events instead of silently comparing the file to itself.
**Issue:** The new "TRIG-06 ruleset lock is append-only" step passes `github.event.before` to
`engine/checks/ruleset_lock.py` unguarded, unlike the STATE-07 event-log step immediately above it
(`if: github.event_name == 'push' && !github.event.created && !github.event.forced`). On a
`pull_request` run (the repo triggers on `[push, pull_request, workflow_dispatch]`),
`github.event.before` is empty; `_show("", path)` resolves to the PR's own checked-out content
(same as `after`), so `verify_append_only()` compares the file to itself and reports zero problems
regardless of what actually changed — a PR that edits or deletes an existing lock entry passes CI
silently.
**Fix:** Gate the step the same way the event-log step is gated: `if: github.event_name == 'push'
&& !github.event.created && !github.event.forced`, or explicitly skip/no-op the append-only check
on `pull_request` events with a comment explaining why.

### WR-02: `risk.engine.write_date`'s stale-row DELETE uses live holdings, not point-in-time holdings
**File:** `engine/risk/engine.py:211`
**Issue:** The stale-row `DELETE ... NOT EXISTS` is scoped to `(check_id, subject)` pairs from the
*current* run, and the current run's holdings always come from `load_holdings()` reading the live
git HEAD — never the holdings as they stood on the historical `day` being written. Rerunning
`write_date` for a past date after a position has since been sold (e.g. a backfill spanning the
sale date) silently deletes that ticker's legitimately-computed historical `risk_verdicts` rows for
that past date. Only the same-day rerun-after-sale case is tested
(`test_rerun_after_a_position_is_sold_removes_its_rows`); a rerun for a date *prior to* the sale is
untested and undocumented.
**Fix:** Either document this as a known, accepted limitation (matching the existing "no
point-in-time holdings" caveat already noted elsewhere in Phase 5), or scope the stale-row DELETE
to holdings CSV/snapshot as-of `day` if that ever becomes available. For now, flag it in
`RUNBOOK.md`'s known-limits register so a future backfill doesn't lose data by surprise.

### WR-03: `triggers.engine.write_date` never cleans stale rows for a ticker dropped from holdings
**File:** `engine/triggers/engine.py:461`
**Issue:** Unlike `engine/risk/engine.py`'s `write_date` (blanket per-date DELETE via `NOT EXISTS`),
the trigger engine's `write_date` only issues per-ticker DELETEs for tickers present in the current
run's `outcome.results` — i.e. tickers currently HOLDING. A ticker sold and removed from
`load_holdings()` never has its stale `triggers` rows for a given date touched again on any future
rerun, even after a `TRIGGER_RULESET_VER` bump, which is an undocumented asymmetry with the risk
engine's own cleanup semantics for the identical scenario.
**Fix:** Either align the two engines' cleanup semantics (blanket per-date delete-then-insert in
both, accepting WR-02's tradeoff), or document the asymmetry explicitly as intentional in both
modules' docstrings so a future reader doesn't assume they behave the same way.

### WR-04: `check_sector` groups by raw, case-sensitive `sector` string
**File:** `engine/risk/checks.py:105`
**Issue:** `sectors.setdefault(position.sector, []).append(...)` buckets holdings by the exact
frontmatter string, while `sector: str` is unconstrained free text (`engine/schema/position.py`)
and `grandfather_for` (`engine/risk/grandfather.py`) already normalizes case when matching sector
names — implying casing drift is anticipated elsewhere but not here. Two positions entered as
`"Financials"` and `"financials"` would split into separate buckets and could jointly breach
`SECTOR_CAP_PCT` while each bucket individually shows PASS.
**Fix:** Normalize with `.strip().lower()` (or a shared canonicalization helper) before using
`sector` as the grouping key, mirroring `grandfather_for`'s existing normalization.

## Info

### IN-01: Ruleset lock only hashes `thresholds.py` constants, not rule logic
**File:** `engine/checks/ruleset_lock.py:33`
**Issue:** `thresholds_digest()`/`verify_current()` hash only public constants in
`engine/triggers/thresholds.py`. A rule-logic change in `engine/triggers/engine.py` or `rules.py`
(e.g. changing which fields a comparator diffs) is invisible to the lock and can land with CI green
and no `TRIGGER_RULESET_VER` bump — the same Pitfall-8 failure the lock exists to prevent, via a
path it doesn't cover.
**Fix:** Document as a known scope limitation in `RUNBOOK.md`'s threshold-change discipline
("changing rule *logic*, not just constants, also requires a manual version bump — the lock cannot
detect this"), or extend the digest to also hash `rules.py`'s AST/source if stronger coverage is
wanted later.

### IN-02: `FlagsSnapshot` imported from `engine.triggers.context` into `engine/risk/book.py`
**File:** `engine/risk/book.py:14`
**Issue:** Creates a real import dependency from the risk plane onto the triggers plane for a
shared type, despite the rest of the phase deliberately keeping the two planes independent (no
journal dependency, separate ruleset-version stamps, TRIG-05's own git-only design).
**Fix:** Move `FlagsSnapshot` to `engine/schema/` so both planes depend on a shared schema module
instead of one depending on the other. Low priority — no current breakage, just an avoidable
coupling.

### IN-03: CLI driver logic duplicated between the two engines
**File:** `engine/risk/engine.py:277`
**Issue:** `_parse_args`/`main`/`_summarize` in `engine/risk/engine.py` closely mirror the
equivalent functions in `engine/triggers/engine.py` (argparse setup, `--date`/`--start`/`--end`
resolution, per-date try/except-continue loop, summary print) — roughly 60 lines duplicated.
**Fix:** Extract a shared `engine/etl`-style CLI helper (parse dates, run-per-date loop) both
engines call into, if a third engine with the same shape is ever added. Not urgent for two engines.

### IN-04: `load_holdings` reimplemented independently in the risk engine
**File:** `engine/risk/engine.py:46`
**Issue:** Duplicates `engine/triggers/positions.py::load_holdings` (TRIG-05) with a different
glob-handling strategy and a list instead of a tuple return — the two have already drifted in sort
order and return type.
**Fix:** Have `engine/risk/engine.py` import and reuse `engine.triggers.positions.load_holdings`
directly, given the two are meant to read the identical HOLDING set.

### IN-05: `--start`/`--end` CLI loops re-load static per-run data every date
**File:** `engine/risk/engine.py:300`, `engine/triggers/engine.py:570`, `engine/triggers/replay.py:148`
**Issue:** Per-date loops call `write_date`/`evaluate_date` without hoisting `holdings`,
`portfolio`, `mutes`, so each iteration reloads and reparses `positions/*.md`, `policy/IPS.md`, and
`policy/muted_triggers.yml` from disk — files that don't change within a single backfill run. A
252-day replay does ~252x redundant reads/parses of files that are effectively constant for the
whole run. `replay.py` already hoists holdings and floors but not `mutes`/`portfolio`, suggesting
the gap was an oversight rather than a deliberate choice.
**Fix:** Load holdings/portfolio/mutes once before the date loop and pass them through, as
`replay.py` already does for holdings/floors.

### IN-06: `_load_macro` recomputed once per ticker instead of once per date
**File:** `engine/triggers/engine.py:305`
**Issue:** `build_facts`'s per-position loop calls `_load_macro` (itself up to 5 queries) once per
ticker per date, even though the result depends only on `day`. For M holdings over a 252-day
replay, identical BI-rate/USDIDR lookups run M times instead of once — thousands of redundant
round trips at scale, none currently large enough to matter with 3 positions.
**Fix:** Cache `_load_macro`'s result per `day` across the per-ticker loop within `evaluate_date`.

### IN-07: YAML-load-and-validate boilerplate duplicated across three policy loaders
**File:** `engine/risk/grandfather.py:24`, `engine/triggers/mutes.py:20`, (existing)
`engine/etl/auto_rejection.py::load_regimes`
**Issue:** The same `target = path or DEFAULT_PATH; YAML(typ="safe").load(fh);
Adapter.validate_python(raw)` sequence exists three times, including one (`mutes.py`) whose own
docstring claims to "mirror" `auto_rejection.py`'s shape rather than extracting a shared loader.
**Fix:** Extract a small `load_yaml_policy_file(path, default, adapter)` helper in `engine/schema/`
or `engine/etl/` that all three (and any future policy file) call.

### IN-08: `policy/grandfathered_breaches.yml` and `policy/IPS.md`'s prose table can silently diverge
**File:** `policy/grandfathered_breaches.yml:1`
**Issue:** The three grandfathered exceptions are recorded twice by hand — once as YAML consumed by
`engine/risk/grandfather.py`, once as prose in `IPS.md`'s "Grandfathered Breaches" table — with no
automated check that the two agree.
**Fix:** Add a lightweight CI/test assertion that the tickers and tolerances in
`grandfathered_breaches.yml` are also named in `IPS.md`'s table, or generate the `IPS.md` table
section from the YAML.

---
_Reviewed: 2026-08-20_
_Reviewer: Claude (gsd-code-reviewer, multi-angle)_
_Depth: standard_
