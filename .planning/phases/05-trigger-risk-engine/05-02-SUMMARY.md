---
phase: 05-trigger-risk-engine
plan: 02
subsystem: risk
tags: [pydantic, ruamel-yaml, policy-parsing, decimal, fail-closed]

requires:
  - phase: 01-governance-policy-thesis-foundation
    provides: "policy/IPS.md's ## Grandfathered Breaches prose table and ## Position Sizing caps"
  - phase: 03-idx-access-etl
    provides: "engine/etl/auto_rejection.py's YAML(typ=\"safe\")/Regime/RegimeFile loader pattern, copied verbatim"
provides:
  - "engine/risk/portfolio.py: load_portfolio_value + position_value_idr, the only source of absolute-IDR position size (D-10/D-11)"
  - "engine/risk/grandfather.py: load_grandfathered + grandfather_for, RISK-04's static-subject-lookup grandfathering check (D-13)"
  - "policy/grandfathered_breaches.yml: structured companion to IPS.md's Grandfathered Breaches table"
  - "policy/IPS.md's ## Portfolio Value section: Rp 523,049,803 as of 2026-08-17"
  - "engine/tests/test_policy_docs.py: cross-file sync assertions preventing the YAML and prose from drifting apart"
affects: [05-03, 05-04, 05-07, RISK-02, RISK-04, T_VALUE_DRY]

tech-stack:
  added: []
  patterns:
    - "Section-scoped regex parsing of policy/IPS.md: slice text between a heading and the next '\\n## ' heading before applying value regexes, so a neighbouring section's similarly-named field is never picked up (engine/risk/portfolio.py::_section_slice)"
    - "Fail-closed policy parsers: raise a named LookupError subclass on any parse miss, never default to 0/None/a hard-coded constant (PortfolioValueError, mirroring auto_rejection.py's RegimeUnknownError)"
    - "Static subject-lookup grandfathering: RISK-04 matches (subject_type, subject) against a small YAML allow-list plus a percentage-point deepening tolerance, not a proposed-trade simulation (05-RESEARCH.md Pitfall 5)"

key-files:
  created:
    - engine/risk/portfolio.py
    - engine/risk/grandfather.py
    - engine/schema/grandfathered.py
    - policy/grandfathered_breaches.yml
    - engine/tests/test_portfolio_value.py
    - engine/tests/test_grandfathered.py
  modified:
    - policy/IPS.md
    - engine/tests/test_policy_docs.py

key-decisions:
  - "position_value_idr uses Decimal ROUND_HALF_EVEN quantized to whole rupiah, matching engine/compute/'s existing Decimal-quantize discipline"
  - "grandfather_for's deepening_tolerance_pp comparison is observed_pct > entry.weight_pct + tolerance -> None; sector subject matching is case-insensitive on stripped text, position/ticker matching stays exact and case-sensitive"
  - "test_grandfathered_yaml_matches_the_ips_prose_table matches the YAML's sector entry against the prose cell by startswith(), since the prose cell carries an explanatory suffix ('Financials sector (BBCA + BBRI)') the YAML deliberately omits"

patterns-established:
  - "Dated, hand-edited ## <Name> sections in policy/IPS.md that the engine parses directly are a load-bearing contract, not decoration -- reformatting breaks the parser loudly (PortfolioValueError), never silently"

requirements-completed: [RISK-02, RISK-04]

duration: ~10min
completed: 2026-08-17
---

# Phase 05 Plan 02: Portfolio Value and Grandfathered Breaches Summary

**Fail-closed portfolio-value parser (`engine/risk/portfolio.py`) and a structured, deepening-tolerant grandfather-breach lookup (`engine/risk/grandfather.py`) resolving the two policy-input schema gaps 05-RESEARCH.md flagged as blocking RISK-02/RISK-04.**

## Performance

- **Duration:** ~10 min (commit span 19:57:54–20:02:02 WIB; excludes upfront context reading)
- **Started:** 2026-08-17T19:5x (approx, first task commit 19:57:54+07:00)
- **Completed:** 2026-08-17T20:02:02+07:00
- **Tasks:** 3
- **Files modified:** 8 (6 created, 2 modified)

## Accomplishments
- `policy/IPS.md` now carries a dated `## Portfolio Value` section (Rp 523,049,803 as of 2026-08-17), and `engine/risk/portfolio.py` parses it section-scoped and fails closed (`PortfolioValueError`) on any missing/malformed line — never a guessed default.
- `policy/grandfathered_breaches.yml` structures the three BREACHED subjects from IPS.md's prose table (BBCA, BBRI, Financials sector) with an operator-tunable `deepening_tolerance_pp`; `engine/schema/grandfathered.py` rejects a "breach" that isn't actually over its cap and rejects duplicate/ticker-mismatched entries at load time.
- `engine/risk/grandfather.py::grandfather_for` implements RISK-04 as a static `(subject_type, subject)` lookup with a percentage-point deepening tolerance — per 05-RESEARCH.md Pitfall 5, explicitly not a proposed-trade simulation.
- `engine/tests/test_policy_docs.py` gained three cross-file assertions that fail CI if `policy/IPS.md`'s prose table and `policy/grandfathered_breaches.yml` disagree on weight, cap, or dated value; sabotage-tested live (temporarily changed `weight_pct: 42.2` → `43.2`, confirmed the test fails, reverted).

## Task Commits

Each task was committed atomically:

1. **Task 1: `## Portfolio Value` in IPS.md and a fail-closed parser (D-10/D-11)** - `388db70` (feat)
2. **Task 2: policy/grandfathered_breaches.yml, its schema and its loader (D-13)** - `35dbce1` (feat)
3. **Task 3: policy-doc contract tests keeping the YAML and the prose in sync** - `32ebb6b` (test)

**Deferred-items log:** `299b5f4` (docs — pre-existing, out-of-scope syrupy quirk noted, not fixed)

_Note: this plan's tasks had no checkpoints; all three ran fully autonomously._

## Files Created/Modified
- `policy/IPS.md` — new `## Portfolio Value` section (additive-only diff, 24 insertions, 0 deletions), placed after `## Scope` and before `## Position Sizing`
- `engine/risk/portfolio.py` — `PortfolioValue`, `PortfolioValueError`, `load_portfolio_value`, `position_value_idr`
- `engine/risk/grandfather.py` — `load_grandfathered`, `grandfather_for`
- `engine/schema/grandfathered.py` — `GrandfatheredBreach`, `GrandfatheredFile`, `GrandfatheredFileAdapter`
- `policy/grandfathered_breaches.yml` — the three BREACHED subjects (BBCA, BBRI, Financials), `deepening_tolerance_pp: 5.0`
- `engine/tests/test_portfolio_value.py` — 10 tests, no DB
- `engine/tests/test_grandfathered.py` — 12 tests, no DB
- `engine/tests/test_policy_docs.py` — extended: `IPS_REQUIRED_HEADINGS`/`IPS_REQUIRED_VALUES`, `GRANDFATHERED_YML_PATH`, and 3 new sync tests
- `engine/risk/__init__.py` — new package init (the directory previously held only `.gitkeep`)

## Decisions Made
- `position_value_idr` computed exactly per the plan's spec: `Decimal(str(weight_pct)) / 100 * total_equity_idr`, quantized `ROUND_HALF_EVEN` to whole rupiah. Verified against the plan's literal expectations independently before writing the test (BBCA 28.7% → 150,115,293; CBDK 9.6% → 50,212,781) — both matched exactly.
- Sector-subject matching in `grandfather_for` is case-insensitive on stripped text (`"financials" == "Financials"`); ticker/position matching stays exact and case-sensitive, per the plan.
- The prose-table sync test matches the YAML's `Financials` sector entry against the prose row via `startswith()`, since the prose cell (`Financials sector (BBCA + BBRI)`) carries an explanatory suffix the YAML deliberately does not.

## Deviations from Plan

None — plan executed exactly as written. One minor lint fix (an over-100-char line in the new `test_grandfathered_yaml_matches_the_ips_prose_table` wrapped to satisfy `ruff`'s `E501`) was applied inline before the Task 3 commit, not as a separate deviation-worthy fix.

## Issues Encountered
`uv run pytest` (full suite) prints a syrupy `snapshot report summary` line (`1 snapshot failed. 8 snapshots passed.`) originating from `engine/tests/test_indicators.py` (Phase 04, commit `6301059`), but the overall pytest run exits `0` and no individual test is marked failed. Confirmed pre-existing and unrelated to any file this plan touched (git-blamed to a Phase 04 commit, not present in any file this plan modified). Logged in `.planning/phases/05-trigger-risk-engine/deferred-items.md` per the scope-boundary rule; not fixed.

## User Setup Required
None — no external service configuration required.

## Next Phase Readiness
- `engine/risk/portfolio.py::position_value_idr` and `engine/risk/grandfather.py::grandfather_for` are ready for plan 05-04 (`T_VALUE_DRY`) and 05-07 (`RISK-02`) to import directly — both were the explicit blockers 05-RESEARCH.md's Pitfall 1 and Pitfall 5 named.
- No blockers. `policy/IPS.md`'s Portfolio Value figure is a manually-updated operator snapshot; a future edit that changes the number without updating the `test_ips_portfolio_value_parses` round-trip assertion will fail CI loudly, which is the intended behaviour.

## Self-Check: PASSED

All claimed files verified present; all claimed commit hashes verified in `git log`.

---
*Phase: 05-trigger-risk-engine*
*Completed: 2026-08-17*
