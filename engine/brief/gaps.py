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

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from engine.schema.trigger import TriggerId
from engine.triggers.context import RuleResult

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
#
# An entry mapping to an EMPTY tuple means the source is deliberately not a gap signal at
# all -- distinct from being absent, which falls through to the source's own name.
FEED_TO_NAMESPACES: Mapping[str, tuple[str, ...]] = {
    "ohlcv_flow": ("ohlcv", "flow"),
    "ihsg": ("index_daily",),
    "ticker_flags": ("ticker_flags",),
    "announcements": ("announcements",),
    "corporate_actions": ("corporate_actions",),
    "financials": ("financials",),
    "ownership": ("ownership",),
    "macro": ("macro",),
    "indicators": ("indicators",),        # already declared; nothing wrote it until Phase 11
    # Phase 11 / D-05. Two COMPUTE sources, not ingested feeds. scripts/daily_engine.py's
    # DATA_STEPS writes both into etl_run_log with run_key = day.isoformat(), so
    # engine/brief/load.py's default _match_exact_day matcher picks them up unchanged.
    #
    # adjust -> ohlcv, NOT "adjust": a failed adj_factor recompute does not degrade some
    # abstract "adjust" namespace, it degrades the PRICE SERIES itself. Every level-based
    # trigger reads ohlcv.close/high/low, so mapping it here is what makes a fired T_ZONE_IN
    # or T_STOP on an unadjusted series a BLOCKING gap (classify_gaps step 7) instead of a
    # cosmetic note. This is DATA-06/DATA-07 enforced at the brief boundary: an unadjusted
    # rights issue must never drive a rating change.
    "adjust": ("ohlcv",),
    # reconcile -> NOTHING, deliberately. DATA-18 is a cross-check that reports IDX-vs-
    # yfinance divergence as a stored number; it is never a source of record for any field.
    # Its run_for_window returns PARTIAL for any breach OR gap, which is a routine and useful
    # outcome, so letting _stale_namespaces' fall-through invent a "reconcile" namespace
    # would put a spurious `reconcile.*` DEGRADED gap in the brief on ordinary days and
    # erode OPS-06's ~1-alert-per-week budget (D-06). An empty tuple makes
    # `out.update(FEED_TO_NAMESPACES.get(feed, (feed,)))` a no-op for this source.
    "reconcile": (),
    # ta_pivots -> NOTHING, deliberately (D-21-15). No Phase 21 brief field reads ta_pivots, so
    # the PARTIAL row stays in etl_run_log without adding a brief gap. Phase 25 revisits when
    # A2 consumes TA evidence.
    "ta_pivots": (),
}

# Namespaces that are NOT fed by an ETL job -- they come from git-committed position files or
# policy/IPS.md and therefore can never be "stale" in the STALE_DATA sense.
NON_FEED_NAMESPACES: frozenset[str] = frozenset({"position", "portfolio"})


@dataclass(frozen=True)
class GapItem:
    ticker: str                    # or "BOOK" for portfolio-wide feeds (macro, index_daily)
    tier: GapTier
    field: str                     # "indicators.rsi14" | "ohlcv.*" for a whole stale namespace
    trigger_id: TriggerId | None   # the trigger this gap blocks (BLOCKING) or came from
    reason: str                    # verbatim from RuleResult.reason, or the STALE_DATA text


@dataclass(frozen=True)
class GapReport:
    items: tuple[GapItem, ...]

    @property
    def visible(self) -> tuple[GapItem, ...]:
        """D-04: STRUCTURAL gaps are never rendered. This is the only accessor the renderer
        may use for the '## Data gaps' section."""
        return tuple(i for i in self.items if i.tier != "STRUCTURAL")

    @property
    def degraded(self) -> tuple[GapItem, ...]:
        return tuple(i for i in self.items if i.tier == "DEGRADED")

    @property
    def blocking(self) -> tuple[GapItem, ...]:
        return tuple(i for i in self.items if i.tier == "BLOCKING")

    def blocking_for(self, ticker: str) -> tuple[GapItem, ...]:
        return tuple(i for i in self.blocking if i.ticker == ticker)

    def rating_change_refused(self, ticker: str) -> bool:
        return bool(self.blocking_for(ticker))


def _stale_namespaces(stale_feeds: Collection[str]) -> frozenset[str]:
    """Map etl_run_log.source values to field namespaces. An unknown source is passed through
    as its own namespace rather than dropped -- a feed nobody mapped is still a real gap."""
    out: set[str] = set()
    for feed in stale_feeds:
        out.update(FEED_TO_NAMESPACES.get(feed, (feed,)))
    return frozenset(out)


def _is_structural(trigger_id: TriggerId, fields: tuple[str, ...]) -> bool:
    if trigger_id in STRUCTURAL_TRIGGERS:
        return True
    if not fields:                       # no data source declared at all
        return True
    return all(f.startswith(STRUCTURAL_FIELD_PREFIXES) for f in fields)


def classify_gaps(
    *,
    ticker: str,
    results: Sequence[RuleResult],
    stale_feeds: Collection[str] = (),
) -> tuple[GapItem, ...]:
    """Classify one ticker's rule results (plus this date's stale ETL feeds) into the three-tier
    gap taxonomy. See the module docstring for the D-01..D-04 definitions and the algorithm
    breakdown in 06-03-PLAN.md Task 2."""
    stale_ns = _stale_namespaces(stale_feeds)
    items: list[GapItem] = []
    structural_trigger_ids: set[TriggerId] = set()

    # 1. Structural pass.
    for r in results:
        if r.status != "UNEVALUABLE":
            continue
        fields = TRIGGER_REQUIRED_FIELDS[r.trigger_id]
        if _is_structural(r.trigger_id, fields):
            structural_trigger_ids.add(r.trigger_id)
            field = fields[0] if fields else f"{r.trigger_id.lower()}.*"
            items.append(
                GapItem(
                    ticker=ticker,
                    tier="STRUCTURAL",
                    field=field,
                    trigger_id=r.trigger_id,
                    reason=r.reason or "",
                )
            )

    # 2. QUIET / NOT_APPLICABLE produce nothing -- handled implicitly by only ever looking at
    #    UNEVALUABLE and FIRED results below.

    # 4. Unevaluable-field set (excludes structural triggers/fields).
    unevaluable_fields: set[str] = set()
    for r in results:
        if r.status != "UNEVALUABLE" or r.trigger_id in structural_trigger_ids:
            continue
        for f in TRIGGER_REQUIRED_FIELDS[r.trigger_id]:
            if not f.startswith(STRUCTURAL_FIELD_PREFIXES):
                unevaluable_fields.add(f)

    # 5. Degraded pass: one DEGRADED GapItem per required field of each non-structural
    #    UNEVALUABLE result.
    for r in results:
        if r.status != "UNEVALUABLE" or r.trigger_id in structural_trigger_ids:
            continue
        for f in TRIGGER_REQUIRED_FIELDS[r.trigger_id]:
            if f.startswith(STRUCTURAL_FIELD_PREFIXES):
                continue
            items.append(
                GapItem(
                    ticker=ticker,
                    tier="DEGRADED",
                    field=f,
                    trigger_id=r.trigger_id,
                    reason=r.reason or "",
                )
            )

    # 6. Stale-feed pass.
    for ns in stale_ns:
        if ns in NON_FEED_NAMESPACES:
            continue
        tier: GapTier = "STRUCTURAL" if f"{ns}." in STRUCTURAL_FIELD_PREFIXES else "DEGRADED"
        items.append(
            GapItem(
                ticker=ticker,
                tier=tier,
                field=f"{ns}.*",
                trigger_id=None,
                reason=f"STALE_DATA: the {ns} feed did not refresh for this date",
            )
        )

    # 7. Blocking pass (BRIEF-09).
    for r in results:
        if r.status != "FIRED":
            continue
        required = TRIGGER_REQUIRED_FIELDS[r.trigger_id]
        for f in required:
            if f.startswith(STRUCTURAL_FIELD_PREFIXES):
                continue
            namespace = f.split(".", 1)[0]
            if f in unevaluable_fields or namespace in stale_ns:
                items.append(
                    GapItem(
                        ticker=ticker,
                        tier="BLOCKING",
                        field=f,
                        trigger_id=r.trigger_id,
                        reason=(
                            f"{r.trigger_id} fired on evidence whose field {f} is unevaluable "
                            "or stale for this date; a rating change driven by this trigger is "
                            "refused (BRIEF-09)"
                        ),
                    )
                )

    # 8. Sort + dedupe.
    deduped = sorted(
        set(items),
        key=lambda i: (i.ticker, i.tier, i.field, i.trigger_id or ""),
    )
    return tuple(deduped)


def merge(reports: Iterable[Sequence[GapItem]]) -> GapReport:
    """Combine per-ticker classifications into the single GapReport the brief renders."""
    all_items: list[GapItem] = []
    for report in reports:
        all_items.extend(report)
    return GapReport(items=tuple(all_items))
