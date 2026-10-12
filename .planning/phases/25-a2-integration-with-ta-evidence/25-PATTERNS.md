# Phase 25: A2 Integration with TA Evidence - Pattern Map

**Mapped:** 2026-10-12
**Files analyzed:** 14 (7 new source/doc, 4 new test, 3 modified source, plus 2 modified tests)
**Analogs found:** 14 / 14 (catalog.py is role-match only)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `mcp_servers/idx_data/tools/technical.py` (new) | MCP tool module | request-response (on-demand compute over DB conn) | `mcp_servers/idx_data/tools/market.py` (`get_indicators`, `get_ohlcv`) | exact (role); compute-on-call is new |
| `mcp_servers/envelope.py` (+`SRC_TA`) | config/constants | n/a | same file, `SRC_*` block lines 36-62 | exact |
| `mcp_servers/idx_data/server.py` (register) | wiring | n/a | same file `_register_all` lines 52-66 | exact |
| `engine/ta/catalog.py` (new) | utility (pure transform) | transform | `engine/ta/synth_evidence.py` (`ref_*`, `nearest_*`) + `engine/ta/evidence.py::_jsonable` | role-match |
| `engine/analysis/ta_evidence_check.py` (new) | utility (pure verifier) | transform | `engine/analysis/citation_resolver.py` | exact |
| `engine/schema/analysis_artifact.py` (A2 validators) | model/validator | validation | same file `_hard_rules` lines 137-218 | exact |
| `engine/checks/analysis_artifacts.py` (+offline TA label check) | CI check | batch | same file `check_artifacts` lines 48-86 | exact |
| `.claude/agents/a2.md` | agent config/prompt | n/a | same file; `.claude/agents/a4.md` for a tool-specific paragraph | exact |
| `engine/tests/test_agent_definitions.py` (modified) | test | unit | same file lines 188-252, 389-414 | exact |
| `engine/tests/test_technical_tools.py` (new) | test (integration) | request-response | `engine/tests/test_idx_data_tools.py` | exact |
| `engine/tests/test_ta_catalog.py` (new) | test | unit | `engine/tests/ta_fixtures.py` + `synth_fixtures.py` consumers (`test_ta_synth_fixtures.py`) | role-match |
| `engine/tests/test_ta_evidence_check.py` (new) | test | unit + integration | `engine/tests/test_citation_resolver.py` | exact |
| `engine/tests/test_a2_ta_discipline.py` (new) | test | unit | `engine/tests/test_write_analysis_artifact.py` (`_a2` builder) + `test_ta_synth_vocab.py` | exact |
| `engine/tests/test_citation_resolver.py` (modified) | test | unit | itself | exact |

## Pattern Assignments

### `mcp_servers/idx_data/tools/technical.py` (MCP tool, request-response)

**Analog:** `mcp_servers/idx_data/tools/market.py`

**Module docstring + imports** (market.py lines 1-33):
```python
"""... `register(mcp)` declares every tool inside itself so this module stays importable
in isolation while being registered exactly once from mcp_servers/idx_data/server.py."""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from fastmcp import Context, FastMCP
from pydantic import BaseModel, ConfigDict, Field

from mcp_servers.envelope import (MAX_SERIES_ROWS, SRC_OHLCV, Envelope, Ticker)
from mcp_servers.idx_data.db import fetch_all, fetch_one
```
For technical.py use `from mcp_servers.idx_data.db import pool_from` (db.py line 31) instead of `fetch_one`, because compute needs a `psycopg.Connection`. Engine imports allowed here: `from engine.ta.evidence import compute_ta_evidence_for, StalePivotsError`, `from engine.ta.store import latest_ohlcv_date`.

**Payload model style** (market.py lines 38-50): every model `class X(BaseModel): model_config = ConfigDict(extra="forbid")`; `list[str]` for sets; no free-text fields.

**Tool/Envelope pattern** (market.py lines 353-375; miss returns explicit gap):
```python
@mcp.tool
def get_indicators(ticker: Ticker, ctx: Context, date: dt.date | None = None) -> Envelope[IndicatorSnapshot]:
    """docstring"""
    ...
    if row is None:
        return Envelope(as_of=None, source=SRC_INDICATORS, data=None)
    return Envelope(as_of=as_of, source=SRC_INDICATORS, data=IndicatorSnapshot(...))
```
Truncation contract to copy for `get_technical_levels` (market.py ~lines 340-352): `truncated`, `row_limit=MAX_SERIES_ROWS` fields on the payload.

**Compute entry** (engine/ta/evidence.py lines 128-151): `compute_ta_evidence_for(conn, *, ticker, as_of)` raises `ValueError` (no ohlcv) and `StalePivotsError`; both must map to `Envelope(as_of=None, source=SRC_TA, data=None)` per RESEARCH Pitfall 6. `Envelope` validator (envelope.py lines 66-76) forces `as_of`/`data` null together.

**Zone helpers to reuse** (synth_evidence.py lines 158-180): `nearest_above(daily)`, `nearest_below(daily)`, `contested_zones(daily)`.

**Decimal serialisation** (evidence.py lines 112-121): Decimal -> `str`, date -> `isoformat()`. Reuse `_jsonable`/`evidence_to_jsonable` convention so tool, catalog and verifier are byte-identical.

**Note:** tools are registered via `register(mcp)` and the decorator regex `@mcp\.tool\b` is counted by `test_mcp_tool_name_mirror_matches_decorator_count`; define exactly 2 decorators.

---

### `mcp_servers/envelope.py` (+`SRC_TA`)

Add next to the other constants (lines 36-62), e.g. `SRC_TA = "computed:ta_engine"`. Tool sets `source=f"{SRC_TA}@{ev.ta_engine_ver}"`. Finding.source max_length is 120 (analysis_artifact.py line 85), fine.

### `mcp_servers/idx_data/server.py`

`_register_all` (lines 52-66): add `technical` to the import tuple (alphabetical) and `technical.register(mcp)`. Without it the module is not picked up.

---

### `engine/ta/catalog.py` (pure transform)

**Analog:** `engine/ta/synth_evidence.py` (pure functions over `TimeframeEvidence`/`Zone`) and `engine/ta/evidence.py::_jsonable`.

Copy: pure functions, no I/O, import types from `engine.ta.types` (`TAEvidence`, `TimeframeEvidence`, `Zone`, `PatternEvent`, `Pivot`). Render values with `str(Decimal)` exactly as `_jsonable` does. Return ordered `list[tuple[str, str]]` with labels per RESEARCH Pattern 2 (`TA daily zone S1 price_low`, ...). Engine must not import from `mcp_servers` (see analysis_artifact.py lines 36-39), so the tool imports the catalog, never the reverse. Do not touch calculations (`TA_ENGINE_VER` must stay stable).

---

### `engine/analysis/ta_evidence_check.py` (pure verifier)

**Analog:** `engine/analysis/citation_resolver.py`

**Imports** (lines 1-22): `from decimal import Decimal`, `from engine.schema.analysis_artifact import AnalysisArtifact`, plus `from engine.analysis.citation_resolver import parse_number`.

**Numeric parse** (lines 57-71): `parse_number(text) -> NumericValue(amount: Decimal, unit) | None`; ISO dates return None (so date-valued findings fall to string compare). Compare `amount` AND `unit` with exact Decimal `==`; do NOT reuse `DEFAULT_REL_TOLERANCE` (line 24).

**Whitespace collapse for fallback** (line 109, `_collapse`): reuse for exact-string fallback. The RESEARCH Pattern 2 `verify_ta_findings` snippet is the target shape; messages carry `PIPE-20 UNRESOLVED` / `PIPE-20 MISMATCH`.

**First-match label caveat** (Pitfall 3): `resolve_citations` takes the first finding whose collapsed label matches, hence the unique-label validator.

---

### `engine/schema/analysis_artifact.py` (A2-only validators)

**Analog:** same file `_hard_rules`.

**Branch style** (lines 162-198): `if self.agent_id in ANALYST_IDS:` blocks that `raise ValueError(f"{self.agent_id} ... -- blueprint 8.2 ... / PIPE-NN: ...")`. Add `if self.agent_id == "A2":` block after the vocabulary gate with constants at module top (near line 34): `A2_NARRATIVE_MAX`, `A2_FINDINGS_MAX`, `A2_TA_FINDINGS_MAX`, `A2_HEDGE_MAX`, compiled `HEDGE_WORDS` / `CERTAINTY_INFLATORS` regexes.

**Conventions to copy:**
- Error messages MUST contain `PIPE-22` (or `PIPE-20`) because `_describe_validation_error` (checks/analysis_artifacts.py lines 36-45) only surfaces text containing `PIPE-`.
- Regexes as module constants like `RATING_LITERALS` (lines 44-63); word-boundary lists, `re.IGNORECASE` for lexicons.
- Un-sourced narrative number rule: reuse `uncited_numbers` from citation_resolver.py (lines 225-247) taking findings' values; it takes `Citation`s, so wrap or adapt (note citation_resolver imports from analysis_artifact, so import lazily or duplicate the small adapter in a new module to avoid a circular import).
- Existing finding labels are `max_length=120` (line 82); TA label grammar must fit.

---

### `engine/checks/analysis_artifacts.py`

**Analog:** same file lines 48-86. Pattern: loop over `repo_root.glob(ANALYSIS_GLOB)`, `parse_artifact(text)`, append `f"{rel}: ..."` strings. Add an offline label-grammar check for `agent_id == "A2"` findings starting with `"TA "` after the parse step (after line 84), with the same `problems.append` shape. Live-recompute equality does NOT belong here (no DB in CI job; per A3 do not re-verify old artifacts).

---

### `.claude/agents/a2.md`

**Analog:** same file. `tools:` line 4 (single home for `--allowedTools`, derived by `dispatch.load_agent_specs`): append `mcp__idx-data__get_technical_setup, mcp__idx-data__get_technical_levels`. Call-order sentence lines ~55-57 ("Call, in this order: ..."): insert setup after `get_indicators`. Output contract section (lines ~58+): keep "copy envelope as_of/source". Keep file < 120 lines (currently 82; add <= ~25). Update the HTML comment block (lines 7-19) only if listing newly absent tools.

---

### `engine/tests/test_agent_definitions.py` (modified)

**Mirror fallback** (lines 201-208): add `"get_technical_setup", "get_technical_levels"` to the `"idx-data"` frozenset so `test_mcp_tool_name_mirror_matches_decorator_count` (lines 238-252) stays green.

**Scoped-holder test** (lines 389-401), copy verbatim for `test_only_a2_holds_technical_tools`:
```python
def test_only_a4_may_cite_computed_fundamental_ratios() -> None:
    tool_name = "get_fundamental_ratios"
    holders = [stem for stem in ALL_AGENT_IDS if f"mcp__idx-data__{tool_name}" in _tools(stem)]
    assert holders == ["a4"], (...)
```
Parametrize over both tool names with expected `["a2"]`. Also keep `test_r3_has_zero_idx_data_tools` and line-budget test green.

---

### `engine/tests/test_technical_tools.py` (integration)

**Analog:** `engine/tests/test_idx_data_tools.py` (lines 1-40): `pytestmark = pytest.mark.integration`, `mcp_server` fixture that monkeypatches `IDX_POSTGRES_DSN` to `IDX_POSTGRES_TEST_DSN`, `get_settings.cache_clear()`, then `from mcp_servers.idx_data.server import mcp`; call tools through `fastmcp.Client` with `anyio`. Seed ohlcv + `ta_pivots` for a deep fixture via `engine/tests/ta_fixtures.py` (`deep_fixture_paths`, `_FixtureConn` raw-row loader, `DEEP_COLUMNS`) and `pg_conn`. Unit (non-DB) projection tests can call the projection function directly with fixtures from `synth_fixtures.py` (`mk_zone`, `mk_breakout`, `mk_swing`, `bar_dates`) and assert size cap and absent rating-shaped keys.

---

### `engine/tests/test_ta_catalog.py`, `test_ta_evidence_check.py`

**Analog:** `engine/tests/test_citation_resolver.py` for OK/MISMATCH/UNRESOLVED parametrization; fixtures from `ta_fixtures.py::deep_fixture_paths` and `synth_fixtures.py` builders (`mk_zone`, `mk_swing`, `mk_breakout`). Tamper tests: change one digit of a catalog value, assert `PIPE-20 MISMATCH`; formatting-only (`8,050` vs `8050`) -> OK.

### `engine/tests/test_a2_ta_discipline.py`

**Analog:** `engine/tests/test_write_analysis_artifact.py` `_a2(**overrides)` builder (line 97-130) for constructing artifact dicts and asserting `ValidationError`; `engine/tests/test_ta_synth_vocab.py` for the closed-vocabulary drift guard (feed every TA enum string and the 7 `SCENARIO_TEMPLATES` through `rating_vocabulary_hits`, assert empty).

---

## Shared Patterns

### Provenance (as_of/source)
**Source:** `mcp_servers/envelope.py` `Envelope` (lines 51-76). **Apply to:** both tools. Miss/stale -> `Envelope(as_of=None, source=SRC_TA, data=None)`, never raise.

### Input validation
**Source:** `Ticker = Annotated[str, Field(pattern=r"^[A-Z]{4}$")]` (envelope.py line 22), `dt.date`, `Literal["daily","weekly","monthly"]`; engine `_validate_ticker/_validate_as_of` run inside `compute_ta_evidence_for`. No SQL in the tool.

### Rating vocabulary (single copy)
**Source:** `engine/schema/analysis_artifact.py::rating_vocabulary_hits` (lines 66-72). **Apply to:** all new tests/validators; never create a second banned list.

### Error messages carry PIPE ids
**Source:** analysis_artifact.py raise sites; `checks/analysis_artifacts.py` lines 36-45. **Apply to:** every new validator and verifier message.

### Engine/mcp import direction
engine never imports from mcp_servers (analysis_artifact.py lines 36-39); mcp_servers may import engine.

### No print in MCP package
server.py docstring: stdout is the JSON-RPC stream. Use `logging` only.

## No Analog Found

| File/Concern | Role | Data Flow | Reason |
|---|---|---|---|
| Hedge-count / certainty-inflator lexicon validator | validator | validation | No existing hedge lexicon on A2 (closest precedent: Tier-3 `BANNED`/"likely" in `engine/tests/test_ta_confirmation_vocab.py`, to reconcile). Use RESEARCH Pattern 3 with `RATING_LITERALS`-style compiled regex. |
| Live-recompute-at-dispatch verification (Open Question 4a) | hook | request-response | `engine/analysis/dispatch.py` has no post-run content verification; planner must read dispatch.py to place it (operator decision on reject vs flag pending). |
| Status-inflation check ("confirmed" vs `developing`) | validator | transform | New; small per-family narrative check against catalog status rows. |

## Metadata

**Analog search scope:** `mcp_servers/`, `engine/ta/`, `engine/analysis/`, `engine/checks/`, `engine/schema/`, `engine/tests/`, `.claude/agents/`
**Files read:** market.py, envelope.py, server.py, analysis_artifact.py, checks/analysis_artifacts.py, citation_resolver.py (parts), evidence.py (parts), synth_evidence.py (parts), a2.md, test_agent_definitions.py (parts), test_idx_data_tools.py (head), ta_fixtures.py (head)
**Pattern extraction date:** 2026-10-12
