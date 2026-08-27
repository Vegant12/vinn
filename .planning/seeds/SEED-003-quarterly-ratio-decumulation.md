---
id: SEED-003
status: dormant
planted: 2026-08-27
planted_during: Phase 999.1 (fundamental ratio computation) Task 3 live verification checkpoint, v1.0 milestone
trigger_when: A trigger or thesis check needs to test a quarterly invalidator worded as "for two consecutive quarters" (e.g. positions/BBCA.md's "NIM below 5.0% for two consecutive quarters") against real data -- i.e. when the gap costs a real decision rather than a hypothetical one
scope: Small
---

# SEED-003: De-cumulate quarterly fundamental ratios before testing "N consecutive quarters" invalidators

## Why This Matters

IDX filings report `tw1`/`tw2`/`tw3` (and audit/FY) statement-of-income figures as **year-to-date
cumulative** duration contexts, not discrete quarters -- `2025Q1` holds Q1 alone, but `2025Q2`
holds Q1+Q2 combined, `2025Q3` holds Q1+Q2+Q3, and the FY period holds the full year. This is a
property of the underlying XBRL `contextRef` values (`CurrentYearDuration` scoped to each
filing's own period-end), not a choice made anywhere in this project's code.

`engine/compute/ratios.py` (999.1-05) computes `net_interest_margin`, `casa_ratio`, and
`credit_cost` directly from these `financials.payload` duration figures without de-cumulating
them. The result: `fundamental_ratios` rows for `Q1`/`Q2`/`Q3` periods hold cumulative-YTD
margins, not discrete-quarter margins. Observed during 999.1-07's Task 3 live verification
(2026-08-27): BBCA's `2026Q1` NIM = 1.41%, `2026Q2` NIM = 2.81% -- each roughly `n/4` of a
full-year ~6% figure, consistent with cumulative YTD, not a discrete quarterly margin.

`positions/BBCA.md`'s invalidator reads "NIM below 5.0% for two consecutive quarters." Read
literally against the stored `Q1`/`Q2`/`Q3` rows, this comparison is wrong: a cumulative YTD
NIM starts near zero every January and grows through the year by construction, so it will
almost always read "below 5.0%" in Q1 regardless of the bank's actual trajectory -- the
invalidator would trip on a false signal, or never trip at all depending on how a caller reads
it, rather than reflecting genuine quarter-over-quarter deterioration.

## Why It Was Deferred From 999.1

999.1's scope (per 999.1-04's locked policy and 999.1-05's compute engine) was declaring the
four ratios as registry-driven data and computing them correctly against the FY/cumulative
figures IDX actually files -- it did not commit to solving discrete-quarter isolation, and nothing
in 999.1-01 through 999.1-06 promised it. The gap costs nothing today: every pinned test value
in 999.1-05/07 uses FY periods, where cumulative-vs-discrete is a non-issue, and no trigger has
yet fired on a quarterly threshold specifically. Folding a de-cumulation subtraction step
(`Q_n - Q_{n-1}`, with the added complexity of Q4 = FY - `tw3`, and handling a fiscal year
boundary correctly) into 999.1 would have mixed a distinct computation concern into a phase
that was already carrying four ratios' worth of convention decisions (999.1-04's checkpoint).

## What It Would Take

- A discrete-quarter view or column derived from the existing cumulative rows: for `ratio_key`
  values whose underlying components are duration (flow) figures (`net_interest_margin`,
  `credit_cost` -- NOT `casa_ratio` or `net_gearing`, which are balance-sheet/instant figures
  and are already discrete as-of a period-end), subtract the prior cumulative period's raw
  numerator/denominator components before dividing, not the ratio values themselves (ratios do
  not subtract linearly).
- Q4 isolation requires `FY - tw3` rather than a stored `tw4` (IDX does not file a `tw4`
  report), so the loader needs explicit period-adjacency logic, not a naive `period - 1`.
- Decide whether this lives as a second `ratio_key` variant (e.g. `net_interest_margin_q`)
  alongside the existing cumulative one, or as a query-time transform in the MCP tool --
  the registry/compute-plane boundary in `policy/fundamental-ratios.yml` (999.1-04) should
  decide this, since it is exactly the kind of convention call that phase's checkpoint handled.
- Update `RUNBOOK.md`'s known-limits register (999.1-07 Task 1) once resolved, and add a golden
  snapshot test proving `Q1 + (Q2-Q1) + (Q3-Q2) + (FY-Q3) == FY` for at least one real fixture.

## Scope Estimate

**Small** -- a de-cumulation helper in `engine/compute/ratios.py`, a registry/policy decision on
how the discrete-quarter values are keyed and surfaced, and 3-4 new golden-snapshot tests. No
new ETL source, no new MCP tool (extends the existing `get_fundamental_ratios` shape).

## Breadcrumbs

Related code and decisions found in the current codebase:

- `engine/compute/ratios.py` (999.1-05) -- computes ratios directly from `financials.payload`
  duration contexts with no de-cumulation step
- `policy/fundamental-ratios.yml` / `engine/compute/ratio_registry.py` (999.1-04) -- the
  registry/policy layer where a discrete-quarter convention decision belongs
- `positions/BBCA.md` -- "NIM below 5.0% for two consecutive quarters" invalidator, the
  concrete case that surfaced this gap
- `RUNBOOK.md` (999.1-07 Task 1) -- known-limits register; this gap should be added there as
  an explicit entry once triaged
- `.planning/phases/999.1-fundamental-ratio-computation-nim-casa-credit-cost-net-geari/999.1-07-PLAN.md`
  Task 3 -- the live verification checkpoint that surfaced this during operator sign-off
- `.planning/phases/999.1-fundamental-ratio-computation-nim-casa-credit-cost-net-geari/999.1-07-SUMMARY.md`
  -- records the operator's approval with this seed as a named follow-up condition

## Notes

Surfaced during operator sign-off on 999.1-07's Task 3 live-database checkpoint (2026-08-27).
The operator approved closing Phase 999.1 with this logged as a deferred follow-up rather than
a blocker -- the FY-period figures the phase's own acceptance criteria pinned are unaffected;
only a literal reading of quarter-scoped invalidators against the raw `Q1`/`Q2`/`Q3` rows is.
