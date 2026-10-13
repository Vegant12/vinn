"""engine/tests/test_check_tool_scope.py -- Phase 26 / DELIV-09 gate proof.

The gate must fail on each drift class, including a write tool added to the real ro server
(mutation test), and must report an unreachable service distinctly (exit 2).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "check_tool_scope", REPO / "scripts/check_tool_scope.py"
)
assert _spec and _spec.loader
cts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cts)

SECRET = "super-secret-ci-token-value"
POLICY = yaml.safe_load((REPO / "policy/mobile-tool-allowlist.yml").read_text())
RO = list(POLICY["services"]["idx-journal-ro"])


@pytest.fixture(autouse=True)
def _token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(cts.TOKEN_ENV, SECRET)


def _run(
    tools: list[str],
    *,
    can_call: bool = False,
    capsys: Any = None,
    extra_args: list[str] | None = None,
) -> int:
    async def lister(url: str, token: str) -> list[str]:
        return list(tools)

    async def caller(url: str, token: str, tool: str) -> bool:
        return can_call

    return cts.main(
        ["--service", "idx-journal-ro", *(extra_args or [])],
        lister=lister,
        caller=caller,
        sleep=lambda s: None,
    )


def test_equal_passes(capsys: Any) -> None:
    assert _run(RO) == 0
    assert SECRET not in capsys.readouterr().out


def test_extra_tool_fails(capsys: Any) -> None:
    assert _run([*RO, "surprise_tool"]) == 1
    out = capsys.readouterr().out
    assert "MOBILE TOOL SCOPE DRIFT" in out and "surprise_tool" in out


def test_missing_tool_fails(capsys: Any) -> None:
    assert _run(RO[1:]) == 1
    assert RO[0] in capsys.readouterr().out


def test_empty_list_fails(capsys: Any) -> None:
    assert _run([]) == 1
    assert "EMPTY TOOL LIST" in capsys.readouterr().out


def test_forbidden_hit_fails(capsys: Any) -> None:
    assert _run([*RO, "write_lessons"]) == 1
    assert "forbidden=['write_lessons']" in capsys.readouterr().out


def test_ci_can_call_fails(capsys: Any) -> None:
    assert _run(RO, can_call=True) == 1
    assert "CI TOKEN CAN CALL TOOLS" in capsys.readouterr().out


def test_unreachable_exit_2(capsys: Any) -> None:
    async def lister(url: str, token: str) -> list[str]:
        raise cts.Unreachable("ConnectError")

    rc = cts.main(
        ["--service", "idx-journal-ro", "--budget-seconds", "0"],
        lister=lister,
        sleep=lambda s: None,
    )
    assert rc == 2
    assert "SERVICE UNREACHABLE" in capsys.readouterr().out


def test_cold_start_retry_then_success() -> None:
    calls = {"n": 0}

    async def lister(url: str, token: str) -> list[str]:
        calls["n"] += 1
        if calls["n"] < 3:
            raise cts.Unreachable("503")
        return list(RO)

    async def caller(url: str, token: str, tool: str) -> bool:
        return False

    rc = cts.main(
        ["--service", "idx-journal-ro"], lister=lister, caller=caller, sleep=lambda s: None
    )
    assert rc == 0 and calls["n"] == 3


def test_token_unset_exit_2_without_value(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    monkeypatch.delenv(cts.TOKEN_ENV)
    assert _run(RO) == 2
    out = capsys.readouterr().out
    assert cts.TOKEN_ENV in out and SECRET not in out


def test_diff_scope_pure() -> None:
    assert cts.diff_scope(["a", "x"], ["a", "b"], ["x"]) == (["x"], ["b"], ["x"])


# --- mutation test against the REAL ro registrations, through a real in-process client ---------


def _real_scope_run(mutate: Any) -> tuple[int, str]:
    import hashlib

    from fastmcp import Client, FastMCP
    from fastmcp.exceptions import ToolError
    from fastmcp.server.auth.auth import AccessToken
    from mcp.server.auth.middleware.auth_context import auth_context_var
    from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser

    from mcp_servers._common.auth import operator_only
    from mcp_servers._common.ci_token import CI_CLIENT_ID, ToolScopeMiddleware
    from mcp_servers.idx_journal.tools import reads

    hashlib.sha256  # noqa: B018 - keep import list honest
    server = FastMCP(
        "ro-copy", middleware=[ToolScopeMiddleware(auth=operator_only(frozenset({"1"})))]
    )
    reads.register(server)
    mutate(server)
    ci = AccessToken(
        token=SECRET, client_id=CI_CLIENT_ID, scopes=[], expires_at=None, claims={"ci": True}
    )

    async def lister(url: str, token: str) -> list[str]:
        reset = auth_context_var.set(AuthenticatedUser(ci))
        try:
            async with Client(server) as c:
                return [t.name for t in await c.list_tools()]
        finally:
            auth_context_var.reset(reset)

    async def caller(url: str, token: str, tool: str) -> bool:
        reset = auth_context_var.set(AuthenticatedUser(ci))
        try:
            async with Client(server) as c:
                try:
                    await c.call_tool(tool, {})
                except ToolError:
                    return False
                return True
        finally:
            auth_context_var.reset(reset)

    rc = cts.main(
        ["--service", "idx-journal-ro"], lister=lister, caller=caller, sleep=lambda s: None
    )
    return rc, ""


def test_mutation_unmodified_real_server_passes() -> None:
    rc, _ = _real_scope_run(lambda s: None)
    assert rc == 0


def test_mutation_added_write_tool_is_caught(capsys: Any) -> None:
    def add(server: Any) -> None:
        @server.tool
        def commit_decision() -> str:
            return "x"

    rc, _ = _real_scope_run(add)
    out = capsys.readouterr().out
    assert rc == 1
    assert "commit_decision" in out and "MOBILE TOOL SCOPE DRIFT" in out


def test_mutation_removed_tool_is_reported(capsys: Any) -> None:
    rc, _ = _real_scope_run(lambda s: s.local_provider.remove_tool("get_lessons"))
    out = capsys.readouterr().out
    assert rc == 1 and "get_lessons" in out
