"""scripts/check_tool_scope.py -- Phase 26 / DELIV-09 (D-03) deployed tool-scope gate.

Asks each DEPLOYED read service (idx-journal-ro, idx-data) for tools/list using the CI list-only
bearer token, diffs the result against policy/mobile-tool-allowlist.yml in both directions,
enforces the `forbidden` write-tool list, and finally proves the CI token cannot CALL a tool.

Exit codes: 0 exact match; 1 drift / empty list / CI token can call; 2 unreachable or
misconfigured (distinct from drift). The token comes from VINN_CI_TOOLSLIST_TOKEN and is never
printed.

Usage:
    VINN_CI_TOOLSLIST_TOKEN=... uv run python scripts/check_tool_scope.py
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
TOKEN_ENV = "VINN_CI_TOOLSLIST_TOKEN"
DEFAULT_SERVICES = ("idx-journal-ro", "idx-data")

Lister = Callable[[str, str], Awaitable[list[str]]]
Caller = Callable[[str, str, str], Awaitable[bool]]


class Unreachable(Exception):
    """Transient: connection error or HTTP 502/503/504. Retried inside the budget."""


def diff_scope(
    actual: list[str] | set[str], allowed: list[str] | set[str], forbidden: list[str] | set[str]
) -> tuple[list[str], list[str], list[str]]:
    a, w, f = set(actual), set(allowed), set(forbidden)
    return sorted(a - w), sorted(w - a), sorted(a & f)


def service_url(name: str, config: dict[str, object]) -> str:
    return f"https://{name}-{config['project_number']}.{config['region']}.run.app/mcp"


def _is_transient(exc: BaseException) -> bool:
    import httpx

    if isinstance(exc, Unreachable | httpx.TransportError | ConnectionError | TimeoutError):
        return True
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if status in (502, 503, 504):
        return True
    cause = exc.__cause__ or exc.__context__
    return cause is not None and cause is not exc and _is_transient(cause)


async def _default_lister(url: str, token: str) -> list[str]:
    from fastmcp import Client
    from fastmcp.client.auth.bearer import BearerAuth

    async with Client(url, auth=BearerAuth(token), timeout=30) as client:
        return [t.name for t in await client.list_tools()]


async def _default_caller(url: str, token: str, tool: str) -> bool:
    """True iff the call SUCCEEDED (which the CI token must never do)."""
    from fastmcp import Client
    from fastmcp.client.auth.bearer import BearerAuth
    from fastmcp.exceptions import ToolError

    async with Client(url, auth=BearerAuth(token), timeout=30) as client:
        try:
            await client.call_tool(tool, {})
        except ToolError:
            return False
        return True


def _retry(fn: Callable[[], Awaitable[object]], budget: float, sleep: Callable[[float], None]):  # type: ignore[no-untyped-def]
    deadline = time.monotonic() + budget
    delay = 2.0
    while True:
        try:
            return asyncio.run(fn())  # type: ignore[arg-type]
        except Exception as exc:  # noqa: BLE001
            if not _is_transient(exc):
                raise
            if time.monotonic() + delay > deadline:
                raise Unreachable(type(exc).__name__) from exc
            sleep(delay)
            delay = min(delay * 2, 20.0)


def _err(title: str, **fields: object) -> None:
    body = " ".join(f"{k}={v}" for k, v in fields.items())
    print(f"::error title={title}::{body}")


def main(
    argv: list[str] | None = None,
    *,
    lister: Lister | None = None,
    caller: Caller | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--service", action="append", dest="services")
    p.add_argument("--allowlist", default=str(REPO_ROOT / "policy/mobile-tool-allowlist.yml"))
    p.add_argument("--config", default=str(REPO_ROOT / "infra/cloud_run.json"))
    p.add_argument("--url-override", action="append", default=[], metavar="NAME=URL")
    p.add_argument("--budget-seconds", type=float, default=90.0)
    args = p.parse_args(argv)

    token = os.environ.get(TOKEN_ENV)
    if not token:
        _err("MISSING CI TOKEN", env=TOKEN_ENV)
        return 2

    policy = yaml.safe_load(Path(args.allowlist).read_text())
    config = json.loads(Path(args.config).read_text())
    forbidden = policy.get("forbidden") or []
    overrides = dict(o.split("=", 1) for o in args.url_override)
    lister = lister or _default_lister
    caller = caller or _default_caller

    rc = 0
    for name in args.services or list(DEFAULT_SERVICES):
        allowed = (policy.get("services") or {}).get(name) or []
        if not allowed:
            _err("MOBILE TOOL SCOPE DRIFT", service=name, problem="empty allowlist")
            rc = max(rc, 1)
            continue
        url = overrides.get(name) or service_url(name, config)
        try:
            actual = _retry(lambda url=url: lister(url, token), args.budget_seconds, sleep)
        except Unreachable as exc:
            _err("SERVICE UNREACHABLE", service=name, reason=exc)
            return 2
        except Exception as exc:  # noqa: BLE001
            _err("SERVICE ERROR", service=name, reason=type(exc).__name__)
            return 2
        if not actual:
            _err("EMPTY TOOL LIST", service=name)
            rc = max(rc, 1)
            continue
        extra, missing, hit = diff_scope(actual, allowed, forbidden)
        if extra or missing or hit:
            _err(
                "MOBILE TOOL SCOPE DRIFT", service=name, extra=extra, missing=missing, forbidden=hit
            )
            rc = max(rc, 1)
            continue
        probe = sorted(allowed)[0]
        try:
            succeeded = _retry(
                lambda url=url, probe=probe: caller(url, token, probe), args.budget_seconds, sleep
            )
        except Unreachable as exc:
            _err("SERVICE UNREACHABLE", service=name, reason=exc)
            return 2
        except Exception as exc:  # noqa: BLE001
            _err("SERVICE ERROR", service=name, reason=type(exc).__name__)
            return 2
        if succeeded:
            _err("CI TOKEN CAN CALL TOOLS", service=name, tool=probe)
            rc = max(rc, 1)
            continue
        print(f"OK {name}: {len(actual)} tools match allowlist; CI token cannot call")
    return rc


if __name__ == "__main__":
    sys.exit(main())
