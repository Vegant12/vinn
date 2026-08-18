"""engine/tests/test_trigger_engine.py -- TRIG-01..07, live-Postgres orchestration and
idempotency tests. Everything here is `@pytest.mark.integration` (needs `pg_conn`) -- seeds
through `db.upsert_many` and the real `write_adj_factors`/`write_indicators` production
functions, then calls the REAL `engine.triggers.engine.evaluate_date`/`write_date`, mirroring
`engine/tests/test_risk_engine.py`'s and `engine/tests/test_ca_replay.py`'s seed-then-call-the-
real-pipeline discipline.

The synthetic TEST series is a deterministic alternating +1/-1 IDR walk around a 1000 IDR base,
chosen (and verified offline against the real `compute_from_bars`/`floors_from_bars` functions
before this file was written) to be provably quiet: every day's move is exactly 2 IDR against a
matching 2 IDR floor and a ~2 IDR*1.5 sigma threshold, RSI oscillates in a tight band around 50,
volume and turnover are constant, and open always equals the prior close (zero gap). This is
what makes `test_quiet_day_still_writes_a_run_row` a genuine assertion rather than a coin flip.
"""
from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import frontmatter
import psycopg
import pytest

from engine.compute import indicators as indicators_module
from engine.compute.adjust import write_adj_factors
from engine.etl import db
from engine.journal.frontmatter_io import HANDLER
from engine.risk.portfolio import PortfolioValue
from engine.schema.mute import Mute
from engine.schema.trigger import TRIGGER_IDS
from engine.triggers import engine as trigger_engine
from engine.triggers.positions import load_holdings

HISTORY_DAYS = 90
LOOKAHEAD_DAYS = 10
DAY = dt.date(2026, 6, 15)
NON_TRADING_DAY = DAY - dt.timedelta(days=45)
PORTFOLIO = PortfolioValue(total_equity_idr=500_000_000_000, as_of=DAY)


# --- seeding helpers ---------------------------------------------------------------------


def _all_dates() -> list[dt.date]:
    """Consecutive calendar days from (DAY - HISTORY_DAYS + 1) through (DAY + LOOKAHEAD_DAYS),
    excluding NON_TRADING_DAY -- a calendar gap sitting inside the loaded [min, max] range with
    no row, mirroring engine/tests/test_risk_engine.py's own NON_TRADING_DAY construction. Real
    weekday/Lebaran structure is irrelevant here: "was this a trading day?" is row presence
    (DATA-08), and this suite exercises exactly that oracle, not a real calendar."""
    start = DAY - dt.timedelta(days=HISTORY_DAYS - 1)
    end = DAY + dt.timedelta(days=LOOKAHEAD_DAYS)
    dates: list[dt.date] = []
    cur = start
    while cur <= end:
        if cur != NON_TRADING_DAY:
            dates.append(cur)
        cur += dt.timedelta(days=1)
    return dates


def _history_dates() -> list[dt.date]:
    return [d for d in _all_dates() if d <= DAY]


def _seed_index_daily(conn: psycopg.Connection[Any]) -> None:
    rows = [
        {
            "index_code": "COMPOSITE", "ts": ts, "close": Decimal("7000.0000"),
            "source": "TEST", "as_of": ts,
        }
        for ts in _all_dates()
    ]
    db.upsert_many(
        conn, table="index_daily", columns=("index_code", "ts", "close", "source", "as_of"),
        conflict_key=("index_code", "ts"), rows=rows,
    )


def _seed_ohlcv_alternating(
    conn: psycopg.Connection[Any], *, ticker: str, dates: list[dt.date], base: Decimal
) -> None:
    """A deterministic +1/-1 IDR alternating walk -- see module docstring for why this shape
    is provably quiet under every price/volume rule."""
    rows = []
    prev_close: Decimal | None = None
    for i, ts in enumerate(dates):
        close = base + (1 if i % 2 == 0 else -1)
        open_ = prev_close if prev_close is not None else close
        rows.append(
            {
                "ticker": ticker, "ts": ts,
                "open": open_, "high": max(open_, close), "low": min(open_, close),
                "close": close, "volume": 1_000_000, "value": 5_000_000_000_000,
                "source": "TEST", "as_of": ts,
            }
        )
        prev_close = close
    db.upsert_many(
        conn, table="ohlcv",
        columns=("ticker", "ts", "open", "high", "low", "close", "volume", "value",
                  "source", "as_of"),
        conflict_key=("ticker", "ts"), rows=rows,
    )


def _seed_ohlcv_no_adj_factor(
    conn: psycopg.Connection[Any], *, ticker: str, dates: list[dt.date], base: Decimal
) -> None:
    """Rows with NO `write_adj_factors` call -- `adj_factor` stays NULL, so
    `adjusted_bars`/`compute_floors` raise `AdjustmentError` for this ticker, exercising
    evaluate_date's per-ticker isolation (T-05-30)."""
    _seed_ohlcv_alternating(conn, ticker=ticker, dates=dates, base=base)


def _seed_ticker_flags(conn: psycopg.Connection[Any], *, ticker: str, day: dt.date) -> None:
    row: dict[str, object] = {
        "ticker": ticker, "ts": day, "uma": False, "suspended": False,
        "special_notation": [], "full_call_auction": False, "listing_board": "Main",
        "auto_rejection_regime": None, "limit_hit": "NONE", "source": "TEST", "as_of": day,
    }
    db.upsert_many(
        conn, table="ticker_flags", columns=tuple(row), conflict_key=("ticker", "ts"), rows=[row],
    )


def _position_metadata(
    *,
    ticker: str,
    weight_pct: float = 5.0,
    last_reviewed: dt.date = DAY,
    buy_zone: list[float] | None = None,
    stop: float | None = None,
    targets: list[float] | None = None,
) -> dict[str, object]:
    metadata: dict[str, object] = {
        "ticker": ticker,
        "security_id": str(uuid.uuid4()),
        "name": f"{ticker} Test Co",
        "sector": "Financials",
        "status": "HOLDING",
        "first_covered": dt.date(2020, 1, 1),
        "last_reviewed": last_reviewed,
        "model_version": "test-1.0.0",
        "rating": "HOLD",
        "conviction": 3,
        "thesis_status": "INTACT",
        "analyst_coverage": "THIN",
        "horizon_days": 365,
        "position_cap_pct": 30.0,
        "current_weight_pct": weight_pct,
        "invalidators": ["synthetic test invalidator"],
    }
    if buy_zone is not None:
        metadata["buy_zone"] = buy_zone
    if stop is not None:
        metadata["stop"] = stop
    if targets is not None:
        metadata["targets"] = targets
    return metadata


def _write_position(path: Path, metadata: dict[str, object]) -> None:
    post = frontmatter.Post("Synthetic test position.\n")
    post.metadata = metadata
    text = frontmatter.dumps(post, handler=HANDLER)
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def _seed_test_ticker(conn: psycopg.Connection[Any]) -> None:
    dates = _history_dates()
    _seed_ohlcv_alternating(conn, ticker="TEST", dates=dates, base=Decimal("1000"))
    write_adj_factors(conn, ticker="TEST")
    indicators_module.write_indicators(conn, ticker="TEST", start=dates[0], end=DAY)
    _seed_ticker_flags(conn, ticker="TEST", day=DAY)
    _seed_ticker_flags(conn, ticker="TEST", day=dates[-2])


def _seed_book(conn: psycopg.Connection[Any], *, tmp_path: Path) -> Path:
    """Seed index_daily + TEST's full history/indicators/flags, and write positions/TEST.md.
    Returns the repo root (`tmp_path`) that `load_holdings` should be pointed at."""
    _seed_index_daily(conn)
    _seed_test_ticker(conn)

    positions_dir = tmp_path / "positions"
    positions_dir.mkdir(exist_ok=True)
    _write_position(positions_dir / "TEST.md", _position_metadata(ticker="TEST"))
    return tmp_path


def _add_bad_ticker(conn: psycopg.Connection[Any], *, tmp_path: Path) -> None:
    """A second HOLDING, BADX, whose ohlcv rows carry a NULL adj_factor -- compute_floors ->
    adjusted_bars raises AdjustmentError for this ticker, uncaught until evaluate_date's
    per-ticker try/except (T-05-30)."""
    dates = _history_dates()
    _seed_ohlcv_no_adj_factor(conn, ticker="BADX", dates=dates, base=Decimal("2000"))
    positions_dir = tmp_path / "positions"
    _write_position(
        positions_dir / "BADX.md",
        _position_metadata(
            ticker="BADX", buy_zone=[1800.0, 1900.0], stop=1700.0, targets=[2200.0, 2400.0]
        ),
    )


def _triggers_rows(conn: psycopg.Connection[Any], day: dt.date = DAY) -> list[tuple[Any, ...]]:
    return conn.execute(
        "SELECT ticker, trigger_id, always_escalates, muted, evidence FROM triggers "
        "WHERE ts = %(day)s ORDER BY ticker, trigger_id",
        {"day": day},
    ).fetchall()


def _trigger_run_row(conn: psycopg.Connection[Any], day: dt.date = DAY) -> tuple[Any, ...] | None:
    return conn.execute(
        "SELECT tickers_evaluated, trigger_count, muted_count, unevaluable_count "
        "FROM trigger_runs WHERE ts = %(day)s",
        {"day": day},
    ).fetchone()


def _set_rsi(conn: psycopg.Connection[Any], *, ticker: str, day: dt.date, rsi14: float) -> None:
    """Direct surgical override for a single field, mirroring
    engine/tests/test_risk_engine.py's raw DELETE-for-a-negative-path idiom -- production
    code never writes indicators this way (engine.compute.indicators.write_indicators is the
    only writer); this is test setup only, engineering a FIRED T_RSI deterministically."""
    conn.execute(
        "UPDATE indicators SET rsi14 = %(rsi14)s WHERE ticker = %(ticker)s AND ts = %(day)s",
        {"rsi14": Decimal(str(rsi14)), "ticker": ticker, "day": day},
    )


# --- tests ---------------------------------------------------------------------------


@pytest.mark.integration
def test_quiet_day_still_writes_a_run_row(pg_conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    repo_root = _seed_book(pg_conn, tmp_path=tmp_path)
    holdings = load_holdings(repo_root)
    trigger_engine.write_date(pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO)

    run_row = _trigger_run_row(pg_conn)
    assert run_row is not None
    tickers_evaluated, trigger_count, muted_count, unevaluable_count = run_row
    assert tickers_evaluated == 1
    assert trigger_count == 0
    assert muted_count == 0

    assert _triggers_rows(pg_conn) == []


@pytest.mark.integration
def test_evaluate_date_covers_every_rule_for_every_holding(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    repo_root = _seed_book(pg_conn, tmp_path=tmp_path)
    holdings = load_holdings(repo_root)
    outcome = trigger_engine.evaluate_date(
        pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO
    )

    assert len(outcome.results["TEST"]) == 17
    assert {result.trigger_id for result in outcome.results["TEST"]} == set(TRIGGER_IDS)


@pytest.mark.integration
def test_fired_trigger_persists_with_its_evidence(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    repo_root = _seed_book(pg_conn, tmp_path=tmp_path)
    _set_rsi(pg_conn, ticker="TEST", day=DAY, rsi14=85.0)

    holdings = load_holdings(repo_root)
    trigger_engine.write_date(pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO)

    rows = _triggers_rows(pg_conn)
    rsi_rows = [row for row in rows if row[1] == "T_RSI"]
    assert len(rsi_rows) == 1
    ticker, trigger_id, always_escalates, muted, evidence = rsi_rows[0]
    assert ticker == "TEST"
    assert always_escalates is False
    assert muted is False
    assert "rsi14" in evidence


@pytest.mark.integration
def test_muted_trigger_is_recorded_but_not_counted(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    repo_root = _seed_book(pg_conn, tmp_path=tmp_path)
    _set_rsi(pg_conn, ticker="TEST", day=DAY, rsi14=85.0)

    mutes = (
        Mute(
            ticker="TEST", trigger_id="T_RSI",
            added=DAY - dt.timedelta(days=1), expiry=DAY + dt.timedelta(days=1),
            reason="test mute covering DAY",
        ),
    )

    holdings = load_holdings(repo_root)
    trigger_engine.write_date(
        pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO, mutes=mutes
    )

    rows = _triggers_rows(pg_conn)
    rsi_rows = [row for row in rows if row[1] == "T_RSI"]
    assert len(rsi_rows) == 1
    assert rsi_rows[0][3] is True  # muted

    run_row = _trigger_run_row(pg_conn)
    assert run_row is not None
    _, trigger_count, muted_count, _ = run_row
    assert trigger_count == 0
    assert muted_count == 1


@pytest.mark.integration
def test_rerun_is_idempotent(pg_conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    repo_root = _seed_book(pg_conn, tmp_path=tmp_path)
    _set_rsi(pg_conn, ticker="TEST", day=DAY, rsi14=85.0)
    holdings = load_holdings(repo_root)

    trigger_engine.write_date(pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO)
    first_triggers = pg_conn.execute(
        "SELECT count(*) FROM triggers WHERE ts = %(day)s", {"day": DAY}
    ).fetchone()
    first_runs = pg_conn.execute(
        "SELECT count(*) FROM trigger_runs WHERE ts = %(day)s", {"day": DAY}
    ).fetchone()

    trigger_engine.write_date(pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO)
    second_triggers = pg_conn.execute(
        "SELECT count(*) FROM triggers WHERE ts = %(day)s", {"day": DAY}
    ).fetchone()
    second_runs = pg_conn.execute(
        "SELECT count(*) FROM trigger_runs WHERE ts = %(day)s", {"day": DAY}
    ).fetchone()

    assert first_triggers == second_triggers
    assert first_runs == second_runs == (1,)


@pytest.mark.integration
def test_rerun_after_a_rule_stops_firing_removes_the_stale_row(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    repo_root = _seed_book(pg_conn, tmp_path=tmp_path)
    _set_rsi(pg_conn, ticker="TEST", day=DAY, rsi14=85.0)
    holdings = load_holdings(repo_root)

    trigger_engine.write_date(pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO)
    assert len(_triggers_rows(pg_conn)) == 1

    _set_rsi(pg_conn, ticker="TEST", day=DAY, rsi14=50.0)
    trigger_engine.write_date(pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO)

    assert _triggers_rows(pg_conn) == []


@pytest.mark.integration
def test_sold_position_is_never_evaluated(pg_conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    repo_root = _seed_book(pg_conn, tmp_path=tmp_path)
    sold_metadata = _position_metadata(ticker="SOLD")
    sold_metadata["status"] = "SOLD"
    sold_metadata["current_weight_pct"] = 0.0
    sold_metadata["exit_date"] = DAY
    sold_metadata["exit_reason"] = "synthetic test exit"
    sold_metadata["final_return_pct"] = -1.0
    sold_metadata["thesis_outcome"] = "MIXED"
    sold_metadata["lessons_learned"] = "synthetic test lesson"
    _write_position(repo_root / "positions" / "SOLD.md", sold_metadata)

    holdings = load_holdings(repo_root)
    assert {position.ticker for position in holdings} == {"TEST"}

    outcome = trigger_engine.write_date(
        pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO
    )
    assert outcome.tickers_evaluated == 1
    assert not any(row.ticker == "SOLD" for row in outcome.fired)
    assert not any(row[0] == "SOLD" for row in _triggers_rows(pg_conn))


@pytest.mark.integration
def test_non_trading_day_raises(pg_conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    repo_root = _seed_book(pg_conn, tmp_path=tmp_path)
    holdings = load_holdings(repo_root)
    with pytest.raises(ValueError, match=NON_TRADING_DAY.isoformat()):
        trigger_engine.evaluate_date(
            pg_conn, day=NON_TRADING_DAY, holdings=holdings, portfolio=PORTFOLIO
        )


@pytest.mark.integration
def test_unevaluable_commodity_is_counted_every_date(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    repo_root = _seed_book(pg_conn, tmp_path=tmp_path)
    holdings = load_holdings(repo_root)
    outcome = trigger_engine.evaluate_date(
        pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO
    )

    assert outcome.run.unevaluable_count >= 1
    commodity_result = next(
        result for result in outcome.results["TEST"] if result.trigger_id == "T_COMMODITY"
    )
    assert commodity_result.status == "UNEVALUABLE"


@pytest.mark.integration
def test_one_bad_ticker_does_not_abort_the_date(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    repo_root = _seed_book(pg_conn, tmp_path=tmp_path)
    _add_bad_ticker(pg_conn, tmp_path=tmp_path)

    holdings = load_holdings(repo_root)
    assert {position.ticker for position in holdings} == {"TEST", "BADX"}

    outcome = trigger_engine.evaluate_date(
        pg_conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO
    )

    assert outcome.tickers_evaluated == 2
    assert len(outcome.results["BADX"]) == 17
    assert all(result.status == "UNEVALUABLE" for result in outcome.results["BADX"])

    # The good ticker's results are unaffected by the bad one.
    assert len(outcome.results["TEST"]) == 17
    assert all(result.status != "FIRED" for result in outcome.results["TEST"])
