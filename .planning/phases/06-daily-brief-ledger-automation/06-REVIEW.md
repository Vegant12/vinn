---
phase: 06-daily-brief-ledger-automation
reviewed: 2026-08-22T00:00:00Z
depth: standard
files_reviewed: 26
files_reviewed_list:
  - .github/workflows/ci.yml
  - RUNBOOK.md
  - engine/brief/__init__.py
  - engine/brief/contracts.py
  - engine/brief/gaps.py
  - engine/brief/load.py
  - engine/brief/render.py
  - engine/brief/scorecard.py
  - engine/checks/ledger_coverage.py
  - engine/ledger/__init__.py
  - engine/ledger/grading.py
  - engine/ledger/store.py
  - engine/schema/override.py
  - engine/schema/risk_verdict.py
  - engine/schema/trigger.py
  - engine/tests/test_brief_gaps.py
  - engine/tests/test_brief_load.py
  - engine/tests/test_brief_render.py
  - engine/tests/test_daily_engine.py
  - engine/tests/test_daily_grading.py
  - engine/tests/test_ledger_coverage.py
  - engine/tests/test_ledger_store.py
  - engine/tests/test_phase6_coverage.py
  - engine/tests/test_record_override.py
  - engine/tests/test_scorecard.py
  - scripts/daily_engine.py
  - scripts/record_override.py
findings:
  critical: 0
  warning: 2
  info: 2
  total: 4
status: issues_found
---

# Phase 06: Code Review Report

**Reviewed:** 2026-08-22
**Depth:** standard
**Files Reviewed:** 26 (of 30 listed — `engine/brief/__init__.py`, `engine/ledger/__init__.py`,
`ledger/overrides.jsonl`, and `reports/scorecard.md` are empty/generated files with nothing to
review; `ledger/README.md` and `engine/tests/__snapshots__/test_brief_render.ambr` were read for
context but carry no code)
**Status:** issues_found

## Summary

Phase 6's brief/ledger/override pipeline (`engine/brief/`, `engine/ledger/`,
`scripts/daily_engine.py`, `scripts/record_override.py`) is carefully built to a strict
read/pure-render/write separation, with extensive inline documentation of the design decisions
(D-numbers) that motivate each non-obvious choice. The code is disciplined about degrading rather
than crashing, and the "errors recorded but the brief still gets written" pattern in
`scripts/daily_engine.py::run_date` is well tested (`test_daily_engine.py` exercises every step's
failure mode individually).

Two warnings are worth fixing before this becomes the unattended daily process Phase 7 will
schedule: the automated commit in `daily_engine.py` does not scope its `git diff --cached`/`git
commit` to the files it actually staged, so any unrelated staged content in the working tree would
be silently swept into the automated brief commit; and `run_date`'s three `store.read_predictions()`
call sites (in `run_date` itself and inside `load_brief_inputs`) ignore the `repo_root` parameter
the function otherwise threads through consistently, resolving instead against the process's
current working directory — a latent mismatch if the script is ever invoked from a directory other
than the repo root (all current tests `chdir` into the repo root first, which masks this).

No critical/security issues were found in the reviewed files.

## Warnings

### WR-01: Automated commit is not scoped to the files it staged

**File:** `scripts/daily_engine.py:245-262`
**Issue:** `run_date` computes `add_paths` (the brief, optionally the scorecard, optionally the
ledger) and runs `git add *add_paths`, but the subsequent diff check and the commit itself are not
scoped to those paths:

```python
subprocess.run(["git", "add", *add_paths], cwd=repo_root, check=True, ...)
diff_check = subprocess.run(
    ["git", "diff", "--cached", "--quiet"], cwd=repo_root, capture_output=True
)
...
subprocess.run(["git", "commit", "-m", subject], cwd=repo_root, check=True, ...)
```

`git diff --cached --quiet` with no pathspec inspects the *entire* index, and `git commit` with no
pathspec commits the *entire* index. If the operator (or any other tooling running against the same
working tree) has left unrelated changes staged — e.g. a half-finished edit `git add`ed but not yet
committed — this automated run will silently fold those changes into the brief commit, and
`outcome.committed` will report `True`/a nonzero diff even when the brief content itself did not
change (a false-positive commit). This is exactly the kind of hazard that becomes a real incident
once Phase 7 runs this unattended on a schedule, on a working tree also used interactively.
**Fix:** Scope both the diff check and the commit to `add_paths`:
```python
diff_check = subprocess.run(
    ["git", "diff", "--cached", "--quiet", "--", *add_paths],
    cwd=repo_root, capture_output=True,
)
...
if diff_check.returncode != 0:
    subject = _commit_subject(day, quiet=quiet, decisions=decisions)
    subprocess.run(
        ["git", "commit", "-m", subject, "--", *add_paths],
        cwd=repo_root, check=True, capture_output=True, text=True,
    )
```
(`git commit -- <pathspec>` restricts the commit to the given paths regardless of what else is
staged, and leaves any other staged content still staged afterward.)

### WR-02: `run_date`'s `repo_root` parameter is not honored by its own ledger reads

**File:** `scripts/daily_engine.py:166-201`, `engine/brief/load.py:441`
**Issue:** `run_date` accepts `repo_root` and uses it explicitly to build `ledger_path = repo_root /
store.LEDGER_PATH` for the write path (`store.write_graded_fields(ledger_path, ...)`), but the two
`store.read_predictions()` calls at lines 168 and 180 — and the one inside
`load_brief_inputs` (`engine/brief/load.py:441`, called from `run_date` without a path) — call
`read_predictions()` with no `path` argument, which resolves the module-level default
`LEDGER_PATH = Path("ledger/predictions.jsonl")` **relative to the process's current working
directory**, not relative to `repo_root`. Every other config module this pipeline touches
(`engine.triggers.mutes`, `engine.risk.portfolio`, `engine.schema.tracked_universe`,
`load_conviction_scale`) shares this same CWD-relative pattern, and the test suite's own
`daily_repo` fixture docstring calls this out explicitly and works around it with
`monkeypatch.chdir(scratch_repo)` — so cwd and repo_root are identical in every test today. In
production, if `scripts/daily_engine.py` is ever invoked with a CWD that differs from
`repo_root` (e.g. via a wrapper script, a cron job with a different working directory, or a future
Phase 7 scheduler that does not `cd` first), the read and write paths for the ledger would diverge:
grading could write to `repo_root/ledger/predictions.jsonl` while the scorecard and brief are built
from stale/absent data read via the CWD-relative path (or vice versa).
**Fix:** Either (a) have `run_date` pass `path=ledger_path` explicitly to every
`store.read_predictions()` call and thread the same `repo_root`-derived path into
`load_brief_inputs` (would require a new parameter there), or (b) document/assert at the top of
`main()` that the script must be invoked with CWD == repo root and fail loudly otherwise — since
that invariant is already implicitly relied upon by the other CWD-relative config modules.

## Info

### IN-01: `scripts/daily_engine.py::step` swallows the original traceback

**File:** `scripts/daily_engine.py:150-155`
**Issue:** `step()` catches `Exception` and records only `str(exc)` in `errors`, discarding the
traceback entirely (no logging, no `exc_info`). This is a deliberate design choice ("a broken step
must not cost the day its brief") and is reasonable for the committed brief's content, but it means
the only diagnostic trail for a production failure is the one-line message embedded in
`errors`/the degraded brief markdown. If a bug produces a terse exception message (e.g. a bare
`KeyError` or `AssertionError` with no args), the operator has no way to determine which line
failed without reproducing locally.
**Fix:** Consider `errors.append(f"{name}: {exc}")` plus a `logging.exception(...)` (or
`traceback.format_exc()` written to stderr) so the one-line brief annotation stays user-facing while
a full traceback is still recoverable from CI/process logs for debugging.

### IN-02: `engine/checks/ledger_coverage.py::find_uncovered` computes then immediately discards `tickers_by_security`

**File:** `engine/checks/ledger_coverage.py:51,82-84`
**Issue:** `tickers_by_security` is built (`{p.security_id: p.ticker for p in predictions}`) and then
explicitly `del`eted a few lines later with a comment saying it exists "for
readability/documentation of the matching keyspace; not otherwise consumed." This is intentional per
the comment, but it is dead computation in a function documented as "pure" and presumably called
per-CI-run over the full positions/ledger set — a genuine no-op dict comprehension that exists only
as a form of self-documentation.
**Fix:** If the intent is purely documentary, a comment naming the "matching keyspace" achieves the
same clarity without the runtime allocation; if it was meant to be used in one of the `reason`
strings below (it currently is not — `tickers_by_security` never actually appears in a message), wire
it in instead of discarding it.

---

_Reviewed: 2026-08-22_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
