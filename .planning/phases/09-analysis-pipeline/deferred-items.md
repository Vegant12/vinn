# Deferred Items — Phase 09 (analysis-pipeline)

Items discovered during plan execution that are out of scope for the discovering plan (per
executor SCOPE BOUNDARY rule) and therefore not fixed inline.

| Found in plan | Item | Evidence |
|---|---|---|
| 09-02 | `engine/tests/test_indicators.py` has one pre-existing failing `syrupy` snapshot (`1 snapshot failed. 8 snapshots passed.`), unrelated to routing/dispatch. Confirmed pre-existing: reproduces identically on a clean checkout with no local changes, and no file touched by plan 09-02 (`engine/schema/routing.py`, `policy/routing.yml`, `engine/analysis/routing.py`, `engine/tests/test_routing.py`) is anywhere near the indicator compute path. | `uv run pytest engine/tests/test_indicators.py -q` |
