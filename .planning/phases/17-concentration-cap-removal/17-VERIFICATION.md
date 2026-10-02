---
phase: 17-concentration-cap-removal
verified: 2026-10-02T00:00:00Z
status: passed
score: 5/5 must-haves verified
overrides_applied: 0
---

# Phase 17: Concentration Cap Removal Verification Report

**Phase Goal:** The single-position, sector and top-5 concentration caps and their grandfathering machinery retire, with the reasoning preserved on the record, and every downstream consumer of the removed checks' output degrades gracefully.
**Status:** passed
**Re-verification:** No, initial verification

## Observable Truths

| # | Truth (ROADMAP SC) | Status | Evidence |
|---|---|---|---|
| 1 | Caps no longer fire; grandfather.py and schema module retired; RISK_RULESET_VER bumped | VERIFIED | `CHECK_ORDER = ("liquidity","ticker_flag","correlated_cluster")` in engine/risk/checks.py:201. `engine/risk/grandfather.py` and `engine/schema/grandfathered.py` do not exist. `CheckId` Literal narrowed to the 3 live ids, `RETIRED_CHECK_IDS` added (engine/schema/risk_verdict.py). `RISK_RULESET_VER = "2.0.0"` (engine/risk/version.py:24). |
| 2 | IPS.md states no position-size limit applies, with dated reasoning kept | VERIFIED | policy/IPS.md line 43 `## Position Sizing — removed`, "No position-size limit applies", dated 2026-10-02. Retired sections kept in docs/archive/phase-17-retired-caps/policy/IPS-retired-sections.md. |
| 3 | 68.25% annotated pre-removal in the same change as the code deletion | VERIFIED | Annotated in ci.yml:210, test_trigger_replay.py:56 and STATE.md:102, all dated 2026-10-02 and marked trigger-only. Landed in the single commit 61eb472 along with the code deletion. |
| 4 | Brief paths degrade gracefully against absence of removed checks' output | VERIFIED | Plan 17-01 added `test_risk_absence_*` tests. `load_risk_verdicts` and the `write_date` stale-row DELETE are scoped to `CHECK_IDS` (17-02, confirmed by the review). Full test run passes. |
| 5 | Liquidity, ticker-flag and correlated-cluster checks unchanged; retired tests archived | VERIFIED | Live-checks golden passes without a snapshot update (test_risk_checks snapshots 3/3 pass). Archive has 8 retired tests as `.txt` under docs/archive/phase-17-retired-caps/tests, so pytest does not collect them (`testpaths = ["engine/tests"]`), plus a README. |

**Score:** 5/5

## Requirements Coverage

| Requirement | Status | Evidence |
|---|---|---|
| RISK-07 caps removed | SATISFIED | Truth 1 |
| RISK-08 grandfather retired, CheckId narrowed, ver bumped | SATISFIED | Truth 1 |
| RISK-09 IPS rewritten, reasoning dated | SATISFIED | Truth 2 |
| RISK-10 68.25% annotated | SATISFIED | Truth 3 |
| RISK-11 tests archived | SATISFIED | Truth 5 |
| RISK-12 live checks unchanged | SATISFIED | Truth 5 |

All six IDs are claimed by the Phase 17 plans and appear in REQUIREMENTS.md (lines 79-84). There are no orphans. The traceability table at REQUIREMENTS.md:172 still says "Pending" while the checkboxes are `[x]`. This is bookkeeping only.

## Behavioral Spot-Checks

`uv run python -m pytest engine` gave only 2 failures, both in test_phase9_coverage.py (missing 09-VALIDATION.md), which is a known pre-existing failure. The two calendar-range tests in test_brief_load.py did not fail in this run. The "1 snapshot failed" summary line comes from the phase9 failures, not Phase 17 snapshots.

## WR-01 Assessment (get_risk_report not scoped to live ids)

Not a must-have or success-criterion violation.
- SC4 and RISK-07..12 concern brief-rendering and risk-engine paths. The brief loader is scoped correctly.
- `get_risk_report` is an MCP read tool. 17-03-SUMMARY and 17-03-PLAN record, as a deliberate decision, that it "still shows historical rows verbatim". Its model uses `check_id: str`, so it does not raise on retired ids.
- It is a real consistency gap, though. The tool mixes retired rows into blocks/warns/passes counts for pre-Phase-17 dates, and `ruleset_ver` is taken from `rows[0]`. Recommended follow-up, not a phase blocker: filter on `CHECK_IDS` or add an explicit `include_retired` parameter.

## Anti-Patterns / Notes

| Item | Severity | Note |
|---|---|---|
| WR-01, mcp_servers/idx_data/tools/triggers_risk.py:139-190 | Warning | See above. Non-blocking. |
| Archived `grandfather.py.txt` and `grandfathered.py.txt` and `test_grandfathered.py.txt` are 0 bytes | Info | The archive does not preserve the source of the retired grandfather module and its test. The git history (pre-61eb472) still holds it. The README and archived checks.py cover the reasoning. |
| Cloud Run idx-data and idx-journal still run pre-Phase-17 code until redeployed | Info | Operator action recorded in STATE.md follow-ups. |

## Human Verification Required

None.

---

_Verified: 2026-10-02_
_Verifier: Claude (gsd-verifier)_
