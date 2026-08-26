"""engine/tests/test_pending_decision.py -- PIPE-12/PIPE-13 coverage.

Task 1: engine/analysis/pending.py's parse and open-pending-decision query (behaviors 1-12).
Task 2: BriefInputs.pending_decisions, load_brief_inputs's wiring, and render_brief's
'## Open pending decisions' section (behaviors 13-20).
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from engine.analysis.pending import (
    PENDING_EVENT_TYPE,
    RESOLVING_EVENT_TYPES,
    EventRow,
    PendingDecision,
    load_open_pending_decisions,
    open_pending_decisions,
    parse_position_events,
)
from engine.brief.contracts import BriefInputs, MarketContext
from engine.brief.render import render_brief

REPO_ROOT = Path(__file__).resolve().parents[2]

DAY = dt.date(2026, 8, 21)
GENERATED_AT = dt.datetime(2026, 8, 21, 17, 15)


def _market(**overrides: Any) -> MarketContext:
    defaults: dict[str, Any] = dict(
        day=DAY,
        ihsg_close=None,
        ihsg_prev_close=None,
        usdidr=None,
        usdidr_as_of=None,
        foreign_net_idr=None,
        tracked_ticker_count=0,
    )
    defaults.update(overrides)
    return MarketContext(**defaults)


def _quiet_inputs(**overrides: Any) -> BriefInputs:
    defaults: dict[str, Any] = dict(
        day=DAY,
        generated_at=GENERATED_AT,
        market=_market(),
    )
    defaults.update(overrides)
    return BriefInputs(**defaults)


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
    assert frozenset({"DECISION"}) == RESOLVING_EVENT_TYPES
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


# ========================================================================================
# Task 2: BriefInputs.pending_decisions + render_brief's '## Open pending decisions'
# ========================================================================================


def _pending(
    ticker: str = "BBCA",
    raised_on: dt.date = dt.date(2026, 8, 20),
    note: str = "thesis WEAKENED: NIM compression",
    report_path: str | None = "analysis/BBCA/2026-08-20/r3.md",
) -> PendingDecision:
    return PendingDecision(
        ticker=ticker, raised_on=raised_on, note=note, report_path=report_path, row_index=0
    )


def test_brief_inputs_accepts_pending_decisions_and_defaults_empty() -> None:
    """Test 13: BriefInputs accepts pending_decisions and defaults to () -- no existing call
    site breaks."""
    inputs = _quiet_inputs()
    assert inputs.pending_decisions == ()
    with_pending = _quiet_inputs(pending_decisions=(_pending(),))
    assert len(with_pending.pending_decisions) == 1


def test_render_brief_shows_open_pending_decision() -> None:
    """Test 14: render_brief with one open pending decision emits a '## Open pending
    decisions' section naming ticker, raised date, note, and a commit_decision instruction."""
    inputs = _quiet_inputs(pending_decisions=(_pending(),))
    out = render_brief(inputs)
    assert "## Open pending decisions" in out
    assert "BBCA" in out
    assert "2026-08-20" in out
    assert "thesis WEAKENED: NIM compression" in out
    assert "commit_decision" in out


def test_render_brief_no_section_when_empty() -> None:
    """Test 15: render_brief with pending_decisions=() emits NO heading at all."""
    out = render_brief(_quiet_inputs())
    assert "## Open pending decisions" not in out


def test_render_brief_pending_section_on_quiet_day() -> None:
    """Test 16: the section renders on a QUIET day too (D-08's literal requirement)."""
    inputs = _quiet_inputs(pending_decisions=(_pending(),))
    assert inputs.is_quiet
    out = render_brief(inputs)
    assert "## Open pending decisions" in out


def test_pending_decision_does_not_flip_is_quiet_or_decisions_count() -> None:
    """Test 17 (planner decision, pinned): an open pending decision does NOT flip is_quiet
    and does NOT increase the 'decisions' count scripts/daily_engine.py derives from
    decisions_needed + breaches."""
    without = _quiet_inputs()
    with_pending = _quiet_inputs(pending_decisions=(_pending(),))
    assert without.is_quiet == with_pending.is_quiet is True
    decisions_without = len(without.decisions_needed) + len(without.breaches)
    decisions_with = len(with_pending.decisions_needed) + len(with_pending.breaches)
    assert decisions_without == decisions_with == 0


def test_render_brief_pending_lists_oldest_first() -> None:
    """Test 18: the section lists multiple items oldest-first."""
    older = _pending(ticker="BBCA", raised_on=dt.date(2026, 8, 10), note="older item")
    newer = _pending(ticker="BBRI", raised_on=dt.date(2026, 8, 20), note="newer item")
    inputs = _quiet_inputs(pending_decisions=(older, newer))
    out = render_brief(inputs)
    assert out.index("older item") < out.index("newer item")


def test_review_event_leaves_frontmatter_byte_identical() -> None:
    """Test 19 (PIPE-13): applying append_event(event_type='REVIEW') to a seeded position
    file changes the event log body only -- the YAML frontmatter is byte-identical before
    and after. This exercises the writer's own row-insertion helper directly (no MCP/journal
    process dependency), asserting on the frontmatter block rather than re-deriving the
    writer's internals."""
    from mcp_servers.idx_journal.tools.writes import _append_event_row, _render_event_row

    original = (REPO_ROOT / "positions" / "BBCA.md").read_text(encoding="utf-8")
    frontmatter_end = original.index("---", 3) + 3
    frontmatter_before = original[:frontmatter_end]

    row = _render_event_row(dt.date(2026, 8, 26), "REVIEW", "reviewed, thesis intact", None)
    updated = _append_event_row(original, row)

    frontmatter_after = updated[:frontmatter_end]
    assert frontmatter_before == frontmatter_after
    assert "reviewed, thesis intact" in updated


def test_pending_decisions_report_dash_when_missing() -> None:
    """Report column renders '—' for a missing report path, matching the file's dash
    convention."""
    inputs = _quiet_inputs(pending_decisions=(_pending(report_path=None),))
    out = render_brief(inputs)
    assert "—" in out


def test_pending_decisions_note_pipe_is_escaped() -> None:
    """T-09-50: a note containing '|' is escaped/collapsed in the rendered table, the same
    neutralisation _render_event_row applies at write time."""
    inputs = _quiet_inputs(pending_decisions=(_pending(note="ratio 1|5 pending review"),))
    out = render_brief(inputs)
    assert r"1\|5" in out
