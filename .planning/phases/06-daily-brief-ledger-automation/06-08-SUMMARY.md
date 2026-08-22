---
phase: 06-daily-brief-ledger-automation
plan: 08
subsystem: orchestration
tags: [daily-brief, ledger-grading, ci, runbook]
dependency-graph:
  requires: ["06-02", "06-04", "06-05", "06-06", "06-07"]
  provides: ["scripts/daily_engine.py", "engine/tests/test_phase6_coverage.py", "daily-engine CI job"]
  affects: [".github/workflows/ci.yml", "RUNBOOK.md"]
tech-stack:
  added: []
  patterns:
    - "step() containment wrapper: a per-step try/except that records the exception string
      and returns None, letting the run continue -- copied from
      engine/triggers/engine.py::evaluate_date's per-ticker try/except, generalized to
      per-pipeline-stage"
    - "git add of an explicit, hardcoded path list (never -A/directory), gated by
      `git diff --cached --quiet` before commit, to make a no-op rerun produce zero commits"
key-files:
  created:
    - scripts/daily_engine.py
    - engine/tests/test_daily_engine.py
    - engine/tests/test_phase6_coverage.py
  modified:
    - .github/workflows/ci.yml
    - RUNBOOK.md
decisions:
  - "DailyRunOutcome carries an extra `decisions` field (count of decisions_needed +
    breaches) beyond the plan's listed field set, so `_summarize()` can print the
    `decisions=` column the plan's CLI summary format specifies without recomputing it from
    discarded BriefInputs."
metrics:
  duration: "~55 minutes"
  completed: "2026-08-22"
---

# Phase 6 Plan 08: The daily orchestrator Summary

One command (`scripts/daily_engine.py`) composes the Phase 5 trigger and risk engines,
LEDGER-04's maturity-grading scan, and the Phase 6 brief/scorecard renderers into a single
committed run per trading date, with every step after trigger evaluation isolated so a broken
risk or grading step never costs the day its brief.

## What was built

**`scripts/daily_engine.py`** — `run_date(conn, *, day, repo_root, generated_at, dry_run)` runs,
in fixed order: `engine.triggers.engine.write_date` → `engine.risk.engine.write_date` →
`engine.ledger.grading.grade_matured` (+ `store.write_graded_fields` when something matured) →
`engine.brief.load.load_brief_inputs` → `render_brief` → `render_scorecard`. Every stage after
trigger evaluation runs through a local `step()` closure that catches `Exception`, appends
`"{name}: {exc}"` to an `errors` tuple, and returns `None` so the pipeline continues — matching
the trigger engine's own per-ticker containment pattern, generalized to per-pipeline-stage.
`load_brief_inputs` is deliberately NOT wrapped: an unassemblable `BriefInputs` means there is
nothing to render, and that exception propagates to `main`'s per-date try/except instead.

On a non-`dry_run` call, both `reports/daily/{day}.md` and `reports/scorecard.md` are written,
then `git add` stages exactly those two paths (plus `ledger/predictions.jsonl` if it exists) —
never `-A`, never a directory (T-06-33). `git diff --cached --quiet` gates the commit: a
byte-identical rerun stages nothing new, so the diff is empty and no commit happens
(`committed=False`, T-06-39). The commit subject is `brief(BRIEF-01): {date} NO CHANGE` or
`brief(BRIEF-01): {date} ACTION REQUIRED ({n})`, built from a date and two literals only — no
operator or database free text ever reaches the `subprocess.run` argv, and every subprocess call
uses an argv list with the `shell=True` default never invoked (T-06-37).

`main(argv)` mirrors `engine/triggers/engine.py::main`'s shape exactly: one shared
`db.connect(args.dsn)` for the whole run, `--date` or `--start`/`--end` resolved through
`calendar.trading_days_between` (never a weekday calculation), a per-date try/except that
continues past a failing date, and `return 1 if had_error else 0`.

**`engine/tests/test_phase6_coverage.py`** — a skip-when-absent integration suite (10
`@pytest.mark.integration` tests + 1 plain unit test) asserting every Phase 6 ROADMAP criterion
against real artifacts on disk and in Postgres: GOV-05 header + `pipeline: daily-brief` on every
`reports/daily/*.md`; every filename is a real `trading_days` date; at most one file per date; all
seven standing sections present; no `STRUCTURAL_FIELD_PREFIXES` field or `T_COMMODITY` ever
rendered; the scorecard's graded count matches `store.graded_count(store.read_predictions())`; the
`UNCALIBRATED` banner present iff below `load_conviction_scale().uncalibrated_until_graded`; every
`ledger/overrides.jsonl` line validates against `OverrideEntry` with a non-blank reason; and any
`RATING CHANGE REFUSED` block names a real `TRIGGER_IDS` member. Every test skips (never fails)
when its input is absent, mirroring `test_phase5_coverage.py`'s `live_conn` fixture verbatim
(`IDX_POSTGRES_DSN` preferred, `IDX_POSTGRES_TEST_DSN` fallback, schema idempotently reapplied,
nothing truncated).

**CI** — a `daily-engine` job added to `.github/workflows/ci.yml` between `trigger-replay` and
`trig05-no-journal`, with the same `postgres:18` service block as the other integration jobs,
running the full Phase 6 test set (`test_brief_render.py`, `test_brief_gaps.py`,
`test_brief_load.py`, `test_scorecard.py`, `test_ledger_store.py`, `test_daily_grading.py`,
`test_ledger_coverage.py`, `test_record_override.py`, `test_daily_engine.py`) plus
`test_phase6_coverage.py`, both with `--run-integration`. `git diff --stat .github/workflows/ci.yml`
shows only 39 insertions, no deletions — the existing `LEDGER-07` step from plan 06-05 was read
and left untouched.

**`RUNBOOK.md`** — two new sections, `## Phase 6 — the daily brief` (produce/backfill/preview/
rerun-safety/record-an-override/respond-to-LEDGER-07/respond-to-RATING-CHANGE-REFUSED, each with
copy-pasteable commands) and `## Known limits (Phase 6)` (tracked-universe-only foreign net,
`T_COMMODITY` structural inertness, Level-class triggers with no subject, the multi-year
UNCALIBRATED scorecard window, `MAX_PRICE_LOOKBACK_DAYS`'s grading limit, and Phase 7 scheduling
scope), following the existing Phase 5 sections' structure and tone.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 — blocking issue] `sys.modules` registration required before `exec_module` for a
module containing a `@dataclass`**
- **Found during:** Task 1, writing `engine/tests/test_daily_engine.py`
- **Issue:** Loading `scripts/daily_engine.py` via `importlib.util.spec_from_file_location` +
  `module_from_spec` + `exec_module`, matching `test_manual_ca_entry.py`'s loader exactly, crashed
  at collection with `AttributeError: 'NoneType' object has no attribute '__dict__'`.
  `dataclasses._process_class` resolves string annotations by looking up
  `sys.modules[cls.__module__]`; `manual_ca_entry.py` has no dataclass so this never surfaced
  there, but `daily_engine.py`'s `DailyRunOutcome` does.
- **Fix:** Assign `sys.modules["daily_engine"] = de` immediately after `module_from_spec` and
  before `exec_module`, both in the test file's module-level loader and inside the subprocess
  script used by the zero-token-import test.
- **Files modified:** `engine/tests/test_daily_engine.py`
- **Commit:** a1d797f

### Not investigated further (environment limitation, not a deviation)

This sandbox has no running Docker/Postgres daemon (`docker ps` fails to reach the daemon socket).
Every `@pytest.mark.integration` test in `engine/tests/test_daily_engine.py` (9 tests) and
`engine/tests/test_phase6_coverage.py` (10 tests) was written against the real seeding patterns
used by `test_risk_engine.py` (`db.upsert_many` against `index_daily`/`ohlcv`/`indicators`/
`ticker_flags`, real `positions/*.md` via `frontmatter`/`HANDLER`) and the real config-loading
contracts (`policy/`/`universe/` copied from the repo root into the scratch git repo, since
`engine.ledger.store`, `engine.triggers.mutes`, `engine.risk.portfolio`,
`engine.risk.grandfather` and `engine.schema.tracked_universe` all resolve their default paths
relative to the current working directory). They were verified statically: both files import
cleanly, `ruff check` and `mypy` pass clean on both, and running `pytest -q` (no
`--run-integration`) shows all 19 integration tests skipping cleanly with the standard
`IDX_POSTGRES_TEST_DSN unset` reason and zero unit-test failures. They were not executed against
a live Postgres in this environment and should be run with `docker compose up -d postgres` before
being trusted as green.

## Known Stubs

None. No hardcoded empty value, placeholder text, or unwired data source was introduced.

## Threat Flags

None. All five files touched (`scripts/daily_engine.py`, two test files, `.github/workflows/ci.yml`,
`RUNBOOK.md`) implement exactly the trust boundaries and mitigations already named in the plan's
`<threat_model>` (T-06-33..39) — no new network endpoint, auth path, file-access pattern, or
schema change at a trust boundary was introduced.

## Self-Check: PASSED

- FOUND: scripts/daily_engine.py
- FOUND: engine/tests/test_daily_engine.py
- FOUND: engine/tests/test_phase6_coverage.py
- FOUND: commit a1d797f (feat(06-08): scripts/daily_engine.py)
- FOUND: commit 6ed1475 (test(06-08): Phase 6 live coverage suite and daily-engine CI job)
- FOUND: commit cf75d54 (docs(06-08): RUNBOOK)
- `.github/workflows/ci.yml` contains `daily-engine:` exactly once, positioned between
  `trigger-replay:` and `trig05-no-journal:`
- `RUNBOOK.md` contains `## Phase 6 — the daily brief` and `## Known limits (Phase 6)` exactly
  once each
