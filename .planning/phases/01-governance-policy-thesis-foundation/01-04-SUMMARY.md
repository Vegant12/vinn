---
phase: 01-governance-policy-thesis-foundation
plan: 04
subsystem: journal
tags: [ruamel-yaml, python-frontmatter, pytest, yaml, git-diff, state-05]

# Dependency graph
requires:
  - phase: 01-governance-policy-thesis-foundation (plan 01)
    provides: engine/tests/conftest.py (git() helper, scratch_repo fixture)
provides:
  - "engine/journal/frontmatter_io.py — the single frontmatter read/write choke point for both positions/ and watchlist/ (STATE-05)"
  - "engine/tests/fixtures/position_valid.md — golden HOLDING fixture consumed by plans 01-06/01-10"
  - "engine/tests/fixtures/watchlist_valid.md — golden WATCHLIST fixture consumed by plans 01-07/01-08"
  - "Six STATE-05 tests proving one-field edits are one-line git diffs in both directories"
affects: [01-06, 01-07, 01-08, 01-09, 01-10, 01-11]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "RuamelYAMLHandler (typ='rt', width=4096, preserve_quotes) as the sole python-frontmatter handler — never instantiate a second handler for a different directory"
    - "Golden fixtures generated programmatically through HANDLER.export() so round-trip byte-identity holds by construction rather than by hand-matching ruamel's exact indent/flow-style output"
    - "frontmatter.Post.handler sticks after frontmatter.load(path, handler=...) — a meta-test proving a PyYAML regression would be caught must also load with no handler=, not just dump with no handler="

key-files:
  created:
    - engine/journal/frontmatter_io.py
    - engine/tests/fixtures/position_valid.md
    - engine/tests/fixtures/watchlist_valid.md
    - engine/tests/test_frontmatter_diff.py
  modified: []

key-decisions:
  - "Fixed mypy strict errors in the RESEARCH §E.2 handler code (BaseHandler.__init__ kwargs typing, missing return-type annotations) — the plan's literal code block did not pass `mypy --strict`; behavior and all load-bearing lines (width=4096, preserve_quotes, newline restoration, no monkey-patch) preserved exactly."
  - "test_pyyaml_handler_would_fail loads via frontmatter.load(f) with no handler= (not read_thesis_file) — post.handler persists across dumps(), so dumping without handler= after a ruamel-backed load silently stayed on ruamel and produced a false-passing meta-test."

patterns-established:
  - "Golden fixture generation via the production HANDLER.export() call, not hand-typed YAML — guarantees the fixture is exactly what the handler would produce, so round-trip tests measure the real property instead of an author's guess at ruamel's formatting."

requirements-completed: [STATE-05]

# Metrics
duration: 9min
completed: 2026-08-08
---

# Phase 1 Plan 04: Frontmatter Handler and Golden Fixtures Summary

**RuamelYAMLHandler (`width=4096`, `preserve_quotes`, restored trailing newline) wired into `python-frontmatter` as `read_thesis_file`/`write_thesis_file`, serving both `positions/` and `watchlist/` with byte-identical no-op round trips and one-line diffs on single-field edits — proven by six tests including a PyYAML-regression meta-test.**

## Performance

- **Duration:** 9 min (08:55–09:04 local)
- **Started:** 2026-08-08T08:55:09+07:00 (base commit)
- **Completed:** 2026-08-08T09:03:44+07:00
- **Tasks:** 2
- **Files modified:** 4 (all created)

## Accomplishments
- `engine/journal/frontmatter_io.py`: one `RuamelYAMLHandler` class, exported as `read_thesis_file`/`write_thesis_file` with `read_position`/`write_position` back-compat aliases, serving both thesis directories per RESEARCH §L.3's finding that the handler needs zero modification for `watchlist/*.md`.
- Two golden fixtures (`position_valid.md` status `HOLDING`, `watchlist_valid.md` status `WATCHLIST`) generated through the handler's own `export()` call so round-trip byte-identity is guaranteed by construction, not by manually reverse-engineering ruamel's indent/flow-style rules.
- Six `test_frontmatter_diff.py` tests: no-op round trip, single-field one-line diff, long-invalidator no-reflow (self-guarding >80-char assertion), watchlist single-field diff (self-guarding), watchlist null-to-value diff, and a PyYAML meta-test that proves the suite would catch a handler regression.
- Three deliberate regressions (`y.width = 80` twice, trailing-newline restoration removed once) observed failing, then reverted — confirming the guards are load-bearing, not decorative.

## Task Commits

Each task was committed atomically:

1. **Task 1: The ruamel frontmatter handler, renamed for both directories** - `a6931f0` (feat)
2. **Task 2: The two golden fixtures and the six STATE-05 diff tests** - `0a4b8c5` (test)

**Plan metadata:** (this commit, docs: complete plan)

## Files Created/Modified
- `engine/journal/frontmatter_io.py` - `RuamelYAMLHandler` + `read_thesis_file`/`write_thesis_file` (+ back-compat aliases); the single frontmatter choke point for `positions/` and `watchlist/`
- `engine/tests/fixtures/position_valid.md` - golden BBCA-shaped `status: HOLDING` fixture, all §L.1.3 fields, six §5.2 body sections, one invalidator >80 chars, flow-sequence `buy_zone`/`targets`
- `engine/tests/fixtures/watchlist_valid.md` - golden ASII-shaped `status: WATCHLIST` fixture, all §L.4 fields with bare-null valuation keys, five §5.2b body sections (no `## Event log`), one invalidator >80 chars
- `engine/tests/test_frontmatter_diff.py` - six STATE-05 tests using the shared `scratch_repo`/`git` fixtures from `conftest.py`

## Decisions Made
- **mypy strict fix (not a deviation from intent, a correction of the plan's literal code):** RESEARCH §E.2's handler code as written fails `mypy --strict` (untyped `**kwargs` forwarded to `BaseHandler.__init__`, missing return-type annotations on `load`/`export`). Changed `__init__(self, **kwargs: object)` to `__init__(self)` (no kwargs are ever needed — `BaseHandler.__init__` takes no required args) and added `-> Any` / parameter/return annotations matching the base class's own signature. All five load-bearing lines the plan calls out by name (`y.width = 4096`, `preserve_quotes = True`, the `if not text.endswith("\n")` guard, `newline="\n"`, no `frontmatter.handlers[0]` monkey-patch) are byte-for-byte unchanged.
- **PyYAML meta-test correction:** the plan's own RESEARCH §E.5 reference test calls `frontmatter.dumps(post)` with no `handler=` after loading via `read_position`. Verified empirically that `frontmatter.load(path, handler=HANDLER)` sets `post.handler = HANDLER`, and `frontmatter.dumps()` falls back to `post.handler` when no explicit `handler=` is passed — so the reference test's approach silently keeps using ruamel and the meta-test would pass trivially (a 1-line diff), defeating its purpose. Fixed by loading with `frontmatter.load(f)` (no `handler=` at all, so python-frontmatter's format-detection picks its own default `YAMLHandler`), matching the RESEARCH §E.1 49-line measurement's actual load path.
- **Fixtures built via `HANDLER.export()`, not hand-typed:** rather than manually authoring YAML and hoping it matches ruamel's exact dump formatting (indent width, flow-vs-block style, blank line after the closing `---`), a scratch script constructed `CommentedMap`/`CommentedSeq` objects with the exact field order and flow-style markers specified in the plan, called the real `HANDLER.export()`, and wrote the result to disk. This is why `test_noop_roundtrip_is_byte_identical` passes without any hand-tuning.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] mypy strict failures in the RESEARCH §E.2 handler code as specified**
- **Found during:** Task 1, running the plan's own acceptance criterion `uv run mypy engine/journal/frontmatter_io.py`
- **Issue:** `RuamelYAMLHandler.__init__(self, **kwargs: object)` forwarded `**kwargs` to `BaseHandler.__init__`, whose signature takes typed positional-or-keyword params (`fm_boundary: re.Pattern[str] | None`, etc.), not `**kwargs: object` — `mypy --strict` rejects the call. `load`/`export` also lacked full type annotations (`-> Any`, `metadata: dict[str, object]`).
- **Fix:** Changed to `__init__(self) -> None: super().__init__()` (no caller ever passes kwargs; none are needed) and added the missing annotations exactly matching `YAMLHandler`'s own method signatures.
- **Files modified:** `engine/journal/frontmatter_io.py`
- **Verification:** `uv run mypy engine/journal/frontmatter_io.py` → `Success: no issues found in 1 source file`. All five acceptance-criterion greps for the load-bearing lines still pass.
- **Committed in:** `a6931f0` (Task 1 commit)

**2. [Rule 1 - Bug] PyYAML meta-test would have passed trivially as specified**
- **Found during:** Task 2, first run of `test_pyyaml_handler_would_fail`
- **Issue:** Loading via `read_thesis_file` (which passes `handler=HANDLER`) sets `post.handler` to the ruamel handler; a subsequent `frontmatter.dumps(post)` with no explicit `handler=` argument falls back to `post.handler`, not to python-frontmatter's library-default `YAMLHandler`. The test as first written measured `(1, 1)` — a false pass that would make the meta-test worthless per its own docstring's warning.
- **Fix:** Load with `frontmatter.load(f)` (no `handler=` at all) so python-frontmatter's format-detection selects its own default `YAMLHandler`for both load and dump, reproducing the actual PyYAML round trip RESEARCH §E.1 measured at 49 changed lines.
- **Files modified:** `engine/tests/test_frontmatter_diff.py`
- **Verification:** Test now measures `added > 1` (observed multiple changed lines from key reordering/reflow) and passes; confirmed the test fails if reverted to loading via `read_thesis_file`.
- **Committed in:** `0a4b8c5` (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (2 bugs in the plan's literal reference code, both caught by the plan's own acceptance criteria)
**Impact on plan:** Both fixes were required to satisfy acceptance criteria already specified in the plan (`mypy` exits 0; the meta-test must genuinely catch a PyYAML regression). No scope creep — the handler's public API, load-bearing behavior, and all five named load-bearing lines are unchanged.

## Issues Encountered
- `uv run python -m engine.checks.repo_hygiene` (plan `<verification>` item 3) could not be run: `engine/checks/repo_hygiene.py` is created by sibling plan 01-02, which executes in a parallel worktree not merged into this one. This is an expected cross-plan dependency gap in parallel wave execution, not a defect in this plan's deliverables — the two new fixtures are `.md` files well under the 1 MiB cap and will pass once the wave is merged. Flagging for the orchestrator to confirm post-merge.
- Deliberate regression observations (required by Task 2's acceptance criteria) were performed via a scratch `sed`/script edit to `engine/journal/frontmatter_io.py`, then restored via `git checkout --`; the committed file is unaffected (verified: `uv run pytest engine/tests/test_frontmatter_diff.py -q` passes all 6 after restoration, and `git status --short` showed no diff against the Task 1 commit before proceeding to Task 2's own commit).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- `read_thesis_file`/`write_thesis_file` and the two golden fixtures are ready for plans 01-06 (position Pydantic schema + CI validator), 01-07 (watchlist Pydantic schema + CI validator), 01-08 (real position/watchlist authoring), 01-09 (CI wiring), and 01-10 (real position files, which must visually diff against `position_valid.md`'s field order).
- Cross-worktree verification pending: once plan 01-02's `engine/checks/repo_hygiene.py` merges, re-run `uv run python -m engine.checks.repo_hygiene` to confirm the two new fixture files pass the whole-tree hygiene scan (expected: pass, both are small `.md` files).
- No blockers for downstream plans in this wave.

---
*Phase: 01-governance-policy-thesis-foundation*
*Completed: 2026-08-08*

## Self-Check: PASSED

All created files verified present on disk; both task commits (`a6931f0`, `0a4b8c5`) verified present in `git log`.
