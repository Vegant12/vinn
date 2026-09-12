---
status: resolved
trigger: "UAT gap: uv run pytest engine/tests/test_indicators.py -q reports '1 snapshot failed. 8 snapshots passed.' -- must be root-caused, not blindly re-approved."
created: 2026-08-17T00:00:00Z
updated: 2026-09-12T10:21:00+07:00
---

## Current Focus

hypothesis: CONFIRMED -- the "1 snapshot failed" line is syrupy's internal snapshot-usage
bookkeeping, not a failing pytest test. It originates from
test_formula_change_without_version_bump_is_caught (engine/tests/test_indicators.py:979-1002),
which deliberately performs a second `snapshot` comparison (`tampered != snapshot`) against a
snapshot name that has NO committed `.ambr` entry by design -- proving the golden-file guard
rejects an unversioned formula perturbation. syrupy tallies any snapshot() call without a
matching accepted entry as "failed" in its terminal summary regardless of whether the
surrounding Python assert passes. This is documented explicitly in the test's own docstring,
in 04-06-SUMMARY.md's key-decisions and Issues Encountered sections, and independently
re-confirmed via `git stash` in 04-REVIEW-FIX.md as present before and unrelated to the WR-01
fix.
test: Ran `uv run pytest engine/tests/test_indicators.py -v` and `-rf -q` directly.
expecting: If the hypothesis is correct, the pytest summary line shows 0 FAILED tests (only
passed/skipped), and `-rf` (list failures) shows nothing, even though syrupy's own summary
still prints "1 snapshot failed."
next_action: none -- root cause confirmed, no fix required. Report as expected behavior /
known false-positive test-runner output, not a regression.

## Symptoms

expected: `uv run pytest engine/tests/test_indicators.py -q` passes all golden snapshot tests.
actual: "1 snapshot failed. 8 snapshots passed." printed in the snapshot report summary; dot
summary showed 41 passed, 16 skipped (0 failed).
errors: None -- no pytest FAILED test, no traceback. Only syrupy's own snapshot-report tally
line is non-zero.
reproduction: `uv run pytest engine/tests/test_indicators.py -q` from repo root.
started: Always present since plan 04-06 (test_formula_change_without_version_bump_is_caught
was authored with this behavior intentionally, per its own docstring and the plan summary).

## Eliminated

- hypothesis: Review-fix commit (5efcbe6, WR-01) changed indicator computation without
  regenerating the golden snapshot.
  evidence: 04-REVIEW-FIX.md explicitly states the anomaly was confirmed present BEFORE the
  WR-01 change via `git stash` (i.e. reproducible on the pre-fix tree too), and is unrelated
  to that fix. Also confirmed independently in this session: re-running the full
  test_indicators.py suite post-fix shows 0 actual test failures, only the same syrupy tally
  anomaly.
  timestamp: 2026-08-17T00:00:00Z

- hypothesis: A real formula/value regression in engine/compute/indicators.py causes one of
  the six named golden snapshot tests (payload, trend, momentum, volatility, volume,
  structure) or the ENGINE_VER snapshot to actually fail.
  evidence: `uv run pytest engine/tests/test_indicators.py -v` shows all 41 non-skipped tests
  PASSED (dots), 16 skipped (the `@pytest.mark.integration` DB tests, expected without a live
  Postgres DSN). `-rf` (report failures) lists zero failed tests. If any of the six named
  snapshot tests had actually failed, pytest's own summary line would read "X failed, Y
  passed" and `-rf` would name it -- neither occurred.
  timestamp: 2026-08-17T00:00:00Z

## Evidence

- timestamp: 2026-08-17T00:00:00Z
  checked: `uv run pytest engine/tests/test_indicators.py -v` (full run, this session,
  post-WR-01-fix tree at commit a9c4641)
  found: "41 passed, 16 skipped in 7.78s" -- zero failed tests. Snapshot report summary still
  prints "1 snapshot failed. 8 snapshots passed."
  implication: The "1 snapshot failed" is not a pytest test failure; it is syrupy's own
  internal accounting of snapshot() call sites vs. committed .ambr entries, independent of
  whether the enclosing test passed.

- timestamp: 2026-08-17T00:00:00Z
  checked: `uv run pytest engine/tests/test_indicators.py -rf -q` (list only failed tests)
  found: No FAILED tests listed -- only the same snapshot report summary line.
  implication: Confirms no pytest-level failure exists to investigate; corroborates the first
  finding.

- timestamp: 2026-08-17T00:00:00Z
  checked: engine/tests/test_indicators.py lines 979-1002
  found: `test_formula_change_without_version_bump_is_caught`'s docstring states verbatim:
  "syrupy's own terminal summary still tallies this as '1 snapshot failed' for its internal
  bookkeeping even though the Python-level test passes -- that line in `pytest -q` output is
  expected, not a regression." The test performs `assert window == snapshot` (uses the one
  committed .ambr entry, passes) then `assert tampered != snapshot` (a second implicit
  snapshot() call against the same name with no second committed entry -- syrupy's
  `SnapshotAssertion.__eq__` returns False without raising and without writing anything when
  not run with `--snapshot-update`, so Python's `!=` makes the assert pass, but syrupy still
  logs that comparison attempt as a "failed" snapshot in its report tally).
  implication: The exact test and mechanism producing "1 snapshot failed. 8 snapshots passed."
  is identified and matches count expectations: 6 committed snapshot tests (payload + 5
  group) + test_engine_ver_snapshot = 7 distinct snapshot names with committed entries that
  pass, but there are 8 *passing* snapshot assertions counted (payload, trend, momentum,
  volatility, volume, structure, engine_ver, plus the first `window == snapshot` assertion
  inside test_formula_change_without_version_bump_is_caught) = 8 passed, and the second
  `tampered != snapshot` assertion inside that same test is the 1 "failed" tally.

- timestamp: 2026-08-17T00:00:00Z
  checked: 04-06-SUMMARY.md "Issues Encountered" and key-decisions sections
  found: The plan's own summary documents this exact behavior as intentional: "syrupy's
  terminal summary reports '1 snapshot failed. 8 snapshots passed.' on every full-suite run,
  even though no test is reported FAILED for it (confirmed via `pytest -rf`, which lists only
  [two unrelated pre-existing integration-test artifacts])... This comes from
  test_formula_change_without_version_bump_is_caught's second snapshot comparison, which by
  design has no committed second `.ambr` entry."
  implication: This was known and documented at the time plan 04-06 was implemented and
  reviewed -- it is not new drift introduced by the review-fix pass.

- timestamp: 2026-08-17T00:00:00Z
  checked: 04-REVIEW-FIX.md verification notes for WR-01
  found: "`uv run pytest engine/tests/test_indicators.py engine/tests/test_ca_replay.py
  engine/tests/test_adjust.py -m 'not integration'` -- all tests pass (one pre-existing
  snapshot-report anomaly was confirmed present before this change via `git stash` and is
  unrelated to this fix; it does not fail any test)."
  implication: Independent, dated confirmation (prior session) that this is a pre-existing,
  non-regressing artifact of test design, not something the WR-01 fix commit introduced.

## Resolution

root_cause: "The UAT gap is a false-positive triggered by syrupy's terminal snapshot-report
summary line ('1 snapshot failed. 8 snapshots passed.'), which is NOT a pytest test failure.
It is produced by the intentional design of
test_formula_change_without_version_bump_is_caught (engine/tests/test_indicators.py:979-1002,
added in plan 04-06 Task 3 for IND-03 enforcement), whose second snapshot comparison
(`assert tampered != snapshot`) deliberately has no committed second `.ambr` entry -- syrupy's
`SnapshotAssertion.__eq__` returns False without raising or writing when the entry is absent
and `--snapshot-update` is not passed, so Python's `!=` makes the enclosing assert pass (test
is green), but syrupy still counts that snapshot() call as 'failed' in its own summary
bookkeeping, independent of the pytest pass/fail outcome. All 41 non-skipped tests in
engine/tests/test_indicators.py pass; 0 pytest failures exist. This is the drift-detection
mechanism (IND-03) working exactly as designed and documented, not a regression in
engine/compute/indicators.py, not a stale snapshot file, and not caused by the WR-01
review-fix commit (5efcbe6)."
fix: "No code fix required. This is a UAT interpretation gap, not a bug: the UAT step 6
expected phrasing ('passes all golden snapshot tests') should be read against pytest's own
pass/fail accounting (`41 passed, 16 skipped`, 0 failed, confirmed via `-rf`), not against
syrupy's separate snapshot-report tally line, which by this test's explicit design will always
show '1 snapshot failed' on a fully healthy run. Recommend: (a) mark UAT test 6 as pass with a
note explaining the expected syrupy tally anomaly, referencing this debug session and
04-06-SUMMARY.md; optionally (b) as a documentation-only follow-up, adjust UAT/test wording (or
add a short comment near the CLI/README indicator-test instructions) to preempt this exact
false-positive read in future UAT passes -- not required to unblock the phase."
verification: "Reproduced independently in this session at commit a9c4641 (post-WR-01-fix,
current HEAD): `uv run pytest engine/tests/test_indicators.py -v` -> 41 passed, 16 skipped, 0
failed. `-rf -q` confirms zero named failures. Matches prior independent confirmations in
04-06-SUMMARY.md (authored at plan completion) and 04-REVIEW-FIX.md (authored at review-fix,
via git stash bisection against the pre-fix tree)."
files_changed: []
