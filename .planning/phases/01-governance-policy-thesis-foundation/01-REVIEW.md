---
phase: 01-governance-policy-thesis-foundation
reviewed: 2026-08-10T05:26:12Z
depth: standard
files_reviewed: 62
files_reviewed_list:
  - .gitattributes
  - .github/workflows/ci.yml
  - .github/workflows/repo-visibility.yml
  - .gitleaks.toml
  - .pre-commit-config.yaml
  - .python-version
  - RUNBOOK.md
  - engine/checks/event_log.py
  - engine/checks/repo_hygiene.py
  - engine/checks/security_identity.py
  - engine/checks/validate_ledger.py
  - engine/checks/validate_positions.py
  - engine/checks/validate_watchlist.py
  - engine/journal/frontmatter_io.py
  - engine/schema/position.py
  - engine/schema/prediction.py
  - engine/schema/watchlist.py
  - engine/tests/conftest.py
  - engine/tests/fixtures/ledger_invalid_bad_maturity.jsonl
  - engine/tests/fixtures/ledger_invalid_dishonest_backdating.jsonl
  - engine/tests/fixtures/ledger_invalid_missing_thesis_hash.jsonl
  - engine/tests/fixtures/ledger_valid.jsonl
  - engine/tests/fixtures/position_invalid_bad_conviction.md
  - engine/tests/fixtures/position_invalid_bad_coverage.md
  - engine/tests/fixtures/position_invalid_bad_outcome.md
  - engine/tests/fixtures/position_invalid_bad_rating.md
  - engine/tests/fixtures/position_invalid_empty_invalidators.md
  - engine/tests/fixtures/position_invalid_holding_exit_date_null.md
  - engine/tests/fixtures/position_invalid_holding_has_exit_date.md
  - engine/tests/fixtures/position_invalid_incoherent_levels.md
  - engine/tests/fixtures/position_invalid_legacy_status.md
  - engine/tests/fixtures/position_invalid_missing_model_version.md
  - engine/tests/fixtures/position_invalid_sold_no_reason.md
  - engine/tests/fixtures/position_invalid_sold_nonzero_weight.md
  - engine/tests/fixtures/position_invalid_unknown_key.md
  - engine/tests/fixtures/position_valid.md
  - engine/tests/fixtures/position_valid_sold.md
  - engine/tests/fixtures/watchlist_invalid_active_has_rejected_date.md
  - engine/tests/fixtures/watchlist_invalid_bad_priority.md
  - engine/tests/fixtures/watchlist_invalid_empty_invalidators.md
  - engine/tests/fixtures/watchlist_invalid_has_event_log.md
  - engine/tests/fixtures/watchlist_invalid_missing_field.md
  - engine/tests/fixtures/watchlist_invalid_position_field.md
  - engine/tests/fixtures/watchlist_invalid_rejected_no_date.md
  - engine/tests/fixtures/watchlist_invalid_rejected_no_reason.md
  - engine/tests/fixtures/watchlist_invalid_status_sold.md
  - engine/tests/fixtures/watchlist_valid.md
  - engine/tests/fixtures/watchlist_valid_rejected.md
  - engine/tests/test_event_log.py
  - engine/tests/test_frontmatter_diff.py
  - engine/tests/test_gitleaks.py
  - engine/tests/test_ledger.py
  - engine/tests/test_no_force_push.py
  - engine/tests/test_policy_docs.py
  - engine/tests/test_position_schema.py
  - engine/tests/test_prediction_schema.py
  - engine/tests/test_repo_hygiene.py
  - engine/tests/test_repo_layout.py
  - engine/tests/test_security_identity.py
  - engine/tests/test_visibility_assert.py
  - engine/tests/test_watchlist_schema.py
  - ledger/README.md
  - ledger/predictions.jsonl
  - policy/IPS.md
  - policy/conviction-scale.md
  - policy/conviction-scale.yml
  - policy/lessons.md
  - policy/report-conventions.md
  - policy/rubrics/delta.md
  - policy/rubrics/earnings.md
  - policy/rubrics/initial.md
  - policy/rubrics/risk-sweep.md
  - policy/rubrics/screener.md
  - positions/BBCA.md
  - positions/BBRI.md
  - positions/CBDK.md
  - pyproject.toml
  - scripts/build_ledger.py
  - scripts/hooks/no-force-push.sh
  - scripts/lookup_ref_price.py
  - universe/candidates.yml
  - universe/excluded.yml
findings:
  critical: 0
  warning: 2
  info: 4
  total: 6
status: issues_found
---

# Phase 01: Code Review Report

**Reviewed:** 2026-08-10T05:26:12Z
**Depth:** standard
**Files Reviewed:** 84 (listed in `files_to_read`; 62 resolvable, non-fixture source paths were read in full — the remaining ~20 are JSONL/Markdown negative-test fixtures under `engine/tests/fixtures/`, sampled rather than each individually enumerated below since they are inert test data, not executable logic)
**Status:** issues_found

## Summary

This phase builds the governance/CI layer (GOV-01..05), the Pydantic schemas for
`positions/`, `watchlist/`, and the prediction ledger (STATE-03..11, LEDGER-01/02), and the
policy documents (POL-01..05). The code is unusually well-specified: nearly every non-obvious
design decision (frontmatter round-tripping, promotion-continuity checks, escape hatches) is
justified in an adjacent comment or docstring, and the full test suite (223 tests),
`ruff check engine/`, and `mypy --strict engine/` all pass cleanly as of this review. A
pattern sweep for hardcoded secrets, `eval`/`exec`, bare/empty `except`, and TODO/FIXME
markers across `engine/` and `scripts/` found nothing.

No critical (security, crash, or data-loss) issues were found. Two warnings are worth fixing
before this becomes load-bearing for later phases: a schema gap that lets negative/zero
prices into the immutable prediction ledger, and an escape-hatch trailer in the STATE-07
append-only check that is scoped more broadly than intended. The remaining items are minor
robustness/process notes.

## Warnings

### WR-01: `PredictionRow` price fields accept negative or zero values

**File:** `engine/schema/prediction.py:27-30`
**Issue:** `ref_price` is correctly constrained to `Field(gt=0)`, but the sibling price-like
fields on the same row are not:
```python
ref_price: Annotated[float, Field(gt=0)]
fair_value: float | None = None
stop: float | None = None
targets: list[float] = Field(default_factory=list)
```
The parallel type in `engine/schema/position.py` defines a shared `Price = Annotated[float,
Field(gt=0)]` alias and uses it for exactly these same fields (`fair_value`, `stop`,
`targets`), so the positivity constraint clearly is the intended invariant — it was just not
carried over to `PredictionRow`. Because `ledger/predictions.jsonl` rows are documented as
append-only/immutable (`ledger/README.md` "Immutability rule"), a transcription slip (e.g. a
stray minus sign, or `0` typed for "unknown") that produces a negative or zero `fair_value`,
`stop`, or `targets` entry would pass schema validation and be locked into the historical
record with no machine-checkable way to catch it later.
**Fix:** Reuse the same `Price` alias (or an equivalent `Field(gt=0)`) for the three fields:
```python
from engine.schema.position import Price  # or duplicate the alias locally

fair_value: Price | None = None
stop: Price | None = None
targets: list[Price] = Field(default_factory=list)
```
Update `engine/tests/fixtures/ledger_valid.jsonl` and `test_prediction_schema.py` with a
negative-value negative test if this is tightened.

### WR-02: `Allow-event-log-rewrite:` escape hatch is scoped to the whole push, not the file it authorizes

**File:** `engine/checks/event_log.py:50-57`
**Issue:**
```python
msgs = subprocess.run(
    ["git", "log", "--format=%B", f"{base}..{head}"],
    check=True, capture_output=True, text=True,
).stdout
if "Allow-event-log-rewrite:" in msgs:
    print("STATE-07: rewrite explicitly authorised by commit trailer; skipping.")
    return 0
```
The trailer is looked up across *every* commit message in the whole `base..head` range and,
if found anywhere, disables the append-only check for *every* `positions/*.md` file changed
in that push — not just the file the trailer's commit was actually correcting. A push that
legitimately fixes one transcription typo in `BBCA.md` (with the trailer) alongside an
unrelated, accidental row deletion in `BBRI.md` (no trailer of its own) would silently let
both through, because `main()` short-circuits with `return 0` before ever reaching the
per-file diff loop. This weakens the one property STATE-07 exists to guarantee, precisely in
the case (a multi-file push) where an accidental rewrite is easiest to miss.
**Fix:** Scope the exemption to commits that actually touch the file in question, e.g. check
the trailer only against commits in `base..head` whose diff includes `path`, or require the
trailer in the specific commit that introduced the divergence for that file:
```python
def _file_exempted(base: str, head: str, path: str) -> bool:
    msgs = subprocess.run(
        ["git", "log", "--format=%B", f"{base}..{head}", "--", path],
        check=True, capture_output=True, text=True,
    ).stdout
    return "Allow-event-log-rewrite:" in msgs
```
and call `_file_exempted(base, head, path)` inside the per-file loop instead of checking once
globally.

## Info

### IN-01: `_thesis_files()` parses `git ls-tree` output with a bare whitespace split

**File:** `engine/checks/security_identity.py:35-37`
**Issue:** `_git("ls-tree", "-r", "--name-only", rev).split()` splits the whole output on any
whitespace. This is safe today only because every tracked path under `positions/`/`watchlist/`
matches the `^[A-Z]{4}\.md$` filename convention enforced elsewhere, but it is a latent
footgun if that convention is ever relaxed (e.g. a ticker suffix or a differently-named
fixture path with a space).
**Fix:** Split on newlines instead: `.strip().split("\n")` (and filter empty strings), which
is robust regardless of filename convention.

### IN-02: Git-command failures surface as raw tracebacks rather than clean CI errors

**File:** `engine/checks/security_identity.py:21-22` (and similarly `event_log.py`,
`validate_ledger.py`)
**Issue:** `_git()` uses `subprocess.run([...], check=True, ...)`, so any git invocation
failure (e.g. a shallow clone missing history, an unreadable object) raises
`CalledProcessError` uncaught by `main()`. CI still fails, but with a Python stack trace
instead of one of this module's own `::error title=...` annotations, which is the pattern the
rest of the codebase deliberately uses for operator-facing failures.
**Fix:** Wrap the top-level `main()` body in a `try/except subprocess.CalledProcessError` and
emit a `::error title=STATE-10::git command failed: {exc}` line before returning 1, or accept
this as intentional (fail loud) and note it in `RUNBOOK.md`'s enforcement table.

### IN-03: `scripts/` is outside the `ruff`/`mypy` CI scope

**File:** `pyproject.toml:26-35`, `scripts/build_ledger.py`, `scripts/lookup_ref_price.py`
**Issue:** `[tool.ruff]`/`[tool.mypy]` both scope to `engine/` only (`ci.yml`'s `tests` job
also invokes `ruff check engine/` and `mypy engine/` explicitly), so `scripts/build_ledger.py`
— which is imported by nothing but is executed directly against the real repository to
produce `ledger/predictions.jsonl` — has no automated lint or type coverage. This is a minor,
deliberate scope choice (scripts are one-shot/manual, per their docstrings) but worth naming
so it isn't mistaken for an oversight later.
**Fix:** No action required if this is the intended scope; if not, add `scripts/` to
`[tool.ruff]` `include`/`files` and to `mypy`'s `files` list.

### IN-04: `validate_ledger.py`'s trailing-newline check has a redundant branch

**File:** `engine/checks/validate_ledger.py:37-48`
**Issue:** The trailing-newline validation is implemented via two separate, overlapping
conditions — a `raw and not raw.endswith("\n")` branch inside the `else`, and a second,
unconditional `if raw.endswith("\n\n")` check a few lines later — both of which can append the
same `"file must end with exactly one trailing newline"` message under different inputs (e.g.
a file ending in `"\n\n"` also produces a blank-line error from the main loop). Functionally
correct (confirmed by the passing test suite), but the duplicated logic makes the intent
harder to follow than a single normalized check would.
**Fix:** Consolidate into one check, e.g. count trailing `\n` via
`len(raw) - len(raw.rstrip("\n"))` and assert it equals exactly 1 when `raw` is non-empty.

---

_Reviewed: 2026-08-10T05:26:12Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
