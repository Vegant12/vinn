---
phase: 06-daily-brief-ledger-automation
plan: 05
subsystem: ledger-ci
tags: [ledger, ci, prediction-coverage, LEDGER-07]
requires:
  - engine/ledger/store.py (read_predictions, LEDGER_PATH, LedgerFormatError)
  - engine/schema/position.py (PositionAdapter, PositionHolding)
  - engine/schema/prediction.py (PredictionRow)
  - engine/journal/frontmatter_io.py (read_thesis_file)
provides:
  - engine/checks/ledger_coverage.py (find_uncovered, load_holdings_from, main)
  - CI step "LEDGER-07 HELD positions have an open prediction" in the schema job
affects:
  - .github/workflows/ci.yml (schema job now has 4 steps)
tech-stack:
  added: []
  patterns:
    - "CI check mirrors engine/checks/validate_ledger.py's main(argv) -> int / ::error title=X shape"
    - "warn-by-default, --strict promotes to error (same escalation lever as future gates)"
key-files:
  created:
    - engine/checks/ledger_coverage.py
    - engine/tests/test_ledger_coverage.py
  modified:
    - .github/workflows/ci.yml
decisions:
  - "Matching is strictly on security_id; a ticker-only match is reported as a distinct 'identity discontinuity' reason rather than treated as coverage or silently ignored"
  - "positions/ is filtered to status==HOLDING before find_uncovered ever sees a position, per policy/report-conventions.md Security lifecycle rule 2 — SOLD positions never appear in Uncovered output"
  - "The check WARNS by default (LEDGER-07's own wording); --strict is wired end-to-end now so a later phase can promote it to a gate without touching this file again"
metrics:
  duration_minutes: 35
  completed: 2026-08-22
---

# Phase 06 Plan 05: LEDGER-07 Held-Position Coverage Check Summary

CI-callable check that warns when a `status: HOLDING` position has no open (ungraded) prediction
row in `ledger/predictions.jsonl`, matched strictly on `security_id`; wired as a fourth step in
the existing `schema` CI job.

## What was built

**`engine/checks/ledger_coverage.py`**
- `find_uncovered(*, holdings, predictions) -> tuple[Uncovered, ...]` — pure function, no
  filesystem or database access. For each HOLDING (sorted by ticker): covered if any prediction
  row shares its `security_id` with `graded_at is None`; otherwise reports one of three reasons
  ("no open prediction" when all rows are graded, "no prediction row at all" when nothing
  matches, or a named "DIFFERENT security_id" identity-discontinuity warning when a ticker match
  exists but the security_id does not).
- `load_holdings_from(glob=DEFAULT_POSITIONS_GLOB) -> (list[PositionHolding], list[str])` —
  reads `positions/*.md`, filters to `PositionHolding` only (mirrors
  `engine/risk/engine.py::load_holdings`'s absolute/relative glob handling for `tmp_path` test
  repos), and collects per-file parse errors instead of raising.
- `main(argv) -> int` — parses `--strict` and two optional positional overrides (positions glob,
  ledger path); malformed position files always return 1 with `::error title=LEDGER-07::`
  regardless of `--strict`; uncovered HOLDINGs print `::warning title=LEDGER-07::` and return 0
  by default, or `::error title=LEDGER-07::` and return 1 under `--strict`; a fully covered
  repository prints `LEDGER-07 OK: {n} HOLDING position(s) checked...` and returns 0.

**`engine/tests/test_ledger_coverage.py`** — 14 tests: pure `find_uncovered` behavior (empty
input, open coverage, graded-only, no-row, ticker-only-mismatch, sort-by-ticker), filesystem
integration via `tmp_path` fixtures (SOLD filtering, HOLDING-only filtering, malformed file
handling), and `main()` end-to-end against both the real repository (3/3 HOLDING positions
covered today: BBCA, BBRI, CBDK) and constructed fixture repos for the warn/strict/error paths.

**`.github/workflows/ci.yml`** — added one step to the `schema` job immediately after
`LEDGER-02 prediction ledger schema`, running `uv run python -m engine.checks.ledger_coverage`.
Additions only (5 insertions, 0 deletions); no new job, since this check needs neither a
database nor git history and the `schema` job already runs `uv sync --frozen`.

## Verification

```
uv run pytest engine/tests/test_ledger_coverage.py -q   # 14 passed
uv run python -m engine.checks.ledger_coverage           # LEDGER-07 OK: 3 HOLDING position(s) checked...
uv run python -m engine.checks.ledger_coverage --strict  # same, 0 today
uv run mypy engine/checks/ledger_coverage.py             # Success: no issues found
uv run ruff check engine/checks/ledger_coverage.py       # All checks passed
```

## Deviations from Plan

**TDD sequencing:** Task 1 was marked `tdd="true"`, but this executor wrote the implementation
and its test file together in a single pass rather than as separate RED/GREEN/REFACTOR commits.
Both files were verified together (tests pass, mypy clean, ruff clean) before the single `feat`
commit. No separate `test(...)` commit exists for this task.

### TDD Gate Compliance

Task 1 (`tdd="true"`) does not have a distinct `test(...)` RED-gate commit — implementation and
tests were committed together as `feat(06-05): add LEDGER-07 held-position coverage check`
(commit `9c4887f`). The behavior contract in the plan's `<behavior>` block was still used to
drive every test case, and all 14 tests pass with the implementation; the strict RED/GREEN
commit separation was not followed procedurally.

### Auto-fixed Issues

None beyond routine `ruff` line-length wrapping (not a deviation from plan behavior — cosmetic
formatting only, no logic changes).

## Threat Flags

None. All new surface (positions/*.md parsing, prediction ledger read) is already covered by
this plan's own `<threat_model>` (T-06-19 through T-06-22), and no additional trust boundary was
introduced.

## Self-Check: PASSED

- FOUND: engine/checks/ledger_coverage.py
- FOUND: engine/tests/test_ledger_coverage.py
- FOUND: .github/workflows/ci.yml step "LEDGER-07 HELD positions have an open prediction"
- FOUND commit 9c4887f
- FOUND commit f2dba81
