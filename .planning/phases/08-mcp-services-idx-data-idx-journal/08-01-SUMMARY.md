---
phase: 08-mcp-services-idx-data-idx-journal
plan: 01
subsystem: mcp
tags: [fastmcp, pydantic, filelock, mcp-servers, envelope, settings]

# Dependency graph
requires: []
provides:
  - "fastmcp>=3.4.5,<4 and filelock>=3.32,<4 as runtime dependencies"
  - "mcp_servers/ top-level package (renamed from blueprint §4's mcp/) importable without
    shadowing the installed mcp SDK"
  - "mcp_servers/envelope.py: Envelope[T], Ticker, MAX_SERIES_ROWS, 18 canonical SRC_ constants"
  - "engine/config.py Settings.journal_lock_timeout_seconds / journal_cas_max_attempts"
affects: [08-02, 08-03, 08-04, 08-05, 08-06, 08-07, 08-08, 08-09]

# Tech tracking
tech-stack:
  added: [fastmcp 3.4.7, filelock 3.32.4]
  patterns:
    - "mcp_servers/ (not mcp/) as the MCP server package root, to avoid shadowing the
      installed mcp SDK fastmcp depends on"
    - "Envelope[T] generic Pydantic response wrapper enforcing as_of/data null-pairing
      (DSVC-02) on every future MCP tool return type"
    - "Ticker = Annotated[str, Field(pattern=r'^[A-Z]{4}$')] as the single reusable ticker
      constraint for every tool parameter across both servers"

key-files:
  created:
    - mcp_servers/__init__.py
    - mcp_servers/idx_data/__init__.py
    - mcp_servers/idx_journal/__init__.py
    - mcp_servers/envelope.py
    - engine/tests/test_idx_data_envelope.py
    - .planning/phases/08-mcp-services-idx-data-idx-journal/deferred-items.md
  modified:
    - pyproject.toml
    - uv.lock
    - engine/tests/test_repo_layout.py
    - engine/config.py
    - .env.example
    - engine/tests/test_settings.py

key-decisions:
  - "Renamed mcp/ to mcp_servers/ per the plan's verified_finding: a top-level package named
    mcp shadows the installed MCP SDK site-packages/mcp/, breaking `import fastmcp` with a
    misleading ImportError. This is a blueprint §4 deviation, required for the servers to run."
  - "Kept typing.Generic[T] (not PEP 695 `class Envelope[T]`) on Envelope despite ruff UP046,
    to match the plan's literal, reviewed class signature; suppressed with a documented noqa
    rather than silently reformatting the specified interface."
  - "github_token field kept in Settings, unused, per the plan -- removing it would break an
    existing .env with IDX_GITHUB_TOKEN set under extra=\"forbid\"."

patterns-established:
  - "Envelope[T]: every later MCP tool in this phase returns Envelope[SomeDataModel], never a
    bare dict or bare Pydantic model, so DSVC-02 (non-null as_of/source paired with data, or
    explicit data=None) is structural."
  - "SRC_* module constants in mcp_servers/envelope.py are the canonical spelling for every
    tool's `source` field; later plans import them rather than inventing new strings."

requirements-completed: [DSVC-02, DSVC-03]

# Metrics
duration: ~25min
completed: 2026-08-25
---

# Phase 08 Plan 01: MCP servers foundation (package rename, Envelope[T], journal Settings) Summary

**Renamed the scaffolded `mcp/` package to `mcp_servers/` to stop it shadowing the installed MCP SDK, added `fastmcp`/`filelock` as runtime deps, and built the `Envelope[T]` Pydantic response model that makes DSVC-02 (non-null provenance paired with data) structural rather than a per-tool convention.**

## Performance

- **Duration:** ~25 min (commit span 11:36:22 → 11:40:39 +0700, plus pre-commit reading/verification)
- **Tasks:** 3 completed
- **Files modified:** 12 (6 created, 6 modified) across 6 commits + 1 docs commit

## Accomplishments
- `fastmcp>=3.4.5,<4` and `filelock>=3.32,<4` are now runtime dependencies; `uv run python -m mcp_servers.idx_data` imports fastmcp cleanly with no shadowing of the installed `mcp` SDK (confirmed both via direct import and by asserting `mcp.__file__` resolves under `site-packages/`)
- `mcp_servers/envelope.py` ships `Envelope[T]`, `Ticker`, `MAX_SERIES_ROWS`, and 18 canonical `SRC_*` source-string constants, following the full RED→GREEN TDD cycle
- `engine/config.py::Settings` gained `journal_lock_timeout_seconds` (5.0) and `journal_cas_max_attempts` (3) for the idx-journal write lock/CAS design in later plans, without breaking any existing `.env` (the unused `github_token` field stays in place)

## Task Commits

Each task was committed atomically:

1. **Task 1: Add fastmcp + filelock, rename mcp/ → mcp_servers/, wire into build/mypy** - `8597ff0` (feat)
2. **Task 2: Build Envelope[T] (TDD)** - `35af484` (test, RED) → `1f7b4bf` (feat, GREEN)
3. **Task 3: Extend Settings with journal lock/CAS tuning fields** - `39d4221` (feat)

Post-task cleanup (discovered running the plan's own `<verification>` block, both in scope for the files this plan created):
- `8c13792` (fix) — suppressed a ruff UP046 finding on `Envelope`'s `Generic[T]` signature (documented noqa, kept the plan's literal signature) and added the same `# type: ignore[call-arg]` pattern `test_settings.py` already uses, on the deliberately-invalid `extra_key=` kwarg in the extra="forbid" test
- `298e03d` (docs) — recorded four pre-existing, out-of-scope ruff/mypy findings (`test_scorecard.py`, `test_record_override.py`, `test_daily_engine.py`) to `deferred-items.md`

**Plan metadata:** SUMMARY commit (this plan's final commit, made by the executor after this file)

_Note: TDD Task 2 has two commits (test → feat) as required by the plan-level TDD gate._

## Files Created/Modified
- `pyproject.toml` - fastmcp/filelock runtime deps with Phase 8 comment; hatch wheel `packages` and `[tool.mypy] files` now include `mcp_servers`
- `uv.lock` - resolved lockfile update from `uv add`
- `mcp_servers/__init__.py`, `mcp_servers/idx_data/__init__.py`, `mcp_servers/idx_journal/__init__.py` - package docstrings (idx_data/idx_journal keep the `.gitkeep`-tracked directories tracked)
- `mcp_servers/envelope.py` - `Envelope[T]`, `Ticker`, `MAX_SERIES_ROWS`, 18 `SRC_*` constants
- `engine/tests/test_repo_layout.py` - `EXPECTED_DIRECTORIES` updated to `mcp_servers/idx_data`/`mcp_servers/idx_journal` with the blueprint §4 deviation comment
- `engine/tests/test_idx_data_envelope.py` - 14 tests covering the full `<behavior>` block, including the FastMCP in-memory round-trip
- `engine/config.py` - two new `Settings` fields, updated module docstring, updated `github_token` comment
- `.env.example` - documents both new optional overrides
- `engine/tests/test_settings.py` - two new tests (defaults, override)
- `.planning/phases/08-mcp-services-idx-data-idx-journal/deferred-items.md` - out-of-scope findings log

## Decisions Made
- Kept `class Envelope(BaseModel, Generic[T]):` verbatim as specified in the plan rather than migrating to PEP 695 `class Envelope[T](BaseModel):` syntax (verified to work identically with pydantic 2.13.4 and FastMCP's outputSchema generation in a scratch probe), because the plan's acceptance criteria required the literal string and this codebase has no other generic-model precedent either way. Suppressed the resulting `ruff UP046` finding with a documented `# noqa`.
- Left `github_token: SecretStr | None = None` in `Settings` unused rather than removing it, per the plan: `extra="forbid"` means deleting a field would break an existing operator `.env` that still sets `IDX_GITHUB_TOKEN`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `ruff UP046` on `Envelope`'s `Generic[T]` base**
- **Found during:** Task 2 verification (plan's `<verification>` block: `uv run ruff check engine/ mcp_servers/`)
- **Issue:** ruff's pyupgrade ruleset (`UP`, selected in `pyproject.toml`) flags `class Foo(BaseModel, Generic[T])` in favor of PEP 695 `class Foo[T](BaseModel)`. New file, no existing codebase precedent either way.
- **Fix:** Verified in a scratch probe that PEP 695 syntax works identically with pydantic 2.13.4 and FastMCP's outputSchema generation, then chose to keep `Generic[T]` (the plan's literal, reviewed signature, also pinned by an acceptance criterion) and suppress the finding with a documented `# noqa: UP046` explaining the tradeoff, rather than silently changing the specified public interface.
- **Files modified:** `mcp_servers/envelope.py`
- **Commit:** `8c13792`

**2. [Rule 1 - Bug] `mypy call-arg` on the intentionally-invalid `extra_key=` test kwarg**
- **Found during:** Task 2 verification (plan's `<verification>` block: `uv run mypy`)
- **Issue:** The `test_envelope_extra_key_raises` test deliberately passes an undeclared kwarg to prove `extra="forbid"` rejects it; mypy correctly flags this as a `call-arg` type error since `Envelope` has no such field.
- **Fix:** Added `# type: ignore[call-arg]`, matching the exact pattern `engine/tests/test_settings.py:134` already uses for its own frozen-field mutation test.
- **Files modified:** `engine/tests/test_idx_data_envelope.py`
- **Commit:** `8c13792`

---

**Total deviations:** 2 auto-fixed (both Rule 1, both newly-introduced lint/type findings on this plan's own new file/test, both resolved without weakening the plan's specified behavior or acceptance criteria)
**Impact on plan:** No scope creep. Both fixes make the plan's own `<verification>` block pass cleanly; neither touches any file outside this plan's scope.

## Issues Encountered

Running the plan's `<verification>` block surfaced 4 pre-existing findings unrelated to this plan's files (`engine/tests/test_scorecard.py` ruff F401/E741; `engine/tests/test_record_override.py` and `engine/tests/test_daily_engine.py` mypy `attr-defined`/`index`). Confirmed pre-existing via `git stash` (no local changes) against the current HEAD baseline before this plan touched anything. Logged to `deferred-items.md`, not fixed, per the executor's scope boundary (only auto-fix issues directly caused by this plan's changes).

A full `uv run pytest -q` run also reports `1 snapshot failed. 10 snapshots passed.` from syrupy's own summary line, with exit code 0 and no `F` markers in the dot output — this is pre-existing snapshot-report noise in `engine/tests/test_brief_render.py`/`test_indicators.py` (Phase 4/6 territory), unrelated to any file this plan touches, and does not affect this plan's success criteria.

## Known Stubs

None. No hardcoded empty values, placeholder text, or unwired data sources were introduced — this plan is pure foundation (dependencies, package rename, a response-envelope type, and two config fields), with no UI or data-serving code yet.

## Threat Flags

None. `mcp_servers/envelope.py` implements exactly the `Ticker` and `MAX_SERIES_ROWS` mitigations the plan's own `<threat_model>` (T-08-01, T-08-02, T-08-08) already calls for; no new network endpoint, auth path, or trust boundary was introduced beyond what the threat register anticipates.

## User Setup Required

None - no external service configuration required. `fastmcp`/`filelock` are installed via `uv add` into the project's own lockfile.

## Next Phase Readiness

- `mcp_servers/` is a clean, importable package root that plans 08-02+ can build `server.py`, `tools/`, and `cas.py` inside without any import-shadowing risk.
- `Envelope[T]` and the `SRC_*` constants are ready for every DSVC-01 tool in plans 08-02/08-04 to import and return.
- `Ticker` is the single ticker-parameter type plans 08-02/08-04/08-06/08-07/08-08 must reuse (T-08-01/T-08-02 mitigation is now centrally defined, not re-declared per tool).
- `Settings.journal_lock_timeout_seconds`/`journal_cas_max_attempts` are available for plan 08-03's `cas.py`/flock implementation.
- No blockers. The 4 pre-existing ruff/mypy findings and 1 syrupy snapshot-report line logged in `deferred-items.md` are unrelated to Phase 8 and do not block subsequent Wave work.

---
*Phase: 08-mcp-services-idx-data-idx-journal*
*Completed: 2026-08-25*

## Self-Check: PASSED

All created files verified present on disk (`mcp_servers/__init__.py`,
`mcp_servers/idx_data/__init__.py`, `mcp_servers/idx_journal/__init__.py`,
`mcp_servers/envelope.py`, `engine/tests/test_idx_data_envelope.py`,
`deferred-items.md`, this SUMMARY.md). All 6 task/fix commits
(`8597ff0`, `35af484`, `1f7b4bf`, `39d4221`, `8c13792`, `298e03d`) confirmed present in
`git log --oneline`.
