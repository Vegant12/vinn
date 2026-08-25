"""engine/tests/test_commit_decision.py -- JRNL-04, D-12, D-14.

Covers 08-08-PLAN.md Task 1: `CommitDecisionParams` and `_build_transaction`, the pure,
in-memory transaction build tested directly with no lock and no commit. Task 2's `commit_decision`
MCP tool tests are added in a later commit in this same file.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Generator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastmcp.exceptions import ToolError
from pydantic import ValidationError

from engine.config import get_settings
from engine.journal.cas import git, read_cas_token
from engine.ledger.store import append_prediction
from engine.schema.prediction import PredictionRow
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
