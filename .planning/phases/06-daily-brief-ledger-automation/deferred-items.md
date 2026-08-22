# Deferred items — Phase 6

Out-of-scope discoveries logged during plan execution but not fixed (per executor SCOPE BOUNDARY).

## 06-04

- `engine/tests/test_spike_idx_access.py::test_main_resume_skips_already_ok_dates` fails
  pre-existing, unrelated to `engine/brief/scorecard.py` or this plan's files. Confirmed failing
  identically on `b168dd2` (the plan's base commit, before any 06-04 changes). Not touched.
