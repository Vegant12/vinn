"""Tests for engine/etl/corporate_actions.py -- D-06/D-07/D-08. All offline: no network,
no real sleeps, no real yfinance calls.

(Task 1 of plan 03-13: yfinance_actions / rights_shaped_announcements / cross_check. Task 2
adds run_for_ticker/backfill/main tests on top of this file.)
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from decimal import Decimal

import pandas as pd

from engine.etl.corporate_actions import cross_check, rights_shaped_announcements, yfinance_actions
from engine.schema.corporate_action import CorporateActionAdapter


def _announcement_row(
    *,
    ann_id: str = "ann-1",
    ticker: str = "BBRI",
    title: str = "Pengumuman HMETD",
    category: str | None = "Keterbukaan Informasi",
    published_at: dt.datetime = dt.datetime(2026, 3, 10, tzinfo=dt.UTC),
    attachments: list[str] | None = None,
) -> dict[str, object]:
    return {
        "id": ann_id,
        "ticker": ticker,
        "published_at": published_at,
        "title": title,
        "url": (attachments or ["/StaticData/x.pdf"])[0],
        "category": category,
        "attachments": attachments if attachments is not None else ["/StaticData/x.pdf"],
    }


def _empty_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=["Dividends", "Stock Splits"])


def _actions_frame(rows: Mapping[str, Mapping[str, float]]) -> pd.DataFrame:
    index = pd.to_datetime(list(rows.keys()))
    dividends = [float(row.get("Dividends", 0.0)) for row in rows.values()]
    splits = [float(row.get("Stock Splits", 0.0)) for row in rows.values()]
    return pd.DataFrame({"Dividends": dividends, "Stock Splits": splits}, index=index)


# ---------------------------------------------------------------------------
# Task 1: yfinance_actions / rights_shaped_announcements / cross_check
# ---------------------------------------------------------------------------


def test_yfinance_actions_split_5_becomes_split_1_to_5() -> None:
    frame = _actions_frame({"2026-03-01": {"Stock Splits": 5.0}})

    actions, needs_manual, notes = yfinance_actions(frame, ticker="BBCA", as_of=dt.date(2026, 3, 2))

    assert needs_manual == []
    assert notes == []
    assert len(actions) == 1
    action = actions[0]
    assert action.action_type == "SPLIT"
    assert action.ratio_old_shares == 1
    assert action.ratio_new_shares == 5
    assert action.ratio_confidence == "high"
    assert action.source == "YFINANCE"


def test_yfinance_actions_reverse_split_0_2_becomes_5_to_1() -> None:
    frame = _actions_frame({"2026-03-01": {"Stock Splits": 0.2}})

    actions, needs_manual, _notes = yfinance_actions(
        frame, ticker="BBCA", as_of=dt.date(2026, 3, 2)
    )

    assert needs_manual == []
    assert len(actions) == 1
    action = actions[0]
    assert action.action_type == "REVERSE_SPLIT"
    assert action.ratio_old_shares == 5
    assert action.ratio_new_shares == 1


def test_yfinance_actions_unclean_fractional_split_goes_to_needs_manual() -> None:
    frame = _actions_frame({"2026-03-01": {"Stock Splits": 1.23456789}})

    actions, needs_manual, _notes = yfinance_actions(
        frame, ticker="BBCA", as_of=dt.date(2026, 3, 2)
    )

    assert actions == []
    assert len(needs_manual) == 1
    assert needs_manual[0]["reason"] == "unresolvable_split_ratio"
    assert needs_manual[0]["factor"] == 1.23456789


def test_yfinance_actions_dividend_becomes_dividend_with_cash_amount() -> None:
    frame = _actions_frame({"2026-03-01": {"Dividends": 137.5}})

    actions, needs_manual, _notes = yfinance_actions(
        frame, ticker="BBCA", as_of=dt.date(2026, 3, 2)
    )

    assert needs_manual == []
    assert len(actions) == 1
    action = actions[0]
    assert action.action_type == "DIVIDEND"
    assert action.cash_amount == Decimal("137.5")
    assert action.ratio_old_shares is None
    assert action.ratio_new_shares is None


def test_yfinance_actions_empty_frame_returns_empty_frame_note() -> None:
    result = yfinance_actions(_empty_frame(), ticker="BBCA", as_of=dt.date(2026, 3, 2))

    assert result == ([], [], ["empty_frame"])


def test_rights_shaped_announcements_matches_case_insensitive_substring() -> None:
    rows = [
        _announcement_row(title="Pengumuman hmetd Perseroan"),
        _announcement_row(title="Laporan Keuangan Triwulanan"),
        _announcement_row(title="Rights Issue Notice"),
    ]

    matched = rights_shaped_announcements(rows)

    assert len(matched) == 2
    assert {row["title"] for row in matched} == {
        "Pengumuman hmetd Perseroan",
        "Rights Issue Notice",
    }


def test_rights_shaped_announcements_no_match_returns_empty() -> None:
    rows = [_announcement_row(title="Laporan Keuangan Triwulanan", category="Financial Report")]

    assert rights_shaped_announcements(rows) == []


def test_cross_check_unmatched_when_no_yf_action_nearby() -> None:
    ann_row = _announcement_row(published_at=dt.datetime(2026, 3, 10, tzinfo=dt.UTC))

    unmatched = cross_check([], [ann_row], window_days=30)

    assert unmatched == [ann_row]


def test_cross_check_matched_when_compatible_split_within_window() -> None:
    ann_row = _announcement_row(published_at=dt.datetime(2026, 3, 10, tzinfo=dt.UTC))
    split = CorporateActionAdapter.validate_python(
        {
            "schema_version": 1,
            "ticker": "BBRI",
            "action_type": "SPLIT",
            "ex_date": dt.date(2026, 3, 15),
            "ratio_old_shares": 1,
            "ratio_new_shares": 5,
            "ratio_confidence": "high",
            "evidence": "x",
            "source": "YFINANCE",
            "as_of": dt.date(2026, 3, 16),
        }
    )

    unmatched = cross_check([split], [ann_row], window_days=30)

    assert unmatched == []


def test_cross_check_dividend_does_not_cover_rights_issue() -> None:
    ann_row = _announcement_row(published_at=dt.datetime(2026, 3, 10, tzinfo=dt.UTC))
    dividend = CorporateActionAdapter.validate_python(
        {
            "schema_version": 1,
            "ticker": "BBRI",
            "action_type": "DIVIDEND",
            "ex_date": dt.date(2026, 3, 11),
            "cash_amount": Decimal("100"),
            "source": "YFINANCE",
            "as_of": dt.date(2026, 3, 16),
        }
    )

    unmatched = cross_check([dividend], [ann_row], window_days=30)

    assert unmatched == [ann_row]
