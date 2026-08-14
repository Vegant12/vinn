# Deferred Items -- Phase 03 (market-data-ingestion)

Out-of-scope discoveries logged during plan execution per the executor's scope-boundary
rule (only auto-fix issues directly caused by the current task's changes).

| Found during | File | Issue | Notes |
|---|---|---|---|
| 03-03 Task 1/2 (`uv run ruff check scripts/`) | `scripts/build_ledger.py` | `F401` unused `json` import | Pre-existing since Phase 1 (`401e8f7`), not touched by 03-03. Not fixed here -- out of scope. |
| 03-03 Task 1/2 (`uv run ruff check scripts/`) | `scripts/lookup_ref_price.py` | `I001` unsorted import block | Pre-existing since Phase 1 (`401e8f7`), not touched by 03-03. Not fixed here -- out of scope. |
