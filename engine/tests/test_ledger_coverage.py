"""engine/tests/test_ledger_coverage.py -- LEDGER-07 coverage."""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from engine.checks.ledger_coverage import find_uncovered, load_holdings_from, main
from engine.schema.position import PositionHolding
from engine.schema.prediction import PredictionRow

BBCA_SID = UUID("4c9c9f4e-8b2a-4e11-9c7a-1f3a5d6e7b01")
BBRI_SID = UUID("11111111-1111-1111-1111-111111111111")
CBDK_SID = UUID("22222222-2222-2222-2222-222222222222")
OTHER_SID = UUID("33333333-3333-3333-3333-333333333333")

REPO_ROOT = Path(__file__).resolve().parents[2]


def _holding(ticker: str, security_id: UUID, **overrides: object) -> PositionHolding:
    base = dict(
        ticker=ticker,
        security_id=security_id,
        name=f"{ticker} Inc",
        sector="Financials",
        status="HOLDING",
        first_covered=dt.date(2025, 1, 1),
        last_reviewed=dt.date(2026, 1, 1),
        model_version="engine-0.1.0",
        rating="BUY",
        conviction=3,
        thesis_status="INTACT",
        analyst_coverage="BROAD",
        horizon_days=365,
        position_cap_pct=15.0,
        current_weight_pct=5.0,
        invalidators=["something breaks"],
    )
    base.update(overrides)
    return PositionHolding.model_validate(base)


def _prediction(
    ticker: str,
    security_id: UUID,
    *,
    graded_at: dt.date | None = None,
    made_at: dt.date = dt.date(2026, 1, 1),
) -> PredictionRow:
    return PredictionRow.model_validate(
        {
            "schema_version": 1,
            "id": str(uuid4()),
            "ticker": ticker,
            "security_id": str(security_id),
            "made_at": made_at.isoformat(),
            "rating": "BUY",
            "conviction": 3,
            "horizon_days": 365,
            "ref_price": 1000.0,
            "fair_value": None,
            "stop": None,
            "targets": [],
            "thesis_hash": "a" * 40,
            "matures_at": (made_at + dt.timedelta(days=365)).isoformat(),
            "recorded_at": made_at.isoformat(),
            "backdated": False,
            "thesis_hash_commit": "b" * 40,
            "ref_price_source": "test",
            "note": None,
            "graded_at": graded_at.isoformat() if graded_at else None,
            "outcome_px": None,
            "raw_return": None,
            "bench_return": None,
            "alpha": None,
            "hit": None,
        }
    )


# --- find_uncovered: pure logic ---


def test_empty_inputs_return_empty_tuple() -> None:
    assert find_uncovered(holdings=(), predictions=()) == ()


def test_holding_with_open_prediction_is_covered() -> None:
    holding = _holding("BBCA", BBCA_SID)
    prediction = _prediction("BBCA", BBCA_SID, graded_at=None)
    assert find_uncovered(holdings=[holding], predictions=[prediction]) == ()


def test_holding_with_only_graded_predictions_is_uncovered() -> None:
    holding = _holding("BBCA", BBCA_SID)
    prediction = _prediction("BBCA", BBCA_SID, graded_at=dt.date(2026, 6, 1))
    result = find_uncovered(holdings=[holding], predictions=[prediction])
    assert len(result) == 1
    assert "no open prediction" in result[0].reason


def test_holding_with_no_prediction_row_is_uncovered() -> None:
    holding = _holding("BBRI", BBRI_SID)
    result = find_uncovered(holdings=[holding], predictions=())
    assert len(result) == 1
    assert "no prediction row" in result[0].reason


def test_sold_position_never_produces_uncovered_entries() -> None:
    # PositionSold is not passed to find_uncovered at all -- the HOLDING filter happens in
    # load_holdings_from, per policy/report-conventions.md Security lifecycle rule 2. This
    # test asserts the pure function's contract: only PositionHolding instances are considered,
    # and an empty holdings sequence -- as would result from filtering out a SOLD-only repo --
    # yields no uncovered entries even with zero predictions.
    result = find_uncovered(holdings=(), predictions=())
    assert result == ()


def test_ticker_only_match_is_not_coverage() -> None:
    holding = _holding("CBDK", CBDK_SID)
    # A prediction row for the same ticker but a DIFFERENT security_id must not count as coverage.
    prediction = _prediction("CBDK", OTHER_SID, graded_at=None)
    result = find_uncovered(holdings=[holding], predictions=[prediction])
    assert len(result) == 1
    assert "DIFFERENT security_id" in result[0].reason


def test_multiple_holdings_sorted_by_ticker() -> None:
    holdings = [_holding("BBRI", BBRI_SID), _holding("BBCA", BBCA_SID)]
    result = find_uncovered(holdings=holdings, predictions=())
    assert [u.ticker for u in result] == ["BBCA", "BBRI"]


# --- load_holdings_from + main: filesystem integration ---

POSITION_TEMPLATE = """\
ticker: {ticker}
security_id: {security_id}
name: {ticker} Inc
sector: Financials
status: {status}
first_covered: 2025-01-01
last_reviewed: 2026-01-01
model_version: engine-0.1.0
rating: BUY
conviction: 3
thesis_status: INTACT
analyst_coverage: BROAD
horizon_days: 365
position_cap_pct: 15.0
current_weight_pct: {weight}
adtv20_idr:
flags: []
invalidators:
  - "something breaks"
{extra}---

## Thesis
Test fixture.

## Why (evidence)
- n/a

## What would make me wrong
- n/a

## Levels logic
- n/a

## Event log
| Date | Type | Note | Report |
|---|---|---|---|

## Data gaps
- n/a
"""

SOLD_EXTRA = """exit_date: 2026-02-01
exit_reason: "test exit"
final_return_pct: 10.0
thesis_outcome: SUCCEEDED
lessons_learned: "test"
"""


def _write_position(
    dir_: Path,
    ticker: str,
    security_id: UUID,
    *,
    status: str = "HOLDING",
    weight: float = 5.0,
) -> None:
    extra = SOLD_EXTRA if status == "SOLD" else ""
    content = "---\n" + POSITION_TEMPLATE.format(
        ticker=ticker, security_id=security_id, status=status, weight=weight, extra=extra
    )
    (dir_ / f"{ticker}.md").write_text(content, encoding="utf-8")


def test_sold_position_with_no_predictions_produces_no_warning(tmp_path: Path) -> None:
    positions = tmp_path / "positions"
    positions.mkdir()
    _write_position(positions, "ZZZZ", OTHER_SID, status="SOLD", weight=0.0)

    holdings, errors = load_holdings_from(str(positions / "*.md"))
    assert errors == []
    assert holdings == []


def test_load_holdings_from_filters_to_holding_only(tmp_path: Path) -> None:
    positions = tmp_path / "positions"
    positions.mkdir()
    _write_position(positions, "AAAA", BBCA_SID, status="HOLDING")
    _write_position(positions, "ZZZZ", OTHER_SID, status="SOLD", weight=0.0)

    holdings, errors = load_holdings_from(str(positions / "*.md"))
    assert errors == []
    assert [h.ticker for h in holdings] == ["AAAA"]


def test_malformed_position_file_is_reported_not_raised(tmp_path: Path) -> None:
    positions = tmp_path / "positions"
    positions.mkdir()
    (positions / "BAD.md").write_text("---\nticker: BAD\n---\nbroken\n", encoding="utf-8")

    holdings, errors = load_holdings_from(str(positions / "*.md"))
    assert holdings == []
    assert len(errors) == 1
    assert "BAD.md" in errors[0]


def test_main_on_real_repo_is_ok(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["ledger_coverage.py"])
    captured = capsys.readouterr()
    assert rc == 0
    assert captured.out.splitlines()[-1].startswith("LEDGER-07 OK: 3 HOLDING position(s) checked")


def test_main_warns_on_uncovered_fixture(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    positions = tmp_path / "positions"
    positions.mkdir()
    _write_position(positions, "AAAA", BBCA_SID, status="HOLDING")
    ledger = tmp_path / "predictions.jsonl"
    ledger.write_text("", encoding="utf-8")

    rc = main(["ledger_coverage.py", str(positions / "*.md"), str(ledger)])
    captured = capsys.readouterr()
    assert rc == 0
    assert "::warning title=LEDGER-07::" in captured.out
    assert "AAAA" in captured.out


def test_main_strict_fails_on_uncovered_fixture(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    positions = tmp_path / "positions"
    positions.mkdir()
    _write_position(positions, "AAAA", BBCA_SID, status="HOLDING")
    ledger = tmp_path / "predictions.jsonl"
    ledger.write_text("", encoding="utf-8")

    rc = main(["ledger_coverage.py", "--strict", str(positions / "*.md"), str(ledger)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "::error title=LEDGER-07::" in captured.out


def test_main_reports_malformed_file_as_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    positions = tmp_path / "positions"
    positions.mkdir()
    (positions / "BAD.md").write_text("---\nticker: BAD\n---\nbroken\n", encoding="utf-8")
    ledger = tmp_path / "predictions.jsonl"
    ledger.write_text("", encoding="utf-8")

    rc = main(["ledger_coverage.py", str(positions / "*.md"), str(ledger)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "::error title=LEDGER-07::" in captured.out
    assert "BAD.md" in captured.out
