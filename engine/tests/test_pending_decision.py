"""engine/tests/test_pending_decision.py -- PIPE-12/PIPE-13 coverage.

Task 1: engine/analysis/pending.py's parse and open-pending-decision query (behaviors 1-12).
Task 2: BriefInputs.pending_decisions, load_brief_inputs's wiring, and render_brief's
'## Open pending decisions' section (behaviors 13-20).
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from engine.analysis.pending import (
    PENDING_EVENT_TYPE,
    RESOLVING_EVENT_TYPES,
    EventRow,
    PendingDecision,
    load_open_pending_decisions,
    open_pending_decisions,
    parse_position_events,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _position(event_log_body: str, *, header: str = "") -> str:
    """A minimal position markdown fixture with a '## Event log' table."""
    return (
        f"{header}\n"
        "## Event log\n"
        "| Date | Type | Note | Report |\n"
        "|---|---|---|---|\n"
        f"{event_log_body}\n"
        "\n## Data gaps\n- none\n"
    )


# ========================================================================================
# Task 1: engine/analysis/pending.py
# ========================================================================================


def test_parse_position_events_real_position_file() -> None:
    """Test 1: a real committed positions/*.md parses into one EventRow per data row."""
    markdown = (REPO_ROOT / "positions" / "BBCA.md").read_text(encoding="utf-8")
    rows = parse_position_events(markdown)
    assert len(rows) >= 2
    assert rows[0].index == 0
    assert rows[0].date == dt.date(2026, 8, 10)
    assert rows[0].event_type == "COVERAGE"
    assert rows[0].report_path is None
    for i, row in enumerate(rows):
        assert row.index == i


def test_escaped_pipe_round_trips() -> None:
    """Test 2: a \\|-escaped pipe inside a note round-trips to a literal '|' and still
    parses as four columns."""
    body = r"| 2026-08-11 | REVIEW | ratio 1\|5 confirmed | — |"
    markdown = _position(body)
    rows = parse_position_events(markdown)
    assert len(rows) == 1
    assert rows[0].note == "ratio 1|5 confirmed"


def test_empty_report_cell_parses_to_none() -> None:
    """Test 3: an empty report cell ('—') parses to report_path is None."""
    markdown = _position("| 2026-08-11 | REVIEW | thesis intact | — |")
    rows = parse_position_events(markdown)
    assert rows[0].report_path is None


def test_no_event_log_section_returns_empty_tuple() -> None:
    """Test 4: markdown with no '## Event log' section returns () without raising."""
    markdown = "## Thesis\nSome watchlist prose with no event log at all.\n"
    assert parse_position_events(markdown) == ()


def test_malformed_row_is_skipped() -> None:
    """Test 5: a malformed row (three columns) is skipped; surviving rows still return."""
    markdown = _position(
        "| 2026-08-10 | COVERAGE | good row | — |\n"
        "| 2026-08-11 | BROKEN | only-three-cols |\n"
        "| 2026-08-12 | REVIEW | another good row | — |"
    )
    rows = parse_position_events(markdown)
    assert len(rows) == 2
    assert [r.date for r in rows] == [dt.date(2026, 8, 10), dt.date(2026, 8, 12)]


def test_open_pending_decision_with_no_resolver() -> None:
    """Test 6: one PENDING_DECISION with no later DECISION returns one item."""
    markdown = _position(
        "| 2026-08-20 | PENDING_DECISION | thesis WEAKENED: NIM compression | analysis/BBCA/r3.md |"
    )
    items = open_pending_decisions("BBCA", markdown)
    assert len(items) == 1
    item = items[0]
    assert item.ticker == "BBCA"
    assert item.raised_on == dt.date(2026, 8, 20)
    assert item.note == "thesis WEAKENED: NIM compression"
    assert item.report_path == "analysis/BBCA/r3.md"


def test_decision_after_pending_resolves_it() -> None:
    """Test 7: a DECISION row appended AFTER a PENDING_DECISION resolves it -- no explicit
    flag anywhere (D-07)."""
    markdown = _position(
        "| 2026-08-20 | PENDING_DECISION | thesis WEAKENED | — |\n"
        "| 2026-08-21 | DECISION | HOLD confirmed, conviction 3 | — |"
    )
    assert open_pending_decisions("BBCA", markdown) == ()


def test_decision_before_pending_does_not_resolve_it() -> None:
    """Test 8: a DECISION row appearing BEFORE the PENDING_DECISION does not resolve it --
    table order is what counts, not mere presence."""
    markdown = _position(
        "| 2026-08-10 | DECISION | initial HOLD | — |\n"
        "| 2026-08-20 | PENDING_DECISION | thesis WEAKENED | — |"
    )
    items = open_pending_decisions("BBCA", markdown)
    assert len(items) == 1
    assert items[0].raised_on == dt.date(2026, 8, 20)


def test_decision_between_two_pending_closes_only_the_first() -> None:
    """Test 9: two PENDING_DECISION rows with a single DECISION between them returns only
    the second."""
    markdown = _position(
        "| 2026-08-10 | PENDING_DECISION | first parked | — |\n"
        "| 2026-08-12 | DECISION | resolved the first | — |\n"
        "| 2026-08-20 | PENDING_DECISION | second parked | — |"
    )
    items = open_pending_decisions("BBCA", markdown)
    assert len(items) == 1
    assert items[0].raised_on == dt.date(2026, 8, 20)
    assert items[0].note == "second parked"


def test_review_does_not_resolve_pending() -> None:
    """Test 10: a REVIEW row after a PENDING_DECISION does NOT resolve it -- only DECISION
    resolves."""
    assert RESOLVING_EVENT_TYPES == frozenset({"DECISION"})
    markdown = _position(
        "| 2026-08-20 | PENDING_DECISION | thesis WEAKENED | — |\n"
        "| 2026-08-21 | REVIEW | reviewed again, still parked | — |"
    )
    items = open_pending_decisions("BBCA", markdown)
    assert len(items) == 1
    assert items[0].raised_on == dt.date(2026, 8, 20)


def test_load_open_pending_decisions_sorted_oldest_first(tmp_path: Path) -> None:
    """Test 11: load_open_pending_decisions sorts by raised_on ascending then ticker."""
    positions = tmp_path / "positions"
    positions.mkdir()
    (positions / "BBRI.md").write_text(
        _position("| 2026-08-15 | PENDING_DECISION | BBRI parked | — |"), encoding="utf-8"
    )
    (positions / "BBCA.md").write_text(
        _position("| 2026-08-10 | PENDING_DECISION | BBCA parked | — |"), encoding="utf-8"
    )
    (positions / "CBDK.md").write_text(
        _position("| 2026-08-10 | PENDING_DECISION | CBDK parked | — |"), encoding="utf-8"
    )
    items = load_open_pending_decisions(repo_root=tmp_path)
    assert [(i.ticker, i.raised_on) for i in items] == [
        ("BBCA", dt.date(2026, 8, 10)),
        ("CBDK", dt.date(2026, 8, 10)),
        ("BBRI", dt.date(2026, 8, 15)),
    ]


def test_load_open_pending_decisions_no_position_files(tmp_path: Path) -> None:
    """Test 12: a directory with no position file returns an empty report, not an
    exception."""
    (tmp_path / "positions").mkdir()
    assert load_open_pending_decisions(repo_root=tmp_path) == ()


def test_module_constants() -> None:
    assert PENDING_EVENT_TYPE == "PENDING_DECISION"
    assert isinstance(EventRow, type)
    assert isinstance(PendingDecision, type)
