---
phase: 06-daily-brief-ledger-automation
plan: 04
subsystem: ledger-scorecard
tags: [ledger, scorecard, gov-05, calibration]
requires:
  - engine/ledger/store.py (read_predictions, load_conviction_scale, ConvictionScale)
  - policy/conviction-scale.yml (uncalibrated_until_graded, conviction_probability)
provides:
  - engine/brief/scorecard.py (ScorecardStats, Bucket, compute_scorecard, render_scorecard, UNCALIBRATED_BANNER)
  - reports/scorecard.md (first committed scorecard)
affects:
  - future daily-engine wiring that regenerates reports/scorecard.md
tech-stack:
  added: []
  patterns:
    - "Pure aggregation function (no I/O) taking rows+scale as arguments, mirroring engine/compute/grader.py's pure-function discipline"
    - "Markdown rendered as list[str] joined with '\\n' plus one trailing newline, no templating library"
key-files:
  created:
    - engine/brief/scorecard.py
    - engine/tests/test_scorecard.py
    - reports/scorecard.md
    - .planning/phases/06-daily-brief-ledger-automation/deferred-items.md
  modified: []
decisions:
  - "D-13 (revised 2026-08-22) honored: threshold and conviction probabilities read exclusively from policy/conviction-scale.yml via ConvictionScale; no literal 20/0.78/0.87 in scorecard.py; policy/IPS.md untouched"
metrics:
  duration: "~35 min"
  completed: "2026-08-22"
---

# Phase 6 Plan 04: Prediction Scorecard Generator Summary

Pure-function aggregation over `ledger/predictions.jsonl`'s graded rows (`compute_scorecard`) plus
a deterministic markdown renderer (`render_scorecard`) that emits `reports/scorecard.md` with a
GOV-05 provenance header and an UNCALIBRATED banner driven entirely by
`policy/conviction-scale.yml`'s declared threshold.

## What was built

- `engine/brief/scorecard.py`:
  - `Bucket` and `ScorecardStats` frozen dataclasses. `Bucket.hit_rate` and
    `ScorecardStats.hit_rate` return `None` (never `0.0`) when the denominator is zero.
  - `compute_scorecard(*, rows, scale)`: no I/O. Splits rows into `graded_rows` (graded_at not
    None) and `scored_rows` (graded AND hit is not None — HOLD rows are graded but excluded per
    Phase 4 D-05). Produces `by_rating_side` as always-two buckets (BUY/STRONG_BUY,
    SELL/STRONG_SELL, even at zero) and `by_conviction` as present-levels-only buckets carrying
    `declared_probability` from the scale.
  - `render_scorecard(stats, *, generated_at)`: emits the exact five-line GOV-05 header
    (`model_version: deterministic`, `generated_at`, `pipeline: scorecard`), the UNCALIBRATED
    banner (only when `stats.uncalibrated`), an `## Overall` metrics table, `## By rating side`
    (always two rows), and `## By conviction` (present-levels rows or an italic empty-state row).
    `n/a` for undefined rates, never `0%`. Deterministic (same input -> byte-identical output),
    ends with exactly one trailing newline, no `\r`.
- `engine/tests/test_scorecard.py`: 35 tests covering aggregation edge cases (empty ledger, real
  3-row ledger, 4-row graded fixture with HOLD exclusion, both-sides-always-present, present-only
  conviction buckets, exact-threshold boundary), rendering behaviours (header, banner
  present/absent, tables, `n/a`, FORBIDDEN_WORDS vocabulary parametrized test, determinism,
  newline/CR discipline), and a static-source check that the module imports neither `psycopg` nor
  `subprocess`.
- `reports/scorecard.md`: generated from the real ledger (3 predictions, 0 graded) and committed —
  UNCALIBRATED, 0 of 20 graded predictions.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Plan's example closing sentence violated its own FORBIDDEN_WORDS test**
- **Found during:** Task 2 implementation
- **Issue:** The plan's literal example markdown ("it does not say whether it was good") contains
  the word "good", which the plan's own `FORBIDDEN_WORDS` test (and the acceptance-criteria grep
  `grep -icE 'good|poor|improving|recommend|should'`) requires to be absent from the rendered
  output. Using the example verbatim would make the module fail its own mandated test.
- **Fix:** Reworded the closing line to "Counts only. This file states what happened; it draws no
  conclusions." — preserves LEDGER-05's intent without the forbidden word.
- **Files modified:** engine/brief/scorecard.py
- **Commit:** b80afaa

### Out-of-scope discoveries (logged, not fixed)

- `engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates` fails on the
  plan's base commit (`b168dd2`), unrelated to any file this plan touches. Logged in
  `.planning/phases/06-daily-brief-ledger-automation/deferred-items.md`, not fixed (scope
  boundary).

## Verification

- `uv run pytest engine/tests/test_scorecard.py -q` — 35 passed
- `uv run mypy engine/brief/` — Success: no issues found in 3 source files
- `uv run ruff check engine/brief/` — All checks passed
- `uv run python -m engine.checks.repo_hygiene` — GOV-02 OK: 473 tracked blobs clean
- `git diff --stat policy/IPS.md` — empty (D-13 revised: no new threshold in IPS.md)
- Acceptance-criteria greps for both tasks (no hardcoded `20`/`0.78`/`0.87`, no psycopg/subprocess
  import, exact GOV-05 header lines, `Graded (matured) | 0`, exact UNCALIBRATED banner text, `n/a`
  present, zero forbidden-word hits, trailing `0a` newline, zero `\r`) all pass.

## Self-Check: PASSED

- FOUND: engine/brief/scorecard.py
- FOUND: engine/tests/test_scorecard.py
- FOUND: reports/scorecard.md
- FOUND commit 5e5647a (test)
- FOUND commit b80afaa (feat: compute_scorecard)
- FOUND commit 6c210b6 (feat: render_scorecard + reports/scorecard.md)

## TDD Gate Compliance

- RED: `5e5647a test(06-04): add failing tests for scorecard aggregation and rendering` — verified
  failing (ModuleNotFoundError) before commit.
- GREEN: `b80afaa feat(06-04): implement compute_scorecard aggregation (LEDGER-05)` and
  `6c210b6 feat(06-04): render_scorecard, GOV-05 header, first committed reports/scorecard.md
  (LEDGER-06)` — verified passing after each commit.
- No separate REFACTOR commit was needed.
