---
phase: 06-daily-brief-ledger-automation
plan: 02
subsystem: ledger
tags: [ledger, grading, LEDGER-04, postgres]
dependency-graph:
  requires: []
  provides:
    - engine/ledger/store.py (read_predictions, write_graded_fields, load_conviction_scale, graded_count)
    - engine/ledger/grading.py (find_matured, grade_matured)
  affects:
    - plan 06-08 (daily orchestrator wiring: calls find_matured/grade_matured then write_graded_fields)
tech-stack:
  added: []
  patterns:
    - "Validate-then-write: write_graded_fields builds the whole new file content in memory before touching disk, so a rejected patch leaves the file byte-identical"
    - "Read/compute/write separation: grading.py never imports or calls store.write_graded_fields; the orchestrator owns the write"
key-files:
  created:
    - engine/ledger/__init__.py
    - engine/ledger/store.py
    - engine/ledger/grading.py
    - engine/tests/test_ledger_store.py
    - engine/tests/test_daily_grading.py
  modified: []
decisions:
  - "Conviction-scale threshold and probability mapping are read only from policy/conviction-scale.yml via ConvictionScale/load_conviction_scale -- no literal duplicated anywhere in engine/ledger"
  - "grade_matured resolves matures_at to the greatest ohlcv/index_daily ts <= matures_at within a 10-calendar-day lookback (MAX_PRICE_LOOKBACK_DAYS), since matures_at is made_at + horizon_days calendar days and is frequently not a trading day"
  - "A prediction with no usable close is left ungraded (SkippedGrade with a field-naming reason) rather than graded against a substituted price"
metrics:
  duration: "~45 min"
  completed: 2026-08-22
---

# Phase 6 Plan 02: Ledger store and LEDGER-04 grading wiring Summary

Built the read/write layer for `ledger/predictions.jsonl` plus the maturity-scan-and-grade caller
that wires the existing pure `grade()` function into real Postgres price lookups.

## What was built

**`engine/ledger/store.py`**
- `read_predictions(path) -> tuple[PredictionRow, ...]` — returns `()` for a missing file;
  raises `LedgerFormatError` (naming the file and, where applicable, the line number) on a
  missing/duplicate trailing newline, a blank interior line, invalid JSON, or a schema
  violation. Reuses the exact trailing-newline-splitting idiom from
  `engine/checks/validate_ledger.py`.
- `write_graded_fields(path, updates)` — validates every update first (unknown-field rejection,
  unknown-id `KeyError`, already-graded `ValueError`) and only then rewrites the file in one
  shot, so a rejected update leaves the file byte-identical. Rebuilds every line via
  `row.model_copy(update=patch).model_dump_json()`, preserving line order, line count, and
  `PredictionRow`'s declared field order on every line — not just the rewritten ones.
- `ConvictionScale` (frozen dataclass) + `load_conviction_scale(path)` — reads
  `policy/conviction-scale.yml` via `ruamel.yaml.YAML(typ="safe")`, fails closed
  (`FileNotFoundError` propagates; missing keys raise `ValueError` naming the key and path).
  No threshold literal appears anywhere in the module.
- `graded_count(rows)` — count of rows with `graded_at is not None`.

**`engine/ledger/grading.py`**
- `find_matured(rows, *, today)` — pure, no I/O: `matures_at <= today AND graded_at IS NULL`,
  sorted by `(matures_at, ticker)` (D-10).
- `grade_matured(conn, rows, *, today, dry_run=False)` — for each matured row, resolves
  `ohlcv.close` for the ticker on-or-before `matures_at` and `index_daily.close` for
  `COMPOSITE` on-or-before both `made_at` and `matures_at`, using bound-parameter
  greatest-ts-within-lookback queries (`MAX_PRICE_LOOKBACK_DAYS = 10`). Calls the existing
  `grade()` and returns a `GradingOutcome(graded, skipped)`. A missing price produces a
  `SkippedGrade` naming the exact missing field/ticker/date, never a substituted price (D-11).
  One bad row does not abort the others. The zero-matured-rows path returns immediately and
  issues no query. **Does not write the ledger** — plan 06-08's orchestrator is responsible for
  calling the store module's ledger-rewrite function with
  `{g.prediction.id: g.patch() for g in outcome.graded}`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] mypy type-narrowing error in `write_graded_fields`**
- **Found during:** Task 1 verification (`uv run mypy engine/ledger/`)
- **Issue:** A `Mapping[str, object] | None` value assigned to a name already typed
  `Mapping[str, object]` in an earlier loop caused a mypy `[assignment]` then `[no-redef]` error.
- **Fix:** Renamed the second loop's local to `row_patch` with an explicit union annotation.
- **Files modified:** `engine/ledger/store.py`
- **Commit:** `4d79897`

**2. [Rule 1 - Bug] ruff E501/SIM300 lint failures**
- **Found during:** Task 2 verification
- **Issue:** A function signature line exceeded 100 columns; a test assertion had the constant
  on the left (Yoda condition).
- **Fix:** Wrapped the signature across two lines; swapped the assertion operand order.
- **Files modified:** `engine/ledger/grading.py`, `engine/tests/test_ledger_store.py`
- **Commits:** `91c7008`, `ffdf697`

**3. [Rule 1 - Bug] ruff I001 import-sort vs. plan's literal grep expectation**
- **Found during:** Task 2 verification
- **Issue:** The plan's acceptance criteria expect the literal substring
  `from engine.compute.grader import grade` in the file (for a grep check), but ruff's isort
  rule wants `GradedResult, grade` alphabetized on one line, and a `noqa` on the import line
  itself was not honored because ruff reports `I001` against the whole import block's first
  line. Two also-forbids the literal substring `write_graded_fields` from appearing anywhere in
  `grading.py`, including in prose comments referencing the caller's next step.
- **Fix:** Kept `from engine.compute.grader import grade, GradedResult` on one line (grade
  first) with the `noqa: I001` comment moved to the block's first line
  (`from __future__ import annotations`), and reworded the two docstring/comment mentions of
  `store.write_graded_fields` to describe the same behavior without the literal function name.
- **Files modified:** `engine/ledger/grading.py`
- **Commit:** `91c7008`

No architectural deviations. No auth gates encountered.

## Known Stubs

None. Both modules are fully implemented per the plan's `<behavior>` and `<action>` sections.

## Verification

```
uv run pytest engine/tests/test_ledger_store.py engine/tests/test_daily_grading.py -q
  -> 31 passed, 1 skipped (the @pytest.mark.integration test, no IDX_POSTGRES_TEST_DSN set)
uv run mypy engine/ledger/          -> Success: no issues found in 3 source files
uv run ruff check engine/ledger/    -> All checks passed!
uv run python -m engine.checks.validate_ledger  -> LEDGER-02 OK: 3 prediction row(s) valid.
git diff --stat ledger/predictions.jsonl -> empty (real ledger untouched by any test)
```

## Self-Check: PASSED

- FOUND: engine/ledger/__init__.py
- FOUND: engine/ledger/store.py
- FOUND: engine/ledger/grading.py
- FOUND: engine/tests/test_ledger_store.py
- FOUND: engine/tests/test_daily_grading.py
- FOUND commit 9d1bd74 (test: ledger store)
- FOUND commit 4d79897 (feat: ledger store)
- FOUND commit ffdf697 (style: lint fix)
- FOUND commit 3882c8b (test: grading)
- FOUND commit 91c7008 (feat: grading)
