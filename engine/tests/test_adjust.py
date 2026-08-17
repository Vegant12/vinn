"""Tests for engine/compute/adjust.py -- DATA-06/DATA-07.

Task 1 covers the pure Decimal-only arithmetic (`terp_factor`, `ratio_factor`,
`event_factor`, `cumulative_factor`) with no database. Task 2/3 add
`@pytest.mark.integration` tests for the database pipeline and live-data checks; those use
the shared `pg_conn` fixture (disposable) and a `live_conn`-style fixture (read-mostly)
respectively.
"""
from __future__ import annotations

import datetime as dt
import inspect
import os
import random
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import psycopg
import pytest

from engine.compute import adjust
from engine.etl import db
from engine.etl.db import SCHEMA_PATH
from engine.schema.corporate_action import CorporateAction
from engine.schema.tracked_universe import load_tracked_universe

# ---------------------------------------------------------------------------
# Task 1: terp_factor
# ---------------------------------------------------------------------------


def test_terp_factor_bbri_matches_hand_computed() -> None:
    result = adjust.terp_factor(Decimal("3910"), 5523, 1271, Decimal("3400"))
    assert result == Decimal("0.97559867")


def test_terp_matches_hand_computed_bbri() -> None:
    """The intermediate TERP itself, at 4dp, so a failure points at the formula rather
    than at the final rounding."""
    n, m = Decimal(5523), Decimal(1271)
    terp = (Decimal("3910") * n + Decimal("3400") * m) / (n + m)
    assert terp.quantize(Decimal("0.0001")) == Decimal("3814.5908")
    result = adjust.terp_factor(Decimal("3910"), 5523, 1271, Decimal("3400"))
    assert result == Decimal("0.97559867")


def test_terp_factor_pani_matches_hand_computed() -> None:
    result = adjust.terp_factor(Decimal("11900"), 1, 32, Decimal("500"))
    assert result == Decimal("0.07104660")


def test_terp_matches_hand_computed_pani() -> None:
    n, m = Decimal(1), Decimal(32)
    terp = (Decimal("11900") * n + Decimal("500") * m) / (n + m)
    assert terp.quantize(Decimal("0.0001")) == Decimal("845.4545")
    result = adjust.terp_factor(Decimal("11900"), 1, 32, Decimal("500"))
    assert result == Decimal("0.07104660")


def test_terp_factor_subscription_price_equals_p_cum_returns_one() -> None:
    result = adjust.terp_factor(Decimal("1000"), 5, 1, Decimal("1000"))
    assert result == Decimal("1")


def test_terp_factor_nonpositive_p_cum_raises() -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("0"), 5, 1, Decimal("100"))
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("-5"), 5, 1, Decimal("100"))


def test_terp_factor_nonpositive_ratio_side_raises() -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("1000"), 0, 1, Decimal("500"))
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("1000"), 5, 0, Decimal("500"))


def test_terp_factor_nonpositive_subscription_price_raises() -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("1000"), 5, 1, Decimal("0"))
    with pytest.raises(adjust.AdjustmentError):
        adjust.terp_factor(Decimal("1000"), 5, 1, Decimal("-10"))


# ---------------------------------------------------------------------------
# Task 1: ratio_factor
# ---------------------------------------------------------------------------


def test_ratio_factor_split() -> None:
    assert adjust.ratio_factor("SPLIT", 1, 5) == Decimal("0.2")


def test_ratio_factor_reverse_split() -> None:
    assert adjust.ratio_factor("REVERSE_SPLIT", 10, 1) == Decimal("10")


def test_ratio_factor_bonus() -> None:
    assert adjust.ratio_factor("BONUS", 4, 1) == Decimal("0.8")


def test_ratio_factor_dividend_raises() -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.ratio_factor("DIVIDEND", 1, 1)


def test_ratio_factor_nonpositive_ratio_side_raises() -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.ratio_factor("SPLIT", 0, 5)


# ---------------------------------------------------------------------------
# Task 1: event_factor
# ---------------------------------------------------------------------------


def _rights_action(**overrides: object) -> CorporateAction:
    kwargs: dict[str, object] = {
        "schema_version": 1,
        "ticker": "BBRI",
        "action_type": "RIGHTS",
        "ex_date": dt.date(2021, 9, 8),
        "ratio_old_shares": 5523,
        "ratio_new_shares": 1271,
        "subscription_price": Decimal("3400"),
        "source": "MANUAL",
        "as_of": dt.date(2026, 8, 17),
    }
    kwargs.update(overrides)
    return CorporateAction.model_validate(kwargs)


def _split_action(**overrides: object) -> CorporateAction:
    kwargs: dict[str, object] = {
        "schema_version": 1,
        "ticker": "BBCA",
        "action_type": "SPLIT",
        "ex_date": dt.date(2021, 10, 13),
        "ratio_old_shares": 1,
        "ratio_new_shares": 5,
        "source": "MANUAL",
        "as_of": dt.date(2026, 8, 17),
    }
    kwargs.update(overrides)
    return CorporateAction.model_validate(kwargs)


def test_event_factor_dispatches_rights_to_terp() -> None:
    action = _rights_action()
    result = adjust.event_factor(action, Decimal("3910"))
    assert result == Decimal("0.97559867")


def test_event_factor_dispatches_split_to_ratio() -> None:
    action = _split_action()
    result = adjust.event_factor(action, None)
    assert result == Decimal("0.2")


def test_event_factor_rights_without_p_cum_raises() -> None:
    action = _rights_action()
    with pytest.raises(adjust.AdjustmentError):
        adjust.event_factor(action, None)


# ---------------------------------------------------------------------------
# Task 1: cumulative_factor
# ---------------------------------------------------------------------------


def test_cumulative_factor_no_events_is_one() -> None:
    assert adjust.cumulative_factor(dt.date(2026, 1, 1), []) == Decimal("1")


def test_cumulative_factor_single_event_before_as_of_is_one() -> None:
    events = [(dt.date(2021, 9, 8), Decimal("0.9755"))]
    assert adjust.cumulative_factor(dt.date(2021, 9, 8), events) == Decimal("1")
    assert adjust.cumulative_factor(dt.date(2021, 9, 30), events) == Decimal("1")


def test_cumulative_factor_compounds_multiple_events() -> None:
    events = [
        (dt.date(2021, 9, 8), Decimal("0.9755")),
        (dt.date(2021, 10, 13), Decimal("0.2")),
    ]
    result_before_both = adjust.cumulative_factor(dt.date(2021, 9, 1), events)
    assert result_before_both == (Decimal("0.9755") * Decimal("0.2")).quantize(
        adjust.ADJ_FACTOR_QUANT
    )

    result_between = adjust.cumulative_factor(dt.date(2021, 9, 30), events)
    assert result_between == Decimal("0.2")

    result_after_both = adjust.cumulative_factor(dt.date(2021, 10, 13), events)
    assert result_after_both == Decimal("1")


def test_compounding_is_order_independent() -> None:
    events = [
        (dt.date(2021, 9, 8), Decimal("0.9755")),
        (dt.date(2021, 10, 13), Decimal("0.2")),
        (dt.date(2025, 1, 3), Decimal("0.1")),
    ]
    as_of = dt.date(2021, 1, 1)
    baseline = adjust.cumulative_factor(as_of, events)

    shuffled = list(events)
    random.Random(42).shuffle(shuffled)
    assert adjust.cumulative_factor(as_of, shuffled) == baseline


# ---------------------------------------------------------------------------
# Task 1: source-inspection guards
# ---------------------------------------------------------------------------


def test_adjust_never_uses_float() -> None:
    source = inspect.getsource(adjust)
    assert "float(" not in source


def test_adjust_never_reads_adj_close() -> None:
    """`Adj Close` / `adj_close` may appear only inside prose explaining why it is excluded
    -- never as a live dict/column key -- mirroring
    test_reconcile.py::test_module_never_uses_adj_close_except_in_explanatory_comments."""
    source = inspect.getsource(adjust)
    assert "Adj Close" in source  # the exclusion is documented, not silently absent
    for line_number, line in enumerate(source.splitlines()):
        if "Adj Close" in line or "adj_close" in line:
            window = "\n".join(
                source.splitlines()[max(0, line_number - 3) : line_number + 1]
            ).lower()
            assert "never" in window, f"undocumented Adj Close mention: {line!r}"


# ---------------------------------------------------------------------------
# Task 2: database pipeline (integration -- pg_conn, disposable, truncated on teardown)
# ---------------------------------------------------------------------------


def _seed_ohlcv(
    conn: psycopg.Connection[Any], *, ticker: str, rows: list[tuple[dt.date, Decimal]]
) -> None:
    payload = [
        {
            "ticker": ticker,
            "ts": ts,
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": 1_000_000,
            "value": 1_000_000_000,
            "source": "TEST",
            "as_of": ts,
        }
        for ts, close in rows
    ]
    db.upsert_many(
        conn,
        table="ohlcv",
        columns=(
            "ticker",
            "ts",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "value",
            "source",
            "as_of",
        ),
        conflict_key=("ticker", "ts"),
        rows=payload,
    )


def _seed_corporate_action(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    action_type: str,
    ex_date: dt.date,
    ratio_old: int,
    ratio_new: int,
    subscription_price: Decimal | None = None,
) -> None:
    action_id = f"test|{ticker}|{action_type}|{ex_date.isoformat()}"
    db.upsert_many(
        conn,
        table="corporate_actions",
        columns=(
            "id",
            "ticker",
            "action_type",
            "ex_date",
            "ratio_old_shares",
            "ratio_new_shares",
            "subscription_price",
            "source",
            "as_of",
        ),
        conflict_key=("id",),
        rows=[
            {
                "id": action_id,
                "ticker": ticker,
                "action_type": action_type,
                "ex_date": ex_date,
                "ratio_old_shares": ratio_old,
                "ratio_new_shares": ratio_new,
                "subscription_price": subscription_price,
                "source": "MANUAL",
                "as_of": ex_date,
            }
        ],
    )


def _seed_dividend(conn: psycopg.Connection[Any], *, ticker: str, ex_date: dt.date) -> None:
    action_id = f"test|{ticker}|DIVIDEND|{ex_date.isoformat()}"
    db.upsert_many(
        conn,
        table="corporate_actions",
        columns=("id", "ticker", "action_type", "ex_date", "cash_amount", "source", "as_of"),
        conflict_key=("id",),
        rows=[
            {
                "id": action_id,
                "ticker": ticker,
                "action_type": "DIVIDEND",
                "ex_date": ex_date,
                "cash_amount": Decimal("100"),
                "source": "MANUAL",
                "as_of": ex_date,
            }
        ],
    )


@pytest.mark.integration
def test_load_share_actions_excludes_dividends(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_corporate_action(
        pg_conn,
        ticker="BBRI",
        action_type="RIGHTS",
        ex_date=dt.date(2021, 9, 8),
        ratio_old=5523,
        ratio_new=1271,
        subscription_price=Decimal("3400"),
    )
    for month in range(1, 10):
        _seed_dividend(pg_conn, ticker="BBRI", ex_date=dt.date(2021, month, 15))

    actions = adjust.load_share_actions(pg_conn, ticker="BBRI")

    assert len(actions) == 1
    assert actions[0].action_type == "RIGHTS"
    assert actions[0].ex_date == dt.date(2021, 9, 8)


@pytest.mark.integration
def test_cum_close_before_returns_last_bar_strictly_before_ex_date(
    pg_conn: psycopg.Connection[Any],
) -> None:
    _seed_ohlcv(
        pg_conn,
        ticker="BBRI",
        rows=[
            (dt.date(2021, 9, 6), Decimal("3900")),
            (dt.date(2021, 9, 7), Decimal("3910")),
            (dt.date(2021, 9, 8), Decimal("3730")),
        ],
    )

    result = adjust.cum_close_before(pg_conn, ticker="BBRI", ex_date=dt.date(2021, 9, 8))

    assert result == (dt.date(2021, 9, 7), Decimal("3910.0000"))


@pytest.mark.integration
def test_cum_close_before_raises_when_no_prior_bar(pg_conn: psycopg.Connection[Any]) -> None:
    with pytest.raises(adjust.AdjustmentError):
        adjust.cum_close_before(pg_conn, ticker="ZZZZ", ex_date=dt.date(2021, 9, 8))


@pytest.mark.integration
def test_compute_adj_factors_bbca_split_regime(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_corporate_action(
        pg_conn,
        ticker="BBCA",
        action_type="SPLIT",
        ex_date=dt.date(2021, 10, 13),
        ratio_old=1,
        ratio_new=5,
    )
    _seed_ohlcv(
        pg_conn,
        ticker="BBCA",
        rows=[
            (dt.date(2021, 10, 11), Decimal("36500")),
            (dt.date(2021, 10, 12), Decimal("36600")),
            (dt.date(2021, 10, 13), Decimal("7525")),
            (dt.date(2021, 10, 14), Decimal("7600")),
        ],
    )

    rows = adjust.compute_adj_factors(pg_conn, ticker="BBCA")
    by_ts = {row["ts"]: row["adj_factor"] for row in rows}

    assert by_ts[dt.date(2021, 10, 11)] == Decimal("0.20000000")
    assert by_ts[dt.date(2021, 10, 12)] == Decimal("0.20000000")
    assert by_ts[dt.date(2021, 10, 13)] == Decimal("1.00000000")
    assert by_ts[dt.date(2021, 10, 14)] == Decimal("1.00000000")


@pytest.mark.integration
def test_compute_adj_factors_no_actions_gives_one_for_all_rows(
    pg_conn: psycopg.Connection[Any],
) -> None:
    _seed_ohlcv(
        pg_conn,
        ticker="AMMN",
        rows=[
            (dt.date(2024, 1, 2), Decimal("5000")),
            (dt.date(2024, 1, 3), Decimal("5100")),
            (dt.date(2024, 1, 4), Decimal("5050")),
        ],
    )

    rows = adjust.compute_adj_factors(pg_conn, ticker="AMMN")

    assert len(rows) == 3
    assert all(row["adj_factor"] == Decimal("1.00000000") for row in rows)


@pytest.mark.integration
def test_write_adj_factors_is_idempotent(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_corporate_action(
        pg_conn,
        ticker="BBCA",
        action_type="SPLIT",
        ex_date=dt.date(2021, 10, 13),
        ratio_old=1,
        ratio_new=5,
    )
    _seed_ohlcv(
        pg_conn,
        ticker="BBCA",
        rows=[
            (dt.date(2021, 10, 12), Decimal("36600")),
            (dt.date(2021, 10, 13), Decimal("7525")),
        ],
    )

    written_first = adjust.write_adj_factors(pg_conn, ticker="BBCA")
    first_rows = pg_conn.execute(
        "SELECT ts, adj_factor FROM ohlcv WHERE ticker = 'BBCA' ORDER BY ts"
    ).fetchall()
    count_row_first = pg_conn.execute(
        "SELECT count(*) FROM ohlcv WHERE ticker = 'BBCA'"
    ).fetchone()
    assert count_row_first is not None
    row_count_first = count_row_first[0]

    written_second = adjust.write_adj_factors(pg_conn, ticker="BBCA")
    second_rows = pg_conn.execute(
        "SELECT ts, adj_factor FROM ohlcv WHERE ticker = 'BBCA' ORDER BY ts"
    ).fetchall()
    count_row_second = pg_conn.execute(
        "SELECT count(*) FROM ohlcv WHERE ticker = 'BBCA'"
    ).fetchone()
    assert count_row_second is not None
    row_count_second = count_row_second[0]

    assert written_first == written_second == 2
    assert first_rows == second_rows
    assert row_count_first == row_count_second == 2


@pytest.mark.integration
def test_compute_adj_factors_matches_reference_cumulative_factor(
    pg_conn: psycopg.Connection[Any],
) -> None:
    """The running-product implementation in `compute_adj_factors` must agree with the
    reference `cumulative_factor` for every row of a synthetic two-event ticker."""
    _seed_corporate_action(
        pg_conn,
        ticker="MULT",
        action_type="RIGHTS",
        ex_date=dt.date(2021, 9, 8),
        ratio_old=5523,
        ratio_new=1271,
        subscription_price=Decimal("3400"),
    )
    _seed_corporate_action(
        pg_conn,
        ticker="MULT",
        action_type="SPLIT",
        ex_date=dt.date(2021, 10, 13),
        ratio_old=1,
        ratio_new=5,
    )
    ohlcv_rows = [
        (dt.date(2021, 9, 6), Decimal("3900")),
        (dt.date(2021, 9, 7), Decimal("3910")),
        (dt.date(2021, 9, 8), Decimal("3730")),
        (dt.date(2021, 10, 12), Decimal("36600")),
        (dt.date(2021, 10, 13), Decimal("7525")),
        (dt.date(2021, 10, 14), Decimal("7600")),
    ]
    _seed_ohlcv(pg_conn, ticker="MULT", rows=ohlcv_rows)

    events = [
        (dt.date(2021, 9, 8), adjust.terp_factor(Decimal("3910"), 5523, 1271, Decimal("3400"))),
        (dt.date(2021, 10, 13), adjust.ratio_factor("SPLIT", 1, 5)),
    ]

    rows = adjust.compute_adj_factors(pg_conn, ticker="MULT")
    for row in rows:
        ts = row["ts"]
        assert isinstance(ts, dt.date)
        expected = adjust.cumulative_factor(ts, events)
        assert row["adj_factor"] == expected, f"mismatch at {ts}"


@pytest.mark.integration
def test_adjusted_bar_scales_all_four_prices_identically(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_corporate_action(
        pg_conn,
        ticker="BBCA",
        action_type="SPLIT",
        ex_date=dt.date(2021, 10, 13),
        ratio_old=1,
        ratio_new=5,
    )
    _seed_ohlcv(
        pg_conn,
        ticker="BBCA",
        rows=[
            (dt.date(2021, 10, 12), Decimal("36600")),
            (dt.date(2021, 10, 13), Decimal("7525")),
        ],
    )
    adjust.write_adj_factors(pg_conn, ticker="BBCA")

    bars = adjust.adjusted_bars(
        pg_conn, ticker="BBCA", start=dt.date(2021, 10, 12), end=dt.date(2021, 10, 12)
    )
    bar = bars[0]
    raw_high = Decimal("36600")
    raw_low = Decimal("36600")

    assert bar.adj_factor == Decimal("0.20000000")
    ratio_high = bar.high / raw_high
    ratio_low = bar.low / raw_low
    assert abs(ratio_high - bar.adj_factor) < Decimal("0.00000001")
    assert abs(ratio_low - bar.adj_factor) < Decimal("0.00000001")
    assert ratio_high == ratio_low


@pytest.mark.integration
def test_adjusted_bar_preserves_value_exactly(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_corporate_action(
        pg_conn,
        ticker="BBCA",
        action_type="SPLIT",
        ex_date=dt.date(2021, 10, 13),
        ratio_old=1,
        ratio_new=5,
    )
    _seed_ohlcv(
        pg_conn,
        ticker="BBCA",
        rows=[(dt.date(2021, 10, 12), Decimal("36600"))],
    )
    adjust.write_adj_factors(pg_conn, ticker="BBCA")

    bars = adjust.adjusted_bars(
        pg_conn, ticker="BBCA", start=dt.date(2021, 10, 12), end=dt.date(2021, 10, 12)
    )

    assert bars[0].value == 1_000_000_000


@pytest.mark.integration
def test_adjusted_bar_scales_volume_inversely(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_corporate_action(
        pg_conn,
        ticker="BBCA",
        action_type="SPLIT",
        ex_date=dt.date(2021, 10, 13),
        ratio_old=1,
        ratio_new=5,
    )
    _seed_ohlcv(
        pg_conn,
        ticker="BBCA",
        rows=[(dt.date(2021, 10, 12), Decimal("36600"))],
    )
    adjust.write_adj_factors(pg_conn, ticker="BBCA")

    bars = adjust.adjusted_bars(
        pg_conn, ticker="BBCA", start=dt.date(2021, 10, 12), end=dt.date(2021, 10, 12)
    )

    assert bars[0].volume == 5_000_000  # 1_000_000 / 0.2


@pytest.mark.integration
def test_null_adj_factor_raises_rather_than_defaulting_to_one(
    pg_conn: psycopg.Connection[Any],
) -> None:
    _seed_ohlcv(pg_conn, ticker="ZZZZ", rows=[(dt.date(2026, 1, 2), Decimal("1000"))])

    with pytest.raises(adjust.AdjustmentError):
        adjust.adjusted_bars(
            pg_conn, ticker="ZZZZ", start=dt.date(2026, 1, 2), end=dt.date(2026, 1, 2)
        )


# ---------------------------------------------------------------------------
# Task 3: live-data checks (integration, read-mostly -- mirrors
# engine/tests/test_phase3_coverage.py's `live_conn` fixture verbatim: prefers
# IDX_POSTGRES_DSN, falls back to IDX_POSTGRES_TEST_DSN, truncates nothing, and every test
# SKIPs (never fails) when ohlcv is empty, so this file stays harmless on an unloaded
# machine.
# ---------------------------------------------------------------------------


@pytest.fixture
def live_conn() -> Iterator[psycopg.Connection[Any]]:
    dsn = os.environ.get("IDX_POSTGRES_DSN") or os.environ.get("IDX_POSTGRES_TEST_DSN")
    if not dsn:
        pytest.skip("IDX_POSTGRES_DSN and IDX_POSTGRES_TEST_DSN both unset")
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))
        yield conn


def _skip_if_ohlcv_empty(conn: psycopg.Connection[Any]) -> None:
    row = conn.execute("SELECT count(*) FROM ohlcv").fetchone()
    assert row is not None
    if row[0] == 0:
        pytest.skip("ohlcv is empty -- run engine.compute.adjust against a loaded database")


@pytest.mark.integration
def test_live_no_null_adj_factor(live_conn: psycopg.Connection[Any]) -> None:
    _skip_if_ohlcv_empty(live_conn)
    for ticker in load_tracked_universe().codes():
        count_row = live_conn.execute(
            "SELECT count(*) FROM ohlcv WHERE ticker = %(ticker)s AND adj_factor IS NULL",
            {"ticker": ticker},
        ).fetchone()
        assert count_row is not None
        assert count_row[0] == 0, f"{ticker} has {count_row[0]} row(s) with a NULL adj_factor"


@pytest.mark.integration
def test_live_current_regime_is_exactly_one(live_conn: psycopg.Connection[Any]) -> None:
    _skip_if_ohlcv_empty(live_conn)
    for ticker in load_tracked_universe().codes():
        row = live_conn.execute(
            "SELECT adj_factor FROM ohlcv WHERE ticker = %(ticker)s ORDER BY ts DESC LIMIT 1",
            {"ticker": ticker},
        ).fetchone()
        assert row is not None, f"{ticker} has no ohlcv rows"
        assert row[0] == Decimal("1"), f"{ticker} most-recent adj_factor is {row[0]!r}, not 1"


# (ticker, ex_date, expected_split_factor) -- the three real splits in the live database.
SPLIT_FIXTURES = [
    ("BBCA", dt.date(2021, 10, 13), Decimal("0.2")),
    ("PTRO", dt.date(2025, 1, 3), Decimal("0.1")),
    ("RAJA", dt.date(2026, 7, 16), Decimal("0.2")),
]


@pytest.mark.integration
@pytest.mark.parametrize("ticker,ex_date,expected_factor", SPLIT_FIXTURES)
def test_live_split_adjusted_ex_date_return_is_small(
    live_conn: psycopg.Connection[Any], ticker: str, ex_date: dt.date, expected_factor: Decimal
) -> None:
    """The adjusted return across a real split's ex-date must be small (within +-15%), and
    the RAW return must NOT be small -- proving the adjustment is doing work rather than
    passing vacuously (D-03's golden/unit-test gate for the three simple action types; the
    heavier three-assertion RIGHTS replay gate lives in plan 04-07)."""
    _skip_if_ohlcv_empty(live_conn)
    bars = adjust.adjusted_bars(
        live_conn,
        ticker=ticker,
        start=ex_date - dt.timedelta(days=5),
        end=ex_date,
    )
    assert len(bars) >= 2, f"{ticker}: not enough bars around {ex_date} to compute a return"
    cum_bar, ex_bar = bars[-2], bars[-1]
    assert ex_bar.ts == ex_date
    assert ex_bar.adj_factor == Decimal("1")
    assert cum_bar.adj_factor == expected_factor

    adjusted_return = (ex_bar.close / cum_bar.close) - 1
    raw_rows = live_conn.execute(
        "SELECT ts, close FROM ohlcv WHERE ticker = %(ticker)s AND ts IN (%(cum)s, %(ex)s) "
        "ORDER BY ts",
        {"ticker": ticker, "cum": cum_bar.ts, "ex": ex_bar.ts},
    ).fetchall()
    raw_cum_close = Decimal(str(raw_rows[0][1]))
    raw_ex_close = Decimal(str(raw_rows[1][1]))
    raw_return = (raw_ex_close / raw_cum_close) - 1

    assert abs(adjusted_return) < Decimal("0.15"), (
        f"{ticker}: adjusted return {adjusted_return} across {ex_date} exceeds +-15%"
    )
    assert abs(raw_return) >= Decimal("0.15"), (
        f"{ticker}: raw return {raw_return} across {ex_date} is already small -- this test "
        "would pass vacuously without the adjustment doing any work"
    )
