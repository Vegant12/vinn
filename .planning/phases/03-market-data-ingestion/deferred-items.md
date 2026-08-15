# Deferred Items — Phase 3 (Market Data Ingestion)

Out-of-scope discoveries logged during plan execution, not fixed per the scope-boundary rule
(only auto-fix issues directly caused by the current task's changes).

| Item | File | Found during | Detail |
|------|------|---------------|--------|
| `I001` unsorted import block (`import yfinance as yf` precedes `import pandas as pd`; ruff's isort rule wants pandas first) | `scripts/lookup_ref_price.py` | Plan 03-02, Task 2 verification pass (`ruff check .` at repo root, not `ruff check engine/`) | Pre-existing since Phase 1 (`401e8f7`), unrelated to 03-02's `engine/schema/` changes. 03-PATTERNS.md already flags this file for a real rewrite in a later Phase 3 plan ("Phase 3 is where `yfinance` graduates to a real dependency; update `pyproject.toml` accordingly and do not leave the throwaway warning in place once it does") — fix the import order in that same pass rather than here. |
| `F401` unused `json` import | `scripts/build_ledger.py` | Plan 03-03, Task 1/2 (`uv run ruff check scripts/`) | Pre-existing since Phase 1 (`401e8f7`), not touched by 03-03. Not fixed here — out of scope. |
| `I001` unsorted import block | `scripts/lookup_ref_price.py` | Plan 03-03, Task 1/2 (`uv run ruff check scripts/`) | Same finding as 03-02's entry above, reconfirmed during 03-03; not fixed here — out of scope. See the 03-02 entry for the planned fix location. |
| `test_main_resume_skips_already_ok_dates` fails (`assert rc != 0`, dry-run VERDICT is PASS with `ok=1` when the test expects a FAIL/`rc!=0` outcome for a zero-pending resume) | `engine/tests/test_spike_idx_access.py` | Plan 03-05, Task 1/2 full-suite verification pass (`uv run pytest engine/tests/ -q`) | Pre-existing failure in Phase 2's `scripts/spike_idx_access.py`/its test, unrelated to any file this plan (03-05) touches. Reproduced with `engine/etl/ohlcv_flow.py` and `engine/tests/test_ohlcv_flow_etl.py` moved out of the tree entirely -- still fails identically. Not fixed here — out of scope per the scope-boundary rule. |
