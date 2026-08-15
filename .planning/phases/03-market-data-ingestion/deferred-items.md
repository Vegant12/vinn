# Deferred Items — Phase 3 (Market Data Ingestion)

Out-of-scope discoveries logged during plan execution, not fixed per the scope-boundary rule
(only auto-fix issues directly caused by the current task's changes).

| Item | File | Found during | Detail |
|------|------|---------------|--------|
| `I001` unsorted import block (`import yfinance as yf` precedes `import pandas as pd`; ruff's isort rule wants pandas first) | `scripts/lookup_ref_price.py` | Plan 03-02, Task 2 verification pass (`ruff check .` at repo root, not `ruff check engine/`) | Pre-existing since Phase 1 (`401e8f7`), unrelated to 03-02's `engine/schema/` changes. 03-PATTERNS.md already flags this file for a real rewrite in a later Phase 3 plan ("Phase 3 is where `yfinance` graduates to a real dependency; update `pyproject.toml` accordingly and do not leave the throwaway warning in place once it does") — fix the import order in that same pass rather than here. |
| `F401` unused `json` import | `scripts/build_ledger.py` | Plan 03-03, Task 1/2 (`uv run ruff check scripts/`) | Pre-existing since Phase 1 (`401e8f7`), not touched by 03-03. Not fixed here — out of scope. |
| `I001` unsorted import block | `scripts/lookup_ref_price.py` | Plan 03-03, Task 1/2 (`uv run ruff check scripts/`) | Same finding as 03-02's entry above, reconfirmed during 03-03; not fixed here — out of scope. See the 03-02 entry for the planned fix location. |
| `test_main_resume_skips_already_ok_dates` flaky/network-dependent | `engine/tests/test_spike_idx_access.py` | Plan 03-11, full-suite verification run | Pre-existing on the clean base commit (confirmed via `git stash`) -- `--dry-run` only relabels `egress_label`, it does not stub the network, so this test makes a real live request to idx.co.id. It asserts the resume run finds nothing pending (`rc != 0`), but a live request against a fresh log file can succeed (`rc == 0`), producing a false failure whenever the sandbox's egress is not rate-limited at that moment. Unrelated to 03-11's `engine/ingest/xbrl.py`/`engine/etl/financial_items.py`/`engine/etl/financials.py` changes -- not fixed here, out of scope (Phase 2 file). |
