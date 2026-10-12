---
phase: 25-a2-integration-with-ta-evidence
verified: 2026-10-12T00:00:00Z
status: human_needed
score: 4/4 must-haves verified (DB-backed integration tests unrun)
overrides_applied: 0
human_verification:
  - test: "Start local Postgres on 127.0.0.1:5433 and run `uv run pytest engine/tests/test_technical_tools.py engine/tests/test_ta_evidence_check.py engine/tests/test_ta_evidence.py --run-integration`"
    expected: "All integration tests pass (live-recompute verifier, technical tool DB paths)"
    why_human: "Test DB was down; these tests never ran. The only live evidence is the one BBCA A2 run."
  - test: "Optional: A2 runs on 2-3 more tickers (manual-only row in 25-VALIDATION.md)"
    expected: "No false PIPE-22 rejects; verify_ta_findings_live returns []"
    why_human: "Cap calibration rests on one run (first write was rejected at 44 > 40 findings, then accepted at 39)."
---

# Phase 25: A2 Integration with TA Evidence - Verification Report

**Phase Goal:** A2 consumes the new TA evidence through bundled MCP tools and remains structurally evidence-tier only.
**Status:** human_needed. All four success criteria are met in code and unit tests. DB-backed integration tests are unrun.
**Re-verification:** No

## Observable Truths

| # | Truth (ROADMAP SC) | Status | Evidence |
|---|---|---|---|
| 1 | A2 reaches TA evidence via get_technical_setup/levels, call order preserved | VERIFIED | `mcp_servers/idx_data/tools/technical.py` exists. `.claude/agents/a2.md` tools line grants both tools. Call-order text keeps get_indicators, then get_technical_setup, then get_flags, then get_index. Agent-definition and technical-tool unit tests pass (run by me, green). |
| 2 | Citation check extends by numeric equality | VERIFIED | `engine/analysis/ta_evidence_check.py` and `engine/ta/catalog.py` exist. The exact-Decimal verifier is wired into dispatch via `post_analyst_check=_a2_ta_check(...)` at scripts/daily_engine.py:755, fail closed. Real BBCA run: `verify_ta_findings_live` returned `[]`. The live-DB integration path is unrun. |
| 3 | A2 cannot emit BUY/SELL/HOLD or valuation language | VERIFIED | The PIPE-21 drift guard is in `engine/schema/analysis_artifact.py`. Parity tests are in test_a2_ta_discipline and test_agent_definitions. `test_only_a2_holds_technical_tools` passes. |
| 4 | Length and hedge bounded, tested against synthetic violations | VERIFIED | Caps A2_NARRATIVE_MAX 2500, A2_FINDINGS_MAX 40, A2_TA_FINDINGS_MAX 24, A2_HEDGE_MAX 3 are enforced in the schema. Certainty-word and status-inflation rules are in place. The real run triggered the findings cap (44 > 40) as designed. |

Score: 4/4. I re-ran the phase test files (catalog, a2_ta_discipline, technical_tools, ta_evidence_check, agent_definitions, daily_pipeline_steps, dispatch). All passed with 2 skips (integration).

## Requirements Coverage

| Req | Plans | Status |
|---|---|---|
| PIPE-19 | 25-01, 03, 05, 06, 07 | SATISFIED |
| PIPE-20 | 25-01, 02, 04, 06, 07 | SATISFIED (live-DB path unrun) |
| PIPE-21 | 25-02, 03, 05, 07 | SATISFIED |
| PIPE-22 | 25-02, 05, 07 | SATISFIED |

All four IDs are claimed by plans and defined in REQUIREMENTS.md. No orphaned requirements. The REQUIREMENTS.md checkboxes are ticked, but the traceability table at line 180 still reads `PIPE-19..22 | Phase 25 | Pending`. That is a doc inconsistency, not a code gap.

## Snapshot failures ("2 snapshots failed")

- The failures are in `test_indicators.py` (1) and `test_ta_engine_ver.py` (1).
- They reproduce identically at commit b235855 (the phase 24-12 commit, before phase 25): "2 snapshots failed. 11 passed".
- Phase 25 touched only new files under engine/ta (catalog.py, finding_grammar.py). It touched no existing compute code or .ambr file.
- The affected modules contain many integration tests skipped without `--run-integration`, so the failed snapshots are most likely snapshot assertions in skipped or DB-dependent tests. I did not isolate the exact snapshot names (`--snapshot-details` printed nothing extra).
- Conclusion: pre-existing and not caused by phase 25. A real snapshot drift in the TA engine is not ruled out until the integration tests run. The sampled run did not show it either way. Recommend rerunning with the DB up.

## Anti-patterns and quality gates

- ruff has 17 errors and mypy 432 errors. Neither was diffed against baseline, per 25-VALIDATION.md. The "mypy +2 in test files" claim was not independently verified by me. The Warning is that the Phase 25 sign-off in 25-VALIDATION.md is incomplete: its Sign-Off checklist boxes are all unticked even though the frontmatter says `nyquist_compliant: true`.
- Data gaps seen in the live run (missing 2026-09-09 BBCA bar, get_index stamped 2026-09-17, empty get_triggers) are ETL issues, not phase defects. OHLCV is about 1 month stale.
- Operator decisions D-25-05/07/08/11 are recorded. D-25-08 means the narrative-number rule is not adopted: numbers in narrative prose are not equality-checked, only structured TA findings. This is an accepted limitation against SC2.

## Gaps

No blocking gaps. Residual risks:
1. Integration tests unrun (human item 1).
2. Cap calibration rests on a single real run.
3. The 25-VALIDATION.md checklist is unticked, and the REQUIREMENTS.md traceability table is still "Pending".
4. The ruff/mypy baseline was not compared.

_Verifier: Claude (gsd-verifier)_
