---
phase: 19-backlog-seeds-manual-disclosure-quarterly-de-cumulation
verified: 2026-10-06T00:00:00Z
status: passed
score: 4/4 must-haves verified
human_verification:
  - test: "Confirm acceptance of press-sourced CBDK marketing_sales rows (2025Q1, 2026Q1, 2026Q2) as the first real consumer"
    expected: "Operator accepts the caveated rows, or replaces them via --correct with primary-document figures (investor update / IDX filing)"
    why_human: "Plan 19-07 deviated from D-04 at operator instruction. Values are press reports; 2026Q1 seen only in a search summary; 2026Q2 derived from a rounded H1 figure; 2025Q2 absent, so the 2-consecutive-negative-quarters invalidator cannot yet be assessed."
---

# Phase 19 Verification Report

**Goal:** Close two v1.0 follow-ups: a manual-disclosure entry path and discrete-quarter de-cumulation of fundamental ratios.
**Status:** human_needed. Re-verification: No.

## Observable Truths

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | Pydantic-validated manual-disclosure CLI, ETL loader and MCP read tool exist | VERIFIED | `engine/schema/manual_kpi.py`, `scripts/manual_kpi_entry.py`, `engine/etl/manual_kpis.py`, `mcp_servers/idx_data/tools/manual_kpis.py` (`get_manual_kpis`), `ledger/manual_kpis.jsonl`. Wired into tool pin and allowlist tests (`test_phase8_coverage`, `test_agent_definitions`, `test_idx_data_no_general_query`). |
| 2 | CBDK pre-sales invalidator readable via the new path | VERIFIED (caveated) | Ledger has 3 CBDK `marketing_sales` rows. The 19-07 summary reports that the loader submitted 3 rows and that `get_manual_kpis` returned them from `postgres:manual_kpis`. I did not query the live DB. Data provenance is press-only (see human item). |
| 3 | Ratios de-cumulated to discrete quarters (Q4 = FY - tw3) before N-consecutive-quarter invalidators | VERIFIED | `decumulate_payloads` in `engine/compute/ratios.py:269`; `QUARTER_ADJACENCY` maps Q4 to (FY, Q3); `discrete_quarter` spec in `engine/schema/fundamental_ratios.py`; `RATIO_ENGINE_VER = "1.1.0"` with `net_interest_margin_q` and `credit_cost_q` added. |
| 4 | Golden test proves Q1+(Q2-Q1)+(Q3-Q2)+(FY-Q3)==FY on real filings | VERIFIED | `engine/tests/test_ratios_decumulation.py`, with fixture `engine/tests/fixtures/decumulation_bbca_bbri.json` (real BBCA/BBRI payloads) and a snapshot. The snapshot passes. |

## Requirements

| Req | Status |
|---|---|
| DATA-19 | SATISFIED (see caveat on data provenance) |
| IND-08 | SATISFIED |

No orphaned requirements. REQUIREMENTS.md traceability row still reads "Pending" (line 174) although the checkboxes are ticked. This is cosmetic and should be updated.

## Spot-checks

`python3 -m pytest` on the manual_kpi entry, schema, ETL, decumulation, idx_data_manual_kpis, phase8_coverage, agent_definitions and no_general_query tests gave no failures. Skips: 7 (`s`), presumably DB-gated. Note: `.venv/bin/pytest` is broken because it points at a stale `idx-research` interpreter, so `uv run pytest` fails. Use system `python3 -m pytest`, or recreate the venv.

## Anti-patterns

None blocking. The 19-07 summary lists "Known Stubs: none".

## Human Verification Required

1. **CBDK data quality.** The rows are press-sourced, not IDX filings or investor-update PDFs. 2026Q1 (Rp157.64bn) was seen only in a search summary. 2026Q2 (Rp73.36bn) is derived from a rounded H1 figure (about +/-0.5bn). 2025Q2 is deliberately absent because sources conflict. Accept the rows or replace them via `--correct`.

## Gaps

None in code. The remaining items are the data-provenance decision above and housekeeping: the stale `.venv` and the REQUIREMENTS traceability "Pending" status.

## Operator sign-off

2026-10-06: operator accepted the press-sourced CBDK marketing_sales rows as-is (caveats in 19-07-SUMMARY.md). Human item closed.
