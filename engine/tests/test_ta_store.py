"""TA-01 / TA-23 / D-03: engine.ta.store contract tests (hermetic) and integration tests."""
from __future__ import annotations

import datetime as dt
import inspect
from typing import Any, cast

import pytest

from engine.ta import store


class _ExplodingConn:
    def execute(self, *args: object, **kwargs: object) -> object:
        raise AssertionError("conn touched before validation")

    def transaction(self, *args: object, **kwargs: object) -> object:
        raise AssertionError("conn touched before validation")


def _conn() -> Any:
    return cast(Any, _ExplodingConn())


def test_store_source_has_no_hand_written_insert() -> None:
    src = inspect.getsource(store)
    assert "INSERT INTO" not in src
    assert "db.upsert_many" in inspect.getsource(store.write_ta_pivots)
    assert src.count("DELETE FROM") == 1
    assert "date.today" not in src


def test_pivots_as_of_signature_is_keyword_only_without_defaults() -> None:
    params = inspect.signature(store.pivots_as_of).parameters
    for name in ("ticker", "timeframe", "as_of"):
        assert params[name].kind is inspect.Parameter.KEYWORD_ONLY
        assert params[name].default is inspect.Parameter.empty


def test_pivots_as_of_filters_on_confirmed_date_only() -> None:
    src = inspect.getsource(store.pivots_as_of)
    assert "confirmed_date <= %(as_of)s" in src
    where_clause = src.split("WHERE", 1)[1].split("ORDER BY", 1)[0]
    assert "formation_date" not in where_clause


@pytest.mark.parametrize("ticker", ["bbca", "BBCA; DROP TABLE x", "BBC", ""])
def test_invalid_ticker_rejected_before_touching_conn(ticker: str) -> None:
    with pytest.raises(ValueError):
        store.pivots_as_of(
            _conn(), ticker=ticker, timeframe="daily", as_of=dt.date(2026, 7, 31)
        )
    with pytest.raises(ValueError):
        store.compute_ta_pivots(_conn(), ticker=ticker, as_of=dt.date(2026, 7, 31))


def test_invalid_timeframe_rejected_before_touching_conn() -> None:
    with pytest.raises(ValueError):
        store.pivots_as_of(
            _conn(), ticker="BBCA", timeframe=cast(Any, "hourly"), as_of=dt.date(2026, 7, 31)
        )


@pytest.mark.parametrize("as_of", [dt.datetime(2026, 7, 31, 1, 2), "2026-07-31", None])
def test_invalid_as_of_rejected_before_touching_conn(as_of: object) -> None:
    with pytest.raises(TypeError):
        store.pivots_as_of(_conn(), ticker="BBCA", timeframe="daily", as_of=cast(Any, as_of))
    with pytest.raises(TypeError):
        store.compute_ta_pivots(_conn(), ticker="BBCA", as_of=cast(Any, as_of))
