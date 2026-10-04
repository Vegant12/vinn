# Phase 19: Backlog Seeds (Manual KPI Disclosure + Quarterly De-cumulation) - Pattern Map

**Mapped:** 2026-10-04
**Files analyzed:** 22 (new + modified)
**Analogs found:** 22 / 22 (every file has an in-repo template; only the de-cumulation pure function and the fixture capture are new logic)

Paths are relative to the repo root. Line numbers refer to the files as read on 2026-10-04.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `engine/schema/manual_kpi.py` (new) | model | transform/validate | `engine/schema/disclosure.py` | exact |
| `scripts/manual_kpi_entry.py` (new) | CLI script | file-I/O + git commit | `scripts/manual_disclosure_entry.py` | exact |
| `ledger/manual_kpis.jsonl` (new, empty) + `ledger/README.md` section | ledger | append-only file | `ledger/manual_corporate_actions.jsonl`, `ledger/manual_disclosures.jsonl` | exact |
| `engine/etl/manual_kpis.py` (new) | ETL loader | batch (file -> Postgres) | `engine/etl/corporate_actions.py::import_manual_ledger` (599-632) | exact |
| `infra/schema.sql` (modify, append) | migration | DDL | `fundamental_ratios` DDL (390-415) | exact |
| `mcp_servers/idx_data/tools/manual_kpis.py` (new) | MCP tool | request-response (read) | `mcp_servers/idx_data/tools/fundamental_ratios.py` | exact |
| `mcp_servers/envelope.py` (modify) | config | constants | `SRC_FUNDAMENTAL_RATIOS` (line 41) | exact |
| `mcp_servers/idx_data/server.py` (modify) | config | registration | `_register_all` (56-69) | exact |
| `.claude/agents/a4.md` (modify `tools:` line 4 + prose) | agent def | config | existing `get_fundamental_ratios` entry | exact |
| `engine/compute/ratios.py` (modify: `decumulate_payloads` + discrete path) | service (pure compute) | transform | `evaluate_ratio` / `compute_ratios_from_payloads` (151-231) | role-match |
| `engine/compute/version.py` (modify) | config | constant | `RATIO_ENGINE_VER` (line 57) | exact |
| `engine/schema/fundamental_ratios.py` (modify `RatioDefinition`) | model | validate | `RatioDefinition` (80-106) | exact |
| `policy/fundamental-ratios.yml` (modify) | config | registry | `net_interest_margin` entry | exact |
| `engine/tests/test_manual_kpi_schema.py` (new) | test | unit | schema tests in `test_manual_disclosure_entry.py` (1-60) | exact |
| `engine/tests/test_manual_kpi_entry.py` (new) | test | unit (temp git repo) | `engine/tests/test_manual_disclosure_entry.py` | exact |
| `engine/tests/test_manual_kpis_etl.py` (new) | test | unit (fake conn) | corporate_actions manual-ledger import tests / `_xbrl_fixtures` fake conn | role-match |
| `engine/tests/test_ratios_decumulation.py` (new) | test | golden | `engine/tests/test_ratios.py` | role-match |
| `engine/tests/fixtures/*decumulation*.json` (new) + capture script | fixture | file-I/O | `scripts/capture_phase3_fixtures.py`, `engine/tests/_xbrl_fixtures.py::merged_payload_from_fixture` (150) | role-match |
| `engine/tests/test_ratios.py` + `__snapshots__/test_ratios.ambr` (modify) | test | snapshot | itself (294-313) | exact |
| `engine/tests/test_phase8_coverage.py` (modify 32-36, 55-60) | test | pin | itself | exact |
| `engine/tests/test_idx_data_no_general_query.py` (modify 40-56) | test | pin | itself | exact |
| `engine/tests/test_agent_definitions.py` (add A4-only test) | test | pin | `test_only_a4_may_cite_computed_fundamental_ratios` (389-402) | exact |
| `RUNBOOK.md` / operator checkpoint plan (CBDK entry) | docs / checkpoint | manual | plan 18-08 style operator-gated checkpoint | role-match |

## Pattern Assignments

### `engine/schema/manual_kpi.py` (model, validate)

**Analog:** `engine/schema/disclosure.py` (1-38). Clone; do NOT extend `ManualDisclosureEntry` (frozen v1, `extra="forbid"`, announcement-shaped; D-01).

**Core pattern** (disclosure.py 16-38):
```python
class ManualDisclosureEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal[1]
    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    date: dt.date
    ...
    source: Literal["MANUAL"] = "MANUAL"
    entered_at: dt.datetime
    entered_reason: Annotated[str, Field(min_length=1)]

    @model_validator(mode="after")
    def _coherent(self) -> ManualDisclosureEntry:
        if self.date > self.entered_at.date():
            raise ValueError("date cannot be in the future relative to entered_at")
        if self.url is not None and not self.url.startswith(("http://", "https://")):
            raise ValueError("url must be an http(s) URL")
        return self

ManualDisclosureAdapter: TypeAdapter[ManualDisclosureEntry] = TypeAdapter(ManualDisclosureEntry)
```
New fields for `ManualKpiEntry`: `kpi_key` (pattern `^[a-z][a-z0-9_]*$`, same as `RatioDefinition.key`), `period` (same vocabulary `2025Q3`/`2025FY`), `value` (Decimal), `unit`, `basis: Literal["discrete_quarter","point_in_time"]` (D-03: cumulative rejected by the Literal; no second de-cumulation path), required `source_url` (http(s) validator copied from above), length-capped free text (security: prompt-injection to A4). Export `ManualKpiAdapter`.

---

### `scripts/manual_kpi_entry.py` (CLI, file-I/O + git)

**Analog:** `scripts/manual_disclosure_entry.py` (1-124). Copy structure verbatim; change prompts, schema import, `STORE_PATH`, commit subject.

**Imports / constants** (15-28): `REPO_ROOT = Path(__file__).resolve().parents[1]`; `STORE_PATH = REPO_ROOT / "ledger" / "manual_kpis.jsonl"`.

**Injectable prompt** (37-59): `prompt_entry(read: Callable[[str], str], *, now: dt.datetime)` -> `ManualKpiAdapter.validate_python({...,"entered_at": now})`. Prompt text must state the basis explicitly (discrete quarter or point-in-time; "convert YTD yourself").

**Duplicate guard** (62-76): key on `(ticker, kpi_key, period)` instead of `(ticker, date, title)`. Operator-typo guard only; loader owns "latest entered_at wins".

**Append / commit** (79-99):
```python
def append_entry(entry, store):
    with open(store, "a", encoding="utf-8", newline="\n") as f:
        f.write(entry.model_dump_json() + "\n")

subject = f"chore(DATA-19): manual KPI entry {entry.ticker} {entry.kpi_key} {entry.period}"
```
**main** (102-120): `--help` prints `__doc__`; `ValidationError` -> print, return 1; duplicate -> "refused: ..." return 1. Module docstring cross-references ACCESS-06 and states why this is a separate ledger.

---

### `engine/etl/manual_kpis.py` (ETL loader, batch)

**Analog:** `engine/etl/corporate_actions.py::import_manual_ledger` (599-632) and its CLI flag handling (650-678).

**Loader core** (619-632):
```python
for line_no, line in enumerate(resolved_path.read_text(encoding="utf-8").splitlines(), start=1):
    if not line.strip():
        continue
    try:
        action = CorporateActionAdapter.validate_json(line)
    except Exception as exc:
        raise ValueError(f"{resolved_path}:{line_no}: invalid manual corporate action -- {exc}") from exc
    rows.append(...)
return _upsert_actions(conn, rows)
```
Deviations: (1) absent file or empty file returns 0 rather than `FileNotFoundError` (line 615-616 raises; research recommends 0 for a fresh checkout). (2) Dedupe within the ledger on `(ticker, kpi_key, period)` keeping the greatest `entered_at` BEFORE upsert. (3) Upsert via `db.upsert_many(conn, table="manual_kpis", columns=[...], conflict_key=("ticker","kpi_key","period"), rows=...)` (`engine/etl/db.py:67`; same call shape as `ratios.write_ratios`, ratios.py 297-303). Default path constant: `MANUAL_LEDGER_PATH = Path("ledger") / "manual_kpis.jsonl"`.

**CLI** (`main(argv)` + `python -m engine.etl.manual_kpis`): `with db.connect() as conn: n = import_manual_kpis(conn)`; print `"manual kpis: {n} row(s) submitted"`; `raise SystemExit(main(sys.argv))` (corporate_actions.py 674-678, 723-724).

---

### `infra/schema.sql` (migration, append)

**Analog:** `fundamental_ratios` DDL (lines 390-415): `CREATE TABLE IF NOT EXISTS`, composite natural-key PK, `source TEXT NOT NULL`, `as_of DATE NOT NULL`, `ingested_at TIMESTAMPTZ NOT NULL DEFAULT now()`, secondary `CREATE INDEX IF NOT EXISTS`. Additive only (schema is re-applied idempotently by `db.apply_schema`). New table `manual_kpis(ticker, kpi_key, period, value NUMERIC(24,6), unit, basis, source_url, entered_at, entered_reason, source, as_of, ingested_at, PRIMARY KEY (ticker, kpi_key, period))`.

**Cloud Run grant (D-08 check): RESOLVED, no change needed.** `scripts/provision_cloud_run_db_role.py` lines 125-134 issue `GRANT SELECT ON ALL TABLES IN SCHEMA public` plus `ALTER DEFAULT PRIVILEGES ... GRANT SELECT ON TABLES`, so a new table is covered once the role is re-provisioned/default privileges apply. Plan should only add a verify step (re-run provisioning or `\dp manual_kpis`), not a per-table grant.

---

### `mcp_servers/idx_data/tools/manual_kpis.py` (MCP tool, read)

**Analog:** `mcp_servers/idx_data/tools/fundamental_ratios.py` (1-96). Copy whole module shape.

**Imports** (19-28):
```python
from fastmcp import Context, FastMCP
from pydantic import BaseModel, ConfigDict, Field
from mcp_servers.envelope import MAX_SERIES_ROWS, SRC_FUNDAMENTAL_RATIOS, Envelope, Ticker
from mcp_servers.idx_data.db import fetch_all
from mcp_servers.idx_data.tools.corporate import _to_float
```
**Core pattern** (48-96): `register(mcp)`; `@mcp.tool`; params `ctx: Context, ticker: Ticker, kpi_key: <constrained str, NOT named filter/query/table>=None, periods: Annotated[int, Field(ge=1, le=40)] = 8`; `limit = min(periods*4, MAX_SERIES_ROWS)`; fixed literal SQL with `%(ticker)s` bound params and `LIMIT %(limit)s` with `limit + 1` for truncation detection; miss -> `Envelope(as_of=None, source=SRC_MANUAL_KPIS, data=None)`; response models `extra="forbid"` with `truncated`, `row_limit`. For the optional `kpi_key`, use two literal SQL strings (or `AND (%(kpi_key)s IS NULL OR kpi_key = %(kpi_key)s)`); never build SQL by f-string (`test_idx_data_no_general_query.py` regex rejects). Return `basis`, `unit`, `source_url`, `entered_at` per row so A4 can cite. No `print()` in `mcp_servers/`.

**Registration** (`server.py` 56-69): add `manual_kpis` to the `from mcp_servers.idx_data.tools import (...)` list (alphabetical) and `manual_kpis.register(mcp)`.

**Envelope** (`mcp_servers/envelope.py` ~41): add `SRC_MANUAL_KPIS = "postgres:manual_kpis"` with a comment that it is operator-entered, not filed XBRL and not computed (distinct from `SRC_FINANCIALS`/`SRC_FUNDAMENTAL_RATIOS`).

---

### `engine/compute/ratios.py` (pure de-cumulation + discrete path)

**Analog:** `evaluate_ratio` (151-194) and `compute_ratios_from_payloads` (197-231). Add `decumulate_payloads()` ABOVE the "DB shell layer" marker, pure, no I/O (D-06). Keep `evaluate_ratio` untouched.

**Semantics to reuse, not reimplement:** `_resolve_slot` absent -> gap, present-nil -> 0 (83-124); the DDL `ratio_value_gap_exclusive` CHECK requires value xor non-empty `missing_inputs` (schema.sql 409-412), so a missing adjacent period must yield `missing_inputs=("missing_period:2024Q1",)`, never empty-NULL.

**Shape** (derived from RESEARCH Pattern 5 + D-06):
```python
# Q1 = tw1 ; Q2 = tw2 - tw1 ; Q3 = tw3 - tw2 ; Q4 = FY - tw3   (flow items only)
# flow := FinancialItem.statement in {"IS","CF"}  (financial_items.py:53, financials.py:229 _INSTANT_STATEMENTS = {"BS","RATIO"})
# instant item: value = that period's own value; prior_value = previous period's value
#   (Q1 prior = prior year-end; Q4 uses FY row value, prior = tw3)   # fixes averaged denominator, Pitfall 6
# NEVER read prior_value for flow items (Pitfall 5: loan_impairment prior_value = full prior FY)
```
Period labels come from `period_label(year, periode)` (`engine/etl/financials.py:135-141`: `2025FY`, `2025Q1..Q3`; no `Q4` exists in storage, so `*_q` rows introduce `YYYYQ4`). Entry values are decimal strings; use `Decimal(str(raw))` like `_entry_value` (70-80). Do not clamp negatives.

**Discrete evaluation row writing:** reuse `FundamentalRatioRow` + `compute_ratios_from_payloads` row construction (219-230); evaluate `evaluate_ratio` on the synthetic payload, then multiply by annualization factor 4 and quantize once with `RATIO_QUANTUM`/`ROUNDING` (D-02). Only emit `_q` keys for ratios whose slots resolve to flow items (NIM, credit_cost); `casa_ratio`/`net_gearing` get none. `write_ratios` (281-303) upserts on `(ticker, period, ratio_key)`; `_q` keys keep PK disjoint from old keys (no dual write). Existing cumulative rows (`2025Q1..Q3`, old keys) are left in place and documented as YTD in RUNBOOK.

**Registry extension** (`engine/schema/fundamental_ratios.py` 80-106; `extra="forbid"`, `frozen=True`): add an optional field, e.g. `discrete_quarter: DiscreteQuarterSpec | None = None` with `key` (pattern as `RatioDefinition.key`) and `annualize: int`; update the `RatiosFile._keys_unique` check (115-125) so `_q` keys are included in uniqueness. Edit `policy/fundamental-ratios.yml` NIM and credit_cost entries (comment style: long `#` rationale blocks above, `description: >-` folded text) and state "annualized discrete-quarter" in the description.

**Version bump** (`engine/compute/version.py:57`): `RATIO_ENGINE_VER = "1.1.0"` (minor: ratio keys added; the step list at lines 49-53 requires registry/code change + bump + `--snapshot-update` in one commit). Regenerate `test_ratios.ambr` (`test_ratio_engine_ver_snapshot` 294-305, `test_registry_shape_snapshot` 308-313).

---

### `engine/tests/test_ratios_decumulation.py` + fixture (golden)

**Analog:** `engine/tests/test_ratios.py` (header 1-50: fixture-derived unit tests, no DB, syrupy `snapshot: Any`, `_PERIODE_OF_PERIOD` map 46-50) and `engine/tests/_xbrl_fixtures.py::merged_payload_from_fixture` (150-162; runs a real archive through production `run_for_filing` offline).

**Fixture (D-07):** commit a compact JSON (a few KB, provenance fields: ticker, year, periode, source zip name) under `engine/tests/fixtures/` holding only the flow items plus instants used by NIM/credit cost for BBCA and BBRI 2025 (audit/tw1/tw2/tw3) and the 2024 set with `tw1` absent. GOV-02 forbids committing zips/PDFs. Generate with a capture script modelled on `scripts/capture_phase3_fixtures.py` (not read in this pass; planner should open it for the size-cap/provenance conventions: 900 KB cap per research).

**Assertions:** exact `Decimal` identity `Q1 + (Q2-Q1) + (Q3-Q2) + (FY-Q3) == FY` per flow key (sketch in RESEARCH "Golden identity test shape"); gap test (2024 w/o tw1: Q1/Q2 NULL with `missing_period:...`; Q3 valid since tw3-tw2 exist; Q4 valid); syrupy snapshot of `*_q` rows. Optional second test `pytest.mark.skipif(not (REPO_ROOT/"var/raw").exists())` re-deriving from real zips through `merged_payload_from_fixture` and asserting equality with the committed JSON. Known measured BBCA interest_income: 24,366,718,000,000 / 49,313,964,000,000 / 73,985,468,000,000 / 98,912,652,000,000.

---

### Pinned-test updates (D-08), all in the same plan that registers the tool

- `engine/tests/test_phase8_coverage.py`: add `"get_manual_kpis"` to `IDX_DATA_TOOLS` (32-36, alphabetical set), change `len(IDX_DATA_TOOLS) == 15` (line 60) to `16`, and rename `test_idx_data_exposes_exactly_the_documented_fifteen_tools` (line 55) to `..._sixteen_tools` with the same style of rename comment (57-58).
- `engine/tests/test_idx_data_no_general_query.py`: add `"get_manual_kpis"` to `EXPECTED_TOOL_NAMES` (lines 40-56; sorted list, so insert after `"get_macro"`... alphabetical: after `get_index`/`get_indicators`, before `get_macro`: `get_manual_kpis` sorts after `get_macro`? "mac" < "man", so place after `get_macro`). Param names must avoid `FORBIDDEN_*` names (`query`, `filter`, `table`, `columns`, `expr`, `predicate`, `order_by`, `raw`).
- `engine/tests/test_agent_definitions.py`: add a twin of `test_only_a4_may_cite_computed_fundamental_ratios` (389-402) with `tool_name = "get_manual_kpis"` asserting `holders == ["a4"]`; also line ~206 lists A-tier allowed tools (`"get_announcements", "get_corporate_actions", "get_fundamental_ratios", ...`), check whether that allowlist needs the new name. A4 `tools:` line 4 of `.claude/agents/a4.md`: append `, mcp__idx-data__get_manual_kpis`; mind `LINE_BUDGET` `a4: 120` (line 41) for any prose addition (cite-not-compute wording like the existing HARD RULE 2).
- `engine/tests/test_mcp_tier_configs.py`: reviewed; it only pins server-name sets (`{"idx-data","idx-journal"}`), launch-block equality with `.mcp.json`, and stdio transport. No per-tool pin, so NO change needed.

---

### Operator-gated CBDK checkpoint plan (D-04)

Analog: the 18-08 operator checkpoint style. Automated tasks deliver schema/CLI/loader/tool; the final plan is `checkpoint:human-action`: operator runs `uv run python scripts/manual_kpi_entry.py` with the real CBDK pre-sales figure and source URL, runs `python -m engine.etl.manual_kpis`, then confirms `get_manual_kpis CBDK` returns the row. Never commit a fabricated row; tests use `tmp_path` ledgers only.

## Shared Patterns

### Ledger-in-git, DB as cache (no dual-write)
**Source:** `engine/etl/corporate_actions.py:599-632`, CLAUDE.md. Git JSONL is authoritative; `manual_kpis` is loaded from it; idx-data never writes (enforced by `FORBIDDEN_SQL_TOKENS` in `test_idx_data_no_general_query.py`).

### Fixed-SQL, bound-param MCP read tools
**Source:** `mcp_servers/idx_data/tools/fundamental_ratios.py:66-73`. Apply to `get_manual_kpis`.

### Gap-as-typed-value
**Source:** `engine/compute/ratios.py:58-62, 165-175` plus DDL CHECK `schema.sql:409-412`. Apply to every new de-cumulation output (`missing_period:YYYYQn` names, never guessed values, never empty-NULL).

### Decimal end to end, single quantization
**Source:** `ratios.py:11-17, 52-53, 193`. Apply to de-cumulation and annualization (quantize once, after the x4).

### Version-bump discipline
**Source:** `engine/compute/version.py:49-53`. Registry change + `RATIO_ENGINE_VER` bump + snapshot regeneration in one commit.

### Script testing via importlib
**Source:** `engine/tests/test_manual_disclosure_entry.py:17-25` (`spec_from_file_location`, `scripts/` not a package). Apply to `test_manual_kpi_entry.py`.

### Test command
`uv run python -m pytest ...` (operator note: `uv run` shims broken); quick run command in RESEARCH Validation Architecture.

## No Analog Found

| File/Concern | Role | Reason |
|---|---|---|
| `decumulate_payloads()` core arithmetic and adjacency map | pure compute | No existing cross-period subtraction exists; reuses `_resolve_slot`/`evaluate_ratio` semantics but the Q1..Q4 adjacency logic is new (follow RESEARCH Pattern 5, Pitfalls 5, 6, 8, 9) |
| Real-payload JSON fixture extractor | test tooling | Nearest is `scripts/capture_phase3_fixtures.py` (zip-based); a payload-JSON extractor does not exist |

## Metadata

**Analog search scope:** `scripts/`, `engine/schema/`, `engine/etl/`, `engine/compute/`, `engine/tests/`, `mcp_servers/idx_data/`, `mcp_servers/envelope.py`, `infra/schema.sql`, `policy/`, `ledger/`, `.claude/agents/a4.md`, `scripts/provision_cloud_run_db_role.py`
**Not read in full (planner should open when executing):** `scripts/capture_phase3_fixtures.py`, `engine/tests/_xbrl_fixtures.py` beyond line 150-162, corporate-action manual-ledger import tests, `ledger/README.md`
**Pattern extraction date:** 2026-10-04
