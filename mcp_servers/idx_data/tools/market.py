"""mcp_servers/idx_data/tools/market.py -- DSVC-01 market-data tools.

Read-only tools over the Phase 3 fact tables, every one Envelope[...]-wrapped, every SQL
statement a plain literal fixed at authoring time with bound `%(name)s` parameters only
(T-08-01). `register(mcp)` declares every tool inside itself so this module stays importable
in isolation while being registered exactly once from mcp_servers/idx_data/server.py.
"""
from __future__ import annotations

import datetime as dt

from fastmcp import Context, FastMCP
from pydantic import BaseModel, ConfigDict

from mcp_servers.envelope import (
    MAX_SERIES_ROWS,
    SRC_FLAGS,
    SRC_INDICATORS,
    SRC_OHLCV,
    SRC_OHLCV_FLAGS,
    Envelope,
    Ticker,
)
from mcp_servers.idx_data.db import fetch_all, fetch_one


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
