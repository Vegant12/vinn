---
phase: 06-daily-brief-ledger-automation
plan: 03
subsystem: brief
tags: [gap-classification, brief-08, brief-09, pure-module]
dependency-graph:
  requires:
    - engine/schema/trigger.py (TriggerId, TRIGGER_IDS)
    - engine/triggers/context.py (RuleResult, RuleStatus, fired/quiet/unevaluable/not_applicable helpers)
  provides:
    - engine/brief/gaps.py (GapTier, GapItem, GapReport, TRIGGER_REQUIRED_FIELDS,
      STRUCTURAL_TRIGGERS, STRUCTURAL_FIELD_PREFIXES, FEED_TO_NAMESPACES,
      NON_FEED_NAMESPACES, classify_gaps, merge)
  affects:
    - plan 06-06's brief renderer (consumes GapReport.visible / .blocking_for)
    - plan 06-07's loader (produces the stale_feeds collection classify_gaps consumes)
tech-stack:
  added: []
  patterns:
    - "Mapping[TriggerId, X] module-constant idiom mirrored from engine/schema/trigger.py's TRIGGER_CLASS"
    - "Three-tier gap classification (STRUCTURAL/DEGRADED/BLOCKING) as pure functions, no I/O"
key-files:
  created:
    - engine/brief/__init__.py
    - engine/brief/gaps.py
    - engine/tests/test_brief_gaps.py
  modified: []
decisions:
  - "TRIGGER_REQUIRED_FIELDS is the single source of truth tracing each of the 17 triggers to the fields its rule reads; an exhaustiveness test against TRIGGER_IDS guards a future 18th rule from silently having no gap semantics"
  - "STRUCTURAL suppression is a rendering choice (GapReport.visible filters), never a data deletion -- GapReport.items retains every item including STRUCTURAL ones"
metrics:
  duration_minutes: 25
  completed: 2026-08-22
---

# Phase 6 Plan 03: Three-Tier Data-Gap Classifier and BRIEF-09 Refusal Trace Summary

Pure `engine/brief/gaps.py` module implementing BRIEF-08's three-tier gap taxonomy
(STRUCTURAL/DEGRADED/BLOCKING) and BRIEF-09's mechanical rating-change refusal, built entirely
on `RuleResult` inputs with no I/O.

## What Was Built

**Task 1 — `TRIGGER_REQUIRED_FIELDS` and the tier constants.** A `Mapping[TriggerId,
tuple[str, ...]]` covering all seventeen trigger ids, each entry commented with the source
`unevaluable()` guard it was derived from in `engine/triggers/rules.py`. Alongside it:
`STRUCTURAL_TRIGGERS` (currently just `T_COMMODITY`, which D-12 shipped with no data source at
all), `STRUCTURAL_FIELD_PREFIXES` (`ownership.`, `vendor.`), `FEED_TO_NAMESPACES` (maps
`etl_run_log.source` values to the field namespaces they feed), and `NON_FEED_NAMESPACES`
(`position`, `portfolio` — git-committed data that can never be "stale"). An exhaustiveness test
asserts `set(TRIGGER_REQUIRED_FIELDS) == set(TRIGGER_IDS)`, and a namespace-coverage test asserts
every field's namespace appears somewhere in `FEED_TO_NAMESPACES` or `NON_FEED_NAMESPACES`.

**Task 2 — `classify_gaps` and the BRIEF-09 refusal trace.** `GapItem` (ticker, tier, field,
trigger_id, reason) and `GapReport` (with `.visible`, `.degraded`, `.blocking`,
`.blocking_for(ticker)`, `.rating_change_refused(ticker)`) dataclasses, plus the `classify_gaps`
function implementing the eight-step algorithm from the plan exactly:

1. Structural pass — UNEVALUABLE results whose trigger is in `STRUCTURAL_TRIGGERS`, has no
   required fields, or whose required fields are all structural-prefixed, emit one hidden
   `STRUCTURAL` item each.
2. QUIET/NOT_APPLICABLE produce nothing (implicit — only UNEVALUABLE/FIRED are inspected).
4. Build the non-structural unevaluable-field set.
5. Degraded pass — one `DEGRADED` item per required field of each non-structural UNEVALUABLE
   result.
6. Stale-feed pass — one `DEGRADED` item per non-feed-excluded stale namespace (`ns.*`), with a
   `STALE_DATA` reason string.
7. Blocking pass — for each FIRED result, any of its own required fields that are unevaluable or
   whose namespace is stale produce a `BLOCKING` item naming the field and citing BRIEF-09 in the
   reason text.
8. Sort and dedupe by `(ticker, tier, field, trigger_id)`.

`merge()` combines per-ticker item sequences into the single `GapReport` the renderer (plan
06-06) will consume.

## Deviations from Plan

None — plan executed exactly as written, including the exact field-dependency values, the
exact algorithm ordering, and the exact constant declarations given in the plan's `<action>`
blocks.

## TDD Gate Compliance

Both tasks followed RED → GREEN:
- Task 1: `test(06-03): add failing tests for TRIGGER_REQUIRED_FIELDS map` (5f9d094) confirmed
  failing (`ModuleNotFoundError`), then `feat(06-03): TRIGGER_REQUIRED_FIELDS map and gap-tier
  constants` (d8f815a) made all 8 tests pass.
- Task 2: `test(06-03): add failing tests for classify_gaps and BRIEF-09 refusal trace` (807f1b0)
  confirmed failing (`ImportError: cannot import name 'GapItem'`), then `feat(06-03): classify_gaps
  and the BRIEF-09 refusal trace` (8c70458) made all 20 tests pass.

No REFACTOR commit was needed — the implementation matched the plan's algorithm closely enough
that no post-GREEN cleanup was required.

## Verification

```
uv run pytest engine/tests/test_brief_gaps.py -q   → 20 passed
uv run mypy engine/brief/                          → Success: no issues found in 2 source files
uv run ruff check engine/brief/                    → All checks passed!
uv run ruff check engine/tests/test_brief_gaps.py  → All checks passed!
python -c "... TRIGGER_REQUIRED_FIELDS == TRIGGER_IDS ..."  → exhaustiveness OK
```

All acceptance criteria from both tasks were verified directly (grep checks for
`"T_COMMODITY": ()`, `STRUCTURAL_FIELD_PREFIXES`, `FEED_TO_NAMESPACES`/`"ohlcv_flow"`,
single `GapTier` declaration, `def classify_gaps` with keyword-only signature,
`def rating_change_refused`, `BRIEF-09` in the blocking reason string, `NOT_APPLICABLE` in the
docstring, `def visible` filtering `!= "STRUCTURAL"`, and no `psycopg`/`subprocess` import).

## Known Stubs

None. This module renders nothing and has no I/O by design (plan 06-06's renderer consumes
`GapReport`); that is the plan's stated scope, not a deferred stub.

## Self-Check: PASSED

- FOUND: engine/brief/__init__.py
- FOUND: engine/brief/gaps.py
- FOUND: engine/tests/test_brief_gaps.py
- FOUND commit: 5f9d094 (test, Task 1 RED)
- FOUND commit: d8f815a (feat, Task 1 GREEN)
- FOUND commit: 807f1b0 (test, Task 2 RED)
- FOUND commit: 8c70458 (feat, Task 2 GREEN)
