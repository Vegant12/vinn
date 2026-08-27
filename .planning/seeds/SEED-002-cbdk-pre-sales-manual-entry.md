---
id: SEED-002
status: dormant
planted: 2026-08-27
planted_during: Phase 999.1 (fundamental ratio computation) planning, v1.0 milestone
trigger_when: A CBDK trigger fires that turns on pre-sales momentum, or any second property-sector position is opened whose thesis names marketing sales -- i.e. when the gap costs a real decision rather than a hypothetical one
scope: Small
---

# SEED-002: CBDK pre-sales manual-entry path (D-03)

## Why This Matters

`positions/CBDK.md` carries a pre-sales-growth invalidator ("Marketing/pre-sales growth
negative for two consecutive quarters") that no ratio computation can ever make testable,
because marketing sales is not an XBRL fact. Phase 3's `03-CONTEXT.md` already flagged it, and
`engine/etl/financial_items.py`'s `KNOWN_GAPS["cbdk_marketing_sales"]` records the measurement:
zero matches across all 539 real tags in CBDK's own filing. It is disclosed in company
presentations and press releases, not the financial statements.

## Why It Was Deferred From 999.1

Quoting D-03 directly: this is structurally a different kind of problem. 999.1 is a
compute-plane phase (facts exist, arithmetic is missing); this is a data-ingestion problem (the
fact does not exist in any ingested source). Folding it in would have mixed an ETL/manual-entry
problem into a compute phase and delayed the three BBCA invalidators that WERE fixable.

## What It Would Take

The `scripts/manual_disclosure_entry.py` pattern from Phase 2 (ACCESS-06): a
Pydantic-validated prompt-validate-append-commit CLI writing a `ledger/manual_*.jsonl` file,
plus an ETL step loading it into a table the trigger engine and an MCP tool can read. Note that
the same mechanism would serve any other presentation-disclosed KPI, so it is worth building
once as a general path rather than a CBDK special case.

## What NOT To Do

Do not map it to a plausible-looking `idx-cor` tag; that is exactly the failure
`financial_items.py`'s docstring discipline exists to prevent, and a wrong mapping would
silently return nothing while looking fixed.

## When to Surface

**Trigger:** A CBDK trigger fires that turns on pre-sales momentum, or any second
property-sector position is opened whose thesis names marketing sales -- i.e. when the gap
costs a real decision rather than a hypothetical one.

## Scope Estimate

**Small** -- a Pydantic schema, a prompt-validate-append-commit CLI mirroring
`scripts/manual_disclosure_entry.py` almost line for line, and a small ETL loader plus one MCP
read tool. No new milestone, no new agent.

## Breadcrumbs

Related code and decisions found in the current codebase:

- `positions/CBDK.md:26` -- the invalidator text: "Marketing/pre-sales growth negative for two
  consecutive quarters"
- `engine/etl/financial_items.py` `KNOWN_GAPS["cbdk_marketing_sales"]` -- the measurement
  backing this gap (0 matches across 539 real tags in CBDK's FY2025 filing)
- `scripts/manual_disclosure_entry.py` -- the ACCESS-06 manual-entry CLI pattern this seed
  names as its template (prompt, `Pydantic` validation via `ManualDisclosureEntry`, append to a
  `ledger/*.jsonl` file, git commit)
- `.planning/phases/999.1-fundamental-ratio-computation-nim-casa-credit-cost-net-geari/999.1-CONTEXT.md`
  -- D-03's original deferral reasoning, carried forward verbatim above
- `.planning/phases/999.1-fundamental-ratio-computation-nim-casa-credit-cost-net-geari/` --
  the phase this gap was raised during but deliberately not fixed in

## Notes

Surfaced during Phase 999.1 planning as D-03, alongside 999.1's own backlog origin (a Phase 9
sign-off follow-up). Unlike SEED-001, this is a Small-scope, single-position gap rather than a
milestone-sized feature -- it is seeded rather than worked immediately because the cost of the
gap is currently zero (CBDK's other invalidator, net gearing, is now testable via 999.1, and no
trigger has yet turned on pre-sales specifically).
