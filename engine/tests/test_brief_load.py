"""engine/tests/test_brief_load.py -- 06-07. Postgres -> BriefInputs read-path coverage.

`build_matured_views` is pure (no I/O) and gets a plain unit test. Everything else touches
Postgres and is `@pytest.mark.integration`, using the shared `pg_conn` fixture
(engine/tests/conftest.py) -- seed with `db.upsert_many`/raw INSERTs, then call the real loader.
"""
from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import psycopg
import pytest

from engine.brief import load
from engine.compute.grader import GradedResult
from engine.etl import db
from engine.ledger.grading import GradingOutcome, MaturedGrade, SkippedGrade
from engine.schema.prediction import PredictionRow
from engine.schema.risk_verdict import CHECK_IDS
from engine.schema.trigger import TRIGGER_CLASS, TriggerRow, TriggerRunRow
from engine.triggers.context import RuleResult

DAY = dt.date(2026, 6, 15)  # a Monday
TICKERS = ("BBCA", "BBRI", "CBDK", "PANI", "PTRO", "AMMN", "RAJA")


def _calendar_dates(end: dt.date, n: int, *, skip: set[dt.date] | None = None) -> list[dt.date]:
    skipped = skip or set()
    all_dates = [end - dt.timedelta(days=i) for i in range(n - 1, -1, -1)]
    return [d for d in all_dates if d not in skipped]


def _seed_index_daily(
    conn: psycopg.Connection[Any],
    dates: list[dt.date],
    *,
    closes: dict[dt.date, Decimal] | None = None,
) -> None:
    resolved_closes = closes or {}
    rows = [
        {
            "index_code": "COMPOSITE",
            "ts": ts,
            "close": resolved_closes.get(ts, Decimal("7000.0000")),
            "source": "TEST",
            "as_of": ts,
        }
        for ts in dates
    ]
    db.upsert_many(
        conn, table="index_daily", columns=("index_code", "ts", "close", "source", "as_of"),
        conflict_key=("index_code", "ts"), rows=rows,
    )


def _seed_flow(
    conn: psycopg.Connection[Any], *, ticker: str, day: dt.date, buy: int, sell: int
) -> None:
    db.upsert_many(
        conn, table="flow",
        columns=("ticker", "ts", "foreign_buy", "foreign_sell", "source", "as_of"),
        conflict_key=("ticker", "ts"),
        rows=[{"ticker": ticker, "ts": day, "foreign_buy": buy, "foreign_sell": sell,
               "source": "TEST", "as_of": day}],
    )


def _seed_macro(
    conn: psycopg.Connection[Any], *, series_id: str, day: dt.date, value: Decimal
) -> None:
    db.upsert_many(
        conn, table="macro", columns=("series_id", "ts", "value", "source", "as_of"),
        conflict_key=("series_id", "ts"),
        rows=[{"series_id": series_id, "ts": day, "value": value, "source": "TEST", "as_of": day}],
    )


def _seed_etl_run_log(
    conn: psycopg.Connection[Any], *, source: str, run_key: str, status: str
) -> None:
    db.upsert_many(
        conn, table="etl_run_log", columns=("source", "run_key", "status"),
        conflict_key=("source", "run_key"),
        rows=[{"source": source, "run_key": run_key, "status": status}],
    )


def _seed_corporate_action(
    conn: psycopg.Connection[Any],
    *,
    ticker: str,
    action_type: str,
    cum_date: dt.date | None,
    ex_date: dt.date | None,
    ratio_old_shares: int | None = None,
    ratio_new_shares: int | None = None,
    cash_amount: Decimal | None = None,
) -> None:
    action_id = f"{ticker}|{action_type}|{ex_date}|{cum_date}|{uuid.uuid4()}"
    row: dict[str, object] = {
        "id": action_id, "ticker": ticker, "action_type": action_type,
        "cum_date": cum_date, "ex_date": ex_date,
        "ratio_old_shares": ratio_old_shares, "ratio_new_shares": ratio_new_shares,
        "cash_amount": cash_amount, "source": "TEST", "as_of": DAY,
    }
    db.upsert_many(
        conn, table="corporate_actions", columns=tuple(row), conflict_key=("id",), rows=[row],
    )


def _trigger_row(
    *, ticker: str, day: dt.date, trigger_id: str = "T_STOP", muted: bool = False
) -> TriggerRow:
    from engine.schema.trigger import ALWAYS_ESCALATING

    return TriggerRow(
        ticker=ticker, ts=day, trigger_id=trigger_id,  # type: ignore[arg-type]
        trigger_class=TRIGGER_CLASS[trigger_id],  # type: ignore[index]
        always_escalates=trigger_id in ALWAYS_ESCALATING,
        muted=muted, evidence={"close": 100.0}, ruleset_ver="test-1.0.0", as_of=day,
    )


def _write_trigger(conn: psycopg.Connection[Any], row: TriggerRow) -> None:
    from psycopg.types.json import Jsonb

    from engine.schema.trigger import TRIGGER_COLUMNS

    payload = row.model_dump()
    payload["evidence"] = Jsonb(payload["evidence"])
    db.upsert_many(
        conn, table="triggers", columns=list(TRIGGER_COLUMNS),
        conflict_key=("ticker", "ts", "trigger_id"), rows=[payload],
    )


def _write_trigger_run(conn: psycopg.Connection[Any], row: TriggerRunRow) -> None:
    from engine.schema.trigger import TRIGGER_RUN_COLUMNS

    db.upsert_many(
        conn, table="trigger_runs", columns=list(TRIGGER_RUN_COLUMNS),
        conflict_key=("ts",), rows=[row.model_dump()],
    )


def _write_risk_verdict(
    conn: psycopg.Connection[Any], *, check_id: str, subject: str, verdict: str, day: dt.date = DAY
) -> None:
    from psycopg.types.json import Jsonb

    from engine.schema.risk_verdict import RISK_VERDICT_COLUMNS

    row: dict[str, object] = {
        "ts": day, "check_id": check_id, "subject": subject, "verdict": verdict,
        "limit_value": None, "observed_value": None, "grandfathered": False,
        "evidence": Jsonb({}), "ruleset_ver": "test-1.0.0", "source": "COMPUTED", "as_of": day,
    }
    db.upsert_many(
        conn, table="risk_verdicts", columns=list(RISK_VERDICT_COLUMNS),
        conflict_key=("ts", "check_id", "subject"), rows=[row],
    )


# --- Task 1: market context, stale feeds, corporate-action lookahead -----------------------


@pytest.mark.integration
def test_market_context_computes_ihsg_change_pct(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200)
    closes = {DAY: Decimal("7100.0000"), dates[-2]: Decimal("7000.0000")}
    _seed_index_daily(pg_conn, dates, closes=closes)

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.ihsg_close == Decimal("7100.0000")
    assert market.ihsg_prev_close == Decimal("7000.0000")
    assert market.ihsg_change_pct is not None
    assert round(float(market.ihsg_change_pct), 4) == pytest.approx(
        (7100.0 - 7000.0) / 7000.0 * 100, rel=1e-6
    )


@pytest.mark.integration
def test_market_context_no_ihsg_row_degrades_to_none(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200, skip={DAY})
    _seed_index_daily(pg_conn, dates)

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.ihsg_close is None
    assert market.ihsg_change_pct is None


@pytest.mark.integration
def test_market_context_usdidr_resolves_latest_at_or_before(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)
    stale_kurs_day = DAY - dt.timedelta(days=3)
    _seed_macro(pg_conn, series_id="USDIDR_SELL", day=stale_kurs_day, value=Decimal("16200.00"))

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.usdidr == Decimal("16200.00")
    assert market.usdidr_as_of == stale_kurs_day


@pytest.mark.integration
def test_market_context_no_usdidr_row_degrades_to_none(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.usdidr is None
    assert market.usdidr_as_of is None


@pytest.mark.integration
def test_market_context_foreign_net_covers_only_tracked_universe(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)
    _seed_flow(pg_conn, ticker="BBCA", day=DAY, buy=1_000_000, sell=400_000)
    _seed_flow(pg_conn, ticker="BBRI", day=DAY, buy=500_000, sell=500_000)
    _seed_flow(pg_conn, ticker="CBDK", day=DAY, buy=200_000, sell=100_000)
    # An untracked ticker's flow row must never contribute to the sum or the count.
    _seed_flow(pg_conn, ticker="ZZZZ", day=DAY, buy=9_999_999, sell=0)

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.tracked_ticker_count == 3
    assert market.foreign_net_idr == (1_000_000 - 400_000) + 0 + (200_000 - 100_000)


@pytest.mark.integration
def test_market_context_no_flow_rows_is_none_not_zero(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)

    market = load.load_market_context(pg_conn, day=DAY, tickers=TICKERS)

    assert market.foreign_net_idr is None
    assert market.tracked_ticker_count == 0


@pytest.mark.integration
def test_load_stale_feeds_excludes_ok_runs(pg_conn: psycopg.Connection[Any]) -> None:
    # Only the seeded run_key SHAPES change from a naive day.isoformat() to each source's real
    # convention -- the expected outcome is unchanged, which is the point: the old fixture
    # happened to produce the right answer by seeding a shape production code never writes.
    _seed_etl_run_log(pg_conn, source="ohlcv_flow", run_key=DAY.isoformat(), status="STALE")
    _seed_etl_run_log(
        pg_conn, source="macro", run_key=f"bi_rate:{DAY.isoformat()}", status="FAILED"
    )
    _seed_etl_run_log(
        pg_conn, source="ihsg", run_key=f"{DAY.year:04d}-{DAY.month:02d}", status="PARTIAL"
    )
    _seed_etl_run_log(
        pg_conn, source="announcements",
        run_key=f"{DAY.isoformat()}..{DAY.isoformat()}", status="OK",
    )

    stale = load.load_stale_feeds(pg_conn, day=DAY)

    assert stale == frozenset({"ohlcv_flow", "macro", "ihsg"})


@pytest.mark.integration
def test_load_stale_feeds_matches_ihsg_chart_shape(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_etl_run_log(
        pg_conn, source="ihsg", run_key=f"chart:{DAY.isoformat()}", status="STALE"
    )

    assert load.load_stale_feeds(pg_conn, day=DAY) == frozenset({"ihsg"})


@pytest.mark.integration
def test_load_stale_feeds_matches_macro_usdidr_range(pg_conn: psycopg.Connection[Any]) -> None:
    start = DAY - dt.timedelta(days=5)
    end = DAY + dt.timedelta(days=5)
    _seed_etl_run_log(
        pg_conn, source="macro",
        run_key=f"usdidr:{start.isoformat()}..{end.isoformat()}", status="FAILED",
    )

    assert load.load_stale_feeds(pg_conn, day=DAY) == frozenset({"macro"})


@pytest.mark.integration
def test_load_stale_feeds_matches_announcements_range(pg_conn: psycopg.Connection[Any]) -> None:
    start = DAY - dt.timedelta(days=30)
    _seed_etl_run_log(
        pg_conn, source="announcements",
        run_key=f"{start.isoformat()}..{DAY.isoformat()}", status="STALE",
    )

    assert load.load_stale_feeds(pg_conn, day=DAY) == frozenset({"announcements"})


@pytest.mark.integration
def test_load_stale_feeds_matches_corporate_actions_ticker_range(
    pg_conn: psycopg.Connection[Any],
) -> None:
    start = DAY - dt.timedelta(days=10)
    end = DAY + dt.timedelta(days=10)
    _seed_etl_run_log(
        pg_conn, source="corporate_actions",
        run_key=f"BBCA:{start.isoformat()}..{end.isoformat()}", status="PARTIAL",
    )

    assert load.load_stale_feeds(pg_conn, day=DAY) == frozenset({"corporate_actions"})


@pytest.mark.integration
def test_load_stale_feeds_matches_ownership_month(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_etl_run_log(
        pg_conn, source="ownership",
        run_key=f"{DAY.year:04d}-{DAY.month:02d}", status="STALE",
    )

    assert load.load_stale_feeds(pg_conn, day=DAY) == frozenset({"ownership"})


@pytest.mark.integration
def test_load_stale_feeds_matches_financials_year(pg_conn: psycopg.Connection[Any]) -> None:
    _seed_etl_run_log(
        pg_conn, source="financials", run_key=f"BBCA:{DAY.year}:audit", status="FAILED"
    )

    assert load.load_stale_feeds(pg_conn, day=DAY) == frozenset({"financials"})


@pytest.mark.integration
def test_load_stale_feeds_out_of_range_row_does_not_match(
    pg_conn: psycopg.Connection[Any],
) -> None:
    start = DAY + dt.timedelta(days=400)
    end = DAY + dt.timedelta(days=410)
    _seed_etl_run_log(
        pg_conn, source="macro",
        run_key=f"usdidr:{start.isoformat()}..{end.isoformat()}", status="STALE",
    )

    assert load.load_stale_feeds(pg_conn, day=DAY) == frozenset()


@pytest.mark.integration
def test_corporate_action_detail_formatting(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)
    _seed_corporate_action(
        pg_conn, ticker="BBCA", action_type="SPLIT", cum_date=DAY, ex_date=None,
        ratio_old_shares=1, ratio_new_shares=5,
    )
    _seed_corporate_action(
        pg_conn, ticker="BBRI", action_type="DIVIDEND", cum_date=DAY, ex_date=None,
        cash_amount=Decimal("120.0000"),
    )
    _seed_corporate_action(
        pg_conn, ticker="CBDK", action_type="MERGER", cum_date=DAY, ex_date=None,
    )

    entries = load.load_corporate_actions(pg_conn, day=DAY, tickers=TICKERS)

    by_ticker = {e.ticker: e for e in entries}
    assert by_ticker["BBCA"].detail == "1:5"
    assert by_ticker["BBRI"].detail == "Rp 120"
    assert by_ticker["CBDK"].detail == ""


@pytest.mark.integration
def test_corporate_action_lookahead_uses_trading_days_not_weekdays(
    pg_conn: psycopg.Connection[Any],
) -> None:
    """A trading-day gap (seeded absence, mimicking a multi-day exchange closure) inside the
    lookahead window must not shrink the horizon the way skipping weekends would."""
    dates = _calendar_dates(DAY, 200)
    # Leave a 4-trading-day gap immediately after DAY, then continue -- this is NOT a weekend;
    # it directly exercises the "trading_days table, never a weekday calc" contract.
    gap = {DAY + dt.timedelta(days=i) for i in range(1, 5)}
    extra_dates = [
        DAY + dt.timedelta(days=i) for i in range(1, 12)
        if (DAY + dt.timedelta(days=i)) not in gap
    ]
    _seed_index_daily(pg_conn, dates + extra_dates)

    # ex_date lands on the 5th actual trading day after DAY (skipping the gap) -- with
    # CA_LOOKAHEAD_TRADING_DAYS=5 this must be included.
    horizon_rows = pg_conn.execute(
        "SELECT ts FROM trading_days WHERE ts > %(day)s ORDER BY ts LIMIT 5", {"day": DAY}
    ).fetchall()
    ex_date = horizon_rows[-1][0]
    _seed_corporate_action(
        pg_conn, ticker="BBCA", action_type="DIVIDEND", cum_date=None, ex_date=ex_date,
        cash_amount=Decimal("50.0000"),
    )

    entries = load.load_corporate_actions(pg_conn, day=DAY, tickers=TICKERS)

    assert any(e.ticker == "BBCA" and e.ex_date == ex_date for e in entries)


# --- Task 2: trigger/risk row loading and load_brief_inputs assembly -----------------------


@pytest.mark.integration
def test_load_triggers_round_trips_evidence(pg_conn: psycopg.Connection[Any]) -> None:
    row = _trigger_row(ticker="BBCA", day=DAY, trigger_id="T_STOP")
    _write_trigger(pg_conn, row)

    loaded = load.load_triggers(pg_conn, day=DAY)

    assert len(loaded) == 1
    assert loaded[0].evidence == {"close": 100.0}
    assert loaded[0].ticker == "BBCA"


def test_load_triggers_query_uses_schema_column_order() -> None:
    import inspect

    source = inspect.getsource(load.load_triggers)
    # The loader must not hand-write a column literal -- it must build the list from
    # TRIGGER_COLUMNS via _rows_as, never spell out "ticker, ts, trigger_id, ...".
    assert "TRIGGER_COLUMNS" in source
    assert "ticker, ts, trigger_id" not in source


@pytest.mark.integration
def test_load_trigger_run_distinguishes_never_ran_from_quiet(
    pg_conn: psycopg.Connection[Any],
) -> None:
    assert load.load_trigger_run(pg_conn, day=DAY) is None

    quiet_run = TriggerRunRow(
        ts=DAY, tickers_evaluated=3, trigger_count=0, muted_count=0, unevaluable_count=0,
        ruleset_ver="test-1.0.0", as_of=DAY,
    )
    _write_trigger_run(pg_conn, quiet_run)

    loaded = load.load_trigger_run(pg_conn, day=DAY)
    assert loaded is not None
    assert loaded.trigger_count == 0
    assert loaded.tickers_evaluated == 3


@pytest.mark.integration
def test_load_risk_verdicts_includes_pass_rows(pg_conn: psycopg.Connection[Any]) -> None:
    _write_risk_verdict(pg_conn, check_id="liquidity", subject="BBCA", verdict="PASS")
    _write_risk_verdict(pg_conn, check_id="ticker_flag", subject="BBRI", verdict="WARN")

    loaded = load.load_risk_verdicts(pg_conn, day=DAY)

    assert {r.verdict for r in loaded} == {"PASS", "WARN"}


def test_load_risk_verdicts_binds_live_ids_as_parameter(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def fake_rows_as(conn: Any, **kwargs: Any) -> tuple[()]:
        captured.update(kwargs)
        return ()

    monkeypatch.setattr(load, "_rows_as", fake_rows_as)
    load.load_risk_verdicts(None, day=DAY)  # type: ignore[arg-type]

    assert captured["where"] == (
        "ts = %(day)s AND check_id = ANY(%(live)s::text[]) ORDER BY check_id, subject"
    )
    assert captured["params"]["live"] == list(CHECK_IDS)


@pytest.mark.integration
def test_load_risk_verdicts_scopes_to_live_check_ids(
    pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(load, "CHECK_IDS", ("liquidity",))
    _write_risk_verdict(pg_conn, check_id="liquidity", subject="BBCA", verdict="PASS")
    _write_risk_verdict(pg_conn, check_id="ticker_flag", subject="BBCA", verdict="BLOCK")

    loaded = load.load_risk_verdicts(pg_conn, day=DAY)

    assert [(r.check_id, r.subject) for r in loaded] == [("liquidity", "BBCA")]


@pytest.mark.integration
def test_load_risk_verdicts_excludes_retired_rows(pg_conn: psycopg.Connection[Any]) -> None:
    _write_risk_verdict(pg_conn, check_id="single_position", subject="BBRI", verdict="WARN")
    _write_risk_verdict(pg_conn, check_id="liquidity", subject="BBCA", verdict="PASS")

    loaded = load.load_risk_verdicts(pg_conn, day=DAY)

    assert [(r.check_id, r.subject) for r in loaded] == [("liquidity", "BBCA")]


@pytest.mark.integration
def test_load_brief_inputs_populates_every_section(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)
    _seed_flow(pg_conn, ticker="BBCA", day=DAY, buy=1_000_000, sell=400_000)
    _write_trigger(pg_conn, _trigger_row(ticker="BBCA", day=DAY, trigger_id="T_STOP"))
    run = TriggerRunRow(
        ts=DAY, tickers_evaluated=1, trigger_count=1, muted_count=0, unevaluable_count=0,
        ruleset_ver="test-1.0.0", as_of=DAY,
    )
    _write_trigger_run(pg_conn, run)
    _write_risk_verdict(pg_conn, check_id="liquidity", subject="BBCA", verdict="PASS")
    _seed_corporate_action(
        pg_conn, ticker="BBRI", action_type="DIVIDEND", cum_date=DAY, ex_date=None,
        cash_amount=Decimal("100.0000"),
    )

    inputs = load.load_brief_inputs(
        pg_conn, day=DAY, generated_at=dt.datetime(2026, 6, 15, 17, 15), tickers=TICKERS
    )

    assert inputs.day == DAY
    assert inputs.market.foreign_net_idr == 600_000
    assert len(inputs.triggers) == 1
    assert inputs.run is not None and inputs.run.trigger_count == 1
    assert len(inputs.risk) == 1
    assert len(inputs.corporate_actions) == 1
    assert inputs.tickers_evaluated == 1
    assert inputs.lookahead_label == load.LOOKAHEAD_LABEL


@pytest.mark.integration
def test_load_brief_inputs_quiet_day_does_not_raise(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)

    inputs = load.load_brief_inputs(
        pg_conn, day=DAY, generated_at=dt.datetime(2026, 6, 15, 17, 15), tickers=TICKERS
    )

    assert inputs.is_quiet
    assert inputs.triggers == ()
    assert inputs.risk == ()
    assert inputs.corporate_actions == ()


@pytest.mark.integration
def test_load_brief_inputs_without_rule_results_cannot_fabricate_blocking_gap(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)
    _seed_etl_run_log(pg_conn, source="ohlcv_flow", run_key=DAY.isoformat(), status="STALE")
    _write_trigger(pg_conn, _trigger_row(ticker="BBCA", day=DAY, trigger_id="T_STOP"))

    inputs = load.load_brief_inputs(
        pg_conn, day=DAY, generated_at=dt.datetime(2026, 6, 15, 17, 15), tickers=TICKERS
    )

    assert inputs.gaps.blocking == ()
    # The stale feed still surfaces as a DEGRADED gap -- regeneration is not silent, just
    # incapable of refusing a rating change it has no rule_results to justify.
    assert any(item.tier == "DEGRADED" for item in inputs.gaps.items)


@pytest.mark.integration
def test_load_brief_inputs_with_rule_results_can_produce_blocking_gap(
    pg_conn: psycopg.Connection[Any],
) -> None:
    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)
    _seed_etl_run_log(pg_conn, source="ohlcv_flow", run_key=DAY.isoformat(), status="STALE")
    _write_trigger(pg_conn, _trigger_row(ticker="BBCA", day=DAY, trigger_id="T_STOP"))

    rule_results = {
        "BBCA": (RuleResult(trigger_id="T_STOP", status="FIRED", evidence={"close": 100.0}),)
    }
    inputs = load.load_brief_inputs(
        pg_conn, day=DAY, generated_at=dt.datetime(2026, 6, 15, 17, 15),
        rule_results=rule_results, tickers=TICKERS,
    )

    assert len(inputs.gaps.blocking) >= 1


@pytest.mark.integration
def test_load_brief_inputs_raises_on_non_trading_day(pg_conn: psycopg.Connection[Any]) -> None:
    dates = _calendar_dates(DAY, 200, skip={DAY})
    _seed_index_daily(pg_conn, dates)

    with pytest.raises(ValueError, match=DAY.isoformat()):
        load.load_brief_inputs(
            pg_conn, day=DAY, generated_at=dt.datetime(2026, 6, 15, 17, 15), tickers=TICKERS
        )


# --- build_matured_views: pure, no I/O -------------------------------------------------------


def _prediction(
    *, made_at: dt.date = dt.date(2026, 1, 1), horizon_days: int = 30, **overrides: object
) -> PredictionRow:
    base: dict[str, object] = {
        "schema_version": 1,
        "id": uuid.uuid4(),
        "ticker": "BBCA",
        "security_id": uuid.uuid4(),
        "made_at": made_at,
        "rating": "BUY",
        "conviction": 3,
        "horizon_days": horizon_days,
        "ref_price": 9000.0,
        "thesis_hash": "a" * 40,
        "matures_at": made_at + dt.timedelta(days=horizon_days),
        "recorded_at": made_at,
        "backdated": False,
        "thesis_hash_commit": "b" * 40,
        "ref_price_source": "TEST",
    }
    base.update(overrides)
    return PredictionRow.model_validate(base)


def test_build_matured_views_includes_graded_and_skipped() -> None:
    graded_pred = _prediction()
    skipped_pred = _prediction(made_at=dt.date(2026, 1, 5))

    outcome = GradingOutcome(
        graded=(
            MaturedGrade(
                prediction=graded_pred,
                result=GradedResult(raw_return=0.05, bench_return=0.02, alpha=0.03, hit=True),
                outcome_px=9450.0, outcome_px_ts=graded_pred.matures_at,
                bench_start=7000.0, bench_start_ts=graded_pred.made_at,
                bench_end=7140.0, bench_end_ts=graded_pred.matures_at,
            ),
        ),
        skipped=(
            SkippedGrade(prediction=skipped_pred, reason="ohlcv.close for BBCA on or before ..."),
        ),
    )

    views = load.build_matured_views(outcome)

    assert len(views) == 2
    graded_view = next(v for v in views if v.graded)
    skipped_view = next(v for v in views if not v.graded)

    assert graded_view.ticker == "BBCA"
    assert graded_view.outcome_px == 9450.0
    assert graded_view.raw_return == 0.05
    assert graded_view.alpha == 0.03
    assert graded_view.hit is True
    assert graded_view.skip_reason is None

    assert skipped_view.graded is False
    assert skipped_view.outcome_px is None
    assert skipped_view.skip_reason == "ohlcv.close for BBCA on or before ..."


def test_build_matured_views_empty_outcome() -> None:
    assert load.build_matured_views(GradingOutcome(graded=(), skipped=())) == ()
