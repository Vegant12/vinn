"""mcp_servers/idx_journal_ro/server.py -- the READ-ONLY journal MCP service (Phase 26, D-01).

A third Cloud Run service, separate from idx-journal. The enforcement is ABSENCE: this module
registers only the journal read tools, so the write tools (update_position, append_event,
write_analysis_artifact, commit_decision, write_lessons) do not exist here at all. There is no
filter or deny-list that could be mis-edited. The GitHub PAT supplied at deploy time must also
be a read-only fine-grained token (Contents: read) as defence in depth; that is an operator
step verified in the deploy plan (26-07), and tool absence is the primary control.

Transport, auth and middleware match idx-journal (stdio default; http = GitHubProvider plus
operator_only), with ci_gate=True so the CI list-only token can enumerate tools (D-03/D-04)
but never call them. Startup fails closed under http when settings are missing.

CRITICAL: never print() anywhere in this package -- stdout is the JSON-RPC protocol stream.
"""
from __future__ import annotations

from pathlib import Path

from fastmcp import FastMCP

from mcp_servers._common.auth import build_auth, build_middleware, serve, transport_from_env

REPO_ROOT = Path(__file__).resolve().parents[2]

_SERVICE = "idx-journal-ro"

_INSTRUCTIONS = (
    "Read-only VINN research journal. Use get_position / list_positions / list_watchlist for "
    "thesis and position questions, read_policy for IPS and policy files, get_open_predictions "
    "for the rated-call ledger, read_analysis_artifacts for stored analyst output, get_lessons "
    "for post-mortem lessons, and journal_health for backend status. This service cannot "
    "modify anything."
)

_TRANSPORT = transport_from_env()
if _TRANSPORT == "http":
    from engine.config import get_settings
    from mcp_servers.idx_journal.backends import validate_http_settings

    # Presence check only; that the PAT is read-only is verified by the operator at deploy.
    validate_http_settings(get_settings())

mcp = FastMCP(
    _SERVICE,
    instructions=_INSTRUCTIONS,
    auth=build_auth(_TRANSPORT, service_label=_SERVICE, ci_gate=True),
    middleware=build_middleware(_TRANSPORT, service_label=_SERVICE, ci_gate=True),
)


def _register_all() -> None:
    from mcp_servers.idx_journal.tools import reads

    reads.register(mcp)


_register_all()


if __name__ == "__main__":
    serve(mcp, _TRANSPORT)
