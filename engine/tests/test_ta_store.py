"""TA-01 / TA-23 / D-03: engine.ta.store contract tests (hermetic) and integration tests."""
from __future__ import annotations

import datetime as dt
import inspect
import os
from decimal import Decimal
from typing import Any, cast

import psycopg
import pytest

from engine.compute.version import TA_ENGINE_VER
from engine.etl import db
from engine.ta import store
from engine.ta.pivots import confirmed_as_of, pivots_from_bars
from engine.ta.types import TA_PIVOT_COLUMNS, TIMEFRAMES, Timeframe
from engine.tests.ta_fixtures import load_replay_bars, load_replay_trading_days
from engine.tests.test_trigger_replay import FIXTURES_DIR as REPLAY_DIR
from engine.tests.test_trigger_replay import _seed_fixture_file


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


# ---------------------------------------------------------------------------
# Integration (need --run-integration and IDX_POSTGRES_TEST_DSN)
# ---------------------------------------------------------------------------

AS_OF = dt.date(2026, 7, 31)


def _seed_bbca(conn: psycopg.Connection[Any]) -> None:
    _seed_fixture_file(conn, REPLAY_DIR / "index_daily.json")
    _seed_fixture_file(conn, REPLAY_DIR / "ohlcv_BBCA.json")


def _pure(tf: Timeframe) -> list[Any]:
    return pivots_from_bars(
        load_replay_bars("BBCA"),
        timeframe=tf,
        as_of=AS_OF,
        trading_days=load_replay_trading_days(),
    )


def _all_rows(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
    return conn.execute(
        "SELECT ticker, timeframe, formation_date, kind, confirmed_date, price, ta_engine_ver "
        "FROM ta_pivots ORDER BY timeframe, formation_date, kind"
    ).fetchall()


@pytest.mark.integration
def test_write_matches_pure_computation(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_bbca(pg_conn)
    counts = store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    for tf in TIMEFRAMES:
        pure = _pure(tf)
        assert counts[tf] == len(pure)
        assert store.pivots_as_of(pg_conn, ticker="BBCA", timeframe=tf, as_of=AS_OF) == pure


@pytest.mark.integration
def test_every_row_stamped(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_bbca(pg_conn)
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    assert pg_conn.execute("SELECT count(*) FROM ta_pivots").fetchone()[0] > 0  # type: ignore[index]
    for col, expected in (
        ("ta_engine_ver", {TA_ENGINE_VER}),
        ("source", {"COMPUTED"}),
        ("computed_as_of", {AS_OF}),
    ):
        got = {r[0] for r in pg_conn.execute(f"SELECT DISTINCT {col} FROM ta_pivots").fetchall()}
        assert got == expected
    bad = pg_conn.execute(
        "SELECT count(*) FROM ta_pivots WHERE confirmed_date <= formation_date"
    ).fetchone()
    assert bad is not None and bad[0] == 0


@pytest.mark.integration
def test_accessor_matches_in_memory_twin_on_many_dates(
    pg_conn: psycopg.Connection[Any],
) -> None:
    _seed_bbca(pg_conn)
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    days = [d for d in load_replay_trading_days() if d <= AS_OF][-120:]
    dates = [*days[::10], AS_OF]
    for tf in TIMEFRAMES:
        full = _pure(tf)
        for d in dates:
            assert store.pivots_as_of(
                pg_conn, ticker="BBCA", timeframe=tf, as_of=d
            ) == confirmed_as_of(full, d)


@pytest.mark.integration
def test_unconfirmed_pivot_absent_until_confirmed(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_bbca(pg_conn)
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    p = _pure("daily")[0]
    before = store.pivots_as_of(
        pg_conn, ticker="BBCA", timeframe="daily", as_of=p.formation_date
    )
    after = store.pivots_as_of(
        pg_conn, ticker="BBCA", timeframe="daily", as_of=p.confirmed_date
    )
    assert p not in before
    assert p in after


@pytest.mark.integration
def test_rewrite_removes_ghosts(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_bbca(pg_conn)
    ghost = dict(zip(
        TA_PIVOT_COLUMNS,
        ("BBCA", "daily", dt.date(2025, 1, 2), "high", dt.date(2025, 1, 6), Decimal("1"),
         TA_ENGINE_VER, "COMPUTED", dt.date(2025, 1, 6)),
        strict=True,
    ))
    db.upsert_many(
        pg_conn, table="ta_pivots", columns=TA_PIVOT_COLUMNS,
        conflict_key=store.CONFLICT_KEY, rows=[ghost],
    )
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    n = pg_conn.execute(
        "SELECT count(*) FROM ta_pivots WHERE price = 1 AND formation_date = %(d)s",
        {"d": dt.date(2025, 1, 2)},
    ).fetchone()
    assert n is not None and n[0] == 0


@pytest.mark.integration
def test_rewrite_after_adj_factor_change_updates_price(
    pg_conn: psycopg.Connection[Any],
) -> None:
    _seed_bbca(pg_conn)
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    old = store.pivots_as_of(pg_conn, ticker="BBCA", timeframe="daily", as_of=AS_OF)
    assert old
    pg_conn.execute("UPDATE ohlcv SET adj_factor = 0.5 WHERE ticker = 'BBCA'")
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    new = store.pivots_as_of(pg_conn, ticker="BBCA", timeframe="daily", as_of=AS_OF)
    assert len(new) == len(old)
    for o, n in zip(old, new, strict=True):
        assert (n.formation_date, n.confirmed_date, n.kind) == (
            o.formation_date, o.confirmed_date, o.kind,
        )
        assert n.price == (o.price * Decimal("0.5")).quantize(Decimal("0.0001"))


@pytest.mark.integration
def test_write_is_idempotent(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_bbca(pg_conn)
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    first = _all_rows(pg_conn)
    store.write_ta_pivots(pg_conn, ticker="BBCA", as_of=AS_OF)
    assert _all_rows(pg_conn) == first


@pytest.mark.integration
def test_cli_writes_and_prints_stamp(
    pg_conn: psycopg.Connection[Any], capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_bbca(pg_conn)
    dsn = os.environ["IDX_POSTGRES_TEST_DSN"]
    assert store.main(["prog", "--tickers", "BBCA", "--dsn", dsn]) == 0
    out = capsys.readouterr().out
    assert "BBCA:" in out and f"ta_engine_ver={TA_ENGINE_VER}" in out
    assert _all_rows(pg_conn)

    pg_conn.execute("TRUNCATE ta_pivots")
    assert store.main(["prog", "--tickers", "BBCA", "--dsn", dsn, "--dry-run"]) == 0
    n = pg_conn.execute("SELECT count(*) FROM ta_pivots").fetchone()
    assert n is not None and n[0] == 0


@pytest.mark.integration
def test_cli_skips_ticker_without_data(
    pg_conn: psycopg.Connection[Any], capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_bbca(pg_conn)
    dsn = os.environ["IDX_POSTGRES_TEST_DSN"]
    assert store.main(["prog", "--tickers", "ZZZZ,BBCA", "--dsn", dsn]) == 0
    assert "ZZZZ: no ohlcv rows -- skipped" in capsys.readouterr().out
