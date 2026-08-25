---
phase: 08-mcp-services-idx-data-idx-journal
plan: 06
subsystem: journal
tags: [fastmcp, idx-journal, git-cas, mcp-tools, read-only]

# Dependency graph
requires: ["08-04", "08-05"]
provides:
  - "mcp_servers/idx_journal/server.py: mcp = FastMCP('idx-journal'), REPO_ROOT, second stdio process with no database dependency"
  - "mcp_servers/idx_journal/tools/reads.py: get_position, list_positions, list_watchlist, read_policy, get_open_predictions, read_analysis_artifacts, journal_health"
  - ".mcp.json: idx-journal stdio entry alongside idx-data"
  - "mcp_servers/envelope.py: SRC_HEALTH constant"
affects: [08-07, 08-08, phase-9-PIPE-17, phase-9-PIPE-18]

tech-stack:
  added: []
  patterns:
    - "idx-journal is a SEPARATE FastMCP process from idx-data (two .mcp.json stdio entries),
      not a second namespace mounted on the same process -- preserves the ability to grant a
      session read-only access by which process it spawns (RESEARCH Open Question 2)"
    - "idx-journal holds no lifespan, no connection pool -- every read tool resolves paths
      from REPO_ROOT (Path(__file__).resolve().parents[2]) and reads git-backed state only
      (frontmatter, policy/, ledger/predictions.jsonl, analysis/); tests monkeypatch
      reads.REPO_ROOT to a scratch git repo rather than chdir, exercising the real
      path-building code"
    - "Every caller-influenced path is built from either the shared Ticker type
      (^[A-Z]{4}$, pre-validated by FastMCP before the tool body runs) or a Literal mapped
      through a fixed dict (_POLICY_PATHS) -- never a raw string -- and re-checked with
      path.resolve().is_relative_to(REPO_ROOT.resolve()) as a second layer (T-08-02/T-08-20)"
    - "An empty result list (list_positions, list_watchlist, read_analysis_artifacts with no
      artifacts) is data=[] with as_of=today(), never data=None -- 'queried, found nothing'
      is distinct from 'the directory itself is missing', which get_position's data=None
      gap envelope represents instead"
    - "get_position validates through PositionAdapter but never lets a ValidationError hide
      the file -- schema_valid/schema_error surface a broken thesis so it can be fixed
      (T-08-22), matching PROJECT.md's 'never lose a thesis or the reasoning behind it'"

key-files:
  created:
    - mcp_servers/idx_journal/server.py
    - mcp_servers/idx_journal/tools/__init__.py
    - mcp_servers/idx_journal/tools/reads.py
    - engine/tests/test_idx_journal_reads.py
  modified:
    - .mcp.json
    - mcp_servers/envelope.py

key-decisions:
  - "RESEARCH Open Question 2 resolved: two separate FastMCP processes (idx-data, idx-journal),
    two .mcp.json stdio entries -- not one process mounting both tool namespaces. A single
    process could not be selectively disabled per session, which would erase the read/write
    trust-boundary property blueprint §6 calls for."
  - "RESEARCH Open Question 3 resolved: read_analysis_artifacts ships now (JRNL-01 requires
    reads to expose prior analysis artifacts); write_analysis_artifact is deferred to Phase 9's
    PIPE-18, since nothing writes to analysis/<T>/<date>/<agent>.md yet and a write tool with
    no caller and no test data would be untested surface."
  - "get_calibration (blueprint §6.2) and write_report (blueprint §6.2) are deliberately NOT
    built: REFL-03/REFL-04 (hit rate/Brier by conviction) are v2 requirements per
    REQUIREMENTS.md, and daily_engine.py writes reports directly with no Phase-8 requirement
    routing that through the journal (Phase-9 PIPE-17 concern)."
  - "read_policy's PolicyName Literal maps through a fixed _POLICY_PATHS dict of exactly 8
    entries -- the caller never supplies a path fragment, so there is no traversal surface at
    all for policy reads, not even a sanitised one (T-08-20)."
  - "conviction-scale and conviction-scale-yml both populate PolicyDoc.parsed from
    engine.ledger.store.load_conviction_scale (D-13's single canonical source) rather than a
    second YAML parse in this module, even though conviction-scale.md's text is prose and
    conviction-scale.yml's text is the raw file."

requirements-completed: [JRNL-01, INT-01]

# Metrics
duration: ~55min
completed: 2026-08-25
---

# Phase 08 Plan 06: idx-journal read tools (position, policy, predictions, artifacts, health) Summary

**Stood up the second MCP server, `idx-journal`, as its own stdio process with no database dependency, and shipped its read half: a holding's stored thesis (with the CAS tokens a later write must present), the IPS/conviction-scale policy by name, open predictions, prior (today: empty) analysis artifacts, and the journal's own writability -- all seven tools proved against a real scratch git repo, no mocking of git or the filesystem.**

## What was built

**Task 1 -- `idx-journal` server bootstrap (`mcp_servers/idx_journal/server.py`) and the second `.mcp.json` entry.** A separate `FastMCP("idx-journal")` process, deliberately not a second namespace mounted on `idx-data`'s process -- the read/write trust-boundary split (blueprint §6) is enforced by which process a Claude Code session spawns, and that property only survives if the two servers are genuinely two processes. `REPO_ROOT = Path(__file__).resolve().parents[2]` resolves from `mcp_servers/idx_journal/server.py` to the repository root (asserted directly in the test suite via `(REPO_ROOT / "pyproject.toml").exists()`). The server holds no lifespan and no connection pool -- every fact it serves lives in git. `.mcp.json` now declares both `idx-data` and `idx-journal` as stdio entries, byte-identical idx-data stanza preserved. A placeholder `tools/reads.py` was created in this task so `_register_all()`'s import succeeds at server-start time, then fully implemented in Task 2 (both the RED test-only commit and the GREEN implementation commit reconstruct against real placeholder/implementation states, not just written together -- see TDD Gate Compliance below).

**Task 2 -- the seven read tools (`mcp_servers/idx_journal/tools/reads.py`), TDD.** `get_position` reads `positions/<T>.md` through `read_thesis_file` (the sole sanctioned frontmatter reader), validates through `PositionAdapter`, and returns `schema_valid`/`schema_error` alongside the raw frontmatter and body rather than raising -- a broken thesis file must stay readable so it can be fixed (T-08-22). It also returns `cas_head`/`cas_blob` via `engine.journal.cas.read_cas_token`, the tokens plans 08-07/08-08's writes will need to present unchanged. A missing ticker returns the explicit `Envelope(data=None)` gap, not an exception. `list_positions`/`list_watchlist` return every `positions/*.md`/`watchlist/*.md` summary (optionally filtered by status), with an empty result rendered as `data=[]` and `as_of=today()` -- "queried, found nothing," distinct from a missing directory. `read_policy` maps its 8-value `PolicyName` Literal through a fixed `_POLICY_PATHS` dict (no traversal surface at all, T-08-20) and, for `conviction-scale`/`conviction-scale-yml`, populates `parsed` from `engine.ledger.store.load_conviction_scale` -- D-13's single canonical source, never re-parsed here. `get_open_predictions` filters the ledger to `graded_at is None` rows via the existing `read_predictions`/`open_predictions`. `read_analysis_artifacts` against today's nonexistent `analysis/` directory returns an empty artifact list with `directory_exists: false`, an honest empty ahead of Phase 9's PIPE-18 write path. `journal_health` wraps `mcp_servers.idx_journal.health.check_journal` in an `Envelope`. Every caller-influenced path (ticker, date) is re-checked with `path.resolve().is_relative_to(REPO_ROOT.resolve())` behind the `Ticker` pattern constraint (T-08-02), proved directly by `test_path_traversal_is_rejected`.

## Verification

- `uv run pytest engine/tests/test_idx_journal_reads.py -q` -- 16 tests pass (exceeds the 14-test acceptance floor)
- `uv run pytest -q` -- exit 0; the "1 snapshot failed" line is `test_formula_change_without_version_bump_is_caught`'s pre-existing, documented syrupy artifact (unrelated to this plan, per 08-05-SUMMARY.md)
- `uv run ruff check mcp_servers/` -- all checks passed
- `uv run mypy` -- 0 errors in files this plan touched; the 4 remaining findings are pre-existing, in `test_record_override.py`/`test_daily_engine.py`, outside this plan's `files_modified`
- `Client(mcp).list_tools()` on `mcp_servers.idx_journal.server.mcp` returns exactly `get_open_predictions, get_position, journal_health, list_positions, list_watchlist, read_analysis_artifacts, read_policy` (asserted in `test_exactly_seven_read_tools_are_registered`)
- `.mcp.json` declares exactly `{idx-data, idx-journal}`, both `type: stdio` / `command: uv` / `--no-sync`
- `grep -rn "print(" mcp_servers/` and the `write_thesis_file`/`git commit`/`git push` grep both only match this-plan's own docstring prose (identical to the pre-existing pattern in `mcp_servers/idx_data/server.py`), confirmed by inspecting non-docstring lines directly -- no actual `print()` call or write/commit/push operation exists in either server package

## TDD Gate Compliance

Task 2 followed RED -> GREEN as two real, separately-verified states (not written together and split after the fact):
- RED: `test(08-06): add failing test for idx-journal read tools (JRNL-01, INT-01)` (`7c51b4c`) -- committed with `reads.py` still Task 1's placeholder; run and confirmed failing (`test_exactly_seven_read_tools_are_registered` failed on tool count, every fixture-dependent test errored on `reads_module` having no `REPO_ROOT` to monkeypatch).
- GREEN: `feat(08-06): idx-journal read tools ... (JRNL-01, INT-01)` (`10483ab`) -- the full `reads.py` implementation plus `envelope.py`'s `SRC_HEALTH` constant restored, all 16 tests passing, full suite/ruff/mypy re-verified clean before commit.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking issue] `frontmatter.get(...)` values are typed `object`, not `str`/`int`/`float`, under mypy strict**
- **Found during:** Task 2, first `uv run mypy` pass
- **Issue:** `python-frontmatter`'s `Post.metadata` is `dict[str, object]` (from `**metadata: object` in its own source). Passing `frontmatter.get("rating")` etc. directly into `PositionSummary`/`WatchlistSummary` fields typed `str | None`/`int | None`/`float | None` failed mypy strict (`arg-type`).
- **Fix:** Added small `_opt_str`/`_opt_int`/`_opt_float` narrowing helpers (isinstance-based, `bool` excluded from the int/float checks since `bool` is an `int` subclass) and routed every frontmatter-derived optional field through them.
- **Files modified:** `mcp_servers/idx_journal/tools/reads.py`
- **Commit:** `10483ab`

No other deviations. Both tasks otherwise match the plan's `<action>` blocks.

## Known Stubs

None. `read_analysis_artifacts` returning an empty list against today's nonexistent `analysis/` directory is not a stub -- it is the plan's own explicitly specified, tested behavior (RESEARCH Open Question 3: the write path is deliberately Phase 9's PIPE-18, and this read tool is honest about there being nothing to read yet).

## Threat Flags

None. This plan's changes are exactly the mitigations its own `<threat_model>` (T-08-02, T-08-14, T-08-16, T-08-20, T-08-21, T-08-22) specified in advance -- no new, unmodeled surface was introduced. T-08-09 (spoofing via a rogue local process) remains an accepted residual risk per D-06, unchanged by this plan.

## Self-Check: PASSED

- All 6 created/modified key files confirmed present on disk (`ls -la`)
- All 3 task/gate commit hashes (`ff1537b`, `7c51b4c`, `10483ab`) confirmed present in `git log --oneline`
