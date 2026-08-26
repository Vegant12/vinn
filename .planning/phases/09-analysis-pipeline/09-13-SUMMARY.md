---
phase: 09-analysis-pipeline
plan: 13
subsystem: testing
tags: [pytest, pydantic, ci, mypy, ruff, github-actions, requirement-coverage]

# Dependency graph
requires:
  - phase: 09-analysis-pipeline
    provides: "waves 1-7 (plans 09-01..09-12): the agent tier, schema, routing, budget/cooling-off/miscalibration gates, citation resolver, write_analysis_artifact, dispatch, and the daily_engine LLM step"
provides:
  - "engine/checks/analysis_artifacts.py — the third enforcement layer, re-validating every committed analysis/*/*/*.md artifact through the same AnalysisArtifactAdapter validators write_analysis_artifact runs on the way in, plus a path/content cross-check (filename stem vs agent_id, directory date/ticker vs frontmatter)"
  - "a new analysis-pipeline CI job running all twelve Phase 9 gates, the artifact check, and the coverage assertions on every push, with a must-not-silently-skip guard on the one live-CLI test"
  - "engine/tests/test_phase9_coverage.py — 17 tests binding all 18 PIPE ids to a test file, a plan's requirements: frontmatter, 09-VALIDATION.md's test map, the CI job's step names, and the phase's non-code deliverables"
  - "RUNBOOK.md's Analysis pipeline (Phase 9) section: what runs and when, the four gates in exact code order, resolving a PENDING_DECISION, changing routing/ceilings, the escalation-gate response, adding an agent, diagnosing a failed run, and eight named known limits"
affects: ["09-14 (operator sign-off / end-to-end run)"]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Third enforcement layer: schema validators (layer 1) + tools: allowlist/prompt (layer 2) + CI re-validation of committed artifacts (layer 3, this plan) — a hand edit or bypassed write path cannot leave a rating-emitting artifact in git undetected"
    - "PIPE-NN slash-run expansion for requirement-coverage scanning: this codebase's test-file docstrings and CI step names write 'PIPE-05/06/07/10/11' rather than repeating 'PIPE-' per id; a coverage scanner must expand that shorthand (literal substring search silently under-counts) — codified once as `_pipe_ids_in_text()` and reused for both the test-file scan and the CI-step-name scan so the two surfaces can never silently diverge in what counts as 'named'"

key-files:
  created:
    - engine/checks/analysis_artifacts.py
    - engine/tests/test_phase9_coverage.py
  modified:
    - .github/workflows/ci.yml
    - RUNBOOK.md
    - scripts/build_ledger.py
    - scripts/lookup_ref_price.py
    - .planning/phases/09-analysis-pipeline/deferred-items.md

key-decisions:
  - "Enriched the one Field(min_length=1) constraint (data_gaps) that pydantic-core renders with no PIPE id in its own message, mapping it to PIPE-07 in the check's problem string — the plan's assumption that 'every validator's error string already names the PIPE id' holds for every custom model_validator but not for this bare Field constraint"
  - "Dropped the plan's suggested redundant -q flag from the PIPE-04 guard step's pytest invocation: pyproject.toml's addopts already carries one -q, and pytest's quiet flag is cumulative, so a second -q raises verbosity to -qq and suppresses the 'N passed, N skipped' summary line the guard's grep depends on — verified empirically before shipping"
  - "Fixed two pre-existing, unrelated lint errors in scripts/ (import order in lookup_ref_price.py, unused import in build_ledger.py) because this task's own acceptance criterion is 'uv run ruff check engine/ scripts/ exits 0' and scripts/ was never covered by CI's tests job; left the much larger pre-existing full-repo strict-mypy debt (371 errors / 11 files, none touched by this plan) untouched and logged to deferred-items.md"

requirements-completed: [PIPE-01, PIPE-02, PIPE-03, PIPE-04, PIPE-05, PIPE-06, PIPE-07, PIPE-08, PIPE-09, PIPE-10, PIPE-11, PIPE-12, PIPE-13, PIPE-14, PIPE-15, PIPE-16, PIPE-17, PIPE-18]

duration: 16min
completed: 2026-08-26
---

# Phase 09 Plan 13: CI Enforcement Layer and RUNBOOK Close-Out Summary

**Third enforcement layer for the analysis pipeline (CI re-validation of every committed artifact) plus a 17-test requirement-coverage suite binding all 18 PIPE ids to a test, a plan, a CI step, and 09-VALIDATION.md.**

## Performance

- **Duration:** 16 min (12:32:49 -> 12:48:57 WIB)
- **Started:** 2026-08-26T05:32:49Z
- **Completed:** 2026-08-26T05:48:57Z
- **Tasks:** 3 completed (all `tdd="true"`, RED then GREEN commits each)
- **Files modified:** 7 (2 created, 5 modified)

## Accomplishments

- `engine/checks/analysis_artifacts.py` re-parses every `analysis/*/*/*.md` through the exact
  same `AnalysisArtifactAdapter` validators `write_analysis_artifact` runs on the way in, plus a
  path/content cross-check the schema alone cannot express (filename stem vs `agent_id`,
  directory date/ticker vs frontmatter) — closes the gap where a hand edit, a bad merge, or a
  future bypass of the MCP write path could leave a rating-emitting artifact in git undetected.
- A new `analysis-pipeline` CI job runs twelve named gates covering all eighteen PIPE
  requirements, the artifact check, and the coverage assertions on every push, never invokes the
  `claude` CLI, and carries a must-not-silently-skip guard on the one live-CLI test
  (`test_agent_isolation.py`, expects exactly 7 passed / 1 skipped).
- `engine/tests/test_phase9_coverage.py` (17 tests) binds every one of the eighteen PIPE ids to
  at least one test file, one plan's `requirements:` frontmatter, one 09-VALIDATION.md test-map
  entry, and one CI step name — a requirement quietly losing any one of those four bindings now
  fails the build.
- `RUNBOOK.md` gained an 8-subsection `## Analysis pipeline (Phase 9)` operational section and an
  8-item `### Known limits (Phase 9)` register (including the three planner decisions this phase
  made), and amended — rather than deleted — the Phase 8 known-limits line that named
  `write_analysis_artifact`/`write_report`/`get_calibration` as unshipped.

## Task Commits

Each task followed its `tdd="true"` RED -> GREEN cycle:

1. **Task 1: engine/checks/analysis_artifacts.py — re-validate every committed artifact**
   - `2e5d03b` (test) — 8 behaviors, RED: `ModuleNotFoundError` (module didn't exist yet)
   - `63c3db2` (feat) — implementation, GREEN: 11/11 tests pass, ruff + mypy clean
2. **Task 2: the analysis-pipeline CI job**
   - `4649c25` (feat) — added the job directly (no separate test file for a workflow YAML
     addition); verified via YAML parsing, step-name assertions, and running every named gate
     command locally before commit
3. **Task 3: RUNBOOK procedures, known limits, and the requirement-coverage test**
   - `ca0ca9d` (test) — Tests 9-14 appended, RED: only Test 14 (RUNBOOK section) fails as
     expected; Tests 9-13 pass immediately against artifacts already shipped by Tasks 1-2 and
     earlier waves
   - `bdded3c` (feat) — RUNBOOK.md Phase 9 section + known limits, GREEN: 17/17 tests pass, full
     suite green, ruff clean

_No separate plan-metadata commit — SUMMARY.md is committed as part of this same worktree branch
before merge; the orchestrator handles STATE.md/ROADMAP.md after all wave agents complete._

## Files Created/Modified

- `engine/checks/analysis_artifacts.py` — `ANALYSIS_GLOB`, `check_artifacts(repo_root) -> list[str]`, `main() -> int`
- `engine/tests/test_phase9_coverage.py` — 17 tests (behaviors 1-8: the CI check; 9-14: requirement coverage)
- `.github/workflows/ci.yml` — new `analysis-pipeline` job (15 steps: 3 setup + 12 named gates)
- `RUNBOOK.md` — `## Analysis pipeline (Phase 9)` + `### Known limits (Phase 9)`, amended Phase 8 limits line
- `scripts/build_ledger.py` — removed one unused `import json` (Rule 1, see Deviations)
- `scripts/lookup_ref_price.py` — reordered two imports alphabetically (Rule 1, see Deviations)
- `.planning/phases/09-analysis-pipeline/deferred-items.md` — logged two out-of-scope discoveries

## Decisions Made

- Enriched `check_artifacts`'s error reporting for the one Field-level constraint (`data_gaps`)
  whose pydantic-core message carries no PIPE id, so every problem string reliably names the rule
  it broke — verified empirically that the plan's "every validator already names the PIPE id"
  premise holds for custom `model_validator`s but not for a bare `Field(min_length=1)`.
- Dropped a redundant `-q` flag the plan's suggested guard-step command included, after
  discovering empirically that `pyproject.toml`'s `addopts` already supplies one `-q` and a
  second elevates pytest to `-qq`, which suppresses the exact summary line (`"N passed, N
  skipped"`) the guard's `grep` depends on — the plan's literal command would have silently
  broken this guard in CI too.
- Reused the codebase's existing `PIPE-05/06/07/10/11` slash-run shorthand (already the
  convention in every Phase 9 test-file docstring) as the scanning contract for Tests 9/12,
  rather than a literal-substring search — confirmed via a standalone script that literal search
  alone misses `PIPE-06` and `PIPE-11` everywhere in `engine/tests/`, since neither ever appears
  as a bare `PIPE-06`/`PIPE-11` token, only inside a slash run.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `data_gaps=[]` error string does not name PIPE-07 without help**
- **Found during:** Task 1, writing Test 3 (`data_gaps: []` -> problem naming PIPE-07)
- **Issue:** The plan's action text asserts "Pydantic's own message already names the failing
  rule and the PIPE id, because plan 09-03 put the id in every validator's error string." True
  for every custom `model_validator` (verified: the PIPE-05 rating-vocabulary message does
  contain `"PIPE-05"`), but `data_gaps`'s emptiness is enforced by a bare
  `Field(min_length=1)` constraint, which pydantic-core renders as `"List should have at least 1
  item after validation, not 0"` — no PIPE id anywhere in it (confirmed by direct reproduction).
- **Fix:** Added a small `_FIELD_PIPE_HINTS` map and `_describe_validation_error()` helper in
  `analysis_artifacts.py` that appends `"(PIPE-07)"` to the message when the raw pydantic message
  contains no `"PIPE-"` substring and the failing field is in the map.
- **Files modified:** `engine/checks/analysis_artifacts.py`
- **Verification:** Test 3 (`test_hand_edited_empty_data_gaps_produces_pipe07_problem`) passes.
- **Committed in:** `63c3db2`

**2. [Rule 1 - Bug] The plan's suggested guard-step pytest command silently breaks its own grep**
- **Found during:** Task 2, testing the PIPE-04 "must not silently skip" guard step locally
  before committing
- **Issue:** `uv run pytest engine/tests/test_agent_isolation.py -q --no-header -rN` produces NO
  summary line at all (confirmed via `od -c` byte inspection) — because `pyproject.toml`'s
  `[tool.pytest.ini_options] addopts = "-q --strict-markers"` already supplies one `-q`, and
  pytest's quiet flag is cumulative: a second explicit `-q` raises verbosity to level 2 (`-qq`),
  which suppresses the `"N passed, N skipped in Ns"` line the guard's `grep -q "7 passed"` needs.
- **Fix:** Dropped the extra `-q` from the guard step's command (kept `--no-header -rN`); added a
  comment in `ci.yml` explaining why, so a future editor does not re-add it.
- **Files modified:** `.github/workflows/ci.yml`
- **Verification:** Ran the corrected command directly — `7 passed, 1 skipped in Ns` appears and
  both `grep -q` checks match; confirmed `set -o pipefail` correctly propagates a genuine pytest
  failure through the `tee`.
- **Committed in:** `4649c25`

**3. [Rule 1 - Bug, scope-adjacent] Two pre-existing lint errors in scripts/ blocked this task's own acceptance criterion**
- **Found during:** Task 3, running `uv run ruff check engine/ scripts/` (this task's literal
  acceptance criterion, not previously run against `scripts/` by any CI job)
- **Issue:** `scripts/lookup_ref_price.py` (import order) and `scripts/build_ledger.py` (unused
  `import json`) both fail ruff, pre-dating this plan by several phases (Phase 1, commit
  `401e8f7`) and unrelated to Phase 9. CI's `tests` job only lints `engine/ mcp_servers/`, never
  `scripts/`, so these had never been caught.
- **Fix:** Two one-line, zero-behavior-change fixes (reorder two imports; remove one unused
  import). Confirmed neither file uses `json` anywhere else before removing the import.
- **Files modified:** `scripts/lookup_ref_price.py`, `scripts/build_ledger.py`
- **Verification:** `uv run ruff check engine/ scripts/` now exits 0.
- **Committed in:** `bdded3c`

**4. [Rule 1 - Bug, own new code] Two mypy errors introduced by this plan's own new test code**
- **Found during:** Task 3, running `uv run mypy engine/ mcp_servers/` (the plan-level
  `<verification>` command) after Tests 9-14 were written
- **Issue:** `post.metadata.get("requirements") or []` typed as bare `object` (python-frontmatter's
  `Post.__init__` takes `**metadata: object`), failing `set.update()`'s `Iterable[str]`
  expectation; and `import yaml` flagged `[import-untyped]` since this codebase reads YAML
  exclusively through `ruamel.yaml` elsewhere, so no `types-PyYAML` stub package is a project
  dependency. Both were genuinely new errors from this plan's Tests 10/12, not the pre-existing
  `**dict[str, object]` fixture-helper pattern shared with `test_analysis_artifact.py` (see
  Issue 5 below).
- **Fix:** `isinstance(reqs, list)` narrow before `.update(str(r) for r in reqs)`; `# type:
  ignore[import-untyped]` on the yaml import with a comment explaining why PyYAML (not
  `ruamel.yaml`) is the right tool for this one read-only, no-round-trip parse of `ci.yml`.
- **Files modified:** `engine/tests/test_phase9_coverage.py`
- **Verification:** Confirmed the full-repo `uv run mypy` error count returned to the exact
  pre-existing baseline (371, not 373) after the fix.
- **Committed in:** `bdded3c`

---

**Total deviations:** 4 auto-fixed (all Rule 1 — bugs blocking this task's own stated acceptance
criteria or verification commands).
**Impact on plan:** All four were necessary for the plan's own tasks to actually pass their
stated acceptance criteria as written; none expand scope beyond what Tasks 1-3 already required.

### Deferred (logged, not fixed — out of scope)

**5. Pre-existing full-repo strict-mypy debt: 371 errors across 11 files**
- Reproduces identically with this plan's three changed files stashed out (confirmed before
  writing any new code). Mostly the `**dict[str, object]` fixture-helper pattern (`_valid_a2`/
  `_valid_r3`-style helpers) that `test_analysis_artifact.py`, `test_artifact_io.py`,
  `test_agent_definitions.py`, `test_miscalibration.py` and (for consistency with that
  established convention) this plan's own new file all share, plus one unrelated
  `mcp_servers/idx_data/tools/peers.py:123` `str | None` vs `str` mismatch.
- Not fixed: none of the 10 pre-existing files are in this plan's `files_modified`; Task 1's own
  acceptance criterion (`uv run mypy engine/checks/analysis_artifacts.py`) is scoped to the one
  file this plan adds and passes clean.
- Logged in `.planning/phases/09-analysis-pipeline/deferred-items.md`.

## Issues Encountered

None beyond the four auto-fixed deviations above — all resolved inline within the task they
were found in, no checkpoint required.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

Phase 9's CI enforcement and operator documentation are complete. `engine/checks/
analysis_artifacts.py` exits 0 against the current (empty) `analysis/` tree, and will fail CI the
moment a hand-edited or bypassed artifact lands. All 18 PIPE requirements are bound to a test, a
plan, a CI gate, and 09-VALIDATION.md's map, with the binding itself enforced in CI going
forward. `RUNBOOK.md` gives the operator every procedure plan 09-14's sign-off will need:
resolving a `PENDING_DECISION`, reading a miscalibration report, diagnosing a failed run. No
blockers for 09-14 (the real end-to-end operator sign-off run).

## Known Stubs

None — this plan adds a CI check, a CI job, tests, and documentation; no UI or data-rendering
code that could carry a stub.

## Threat Flags

None — both threats this plan's `<threat_model>` names (T-09-70 tampering, T-09-71 spoofing) are
the mitigations this plan implements, not new surface; T-09-72 (requirement drift) and T-09-73
(CI accidentally spending tokens) are likewise mitigated, not introduced. No new network
endpoint, auth path, file-access pattern, or schema change at a trust boundary was added.

---

*Phase: 09-analysis-pipeline*
*Completed: 2026-08-26*

## Self-Check: PASSED

- Files verified present: `engine/checks/analysis_artifacts.py`, `engine/tests/test_phase9_coverage.py`, `RUNBOOK.md`, `.github/workflows/ci.yml`, this SUMMARY.md
- Commits verified present in `git log --oneline --all`: `2e5d03b`, `63c3db2`, `4649c25`, `ca0ca9d`, `bdded3c`
- No missing items.
