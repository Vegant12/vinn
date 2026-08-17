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

## 05-03

- Same pre-existing syrupy `test_indicators.py` snapshot-report quirk noted above under 05-02
  reproduces after plan 05-03's changes (`engine/schema/mute.py`, `engine/triggers/mutes.py`,
  `engine/tests/test_mutes.py`, `policy/muted_triggers.yml`). Confirmed unrelated: isolating
  `uv run pytest engine/tests/test_indicators.py -q -rf` reproduces it in isolation with exit
  code `0` and no files this plan touches are imported by `test_indicators.py`. Not fixed here;
  out of scope for TRIG-07.
