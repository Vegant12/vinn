---
phase: 03-market-data-ingestion
plan: 02
subsystem: database
tags: [pydantic, ruamel-yaml, schema-validation, corporate-actions]

# Dependency graph
requires:
  - phase: 01-governance-policy-thesis-foundation
    provides: "engine/schema/ conventions (frozen + extra=forbid + model_validator coherence checks) from disclosure.py and watchlist.py"
provides:
  - "universe/tracked.yml — the 7-ticker D-01 ETL universe (BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA), operator-authored, decoupled from watchlist/*.md"
  - "engine/schema/tracked_universe.py — TrackedTicker/TrackedUniverse Pydantic models + load_tracked_universe() ruamel round-trip loader"
  - "engine/schema/corporate_action.py — CorporateAction/CorporateActionAdapter, DATA-05's structured-integer-ratio-pair contract"
affects: [03-03, 03-04, 03-05, 03-06, 03-07, 03-08, 03-09, 03-10, 03-11, 03-12, 03-13, 03-14, 03-15]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Frozen, extra=forbid Pydantic model + model_validator(mode=after) coherence check (matches disclosure.py/watchlist.py exactly)"
    - "ruamel.yaml typ=rt round-trip load for operator-authored YAML config, mirroring engine/journal/frontmatter_io.py's diff-hygiene discipline"
    - "Deterministic sha256 action_id() as a Postgres primary-key generator, computed at the schema layer before any SQL write"

key-files:
  created:
    - universe/tracked.yml
    - engine/schema/tracked_universe.py
    - engine/schema/corporate_action.py
    - engine/tests/test_tracked_universe.py
    - engine/tests/test_corporate_action_schema.py
    - .planning/phases/03-market-data-ingestion/deferred-items.md
  modified:
    - engine/tests/test_policy_docs.py

key-decisions:
  - "Reworded corporate_action.py's docstring/comment to avoid a literal 'ratio:' substring — the plan's own template text ('no `ratio: str` field') would have failed its own acceptance-criteria grep for 'ratio:' absence"
  - "Updated test_policy_docs.py's hardcoded universe/*.yml allow-list to include tracked.yml, since that test's equality check predates this plan's authorized new file"

patterns-established:
  - "engine/schema/*.py: frozen + extra=forbid + Annotated[str, Field(pattern=r'^[A-Z]{4}$')] ticker + model_validator(mode=after) coherence check + module-level TypeAdapter — now established across disclosure.py, watchlist.py, tracked_universe.py, corporate_action.py"

requirements-completed: [DATA-05]

# Metrics
duration: ~20min
completed: 2026-08-14
---

# Phase 3 Plan 2: Tracked Universe and Corporate Action Schema Summary

**Two typed data contracts — a 7-ticker operator-authored ETL universe and a corporate-action record whose share ratio can only be a validated integer pair, never free text**

## Performance

- **Duration:** ~20 min
- **Started:** 2026-08-14T08:48Z (approx.)
- **Completed:** 2026-08-14T09:08Z
- **Tasks:** 2 (both TDD: RED then GREEN)
- **Files modified:** 7 (5 created, 1 modified for a scope-boundary fix, 1 deferred-items log)

## Accomplishments

- `universe/tracked.yml` declares the exact 7 D-01 tickers (BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA), loaded through a frozen, validated Pydantic model that rejects duplicates, empty lists, malformed tickers, and unknown keys.
- `engine/schema/corporate_action.py` makes DATA-05's "ratio is two integers, never free text" true at the type boundary: `extra="forbid"` rejects any `ratio="5:1"` string, a coherence validator enforces complete ratio pairs for SPLIT/REVERSE_SPLIT/RIGHTS/BONUS, cash-only for DIVIDEND, and non-empty evidence when `ratio_confidence="manual"`.
- `action_id()` gives a deterministic sha256 primary key (`ticker|action_type|ex_date|source`) for the `corporate_actions.id` column the 03-12 ETL will write to.
- 18 new tests (7 tracked-universe, 11 corporate-action), each anchored to a specific failure signal per the plan's `<behavior>` bullets.

## Task Commits

Each task followed the plan's TDD mandate (RED test commit, then GREEN implementation commit):

1. **Task 1: universe/tracked.yml and its Pydantic schema**
   - `d370021` test(03-02): add failing tests for tracked-universe schema
   - `bc9fda1` feat(03-02): add tracked-ticker universe config and schema
2. **Task 2: CorporateAction schema — DATA-05 structured integer pairs**
   - `6358542` test(03-02): add failing tests for CorporateAction schema
   - `d4dccbe` feat(03-02): add CorporateAction schema — DATA-05 structured ratio pairs
3. **Scope-boundary fix** (Rule 1, directly caused by Task 1's new file)
   - `076fc78` fix(03-02): update universe/*.yml allow-list for tracked.yml

**Plan metadata:** (this commit, made by the executor after this summary)

## Files Created/Modified

- `universe/tracked.yml` — the 7-ticker D-01 ETL universe, operator-authored
- `engine/schema/tracked_universe.py` — `TrackedTicker`, `TrackedUniverse`, `TrackedUniverseAdapter`, `load_tracked_universe()`
- `engine/schema/corporate_action.py` — `CorporateAction`, `CorporateActionAdapter`, `SHARE_RATIO_ACTIONS`, `MAX_RATIO_SIDE`
- `engine/tests/test_tracked_universe.py` — 7 tests covering every `<behavior>` bullet plus the real-file load
- `engine/tests/test_corporate_action_schema.py` — 11 tests covering every `<behavior>` bullet plus `action_id()` stability
- `engine/tests/test_policy_docs.py` — updated `test_universe_files_parse`'s hardcoded `universe/*.yml` allow-list to include `tracked.yml` (see Deviations)
- `.planning/phases/03-market-data-ingestion/deferred-items.md` — new file logging one out-of-scope pre-existing ruff finding

## Decisions Made

- Reworded the module docstring and field comment in `corporate_action.py` away from the plan's literal template text ("no \`ratio: str\` field") because that exact phrase contains the substring `ratio:`, which the plan's own acceptance criteria greps for absence of. Preserved the same meaning ("no free-text ratio field... passing `ratio="5:1"` is a ValidationError") without the literal match.
- Used `CorporateActionAdapter.validate_python(dict)` throughout the test suite instead of `CorporateAction(**dict)` — matches the existing `test_watchlist_schema.py` convention and avoids `mypy --strict` errors from unpacking a loosely-typed `dict[str, object]` into a frozen model's keyword arguments.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Plan's docstring template contained a self-defeating literal string**
- **Found during:** Task 2 acceptance-criteria verification (`grep -q 'ratio:' engine/schema/corporate_action.py` was expected to FAIL/not-match)
- **Issue:** The plan's own action block specified the comment text "There is deliberately no \`ratio: str\` field" — this literal text contains the substring `ratio:`, so the acceptance criteria's negative grep would incorrectly fail even though no such field exists.
- **Fix:** Reworded both the module docstring and the inline field comment to convey the same meaning ("no free-text ratio field... `ratio="5:1"` is a ValidationError") without using the literal `ratio:` substring.
- **Files modified:** `engine/schema/corporate_action.py`
- **Verification:** `grep -q 'ratio:' engine/schema/corporate_action.py` now correctly fails to match (exit 1); `grep -q 'SHARE_RATIO_ACTIONS'` and `grep -q 'def action_id'` still pass.
- **Committed in:** `d4dccbe` (Task 2 GREEN commit)

**2. [Rule 1 - Bug] Repo-hygiene test hardcoded the exact universe/*.yml set**
- **Found during:** Full-suite verification pass after Task 2 (`uv run pytest engine/tests/`)
- **Issue:** `engine/tests/test_policy_docs.py::test_universe_files_parse` asserted `sorted(universe/*.yml) == ["candidates.yml", "excluded.yml"]` — an equality check written before this plan's `universe/tracked.yml` was authorized (D-01/D-02). Adding the plan-mandated file broke a pre-existing, unrelated test.
- **Fix:** Extended the allow-list to `["candidates.yml", "excluded.yml", "tracked.yml"]`, keeping it an explicit list (not a bare `len()` check) so the test's real purpose — catching a re-added `universe/watchlist.yml` dual-write (D-24) — stays intact. Also added `tracked.yml` to the parse-check loop above it.
- **Files modified:** `engine/tests/test_policy_docs.py`
- **Verification:** `uv run pytest engine/tests/ -q` — full suite green (all tests pass).
- **Committed in:** `076fc78`

---

**Total deviations:** 2 auto-fixed (both Rule 1 — bugs directly caused by this plan's own required output, not pre-existing or out-of-scope)
**Impact on plan:** Both fixes were necessary for the plan's own acceptance criteria and the repo's existing test suite to pass simultaneously. No scope creep — no other files touched.

## Issues Encountered

- `uv run ruff check .` (repo root, not scoped to `engine/`) surfaced a pre-existing import-order warning in `scripts/lookup_ref_price.py`, unrelated to this plan's changes (present since Phase 1, commit `401e8f7`). Logged to `deferred-items.md` per the scope-boundary rule rather than fixed here; 03-PATTERNS.md already flags this file for a real rewrite when `yfinance` graduates to a project dependency later in Phase 3.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- `load_tracked_universe().codes()` is the single authoritative ticker list every later Phase 3 ETL plan (OHLCV, flow, flags, financials, ownership, corporate actions) can import directly.
- `CorporateAction`/`CorporateActionAdapter`/`action_id()` are ready for `engine/etl/corporate_actions.py` (plan 03-12) and `scripts/manual_ca_entry.py` (plan referencing D-08) to construct against — the `infra/schema.sql` `corporate_actions` table (plan 03-01) has matching `ratio_old_shares`/`ratio_new_shares`/`ratio_confidence` integer/text columns to round-trip into.
- No blockers for downstream plans in this wave.

---
*Phase: 03-market-data-ingestion*
*Completed: 2026-08-14*

## Self-Check: PASSED

All 7 created/modified files confirmed present on disk (`ls -la`). All 5 referenced commit
hashes (`d370021`, `bc9fda1`, `6358542`, `d4dccbe`, `076fc78`) confirmed in `git log`.
