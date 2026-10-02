# Phase 17: Concentration Cap Removal - Pattern Map

**Mapped:** 2026-10-02
**Files analyzed:** 22 (modified/deleted/created)
**Analogs found:** 20 / 22 (this is a deletion phase; most "analogs" are the files being edited plus the retained sibling checks)

## File Classification

| File | Role | Data Flow | Closest Analog | Match |
|------|------|-----------|----------------|-------|
| `engine/risk/checks.py` (edit) | service (pure checks) | transform | itself: `check_liquidity` / `check_ticker_flag` / `check_correlated_cluster` (retained) | exact |
| `engine/risk/limits.py` (edit) | config | constants | itself (`LIQUIDITY_*`, `CORRELATION_*` kept) | exact |
| `engine/risk/book.py` (edit) | model | transform | itself | exact |
| `engine/risk/engine.py` (edit, `write_date`) | service | CRUD (delete+upsert) | itself, lines 240-282 | exact |
| `engine/risk/version.py` (edit) | config | constant | itself | exact |
| `engine/risk/grandfather.py`, `engine/schema/grandfathered.py`, `policy/grandfathered_breaches.yml` (delete/archive) | service/model/config | file-I/O | none needed (deletion) | n/a |
| `engine/schema/risk_verdict.py` (edit, add `RETIRED_CHECK_IDS`) | model | validation | itself (`BOOK_SUBJECT_CHECKS` export pattern, lines 30-35) | exact |
| `engine/schema/override.py`, `scripts/record_override.py` (edit) | model / script | request-response | themselves | exact |
| `engine/brief/load.py` (edit `load_risk_verdicts`) | service | CRUD (read) | `load_trigger_run` / `_rows_as` usage, load.py 340-364 | exact |
| `engine/brief/render.py` (edit `_section_risk`) | component | transform | itself, lines 201-230 | exact |
| `mcp_servers/idx_journal/tools/reads.py` (edit `PolicyName`) | service | request-response | itself | exact |
| `infra/schema.sql` (comment only) | migration | n/a | itself, lines 300-319 | exact |
| `policy/IPS.md` (rewrite) | config/doc | n/a | existing IPS sections | role-match |
| `engine/tests/test_policy_docs.py` (edit) | test | transform | itself, lines 40-60 | exact |
| `engine/tests/test_risk_checks.py` (edit + new pin test) | test | transform | itself | exact |
| `engine/tests/test_risk_engine.py` (edit + retired-survives test) | test | CRUD integration | itself + `@pytest.mark.integration` tests at line 201+ | exact |
| `engine/tests/test_brief_load.py` (new retired-filter test) | test | CRUD integration | `engine/tests/test_idx_data_tools.py::insert_risk_verdict` (1102) raw-SQL seed | exact |
| `engine/tests/test_brief_render.py` (+ `.ambr` golden) | test | transform | `test_empty_sections_render_none` (249) | exact |
| `docs/archive/phase-17-retired-caps/` (new, README + archived tests/policy) | doc | file-I/O | none | none |
| `.github/workflows/ci.yml:201`, `.planning/STATE.md`, `engine/tests/test_trigger_replay.py` docstring (annotate) | config/doc | n/a | existing comment blocks | role-match |
| `RUNBOOK.md`, `engine/triggers/positions.py:41`, `report-conventions.md` (text edits) | doc | n/a | themselves | n/a |

## Pattern Assignments

### `engine/risk/checks.py` (service, transform)

**Analog:** the retained checks in the same file (`check_liquidity` line 209, `check_ticker_flag` line 305, `check_correlated_cluster` line 402).

**Registry after deletion** (replace lines 384-400):
```python
CHECK_ORDER: tuple[CheckId, ...] = ("liquidity", "ticker_flag", "correlated_cluster")

_CHECK_FUNCS: dict[CheckId, Callable[[BookSnapshot], tuple[RiskVerdictRow, ...]]] = {
    "liquidity": check_liquidity,
    "ticker_flag": check_ticker_flag,
}
```
`run_checks` (line 444) is unchanged: it special-cases `correlated_cluster` when `book.clusters is not None`.

**Imports to drop** (lines 15-21): `grandfather_for`, and `position_value_idr`/`TickerRisk`/`Decimal` only if no longer used by liquidity. Run `ruff check engine/ mcp_servers/` and `mypy` after (CI at `.github/workflows/ci.yml:106-110`).

**Row construction pattern to preserve** (`check_correlated_cluster`, lines 402-441): `RiskVerdictRow(ts=book.day, check_id=..., subject=BOOK_SUBJECT, verdict=..., limit_value=..., observed_value=..., grandfathered=False, evidence={...}, ruleset_ver=RISK_RULESET_VER, source="COMPUTED", as_of=book.as_of)`. Update the module docstring ("five checks", "RISK-01..06") and the docstring in `check_correlated_cluster` that cites `grandfathered_breaches.yml` and "top-5".

### `engine/schema/risk_verdict.py` (model, validation)

**Analog:** itself. Narrow the literal and add a retired set.
```python
# current (lines 14-19)
CheckId = Literal[
    "single_position", "sector", "top5_concentration",
    "liquidity", "ticker_flag", "correlated_cluster",
]
CHECK_IDS: tuple[CheckId, ...] = get_args(CheckId)
```
Target: `CheckId = Literal["liquidity","ticker_flag","correlated_cluster"]`; add `RETIRED_CHECK_IDS: frozenset[str] = frozenset({"single_position","sector","top5_concentration"})` with a docstring pointing at the archive. Update `_TICKER_SUBJECT_CHECKS = frozenset({"liquidity","ticker_flag"})` (line 30) and `_BOOK_SUBJECT_CHECKS = frozenset({"correlated_cluster"})` (line 32). Keep `BOOK_SUBJECT_CHECKS` public export and `grandfathered: bool = False` field plus its validator (RESEARCH A2: keeps `RISK_VERDICT_COLUMNS` and upsert column parity).

### `engine/risk/engine.py` `write_date` (service, CRUD)

**Analog:** itself, lines 240-262. Scope the stale-row DELETE to live ids:
```python
conn.execute(
    "DELETE FROM risk_verdicts WHERE ts = %(day)s "
    "AND check_id = ANY(%(live)s::text[]) AND NOT EXISTS ("
    "SELECT 1 FROM unnest(%(keep_check_ids)s::text[], %(keep_subjects)s::text[]) "
    "AS keep(check_id, subject) "
    "WHERE keep.check_id = risk_verdicts.check_id "
    "AND keep.subject = risk_verdicts.subject)",
    {"day": day, "live": list(CHECK_IDS), "keep_check_ids": keep_check_ids,
     "keep_subjects": keep_subjects},
)
```
Import `CHECK_IDS` from `engine.schema.risk_verdict`. Remove `load_grandfathered`/`GrandfatheredFile` imports (lines ~32, 34), the `grandfathered` param on `build_book`/`evaluate_date`/`write_date`, and update the docstring example and CLI description (line ~281, "RISK-01..06").

### `engine/brief/load.py::load_risk_verdicts` (service, CRUD read)

**Analog:** itself, lines 354-364 (same `_rows_as` shape as `load_trigger_run`, 340-351).
```python
return _rows_as(
    conn,
    table="risk_verdicts",
    columns=RISK_VERDICT_COLUMNS,
    adapter=RiskVerdictRowAdapter,
    where="ts = %(day)s AND check_id = ANY(%(live)s::text[]) ORDER BY check_id, subject",
    params={"day": day, "live": list(CHECK_IDS)},
)
```
Bound parameter only; `table`/`columns` stay module constants.

### `engine/brief/render.py::_section_risk` (component, transform)

**Analog:** itself, lines 201-230. The empty branch already exists and satisfies D-09:
```python
rows = inputs.risk
if not rows:
    lines.append(EMPTY_SECTION)   # "_None._"
    lines.append("")
    return lines
```
Delete the dead suffix (lines 219-220):
```python
if row.grandfathered:
    verdict_cell = f"{verdict_cell} (grandfathered)"
```
Keep `if row.subject == BOOK_SUBJECT and row.verdict in ("WARN","BLOCK"): lines.append(_contributing_line(row))` (correlated_cluster writes `clusters`). Check `_CONTRIBUTOR_KEYS` (~line 37) for the top5 `members` key. Do not add a neutral line unless a path would render a blank heading (D-09); the existing `_None._` convention is already used six times (lines 119, 169, 205, 239, 274, 319).

### `engine/risk/version.py` (config)

Change `RISK_RULESET_VER = "1.0.0"` to `"2.0.0"`. The docstring step 3 (`test_ruleset_ver.py --snapshot-update`) is wrong for the risk plane: `test_ruleset_ver.py` covers only `TRIGGER_RULESET_VER` (lock file `engine/triggers/ruleset_lock.json`). Fix the docstring and add a pin test (below). Do NOT touch the trigger lock.

### `engine/tests/test_risk_checks.py` (new pin test, test)

No existing risk-version lock exists; write a plain unit test in this file:
```python
def test_risk_version_and_check_order() -> None:
    from engine.risk.checks import CHECK_ORDER
    from engine.risk.version import RISK_RULESET_VER
    assert RISK_RULESET_VER == "2.0.0"
    assert CHECK_ORDER == ("liquidity", "ticker_flag", "correlated_cluster")
```
Keep the existing `test_every_row_carries_the_ruleset_version` (equality with the constant). Retained liquidity/ticker_flag/correlation tests are the RISK-12 regression pins; leave them unchanged. Move cap-specific tests to the archive.

### `engine/tests/test_risk_engine.py` (integration test)

**Analog:** existing `@pytest.mark.integration` tests (line 201 onwards, `pg_conn` fixture). Update row-count expectation at ~line 211 (14 rows becomes 7: 3 liquidity + 3 ticker_flag + 1 cluster). Add a "retired row survives rerun" test: seed a retired row with raw SQL via the `insert_risk_verdict` idiom (`engine/tests/test_idx_data_tools.py:1102-1140`: INSERT INTO risk_verdicts (ts, check_id, subject, verdict, limit_value, observed_value, grandfathered, evidence, ruleset_ver, source, as_of) with named params), call `write_date` for that date, assert the row still exists. Raw SQL is required because the narrowed `Literal` cannot construct it.

### `engine/tests/test_brief_load.py` (new integration test)

Same raw-SQL seed idiom as above. Seed one retired row (`check_id="single_position"`, `grandfathered=True`, `verdict="WARN"`) plus one live row on the same day; assert `load_risk_verdicts` returns only the live row without raising. Reuse existing fixture/helpers already at lines 157, 454 of that file (they currently use retired ids as generic fixtures: rewrite onto `liquidity`).

### `engine/tests/test_brief_render.py` (absence test, golden)

**Analog:** `test_empty_sections_render_none` (line 249) and `_quiet_inputs()` helper.
```python
def test_empty_sections_render_none() -> None:
    out = render_brief(_quiet_inputs())
    assert EMPTY_SECTION in out
```
Add a parametrized test over `inputs.risk` in states `()`, live-only rows (liquidity/ticker_flag/correlated_cluster), asserting `"## Risk"` is followed by content (no blank heading), `"(grandfathered)"` not in output, and `is_quiet`/`breaches` behave. Regenerate golden `engine/tests/__snapshots__/test_brief_render.ambr` with `uv run pytest engine/tests/test_brief_render.py --snapshot-update` and review the diff. Fixtures at lines 81, 301, 315-323, 383, 551-553 use retired ids: rewrite onto live ids. Delete `test_grandfathered_warn_suffix`. Write absence tests BEFORE the deletion (Wave 0).

### `engine/tests/test_policy_docs.py` (test)

**Analog:** itself, lines 40-60.
```python
IPS_REQUIRED_HEADINGS = ["## Portfolio Value","## Position Sizing","## Liquidity","## Exclusions",
    "## Turnover Ceiling","## Minimum Holding Period","## Monthly Token Budget","## Grandfathered Breaches"]
IPS_REQUIRED_VALUES = ["30%", "15%", "50%", "90%", "$20/month", "Rp 523,049,803"]

@pytest.mark.parametrize("item", IPS_REQUIRED_ITEMS)
def test_ips_sections(item: str) -> None:
    text = _read(IPS_PATH)
    assert item in text, f"policy/IPS.md is missing required item: {item}"
```
Edit: remove `## Grandfathered Breaches` and the values `30%,15%,50%,90%`; replace `## Position Sizing` with the new "Position Sizing — removed" heading (match exact IPS wording). Add a live test asserting the 2026-10-02 date and a "no position-size limit" statement. Archive `test_ips_breach_table` and the two `grandfathered_yaml` tests. Do not change the `**Total equity portfolio value:**` / `**As of:**` bold lines (parsed by `engine/risk/portfolio.py`).

### `mcp_servers/idx_journal/tools/reads.py` (service)

Drop `"grandfathered-breaches"` from `PolicyName` and `_POLICY_PATHS`; keep the Literal-to-fixed-dict mapping (T-08-20). Check `engine/tests/test_idx_journal_reads.py` for a policy-name enumeration.

### `engine/schema/override.py` and `scripts/record_override.py`

`check_id: CheckId | None` narrows automatically; `BOOK_CHECKS` becomes `{"correlated_cluster"}`; delete the `elif self.check_id == "sector"` branch. In the script: remove the three ids from the prompt text (line ~83) and the `subject_raw if check_id_raw == "sector"` case-preservation hack (~line 102). `ledger/overrides.jsonl` is empty, so no stored entry is stranded. Rewrite `test_record_override.py` fixtures (lines 53, 72, 160-211, 357, 538, 570) onto live ids.

### `infra/schema.sql` (lines 300-319)

No DDL change. Add a comment only: retired ids and the `grandfathered` column/`grandfathered_only_warns` constraint are retained for history. `test_schema_sql.py:135 test_grandfathered_only_warns_constraint_exists` must keep passing.

### Archive (`docs/archive/phase-17-retired-caps/`) (no analog)

`docs/` does not exist. `pyproject.toml` has `testpaths = ["engine/tests"]`, `addopts = "-q --strict-markers"`; mypy `files = ["engine","mcp_servers"]`; ruff targets `engine/ mcp_servers/`. A `docs/archive/` location is outside all three. Contents: README (why the caps existed, why removed, git SHA references), archived tests (rename `.py.txt` or keep `.py`; they import deleted modules), `grandfathered_breaches.yml`, the old IPS Position Sizing table and Grandfathered Breaches section. Verify `uv run pytest --collect-only -q | grep -c archive` equals 0.

### Annotation sites (RISK-10)

`.github/workflows/ci.yml` ~line 201 (comment only; do not change the `skipped == 1` gate), `.planning/STATE.md` lines ~98 and ~129, `engine/tests/test_trigger_replay.py` docstring (~51-58) and xfail `reason` (~210; keep `strict=True`). Note per RESEARCH: the 68.25% is trigger-only (`engine/triggers/replay.py` quiet = `trigger_count == 0`), so annotate rather than re-measure; mention brief-level `is_quiet` will rise. `05-CALIBRATION.md` is absent from the tree (history `01a94b3`); do not edit `engine/triggers/thresholds.py` or `ruleset_lock.json` (digest-locked).

## Shared Patterns

### Raw-SQL history seeding (tests)
**Source:** `engine/tests/test_idx_data_tools.py:1102-1140` (`insert_risk_verdict`)
**Apply to:** retired-survives-rerun test, loader-filter test. Needed because narrowed `CheckId` cannot build retired rows via Pydantic.

### Bound-parameter SQL, module-constant identifiers
**Source:** `engine/brief/load.py::_rows_as` and `write_date`
**Apply to:** both new `ANY(%(live)s::text[])` predicates. Never interpolate the live list.

### Empty-section rendering
**Source:** `engine/brief/render.py:34` `EMPTY_SECTION = "_None._"` and `_section_risk` empty branch
**Apply to:** SC #4 / D-09 absence behaviour; no new heading or line needed.

### Pre-commit gates
**Source:** `.github/workflows/ci.yml:106-110` (ruff, mypy strict, `warn_unused_ignores`)
**Apply to:** every code task, since partial deletions leave unused imports (`Literal`, `Decimal`, `TickerRisk`, `limits`).

### Same-commit rule
Code deletion, `RISK_RULESET_VER` bump, IPS.md rewrite, test archive and the RISK-10 annotations land together (D-01, D-06, PITFALLS Pitfall 11).

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `docs/archive/phase-17-retired-caps/README.md` + archived files | doc | file-I/O | No `docs/` directory or archive convention exists yet |
| Risk-plane version pin test | test | transform | No risk ruleset lock exists (D-06's `test_ruleset_ver.py` snapshot covers triggers only); use the plain-assert pin above |

## Metadata

**Analog search scope:** `engine/risk/`, `engine/schema/`, `engine/brief/`, `engine/tests/`, `mcp_servers/idx_journal/tools/`, `scripts/`, `infra/schema.sql`, `pyproject.toml`, `policy/`
**Files read directly:** checks.py, risk_verdict.py, engine.py (write_date), load.py, render.py, version.py, test_policy_docs.py, test_brief_render.py, test_schema_sql.py, test_idx_data_tools.py (helper), pyproject.toml; remaining inventory is taken from 17-RESEARCH.md (grep-verified there)
**Pattern extraction date:** 2026-10-02
