"""engine/triggers/rules.py -- TRIG-01/02/03/04. All seventeen rule functions from blueprint
7.2, plus `T_AUTO_REJECT` (TRIG-02's seventeenth, not in the blueprint table), and the
`ALL_RULES` registry that enumerates all of them: T_MOVE, T_GAP, T_VOLUME, T_VALUE_DRY,
T_ZONE_IN, T_STOP, T_TARGET, T_MA_CROSS, T_RSI (plan 05-04); T_ANNOUNCE, T_FILING, T_CA,
T_FLAG, T_MACRO, T_COMMODITY, T_STALE, T_AUTO_REJECT (plan 05-05).

Every function has the identical signature `def t_<name>(facts: TickerFacts) -> RuleResult:` and
performs NO I/O -- inputs are already-loaded, already-validated objects, exactly as the ETL
layer's auto-rejection `classify_limit_hit` classifier receives an already-validated `Regime`.
Every numeric constant is imported from `engine.triggers.thresholds`; no literal threshold
appears in this file.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from decimal import Decimal

from engine.risk.portfolio import position_value_idr
from engine.schema.indicator import ADTV20_SOURCE
from engine.schema.trigger import TriggerId
from engine.triggers.context import (
    RuleResult,
    TickerFacts,
    fired,
    not_applicable,
    quiet,
    unevaluable,
)
from engine.triggers.evidence import evidence_payload
from engine.triggers.thresholds import (
    GAP_THRESHOLD_PCT,
    MACRO_FX_MOVE_PCT,
    MOVE_SIGMA_MULTIPLE,
    RSI_OVERBOUGHT,
    RSI_OVERSOLD,
    STALE_REVIEW_DAYS,
    TRADING_DAYS_PER_YEAR,
    VALUE_DRY_MULTIPLE,
    VOLUME_RATIO_MULTIPLE,
    ZERO,
)


def t_move(facts: TickerFacts) -> RuleResult:
    if facts.bar is None or facts.prev_bar is None:
        return unevaluable("T_MOVE", "bar or prev_bar missing")
    if facts.indicators is None:
        return unevaluable("T_MOVE", "indicators row missing")
    if facts.indicators.realized_vol60 is None or facts.indicators.realized_vol60 <= 0:
        return unevaluable("T_MOVE", "realized_vol60 missing or non-positive")
    if facts.floors is None:
        return unevaluable("T_MOVE", "floors not computable (insufficient own-ticker history)")

    # indicators.realized_vol60 is ANNUALIZED; blueprint 7.2's stdev(ret_60d) is DAILY.
    daily_stdev = facts.indicators.realized_vol60 / Decimal(TRADING_DAYS_PER_YEAR).sqrt()
    ret_1d = facts.bar.close / facts.prev_bar.close - 1
    move_idr = abs(facts.bar.close - facts.prev_bar.close)

    # TRIG-04: BOTH the ratio condition AND the per-ticker absolute floor must hold -- `and`,
    # never `or` -- so a statistically-unusual-but-tiny move on a thin name cannot fire alone.
    if (
        abs(ret_1d) > MOVE_SIGMA_MULTIPLE * daily_stdev
        and move_idr >= facts.floors.move_floor_idr
    ):
        return fired(
            "T_MOVE",
            evidence_payload(
                "T_MOVE",
                ret_1d=ret_1d,
                daily_stdev_60d=daily_stdev,
                sigma_multiple=MOVE_SIGMA_MULTIPLE,
                move_idr=move_idr,
                move_floor_idr=facts.floors.move_floor_idr,
                close=facts.bar.close,
                prev_close=facts.prev_bar.close,
            ),
        )
    return quiet("T_MOVE")


def t_gap(facts: TickerFacts) -> RuleResult:
    if facts.bar is None or facts.prev_bar is None:
        return unevaluable("T_GAP", "bar or prev_bar missing")

    gap_pct = (facts.bar.open / facts.prev_bar.close - 1) * 100
    if abs(gap_pct) > GAP_THRESHOLD_PCT:
        return fired(
            "T_GAP",
            evidence_payload(
                "T_GAP",
                gap_pct=gap_pct,
                threshold_pct=GAP_THRESHOLD_PCT,
                open=facts.bar.open,
                prev_close=facts.prev_bar.close,
            ),
        )
    return quiet("T_GAP")


def t_volume(facts: TickerFacts) -> RuleResult:
    if facts.bar is None:
        return unevaluable("T_VOLUME", "bar missing")
    vol_ma20 = facts.indicators.vol_ma20 if facts.indicators is not None else None
    if vol_ma20 is None or vol_ma20 <= 0:
        return unevaluable("T_VOLUME", "vol_ma20 missing or non-positive")
    if facts.floors is None:
        return unevaluable("T_VOLUME", "floors not computable (insufficient own-ticker history)")

    # Recomputed locally from bar.volume/vol_ma20 rather than reading indicators.vol_ratio:
    # vol_ratio is computed over the ADJUSTED volume series inside compute_from_bars, and
    # facts.bar.volume is that same adjusted volume, so recomputing keeps the evidence payload
    # self-consistent even if the two ever diverge.
    vol_ratio = Decimal(facts.bar.volume) / vol_ma20

    if (
        facts.bar.volume > VOLUME_RATIO_MULTIPLE * vol_ma20
        and facts.bar.volume >= facts.floors.volume_floor_shares
    ):
        return fired(
            "T_VOLUME",
            evidence_payload(
                "T_VOLUME",
                volume=facts.bar.volume,
                vol_ma20=vol_ma20,
                vol_ratio=vol_ratio,
                ratio_threshold=VOLUME_RATIO_MULTIPLE,
                volume_floor_shares=facts.floors.volume_floor_shares,
            ),
        )
    return quiet("T_VOLUME")


def t_value_dry(facts: TickerFacts) -> RuleResult:
    """ALWAYS ESCALATES (blueprint 7.2 HARD RULE)."""
    if facts.indicators is None:
        return unevaluable("T_VALUE_DRY", "indicators row missing")

    # Read adtv20 from `facts.indicators`, NEVER from `facts.position.adtv20_idr` -- the
    # frontmatter field is permanently null in v1 (05-RESEARCH.md Pitfall 2). Do not
    # "simplify" this back to the frontmatter field.
    adtv20_idr = facts.indicators.adtv20_idr
    if adtv20_idr is None or facts.indicators.adtv20_source != ADTV20_SOURCE:
        # Fail-closed reading of RISK-02: a derived (not IDX-reported-median) ADTV, or a
        # missing one, is treated as unevaluable rather than "did not fire".
        return unevaluable(
            "T_VALUE_DRY",
            "adtv20_idr missing or adtv20_source is not the one known-good provenance",
        )

    position_value = position_value_idr(facts.position.current_weight_pct, facts.portfolio)
    if adtv20_idr < position_value * VALUE_DRY_MULTIPLE:
        return fired(
            "T_VALUE_DRY",
            evidence_payload(
                "T_VALUE_DRY",
                adtv20_idr=adtv20_idr,
                adtv20_source=facts.indicators.adtv20_source,
                position_value_idr=position_value,
                current_weight_pct=facts.position.current_weight_pct,
                total_equity_idr=facts.portfolio.total_equity_idr,
                multiple=VALUE_DRY_MULTIPLE,
            ),
        )
    return quiet("T_VALUE_DRY")


def t_zone_in(facts: TickerFacts) -> RuleResult:
    if facts.position.buy_zone is None:
        return not_applicable("T_ZONE_IN", "no buy_zone set on this position")
    if facts.bar is None or facts.prev_bar is None:
        return unevaluable("T_ZONE_IN", "bar or prev_bar missing")

    low = Decimal(str(facts.position.buy_zone[0]))
    high = Decimal(str(facts.position.buy_zone[1]))
    close = facts.bar.close
    prev_close = facts.prev_bar.close

    # Fires on ENTRY, not merely on being inside the zone -- so a multi-week stay inside the
    # zone fires once, not on every day it holds.
    entered_today = low <= close <= high
    inside_yesterday = low <= prev_close <= high
    if entered_today and not inside_yesterday:
        return fired(
            "T_ZONE_IN",
            evidence_payload(
                "T_ZONE_IN",
                close=close,
                prev_close=prev_close,
                buy_zone_low=low,
                buy_zone_high=high,
            ),
        )
    return quiet("T_ZONE_IN")


def t_stop(facts: TickerFacts) -> RuleResult:
    """ALWAYS ESCALATES (blueprint 7.2 HARD RULE)."""
    if facts.position.stop is None:
        return not_applicable("T_STOP", "no stop set on this position")
    if facts.bar is None:
        return unevaluable("T_STOP", "bar missing")

    stop = Decimal(str(facts.position.stop))
    if facts.bar.close < stop:
        return fired("T_STOP", evidence_payload("T_STOP", close=facts.bar.close, stop=stop))
    return quiet("T_STOP")


def t_target(facts: TickerFacts) -> RuleResult:
    if not facts.position.targets:
        return not_applicable("T_TARGET", "no targets set on this position")
    if facts.bar is None:
        return unevaluable("T_TARGET", "bar missing")

    # targets is validated ascending by the position schema.
    targets = [Decimal(str(target)) for target in facts.position.targets]
    close = facts.bar.close
    hit_indices = [index for index, target in enumerate(targets) if close >= target]
    if hit_indices:
        # Report the HIGHEST target reached -- a gap through two targets reads as reaching the
        # higher one, not the first.
        target_index = max(hit_indices)
        return fired(
            "T_TARGET",
            evidence_payload(
                "T_TARGET",
                close=close,
                target_hit=targets[target_index],
                target_index=target_index,
                targets=targets,
            ),
        )
    return quiet("T_TARGET")


def t_ma_cross(facts: TickerFacts) -> RuleResult:
    if facts.indicators is None or facts.prev_indicators is None:
        return unevaluable("T_MA_CROSS", "indicators or prev_indicators row missing")

    sma50, sma200 = facts.indicators.sma50, facts.indicators.sma200
    prev_sma50, prev_sma200 = facts.prev_indicators.sma50, facts.prev_indicators.sma200
    if sma50 is None or sma200 is None or prev_sma50 is None or prev_sma200 is None:
        # sma200 needs 200 prior bars -- the normal state early in a ticker's history (CBDK has
        # 374 rows total).
        return unevaluable("T_MA_CROSS", "sma50/sma200 not yet warmed up today or yesterday")

    today = sma50 - sma200
    prev = prev_sma50 - prev_sma200
    # An exact zero on either side counts as no cross, not a cross.
    crossed = (today > ZERO and prev < ZERO) or (today < ZERO and prev > ZERO)
    if crossed:
        direction = "GOLDEN" if today > ZERO else "DEATH"
        return fired(
            "T_MA_CROSS",
            evidence_payload(
                "T_MA_CROSS",
                sma50=sma50,
                sma200=sma200,
                prev_sma50=prev_sma50,
                prev_sma200=prev_sma200,
                direction=direction,
            ),
        )
    return quiet("T_MA_CROSS")


def t_rsi(facts: TickerFacts) -> RuleResult:
    if facts.indicators is None or facts.indicators.rsi14 is None:
        return unevaluable("T_RSI", "indicators row or rsi14 missing")

    rsi14 = facts.indicators.rsi14
    if rsi14 > RSI_OVERBOUGHT:
        return fired(
            "T_RSI",
            evidence_payload(
                "T_RSI",
                rsi14=rsi14,
                overbought=RSI_OVERBOUGHT,
                oversold=RSI_OVERSOLD,
                side="OVERBOUGHT",
            ),
        )
    if rsi14 < RSI_OVERSOLD:
        return fired(
            "T_RSI",
            evidence_payload(
                "T_RSI",
                rsi14=rsi14,
                overbought=RSI_OVERBOUGHT,
                oversold=RSI_OVERSOLD,
                side="OVERSOLD",
            ),
        )
    return quiet("T_RSI")


# ---------------------------------------------------------------------------------------
# plan 05-05: Corporate / Risk / Macro / Hygiene rules
# ---------------------------------------------------------------------------------------


def t_announce(facts: TickerFacts) -> RuleResult:
    """Contract: the orchestrator supplies `facts.new_announcements` already filtered to
    `published_at::date == facts.day` -- the blueprint's "since last run" is ambiguous, and this
    phase resolves it as per-evaluation-date, matching every other per-day rule in this module.

    UNEVALUABLE (not QUIET) when `facts.day` precedes
    `engine.etl.announcements.RETENTION_FLOOR` (2023-07-01): the feed provably has no rows for
    that date, which is a data-retention gap, not "checked, found nothing" (T-05-24).
    """
    if facts.announcements_below_retention:
        return unevaluable(
            "T_ANNOUNCE", "announcements feed has no retention before 2023-07-01"
        )
    if facts.new_announcements:
        # Capped at the first 10 for the evidence payload -- the full set stays queryable in
        # the `announcements` table; this is a display/audit sample, not the record of truth.
        titles = [announcement.title for announcement in facts.new_announcements[:10]]
        categories = sorted(
            {
                announcement.category
                for announcement in facts.new_announcements
                if announcement.category
            }
        )
        first_published_at = min(
            announcement.published_at for announcement in facts.new_announcements
        )
        return fired(
            "T_ANNOUNCE",
            evidence_payload(
                "T_ANNOUNCE",
                count=len(facts.new_announcements),
                titles=titles,
                categories=categories,
                first_published_at=first_published_at,
            ),
        )
    return quiet("T_ANNOUNCE")


def t_filing(facts: TickerFacts) -> RuleResult:
    """UNEVALUABLE (not QUIET) when there are no dated new filings but at least one filing
    exists with a NULL `filed_at` -- a filing this rule cannot date to an evaluation day is a
    data gap, not evidence that nothing was filed."""
    if not facts.new_filings and facts.undated_filings > 0:
        return unevaluable(
            "T_FILING",
            f"{facts.undated_filings} filing(s) exist with no filed_at date to evaluate against",
        )
    if facts.new_filings:
        return fired(
            "T_FILING",
            evidence_payload(
                "T_FILING",
                count=len(facts.new_filings),
                periods=[filing.period for filing in facts.new_filings],
                statements=[filing.statement for filing in facts.new_filings],
            ),
        )
    return quiet("T_FILING")


def t_ca(facts: TickerFacts) -> RuleResult:
    """FIRED under either blueprint condition; `reason` records which. "new_action" -- a
    corporate action whose `ex_date` or `cum_date` equals `facts.day` -- takes priority when
    both hold, since a corporate action happening today is a stronger fact than one merely
    approaching, and "new_action" is evaluable regardless of whether the lookahead window
    resolved (it never reads `facts.upcoming_trading_days`).

    "ex_date_upcoming" -- an `ex_date` falling within `facts.upcoming_trading_days`, which the
    orchestrator populates with the next CA_LOOKAHEAD_TRADING_DAYS trading days from the
    calendar oracle, never a weekday calculation (DATA-08).

    UNEVALUABLE only when there is no same-day action AND `facts.upcoming_trading_days` is empty
    -- the calendar oracle could not resolve the lookahead (e.g. the evaluation date sits at the
    end of loaded history). A lookahead rule with no lookahead window is not the same as a
    lookahead that found nothing.
    """
    same_day = [
        ca for ca in facts.corporate_actions
        if ca.ex_date == facts.day or ca.cum_date == facts.day
    ]
    if same_day:
        return fired(
            "T_CA",
            evidence_payload(
                "T_CA",
                action_ids=[ca.id for ca in same_day],
                action_types=[ca.action_type for ca in same_day],
                ex_dates=[ca.ex_date for ca in same_day],
                reason="new_action",
                lookahead_trading_days=len(facts.upcoming_trading_days),
            ),
        )

    if not facts.upcoming_trading_days:
        return unevaluable(
            "T_CA",
            "calendar oracle returned no upcoming trading days -- lookahead window unresolved",
        )

    upcoming = [
        ca for ca in facts.corporate_actions
        if ca.ex_date is not None and ca.ex_date in facts.upcoming_trading_days
    ]
    if upcoming:
        return fired(
            "T_CA",
            evidence_payload(
                "T_CA",
                action_ids=[ca.id for ca in upcoming],
                action_types=[ca.action_type for ca in upcoming],
                ex_dates=[ca.ex_date for ca in upcoming],
                reason="ex_date_upcoming",
                lookahead_trading_days=len(facts.upcoming_trading_days),
            ),
        )
    return quiet("T_CA")


def t_macro(facts: TickerFacts) -> RuleResult:
    """T_MACRO is portfolio-wide, not per-ticker: `facts.macro` is populated identically for
    every holding on a given evaluation day, so this rule fires for every position
    simultaneously on a BI-rate change or FX move day. That is correct, and it is a known
    contributor to the TRIG-06 quiet-day rate that plan 05-10's tuning loop must look at
    explicitly.

    UNEVALUABLE when `facts.macro is None`, or when neither the BI-rate pair nor the USD/IDR
    pair is available to compare -- a macro rule with no macro data has not been checked. QUIET
    when at least one pair was checkable and neither condition held; the unavailable pair's
    values are left `None` in the evidence to record which pair was actually checkable.
    """
    if facts.macro is None:
        return unevaluable("T_MACRO", "no macro snapshot available for this evaluation day")

    macro = facts.macro
    rate_checkable = macro.bi_rate is not None and macro.prev_bi_rate is not None
    fx_checkable = macro.usdidr is not None and macro.usdidr_5d_ago is not None
    if not rate_checkable and not fx_checkable:
        return unevaluable(
            "T_MACRO", "neither the BI-rate pair nor the USD/IDR pair is available to compare"
        )

    rate_fired = bool(rate_checkable and macro.bi_rate != macro.prev_bi_rate)

    fx_move_pct: Decimal | None = None
    fx_fired = False
    if fx_checkable:
        assert macro.usdidr is not None and macro.usdidr_5d_ago is not None
        fx_move_pct = abs(macro.usdidr / macro.usdidr_5d_ago - 1) * 100
        fx_fired = fx_move_pct > MACRO_FX_MOVE_PCT

    if rate_fired and fx_fired:
        trigger = "BOTH"
    elif rate_fired:
        trigger = "BI_RATE_CHANGE"
    elif fx_fired:
        trigger = "FX_MOVE"
    else:
        trigger = None

    if trigger is None:
        return quiet("T_MACRO")
    return fired(
        "T_MACRO",
        evidence_payload(
            "T_MACRO",
            trigger=trigger,
            bi_rate=macro.bi_rate,
            prev_bi_rate=macro.prev_bi_rate,
            usdidr=macro.usdidr,
            usdidr_5d_ago=macro.usdidr_5d_ago,
            fx_move_pct=fx_move_pct,
            fx_threshold_pct=MACRO_FX_MOVE_PCT,
        ),
    )


def t_stale(facts: TickerFacts) -> RuleResult:
    """Calendar days, not trading days -- the blueprint says "older than 90 days" and this is a
    hygiene rule about human attention, not about market sessions. Do not "correct" this to the
    calendar oracle later.

    Never UNEVALUABLE: `last_reviewed` is a required position field.

    IMPORTANT for the TRIG-06 replay: under D-03 the replay projects today's `last_reviewed`
    backward as a constant, which makes `days_since_review` NEGATIVE for every historical
    evaluation date. This rule is therefore QUIET (not FIRED, not an error) for a negative
    value -- a known artefact of the synthetic backtest, not a bug.
    """
    days_since_review = (facts.day - facts.position.last_reviewed).days
    if days_since_review > STALE_REVIEW_DAYS:
        return fired(
            "T_STALE",
            evidence_payload(
                "T_STALE",
                last_reviewed=facts.position.last_reviewed,
                days_since_review=days_since_review,
                threshold_days=STALE_REVIEW_DAYS,
            ),
        )
    return quiet("T_STALE")


def t_flag(facts: TickerFacts) -> RuleResult:
    """ALWAYS ESCALATES (blueprint 7.2 HARD RULE). Blueprint condition: "any change in
    `ticker_flags`". Compares `facts.flags` against `facts.prev_flags` across exactly five
    ticker-property fields: `uma`, `suspended`, `special_notation` (compared as SORTED tuples --
    DATA-10 stores a SET of codes, so raw ordering carries no meaning), `full_call_auction`,
    `listing_board`.

    `limit_hit` is DELIBERATELY EXCLUDED from this comparison -- it changes on most bars and is
    `T_AUTO_REJECT`'s subject, not `T_FLAG`'s. Folding it in would make an always-escalating
    trigger fire almost daily and would collapse the TRIG-06 quiet-day rate. `FlagsSnapshot` was
    also never given an `auto_rejection_regime` field, for the same reason: it is a
    policy-lookup id, not a ticker property.

    UNEVALUABLE when `facts.flags is None` or `facts.prev_flags is None` -- with only one
    snapshot there is no change to detect, and QUIET would assert "nothing changed" from a
    single observation.
    """
    if facts.flags is None or facts.prev_flags is None:
        return unevaluable("T_FLAG", "flags or prev_flags snapshot missing")

    before: dict[str, object] = {}
    after: dict[str, object] = {}
    changed_fields: list[str] = []

    def _compare(field_name: str, before_value: object, after_value: object) -> None:
        if before_value != after_value:
            changed_fields.append(field_name)
            before[field_name] = before_value
            after[field_name] = after_value

    _compare("uma", facts.prev_flags.uma, facts.flags.uma)
    _compare("suspended", facts.prev_flags.suspended, facts.flags.suspended)
    _compare(
        "special_notation",
        tuple(sorted(facts.prev_flags.special_notation)),
        tuple(sorted(facts.flags.special_notation)),
    )
    _compare(
        "full_call_auction", facts.prev_flags.full_call_auction, facts.flags.full_call_auction
    )
    _compare("listing_board", facts.prev_flags.listing_board, facts.flags.listing_board)

    if changed_fields:
        return fired(
            "T_FLAG",
            evidence_payload(
                "T_FLAG", changed_fields=changed_fields, before=before, after=after
            ),
        )
    return quiet("T_FLAG")


def t_commodity(facts: TickerFacts) -> RuleResult:
    """D-12. Permanent, explicit "data unavailable" stub for v1 -- ALWAYS UNEVALUABLE, NEVER
    QUIET. `macro` holds only BI_RATE, USDIDR_BUY, USDIDR_SELL (engine/etl/macro.py); no
    sector-linked commodity series is ingested, so this rule has never had a chance to fire. A
    silent "did not fire" would be indistinguishable from "checked and found nothing" and would
    inflate the TRIG-06 quiet-day gate with a rule that was never evaluated (05-RESEARCH.md
    Pitfall 3 / D-12) -- `UNEVALUABLE` is the entire mechanism that prevents that, and
    `trigger_runs.unevaluable_count` surfaces it in every run row.

    TODO(DATA-15): becomes real once sector-linked coal and nickel price series exist in
    `macro`, plus a sector-to-commodity mapping to select the right series per ticker. Backlog
    item, not Phase 5 scope.

    Signature stays `(facts: TickerFacts) -> RuleResult` so `ALL_RULES` remains uniform -- this
    function takes no special-casing anywhere else in the codebase.
    """
    return unevaluable(
        "T_COMMODITY",
        "no commodity price series is ingested (macro holds only BI_RATE, USDIDR_BUY, "
        "USDIDR_SELL); DATA-15 commodity ingestion is a backlog item, not Phase 5 scope",
    )


def t_auto_reject(facts: TickerFacts) -> RuleResult:
    """TRIG-02, ALWAYS ESCALATES. The seventeenth trigger, not in the blueprint 7.2 table.

    Reads `facts.flags.limit_hit`, which `engine/etl/ticker_flags.py` already computed in
    Phase 3 via the ETL layer's auto-rejection `classify_limit_hit` classifier. This rule does
    NOT recompute a limit band and must not import that classifier's module.

    UNEVALUABLE when `facts.flags is None` or `limit_hit is None` -- a NULL `limit_hit` means
    the auto-rejection regime was not operator-confirmed for that date, i.e. the answer is
    unknowable, mirroring `classify_limit_hit`'s own "an unknown never masquerades as 'NONE'"
    discipline. QUIET iff `limit_hit == "NONE"`. FIRED iff `limit_hit in ("ARA", "ARB")`.

    This trigger is deliberately distinct from `T_MOVE`/`T_GAP`: a limit close will typically
    fire all three, which is intended -- "closed at the limit" is a categorically different
    fact from "moved a lot".
    """
    if facts.flags is None or facts.flags.limit_hit is None:
        return unevaluable(
            "T_AUTO_REJECT",
            "limit_hit is unknowable (flags snapshot missing or auto-rejection regime not "
            "operator-confirmed for this date)",
        )

    limit_hit = facts.flags.limit_hit
    close = facts.bar.close if facts.bar is not None else None
    prev_close = facts.prev_bar.close if facts.prev_bar is not None else None

    if limit_hit in ("ARA", "ARB"):
        return fired(
            "T_AUTO_REJECT",
            evidence_payload(
                "T_AUTO_REJECT",
                limit_hit=limit_hit,
                close=close,
                prev_close=prev_close,
                auto_rejection_regime=facts.flags.auto_rejection_regime,
            ),
        )
    return quiet("T_AUTO_REJECT")


# ---------------------------------------------------------------------------------------
# TRIG-03: the registry. This mapping, plus `engine.schema.trigger.ALWAYS_ESCALATING`, is how
# the always-escalating set is identifiable with no LLM tier present anywhere in the call graph.
# ---------------------------------------------------------------------------------------

ALL_RULES: Mapping[TriggerId, Callable[[TickerFacts], RuleResult]] = {
    "T_MOVE": t_move,
    "T_GAP": t_gap,
    "T_VOLUME": t_volume,
    "T_VALUE_DRY": t_value_dry,
    "T_ZONE_IN": t_zone_in,
    "T_STOP": t_stop,
    "T_TARGET": t_target,
    "T_MA_CROSS": t_ma_cross,
    "T_RSI": t_rsi,
    "T_ANNOUNCE": t_announce,
    "T_FILING": t_filing,
    "T_CA": t_ca,
    "T_FLAG": t_flag,
    "T_MACRO": t_macro,
    "T_COMMODITY": t_commodity,
    "T_STALE": t_stale,
    "T_AUTO_REJECT": t_auto_reject,
}
