# Phase 19: Backlog Seeds — Manual Disclosure & Quarterly De-cumulation - Research

**Researched:** 2026-10-04
**Domain:** Internal data-plane/compute-plane extension (Python 3.13, Pydantic v2, psycopg3, FastMCP 3.x, git-backed JSONL ledger). No new external libraries.
**Confidence:** HIGH (all findings verified against the codebase and real cached filings in `var/raw/`), except the annualization decision (see A1) and CBDK real-data sourcing (see A3).

<user_constraints>
## User Constraints (from CONTEXT.md)

No CONTEXT.md exists (operator chose to plan without discuss-phase). Roadmap success criteria are the locked scope.

### Locked Decisions (roadmap success criteria, verbatim)
1. A Pydantic-validated manual-disclosure entry CLI (prompt / validate / append / commit) exists, mirroring `scripts/manual_disclosure_entry.py`, with an ETL loader and an MCP read tool
2. CBDK's pre-sales invalidator is readable through the new manual-disclosure path as its first real consumer
3. Quarterly fundamental ratios are de-cumulated to discrete quarters (Q4 derived as FY − tw3) before any "N consecutive quarters" invalidator is evaluated
4. A golden test proves `Q1 + (Q2−Q1) + (Q3−Q2) + (FY−Q3) == FY` against real historical filings

### Claude's Discretion
Everything not stated above (file/table/tool naming, keying of discrete values, annualization, fixture strategy).

### Deferred Ideas (OUT OF SCOPE)
None recorded. SEED-001 (weekly screener) is Phase 27, not this phase.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DATA-19 | General manual-disclosure entry path: Pydantic prompt/validate/append/commit CLI mirroring `scripts/manual_disclosure_entry.py`, ETL loader, MCP read tool; CBDK pre-sales as first consumer (SEED-002) | Sections "Manual disclosure path", Pattern 1-3, Pitfalls 1-4 |
| IND-08 | Quarterly ratios de-cumulated to discrete quarters before "N consecutive quarters" invalidators; Q4 = FY − tw3; golden test of the sum identity (SEED-003) | Sections "De-cumulation", Pattern 4-5, Pitfalls 5-9, real measured data |
</phase_requirements>

## Summary

Phase 19 is two independent, small, internal extensions with no new dependencies. Everything needed already exists as a template: `scripts/manual_disclosure_entry.py` (CLI), `engine/etl/corporate_actions.py::import_manual_ledger` (git ledger → Postgres loader, idempotent), `mcp_servers/idx_data/tools/fundamental_ratios.py` (read tool shape), `engine/compute/ratios.py` (pure evaluator + DB shell + CLI), and `engine/tests/test_ratios.py` (golden snapshots from real fixtures). Plans should therefore be two parallelizable tracks (DATA-19, IND-08) joined only by a shared A4 allowlist/tool-pin update and RUNBOOK/doc edits.

Two findings change the naive plan. (1) `ledger/manual_disclosures.jsonl` already exists (empty, 0 bytes) and is bound to the ACCESS-06 *announcement* schema (`ManualDisclosureEntry`: title/announcement_type, `extra="forbid"`), which cannot hold a numeric KPI like CBDK marketing sales; the "general manual-disclosure path" for non-XBRL *facts* needs a new schema, ledger file and table, and must not be shoehorned into the announcement record. (2) The SEED-003 description misses that discrete-quarter NIM and credit cost are **un-annualized** (about one quarter of the annual figure), whereas BBCA's invalidator threshold (5.0%) is on the annual scale (FY2025 NIM is 6.05%). Without an annualization convention, a correct discrete-quarter NIM of ~1.5% would trip the "below 5.0%" invalidator every quarter. That is the same class of false signal SEED-003 set out to fix, and needs an operator decision (A1).

Measured on the real cached BBCA 2025 filings (see Code Examples): `interest_income` is 24.37T / 49.31T / 73.99T / 98.91T across tw1/tw2/tw3/audit, confirming YTD-cumulative flow contexts. Instant (balance-sheet) items are already point-in-time. The `prior_value` field is NOT a safe de-cumulation input: for `loan_impairment_charge` it is `PriorEndYearDuration` (the full prior FY, 2.69T) in every period filing, while for `interest_income` it is `PriorYearDuration` (same-period prior year). De-cumulation must use the *current* `value` of adjacent stored periods, never `prior_value`.

**Primary recommendation:** Build `ledger/manual_kpis.jsonl` + `ManualKpiEntry` + `manual_kpis` table + `get_manual_kpis` tool as a near line-for-line clone of the existing patterns, and implement de-cumulation as a pure function over per-period payloads that produces synthetic discrete payloads fed to the *existing* `evaluate_ratio`, stored as new `*_q` ratio keys (annualized, per operator-confirmed convention), with a `RATIO_ENGINE_VER` minor bump.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Operator entry of disclosed KPI | CLI script (operator Mac) | Git (state plane) | Ledger JSONL in git is the single authoritative home (no dual-write) |
| Load KPI ledger into Postgres | ETL (compute plane, Mac) | Postgres | `manual_kpis` is a derived cache of git, exactly like `corporate_actions` manual rows |
| Serve KPIs to agents | idx-data MCP (read-only, Cloud Run) | Postgres | Cloud Run reads Postgres, never git ledger files directly; idx-data stays read-only |
| De-cumulation arithmetic | Compute plane (`engine/compute/ratios.py`) | — | CLAUDE.md: LLMs never compute numbers code could compute |
| Discrete-quarter ratio storage | Postgres `fundamental_ratios` (new keys) | — | Same table, same PK, no schema DDL change required |
| Discrete-quarter ratio serving | idx-data `get_fundamental_ratios` (unchanged shape) | — | New keys appear as additional rows; no new tool |
| Invalidator evaluation ("N consecutive") | Out of scope as code; A4 cites tool values | — | No trigger rule evaluates these invalidators today (grep of `engine/triggers` finds no quarter logic) |

## Standard Stack

No new libraries. Reuse existing, already-pinned stack [VERIFIED: CLAUDE.md, codebase].

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Pydantic | 2.13.4 | `ManualKpiEntry` schema + `TypeAdapter` | Project-wide validation vocabulary; mirrors `engine/schema/disclosure.py` |
| psycopg | 3.3.4 | `manual_kpis` upsert via existing `db.upsert_many` | Existing ETL helper, `ON CONFLICT DO UPDATE` |
| FastMCP | 3.4.5 | `get_manual_kpis` tool registered via `register(mcp)` | Same module pattern as `tools/fundamental_ratios.py` |
| Python `decimal` | stdlib | All de-cumulation arithmetic | `ratios.py` is Decimal end-to-end by design |
| pytest + syrupy | existing | Golden snapshot tests (`test_ratios.ambr`) | Existing snapshot discipline; run with `uv run python -m pytest` (uv run shims are broken per operator) |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| New `ManualKpiEntry` schema | Extend `ManualDisclosureEntry` with optional value fields | Breaks `extra="forbid"` + frozen v1 contract of the ACCESS-06 record; mixes announcements with numeric facts. Rejected. |
| Stored `*_q` rows | Query-time transform inside `get_fundamental_ratios` | Query-time puts arithmetic in the read plane and needs payloads (not ratios) at query time. SEED-003 explicitly says ratios do not subtract linearly. Stored rows, computed from components, are the only consistent option. |

**Installation:** none. **Version verification:** not applicable (no new packages); existing pins in CLAUDE.md retained. Baseline check run 2026-10-04: `uv run python -m pytest engine/tests/test_ratios.py engine/tests/test_manual_disclosure_entry.py engine/tests/test_idx_data_no_general_query.py` — green, 3 snapshots pass. [VERIFIED: local run]

## Architecture Patterns

### System Architecture Diagram

```
DATA-19 (manual KPI path)
 operator --> scripts/manual_kpi_entry.py
                |  prompt -> ManualKpiAdapter.validate_python -> is_duplicate guard
                v
        ledger/manual_kpis.jsonl  --git commit-->  (authoritative, append-only)
                |
                | python -m engine.etl.manual_kpis   (idempotent; latest entered_at wins)
                v
        Postgres manual_kpis  <--- fixed-SQL read ---  idx-data get_manual_kpis (Envelope)
                                                              |
                                                              v
                                                    A4 cites CBDK marketing_sales rows

IND-08 (de-cumulation)
 IDX tw1/tw2/tw3/audit filings --(existing XBRL ETL)--> financials.payload per period
                |  (value = YTD for IS/CF items; instant for BS items)
                v
 load_payloads -> decumulate_payloads(): per year, order Q1,Q2,Q3,FY
        Q1 = tw1 ; Q2 = tw2 - tw1 ; Q3 = tw3 - tw2 ; Q4 = FY - tw3  (flow items only)
        instants: Q_n uses that period's own value; prior-instant = previous period's value
        any missing adjacent period -> gap named, never a guess
                |
                v
 existing evaluate_ratio() on synthetic discrete payloads -> x annualization factor
                |
                v
 fundamental_ratios rows  key = net_interest_margin_q / credit_cost_q  period = YYYYQ1..Q4
                |
                v
 get_fundamental_ratios (unchanged tool) -> A4 evaluates "two consecutive quarters" by citation
```

### Recommended Project Structure
```
engine/schema/manual_kpi.py        # ManualKpiEntry + ManualKpiAdapter (clone of disclosure.py)
engine/etl/manual_kpis.py          # import_manual_ledger-style loader + CLI (--import / main)
scripts/manual_kpi_entry.py        # clone of manual_disclosure_entry.py
ledger/manual_kpis.jsonl           # new; ledger/README.md gets a section
infra/schema.sql                   # append CREATE TABLE manual_kpis (IF NOT EXISTS, additive)
mcp_servers/idx_data/tools/manual_kpis.py   # register(mcp); add to server._register_all
mcp_servers/envelope.py            # SRC_MANUAL_KPIS = "postgres:manual_kpis"
engine/compute/ratios.py           # + decumulate_payloads(), + discrete-quarter evaluation path
engine/compute/version.py          # RATIO_ENGINE_VER 1.0.0 -> 1.1.0
policy/fundamental-ratios.yml      # discrete-quarter declaration (see Pattern 4)
engine/tests/fixtures/             # compact JSON payload extracts (no zips: GOV-02)
```

### Pattern 1: Manual-entry CLI (clone)
**What:** Copy `scripts/manual_disclosure_entry.py`: `prompt_entry(read, now=...)` takes an injectable `read` callable; `is_duplicate` operator-typo guard; `append_entry` with `newline="\n"`; `commit_entry` git add + commit and returns short SHA; `main(argv)` with `--help`. Tests load the script via `importlib.util.spec_from_file_location` because `scripts/` is not a package (see `engine/tests/test_manual_disclosure_entry.py`). [VERIFIED: codebase]
**Commit subject convention:** `chore(DATA-19): manual KPI entry {ticker} {kpi_key} {period}`.

### Pattern 2: Loader (clone of `import_manual_ledger`)
Read ledger line by line, `Adapter.validate_json(line)`, raise `ValueError(f"{path}:{line_no}: ...")` on a bad line, then `db.upsert_many(conn, table="manual_kpis", columns=..., conflict_key=(...), rows=...)`. Idempotent. `FileNotFoundError` if absent is the corporate-actions behaviour; for a brand-new ledger prefer treating an absent/empty file as 0 rows so a fresh checkout does not error. [VERIFIED: engine/etl/corporate_actions.py:599-640]

### Pattern 3: MCP read tool (clone)
Module `register(mcp)`, fixed literal SQL with bound `%(name)s` params, `Envelope[...]` with `as_of=None, data=None` on a miss, `MAX_SERIES_ROWS` clamp with `truncated`, `extra="forbid"` response models, `Ticker` type. Must satisfy `test_idx_data_no_general_query.py`: no forbidden param names (`query`, `filter`, `table`, ...), no f-string SQL, no write verbs. Name the tool `get_manual_kpis` with params `ticker`, optional `kpi_key` (a constrained string, not "filter"), `periods` int. [VERIFIED: codebase]

### Pattern 4: Discrete-quarter ratios as new keys, declared in policy
Recommended: extend `RatioDefinition` with an optional block (e.g. `discrete_quarter: {key: net_interest_margin_q, annualize: 4}`) or declare separate registry entries with `period_basis: discrete_quarter` and `annualization_factor`. Constraints: registry `extra="forbid"` and key-uniqueness validators exist; `test_registry_shape_snapshot` snapshots the registry alongside the version, so registry edit + `RATIO_ENGINE_VER` bump + `--snapshot-update` must land together (documented in `engine/compute/version.py`). Applies only to ratios whose numerator slots resolve to IS/CF (duration) items: `net_interest_margin`, `credit_cost`. NOT `casa_ratio` / `net_gearing` (all-instant; already discrete as-of period end). Derive "is flow" from `FinancialItem.statement in {"IS","CF"}` in `engine/etl/financial_items.py` rather than a hand-maintained list. [VERIFIED: financials.py `_INSTANT_STATEMENTS`]

### Pattern 5: Pure de-cumulation producing synthetic payloads
Implement `decumulate_payloads(payloads_by_period) -> dict[period, payload]` with no I/O. For each flow item key present in both periods: `Q2.value = tw2.value − tw1.value` (Decimal), `Q3 = tw3 − tw2`, `Q4 = FY − tw3`, `Q1 = tw1`. For instant item keys: `value` = that period's own value (Q4 uses the FY row value), and `prior_value` is overwritten with the previous *period's* value (Q1's prior = prior FY year-end `prior_value`/previous year FY row). Then call the existing `evaluate_ratio` unchanged; multiply by annualization factor and quantize once. This reuses gap/nil/any_of semantics for free and keeps one arithmetic path. Missing adjacent period (e.g. no tw1 stored) must produce a named gap such as `missing_period:2025Q1`, not a value and not an empty-`missing_inputs` NULL (the DDL's `ratio_value_gap_exclusive` CHECK would reject it).

### Anti-Patterns to Avoid
- **Subtracting ratio values** across periods (explicitly warned in SEED-003). De-cumulate components.
- **Using `prior_value` for flow de-cumulation** — inconsistent context kinds (see Pitfall 5).
- **Mapping marketing sales to an `idx-cor` tag** (SEED-002 "What NOT To Do"; `KNOWN_GAPS["cbdk_marketing_sales"]` records 0/539 matches).
- **A second writer into `financials`/`fundamental_ratios` rows that existing writers own** — new `*_q` keys keep the (ticker, period, ratio_key) PK disjoint so no dual-write on a row.
- **`print()` in `mcp_servers/`** — stdout is the JSON-RPC stream.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Ratio arithmetic on de-cumulated data | A new evaluator | Existing `evaluate_ratio` fed synthetic payloads | Gap/nil/any_of/average semantics are already tested and snapshotted |
| Upsert | Raw INSERT loops | `engine.etl.db.upsert_many` | Existing, idempotent |
| Git commit of ledger | New git helper | Copy `commit_entry` pattern | Established, tested |
| Row identity for ledger idempotency | Ad-hoc keys | Deterministic key `(ticker, kpi_key, period)` + latest `entered_at` wins (or sha256 id like `CorporateAction.action_id()`) | Rerun updates in place |
| YAML load | New loader | `ruamel.yaml` safe mode via `ratio_registry.load_fundamental_ratios` | Single convention |

**Key insight:** every piece of this phase has an in-repo precedent; the risk is in the semantic decisions (annualization, adjacency, basis), not in plumbing.

## Runtime State Inventory

Not a rename/migration phase, but two runtime-state items matter:

| Category | Items Found | Action Required |
|----------|-------------|------------------|
| Stored data | `fundamental_ratios` rows for existing keys unchanged; new `*_q` rows are additive. Existing quarterly rows (`2025Q1..Q3`) hold cumulative-YTD values under the *old* keys. | Decide and document: keep old-key rows (they are labelled cumulative) and note in RUNBOOK that they are cumulative-YTD; do not delete. Backfill `*_q` via `python -m engine.compute.ratios` after the version bump. |
| Live service config | Neon/local Postgres needs `infra/schema.sql` re-applied for `manual_kpis` (apply_schema is idempotent, `CREATE TABLE IF NOT EXISTS`). Cloud Run idx-data DB role must be granted SELECT on the new table (see `scripts/provision_cloud_run_db_role.py`). | Plan an explicit grant step; otherwise `get_manual_kpis` fails only on Cloud Run, not locally. [ASSUMED: role grants are per-table; verify in provisioning script] |
| OS-registered state | None — verified: neither ratio compute nor manual-ledger import is wired into `daily_engine.py`/`run_daily.sh` (grep found no call sites); both are manual CLIs. | None, unless the plan chooses to add a pipeline step (not required). |
| Secrets/env vars | None. | None. |
| Build artifacts | None. | None. |

## Common Pitfalls

### Pitfall 1: Colliding with the ACCESS-06 ledger
**What goes wrong:** Writing KPI rows into `ledger/manual_disclosures.jsonl` — the existing `ManualDisclosureEntry` is `extra="forbid"`, frozen, announcement-shaped.
**How to avoid:** New schema + new file (`ledger/manual_kpis.jsonl`). Leave the empty ACCESS-06 file and its CLI untouched. Naming is discretion; the roadmap says "manual-disclosure", so name the CLI/docs "manual disclosed KPI" and cross-reference ACCESS-06 in the module docstring.

### Pitfall 2: YTD/discrete ambiguity in the manual KPI itself
**What goes wrong:** Developers report marketing sales commonly as YTD figures versus targets; entering a YTD number as a quarter value recreates SEED-003 inside the new path.
**How to avoid:** Make `basis` a required enum field (`discrete_quarter` | `cumulative_ytd` | `point_in_time`) on `ManualKpiEntry`, and have the loader/tool expose it. If cumulative entries are accepted, de-cumulate through the same pure helper (reuse, do not duplicate). Planner may instead restrict v1 to `discrete_quarter` and reject others. [ASSUMED: CBDK reports pre-sales cumulatively — unverified; see A3]

### Pitfall 3: Fabricating CBDK values
**What goes wrong:** Success criterion 2 needs real CBDK pre-sales data. The project forbids invented facts; the operator must supply figures and the source document/URL.
**How to avoid:** Make the "first real consumer" task an operator-gated checkpoint (like 18-08). Automated tests use clearly synthetic fixtures in `tmp_path`, never a committed fake CBDK row in `ledger/manual_kpis.jsonl`. Acceptance for criterion 2 = the CBDK invalidator's data is returned by `get_manual_kpis` after the operator enters real rows; schema/tool/loader readiness is automatable.

### Pitfall 4: Tool-surface pins and A-tier allowlists
**What goes wrong:** Adding a tool breaks pinned tests: `test_phase8_coverage.py` (`IDX_DATA_TOOLS`, `len == 15` → 16, test name says "fifteen"), `test_idx_data_no_general_query.py` (`EXPECTED_TOOL_NAMES`), plus `test_mcp_tier_configs.py` and possibly `test_idx_data_tools.py`. `test_agent_definitions.py` pins `get_fundamental_ratios` to A4 alone; mirror that for `get_manual_kpis` (A4 only, in `.claude/agents/a4.md` `tools:` line and prose), and keep R-tier/A-tier rule: analysts cite, never rate.
**How to avoid:** Wave 0 updates all pins in the same plan that registers the tool.

### Pitfall 5: `prior_value` is not a reliable prior-period
**What goes wrong:** Measured on BBCA 2025: `loan_impairment_charge.prior_value` = 2,686,810,000,000 with `prior_context_ref=PriorEndYearDuration` in tw1, tw2, tw3 *and* audit (full prior FY), whereas `interest_income.prior_value` is `PriorYearDuration` (same period prior year; tw2: 46.08T vs FY-prior 94.80T). [VERIFIED: probe of var/raw/BBCA_2025_*.zip]
**How to avoid:** De-cumulate only with the current-year `value` of adjacent stored periods. Do not touch `prior_value` for flow items.

### Pitfall 6: Averaged denominators change meaning for quarters
**What goes wrong:** Existing `denominator_average` uses current instant and `prior_value` (= prior *year-end* instant: `PriorEndYearInstant`, e.g. 894.08T in tw1/tw2/tw3). A discrete Q2 NIM should average Q1-end and Q2-end earning assets, not Q2-end and prior year-end.
**How to avoid:** In synthetic payloads, set instant `prior_value` = previous period's instant `value` (Q1: prior year-end; Q4: tw3). Document the convention in the policy file comment.

### Pitfall 7: Annualization (not in SEED-003)
**What goes wrong:** Discrete-quarter NIM ≈ 1.5%, credit cost ≈ 0.5% vs. invalidator thresholds on annual scale (BBCA NIM < 5.0%; FY2025 computed 6.05%). Un-annualized quarters trip the invalidator permanently.
**How to avoid:** Apply a declared annualization factor in the registry (4 for a discrete quarter; recommended simple ×4) and state it in `description`. This changes what the number means → treat as the major/minor `RATIO_ENGINE_VER` bump. Needs operator sign-off (A1). Name the keys `*_q` and describe "annualized discrete-quarter" so nobody compares them against raw quarterly figures.

### Pitfall 8: Q4 and missing adjacent periods
**What goes wrong:** IDX files no tw4, so Q4 exists only as FY − tw3. Real gaps exist: BBCA/BBRI have no `2024 tw1`; CBDK has no `2025 tw1` and no 2024 quarterlies. A naive `period − 1` or silent partial subtraction yields wrong numbers.
**How to avoid:** Explicit adjacency map per fiscal year: Q1←tw1; Q2←tw2−tw1; Q3←tw3−tw2; Q4←FY−tw3. Any missing required cumulative period (or the flow item missing/nil-vs-absent mismatch in either) → value NULL with `missing_inputs` naming the period (e.g. `missing_period:2024Q1`). Q2 with tw1 missing is a gap, not tw2. Also accept Q4 only when both FY and tw3 exist.

### Pitfall 9: Restatement and nil asymmetry
**What goes wrong:** A restated later filing can make `Q_n` negative or inconsistent; a nil-filed flow in one period and a value in another subtracts to a wrong number. `_resolve_slot` treats a present-but-nil bare key as 0.
**How to avoid:** Reuse the absent-vs-nil semantics (absent → gap; nil → 0) when subtracting; do not clamp negatives (a negative discrete credit-cost charge from write-backs is real). Mention in RUNBOOK known limits (entry #7 already flags quarterly mappings as unverified; this phase resolves it for BBCA/BBRI 2025 and must record any unexpected `missing_inputs` found).

### Pitfall 10: Golden test must not depend on gitignored `var/raw`
**What goes wrong:** `var/raw/*.zip` is gitignored; CI has none; GOV-02 forbids committing zips/PDFs (`capture_phase3_fixtures.py` rules, 900 KB cap).
**How to avoid:** Add a small capture script (or one-off documented command) that extracts only needed item payloads (flow items + the instants used by NIM/credit cost for BBCA and BBRI, tw1/tw2/tw3/audit of 2025, plus the 2024 set with tw1 absent for the gap case) into a compact JSON fixture under `engine/tests/fixtures/` (a few KB), recording provenance (ticker, year, periode, source zip name). The golden test loads that JSON, asserts the identity per flow item exactly in `Decimal`, and also snapshots the discrete-quarter ratios. A second test (marked/skipped when `var/raw` absent) can re-derive from the real zips via `merged_payload_from_fixture` to prove the fixture matches production extraction.

## Code Examples

### Measured cumulative behaviour (real BBCA 2025 filings)
```
# Source: probe via engine.tests._xbrl_fixtures.merged_payload_from_fixture on var/raw/BBCA_2025_*.zip
interest_income  tw1 24,366,718,000,000  tw2 49,313,964,000,000  tw3 73,985,468,000,000  FY 98,912,652,000,000
interest_expense tw1  3,248,158,000,000  tw2  6,729,013,000,000  tw3 10,039,117,000,000  FY 13,364,495,000,000
loan_impairment  tw1  1,152,104,000,000  tw2  2,302,153,000,000  tw3  3,731,688,000,000  FY  4,738,261,000,000
loans_third_parties (instant) tw1 908.98T  tw2 928.86T  tw3 915.04T  FY 970.23T ; prior_value = 894.08T (prior year-end) in tw1-3
```
Discrete interest_income: Q1 24.367T, Q2 24.947T, Q3 24.672T, Q4 24.927T, sum = 98.913T = FY. (Note scale differs per filing — tw2 `scale: 0` vs others `scale: 6`; stored values are already normalised.)

### Golden identity test shape
```python
# engine/tests/test_ratios_decumulation.py (sketch)
def test_discrete_quarters_sum_to_fy_for_real_filings(real_payload_fixture):
    for ticker, year in (("BBCA", "2025"), ("BBRI", "2025")):
        p = real_payload_fixture[ticker][year]            # {"Q1":..,"Q2":..,"Q3":..,"FY":..} cumulative
        d = decumulate_payloads(p)                          # {"2025Q1"..."2025Q4"}
        for key in FLOW_KEYS:
            parts = [Decimal(d[f"{year}Q{n}"][key]["value"]) for n in (1, 2, 3, 4)]
            assert sum(parts) == Decimal(p["FY"][key]["value"])   # exact Decimal, no tolerance
            assert d[f"{year}Q1"][key]["value"] == p["Q1"][key]["value"]
```
Also assert `Q1 + (Q2−Q1) + (Q3−Q2) + (FY−Q3) == FY` literally as the roadmap states, a gap test (2024 with tw1 absent → Q1/Q2 NULL with named `missing_period`), and a syrupy snapshot of `*_q` rows.

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Quarterly rows hold cumulative-YTD ratio (999.1) | Discrete, annualized `*_q` keys from de-cumulated components | Phase 19 | "Two consecutive quarters" becomes testable |
| Non-XBRL facts have nowhere to live | `manual_kpis` ledger → table → tool | Phase 19 | CBDK pre-sales invalidator readable |

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Discrete-quarter NIM/credit cost should be annualized ×4 so they are comparable to the annual-scale invalidator thresholds (BBCA NIM < 5.0%). Alternative: leave un-annualized and rescale the threshold in `positions/BBCA.md`. | Pitfall 7, Pattern 4 | Wrong convention yields permanent false invalidator trips or never-trips. Needs operator confirmation before it becomes locked. |
| A2 | New KPI path should use a new schema/file/table (`ManualKpiEntry`, `ledger/manual_kpis.jsonl`, `manual_kpis`) rather than extending the ACCESS-06 record. | Pitfall 1 | Operator may prefer a single `manual_disclosures` surface; naming/shape is discretion. |
| A3 | CBDK reports marketing sales/pre-sales in periodic presentations, commonly cumulative; real values and source URLs must come from the operator. I did not source or verify any CBDK figure. | Pitfall 2/3 | If cumulative basis is mishandled, the invalidator misfires; if unsourced, criterion 2 cannot be proven live. |
| A4 | Cloud Run idx-data DB role needs an explicit per-table SELECT grant for `manual_kpis`. | Runtime State | Tool works locally but fails in Cloud Run if grant is missed. Verify in `scripts/provision_cloud_run_db_role.py`. |
| A5 | Simple ×4 annualization is adequate (quarters are 90-92 days). | Pitfall 7 | Sub-percent distortion on Q1 (90d) vs Q3 (92d); acceptable for a coarse threshold but should be stated. |

## Open Questions (RESOLVED — see 19-CONTEXT.md D-02..D-05)

1. **Annualization (A1)** — operator decision needed. Recommendation: ×4, declared in the policy file, keys suffixed `_q`, description states "annualized".
2. **KPI naming and basis scope (A2/Pitfall 2)** — recommend required `basis` enum; v1 can restrict to `discrete_quarter` and `point_in_time` and reject cumulative to avoid a second de-cumulation path, with CLI prompt text making the basis explicit.
3. **Which "N consecutive quarters" evaluator exists?** None in code today; A4 reads values and judges. Recommendation: do not add a trigger rule this phase; ensure the tool returns Q-labelled periods in order so A4 can cite two consecutive rows. Confirm that is sufficient for criterion 3 ("before any invalidator is evaluated").
4. **Should the daily pipeline invoke the loader / ratio compute?** Currently both are manual CLIs. Recommend keeping manual and documenting in RUNBOOK.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| uv / pytest | tests (`uv run python -m pytest`) | ✓ | existing | — |
| Local Postgres (`IDX_POSTGRES_TEST_DSN`) | integration loader/tool tests | unchecked (integration-marked, skipped without DSN) | — | Fake-connection unit tests as in `_xbrl_fixtures` |
| `var/raw/*.zip` real filings | capture of golden fixture | ✓ locally (gitignored; BBCA/BBRI 2025 complete) | — | none needed after fixture committed |
| Network | — | not needed | — | — |

**Missing with no fallback:** none.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + syrupy snapshots; ruff; mypy strict on `engine/` |
| Config file | `pyproject.toml` (`--strict-markers`, `integration` marker) |
| Quick run command | `uv run python -m pytest engine/tests/test_manual_kpi*.py engine/tests/test_ratios*.py engine/tests/test_idx_data_no_general_query.py engine/tests/test_phase8_coverage.py engine/tests/test_agent_definitions.py -q` |
| Full suite command | `uv run python -m pytest -q && uv run ruff check engine/ mcp_servers/ && uv run mypy` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| DATA-19 | Schema accepts valid / rejects bad ticker, future date, bad basis, non-http URL | unit | `pytest engine/tests/test_manual_kpi_schema.py` | ❌ Wave 0 |
| DATA-19 | CLI prompt/validate/append/commit in temp git repo, duplicate refused | unit | `pytest engine/tests/test_manual_kpi_entry.py` | ❌ Wave 0 |
| DATA-19 | Loader idempotent, bad line gives `path:line` error, latest wins, empty file OK | unit (fake conn) + integration | `pytest engine/tests/test_manual_kpis_etl.py` | ❌ Wave 0 |
| DATA-19 | `get_manual_kpis` envelope, miss → data None, no forbidden params, pinned tool count 16, A4-only | unit | `pytest engine/tests/test_idx_data_no_general_query.py engine/tests/test_phase8_coverage.py engine/tests/test_agent_definitions.py` | ✅ edit pins |
| DATA-19 | CBDK first consumer: operator-entered real rows retrievable | manual/operator checkpoint | live `get_manual_kpis CBDK` | manual-only (needs real data) |
| IND-08 | Per-item Q1..Q4 derivation, Q4 = FY − tw3, adjacency, gaps | unit | `pytest engine/tests/test_ratios_decumulation.py` | ❌ Wave 0 |
| IND-08 | Golden identity on real BBCA/BBRI 2025 + gap case 2024 | golden | same file + `.ambr` | ❌ Wave 0 |
| IND-08 | `*_q` rows pass `FundamentalRatioRow` and DDL CHECK semantics; version bump snapshot | unit | `pytest engine/tests/test_ratios.py engine/tests/test_fundamental_ratios_schema.py` | ✅ update snapshots |

### Sampling Rate
- **Per task commit:** quick run command above
- **Per wave merge:** full suite
- **Phase gate:** full suite green before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `engine/tests/test_manual_kpi_schema.py`, `test_manual_kpi_entry.py`, `test_manual_kpis_etl.py`
- [ ] `engine/tests/test_ratios_decumulation.py` + compact real-payload JSON fixture + syrupy snapshot
- [ ] Update pinned tool lists/counts (`test_phase8_coverage.py`, `test_idx_data_no_general_query.py`, `test_mcp_tier_configs.py` if applicable) and the A4-only allowlist test

## Security Domain

### Applicable ASVS Categories
| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2/V3 Authentication/Session | no (reuses existing idx-data OAuth gate) | existing `mcp_servers/idx_data/auth.py` |
| V4 Access Control | yes | idx-data stays read-only (no write verbs, test enforced); tool scoped to A4 |
| V5 Input Validation | yes | Pydantic `extra="forbid"` schema; `Ticker`/pattern-constrained `kpi_key`; URL must be http(s) |
| V6 Cryptography | no | — |

### Known Threat Patterns
| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SQL injection via tool params | Tampering | Fixed literal SQL with bound `%(name)s` (T-08-01); no f-string SQL |
| Malformed/injected ledger line | Tampering | Per-line Pydantic validation in loader; fail with `path:line` |
| Prompt injection via free-text KPI source/notes surfacing to A4 | Spoofing | Keep free-text fields short, length-capped; return as data fields (Phase 18 sanitized evidence in agent prompts, commit 4614f89) |
| Repo visibility / distribution | Info disclosure | Ledger stays in the private repo (CLAUDE.md constraint); no new egress |
| Unbounded result size | DoS | `MAX_SERIES_ROWS` clamp + `truncated` |

## Sources

### Primary (HIGH confidence — codebase, verified this session)
- `scripts/manual_disclosure_entry.py`, `engine/schema/disclosure.py`, `engine/tests/test_manual_disclosure_entry.py`
- `engine/etl/corporate_actions.py` (import_manual_ledger), `engine/etl/financials.py`, `engine/etl/financial_items.py`
- `engine/compute/ratios.py`, `ratio_registry.py`, `version.py`, `engine/schema/fundamental_ratios.py`, `policy/fundamental-ratios.yml`
- `mcp_servers/idx_data/tools/fundamental_ratios.py`, `server.py`, `mcp_servers/envelope.py`
- `infra/schema.sql` (`fundamental_ratios`, additive-migration convention)
- `engine/tests/test_phase8_coverage.py`, `test_idx_data_no_general_query.py`, `test_agent_definitions.py`, `test_ratios.py`, `_xbrl_fixtures.py`
- `.planning/seeds/SEED-002*.md`, `SEED-003*.md`; RUNBOOK.md "Known limits (Phase 999.1)"
- Live probe of `var/raw/BBCA_2025_{tw1,tw2,tw3,audit}.zip` via the production extraction path (numbers above)

### Secondary / Tertiary
- None. No web research was needed; no external library is introduced.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new dependencies, all pins from CLAUDE.md
- Architecture: HIGH — every component has a verified in-repo template
- Pitfalls: HIGH for 1,4-6,8,10 (measured/verified); MEDIUM for 2,3,7 (convention decisions awaiting operator)

**Research date:** 2026-10-04
**Valid until:** 2026-11-03 (stable internal code; revalidate only if `financials`/ratios code changes)

## Project Constraints (from CLAUDE.md)
- Four planes, no boundary crossing; LLMs never compute numbers code could compute (de-cumulation and annualization in code only).
- A-tier analysts may not emit ratings; new tool read-only, A4-scoped, cited not recomputed.
- No dual-write: ledger in git is authoritative; `manual_kpis` is a cache loaded from it; idx-data never writes.
- Repository must remain private; output never distributed.
- Python 3.13, plain Postgres, FastMCP, Pydantic; no TimescaleDB; free tiers; infra < $50/mo (no cost impact here).
- Never `print()` in MCP server packages; degrade rather than crash (gaps are typed values).
- GSD workflow enforcement: file changes go through GSD commands. Tests via `uv run python -m pytest` (operator note: uv run shims broken).
