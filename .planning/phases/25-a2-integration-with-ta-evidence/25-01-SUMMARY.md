---
phase: 25-a2-integration-with-ta-evidence
plan: 01
subsystem: ta-catalog
tags: [ta, catalog, grammar, pipe-19, pipe-20]
requires: []
provides:
  - engine/ta/finding_grammar.py (TA finding grammar)
  - engine/ta/catalog.py (CatalogRow, TACatalog, render_value, ranked_zones, setup_rows, levels_rows, full_catalog)
affects: [25-02, 25-03, 25-04]
tech-stack:
  added: []
  patterns: [single-home presentation module shared by tool and verifier]
key-files:
  created:
    - engine/ta/finding_grammar.py
    - engine/ta/catalog.py
    - engine/tests/test_ta_catalog.py
  modified: []
decisions:
  - "D-25-03: tool payload IS the catalog rows; tool and verifier call one module"
  - "D-25-06: a TA finding is one whose label starts with 'TA '"
  - "D-25-09: zones ranked R (above, price_low asc), S (below, price_high desc), C (containing)"
metrics:
  tasks: 2
  files: 3
  completed: 2026-10-12
---

# Phase 25 Plan 01: TA Catalog Summary

Pure, dependency-free catalog turning a TAEvidence into uniquely-labelled scalar `(label, value)` rows (Tiers 1-4, all three timeframes), with a shared grammar module; TA_ENGINE_VER untouched (1.6.0).

## Decisions
D-25-03, D-25-06, D-25-09 as recorded in the plan. Decimals render via `format(d, "f")`.

## Measured payload sizes (JSON bytes; caps 16,000 setup / 12,000 levels)

| Fixture | setup (daily) | levels (daily) |
|---------|---------------|----------------|
| BBCA 5y | 6524 | 2149 |
| BBRI 5y | 5888 | 1847 |
| CBDK 5y | 6508 | 1849 |
| BBCA replay 2026-07-31 | 5831 | 2148 |

No bound constant had to be lowered.

## Deviations from Plan

**1. [Rule 1 - Bug] TA_LABEL_RE third token disallowed digits**
- **Found during:** Task 1 test run
- **Issue:** Plan regex `[a-z_]+` rejected the plan's own label `TA daily atr14`.
- **Fix:** Third token is now `[a-z_][a-z0-9_]*`. Downstream plans (25-02/03/04) import the regex, so they inherit the fix.
- **Commit:** d032d0a

Tasks 1 and 2 were implemented together; committed as grammar (d032d0a) and catalog + tests (d62b05d).

## Notes
- `uv run pytest engine/tests/test_ta_engine_ver.py` reports "1 snapshot failed. 3 snapshots passed." in the snapshot summary with all tests passing; identical without this plan's files (pre-existing, out of scope).

## Known Stubs
None.

## Self-Check: PASSED
