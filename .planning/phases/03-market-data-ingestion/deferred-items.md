# Deferred Items — Phase 3 (Market Data Ingestion)

Out-of-scope discoveries logged during plan execution, not fixed per the scope-boundary rule
(only auto-fix issues directly caused by the current task's changes).

| Item | Found during | Detail |
|------|---------------|--------|
| `scripts/lookup_ref_price.py` unsorted imports (`ruff check .` at repo root, not `ruff check engine/`) | Plan 03-02, Task 2 verification pass | `import yfinance as yf` precedes `import pandas as pd` — ruff's `I` (isort) rule wants pandas first. Pre-existing since Phase 1 (`401e8f7`), unrelated to 03-02's `engine/schema/` changes. 03-PATTERNS.md already flags this file for a real rewrite in a later Phase 3 plan ("Phase 3 is where `yfinance` graduates to a real dependency; update `pyproject.toml` accordingly and do not leave the throwaway warning in place once it does") — fix the import order in that same pass rather than here. |
