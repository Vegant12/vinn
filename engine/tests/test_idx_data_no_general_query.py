"""engine/tests/test_idx_data_no_general_query.py -- DSVC-03 static gate.

Runs in the DEFAULT `uv run pytest -q` suite (no `integration` mark, no live Postgres) so a
future general-query-shaped tool cannot land on `idx-data` without CI noticing.

Tool/schema introspection uses `await mcp.list_tools()` called DIRECTLY on the FastMCP server
object -- deliberately NOT `fastmcp.Client(mcp)`. Verified empirically: entering a `Client(mcp)`
session (even just to call `list_tools()`, never a tool) always runs
`mcp_servers/idx_data/server.py`'s `lifespan`, which calls `open_pool()` -> `resolve_dsn()` ->
`get_settings()` -- and `Settings.egress_label` is a REQUIRED field with no default
(engine/config.py), so a `Client`-based approach raises `pydantic_core.ValidationError:
egress_label Field required` the moment no `.env`/env var supplies it, which is exactly the
environment this file's own `pytestmark`-free requirement guarantees it will run in (CI's
`tests` job sets no `IDX_*` variable at all). Calling `mcp.list_tools()` directly never touches
`lifespan_context` or Settings -- confirmed to return all registered tools with zero
environment variables set. This is a corrected implementation detail of 08-04-PLAN.md's Task 3
action
text ("no Postgres needed -- schema generation does not touch the pool"): the pool truly isn't
touched by this path, but the plan's literal `Client(mcp)` suggestion would not have achieved
that in this codebase, because of the unrelated required `egress_label` setting. Documented as
a deviation in 08-04-SUMMARY.md.

FastMCP's `Tool` objects expose `.parameters` / `.output_schema` (not the MCP wire names
`inputSchema`/`outputSchema` used by `to_mcp_tool()`) -- same JSON Schema content, different
attribute name on this object.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import anyio

from mcp_servers.idx_data.server import mcp

FORBIDDEN_TOOL_NAMES = {"query", "run_sql", "sql", "execute", "search", "screen", "raw", "eval"}
FORBIDDEN_PARAM_NAMES = {
    "query", "sql", "filters", "filter", "where", "table", "tables",
    "columns", "expr", "expression", "predicate", "order_by", "raw",
}
FORBIDDEN_SQL_TOKENS = (
    "INSERT ", "UPDATE ", "DELETE ", "DROP ", "TRUNCATE ", "ALTER ", "GRANT ", "COPY ",
)

EXPECTED_TOOL_NAMES = [
    "get_announcements",
    "get_corporate_actions",
    "get_financials",
    "get_flags",
    "get_flow",
    "get_fundamental_ratios",
    "get_index",
    "get_indicators",
    "get_macro",
    "get_manual_kpis",
    "get_ohlcv",
    "get_ownership",
    "get_peers",
    "get_quote",
    "get_risk_report",
    "get_technical_levels",
    "get_technical_setup",
    "get_triggers",
]

IDX_DATA_ROOT = Path(__file__).resolve().parents[2] / "mcp_servers" / "idx_data"

_FSTRING_SQL_RE = re.compile(r"""f["'].*(SELECT|FROM|WHERE)""", re.IGNORECASE)


def _list_tools() -> list[Any]:
    """Every registered tool on the idx-data server, via direct `mcp.list_tools()` (no
    Client, no lifespan, no Settings/Postgres touch -- see module docstring)."""
    return list(anyio.run(mcp.list_tools))


def test_no_forbidden_tool_names() -> None:
    tools = _list_tools()
    names = {t.name for t in tools}
    assert names & FORBIDDEN_TOOL_NAMES == set()


def test_no_forbidden_parameter_names() -> None:
    tools = _list_tools()
    for tool in tools:
        properties = tool.parameters.get("properties", {})
        offending = set(properties) & FORBIDDEN_PARAM_NAMES
        assert not offending, f"{tool.name} has forbidden parameter(s): {offending}"


def test_no_untyped_object_parameters() -> None:
    """A bare `{"type": "object"}` parameter (no `additionalProperties: false`, no non-empty
    `properties`) is the general-query hole DSVC-03 forbids -- an untyped filter dict."""
    tools = _list_tools()
    for tool in tools:
        properties = tool.parameters.get("properties", {})
        for param_name, schema in properties.items():
            if schema.get("type") != "object":
                continue
            has_no_additional = schema.get("additionalProperties") is False
            has_declared_properties = bool(schema.get("properties"))
            assert has_no_additional or has_declared_properties, (
                f"{tool.name}.{param_name} is an untyped object parameter -- "
                "declare additionalProperties: false or a non-empty properties map"
            )


def test_every_tool_returns_an_envelope() -> None:
    tools = _list_tools()
    for tool in tools:
        assert tool.output_schema is not None, f"{tool.name} has no output_schema"
        assert set(tool.output_schema["properties"]) >= {"as_of", "source", "data"}, (
            f"{tool.name}'s output_schema is missing an Envelope key"
        )


def test_no_sql_mutation_or_fstring_in_idx_data() -> None:
    for path in sorted(IDX_DATA_ROOT.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            for token in FORBIDDEN_SQL_TOKENS:
                assert token not in line, f"{path}:{lineno} contains forbidden token {token!r}"
            assert not _FSTRING_SQL_RE.search(line), (
                f"{path}:{lineno} looks like f-string-constructed SQL: {line!r}"
            )


def test_tool_count_is_explicit() -> None:
    tools = _list_tools()
    names = sorted(t.name for t in tools)
    assert names == EXPECTED_TOOL_NAMES
