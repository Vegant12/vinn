"""engine/tests/test_commit_decision.py -- JRNL-04 atomicity, JRNL-06 subject format, INT-02
both-stores proof.

Covers 08-08-PLAN.md Tasks 1 and 2: `CommitDecisionParams`, `_build_transaction` (the pure,
in-memory half, tested directly with no lock and no commit) and `commit_decision` (the MCP tool,
tested through a real scratch git repo with a real `origin` remote -- no mocking of git, the
lock, or the filesystem).

FastMCP wraps every exception a tool raises into `fastmcp.exceptions.ToolError` at the Client
boundary (documented and verified in test_idx_journal_writes.py); `pytest.raises(ToolError)` is
the uniform assertion for every refusal path reached through `call_tool` below.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Generator
from pathlib import Path
from uuid import UUID, uuid4

import anyio
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from engine.checks import event_log, ledger_coverage
from engine.config import get_settings
from engine.journal.cas import git, read_cas_token
from engine.ledger.store import append_prediction, open_predictions, read_predictions
from engine.schema.prediction import PredictionRow
from mcp_servers.idx_journal.server import mcp
from mcp_servers.idx_journal.tools import writes as writes_module
from mcp_servers.idx_journal.tools.writes import CommitDecisionParams, _build_transaction

FIXTURE = Path(__file__).parent / "fixtures" / "position_valid.md"
REL_PATH = "positions/BBCA.md"
SECURITY_ID = UUID("4c9c9f4e-8b2a-4e11-9c7a-1f3a5d6e7b01")


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """write_with_cas/journal_lock fall back to get_settings() for the unset timeout/
    max_attempts this module doesn't override. Same stub as test_idx_journal_writes.py."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _seed(repo: Path) -> None:
    dest = repo / REL_PATH
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(FIXTURE.read_bytes())
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "seed BBCA")


@pytest.fixture
def journal_repo(
    scratch_repo: Path, scratch_remote: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Path]:
    _seed(scratch_repo)
    git(scratch_repo, "remote", "add", "origin", str(scratch_remote))
    git(scratch_repo, "push", "-q", "origin", "main")

    monkeypatch.setattr(writes_module, "REPO_ROOT", scratch_repo)
    yield scratch_repo


def _tokens(repo: Path) -> tuple[str, str]:
    return read_cas_token(repo, REL_PATH)


def call_tool(tool_name: str, **kwargs: object) -> dict[str, object]:
    async def _run() -> dict[str, object]:
        async with Client(mcp) as client:
            result = await client.call_tool(tool_name, kwargs)
            return dict(result.structured_content or {})

    return anyio.run(_run)


def _list_tool_names() -> list[str]:
    tools = anyio.run(mcp.list_tools)
    return sorted(t.name for t in tools)


# ---------------------------------------------------------------------------
# Helpers for building params dicts
# ---------------------------------------------------------------------------


def _raw_kwargs(**overrides: object) -> dict[str, object]:
    """No repo involved -- pure Pydantic-level construction, dummy but well-formed CAS hashes."""
    base: dict[str, object] = {
        "ticker": "BBCA",
        "rating": "SELL",
        "conviction": 4,
        "reason": "T_STOP breached, thesis broken on CASA erosion.",
        "horizon_days": 180,
        "ref_price": 8100.0,
        "ref_price_source": "test",
        "expected_head": "a" * 40,
        "expected_blob": "b" * 40,
    }
    base.update(overrides)
    return base


def _decision_kwargs(repo: Path, **overrides: object) -> dict[str, object]:
    """Real CAS tokens read from `repo` -- for _build_transaction and commit_decision calls."""
    head, blob = _tokens(repo)
    base = _raw_kwargs(expected_head=head, expected_blob=blob)
    base.update(overrides)
    return base


def _seed_open_prediction(repo: Path) -> PredictionRow:
    row = PredictionRow(
        schema_version=1,
        id=uuid4(),
        ticker="BBCA",
        security_id=SECURITY_ID,
        made_at=dt.date(2026, 1, 1),
        rating="BUY",
        conviction=3,
        horizon_days=365,
        ref_price=8000.0,
        fair_value=None,
        stop=None,
        targets=[],
        thesis_hash="0" * 40,
        matures_at=dt.date(2027, 1, 1),
        recorded_at=dt.date(2026, 1, 1),
        backdated=False,
        thesis_hash_commit="0" * 40,
        ref_price_source="test",
        note=None,
    )
    append_prediction(repo / "ledger" / "predictions.jsonl", row)
    return row


# ---------------------------------------------------------------------------
# Task 1: CommitDecisionParams -- pure Pydantic validation, no repo
# ---------------------------------------------------------------------------


def test_empty_reason_raises() -> None:
    with pytest.raises(ValidationError):
        CommitDecisionParams.model_validate(_raw_kwargs(reason=""))


def test_missing_reason_raises() -> None:
    kwargs = _raw_kwargs()
    del kwargs["reason"]
    with pytest.raises(ValidationError):
        CommitDecisionParams.model_validate(kwargs)


def test_whitespace_only_reason_raises() -> None:
    with pytest.raises(ValidationError):
        CommitDecisionParams.model_validate(_raw_kwargs(reason="   "))


def test_conviction_above_max_raises() -> None:
    with pytest.raises(ValidationError):
        CommitDecisionParams.model_validate(_raw_kwargs(conviction=6))


def test_conviction_below_min_raises() -> None:
    with pytest.raises(ValidationError):
        CommitDecisionParams.model_validate(_raw_kwargs(conviction=0))


def test_ref_price_zero_raises() -> None:
    with pytest.raises(ValidationError):
        CommitDecisionParams.model_validate(_raw_kwargs(ref_price=0))


def test_targets_descending_raises() -> None:
    with pytest.raises(ValidationError):
        CommitDecisionParams.model_validate(_raw_kwargs(targets=[9000.0, 8000.0]))


def test_fv_method_without_fair_value_raises() -> None:
    with pytest.raises(ValidationError):
        CommitDecisionParams.model_validate(_raw_kwargs(fv_method="DDM"))


# ---------------------------------------------------------------------------
# Task 1: _build_transaction -- the pure, in-memory half. No lock, no commit.
# ---------------------------------------------------------------------------


def test_build_transaction_thesis_hash_is_pre_edit_head_and_blob(journal_repo: Path) -> None:
    head_before, blob_before = _tokens(journal_repo)
    params = CommitDecisionParams.model_validate(_decision_kwargs(journal_repo))
    row, _merged, _event_row, _warnings = _build_transaction(journal_repo, params)
    assert row.thesis_hash == blob_before
    assert row.thesis_hash_commit == head_before


def test_build_transaction_matures_at_and_backdated_coherent(journal_repo: Path) -> None:
    params = CommitDecisionParams.model_validate(_decision_kwargs(journal_repo))
    row, _merged, _event_row, _warnings = _build_transaction(journal_repo, params)
    assert row.matures_at == row.made_at + dt.timedelta(days=params.horizon_days)
    assert row.backdated == (row.made_at < row.recorded_at)


def test_build_transaction_made_at_defaults_to_today(journal_repo: Path) -> None:
    params = CommitDecisionParams.model_validate(_decision_kwargs(journal_repo))
    row, _merged, _event_row, _warnings = _build_transaction(journal_repo, params)
    assert row.made_at == row.recorded_at
    assert row.backdated is False


def test_build_transaction_past_made_at_sets_backdated_true(journal_repo: Path) -> None:
    # Must still be >= the fixture's first_covered (2025-11-02) or PositionAdapter's
    # last_reviewed-precedes-first_covered check refuses the merge -- a separate, correct rule.
    past = dt.date(2026, 1, 1)
    params = CommitDecisionParams.model_validate(_decision_kwargs(journal_repo, made_at=past))
    row, _merged, _event_row, _warnings = _build_transaction(journal_repo, params)
    assert row.made_at == past
    assert row.backdated is True


def test_build_transaction_security_id_from_frontmatter(journal_repo: Path) -> None:
    params = CommitDecisionParams.model_validate(_decision_kwargs(journal_repo))
    row, _merged, _event_row, _warnings = _build_transaction(journal_repo, params)
    assert row.security_id == SECURITY_ID


def test_build_transaction_invalid_merge_raises_before_returning(journal_repo: Path) -> None:
    # Fixture's buy_zone is [8900, 9350]; a stop >= 8900 violates "stop below buy_zone[0]".
    params = CommitDecisionParams.model_validate(_decision_kwargs(journal_repo, stop=9000.0))
    with pytest.raises(ToolError):
        _build_transaction(journal_repo, params)


def test_build_transaction_stacked_open_prediction_warns_not_refuses(
    journal_repo: Path,
) -> None:
    existing = _seed_open_prediction(journal_repo)
    params = CommitDecisionParams.model_validate(_decision_kwargs(journal_repo))
    row, _merged, _event_row, warnings = _build_transaction(journal_repo, params)
    assert row is not None  # not refused
    assert any("open prediction" in w for w in warnings)
    assert any(str(existing.id) in w for w in warnings)


def test_build_transaction_unchanged_rating_conviction_warns(journal_repo: Path) -> None:
    params = CommitDecisionParams.model_validate(
        _decision_kwargs(journal_repo, rating="BUY", conviction=3)
    )
    _row, _merged, _event_row, warnings = _build_transaction(journal_repo, params)
    assert any("unchanged" in w for w in warnings)


def test_build_transaction_sold_position_refused(journal_repo: Path) -> None:
    path = journal_repo / REL_PATH
    text = path.read_text(encoding="utf-8").replace("status: HOLDING", "status: SOLD")
    path.write_text(text, encoding="utf-8", newline="\n")
    git(journal_repo, "add", "-A")
    git(journal_repo, "commit", "-qm", "mark BBCA sold")

    params = CommitDecisionParams.model_validate(_decision_kwargs(journal_repo))
    with pytest.raises(ToolError) as excinfo:
        _build_transaction(journal_repo, params)
    assert "HOLDING" in str(excinfo.value)


def test_build_transaction_missing_rating_field_raises_tool_error(journal_repo: Path) -> None:
    """WR-03 regression: a position file missing `rating` (or `conviction`/`security_id`)
    must surface as a typed ToolError, not a bare KeyError -- consistent with every other
    refusal path in this module."""
    path = journal_repo / REL_PATH
    text = path.read_text(encoding="utf-8").replace("rating: BUY\n", "")
    path.write_text(text, encoding="utf-8", newline="\n")
    git(journal_repo, "add", "-A")
    git(journal_repo, "commit", "-qm", "corrupt BBCA: remove rating field")

    params = CommitDecisionParams.model_validate(_decision_kwargs(journal_repo))
    with pytest.raises(ToolError) as excinfo:
        _build_transaction(journal_repo, params)
    assert "rating" in str(excinfo.value)


# ---------------------------------------------------------------------------
# Task 2: commit_decision -- registration
# ---------------------------------------------------------------------------


def test_exactly_eleven_tools_registered() -> None:
    # Renamed from test_exactly_ten_tools_registered when plan 09-08 registered an eleventh
    # tool (write_analysis_artifact) on this same shared FastMCP server -- unavoidable, correct
    # consequence of that plan's job, not a regression here.
    assert _list_tool_names() == [
        "append_event",
        "commit_decision",
        "get_open_predictions",
        "get_position",
        "journal_health",
        "list_positions",
        "list_watchlist",
        "read_analysis_artifacts",
        "read_policy",
        "update_position",
        "write_analysis_artifact",
    ]


# ---------------------------------------------------------------------------
# Task 2: commit_decision -- one commit, both files, atomicity
# ---------------------------------------------------------------------------


def test_one_commit_contains_both_files(journal_repo: Path) -> None:
    before_count = int(git(journal_repo, "rev-list", "--count", "HEAD").strip())
    call_tool("commit_decision", params=_decision_kwargs(journal_repo))
    after_count = int(git(journal_repo, "rev-list", "--count", "HEAD").strip())
    assert after_count == before_count + 1

    files = git(journal_repo, "show", "--name-only", "--pretty=format:", "HEAD").split()
    assert sorted(files) == sorted(["positions/BBCA.md", "ledger/predictions.jsonl"])


def test_atomic_or_nothing(journal_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """JRNL-04's atomicity proof: an injected ledger-append failure leaves both files
    byte-identical and makes no commit."""
    pos_path = journal_repo / REL_PATH
    ledger_path = journal_repo / "ledger" / "predictions.jsonl"
    pos_before = pos_path.read_bytes()
    ledger_before = ledger_path.read_bytes() if ledger_path.exists() else None
    commit_count_before = int(git(journal_repo, "rev-list", "--count", "HEAD").strip())

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("simulated ledger append failure")

    monkeypatch.setattr(writes_module, "append_prediction", _boom)

    with pytest.raises(ToolError):
        call_tool("commit_decision", params=_decision_kwargs(journal_repo))

    assert pos_path.read_bytes() == pos_before
    assert (ledger_path.read_bytes() if ledger_path.exists() else None) == ledger_before
    assert int(git(journal_repo, "rev-list", "--count", "HEAD").strip()) == commit_count_before


def test_atomic_on_invalid_frontmatter(journal_repo: Path) -> None:
    pos_path = journal_repo / REL_PATH
    ledger_path = journal_repo / "ledger" / "predictions.jsonl"
    pos_before = pos_path.read_bytes()
    ledger_before = ledger_path.read_bytes() if ledger_path.exists() else None
    commit_count_before = int(git(journal_repo, "rev-list", "--count", "HEAD").strip())

    with pytest.raises(ToolError):
        call_tool("commit_decision", params=_decision_kwargs(journal_repo, stop=9000.0))

    assert pos_path.read_bytes() == pos_before
    assert (ledger_path.read_bytes() if ledger_path.exists() else None) == ledger_before
    assert int(git(journal_repo, "rev-list", "--count", "HEAD").strip()) == commit_count_before


# ---------------------------------------------------------------------------
# Task 2: commit_decision -- commit message shape
# ---------------------------------------------------------------------------


def test_commit_subject(journal_repo: Path) -> None:
    call_tool("commit_decision", params=_decision_kwargs(journal_repo))
    subject = git(journal_repo, "log", "-1", "--format=%s")
    assert subject == (
        "journal(JRNL-04): BBCA BUY conv3 -> SELL conv4 -- "
        "T_STOP breached, thesis broken on CASA erosion."
    )


def test_commit_body_has_trailers(journal_repo: Path) -> None:
    call_tool("commit_decision", params=_decision_kwargs(journal_repo))
    body = git(journal_repo, "log", "-1", "--format=%b")
    assert "Prediction-Id:" in body
    assert "Thesis-Hash:" in body
    assert "Thesis-Hash-Commit:" in body
    assert "Journal-Tool: commit_decision" in body


def test_commit_decision_thesis_hash_is_pre_edit(journal_repo: Path) -> None:
    pre_head, pre_blob = _tokens(journal_repo)
    env = call_tool("commit_decision", params=_decision_kwargs(journal_repo))
    data = env["data"]
    assert isinstance(data, dict)
    assert data["thesis_hash"] == pre_blob
    assert data["thesis_hash_commit"] == pre_head
    _post_head, post_blob = _tokens(journal_repo)
    assert data["thesis_hash"] != post_blob


# ---------------------------------------------------------------------------
# Task 2: commit_decision -- INT-02, refusals, push tolerance, CI checks
# ---------------------------------------------------------------------------


def test_decision_lands_in_both_stores(
    journal_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(journal_repo)  # event_log.show() runs `git show` in the cwd
    base = git(journal_repo, "rev-parse", "HEAD").strip()
    env = call_tool("commit_decision", params=_decision_kwargs(journal_repo))
    new_head = git(journal_repo, "rev-parse", "HEAD").strip()

    old_text = event_log.show(base, REL_PATH) or ""
    new_text = event_log.show(new_head, REL_PATH) or ""
    old_rows, new_rows = event_log.event_rows(old_text), event_log.event_rows(new_text)
    assert event_log.is_order_preserving_superset(old_rows, new_rows)
    assert len(new_rows) == len(old_rows) + 1
    assert any("DECISION" in r for r in new_rows)

    predictions = read_predictions(journal_repo / "ledger" / "predictions.jsonl")
    open_rows = open_predictions(predictions, ticker="BBCA")
    assert len(open_rows) == 1
    data = env["data"]
    assert isinstance(data, dict)
    assert str(open_rows[0].id) == data["prediction_id"]


def test_stale_cas_refuses(journal_repo: Path) -> None:
    pos_before = (journal_repo / REL_PATH).read_bytes()
    with pytest.raises(ToolError):
        call_tool(
            "commit_decision",
            params=_decision_kwargs(journal_repo, expected_head="a" * 40, expected_blob="b" * 40),
        )
    assert (journal_repo / REL_PATH).read_bytes() == pos_before


def test_unwritable_journal_raises_first(journal_repo: Path) -> None:
    (journal_repo / "positions").rename(journal_repo / "positions_moved")
    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "commit_decision",
            params=_decision_kwargs(journal_repo, expected_head="a" * 40, expected_blob="b" * 40),
        )
    assert "journal is not writable" in str(excinfo.value)


def test_push_failure_keeps_commit(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed(scratch_repo)
    git(scratch_repo, "remote", "add", "origin", "/nonexistent/does-not-exist.git")
    monkeypatch.setattr(writes_module, "REPO_ROOT", scratch_repo)

    env = call_tool("commit_decision", params=_decision_kwargs(scratch_repo))
    data = env["data"]
    assert isinstance(data, dict)
    assert data["committed"] is True
    assert data["pushed"] is False
    assert data["note"] is not None and "NOT pushed" in data["note"]


def test_event_log_check_passes(
    journal_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(journal_repo)
    base = git(journal_repo, "rev-parse", "HEAD").strip()
    call_tool("commit_decision", params=_decision_kwargs(journal_repo))
    new_head = git(journal_repo, "rev-parse", "HEAD").strip()
    assert event_log.main(base, new_head) == 0


def test_ledger_coverage_satisfied(journal_repo: Path) -> None:
    call_tool("commit_decision", params=_decision_kwargs(journal_repo))
    holdings, errors = ledger_coverage.load_holdings_from(
        str(journal_repo / "positions" / "*.md")
    )
    assert not errors
    predictions = read_predictions(journal_repo / "ledger" / "predictions.jsonl")
    uncovered = ledger_coverage.find_uncovered(holdings=holdings, predictions=predictions)
    assert not uncovered


def test_sold_position_is_refused(journal_repo: Path) -> None:
    path = journal_repo / REL_PATH
    text = path.read_text(encoding="utf-8").replace("status: HOLDING", "status: SOLD")
    path.write_text(text, encoding="utf-8", newline="\n")
    git(journal_repo, "add", "-A")
    git(journal_repo, "commit", "-qm", "mark BBCA sold")
    head, blob = _tokens(journal_repo)

    with pytest.raises(ToolError) as excinfo:
        call_tool(
            "commit_decision",
            params=_decision_kwargs(journal_repo, expected_head=head, expected_blob=blob),
        )
    assert "HOLDING" in str(excinfo.value)
