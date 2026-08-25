"""mcp_servers/idx_data/tools/market.py -- DSVC-01 market-data tools.

Eight read-only tools over the Phase 3 fact tables, every one Envelope[...]-wrapped, every
SQL statement a plain literal fixed at authoring time with bound `%(name)s` parameters only
(T-08-01). `register(mcp)` declares every tool inside itself so this module stays importable
in isolation while being registered exactly once from mcp_servers/idx_data/server.py.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from fastmcp import Context, FastMCP
from pydantic import BaseModel, ConfigDict, Field

from mcp_servers.envelope import (
    MAX_SERIES_ROWS,
    SRC_FLAGS,
    SRC_FLOW,
    SRC_INDEX,
    SRC_INDICATORS,
    SRC_MACRO,
    SRC_OHLCV,
    SRC_OHLCV_FLAGS,
    SRC_OWNERSHIP,
    Envelope,
    Ticker,
)
from mcp_servers.idx_data.db import fetch_all, fetch_one

MacroSeriesId = Literal["BI_RATE", "USDIDR_BUY", "USDIDR_SELL"]
IndexCode = Literal["COMPOSITE"]  # 'COMPOSITE' == IHSG (infra/schema.sql)


def _to_float(value: object) -> float | None:
    """psycopg returns NUMERIC as decimal.Decimal. `float(x or 0)` would turn a genuine NULL
    into a fabricated zero -- never do that. Convert only a non-None value."""
    return float(value) if value is not None else None  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Payload models
# ---------------------------------------------------------------------------


class FlagsData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ts: dt.date
    uma: bool
    suspended: bool
    special_notation: list[str]  # DATA-10: a SET of codes, never a raw string
    full_call_auction: bool
    listing_board: str | None
    auto_rejection_regime: str | None
    limit_hit: str | None  # 'NONE' | 'ARA' | 'ARB'


class QuoteData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    ts: dt.date
    open: float
    high: float
    low: float
    close: float
    prev_close: float | None
    change_pct: float | None  # None when prev_close is NULL -- never 0.0
    volume: int
    value: int  # DATA-02: IDX-REPORTED IDR turnover, never close*volume
    frequency: int | None
    listed_shares: int | None
    flags: FlagsData | None  # None when no ticker_flags row exists for this ts


class OhlcvBar(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ts: dt.date
    open: float
    high: float
    low: float
    close: float
    volume: int
    value: int
    frequency: int | None
    adj_factor: float | None
    adjusted: bool  # True only when adjusted was requested AND adj_factor was non-NULL


class OhlcvSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    bars: list[OhlcvBar]
    adjusted_requested: bool
    unadjusted_bar_count: int  # how many bars could NOT be adjusted
    truncated: bool
    row_limit: int


class IndicatorSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    ts: dt.date
    engine_ver: str
    sma20: float | None
    sma50: float | None
    sma200: float | None
    ema12: float | None
    ema26: float | None
    macd: float | None
    macd_signal: float | None
    macd_hist: float | None
    rsi14: float | None
    stoch_k: float | None
    stoch_d: float | None
    roc20: float | None
    atr14: float | None
    bb_upper: float | None
    bb_mid: float | None
    bb_lower: float | None
    realized_vol60: float | None  # ANNUALIZED (infra/schema.sql comment)
    vol_ma20: float | None
    vol_ratio: float | None
    obv: int | None
    adtv20_idr: int | None
    adtv20_source: str | None  # IND-02 provenance: a derived value is visibly derived
    pivot_high: float | None
    pivot_low: float | None
    dist_to_sma200_pct: float | None
    high_52w: float | None
    low_52w: float | None


class FlowPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ts: dt.date
    foreign_buy: int | None
    foreign_sell: int | None
    foreign_net: int | None  # GENERATED column -- read it, never recompute it


class FlowSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    points: list[FlowPoint]
    truncated: bool
    row_limit: int


class OwnershipPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    period: dt.date  # KSEI month-end
    local_shares: int | None
    foreign_shares: int | None
    total_shares: int | None
    local_pct: float | None
    foreign_pct: float | None
    breakdown: dict[str, object]


class OwnershipSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    points: list[OwnershipPoint]
    truncated: bool
    row_limit: int


class MacroPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ts: dt.date
    value: float


class MacroSeriesGroup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    series_id: str
    has_data: bool  # False + empty points == "queried, found nothing"
    points: list[MacroPoint]


class MacroSeriesSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    groups: list[MacroSeriesGroup]
    truncated: bool
    row_limit: int


class IndexPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ts: dt.date
    close: float


class IndexSeries(BaseModel):
    model_config = ConfigDict(extra="forbid")
    index_code: str
    points: list[IndexPoint]
    truncated: bool
    row_limit: int


def register(mcp: FastMCP) -> None:
    @mcp.tool
    def get_quote(ticker: Ticker, ctx: Context) -> Envelope[QuoteData]:
        """Latest close, change, volume, IDR turnover and flags for `ticker` (DSVC-01)."""
        row = fetch_one(
            ctx,
            "SELECT ts, open, high, low, close, prev_close, volume, value, frequency, "
            "listed_shares, as_of FROM ohlcv WHERE ticker = %(ticker)s "
            "ORDER BY ts DESC LIMIT 1",
            {"ticker": ticker},
        )
        if row is None:
            return Envelope(as_of=None, source=SRC_OHLCV_FLAGS, data=None)
        (
            ts,
            open_,
            high,
            low,
            close,
            prev_close,
            volume,
            value,
            frequency,
            listed_shares,
            as_of,
        ) = row

        change_pct = (
            None
            if prev_close is None
            else float((close - prev_close) / prev_close * 100)
        )

        flags_row = fetch_one(
            ctx,
            "SELECT ts, uma, suspended, special_notation, full_call_auction, "
            "listing_board, auto_rejection_regime, limit_hit FROM ticker_flags "
            "WHERE ticker = %(ticker)s AND ts = %(ts)s",
            {"ticker": ticker, "ts": ts},
        )
        flags = None
        if flags_row is not None:
            (
                flags_ts,
                uma,
                suspended,
                special_notation,
                full_call_auction,
                listing_board,
                auto_rejection_regime,
                limit_hit,
            ) = flags_row
            flags = FlagsData(
                ts=flags_ts,
                uma=bool(uma),
                suspended=bool(suspended),
                special_notation=list(special_notation or []),
                full_call_auction=bool(full_call_auction),
                listing_board=listing_board,
                auto_rejection_regime=auto_rejection_regime,
                limit_hit=limit_hit,
            )

        return Envelope(
            as_of=as_of,
            source=SRC_OHLCV_FLAGS,
            data=QuoteData(
                ticker=ticker,
                ts=ts,
                open=_to_float(open_),  # type: ignore[arg-type]
                high=_to_float(high),  # type: ignore[arg-type]
                low=_to_float(low),  # type: ignore[arg-type]
                close=_to_float(close),  # type: ignore[arg-type]
                prev_close=_to_float(prev_close),
                change_pct=change_pct,
                volume=volume,
                value=value,
                frequency=frequency,
                listed_shares=listed_shares,
                flags=flags,
            ),
        )

    @mcp.tool
    def get_ohlcv(
        ticker: Ticker,
        start: dt.date,
        end: dt.date,
        ctx: Context,
        adjusted: bool = True,
    ) -> Envelope[OhlcvSeries]:
        """OHLCV bars for `ticker` between `start` and `end` inclusive, ascending by ts.
        Clamped to MAX_SERIES_ROWS with an explicit `truncated` flag, keeping the MOST
        RECENT window. `adjusted=True` multiplies open/high/low/close by `adj_factor` only
        when it is non-NULL for that bar -- NULL never defaults to 1.0 (No 1.0 default:
        infra/schema.sql is explicit that a default would make an unadjusted row look
        adjusted). `volume`/`value` are never adjusted -- turnover is cash-denominated and
        invariant under a share-count adjustment.
        """
        rows = fetch_all(
            ctx,
            "SELECT ts, open, high, low, close, volume, value, frequency, adj_factor, "
            "as_of FROM ohlcv WHERE ticker = %(ticker)s AND ts >= %(start)s "
            "AND ts <= %(end)s ORDER BY ts DESC LIMIT %(limit)s",
            {"ticker": ticker, "start": start, "end": end, "limit": MAX_SERIES_ROWS + 1},
        )
        if not rows:
            return Envelope(as_of=None, source=SRC_OHLCV, data=None)

        truncated = len(rows) > MAX_SERIES_ROWS
        kept = rows[:MAX_SERIES_ROWS]
        kept_ascending = list(reversed(kept))

        bars: list[OhlcvBar] = []
        unadjusted_bar_count = 0
        for ts, open_, high, low, close, volume, value, frequency, adj_factor, _as_of in (
            kept_ascending
        ):
            bar_adjusted = adjusted and adj_factor is not None
            if not bar_adjusted:
                unadjusted_bar_count += 1
            factor = float(adj_factor) if bar_adjusted and adj_factor is not None else 1.0
            bars.append(
                OhlcvBar(
                    ts=ts,
                    open=float(open_) * factor,
                    high=float(high) * factor,
                    low=float(low) * factor,
                    close=float(close) * factor,
                    volume=volume,
                    value=value,
                    frequency=frequency,
                    adj_factor=_to_float(adj_factor),
                    adjusted=bar_adjusted,
                )
            )

        max_as_of = max(row[-1] for row in kept_ascending)
        return Envelope(
            as_of=max_as_of,
            source=SRC_OHLCV,
            data=OhlcvSeries(
                ticker=ticker,
                bars=bars,
                adjusted_requested=adjusted,
                unadjusted_bar_count=unadjusted_bar_count,
                truncated=truncated,
                row_limit=MAX_SERIES_ROWS,
            ),
        )

    @mcp.tool
    def get_indicators(
        ticker: Ticker, ctx: Context, date: dt.date | None = None
    ) -> Envelope[IndicatorSnapshot]:
        """Most recent indicators row for `ticker`, or the row for `date` when given
        (DSVC-01)."""
        if date is not None:
            row = fetch_one(
                ctx,
                "SELECT ts, engine_ver, sma20, sma50, sma200, ema12, ema26, macd, "
                "macd_signal, macd_hist, rsi14, stoch_k, stoch_d, roc20, atr14, bb_upper, "
                "bb_mid, bb_lower, realized_vol60, vol_ma20, vol_ratio, obv, adtv20_idr, "
                "adtv20_source, pivot_high, pivot_low, dist_to_sma200_pct, high_52w, "
                "low_52w, as_of FROM indicators "
                "WHERE ticker = %(ticker)s AND ts = %(date)s",
                {"ticker": ticker, "date": date},
            )
        else:
            row = fetch_one(
                ctx,
                "SELECT ts, engine_ver, sma20, sma50, sma200, ema12, ema26, macd, "
                "macd_signal, macd_hist, rsi14, stoch_k, stoch_d, roc20, atr14, bb_upper, "
                "bb_mid, bb_lower, realized_vol60, vol_ma20, vol_ratio, obv, adtv20_idr, "
                "adtv20_source, pivot_high, pivot_low, dist_to_sma200_pct, high_52w, "
                "low_52w, as_of FROM indicators WHERE ticker = %(ticker)s "
                "ORDER BY ts DESC LIMIT 1",
                {"ticker": ticker},
            )
        if row is None:
            return Envelope(as_of=None, source=SRC_INDICATORS, data=None)

        (
            ts,
            engine_ver,
            sma20,
            sma50,
            sma200,
            ema12,
            ema26,
            macd,
            macd_signal,
            macd_hist,
            rsi14,
            stoch_k,
            stoch_d,
            roc20,
            atr14,
            bb_upper,
            bb_mid,
            bb_lower,
            realized_vol60,
            vol_ma20,
            vol_ratio,
            obv,
            adtv20_idr,
            adtv20_source,
            pivot_high,
            pivot_low,
            dist_to_sma200_pct,
            high_52w,
            low_52w,
            as_of,
        ) = row

        return Envelope(
            as_of=as_of,
            source=SRC_INDICATORS,
            data=IndicatorSnapshot(
                ticker=ticker,
                ts=ts,
                engine_ver=engine_ver,
                sma20=_to_float(sma20),
                sma50=_to_float(sma50),
                sma200=_to_float(sma200),
                ema12=_to_float(ema12),
                ema26=_to_float(ema26),
                macd=_to_float(macd),
                macd_signal=_to_float(macd_signal),
                macd_hist=_to_float(macd_hist),
                rsi14=_to_float(rsi14),
                stoch_k=_to_float(stoch_k),
                stoch_d=_to_float(stoch_d),
                roc20=_to_float(roc20),
                atr14=_to_float(atr14),
                bb_upper=_to_float(bb_upper),
                bb_mid=_to_float(bb_mid),
                bb_lower=_to_float(bb_lower),
                realized_vol60=_to_float(realized_vol60),
                vol_ma20=_to_float(vol_ma20),
                vol_ratio=_to_float(vol_ratio),
                obv=obv,
                adtv20_idr=adtv20_idr,
                adtv20_source=adtv20_source,
                pivot_high=_to_float(pivot_high),
                pivot_low=_to_float(pivot_low),
                dist_to_sma200_pct=_to_float(dist_to_sma200_pct),
                high_52w=_to_float(high_52w),
                low_52w=_to_float(low_52w),
            ),
        )

    @mcp.tool
    def get_flags(
        ticker: Ticker, ctx: Context, date: dt.date | None = None
    ) -> Envelope[FlagsData]:
        """Most recent ticker_flags row for `ticker`, or the row for `date` when given.
        `special_notation` is always a list of codes (DATA-10), never a joined string."""
        if date is not None:
            row = fetch_one(
                ctx,
                "SELECT ts, uma, suspended, special_notation, full_call_auction, "
                "listing_board, auto_rejection_regime, limit_hit, as_of FROM ticker_flags "
                "WHERE ticker = %(ticker)s AND ts = %(date)s",
                {"ticker": ticker, "date": date},
            )
        else:
            row = fetch_one(
                ctx,
                "SELECT ts, uma, suspended, special_notation, full_call_auction, "
                "listing_board, auto_rejection_regime, limit_hit, as_of FROM ticker_flags "
                "WHERE ticker = %(ticker)s ORDER BY ts DESC LIMIT 1",
                {"ticker": ticker},
            )
        if row is None:
            return Envelope(as_of=None, source=SRC_FLAGS, data=None)

        (
            ts,
            uma,
            suspended,
            special_notation,
            full_call_auction,
            listing_board,
            auto_rejection_regime,
            limit_hit,
            as_of,
        ) = row

        return Envelope(
            as_of=as_of,
            source=SRC_FLAGS,
            data=FlagsData(
                ts=ts,
                uma=bool(uma),
                suspended=bool(suspended),
                special_notation=list(special_notation or []),
                full_call_auction=bool(full_call_auction),
                listing_board=listing_board,
                auto_rejection_regime=auto_rejection_regime,
                limit_hit=limit_hit,
            ),
        )

    @mcp.tool
    def get_flow(
        ticker: Ticker,
        ctx: Context,
        days: Annotated[int, Field(ge=1, le=MAX_SERIES_ROWS)] = 60,
    ) -> Envelope[FlowSeries]:
        """Foreign buy/sell/net for `ticker` over the last `days` trading days, ascending
        by ts. Blueprint §6.1 specifies 'foreign net + broker summary series'. There is no
        broker-summary table in infra/schema.sql and no ETL feeds one -- broker summary is
        out of scope for v1. This tool returns foreign buy/sell/net only."""
        rows = fetch_all(
            ctx,
            "SELECT ts, foreign_buy, foreign_sell, foreign_net, as_of FROM flow "
            "WHERE ticker = %(ticker)s ORDER BY ts DESC LIMIT %(limit)s",
            {"ticker": ticker, "limit": days},
        )
        if not rows:
            return Envelope(as_of=None, source=SRC_FLOW, data=None)

        truncated = len(rows) >= MAX_SERIES_ROWS and days >= MAX_SERIES_ROWS
        ascending = list(reversed(rows))
        points = [
            FlowPoint(ts=ts, foreign_buy=fb, foreign_sell=fs, foreign_net=fn)
            for ts, fb, fs, fn, _as_of in ascending
        ]
        max_as_of = max(row[-1] for row in ascending)
        return Envelope(
            as_of=max_as_of,
            source=SRC_FLOW,
            data=FlowSeries(
                ticker=ticker, points=points, truncated=truncated, row_limit=days
            ),
        )

    @mcp.tool
    def get_ownership(
        ticker: Ticker,
        ctx: Context,
        months: Annotated[int, Field(ge=1, le=120)] = 12,
    ) -> Envelope[OwnershipSeries]:
        """KSEI month-end local/foreign ownership for `ticker` over the last `months`,
        ascending by period."""
        rows = fetch_all(
            ctx,
            "SELECT period, local_shares, foreign_shares, total_shares, local_pct, "
            "foreign_pct, breakdown, as_of FROM ownership WHERE ticker = %(ticker)s "
            "ORDER BY period DESC LIMIT %(limit)s",
            {"ticker": ticker, "limit": months},
        )
        if not rows:
            return Envelope(as_of=None, source=SRC_OWNERSHIP, data=None)

        ascending = list(reversed(rows))
        points = [
            OwnershipPoint(
                period=row[0],
                local_shares=row[1],
                foreign_shares=row[2],
                total_shares=row[3],
                local_pct=_to_float(row[4]),
                foreign_pct=_to_float(row[5]),
                breakdown=dict(row[6] or {}),
            )
            for row in ascending
        ]
        max_as_of = max(row[-1] for row in ascending)
        return Envelope(
            as_of=max_as_of,
            source=SRC_OWNERSHIP,
            data=OwnershipSeries(
                ticker=ticker, points=points, truncated=False, row_limit=months
            ),
        )

    @mcp.tool
    def get_macro(
        ctx: Context,
        series_ids: Annotated[list[MacroSeriesId], Field(min_length=1, max_length=8)],
        days: Annotated[int, Field(ge=1, le=MAX_SERIES_ROWS)] = 365,
    ) -> Envelope[MacroSeriesSet]:
        """One series group per requested `series_ids` id. An id with no rows appears with
        an empty point list and `has_data: false`, never dropped from the result."""
        rows = fetch_all(
            ctx,
            "SELECT series_id, ts, value, as_of FROM macro "
            "WHERE series_id = ANY(%(series_ids)s) ORDER BY series_id, ts DESC",
            {"series_ids": list(series_ids)},
        )

        by_series: dict[str, list[tuple[dt.date, float]]] = {sid: [] for sid in series_ids}
        as_of_values: list[dt.date] = []
        for series_id, ts, value, as_of in rows:
            if len(by_series[series_id]) < days:
                by_series[series_id].append((ts, float(value)))
            as_of_values.append(as_of)

        groups = [
            MacroSeriesGroup(
                series_id=sid,
                has_data=bool(by_series[sid]),
                points=[
                    MacroPoint(ts=ts, value=value)
                    for ts, value in reversed(by_series[sid])
                ],
            )
            for sid in series_ids
        ]
        if not as_of_values:
            return Envelope(as_of=None, source=SRC_MACRO, data=None)

        return Envelope(
            as_of=max(as_of_values),
            source=SRC_MACRO,
            data=MacroSeriesSet(groups=groups, truncated=False, row_limit=days),
        )

    @mcp.tool
    def get_index(
        ctx: Context,
        index_code: IndexCode = "COMPOSITE",
        start: dt.date | None = None,
        end: dt.date | None = None,
    ) -> Envelope[IndexSeries]:
        """The IHSG (or other index_code) close series between `start` and `end`
        inclusive, ascending by ts. get_index is an addition beyond blueprint §6.1's tool
        table. IHSG is the benchmark every alpha figure in the prediction ledger is
        measured against and the trading-day oracle (DATA-08), so an interactive answer
        about relative performance is not groundable without it (INT-01)."""
        rows = fetch_all(
            ctx,
            "SELECT ts, close, as_of FROM index_daily WHERE index_code = %(index_code)s "
            "AND (%(start)s::date IS NULL OR ts >= %(start)s) "
            "AND (%(end)s::date IS NULL OR ts <= %(end)s) "
            "ORDER BY ts DESC LIMIT %(limit)s",
            {
                "index_code": index_code,
                "start": start,
                "end": end,
                "limit": MAX_SERIES_ROWS + 1,
            },
        )
        if not rows:
            return Envelope(as_of=None, source=SRC_INDEX, data=None)

        truncated = len(rows) > MAX_SERIES_ROWS
        kept = rows[:MAX_SERIES_ROWS]
        ascending = list(reversed(kept))
        points = [IndexPoint(ts=ts, close=float(close)) for ts, close, _as_of in ascending]
        max_as_of = max(row[-1] for row in ascending)
        return Envelope(
            as_of=max_as_of,
            source=SRC_INDEX,
            data=IndexSeries(
                index_code=index_code,
                points=points,
                truncated=truncated,
                row_limit=MAX_SERIES_ROWS,
            ),
        )
