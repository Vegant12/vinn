# Phase 19: Backlog Seeds — Manual Disclosure & Quarterly De-cumulation - Context

**Gathered:** 2026-10-04
**Status:** Ready for planning
**Source:** Operator decisions at plan time (no discuss-phase); roadmap success criteria are the locked scope.

<domain>
## Phase Boundary

Two v1.0 follow-ups: (DATA-19) a general manual-disclosure entry path for facts that are not XBRL data; (IND-08) discrete-quarter de-cumulation of fundamental ratios. Independent data-plane work. See ROADMAP.md Phase 19 and 19-RESEARCH.md.
</domain>

<decisions>
## Implementation Decisions

- **D-01 (name collision):** `ledger/manual_disclosures.jsonl` is already bound to the ACCESS-06 announcement schema. Use a NEW `ManualKpiEntry` schema, `ledger/manual_kpis.jsonl`, `manual_kpis` table, `engine/etl/manual_kpis.py` loader, and `get_manual_kpis` MCP tool, per 19-RESEARCH.md. CLI clones `scripts/manual_disclosure_entry.py`.
- **D-02 (annualization):** De-cumulated discrete-quarter flow ratios are annualized x4 and stored under new `net_interest_margin_q` and `credit_cost_q` keys; existing annual keys and thresholds are unchanged. Bump `RATIO_ENGINE_VER` to 1.1.0 and update registry and snapshots together. Only flow ratios get `_q` variants.
- **D-03 (KPI basis):** The manual KPI path accepts only discrete-quarter and point-in-time values. Cumulative (YTD) entries are rejected. No second de-cumulation path.
- **D-04 (CBDK data):** Tests use synthetic entries only; never commit a fabricated ledger row. Success criterion 2 is delivered by a final operator-gated checkpoint plan (like 18-08) where the operator enters the real CBDK pre-sales figure with a source URL.
- **D-05 (criterion 3 scope):** Sufficient to guarantee de-cumulated Q-labelled discrete rows exist for a future consecutive-quarters evaluator. Do NOT add a trigger-engine evaluator.
- **D-06 (de-cumulation design):** Pure `decumulate_payloads()` builds synthetic discrete payloads (Q1=tw1, Q2=tw2−tw1, Q3=tw3−tw2, Q4=FY−tw3) fed to existing `evaluate_ratio`. Use the current `value` of adjacent stored periods only; never `prior_value`. Missing adjacent periods become named gaps, never guesses.
- **D-07 (golden test):** Must not depend on gitignored `var/raw`. Commit a compact real-payload JSON fixture (BBCA and BBRI 2025, plus the 2024 gap case); assert the identity in exact `Decimal`. An optional test re-derives from `var/raw` when present. GOV-02 forbids committing zips.
- **D-08 (pinned tests):** Update with the new tool: test_phase8_coverage (15→16 tools), test_idx_data_no_general_query EXPECTED_TOOL_NAMES, test_agent_definitions (get_manual_kpis to A4 alone), A4 `tools:` line, check test_mcp_tier_configs. Check Cloud Run DB role SELECT grant on `manual_kpis`.

### Claude's Discretion
Task breakdown, wave structure, module internals, fixture contents, RUNBOOK/README wording.
</decisions>

<canonical_refs>
## Canonical References
- `.planning/phases/19-backlog-seeds-manual-disclosure-quarterly-de-cumulation/19-RESEARCH.md`
- `.planning/ROADMAP.md` (Phase 19), `.planning/REQUIREMENTS.md` (DATA-19, IND-08)
- `scripts/manual_disclosure_entry.py`, `engine/etl/` manual-ledger import, `tools/fundamental_ratios.py`
- `CLAUDE.md` (no dual-write, free tier, private repo)
</canonical_refs>

<deferred>
## Deferred Ideas
- Cumulative KPI entries (basis enum); consecutive-quarters trigger evaluator.
</deferred>
