# Deferred Items -- Phase 05

Out-of-scope discoveries logged during plan execution, per the executor's scope-boundary rule.
Not fixed here; listed for awareness only.

## 05-02

- `uv run pytest` prints `--------------------------- snapshot report summary ----------------------------`
  / `1 snapshot failed. 8 snapshots passed.` from `engine/tests/test_indicators.py` (syrupy
  golden-file snapshots, introduced in Phase 04 plan 04-06, commit `6301059`). The overall run
  still exits `0` and no individual test is marked `F` -- this is a pre-existing syrupy reporting
  quirk unrelated to any file this plan (05-02) touched. Not fixed here; out of scope for RISK-02/
  RISK-04.
