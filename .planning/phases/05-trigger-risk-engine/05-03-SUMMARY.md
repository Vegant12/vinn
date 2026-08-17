---
phase: 05-trigger-risk-engine
plan: 03
subsystem: engine
tags: [pydantic, ruamel-yaml, trigger-engine, policy-file, mute]

# Dependency graph
requires:
  - phase: 05-trigger-risk-engine
    provides: "plan 05-01's engine/schema/trigger.py (TriggerId Literal, ALWAYS_ESCALATING frozenset)"
provides:
  - "engine/schema/mute.py -- Mute / MuteFile Pydantic contract with the always-escalating rejection validator"
  - "engine/triggers/mutes.py -- load_mutes / is_muted"
  - "policy/muted_triggers.yml -- operator-authored mute list (D-08), seeded empty"
affects: [05-04, 05-05, 05-06, 05-07, 05-08, 05-09, 05-10, 05-11, 05-12]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Policy-file pair (schema + loader) mirroring engine/etl/auto_rejection.py's Regime/RegimeFile shape"
    - "Defensive guard duplicated at both load time (Pydantic validator) and lookup time (is_muted) for a hard security rule, so a hand-built/bypassed object still cannot violate it"

key-files:
  created:
    - engine/schema/mute.py
    - engine/triggers/mutes.py
    - engine/tests/test_mutes.py
    - policy/muted_triggers.yml
  modified: []

key-decisions:
  - "MuteFile.mutes defaults to an empty tuple with no min_length, deliberately diverging from RegimeFile.regimes -- an empty muted_triggers.yml is the expected steady state, not a misconfiguration"
  - "is_muted carries its own ALWAYS_ESCALATING guard independent of Mute._coherent's load-time rejection, so a hand-built Mute (e.g. via model_construct in a future test/fixture) still cannot suppress an always-escalating trigger"
  - "Overlapping mute windows on the same (ticker, trigger_id) are rejected at MuteFile load time -- prevents a temporary mute from being chained into an effectively permanent one without any single entry individually violating TRIG-07"

patterns-established:
  - "A mute suppresses the action, not the record: the header comment in muted_triggers.yml and mute.py's docstring both state that a fired-but-muted trigger is still written to the triggers table with muted=TRUE"

requirements-completed: [TRIG-07]

# Metrics
duration: 8min
completed: 2026-08-17
---

# Phase 5 Plan 03: Mute Policy (TRIG-07) Summary

**Trigger mutes as an operator-authored, git-diffable YAML policy file (`policy/muted_triggers.yml`) validated by a Pydantic contract that rejects always-escalating rule ids and permanent (no-expiry) mutes at load time, with a second independent guard at lookup time.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-08-17T20:10:15+07:00 (first task commit)
- **Completed:** 2026-08-17T20:13:22+07:00 (second task commit)
- **Tasks:** 2 completed
- **Files modified:** 4 (all new)

## Accomplishments
- `engine/schema/mute.py`: `Mute` model rejects an always-escalating `trigger_id` (imported from `engine.schema.trigger.ALWAYS_ESCALATING`, never re-declared) and any `expiry <= added`; `MuteFile` rejects overlapping mute windows on the same `(ticker, trigger_id)` pair
- `engine/triggers/mutes.py`: `load_mutes()` mirrors `auto_rejection.load_regimes` (safe-only YAML, validated, sorted); `is_muted()` is a pure, inclusive-boundary lookup with a defensive `ALWAYS_ESCALATING` guard independent of the schema-level rejection
- `policy/muted_triggers.yml` seeded empty (`mutes: []`), header documents TRIG-07/D-08/D-09 and the un-mutable rule set
- 24 unit tests in `engine/tests/test_mutes.py`: boundary-inclusive expiry, per-`(ticker, rule)` scoping, always-escalating rejection parametrized over the live `ALWAYS_ESCALATING` frozenset, expiry coherence, `extra="forbid"` typo rejection, overlapping-window rejection, and a hand-built-`Mute` bypass test proving `is_muted`'s defensive guard holds independently of schema validation

## Task Commits

Each task was committed atomically:

1. **Task 1: Mute / MuteFile schema and the seeded policy file** - `2a05d8b` (feat)
2. **Task 2: load_mutes / is_muted and the TRIG-07 unit tests** - `33a975f` (feat)

_No plan-metadata commit in this worktree-agent execution -- the orchestrator commits SUMMARY.md/REQUIREMENTS.md centrally after merge._

## Files Created/Modified
- `engine/schema/mute.py` - `Mute`/`MuteFile` Pydantic models, `MuteFileAdapter`, the always-escalating and expiry-coherence validators
- `engine/triggers/mutes.py` - `DEFAULT_PATH`, `load_mutes()`, `is_muted()`
- `engine/tests/test_mutes.py` - 24 tests covering every rejection path and the inclusive date-window lookup
- `policy/muted_triggers.yml` - seeded empty mute list with a header documenting TRIG-07/D-08/D-09

## Decisions Made
- Diverged `MuteFile.mutes` from `RegimeFile.regimes` by omitting `min_length=1` — documented inline as deliberate, since an empty mute file is the expected steady state, unlike a regime file which must always describe at least one auto-rejection regime.
- Kept `is_muted`'s `ALWAYS_ESCALATING` guard even though `Mute._coherent` already makes a matching mute unconstructible through normal validation, because the plan's threat register (T-05-11) calls for a second independent layer that survives a hand-built or `model_construct`-bypassed `Mute`.

## Deviations from Plan

None - plan executed exactly as written. `engine/tests/test_mutes.py` required one mypy-driven adjustment not called out in the plan text: the `_mute()` test helper and the `always_escalating` parametrized test needed `TriggerId`-typed/`cast()`-annotated arguments rather than plain `str`, to satisfy `uv run mypy engine/` under strict typing on `engine/`. This is a type-annotation-only change with no behavioral effect, applied under Rule 3 (blocking issue — `mypy` was a required verification gate for Task 2).

## Issues Encountered

None beyond the mypy annotation noted above.

## Manual Sabotage Check (per plan `<verification>`)

Performed and reverted, as specified: temporarily set `policy/muted_triggers.yml`'s `mutes:` to a single `T_STOP` entry and confirmed `uv run pytest engine/tests/test_mutes.py -q` failed 2 tests (`test_load_mutes_over_the_real_policy_file_validates`, `test_load_mutes_default_path_matches_real_policy_file`) with `ValidationError: 'T_STOP' always-escalates and cannot be muted (blueprint 7.2 HARD RULE, D-09)`. Reverted via `git checkout -- policy/muted_triggers.yml`; full test suite green afterward, working tree clean.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- `engine/triggers/mutes.py::is_muted` is ready to be called from the trigger evaluation loop (plans 05-04+) to set `TriggerRow.muted` before writing to the `triggers` table.
- Pre-existing, unrelated syrupy snapshot-report quirk in `engine/tests/test_indicators.py` (first noted in 05-02's deferred-items.md) reproduces identically after this plan's changes; confirmed unrelated (isolated run, exit code 0, no import relationship to files this plan touched) and logged again in `deferred-items.md` under `## 05-03` for awareness. Not fixed here — out of scope for TRIG-07.

## Self-Check: PASSED

- FOUND: engine/schema/mute.py
- FOUND: engine/triggers/mutes.py
- FOUND: engine/tests/test_mutes.py
- FOUND: policy/muted_triggers.yml
- FOUND commit 2a05d8b
- FOUND commit 33a975f

---
*Phase: 05-trigger-risk-engine*
*Completed: 2026-08-17*
