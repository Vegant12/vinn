"""engine/brief/gaps.py -- BRIEF-08/09. The three-tier data-gap taxonomy and the mechanical
rating-change refusal trace. Pure functions, no I/O.

Phase 5 has only a BINARY signal (RuleResult.status == "UNEVALUABLE",
TriggerRunRow.unevaluable_count). That is an INPUT here, not the answer. D-01..D-04 define three
tiers:

  STRUCTURAL -- permanently unavailable and expected to stay that way. NEVER rendered. A gap
                repeated every single day is noise, and noise is what destroys the read rate the
                whole system depends on.
  DEGRADED   -- stale but recoverable (a Cloudflare 403 that should succeed tomorrow). Rendered
                as an inline caution marker. Never blocks anything.
  BLOCKING   -- a gap in a field that a FIRED trigger on this same (ticker, date) directly reads.
                Renders as an explicit RATING CHANGE REFUSED block naming the field and the
                trigger. This is the ONLY tier that refuses anything (BRIEF-09).

D-03 makes BLOCKING narrow and mechanical on purpose: it traces the fired trigger's own rule
definition to the specific fields that rule reads, via TRIGGER_REQUIRED_FIELDS below. A gap in an
UNRELATED field -- KSEI ownership while a price trigger fired -- does not block. Everything else
in the brief renders normally even when one ticker is blocked.

NOT_APPLICABLE is not a gap. All three current positions carry null buy_zone/stop/targets by
explicit operator choice (01-CONTEXT.md D-06); reporting that as a data gap every day would be
precisely the false alarm BRIEF-08 exists to prevent.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from engine.schema.trigger import TriggerId

GapTier = Literal["STRUCTURAL", "DEGRADED", "BLOCKING"]

TRIGGER_REQUIRED_FIELDS: Mapping[TriggerId, tuple[str, ...]] = {
    # t_move: bar/prev_bar + realized_vol60 + floors (floors derive from own-ticker ohlcv history)
    "T_MOVE": ("ohlcv.close", "ohlcv.prev_close", "indicators.realized_vol60"),
    # t_gap: bar.open + prev_bar.close
    "T_GAP": ("ohlcv.open", "ohlcv.prev_close"),
    # t_volume: bar.volume + indicators.vol_ma20
    "T_VOLUME": ("ohlcv.volume", "indicators.vol_ma20"),
    # t_value_dry: adtv20_idr AND its provenance column (the liquidity gate fails closed when
    # adtv20_source is not the reported one)
    "T_VALUE_DRY": ("indicators.adtv20_idr", "indicators.adtv20_source"),
    # t_zone_in: bar/prev_bar close + the position's own buy_zone
    "T_ZONE_IN": ("ohlcv.close", "ohlcv.prev_close", "position.buy_zone"),
    # t_stop: bar.close + position.stop
    "T_STOP": ("ohlcv.close", "position.stop"),
    # t_target: bar.close + position.targets
    "T_TARGET": ("ohlcv.close", "position.targets"),
    # t_ma_cross: today's and yesterday's sma50/sma200
    "T_MA_CROSS": ("indicators.sma50", "indicators.sma200"),
    # t_rsi
    "T_RSI": ("indicators.rsi14",),
    # t_announce: the announcement feed for this date (below-retention is its own signal)
    "T_ANNOUNCE": ("announcements.published_at",),
    # t_filing: financials.filed_at -- an undated filing makes the rule unevaluable
    "T_FILING": ("financials.filed_at",),
    # t_ca: the lookahead window over corporate_actions
    "T_CA": ("corporate_actions.ex_date", "corporate_actions.cum_date"),
    # t_flag: the five compared columns
    "T_FLAG": ("ticker_flags.uma", "ticker_flags.suspended", "ticker_flags.special_notation",
               "ticker_flags.full_call_auction", "ticker_flags.listing_board"),
    # t_macro: portfolio-wide, not per-ticker
    "T_MACRO": ("macro.bi_rate", "macro.usdidr_sell"),
    # t_commodity: DELIBERATELY EMPTY -- D-12 shipped this rule inert with no data source at all.
    # An empty tuple is what makes it STRUCTURAL below.
    "T_COMMODITY": (),
    # t_stale: the presence of a bar for this date is itself the datum
    "T_STALE": ("ohlcv.ts",),
    # t_auto_reject: limit_hit plus the regime it was judged against
    "T_AUTO_REJECT": ("ticker_flags.limit_hit", "ticker_flags.auto_rejection_regime"),
}

# D-01: permanently unavailable, never rendered. T_COMMODITY has no data source at all
# (Phase 5 D-12) and is inert by design, not broken.
STRUCTURAL_TRIGGERS: frozenset[str] = frozenset({"T_COMMODITY"})

# D-01: field namespaces that are STRUCTURALLY partial by design.
#   ownership.* -- KSEI publishes monthly; it is stale by construction between publish dates
#   vendor.*    -- anything reachable only on a paid vendor tier (foreign-flow/broker-summary
#                  depth beyond IDX's own GetStockSummary). No such field exists yet; the prefix
#                  is declared now so adding one later is automatically structural.
STRUCTURAL_FIELD_PREFIXES: tuple[str, ...] = ("ownership.", "vendor.")

# Maps an etl_run_log.source value to the field namespaces it feeds, so a STALE/FAILED/PARTIAL
# run for a date can be traced to the specific fields it degraded. Plan 06-07's loader builds the
# stale_feeds set from etl_run_log; this mapping is what turns it into field namespaces.
FEED_TO_NAMESPACES: Mapping[str, tuple[str, ...]] = {
    "ohlcv_flow": ("ohlcv", "flow"),
    "ihsg": ("index_daily",),
    "ticker_flags": ("ticker_flags",),
    "announcements": ("announcements",),
    "corporate_actions": ("corporate_actions",),
    "financials": ("financials",),
    "ownership": ("ownership",),
    "macro": ("macro",),
    "indicators": ("indicators",),
}

# Namespaces that are NOT fed by an ETL job -- they come from git-committed position files or
# policy/IPS.md and therefore can never be "stale" in the STALE_DATA sense.
NON_FEED_NAMESPACES: frozenset[str] = frozenset({"position", "portfolio"})
