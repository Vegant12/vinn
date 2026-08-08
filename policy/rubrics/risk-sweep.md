# Risk sweep rubric

> Status: stub — populated in Phase 9.

## When this runs

A periodic sweep (Phase 5/9) that re-checks every `HOLDING` position against the IPS limits and
ticker-flag rules, independent of whether a trigger fired — a backstop against a missed trigger.

## Required sections

- Per-position risk-limit status (position sizing, sector, liquidity, ticker flags)
- Data gaps

## Hard rules

- An A-tier analyst may not emit a rating, recommendation or valuation judgment (PIPE-05).
- An empty data-gaps section is a schema violation (PIPE-07).
- Every figure carries an as-of date (PIPE-06).
