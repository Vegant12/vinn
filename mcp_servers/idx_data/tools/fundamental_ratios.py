"""mcp_servers/idx_data/tools/fundamental_ratios.py -- 999.1 / D-04(d). One read-only tool
over the `fundamental_ratios` table.

Same register(mcp)-per-module pattern as tools/corporate.py: fixed literal SQL, bound
`%(name)s` parameters only (T-08-01), Envelope[...]-wrapped, explicit gap on a miss,
MAX_SERIES_ROWS clamp with a `truncated` flag (T-08-08).

A SEPARATE tool rather than an extension of get_financials, deliberately. DSVC-02 gives each
concern its own named, typed tool, and the ingested/derived boundary is exactly the kind of
thing `source` exists to mark: get_financials answers "what did the company file",
get_fundamental_ratios answers "what did this project compute from what they filed". One tool
answering both would blur that line and would make every A2/A5 raw-filing call carry a ratio
payload it did not ask for.

The values here are ALREADY COMPUTED by engine/compute/ratios.py. A caller cites them; nothing
in this response invites a caller to derive anything (CLAUDE.md: "LLMs never compute numbers
that code could compute").
"""
from __future__ import annotations

from typing import Annotated

from fastmcp import Context, FastMCP
from pydantic import BaseModel, ConfigDict, Field

from mcp_servers.envelope import MAX_SERIES_ROWS, SRC_FUNDAMENTAL_RATIOS, Envelope, Ticker
from mcp_servers.idx_data.db import fetch_all
from mcp_servers.idx_data.tools.corporate import _to_float


class FundamentalRatio(BaseModel):
    model_config = ConfigDict(extra="forbid")
    period: str  # '2025FY' | '2025Q1' | ...
    ratio_key: str  # 'net_interest_margin' | 'casa_ratio' | 'credit_cost' | 'net_gearing' |
    # 'net_interest_margin_q' | 'credit_cost_q'
    value: float | None  # NULL when an input was missing -- see missing_inputs
    missing_inputs: list[str]  # non-empty exactly when value is None; a gap is a typed value
    engine_ver: str  # RATIO_ENGINE_VER at compute time


class FundamentalRatioSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    ratios: list[FundamentalRatio]
    truncated: bool
    row_limit: int


def register(mcp: FastMCP) -> None:
    @mcp.tool
    def get_fundamental_ratios(
        ctx: Context,
        ticker: Ticker,
        periods: Annotated[int, Field(ge=1, le=40)] = 8,
    ) -> Envelope[FundamentalRatioSet]:
        """Computed fundamental ratios for `ticker`, most recent `periods` reporting periods
        first (999.1).

        These are DERIVED values, computed by engine/compute/ratios.py from filed XBRL
        components according to policy/fundamental-ratios.yml. Cite them; do not recompute
        them from get_financials components.

        Bank tickers carry net_interest_margin, casa_ratio and credit_cost; for those keys a
        YYYYQ1-Q3 period is CUMULATIVE year-to-date (as filed). net_interest_margin_q and
        credit_cost_q are annualized (x4) DISCRETE-quarter values for YYYYQ1-Q4, de-cumulated
        from the filings in code (Q4 = full year minus nine months) -- use these for
        quarter-on-quarter or "N consecutive quarters" reads. Every other ticker carries
        net_gearing. A `value` of null is a real gap, not a zero -- `missing_inputs`
        names the input that was unavailable for that period.
        """
        limit = min(periods * 4, MAX_SERIES_ROWS)
        rows = fetch_all(
            ctx,
            "SELECT period, ratio_key, value, missing_inputs, engine_ver, as_of "
            "FROM fundamental_ratios WHERE ticker = %(ticker)s "
            "ORDER BY period DESC, ratio_key LIMIT %(limit)s",
            {"ticker": ticker, "limit": limit + 1},
        )
        if not rows:
            return Envelope(as_of=None, source=SRC_FUNDAMENTAL_RATIOS, data=None)

        truncated = len(rows) > limit
        kept = rows[:limit]
        ratios = [
            FundamentalRatio(
                period=period,
                ratio_key=ratio_key,
                value=_to_float(value),
                missing_inputs=list(missing_inputs or []),
                engine_ver=engine_ver,
            )
            for period, ratio_key, value, missing_inputs, engine_ver, _as_of in kept
        ]
        max_as_of = max(row[-1] for row in kept)
        return Envelope(
            as_of=max_as_of,
            source=SRC_FUNDAMENTAL_RATIOS,
            data=FundamentalRatioSet(
                ticker=ticker, ratios=ratios, truncated=truncated, row_limit=limit
            ),
        )
