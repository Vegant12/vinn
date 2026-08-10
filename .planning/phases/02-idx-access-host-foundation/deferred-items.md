# Deferred Items — Phase 2

Items discovered during execution that are out of scope for the current task/plan and were not
auto-fixed per the SCOPE BOUNDARY rule (only fix issues directly caused by the current task's
changes).

## Plan 02-02

- **`scripts/lookup_ref_price.py` fails `ruff check` (I001 — unsorted import block).**
  Pre-existing from Phase 1 (`yfinance` imported before `pandas`, alphabetically out of order).
  Confirmed pre-existing by running `git stash && uv run ruff check scripts/lookup_ref_price.py`
  against the plan's starting commit — same failure, unrelated to any file this plan touches.
  Not fixed here because plan 02-02's `files_modified` list does not include this file. Whoever
  next touches `scripts/lookup_ref_price.py` should run `ruff check --fix` on it.
