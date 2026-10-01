"""engine/tests/test_idx_journal_http_backend.py -- JRNL-11, Phase 16 SC #1 (read half).

SC #1 is "no local disk and no local clone": the idx-journal read tools must work against the
GraphQL backend with the process cwd an empty directory and no repository on disk. These tests
swap the backend through `set_backend_factory` onto a `GraphQLBackend` wired to the in-memory
`FakeGitHub`, chdir into an empty directory, point `backends.REPO_ROOT` at a path that does not
exist, and call every read tool through the stdio-constructed FastMCP server (the backend seam,
not the transport, is what is under test). Nothing here touches the network or a credential.

A parity test seeds identical content into a local scratch repo and into the fake and requires
equal payloads from both backends.

16-10 and 16-11 extend this module with the write tools.
"""
from __future__ import annotations

import datetime as dt
import os
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from fastmcp import Client

from engine.config import get_settings
from engine.journal.cas import git
from engine.journal.graphql_backend import GraphQLBackend
from engine.journal.paths import git_blob_sha
from engine.schema.prediction import PredictionRow
from engine.tests.conftest import wire_origin
from engine.tests.fake_github import FakeGitHub
from mcp_servers.idx_journal import backends as backends_module
from mcp_servers.idx_journal.backends import set_backend_factory
from mcp_servers.idx_journal.server import mcp
from mcp_servers.idx_journal.tools.reads import _POLICY_PATHS

REAL_REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).parent / "fixtures" / "position_valid.md"
TOKEN = "test-token"
ARTIFACT_PATH = "analysis/BBCA/2026-09-30/a1.md"
ARTIFACT_BYTES = b"analyst one says hold\n"

BBCA_BYTES = FIXTURE.read_bytes()
CBDK_BYTES = BBCA_BYTES.replace(b"ticker: BBCA", b"ticker: CBDK").replace(
    b"name: Bank Central Asia", b"name: Some Other Co"
)
GOTO_BYTES = b"""---
ticker: GOTO
security_id: 11111111-1111-4111-8111-111111111111
name: GoTo Gojek Tokopedia
sector: Technology
status: WATCHLIST
date_added: 2026-06-01
last_reviewed: 2026-08-01
model_version: human
conviction: 2
horizon_days: 365
watch_priority: LOW
reasons_not_buying: Profitability unproven
invalidators:
  - "Take rate stalls"
---

## Why watching
Platform scale.
"""


def _prediction(ticker: str, *, graded: bool, made_at: dt.date) -> PredictionRow:
    payload: dict[str, Any] = {
        "schema_version": 1,
        "id": str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{ticker}-{graded}")),
        "ticker": ticker,
        "security_id": str(uuid.uuid5(uuid.NAMESPACE_DNS, ticker)),
        "made_at": made_at.isoformat(),
        "rating": "HOLD",
        "conviction": 3,
        "horizon_days": 365,
        "ref_price": 1000.0,
        "thesis_hash": "a" * 40,
        "matures_at": (made_at + dt.timedelta(days=365)).isoformat(),
        "recorded_at": made_at.isoformat(),
        "backdated": False,
        "thesis_hash_commit": "b" * 40,
        "ref_price_source": "test",
    }
    if graded:
        payload.update(
            graded_at=(made_at + dt.timedelta(days=10)).isoformat(),
            outcome_px=1100.0,
            raw_return=10.0,
            bench_return=5.0,
            alpha=5.0,
            hit=True,
        )
    return PredictionRow.model_validate(payload)


def _ledger_bytes() -> bytes:
    rows = [
        _prediction("BBCA", graded=False, made_at=dt.date(2026, 1, 1)),
        _prediction("BBCA", graded=True, made_at=dt.date(2025, 6, 1)),
    ]
    return "".join(r.model_dump_json() + "\n" for r in rows).encode("utf-8")


def _seed() -> dict[str, bytes]:
    files: dict[str, bytes] = {
        "positions/BBCA.md": BBCA_BYTES,
        "positions/CBDK.md": CBDK_BYTES,
        "watchlist/GOTO.md": GOTO_BYTES,
        "ledger/predictions.jsonl": _ledger_bytes(),
        ARTIFACT_PATH: ARTIFACT_BYTES,
    }
    for rel in _POLICY_PATHS.values():
        files[rel] = (REAL_REPO_ROOT / rel).read_bytes()
    return files


def call_tool(tool_name: str, **kwargs: object) -> dict[str, Any]:
    async def _run() -> dict[str, Any]:
        async with Client(mcp) as client:
            result = await client.call_tool(tool_name, kwargs)
            return dict(result.structured_content or {})

    return anyio.run(_run)


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def graphql_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[FakeGitHub]:
    """FakeGitHub seeded with the journal; the idx-journal backend factory returns a
    GraphQLBackend on it; cwd is an empty directory; REPO_ROOT points nowhere."""
    fake = FakeGitHub("Vegant12/fake", _seed(), token=TOKEN)

    def factory() -> GraphQLBackend:
        return GraphQLBackend(
            token=TOKEN,
            repo="Vegant12/fake",
            client=httpx.Client(transport=fake.transport()),
            sleep=lambda _s: None,
            resolve_delay_seconds=0,
        )

    set_backend_factory(factory)
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.chdir(empty)
    monkeypatch.setattr(backends_module, "REPO_ROOT", tmp_path / "does-not-exist")
    try:
        yield fake
    finally:
        set_backend_factory(None)


def test_get_position_cas_tokens_come_from_fake_head(graphql_journal: FakeGitHub) -> None:
    env = call_tool("get_position", ticker="BBCA")

    assert env["data"]["ticker"] == "BBCA"
    assert env["data"]["schema_valid"] is True
    assert env["data"]["cas_head"] == graphql_journal.branch_head
    assert env["data"]["cas_blob"] == git_blob_sha(BBCA_BYTES)
    assert graphql_journal.mutation_count == 0


def test_get_position_missing_ticker_is_gap(graphql_journal: FakeGitHub) -> None:
    env = call_tool("get_position", ticker="ZZZZ")

    assert env["data"] is None
    assert graphql_journal.mutation_count == 0


def test_every_read_tool_works_with_no_disk(graphql_journal: FakeGitHub) -> None:
    positions = call_tool("list_positions")
    assert {r["ticker"] for r in positions["data"]} == {"BBCA", "CBDK"}

    watch = call_tool("list_watchlist")
    assert [r["ticker"] for r in watch["data"]] == ["GOTO"]
    assert watch["data"][0]["schema_valid"] is True

    for name, rel in _POLICY_PATHS.items():
        pol = call_tool("read_policy", name=name)
        assert pol["data"]["path"] == rel
        assert pol["data"]["text"] == (REAL_REPO_ROOT / rel).read_text(encoding="utf-8")
    scale = call_tool("read_policy", name="conviction-scale")
    assert scale["data"]["parsed"] is not None

    preds = call_tool("get_open_predictions")
    assert len(preds["data"]) == 1
    assert preds["data"][0]["graded_at"] is None

    arts = call_tool("read_analysis_artifacts", ticker="BBCA", date="2026-09-30")
    assert arts["data"]["directory_exists"] is True
    assert [a["path"] for a in arts["data"]["artifacts"]] == [ARTIFACT_PATH]
    missing = call_tool("read_analysis_artifacts", ticker="BBCA", date="2026-09-29")
    assert missing["data"]["directory_exists"] is False
    assert missing["data"]["artifacts"] == []

    health = call_tool("journal_health")
    assert health["data"]["backend"] == "graphql"
    assert health["data"]["writable"] is True

    assert os.listdir(".") == []  # no clone, no temp files in cwd
    assert graphql_journal.mutation_count == 0


# ---------------------------------------------------------------------------
# Parity: the same content through the local backend and the GraphQL backend
# ---------------------------------------------------------------------------


@pytest.fixture
def local_journal(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    for rel, data in _seed().items():
        target = scratch_repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    git(scratch_repo, "add", "-A")
    git(scratch_repo, "commit", "-qm", "seed")
    wire_origin(scratch_repo)
    monkeypatch.setattr(backends_module, "REPO_ROOT", scratch_repo)
    set_backend_factory(None)
    return scratch_repo


def _payloads() -> dict[str, Any]:
    return {
        "list_positions": call_tool("list_positions")["data"],
        "list_watchlist": call_tool("list_watchlist")["data"],
        "ips_text": call_tool("read_policy", name="IPS")["data"]["text"],
        "scale": call_tool("read_policy", name="conviction-scale-yml")["data"]["parsed"],
        "open_predictions": call_tool("get_open_predictions")["data"],
        "artifacts": call_tool(
            "read_analysis_artifacts", ticker="BBCA", date="2026-09-30"
        )["data"],
    }


def test_local_and_graphql_payloads_match(local_journal: Path) -> None:
    local = _payloads()

    fake = FakeGitHub("Vegant12/fake", _seed(), token=TOKEN)
    set_backend_factory(
        lambda: GraphQLBackend(
            token=TOKEN,
            repo="Vegant12/fake",
            client=httpx.Client(transport=fake.transport()),
            sleep=lambda _s: None,
            resolve_delay_seconds=0,
        )
    )
    try:
        remote = _payloads()
    finally:
        set_backend_factory(None)

    assert remote == local
    assert fake.mutation_count == 0
