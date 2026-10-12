---
phase: 25-a2-integration-with-ta-evidence
verified: 2026-10-12T00:00:00Z
status: passed
score: 4/4 must-haves verified
overrides_applied: 0
re_verification:
  previous_status: human_needed
  previous_score: 4/4
  gaps_closed:
    - "DB-backed integration tests unrun (now run against Postgres :5433, green)"
    - "Snapshot 'failed' tally ambiguity (explained by design, same pattern in test_indicators and test_ta_engine_ver)"
    - "Review WR-01 / WR-02 / WR-03 (closed by 25-10 / 25-08 / 25-09, confirmed in code)"
    - "REQUIREMENTS.md traceability row now Complete"
  gaps_remaining: []
  regressions: []
---

# Phase 25: A2 Integration with TA Evidence - Verification Report

**Phase Goal:** A2 consumes the new TA evidence through bundled MCP tools and remains structurally evidence-tier only, validating the TA engine against real daily use.
**Status:** passed
**Re-verification:** Yes, after gap closure (25-08..25-11)

## Observable Truths

| # | Truth (ROADMAP SC) | Status | Evidence |
|---|---|---|---|
| 1 | A2 reaches TA evidence via get_technical_setup/levels, order and evidence-only contract preserved | VERIFIED | Tools in `mcp_servers/idx_data/tools/technical.py`; a2.md grant and call order covered by test_agent_definitions (passing). CATALOG-ERROR is now a named ToolError (technical.py:42), data gaps unchanged. |
| 2 | Citation check extends by numeric equality | VERIFIED | `engine/analysis/ta_evidence_check.py` exact-Decimal verifier wired as dispatch post_analyst_check; zero tolerance in `citation_resolver.py:186` using normalised `is_ta_label(_collapse(label))`. Live-DB integration path now run and green. Real BBCA A2 run (0b770f4) gave `verify_ta_findings_live == []`. |
| 3 | A2 cannot emit BUY/SELL/HOLD or valuation language | VERIFIED | PIPE-21 drift guard in `analysis_artifact.py`; test_a2_ta_discipline and test_agent_definitions pass. |
| 4 | Length and hedge bounded, tested against synthetic violations | VERIFIED | A2_* caps enforced in schema; discipline tests pass; the real run tripped the findings cap as designed. |

Score: 4/4.

## Previous human-verification items

| Item | Status | Evidence |
|---|---|---|
| Run integration tests with Postgres on :5433 | RESOLVED | idx-postgres container up (healthy). I re-ran with `--run-integration`: test_ta_evidence_check, test_ta_evidence, test_technical_tools, test_ta_catalog, test_a2_ta_discipline, test_dispatch, test_agent_definitions, test_ta_engine_ver gave 245 passed. test_daily_pipeline_steps, test_daily_engine, test_indicators gave 119 passed. 0 failures. Caller's 135+62 full-suite run is consistent. |
| Optional: A2 runs on 2-3 more tickers | ACCEPTED / not blocking | Manual-only row; operator signed off D-25-05/07/08/11. Cap calibration rests on one real BBCA run. Informational. |
| Snapshot "failed" tally (prior doc item) | RESOLVED (by design) | `test_indicators.py::test_formula_change_without_version_bump_is_caught` has the same documented pattern as test_ta_engine_ver: `tampered != snapshot` makes syrupy tally "1 snapshot failed" while the test passes. Observed: 1 failed tally per file, all tests pass, exit 0. Not a regression. |

## Review warnings closure (confirmed in code)

| Finding | Status | Evidence |
|---|---|---|
| WR-02 TA-label bypass | CLOSED | `finding_grammar.is_ta_label` does whitespace-collapse + casefold; used at schema (262, 312), verifier (34), resolver (186). Grammar regexes anchored with `\Z`. |
| WR-03 masked ValueErrors | CLOSED | `ta_evidence_check.py` emits "PIPE-20 CATALOG-ERROR" separately from stale/no-bars (lines 59, 94); tools raise named ToolError. |
| WR-01 R3 reads unverified A2 | CLOSED | `dispatch.py:181` pins R3 to `agent_ids=[verified]`; `post_synthesis_check` (dispatch.py:400) fails closed, exceptions included; `daily_engine._r3_citation_audit` reads R3 at HEAD and flags citations to excluded analysts; wired at daily_engine.py:782 with tests (test_daily_engine.py 957, 1276, 1283). dispatch.py still writes no file and runs no git (docstring, only `claude -p` subprocess). |

## Requirements Coverage

| Req | Status |
|---|---|
| PIPE-19 | SATISFIED |
| PIPE-20 | SATISFIED (R3 backstop added; live-DB path green) |
| PIPE-21 | SATISFIED |
| PIPE-22 | SATISFIED |

No orphaned requirements. REQUIREMENTS.md line 180 now reads `Complete`.

## Accepted limits (not gaps)

- T-25-51: uncited prose reuse of an excluded A2 artifact by R3 is undetectable. Documented and accepted.
- D-25-08: narrative-number equality is not adopted. Only structured TA findings are equality-checked.
- ruff/mypy baseline not diffed (per 25-VALIDATION.md). ETL staleness seen in the live run is not a phase defect.
- Cap calibration is based on one real run.

## Anti-patterns

None blocking found in the reviewed paths.

## Human Verification Required

None.

_Verified: 2026-10-12_
_Verifier: Claude (gsd-verifier)_
