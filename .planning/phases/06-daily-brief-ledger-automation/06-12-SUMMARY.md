---
phase: 06-daily-brief-ledger-automation
plan: 12
subsystem: override-ledger
tags: [pydantic, validation, cli, gap-closure]
dependency-graph:
  requires: [engine/schema/trigger.py::ALWAYS_ESCALATING, engine/schema/risk_verdict.py::BOOK_SUBJECT_CHECKS]
  provides: [engine/schema/trigger.py::PORTFOLIO_WIDE_TRIGGERS, engine/schema/override.py::_coherent (4-branch subject validation)]
  affects: [scripts/record_override.py::prompt_entry]
tech-stack:
  added: []
  patterns: ["single-declaration frozenset + import, never re-declare (established by 06-11 for BOOK_SUBJECT_CHECKS)"]
key-files:
  created: []
  modified:
    - engine/schema/trigger.py
    - engine/schema/override.py
    - scripts/record_override.py
    - engine/tests/test_record_override.py
decisions:
  - "PORTFOLIO_WIDE_TRIGGERS declared once in trigger.py and imported by override.py, mirroring the BOOK_SUBJECT_CHECKS pattern from 06-11, so a third portfolio-wide trigger can never drift out of sync between the two modules."
  - "Sector-check subject normalization is deferred in the CLI until check_id is known, rather than uppercasing at prompt time, so free-text sector names round-trip with case preserved and stay string-comparable to the risk_verdicts.subject value they override."
metrics:
  duration: "~20 minutes"
  completed: "2026-08-22"
---

# Phase 06 Plan 12: Scoped whole-book override carve-out Summary

Closed verification gap WA-01: `OverrideEntry._coherent` previously forced every non-book-check
subject through a 4-letter uppercase ticker pattern, which made two documented, CLI-offered
override paths impossible to validate -- a `sector` RISK_BLOCK (free-text sector name subject)
and a `T_MACRO`/`T_COMMODITY` MATERIALITY/GAP_REFUSAL override (`subject="BOOK"`, since those
triggers are portfolio-wide, not per-ticker).

## What was built

**Task 1 -- Scoped whole-book carve-out in `OverrideEntry._coherent`:**
- Added `PORTFOLIO_WIDE_TRIGGERS: frozenset[str] = frozenset({"T_MACRO", "T_COMMODITY"})` to
  `engine/schema/trigger.py`, directly below `ALWAYS_ESCALATING`, following the same
  single-declaration-plus-import pattern 06-11 established for `BOOK_SUBJECT_CHECKS`.
- Replaced the two-branch subject-validation block in `engine/schema/override.py::_coherent`
  with a four-branch version:
  1. `check_id in BOOK_CHECKS` (unchanged) -- `top5_concentration`/`correlated_cluster` always
     require `subject == "BOOK"`.
  2. `check_id == "sector"` (new) -- free-text subject accepted, `BOOK` explicitly rejected as a
     reserved sentinel, blank subject rejected.
  3. `check_id is None and trigger_id in PORTFOLIO_WIDE_TRIGGERS` (new) -- `subject` may be
     `"BOOK"` or a 4-letter uppercase ticker, guarded to require BOTH conditions so a per-ticker
     trigger can never reach this branch.
  4. `else` (unchanged) -- the original 4-letter-uppercase-ticker-not-BOOK rule.
- Added 8 regression tests in `engine/tests/test_record_override.py`: both WA-01 cases (sector
  free text, sector multiword, sector+BOOK-raises; portfolio-wide MATERIALITY+BOOK,
  GAP_REFUSAL+BOOK, portfolio-wide+ticker-still-valid), the negative case
  (per-ticker trigger + BOOK still raises), and a drift-guard test asserting
  `engine.schema.override.PORTFOLIO_WIDE_TRIGGERS is engine.schema.trigger.PORTFOLIO_WIDE_TRIGGERS`
  with no local `frozenset({"T_MACRO"` literal in the source.

**Task 2 -- CLI preserves sector-name case end-to-end:**
- In `scripts/record_override.py::prompt_entry`, the subject prompt no longer uppercases at
  read time. Instead `subject_raw` is captured verbatim, and normalization
  (`subject_raw if check_id_raw == "sector" else subject_raw.upper()`) is deferred until
  `check_id_raw` is known, immediately before the payload is built.
- The prompt text was updated to mention the sector case explicitly.
- Added 4 CLI-level tests exercising `prompt_entry` directly: sector case preserved, lowercase
  ticker still uppercases, lowercase "book" still uppercases to "BOOK", and a MATERIALITY +
  T_MACRO + "book" answer set round-trips end-to-end to `subject == "BOOK"`.

## Verification

- `uv run pytest engine/tests/test_record_override.py -q` -- 38 passed. File grew from 26 to 38
  tests: 8 new schema tests (Task 1) + 4 new CLI tests (Task 2), exactly as the plan specified.
- `uv run mypy engine/schema/override.py engine/schema/trigger.py scripts/record_override.py` --
  clean, no issues.
- `uv run pytest engine/tests/test_risk_checks.py -q` -- 40 passed, no regression in the risk
  schema this plan reads from but does not modify.
- All acceptance-criteria greps from the plan confirmed: `PORTFOLIO_WIDE_TRIGGERS` present in both
  files (declaration in `trigger.py`, import + usage in `override.py`), no
  `frozenset({"T_MACRO"` literal in `override.py`, exactly one
  `elif self.check_id == "sector"` in `override.py`, exactly one `check_id_raw == "sector"` in
  `scripts/record_override.py`, no remaining `"subject").upper()` pattern in
  `scripts/record_override.py`.

## Deviations from Plan

None -- plan executed exactly as written. All acceptance criteria and behavior specs matched the
plan's interfaces section verbatim.

## Known Stubs

None.

## Threat Flags

None -- this plan's changes are entirely within the trust boundaries and STRIDE dispositions
already documented in its own `<threat_model>` block (T-06-12-01 through T-06-12-05). No new
network endpoints, auth paths, or schema changes at trust boundaries were introduced.

## Self-Check: PASSED
