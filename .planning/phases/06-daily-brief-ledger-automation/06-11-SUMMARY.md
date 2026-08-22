---
phase: 06-daily-brief-ledger-automation
plan: 11
subsystem: override-schema-and-cli
tags: [gap-closure, timezone, mypy, drift-prevention]
requires:
  - engine/schema/risk_verdict.py
  - engine/schema/override.py
  - scripts/record_override.py
provides:
  - engine/schema/risk_verdict.py::BOOK_SUBJECT_CHECKS (public export)
  - Jakarta-local recorded_at computation in scripts/record_override.py
affects:
  - engine/schema/override.py::BOOK_CHECKS
tech-stack:
  added: []
  patterns:
    - "Public re-export of a private module-level constant instead of hand-copying it in a
       dependent module (BOOK_SUBJECT_CHECKS)"
    - "dt.datetime.now(JAKARTA_TZ) for any operator-facing recorded_at/generated_at timestamp,
       matching scripts/daily_engine.py's existing pattern"
key-files:
  created: []
  modified:
    - engine/schema/risk_verdict.py
    - engine/schema/override.py
    - scripts/record_override.py
    - engine/tests/test_record_override.py
decisions:
  - "Kept the local name BOOK_CHECKS in override.py rather than renaming call sites to
     BOOK_SUBJECT_CHECKS directly -- nothing outside the module references BOOK_CHECKS, and the
     shorter local name reads better inside _coherent."
metrics:
  duration: "~15m"
  completed: "2026-08-22"
---

# Phase 06 Plan 11: Override Schema Drift Fix and CLI Timezone Fix Summary

Public `BOOK_SUBJECT_CHECKS` export replaces a hand-copied frozenset in `override.py`, and
`scripts/record_override.py` now stamps `recorded_at` from Jakarta local time instead of UTC,
closing a near-midnight-WIB false-rejection bug plus adding real type annotations to the
`prompt_entry` call chain so `mypy scripts/record_override.py` is meaningful.

## What Was Built

**Task 1 — Public `BOOK_SUBJECT_CHECKS` export (commit `9fa6398`)**
`engine/schema/risk_verdict.py` gained a public alias `BOOK_SUBJECT_CHECKS = _BOOK_SUBJECT_CHECKS`
directly below the existing private set, with a comment explaining its purpose. `engine/schema/
override.py::BOOK_CHECKS` now reads `BOOK_CHECKS = BOOK_SUBJECT_CHECKS` (imported), replacing the
previously hand-copied `frozenset({"top5_concentration", "correlated_cluster"})` literal. This
closes REVIEW.md's INF-01 finding: a future third whole-book check added to `risk_verdict.py` can
no longer silently drift out of sync with `override.py`.

**Task 2 — Jakarta-local `recorded_at`, typed `prompt_entry` chain (commits `de30a9c`, `d4dfac4`)**
`scripts/record_override.py` now imports `JAKARTA_TZ` from `engine.etl.announcements` (mirroring
`scripts/daily_engine.py`'s existing pattern) and computes `recorded_at` via
`dt.datetime.now(JAKARTA_TZ)` in `main()`, replacing `dt.datetime.now(dt.UTC)`. Near midnight WIB
(UTC+7), the old UTC-derived date could land one calendar day behind the operator's actual local
date, which could spuriously trip `OverrideEntry._coherent`'s `ts > recorded_at` check on a
legitimate same-day override.

`prompt_entry`'s return type changed from `-> object` to `-> OverrideEntry`, and the four
downstream helpers (`is_duplicate`, `append_entry`, `_commit_subject`, `commit_entry`) now carry
real `OverrideEntry` parameter annotations, removing all four `# type: ignore[no-untyped-def]`
comments. `uv run mypy scripts/record_override.py` reports no issues.

Followed the RED/GREEN TDD cycle for Task 2: `test_recorded_at_uses_jakarta_local_date_not_utc`
and `test_main_uses_jakarta_local_time_not_utc` were added and confirmed failing (commit
`de30a9c`) before the implementation change (commit `d4dfac4`) made them pass.

## Verification

- `uv run pytest engine/tests/test_record_override.py -q` -- all 26 tests pass, including the two
  new Jakarta-timezone tests and all 18 pre-existing tests (schema + CLI), unmodified in behavior.
- `uv run mypy scripts/record_override.py` -- `Success: no issues found in 1 source file`.
- `uv run mypy engine/schema/override.py engine/schema/risk_verdict.py` -- `Success: no issues
  found in 2 source files`.
- Acceptance-criteria greps confirmed:
  - `BOOK_SUBJECT_CHECKS` defined in `risk_verdict.py`.
  - The hand-copied `frozenset({"top5_concentration", "correlated_cluster"})` literal is gone
    from `override.py`.
  - `JAKARTA_TZ` present and `dt.UTC` absent from `record_override.py`.
  - `prompt_entry` returns `-> OverrideEntry`.
  - Zero `type: ignore[no-untyped-def]` occurrences remain in `record_override.py`.

## Deviations from Plan

None -- plan executed exactly as written.

## Self-Check: PASSED

- FOUND: engine/schema/risk_verdict.py (BOOK_SUBJECT_CHECKS present)
- FOUND: engine/schema/override.py (BOOK_CHECKS sourced from import)
- FOUND: scripts/record_override.py (JAKARTA_TZ used, typed chain)
- FOUND: engine/tests/test_record_override.py (new tests present)
- FOUND commit 9fa6398
- FOUND commit de30a9c
- FOUND commit d4dfac4
