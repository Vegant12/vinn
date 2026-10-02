"""engine/tests/test_risk_engine.py -- RISK-01..06 orchestrator, live-Postgres integration
tests. Everything here is `@pytest.mark.integration` (needs `pg_conn`) -- seeds through
`db.upsert_many` and real `positions/*.md`-shaped files only, then calls the REAL
`build_book`/`evaluate_date`/`write_date`, mirroring `engine/tests/test_ca_replay.py`'s
seed-then-call-the-real-pipeline discipline.
"""
from __future__ import annotations

import datetime as dt
import random
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import frontmatter
import psycopg
import pytest

from engine.etl import db
from engine.journal.frontmatter_io import HANDLER
from engine.risk import engine as risk_engine
from engine.risk.portfolio import PortfolioValue
from engine.schema.risk_verdict import CHECK_IDS

TICKERS = ("AAAA", "BBBB", "CCCC")
SECTORS = {"AAAA": "Energy", "BBBB": "Financials", "CCCC": "Industrials"}
DAY = dt.date(2026, 6, 15)  # a Monday
PORTFOLIO = PortfolioValue(total_equity_idr=500_000_000_000, as_of=DAY)

# A calendar gap deliberately left un-inserted into index_daily, inside the loaded
# [min, max] range -- used by test_non_trading_day_raises. Not a weekend by construction;
# just a date this module never calls _seed_index_daily for.
NON_TRADING_DAY = DAY - dt.timedelta(days=45)


# --- seeding helpers ---------------------------------------------------------------------


def _calendar_dates(end: dt.date, n: int) -> list[dt.date]:
    """`n` consecutive calendar days ending at `end`, EXCLUDING NON_TRADING_DAY -- so the
    gap sits inside the loaded [min, max] range without a row, the CalendarRangeError-vs-
    "not a trading day" distinction engine/etl/calendar.py's own docstring describes."""
    all_dates = [end - dt.timedelta(days=i) for i in range(n - 1, -1, -1)]
    return [d for d in all_dates if d != NON_TRADING_DAY]


def _seed_index_daily(conn: psycopg.Connection[Any], dates: list[dt.date]) -> None:
    rows = [
        {"index_code": "COMPOSITE", "ts": ts, "close": Decimal("7000.0000"),
         "source": "TEST", "as_of": ts}
        for ts in dates
    ]
    db.upsert_many(
        conn, table="index_daily", columns=("index_code", "ts", "close", "source", "as_of"),
        conflict_key=("index_code", "ts"), rows=rows,
    )


def _synthetic_closes(seed: int, dates: list[dt.date]) -> list[Decimal]:
    """A small independent random walk per ticker -- deterministic per `seed`, so
    pairwise correlation among AAAA/BBBB/CCCC stays well under RISK-05's 0.75 threshold on
    every run (three independently-seeded i.i.d. walks over 120+ observations)."""
    rng = random.Random(seed)
    price = Decimal("1000.0000")
    out: list[Decimal] = []
    for _ in dates:
        pct = Decimal(str(round(rng.uniform(-0.02, 0.02), 6)))
        price = (price * (1 + pct)).quantize(Decimal("0.0001"))
        out.append(price)
    return out


def _seed_ohlcv(
    conn: psycopg.Connection[Any], *, ticker: str, dates: list[dt.date], seed: int
) -> None:
    closes = _synthetic_closes(seed, dates)
    rows = [
        {
            "ticker": ticker, "ts": ts,
            "open": close, "high": close, "low": close, "close": close,
            "volume": 1_000_000, "value": int(close) * 1_000_000,
            "adj_factor": Decimal("1.00000000"),
            "source": "TEST", "as_of": ts,
        }
        for ts, close in zip(dates, closes, strict=True)
    ]
    db.upsert_many(
        conn, table="ohlcv",
        columns=("ticker", "ts", "open", "high", "low", "close", "volume", "value",
                  "adj_factor", "source", "as_of"),
        conflict_key=("ticker", "ts"), rows=rows,
    )


def _seed_indicators(
    conn: psycopg.Connection[Any], *, ticker: str, day: dt.date,
    adtv20_idr: int | None = 999_000_000_000,
) -> None:
    row: dict[str, object] = {
        "ticker": ticker, "ts": day, "engine_ver": "test-1.0.0",
        "adtv20_idr": adtv20_idr,
        "adtv20_source": "MEDIAN_OF_IDX_REPORTED_VALUE" if adtv20_idr is not None else None,
        "source": "TEST", "as_of": day,
    }
    db.upsert_many(
        conn, table="indicators", columns=tuple(row), conflict_key=("ticker", "ts"), rows=[row],
    )


def _seed_ticker_flags(
    conn: psycopg.Connection[Any], *, ticker: str, day: dt.date, **overrides: object
) -> None:
    row: dict[str, object] = {
        "ticker": ticker, "ts": day, "uma": False, "suspended": False,
        "special_notation": [], "full_call_auction": False, "listing_board": "Main",
        "auto_rejection_regime": None, "limit_hit": None, "source": "TEST", "as_of": day,
    }
    row.update(overrides)
    db.upsert_many(
        conn, table="ticker_flags", columns=tuple(row), conflict_key=("ticker", "ts"), rows=[row],
    )


def _position_metadata(
    *, ticker: str, sector: str, weight_pct: float, cap_pct: float = 30.0
) -> dict[str, object]:
    return {
        "ticker": ticker,
        "security_id": str(uuid.uuid4()),
        "name": f"{ticker} Test Co",
        "sector": sector,
        "status": "HOLDING",
        "first_covered": dt.date(2025, 1, 1),
        "last_reviewed": DAY,
        "model_version": "test-1.0.0",
        "rating": "HOLD",
        "conviction": 3,
        "thesis_status": "INTACT",
        "analyst_coverage": "THIN",
        "horizon_days": 365,
        "position_cap_pct": cap_pct,
        "current_weight_pct": weight_pct,
        "invalidators": ["synthetic test invalidator"],
    }


def _write_position(path: Path, metadata: dict[str, object]) -> None:
    post = frontmatter.Post("Synthetic test position.\n")
    post.metadata = metadata
    text = frontmatter.dumps(post, handler=HANDLER)
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def _seed_full_book(
    conn: psycopg.Connection[Any], *, tmp_path: Path, weights: dict[str, float] | None = None
) -> tuple[Path, list[dt.date]]:
    """Seed index_daily/ohlcv/indicators/ticker_flags for all three synthetic tickers, and
    write positions/*.md for each. Returns (positions_dir, dates)."""
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(conn, dates)

    resolved_weights = weights or {"AAAA": 5.0, "BBBB": 4.0, "CCCC": 3.0}

    positions_dir = tmp_path / "positions"
    positions_dir.mkdir(exist_ok=True)
    for i, ticker in enumerate(TICKERS):
        _seed_ohlcv(conn, ticker=ticker, dates=dates, seed=i + 1)
        _seed_indicators(conn, ticker=ticker, day=DAY)
        _seed_ticker_flags(conn, ticker=ticker, day=DAY)
        metadata = _position_metadata(
            ticker=ticker, sector=SECTORS[ticker], weight_pct=resolved_weights[ticker]
        )
        _write_position(positions_dir / f"{ticker}.md", metadata)

    return positions_dir, dates


def _write_date(
    conn: psycopg.Connection[Any], positions_dir: Path, *, measure_correlation: bool = True
) -> tuple[Any, ...]:
    holdings = risk_engine.load_holdings(glob=str(positions_dir / "*.md"))
    return risk_engine.write_date(
        conn, day=DAY, holdings=holdings, portfolio=PORTFOLIO,
        measure_correlation=measure_correlation,
    )


def _verdict_rows(conn: psycopg.Connection[Any], day: dt.date = DAY) -> list[tuple[Any, ...]]:
    return conn.execute(
        "SELECT check_id, subject, verdict, grandfathered, evidence FROM risk_verdicts "
        "WHERE ts = %(day)s ORDER BY check_id, subject",
        {"day": day},
    ).fetchall()


# --- tests ---------------------------------------------------------------------------


@pytest.mark.integration
def test_write_date_persists_a_complete_verdict_set(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    from engine.risk.checks import CHECK_ORDER

    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    rows = _write_date(pg_conn, positions_dir)

    stored = _verdict_rows(pg_conn)
    # 3 single_position + 3 sector (each ticker in its own sector) + 1 top5 + 3 liquidity +
    # 3 ticker_flag + 1 correlated_cluster (measured, three independent tickers).
    assert len(stored) == 14
    assert len(rows) == 14
    assert {r[0] for r in stored} == set(CHECK_ORDER)


@pytest.mark.integration
def test_pass_rows_are_persisted(pg_conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    _write_date(pg_conn, positions_dir)
    stored = _verdict_rows(pg_conn)
    assert any(r[2] == "PASS" for r in stored)


@pytest.mark.integration
def test_rerun_is_idempotent(pg_conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    _write_date(pg_conn, positions_dir)
    first = _verdict_rows(pg_conn)

    _write_date(pg_conn, positions_dir)
    second = _verdict_rows(pg_conn)

    assert len(first) == len(second)
    first_keys = {(r[0], r[1], r[2]) for r in first}
    second_keys = {(r[0], r[1], r[2]) for r in second}
    assert first_keys == second_keys


@pytest.mark.integration
def test_rerun_after_a_position_is_sold_removes_its_rows(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    _write_date(pg_conn, positions_dir)
    assert any(r[1] == "CCCC" for r in _verdict_rows(pg_conn))

    sold_metadata = _position_metadata(
        ticker="CCCC", sector=SECTORS["CCCC"], weight_pct=0.0
    )
    sold_metadata["status"] = "SOLD"
    sold_metadata["exit_date"] = DAY
    sold_metadata["exit_reason"] = "synthetic test exit"
    sold_metadata["final_return_pct"] = -1.0
    sold_metadata["thesis_outcome"] = "MIXED"
    sold_metadata["lessons_learned"] = "synthetic test lesson"
    _write_position(positions_dir / "CCCC.md", sold_metadata)

    _write_date(pg_conn, positions_dir)
    stored = _verdict_rows(pg_conn)
    assert not any(r[1] == "CCCC" for r in stored)


@pytest.mark.integration
def test_missing_indicators_row_blocks_liquidity(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    pg_conn.execute(
        "DELETE FROM indicators WHERE ticker = %(ticker)s AND ts = %(day)s",
        {"ticker": "AAAA", "day": DAY},
    )
    _write_date(pg_conn, positions_dir)

    row = next(
        r for r in _verdict_rows(pg_conn) if r[0] == "liquidity" and r[1] == "AAAA"
    )
    _, _, verdict, grandfathered, evidence = row
    assert verdict == "BLOCK"
    assert grandfathered is False
    assert evidence["fail_closed_reason"] == "adtv20_idr is null"


@pytest.mark.integration
def test_missing_ticker_flags_row_blocks(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    pg_conn.execute(
        "DELETE FROM ticker_flags WHERE ticker = %(ticker)s AND ts = %(day)s",
        {"ticker": "BBBB", "day": DAY},
    )
    _write_date(pg_conn, positions_dir)

    row = next(
        r for r in _verdict_rows(pg_conn) if r[0] == "ticker_flag" and r[1] == "BBBB"
    )
    _, _, verdict, _, evidence = row
    assert verdict == "BLOCK"
    assert evidence["fail_closed_reason"] == "no ticker_flags row for this date"


@pytest.mark.integration
def test_flagged_ticker_blocks(pg_conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    _seed_ticker_flags(pg_conn, ticker="AAAA", day=DAY, suspended=True)
    _write_date(pg_conn, positions_dir)

    row = next(
        r for r in _verdict_rows(pg_conn) if r[0] == "ticker_flag" and r[1] == "AAAA"
    )
    _, _, verdict, _, evidence = row
    assert verdict == "BLOCK"
    assert "suspended" in evidence["raised"]


@pytest.mark.integration
def test_correlated_cluster_row_is_written_when_measured(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    _write_date(pg_conn, positions_dir)

    rows = [r for r in _verdict_rows(pg_conn) if r[0] == "correlated_cluster"]
    assert len(rows) == 1
    check_id, subject, verdict, grandfathered, _evidence = rows[0]
    assert subject == "BOOK"
    assert verdict == "PASS"


@pytest.mark.integration
def test_correlated_cluster_row_is_absent_when_unmeasured(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    _write_date(pg_conn, positions_dir, measure_correlation=False)

    rows = [r for r in _verdict_rows(pg_conn) if r[0] == "correlated_cluster"]
    assert rows == []


@pytest.mark.integration
def test_non_trading_day_raises(pg_conn: psycopg.Connection[Any], tmp_path: Path) -> None:
    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    holdings = risk_engine.load_holdings(glob=str(positions_dir / "*.md"))
    with pytest.raises(ValueError, match=NON_TRADING_DAY.isoformat()):
        risk_engine.evaluate_date(
            pg_conn, day=NON_TRADING_DAY, holdings=holdings, portfolio=PORTFOLIO
        )


@pytest.mark.integration
def test_grandfathered_rows_persist_as_warn(
    pg_conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    """Real ticker names (BBCA, BBRI) and real weights (28.7 / 42.2), matching
    policy/grandfathered_breaches.yml, so the real policy file is exercised end to end --
    the load_grandfathered() default, not an override."""
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)

    real_book = {"BBCA": ("Financials", 28.7, 15.0), "BBRI": ("Financials", 42.2, 30.0),
                 "CBDK": ("Properties & Real Estate", 9.6, 15.0)}
    positions_dir = tmp_path / "positions"
    positions_dir.mkdir(exist_ok=True)
    for ticker, (sector, weight_pct, cap_pct) in real_book.items():
        _seed_indicators(pg_conn, ticker=ticker, day=DAY)
        _seed_ticker_flags(pg_conn, ticker=ticker, day=DAY)
        metadata = _position_metadata(
            ticker=ticker, sector=sector, weight_pct=weight_pct, cap_pct=cap_pct
        )
        _write_position(positions_dir / f"{ticker}.md", metadata)

    holdings = risk_engine.load_holdings(glob=str(positions_dir / "*.md"))
    real_portfolio = PortfolioValue(total_equity_idr=523_049_803, as_of=DAY)
    risk_engine.write_date(
        pg_conn, day=DAY, holdings=holdings, portfolio=real_portfolio,
        measure_correlation=False,
    )

    stored = {(r[0], r[1]): r for r in _verdict_rows(pg_conn)}
    for check_id, subject in [
        ("single_position", "BBCA"),
        ("single_position", "BBRI"),
        ("sector", "Financials"),
    ]:
        row = stored[(check_id, subject)]
        assert row[2] == "WARN", f"{check_id}/{subject}: expected WARN, got {row[2]}"
        assert row[3] is True, f"{check_id}/{subject}: expected grandfathered=True"


def test_write_date_delete_is_scoped_to_live_check_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, dict[str, Any]]] = []

    class FakeConn:
        def execute(self, sql: str, params: dict[str, Any]) -> None:
            calls.append((sql, params))

    monkeypatch.setattr(risk_engine, "evaluate_date", lambda *a, **k: ())
    monkeypatch.setattr(db, "upsert_many", lambda *a, **k: None)

    risk_engine.write_date(FakeConn(), day=DAY)  # type: ignore[arg-type]

    deletes = [(s, p) for s, p in calls if s.startswith("DELETE FROM risk_verdicts")]
    assert len(deletes) == 1
    assert "AND check_id = ANY(%(live)s::text[])" in deletes[0][0]
    assert deletes[0][1]["live"] == list(CHECK_IDS)


@pytest.mark.integration
def test_write_date_spares_rows_outside_live_check_ids(
    pg_conn: psycopg.Connection[Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    positions_dir, _ = _seed_full_book(pg_conn, tmp_path=tmp_path)
    pg_conn.execute(
        "INSERT INTO risk_verdicts (ts, check_id, subject, verdict, evidence, ruleset_ver, "
        "source, as_of) VALUES (%(ts)s, 'ticker_flag', 'ZZZZ', 'PASS', '{}'::jsonb, 'test', "
        "'COMPUTED', %(ts)s)",
        {"ts": DAY},
    )
    monkeypatch.setattr(
        risk_engine, "CHECK_IDS", tuple(c for c in CHECK_IDS if c != "ticker_flag")
    )
    _write_date(pg_conn, positions_dir)

    assert ("ticker_flag", "ZZZZ") in {(r[0], r[1]) for r in _verdict_rows(pg_conn)}
