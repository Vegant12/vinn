---
phase: 01-governance-policy-thesis-foundation
plan: 11
subsystem: state
tags: [prediction-ledger, jsonl, pydantic, git-blob-hash, yfinance, ci]

# Dependency graph
requires:
  - phase: 01-governance-policy-thesis-foundation (plan 10)
    provides: Committed positions/BBCA.md, positions/BBRI.md, positions/CBDK.md (commit 98540e8, unchanged blob SHAs through f697376) and the first_covered = coverage-start-date semantics
  - phase: 01-governance-policy-thesis-foundation (plan 05)
    provides: engine/schema/prediction.py (PredictionRow), engine/checks/validate_ledger.py, ledger/README.md
provides:
  - "ledger/predictions.jsonl — three honestly backdated PredictionRow rows (BBCA, BBRI, CBDK), the phase's only unbackfillable artifact"
  - "scripts/lookup_ref_price.py — throwaway yfinance lookup, not a project dependency"
  - "scripts/build_ledger.py — mechanical thesis_hash extraction (git rev-parse only) and ticker discovery (globs positions/*.md, filters isinstance(PositionHolding), never a hardcoded ticker list)"
  - "engine/tests/test_ledger.py — 10 real-git integration tests proving one row per HOLDING position, no row for any watchlist entry, thesis_hash resolves and reproduces, no fabricated grade"
  - "CI fix: .github/workflows/ci.yml tests job now uses fetch-depth 0 (was silently relying on a shallow clone that broke ancestor-commit lookups)"
affects: [Phase 4 (LEDGER-03 mechanical grader reads these three rows; BBCA matures 2026-12-19, the first row it will ever touch), Phase 3 (predictions.jsonl -> Postgres import per ledger/README.md's documented one-statement hand-off), Phase 6 (scorecard.md join on security_id)]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Ticker discovery by glob + isinstance(PositionHolding) filter, never a hardcoded ticker list -- positions/ is ever-held (HOLDING|SOLD), not currently-held, so a hardcoded list would silently start writing ledger rows for archived names the day one exists"
    - "thesis_hash computed exclusively via git rev-parse <commit>:<path>, never git hash-object, and a grep-based acceptance check plus a real negative test (test_thesis_hash_detects_a_changed_file) both guard this"
    - "Two-commit ordering enforced: position files first (98540e8, unchanged), ledger second (401e8f7) -- thesis_hash is the blob SHA of the *committed* file, so it cannot be computed before that commit exists"
    - "Real-repository integration tests (not a scratch repo) for properties that only the actual committed history can demonstrate -- required fetch-depth: 0 in CI, which the tests job was missing"

key-files:
  created:
    - scripts/lookup_ref_price.py
    - scripts/build_ledger.py
    - ledger/predictions.jsonl
    - engine/tests/test_ledger.py
  modified:
    - .github/workflows/ci.yml

key-decisions:
  - "ref_price values used exactly as looked up (BBCA 8050, BBRI 2880, CBDK 5350, raw unadjusted Close) -- operator confirmed no rights issue (HMETD) occurred for any of the three names since their respective first_covered dates, closing the one fabrication risk yfinance's structural blindness to rights issues creates"
  - "first_covered semantics carried forward unchanged from plan 01-10 (research/coverage-start date, not purchase date) -- not re-asked"
  - "CI tests job given fetch-depth: 0 (Rule 3 fix) -- the shallow default checkout could not resolve thesis_hash_commit, an ancestor commit, causing git show/rev-parse to fail only in CI, never locally"

requirements-completed: [LEDGER-01, LEDGER-02]

# Metrics
duration: ~12min agent execution time (across one blocking operator checkpoint on the rights-issue question)
completed: 2026-08-10
---

# Phase 01 Plan 11: Prediction Ledger for BBCA, BBRI, CBDK Summary

**Three honestly backdated `PredictionRow` entries in `ledger/predictions.jsonl`, with `thesis_hash` read mechanically via `git rev-parse` from the position files committed in plan 01-10 (verified to match the upstream-supplied blob SHAs exactly), and a real-git integration test suite that would fail the moment any hash, row count, or grade field drifted from what the committed history actually says.**

## Performance

- **Duration:** ~12 min of agent execution time across three commits, plus one blocking operator checkpoint (the rights-issue sanity-check) whose external wait time is not counted
- **Started:** 2026-08-10 (Task 1 checkpoint presented)
- **Completed:** 2026-08-10T05:16:10Z (final CI-green commit)
- **Tasks:** 3/3 (Task 1 checkpoint:human-verify, Task 2 auto, Task 3 auto)
- **Files modified:** 4 created (`scripts/lookup_ref_price.py`, `scripts/build_ledger.py`, `ledger/predictions.jsonl`, `engine/tests/test_ledger.py`), 1 touched by a Rule-3 CI fix (`.github/workflows/ci.yml`)

## Accomplishments
- Ran `scripts/lookup_ref_price.py` against live yfinance data; it independently reproduced RESEARCH's 2026-08-06 closes exactly (BBCA 8,050 / BBRI 2,880 / CBDK 5,350), which the operator then confirmed alongside answering the one question no automation could answer: no rights issue (HMETD) occurred for any of the three names in their respective windows
- Built `scripts/build_ledger.py`, which discovers HOLDING tickers from the tree (never a hardcoded list), reads `thesis_hash` exclusively via `git rev-parse <commit>:positions/<T>.md`, and produced hashes that matched the upstream-verified blob SHAs (`d609252...`, `eb6b836...`, `08b35a5...`) to the character
- Wrote and validated `ledger/predictions.jsonl` — 3 rows, sorted by `(made_at, ticker)`, every row `backdated: true` with a non-fabricated `note`, every `graded_*` field explicitly `null`
- Wrote 10 real-git integration tests in `engine/tests/test_ledger.py`, including a verified negative test (`test_thesis_hash_detects_a_changed_file`, observed failing when the appended newline was removed, then passing again once restored)
- Found and fixed a CI-only bug: the `tests` job's default shallow checkout could not resolve `thesis_hash_commit` (an ancestor commit, not the checkout tip), so `git show`/`git rev-parse` against it failed only in CI, never locally — reproduced the exact failure with a local `git clone --depth 1`, confirmed the fix with a local unshallow clone, then verified all six `ci.yml` jobs green on the final commit
- Found and fixed a `mypy --strict` failure caused by treating parsed JSONL rows as untyped dicts; switched to loading each row through `PredictionRow.model_validate()` for full field typing

## Task Commits

1. **Task 1: Retrieve the three historical closes, then have the operator confirm them** — checkpoint:human-verify, no file committed on its own (`scripts/lookup_ref_price.py` was written to disk and committed together with Task 2, per the plan's own two-commit design where Task 1 produces no independent commit)
2. **Task 2: build_ledger.py — compute thesis_hash mechanically and write the three rows** — `401e8f7` (`feat(01-11): backdated prediction ledger rows for BBCA, BBRI, CBDK (LEDGER-01, LEDGER-02)`)
3. **Task 3: test_ledger.py — real-git integration tests for LEDGER-01 and LEDGER-02** — `9ea6965` (`test(01-11): real-git integration tests for the prediction ledger (LEDGER-01, LEDGER-02)`), followed by two Rule-3/Rule-1 auto-fix commits: `7a7cde9` (CI shallow-clone fix) and `5086e52` (mypy typing fix)

**Plan metadata:** this file + STATE.md/ROADMAP.md/REQUIREMENTS.md updates (separate commit, see final_commit step)

## Files Created/Modified
- `scripts/lookup_ref_price.py` — throwaway yfinance lookup (not a project dependency; run via `uvx --with yfinance --with pandas`)
- `scripts/build_ledger.py` — discovers HOLDING tickers, computes `thesis_hash` via `git rev-parse`, writes the sorted JSONL
- `ledger/predictions.jsonl` — 3 validated `PredictionRow` rows (BBCA, BBRI, CBDK)
- `engine/tests/test_ledger.py` — 10 real-repository integration tests
- `.github/workflows/ci.yml` — `tests` job now uses `fetch-depth: 0` (was the only job among those needing full history that lacked it)

## Decisions Made

- **`ref_price` used exactly as looked up, no adjustment.** BBCA 8,050 / BBRI 2,880 / CBDK 5,350, raw unadjusted `Close`, per RESEARCH §I.3's argument (immutability, screen-price consistency with `stop`/`targets`/`buy_zone`, adjustment deferred to the Phase 4 grader per DATA-06). The operator confirmed no rights issue occurred in any window, closing the fabrication risk that yfinance's structural blindness to HMETD events creates.
- **Two-commit ordering enforced exactly as designed.** `thesis_hash` values were read from `positions/*.md` as committed in `98540e8` (plan 01-10) via `HEAD` at execution time (`f697376`); the resulting hashes were verified byte-for-byte identical to the blob SHAs plan 01-10's summary had already supplied, confirming the mechanical read was correct before anything was written.
- **CI `tests` job given `fetch-depth: 0`** (Rule 3 — blocking auto-fix). The default shallow checkout could resolve `HEAD` but not `thesis_hash_commit` (an ancestor several commits back once the ledger commit itself became `HEAD`), so `git show <ancestor>:<path>` failed with "path exists on disk, but not in <ancestor>" — a CI-only failure mode that passed locally against a full clone. Reproduced locally with `git clone --depth 1` to confirm root cause before fixing, then reproduced the fix with a local unshallow clone. `event-log` and `secrets` jobs already carried `fetch-depth: 0` for the identical reason; `tests` was the one job that needed it and didn't have it.
- **Loaded ledger rows through `PredictionRow.model_validate()` in the test suite rather than raw `json.loads()` dicts** (Rule 1 — bug fix, caught by `mypy --strict`). Ten typing errors resulted from indexing `dict[str, object]`; validating through the Pydantic model instead gives every field (UUID, date, bool, `float | None`) its real type with zero casts.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] CI `tests` job used a shallow checkout, breaking ancestor-commit resolution**
- **Found during:** Task 3, first CI run on the ledger commit (`9ea6965`)
- **Issue:** `engine/tests/test_ledger.py::test_thesis_hash_resolves` calls `git show <thesis_hash_commit>:positions/<T>.md`, where `thesis_hash_commit` is an ancestor of the checkout tip once later commits land. `actions/checkout@v7` defaults to `fetch-depth: 1`, so that ancestor commit object was absent from the CI runner's clone. The suite passed locally (full clone) and failed only in CI.
- **Fix:** Added `fetch-depth: 0` to the `tests` job's checkout step in `.github/workflows/ci.yml`, matching the `event-log` and `secrets` jobs, which already needed full history for the same class of check.
- **Files modified:** `.github/workflows/ci.yml`
- **Verification:** Reproduced the failure locally with `git clone --depth 1 file:///.../idx-research shallow-test` (same "path exists on disk, but not in `<sha>`" error as the CI log); confirmed a full `git clone` resolves it; re-pushed and watched all six `ci.yml` jobs go green (`gh run watch 31358052656 --exit-status`).
- **Committed in:** `7a7cde9`

**2. [Rule 1 - Bug] `mypy --strict` failed on ten untyped-dict indexing errors in the new test file**
- **Found during:** Task 3, same CI run (the `tests` job's `pytest` step now passed but its `mypy` step failed)
- **Issue:** `_load_rows()` returned `list[dict[str, object]]` from raw `json.loads()`, so every subsequent field access (`row["ticker"]`, `row["thesis_hash"]`, arithmetic on `row["horizon_days"]`, etc.) was untyped `object` under `mypy --strict` (`files = ["engine"]` covers `engine/tests/`).
- **Fix:** Rewrote `_load_rows()` to return `list[PredictionRow]` via `PredictionRow.model_validate(json.loads(line))`, then updated every test to use typed attribute access (`row.ticker`, `row.thesis_hash`, `row.made_at`, etc.) instead of dict indexing.
- **Files modified:** `engine/tests/test_ledger.py`
- **Verification:** `uv run mypy engine/` → `Success: no issues found in 30 source files`; `uv run pytest engine/tests/test_ledger.py -q` still 10/10 passing; re-ran the negative-test observation (append-then-remove the trailing newline) to confirm the rewrite didn't weaken `test_thesis_hash_detects_a_changed_file`; full suite green in CI.
- **Committed in:** `5086e52`

---

**Total deviations:** 2 auto-fixed (1 Rule 3 — blocking CI environment gap, 1 Rule 1 — bug caught by strict typing)
**Impact on plan:** Both fixes were necessary to satisfy the plan's own verification requirement ("All six `ci.yml` jobs report `success` on the ledger commit") and neither touched the ledger's content or the three `PredictionRow` values. No scope creep — the CI fix widens an existing job's checkout depth by one line; the typing fix only affects the new test file's internals, not its assertions or behavior.

## Issues Encountered

None beyond the two deviations documented above, both caught and resolved within the same CI cycle.

## User Setup Required

None — no external service configuration required. The operator's only required action was the Task 1 checkpoint confirmation (ref_price values and the rights-issue question), which was provided and is recorded above.

## Threat Flags

None — no new network endpoints, auth paths, file access patterns, or schema changes at trust boundaries were introduced beyond what the plan's own threat model (T-01-92 through T-01-56, T-01-93, T-01-94) already covers. All listed mitigations were implemented as specified: `rev-parse`-only hash extraction, raw unadjusted `Close`, tickers discovered via `isinstance(PositionHolding)` rather than hardcoded, no row for any `watchlist/` entry, and `yfinance` confirmed absent from `pyproject.toml`.

## Next Phase Readiness

Phase 1's content is now complete: policy docs, position files (plan 01-10), and the prediction ledger (this plan) are all committed. `ledger/predictions.jsonl` is ready for:
- **Phase 3:** the documented one-statement Postgres import in `ledger/README.md`, at which point Postgres becomes authoritative for `predictions` and this file becomes an immutable historical artifact (no dual-write).
- **Phase 4:** the mechanical grader (LEDGER-03) will touch **BBCA's row first** — it matures 2026-12-19, about 4 months from today, well before the data plane has a full year of history. This is flagged as a useful early test of the grader, not a blocker.

No blockers for the next plan. `positions/BBCA.md`, `positions/BBRI.md`, `positions/CBDK.md` must not be amended without rebuilding the ledger — their current blob SHAs (`d609252...`, `eb6b836...`, `08b35a5...`) are now load-bearing in three committed `thesis_hash` values.

---
*Phase: 01-governance-policy-thesis-foundation*
*Completed: 2026-08-10*

## Self-Check: PASSED

All 6 claimed files confirmed present on disk (`scripts/lookup_ref_price.py`,
`scripts/build_ledger.py`, `ledger/predictions.jsonl`, `engine/tests/test_ledger.py`,
`.github/workflows/ci.yml`, this SUMMARY.md). All 4 commit hashes confirmed in git log
(`401e8f7`, `9ea6965`, `7a7cde9`, `5086e52`). No missing items.
