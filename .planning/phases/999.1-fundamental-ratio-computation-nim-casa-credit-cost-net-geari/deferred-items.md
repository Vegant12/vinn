# Deferred items -- Phase 999.1

Items discovered during plan execution that are out of scope for the discovering plan
(SCOPE BOUNDARY: only auto-fix issues directly caused by the current task's changes).

## 999.1-01

- **`uv run pytest engine/tests -q` reports "1 snapshot failed. 10 snapshots passed."**
  from the golden-file snapshot plugin used by `test_adjust.py` / `test_brief_render.py` /
  `test_indicators.py` / `test_trigger_rules.py`. Process exit code is **0** (non-blocking;
  the plugin reports this as informational, not a pytest failure -- no `F` in the dot
  progress, no item in the failures section). Unrelated to `engine/etl/financials.py` or
  `engine/etl/financial_items.py`, the only files this plan touched. Not investigated or
  fixed here -- out of scope for 999.1-01.
