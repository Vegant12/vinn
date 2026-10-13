"""Generate policy/mobile-tool-allowlist.yml from the tools the servers actually register.

The file is the reviewed source of truth for tools exposed to Claude mobile/desktop (D-02).
CI compares the DEPLOYED services against it (D-03). A change requires a reviewed commit.

Regenerate with: uv run python scripts/gen_tool_allowlist.py --write
Verify with:     uv run python scripts/gen_tool_allowlist.py --check

Offline: lists tools on the server objects (no lifespan, no database, no network).
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

ALLOWLIST_PATH = REPO_ROOT / "policy" / "mobile-tool-allowlist.yml"

HEADER = """\
# Reviewed source of truth for the MCP tools exposed to Claude mobile/desktop (Phase 26, D-02).
# CI compares the DEPLOYED services' tools/list against this file (D-03); a deployed tool that is
# not listed under its service, or any tool under `forbidden`, fails the gate.
# Change requires a reviewed commit. Do not hand-edit: regenerate with
#   uv run python scripts/gen_tool_allowlist.py --write
# `forbidden` is the write-tool set (writes.register) that must never reach a phone-facing service.
"""


def _list_names(server: object) -> list[str]:
    tools = asyncio.run(server.list_tools())  # type: ignore[attr-defined]
    return sorted(t.name for t in tools)


def journal_ro_tools() -> list[str]:
    from mcp_servers.idx_journal_ro.server import mcp

    return _list_names(mcp)


def idx_data_tools() -> list[str]:
    from mcp_servers.idx_data.server import mcp

    return _list_names(mcp)


def write_tools() -> list[str]:
    from fastmcp import FastMCP

    from mcp_servers.idx_journal.tools import writes

    throwaway = FastMCP("allowlist-writes-probe")
    writes.register(throwaway)
    return _list_names(throwaway)


def build_content() -> str:
    lines = [HEADER.rstrip("\n"), "services:"]
    for service, names in (
        ("idx-journal-ro", journal_ro_tools()),
        ("idx-data", idx_data_tools()),
    ):
        lines.append(f"  {service}:")
        lines.extend(f"    - {n}" for n in names)
    lines.append("forbidden:")
    lines.extend(f"  - {n}" for n in write_tools())
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true", help="write the file (default)")
    group.add_argument("--check", action="store_true", help="exit 1 if the file has drifted")
    args = parser.parse_args(argv)

    content = build_content()
    if args.check:
        current = ALLOWLIST_PATH.read_text() if ALLOWLIST_PATH.exists() else ""
        if current != content:
            sys.stderr.write(
                "policy/mobile-tool-allowlist.yml has drifted from the registered tools; "
                "regenerate with scripts/gen_tool_allowlist.py --write\n"
            )
            return 1
        return 0
    ALLOWLIST_PATH.write_text(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
