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
import json
import os
import re
import uuid
from collections.abc import Callable, Generator
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from engine.config import get_settings
from engine.journal.cas import git
from engine.journal.graphql_backend import GraphQLBackend
from engine.journal.paths import git_blob_sha
from engine.schema.prediction import PredictionRow
from engine.tests.conftest import wire_origin
from engine.tests.fake_github import FakeGitHub
from engine.tests.test_write_analysis_artifact import _a2, _r3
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



# ---------------------------------------------------------------------------
# 16-10: commit_decision as ONE mutation (JRNL-12) and the idempotency token (JRNL-11)
# ---------------------------------------------------------------------------

MADE_AT = "2026-09-30"


def _decision_params(head: str, blob: str, **overrides: object) -> dict[str, object]:
    params: dict[str, object] = {
        "ticker": "BBCA",
        "rating": "SELL",
        "conviction": 4,
        "reason": "T_STOP breached, thesis broken on CASA erosion.",
        "horizon_days": 180,
        "ref_price": 8100.0,
        "ref_price_source": "test",
        "expected_head": head,
        "expected_blob": blob,
        "made_at": MADE_AT,
    }
    params.update(overrides)
    return params


def _install_fake(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    files: dict[str, bytes],
) -> FakeGitHub:
    fake = FakeGitHub("Vegant12/fake", files, token=TOKEN)
    set_backend_factory(
        lambda: GraphQLBackend(
            token=TOKEN,
            repo="Vegant12/fake",
            client=httpx.Client(transport=fake.transport()),
            sleep=lambda _s: None,
            resolve_delay_seconds=0,
        )
    )
    empty = tmp_path / "empty"
    empty.mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(empty)
    monkeypatch.setattr(backends_module, "REPO_ROOT", tmp_path / "does-not-exist")
    return fake


@pytest.fixture
def install_fake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Callable[[dict[str, bytes]], FakeGitHub]]:
    def _install(files: dict[str, bytes]) -> FakeGitHub:
        return _install_fake(tmp_path, monkeypatch, files)

    try:
        yield _install
    finally:
        set_backend_factory(None)


def _ledger_ids(fake: FakeGitHub) -> list[str]:
    text = fake.commits[fake.branch_head].tree["ledger/predictions.jsonl"].decode("utf-8")
    return [json.loads(line)["id"] for line in text.splitlines()]


def test_commit_decision_single_mutation(
    install_fake: Callable[[dict[str, bytes]], FakeGitHub],
) -> None:
    fake = install_fake(_seed())
    parent = fake.branch_head
    env = call_tool(
        "commit_decision",
        params=_decision_params(parent, git_blob_sha(BBCA_BYTES)),
    )
    data = env["data"]

    assert fake.mutation_count == 1
    new = fake.commits[fake.branch_head]
    assert new.parent == parent
    old_tree = fake.commits[parent].tree
    changed = {p for p in set(new.tree) | set(old_tree) if new.tree.get(p) != old_tree.get(p)}
    assert changed == {"positions/BBCA.md", "ledger/predictions.jsonl"}

    ids = _ledger_ids(fake)
    assert len(ids) == 3 and ids.count(data["prediction_id"]) == 1
    thesis = new.tree["positions/BBCA.md"].decode("utf-8")
    assert "| DECISION |" in thesis
    assert "rating: SELL" in thesis and "conviction: 4" in thesis
    assert re.search(r"\[idem:[0-9a-f-]{36}\]$", new.message.splitlines()[0])
    assert "Journal-Tool: commit_decision" in new.message
    assert data["new_cas_head"] == fake.branch_head
    assert data["new_cas_blob"] == git_blob_sha(new.tree["positions/BBCA.md"])
    assert data["pushed"] is True and data["note"] is None


def _case_stale_blob(files: dict[str, bytes]) -> dict[str, object]:
    return {"expected_blob": "b" * 40}


def _case_not_holding(files: dict[str, bytes]) -> dict[str, object]:
    files["positions/BBCA.md"] = BBCA_BYTES.replace(b"status: HOLDING", b"status: SOLD")
    return {}


def _case_invalid_merge(files: dict[str, bytes]) -> dict[str, object]:
    return {"stop": 9000.0}  # fixture buy_zone is [8900, 9350]


def _case_malformed_ledger(files: dict[str, bytes]) -> dict[str, object]:
    files["ledger/predictions.jsonl"] = b"this is not json\n"
    return {}


def _case_no_event_log(files: dict[str, bytes]) -> dict[str, object]:
    files["positions/BBCA.md"] = BBCA_BYTES.replace(b"## Event log", b"## Something Else")
    return {}


@pytest.mark.parametrize(
    "case",
    [
        _case_stale_blob,
        _case_not_holding,
        _case_invalid_merge,
        _case_malformed_ledger,
        _case_no_event_log,
    ],
    ids=lambda f: f.__name__.removeprefix("_case_"),
)
def test_commit_decision_failures_leave_zero_commits(
    install_fake: Callable[[dict[str, bytes]], FakeGitHub],
    case: Callable[[dict[str, bytes]], dict[str, object]],
) -> None:
    files = _seed()
    overrides = case(files)
    fake = install_fake(files)
    head_before = fake.branch_head
    blob = git_blob_sha(files["positions/BBCA.md"])
    params = _decision_params(head_before, blob)
    params.update(overrides)

    with pytest.raises(ToolError):
        call_tool("commit_decision", params=params)

    assert fake.mutation_count == 0
    assert fake.branch_head == head_before


def test_commit_decision_lost_response_is_idempotent(
    install_fake: Callable[[dict[str, bytes]], FakeGitHub],
) -> None:
    fake = install_fake(_seed())
    fake.drop_next_mutation_response = True
    env = call_tool(
        "commit_decision",
        params=_decision_params(fake.branch_head, git_blob_sha(BBCA_BYTES)),
    )
    data = env["data"]

    assert data["committed"] is True
    assert fake.mutation_count == 1
    assert _ledger_ids(fake).count(data["prediction_id"]) == 1


def test_update_position_and_append_event_chain_on_graphql(
    install_fake: Callable[[dict[str, bytes]], FakeGitHub],
) -> None:
    fake = install_fake(_seed())
    env = call_tool(
        "update_position",
        ticker="BBCA",
        patch={"stop": 8300.0},
        reason="Tightening stop.",
        expected_head=fake.branch_head,
        expected_blob=git_blob_sha(BBCA_BYTES),
    )
    data = env["data"]
    assert data["committed"] is True and fake.mutation_count == 1
    assert re.search(r"\[idem:[0-9a-f-]{36}\]$", fake.history_messages()[0].splitlines()[0])

    env2 = call_tool(
        "append_event",
        ticker="BBCA",
        date="2026-09-30",
        event_type="REVIEW",
        note="Chained from returned tokens.",
        expected_head=data["new_cas_head"],
        expected_blob=data["new_cas_blob"],
    )
    assert env2["data"]["committed"] is True and fake.mutation_count == 2


def test_commit_decision_render_parity(
    local_journal: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    head = git(local_journal, "rev-parse", "HEAD").strip()
    call_tool("commit_decision", params=_decision_params(head, git_blob_sha(BBCA_BYTES)))
    local_thesis = (local_journal / "positions" / "BBCA.md").read_bytes()
    assert git(local_journal, "show", "--name-only", "--format=", "HEAD").split() == [
        "ledger/predictions.jsonl",
        "positions/BBCA.md",
    ]

    fake = _install_fake(tmp_path / "gql", monkeypatch, _seed())
    try:
        call_tool(
            "commit_decision",
            params=_decision_params(fake.branch_head, git_blob_sha(BBCA_BYTES)),
        )
    finally:
        set_backend_factory(None)
    assert fake.commits[fake.branch_head].tree["positions/BBCA.md"] == local_thesis


# ---------------------------------------------------------------------------
# 16-11: write_analysis_artifact on the backend (CAS retry, exhaustion) and SC #1 for all
# four write tools
# ---------------------------------------------------------------------------

IDEM_HEADLINE = re.compile(r"\[idem:([0-9a-f-]{36})\]$")


class _ConflictingBackend(GraphQLBackend):
    """A GraphQLBackend whose commit first lets another writer advance main `remaining_conflicts`
    times, so the real head check rejects the attempt with a genuine CASConflict."""

    remaining_conflicts = 0
    fake: FakeGitHub

    def commit(  # type: ignore[no-untyped-def]
        self, changes, *, expected_head, message, restore_on_rollback=False
    ):
        cls = type(self)
        if cls.remaining_conflicts > 0:
            cls.remaining_conflicts -= 1
            cls.fake.push_external({"unrelated/file.txt": b"x"}, "external writer")
        return super().commit(
            changes,
            expected_head=expected_head,
            message=message,
            restore_on_rollback=restore_on_rollback,
        )


def _install_conflicting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, conflicts: int
) -> FakeGitHub:
    fake = FakeGitHub("Vegant12/fake", _seed(), token=TOKEN)
    _ConflictingBackend.remaining_conflicts = conflicts
    _ConflictingBackend.fake = fake
    set_backend_factory(
        lambda: _ConflictingBackend(
            token=TOKEN,
            repo="Vegant12/fake",
            client=httpx.Client(transport=fake.transport()),
            sleep=lambda _s: None,
            resolve_delay_seconds=0,
        )
    )
    empty = tmp_path / "empty"
    empty.mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(empty)
    monkeypatch.setattr(backends_module, "REPO_ROOT", tmp_path / "does-not-exist")
    return fake


def _mutation_attempts(fake: FakeGitHub) -> int:
    return sum(
        1 for body in fake.request_bodies if "createCommitOnBranch" in str(body.get("query"))
    )


def test_write_analysis_artifact_retries_cas_conflict_with_same_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _install_conflicting(tmp_path, monkeypatch, conflicts=1)
    try:
        env = call_tool("write_analysis_artifact", artifact=_a2(date="2026-09-29"))
    finally:
        set_backend_factory(None)

    assert env["data"]["committed"] is True
    assert env["data"]["pushed"] is True
    assert fake.mutation_count == 1
    tokens = [
        m.group(1)
        for msg in fake.history_messages()
        if (m := IDEM_HEADLINE.search(msg.splitlines()[0]))
    ]
    assert len(tokens) == 1  # the token appears in history exactly once
    assert "analysis/BBCA/2026-09-29/a2.md" in fake.commits[fake.branch_head].tree


def test_write_analysis_artifact_conflict_exhaustion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _install_conflicting(tmp_path, monkeypatch, conflicts=99)
    try:
        with pytest.raises(ToolError, match="CASConflict"):
            call_tool("write_analysis_artifact", artifact=_a2(date="2026-09-29"))
    finally:
        set_backend_factory(None)

    assert fake.mutation_count == 0
    assert _ConflictingBackend.remaining_conflicts == 99 - get_settings().journal_cas_max_attempts
    assert "analysis/BBCA/2026-09-29/a2.md" not in fake.commits[fake.branch_head].tree


def test_write_analysis_artifact_graphql_semantics(
    install_fake: Callable[[dict[str, bytes]], FakeGitHub],
) -> None:
    fake = install_fake(_seed())
    art = _a2(date="2026-09-29")
    data = call_tool("write_analysis_artifact", artifact=art)["data"]
    assert data["committed"] is True and data["overwrote"] is False
    assert data["citations_resolved"] == 0
    assert re.fullmatch(
        r"journal\(PIPE-18\): BBCA A2 analysis 2026-09-29 \[idem:[0-9a-f-]{36}\]",
        fake.history_messages()[0].splitlines()[0],
    )

    again = call_tool("write_analysis_artifact", artifact=art)["data"]
    assert again["committed"] is False
    assert "no_change: the artifact is byte-identical to what is on disk" in again["note"]
    assert fake.mutation_count == 1

    changed = call_tool(
        "write_analysis_artifact",
        artifact=_a2(date="2026-09-29", narrative="Close printed 8,050, unchanged week on week."),
    )["data"]
    assert changed["committed"] is True and changed["overwrote"] is True
    assert fake.mutation_count == 2


def test_write_analysis_artifact_r3_rejects_unparseable_committed_sibling(
    install_fake: Callable[[dict[str, bytes]], FakeGitHub],
) -> None:
    files = _seed()
    files["analysis/BBCA/2026-09-30/a1.md"] = b"not an artifact\n"
    fake = install_fake(files)
    with pytest.raises(ToolError, match="sibling artifact a1.md is unparseable"):
        call_tool("write_analysis_artifact", artifact=_r3(date="2026-09-30"))
    assert fake.mutation_count == 0


def test_all_write_tools_without_disk(
    install_fake: Callable[[dict[str, bytes]], FakeGitHub],
) -> None:
    fake = install_fake(_seed())
    assert os.listdir(".") == []

    upd = call_tool(
        "update_position",
        ticker="BBCA",
        patch={"stop": 8300.0},
        reason="Tightening stop.",
        expected_head=fake.branch_head,
        expected_blob=git_blob_sha(BBCA_BYTES),
    )["data"]
    ev = call_tool(
        "append_event",
        ticker="BBCA",
        date="2026-09-29",
        event_type="REVIEW",
        note="Chained from returned tokens.",
        expected_head=upd["new_cas_head"],
        expected_blob=upd["new_cas_blob"],
    )["data"]
    call_tool("commit_decision", params=_decision_params(ev["new_cas_head"], ev["new_cas_blob"]))
    a2 = call_tool("write_analysis_artifact", artifact=_a2(date="2026-09-29"))["data"]
    assert a2["committed"] is True
    r3 = call_tool(
        "write_analysis_artifact",
        artifact=_r3(
            date="2026-09-29",
            sources=["analysis/BBCA/2026-09-29/a2.md"],
            citations=[{"agent_id": "A2", "label": "close", "value": "8,050"}],
        ),
    )["data"]
    assert r3["committed"] is True and r3["citations_resolved"] == 1

    assert os.listdir(".") == []
    assert fake.mutation_count == 5
    headlines = [m.splitlines()[0] for m in fake.history_messages()[:5]]
    tokens = {IDEM_HEADLINE.search(h).group(1) for h in headlines if IDEM_HEADLINE.search(h)}  # type: ignore[union-attr]
    assert len(tokens) == 5
