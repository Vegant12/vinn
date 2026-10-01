"""engine/tests/test_idx_journal_reads.py -- JRNL-01, INT-01.

Covers every bullet in 08-06-PLAN.md Task 2's <behavior> block: a holding's stored thesis (with
CAS tokens), policy documents by name, open predictions, prior (today: empty) analysis
artifacts, and the journal's own health, all served through the idx-journal FastMCP server.
Runs against a real scratch git repo (the `scratch_repo` fixture from conftest.py) -- there is
no mocking of git or the filesystem.

Backend selection is proved by monkeypatching `REPO_ROOT` on the `backends` module (never via
chdir). Phase 16 D-10: reads are at HEAD, so every seeded file is committed.
idx-journal holds no database connection and no `lifespan`, so `fastmcp.Client(mcp)` can be
used directly here with no Postgres fixture and no `integration` mark.
"""
from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Generator
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import anyio
import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from engine.config import get_settings
from engine.journal.cas import git
from engine.schema.prediction import PredictionRow
from engine.tests.conftest import wire_origin
from mcp_servers.idx_journal import backends as backends_module
from mcp_servers.idx_journal.server import REPO_ROOT as REAL_REPO_ROOT
from mcp_servers.idx_journal.server import mcp

IPS_TEXT = "# Investment Policy Statement\n\nMax position 15%.\n"

CONVICTION_SCALE_YML = """\
schema_version: 1
conviction_probability:
  1: 0.55
  2: 0.62
  3: 0.70
  4: 0.78
  5: 0.87
uncalibrated_until_graded: 20
first_calibration_review_at: 50
"""

_HOLDING_FM = """\
ticker: BBCA
security_id: 6cde6ed1-9ad2-40b9-9bce-ff9a19fbace6
name: Bank Central Asia Tbk
sector: Financials
status: HOLDING
first_covered: 2025-12-19
last_reviewed: 2026-08-10
model_version: human
rating: HOLD
conviction: 3
thesis_status: INTACT
analyst_coverage: BROAD
horizon_days: 365
position_cap_pct: 15
current_weight_pct: 28.7
invalidators:
  - "NIM below 5.0%"
"""

_SOLD_FM = """\
ticker: CBDK
security_id: d3cf480f-abb2-4c49-a1b4-815bd0aa32e5
name: Some Sold Co
sector: Materials
status: SOLD
first_covered: 2025-01-01
last_reviewed: 2026-01-01
model_version: human
rating: HOLD
conviction: 2
thesis_status: BROKEN
analyst_coverage: THIN
horizon_days: 180
position_cap_pct: 10
current_weight_pct: 0
invalidators:
  - "some invalidator"
exit_date: 2026-01-01
exit_reason: "stop hit"
final_return_pct: -5.0
thesis_outcome: FAILED
lessons_learned: "lesson"
"""

_BROKEN_FM = """\
ticker: ZBAD
security_id: 11111111-1111-1111-1111-111111111111
name: Broken Co
sector: Energy
status: HOLDING
first_covered: 2025-01-01
last_reviewed: 2026-01-01
model_version: human
rating: HOLD
conviction: 9
thesis_status: INTACT
analyst_coverage: NONE
horizon_days: 90
position_cap_pct: 5
current_weight_pct: 1
invalidators:
  - "broken invalidator"
"""


def _write_thesis(repo: Path, ticker: str, frontmatter_yaml: str) -> None:
    (repo / "positions").mkdir(parents=True, exist_ok=True)
    text = f"---\n{frontmatter_yaml}---\n\n## Thesis\nBody text for {ticker}.\n"
    (repo / "positions" / f"{ticker}.md").write_text(text, encoding="utf-8", newline="\n")


def _prediction_row(*, ticker: str, graded: bool, made_at: dt.date) -> PredictionRow:
    matures_at = made_at + dt.timedelta(days=365)
    payload: dict[str, Any] = {
        "schema_version": 1,
        "id": str(uuid.uuid4()),
        "ticker": ticker,
        "security_id": str(uuid.uuid4()),
        "made_at": made_at.isoformat(),
        "rating": "HOLD",
        "conviction": 3,
        "horizon_days": 365,
        "ref_price": 1000.0,
        "thesis_hash": "a" * 40,
        "matures_at": matures_at.isoformat(),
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


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """read_head takes journal_lock, which reads Settings (egress_label is the one REQUIRED
    field; there is no committed .env). Same stub as test_idx_journal_writes.py."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def journal_repo(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Path]:
    """A scratch git repo seeded with two positions/*.md (HOLDING + SOLD), one schema-invalid
    positions/*.md, policy/IPS.md + conviction-scale.yml/.md, and a ledger with an open and a
    graded row for BBCA plus an open row for CBDK -- with `reads.REPO_ROOT` monkeypatched to it
    so every tool function resolves paths against THIS repo, never the real one."""
    _write_thesis(scratch_repo, "BBCA", _HOLDING_FM)
    _write_thesis(scratch_repo, "CBDK", _SOLD_FM)
    _write_thesis(scratch_repo, "ZBAD", _BROKEN_FM)

    (scratch_repo / "policy").mkdir(parents=True, exist_ok=True)
    (scratch_repo / "policy" / "IPS.md").write_text(IPS_TEXT, encoding="utf-8", newline="\n")
    (scratch_repo / "policy" / "conviction-scale.yml").write_text(
        CONVICTION_SCALE_YML, encoding="utf-8", newline="\n"
    )
    (scratch_repo / "policy" / "conviction-scale.md").write_text(
        "# Conviction scale\n\nProse companion.\n", encoding="utf-8", newline="\n"
    )

    rows = [
        _prediction_row(ticker="BBCA", graded=False, made_at=dt.date(2026, 1, 1)),
        _prediction_row(ticker="BBCA", graded=True, made_at=dt.date(2025, 6, 1)),
        _prediction_row(ticker="CBDK", graded=False, made_at=dt.date(2026, 2, 1)),
    ]
    (scratch_repo / "ledger").mkdir(parents=True, exist_ok=True)
    ledger_text = "".join(row.model_dump_json() + "\n" for row in rows)
    (scratch_repo / "ledger" / "predictions.jsonl").write_text(
        ledger_text, encoding="utf-8", newline="\n"
    )

    git(scratch_repo, "add", "-A")
    git(scratch_repo, "commit", "-qm", "seed positions, policy, ledger")

    wire_origin(scratch_repo)
    monkeypatch.setattr(backends_module, "REPO_ROOT", scratch_repo)
    yield scratch_repo


def call_tool(tool_name: str, **kwargs: object) -> dict[str, Any]:
    async def _run() -> dict[str, Any]:
        async with Client(mcp) as client:
            result = await client.call_tool(tool_name, kwargs)
            return dict(result.structured_content or {})

    return anyio.run(_run)


def _list_tools() -> list[Any]:
    return list(anyio.run(mcp.list_tools))


# ---------------------------------------------------------------------------
# REPO_ROOT sanity (T-08 Task 1 carryover, exercised again here for reads.py)
# ---------------------------------------------------------------------------


def test_repo_root_resolves_to_the_real_repository_root() -> None:
    assert (REAL_REPO_ROOT / "pyproject.toml").exists()


def test_all_seven_read_tools_are_registered() -> None:
    # The server also carries write tools as of 08-07 (update_position since Task 2,
    # append_event since Task 3) -- see test_idx_journal_writes.py::
    # test_exactly_nine_tools_registered for the exact total. This test only asserts the
    # read surface plan 08-06 owns is present.
    names = {t.name for t in _list_tools()}
    assert {
        "get_open_predictions",
        "get_position",
        "journal_health",
        "list_positions",
        "list_watchlist",
        "read_analysis_artifacts",
        "read_policy",
    }.issubset(names)


# ---------------------------------------------------------------------------
# get_position
# ---------------------------------------------------------------------------


def test_get_position_returns_frontmatter_body_and_cas_tokens(journal_repo: Path) -> None:
    env = call_tool("get_position", ticker="BBCA")

    assert env["data"]["ticker"] == "BBCA"
    assert env["data"]["frontmatter"]["name"] == "Bank Central Asia Tbk"
    assert "## Thesis" in env["data"]["body"]
    assert env["data"]["schema_valid"] is True
    assert env["data"]["schema_error"] is None

    expected_head = git(journal_repo, "rev-parse", "HEAD").strip().lower()
    expected_blob = git(journal_repo, "rev-parse", "HEAD:positions/BBCA.md").strip().lower()
    assert env["data"]["cas_head"] == expected_head
    assert env["data"]["cas_blob"] == expected_blob


def test_get_position_uncommitted_file_is_invisible(journal_repo: Path) -> None:
    """D-10: stdio reads are at HEAD, so a working-tree-only thesis file returns the gap."""
    _write_thesis(journal_repo, "NEWW", _HOLDING_FM.replace("BBCA", "NEWW"))
    env = call_tool("get_position", ticker="NEWW")

    assert env["data"] is None


def test_list_positions_ignores_uncommitted_file(journal_repo: Path) -> None:
    _write_thesis(journal_repo, "NEWW", _HOLDING_FM.replace("BBCA", "NEWW"))
    env = call_tool("list_positions")

    assert {row["ticker"] for row in env["data"]} == {"BBCA", "CBDK", "ZBAD"}


def test_read_policy_ips_as_of_is_last_commit_date(journal_repo: Path) -> None:
    env = call_tool("read_policy", name="IPS")

    out = git(journal_repo, "log", "-1", "--format=%cI", "--", "policy/IPS.md")
    expected = dt.datetime.fromisoformat(out).astimezone(ZoneInfo("Asia/Jakarta")).date()
    assert env["as_of"] == expected.isoformat()


def test_read_analysis_artifacts_existing_directory_lists_committed_files(
    journal_repo: Path,
) -> None:
    art = journal_repo / "analysis" / "BBCA" / "2026-08-20"
    art.mkdir(parents=True)
    (art / "a1.md").write_text("artifact one\n", encoding="utf-8", newline="\n")
    git(journal_repo, "add", "-A")
    git(journal_repo, "commit", "-qm", "artifact")

    env = call_tool("read_analysis_artifacts", ticker="BBCA", date="2026-08-20")

    assert env["data"]["directory_exists"] is True
    assert [a["path"] for a in env["data"]["artifacts"]] == ["analysis/BBCA/2026-08-20/a1.md"]


def test_backend_unavailable_surfaces_as_tool_error(
    journal_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from engine.journal.backend import BackendUnavailable

    class _Down:
        def head(self) -> str:
            raise BackendUnavailable("boom")

    monkeypatch.setattr(
        "mcp_servers.idx_journal.tools.reads.get_backend", lambda: _Down()
    )
    with pytest.raises(ToolError, match="journal backend unavailable:"):
        call_tool("list_positions")


def test_get_position_missing_ticker_returns_gap_envelope(journal_repo: Path) -> None:
    env = call_tool("get_position", ticker="ZZZZ")

    assert env["data"] is None
    assert env["as_of"] is None


def test_get_position_schema_invalid_file_is_still_readable(journal_repo: Path) -> None:
    env = call_tool("get_position", ticker="ZBAD")

    assert env["data"]["schema_valid"] is False
    assert env["data"]["schema_error"]
    assert env["data"]["frontmatter"]["conviction"] == 9


# ---------------------------------------------------------------------------
# list_positions
# ---------------------------------------------------------------------------


def test_list_positions_returns_every_summary(journal_repo: Path) -> None:
    env = call_tool("list_positions")

    tickers = {row["ticker"] for row in env["data"]}
    assert tickers == {"BBCA", "CBDK", "ZBAD"}
    assert env["as_of"] is not None


def test_list_positions_filters_to_holding_and_excludes_sold(journal_repo: Path) -> None:
    env = call_tool("list_positions", status="HOLDING")

    tickers = {row["ticker"] for row in env["data"]}
    assert tickers == {"BBCA", "ZBAD"}
    assert "CBDK" not in tickers


# ---------------------------------------------------------------------------
# list_watchlist
# ---------------------------------------------------------------------------


def test_list_watchlist_empty_directory_is_an_honest_empty(journal_repo: Path) -> None:
    env = call_tool("list_watchlist")

    assert env["data"] == []
    assert env["as_of"] is not None


# ---------------------------------------------------------------------------
# read_policy
# ---------------------------------------------------------------------------


def test_read_policy_ips_returns_full_text(journal_repo: Path) -> None:
    env = call_tool("read_policy", name="IPS")

    assert env["data"]["text"] == IPS_TEXT
    assert env["data"]["parsed"] is None


def test_read_policy_rejects_unenumerated_name(journal_repo: Path) -> None:
    with pytest.raises(ToolError):
        call_tool("read_policy", name="../../etc/passwd")


def test_read_policy_conviction_scale_returns_parsed_thresholds(journal_repo: Path) -> None:
    env = call_tool("read_policy", name="conviction-scale")

    parsed = env["data"]["parsed"]
    assert parsed["uncalibrated_until_graded"] == 20
    assert parsed["first_calibration_review_at"] == 50
    assert parsed["conviction_probability"]["3"] == 0.70


# ---------------------------------------------------------------------------
# get_open_predictions
# ---------------------------------------------------------------------------


def test_get_open_predictions_filters_to_ticker_and_graded_at_null(journal_repo: Path) -> None:
    env = call_tool("get_open_predictions", ticker="BBCA")

    assert len(env["data"]) == 1
    assert env["data"][0]["ticker"] == "BBCA"
    assert env["data"][0]["graded_at"] is None


def test_get_open_predictions_with_no_ticker_returns_every_open_row(journal_repo: Path) -> None:
    env = call_tool("get_open_predictions")

    tickers = {row["ticker"] for row in env["data"]}
    assert tickers == {"BBCA", "CBDK"}
    assert all(row["graded_at"] is None for row in env["data"])


# ---------------------------------------------------------------------------
# read_analysis_artifacts
# ---------------------------------------------------------------------------


def test_read_analysis_artifacts_missing_directory_is_an_honest_empty(
    journal_repo: Path,
) -> None:
    env = call_tool(
        "read_analysis_artifacts", ticker="BBCA", date=dt.date(2026, 8, 20).isoformat()
    )

    assert env["data"]["artifacts"] == []
    assert env["data"]["directory_exists"] is False


# ---------------------------------------------------------------------------
# journal_health
# ---------------------------------------------------------------------------


def test_journal_health_reports_writable_on_a_healthy_repo(journal_repo: Path) -> None:
    env = call_tool("journal_health")

    assert env["data"]["writable"] is True
    assert env["data"]["reasons"] == []


# ---------------------------------------------------------------------------
# Path traversal (T-08-02)
# ---------------------------------------------------------------------------


def test_path_traversal_is_rejected(journal_repo: Path) -> None:
    with pytest.raises(ToolError) as excinfo:
        call_tool("get_position", ticker="../../etc/passwd")
    assert "pattern" in str(excinfo.value)
    assert "^[A-Z]{4}$" in str(excinfo.value)
