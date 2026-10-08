---
phase: 22-ta-tier-2-chart-patterns
plan: 16
status: partial
requirements: [TA-26]
tasks-complete: [1, 2]
tasks-pending: [3]
---

# Plan 22-16 Summary: firing-review gap closure (Tasks 1-2 done, Task 3 pending operator)

## Task 1: value change applied (commit 9496c7f)

Operator's 22-15 choice `change-values`: SWING_MIN_ATR_CONVERGING 2.0 -> 3.0, applied exactly as 3.0 with no further tuning.
- `engine/ta/pattern_params.py` and the `policy/ta-patterns.md` row both set to 3.0 (row remains ASSUMED pending re-review).
- `TA_ENGINE_VER` 1.2.0 -> 1.2.1 with a comment; snapshots regenerated, `.1` tamper entry deleted.
- Measurements regenerated with `--sensitivity`; `## Reviewer notes` re-appended with before/after.
- Parity, ver, matrix, lifecycle, walk-forward suites green. No fixture adjustments were needed.

Re-measured (committed fixtures BBCA, BBRI, CBDK), SWING_MIN_ATR_CONVERGING daily any-family share 51.5% -> 39.1%, weekly 23.3% -> 16.2%; daily instances 57 -> 31.

Flags, six before -> three after:
- IMPLAUSIBLE: BBCA daily descending_triangle active on 18.0% of the last 250 bars (was 32.4%)
- IMPLAUSIBLE: CBDK daily falling_wedge active on 30.8% of the last 250 bars (was 23.2%, worse)
- IMPLAUSIBLE: CBDK daily any pattern active on 57.6% of the last 250 bars (was 53.2%, worse)
Cleared: BBCA daily any (59.2% -> 38.4%), BBRI daily falling_wedge, BBRI weekly falling_wedge.

## Task 2: regression test (commit 576d5f4)

Added `unreviewed_flags(report_text, policy_text)`, `test_committed_fixtures_have_no_unreviewed_flags` (strict subset check against `- Accepted flag:` lines, 0.3 s) and `test_unreviewed_flags_bite_on_every_day_detector`.

## Deviations

- [Rule 1] `test_main_writes_report` asserted the literal `TA_ENGINE_VER: 1.2.0`; updated to 1.2.1 to follow the bump.

## Test state

`uv run pytest -q`: 3 failures.
- 2 known: `test_phase9_coverage.py` (two tests).
- 1 expected: `test_committed_fixtures_have_no_unreviewed_flags`, failing on the three flags above because none are accepted by name. Not weakened, skipped or xfailed; no Accepted flag lines were added.

## Task 3: PENDING OPERATOR (checkpoint:decision)

Operator must review the three remaining flags and either approve-all (accept flags by name, mark SWING_MIN_ATR_CONVERGING and any ASSUMED rows APPROVED, add `Re-review 22-16` line) or name further changes / a --gaps plan. Note CBDK got worse at 3.0 (see above). Live Neon re-stamp from 22-15 remains outstanding and is best run after this plan.

## Task 3: operator re-review (completed by orchestrator)

Operator reply (verbatim): "Accept flags by name". SWING_MIN_ATR_CONVERGING 3.0 APPROVED; the three remaining IMPLAUSIBLE flags accepted by name in `policy/ta-patterns.md` (`Re-review 22-16`, three `Accepted flag:` lines). 0 ASSUMED rows remain. Full suite: only the 2 known test_phase9_coverage.py failures. Live Neon re-stamp (22-15 Task 3) is still deferred; best run once now, at ta_engine_ver 1.2.1.
