"""engine/risk/checks.py -- RISK-01..06. Five deterministic, pure per-date checks over the
current book (single-position weight, sector weight, top-five concentration, liquidity,
ticker flags) plus `run_checks`, the RISK-06 assembler.

RISK-06's phrasing is the whole design constraint: these checks "fail, they do not opine"
(blueprint §7.3). Every check on every evaluated date produces a written PASS, WARN or BLOCK
row with its limit, its observed value and its evidence -- a missing row is never a pass.

Every function in this module is pure: no I/O, no database connection, mirroring
`engine/etl/auto_rejection.py::classify_limit_hit`. All inputs arrive through `BookSnapshot`.
"""
from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

from engine.risk import limits
from engine.risk.book import BookSnapshot, TickerRisk
from engine.risk.grandfather import grandfather_for
from engine.risk.portfolio import position_value_idr
from engine.risk.version import RISK_RULESET_VER
from engine.schema.indicator import ADTV20_SOURCE
from engine.schema.risk_verdict import BOOK_SUBJECT, CheckId, RiskVerdictRow, Verdict


def check_single_position(book: BookSnapshot) -> tuple[RiskVerdictRow, ...]:
    """RISK-01. One row per HOLDING ticker, on every evaluated date -- PASS is data (RISK-06).

    `position.position_cap_pct` is compared directly against `current_weight_pct` rather than
    re-derived from `conviction` (05-RESEARCH Pattern 6): IPS.md's caps are 30% (or 15% at
    conviction <= 3), and the position's own `position_cap_pct` field is already the
    operator's hand-maintained, conviction-aware answer. Recomputing the
    `conviction <= 3 -> 15%` branch here would duplicate logic that can drift from IPS.md if
    either side changes without the other.
    """
    rows: list[RiskVerdictRow] = []
    for ticker_risk in book.tickers:
        position = ticker_risk.position
        observed = Decimal(str(position.current_weight_pct))
        cap = Decimal(str(position.position_cap_pct))

        # Pattern 6 defensive sanity check: position_cap_pct is the operator's hand-
        # maintained field with no automated enforcement of the conviction<->cap coupling
        # until JRNL-04 (Phase 8). A False result here FLAGS the mismatch in evidence; it
        # never changes the verdict below, which is driven only by observed vs. cap. This is
        # cheap insurance, not a gate.
        cap_coupling_ok = (
            cap == limits.CONVICTION_LOW_CAP_PCT
            and position.conviction <= limits.CONVICTION_LOW_THRESHOLD
        ) or (
            cap == limits.SINGLE_POSITION_CAP_PCT
            and position.conviction > limits.CONVICTION_LOW_THRESHOLD
        )
        cap_coupling_note = (
            None
            if cap_coupling_ok
            else (
                f"position_cap_pct={position.position_cap_pct} does not match IPS.md's "
                f"conviction->cap mapping for conviction={position.conviction}"
            )
        )

        grandfathered_entry = None
        verdict: Verdict
        if observed <= cap:
            verdict = "PASS"
        else:
            grandfathered_entry = grandfather_for(
                book.grandfathered,
                subject_type="position",
                subject=position.ticker,
                observed_pct=position.current_weight_pct,
            )
            verdict = "WARN" if grandfathered_entry is not None else "BLOCK"

        rows.append(
            RiskVerdictRow(
                ts=book.day,
                check_id="single_position",
                subject=position.ticker,
                verdict=verdict,
                limit_value=f"{position.position_cap_pct}%",
                observed_value=f"{position.current_weight_pct}%",
                grandfathered=grandfathered_entry is not None,
                evidence={
                    "conviction": position.conviction,
                    "position_cap_pct": position.position_cap_pct,
                    "current_weight_pct": position.current_weight_pct,
                    "grandfathered_weight_pct": (
                        grandfathered_entry.weight_pct
                        if grandfathered_entry is not None
                        else None
                    ),
                    "cap_coupling_ok": cap_coupling_ok,
                    "cap_coupling_note": cap_coupling_note,
                },
                ruleset_ver=RISK_RULESET_VER,
                source="COMPUTED",
                as_of=book.as_of,
            )
        )
    return tuple(rows)


def check_sector(book: BookSnapshot) -> tuple[RiskVerdictRow, ...]:
    """RISK-01 (sector variant). One row per sector present in the book, on every evaluated
    date. `subject` is the sector name verbatim from the frontmatter. Sector names are
    compared case-insensitively against the grandfather file (that behaviour lives in
    `grandfather_for`, plan 05-02), but the `subject` written to the row is always the
    frontmatter spelling.
    """
    sectors: dict[str, list[TickerRisk]] = {}
    for ticker_risk in book.tickers:
        sectors.setdefault(ticker_risk.position.sector, []).append(ticker_risk)

    rows: list[RiskVerdictRow] = []
    for sector_name in sorted(sectors):
        members = sectors[sector_name]
        member_weights = {
            tr.position.ticker: tr.position.current_weight_pct for tr in members
        }
        total_weight_pct = sum(member_weights.values())
        total = Decimal(str(total_weight_pct))

        grandfathered_entry = None
        verdict: Verdict
        if total <= limits.SECTOR_CAP_PCT:
            verdict = "PASS"
        else:
            grandfathered_entry = grandfather_for(
                book.grandfathered,
                subject_type="sector",
                subject=sector_name,
                observed_pct=total_weight_pct,
            )
            verdict = "WARN" if grandfathered_entry is not None else "BLOCK"

        rows.append(
            RiskVerdictRow(
                ts=book.day,
                check_id="sector",
                subject=sector_name,
                verdict=verdict,
                limit_value=f"{limits.SECTOR_CAP_PCT}%",
                observed_value=f"{total_weight_pct}%",
                grandfathered=grandfathered_entry is not None,
                evidence={
                    "sector": sector_name,
                    "members": sorted(member_weights),
                    "member_weights": member_weights,
                    "total_weight_pct": total_weight_pct,
                    "cap_pct": float(limits.SECTOR_CAP_PCT),
                    "grandfathered_weight_pct": (
                        grandfathered_entry.weight_pct
                        if grandfathered_entry is not None
                        else None
                    ),
                },
                ruleset_ver=RISK_RULESET_VER,
                source="COMPUTED",
                as_of=book.as_of,
            )
        )
    return tuple(rows)


def check_top5_concentration(book: BookSnapshot) -> tuple[RiskVerdictRow, ...]:
    """RISK-01 (top-5 variant). Exactly one row, `subject=BOOK_SUBJECT`, on every evaluated
    date -- including a book with no HOLDING tickers at all (an empty book is 0% concentrated,
    which is itself a written fact, not silence).

    `policy/IPS.md`'s Position Sizing table marks this row's action-on-breach as "Warn" while
    the other three rows all say "Block increase" -- an asymmetry easy to "normalise" away by
    a reader who assumes every risk breach blocks. It does not: this check never returns
    BLOCK. `grandfathered` stays False here -- IPS.md's own grandfather table marks the top-5
    line "Compliant" and it is deliberately absent from `grandfathered_breaches.yml`, so there
    is nothing to grandfather.
    """
    ranked = sorted(book.tickers, key=lambda tr: tr.position.current_weight_pct, reverse=True)
    top = ranked[: limits.TOP5_COUNT]
    member_weights = {tr.position.ticker: tr.position.current_weight_pct for tr in top}
    total_weight_pct = sum(member_weights.values())
    total = Decimal(str(total_weight_pct))

    verdict: Verdict = "PASS" if total <= limits.TOP5_CAP_PCT else limits.TOP5_BREACH_VERDICT

    row = RiskVerdictRow(
        ts=book.day,
        check_id="top5_concentration",
        subject=BOOK_SUBJECT,
        verdict=verdict,
        limit_value=f"{limits.TOP5_CAP_PCT}%",
        observed_value=f"{total_weight_pct}%",
        grandfathered=False,
        evidence={
            "members": [tr.position.ticker for tr in top],
            "member_weights": member_weights,
            "total_weight_pct": total_weight_pct,
            "cap_pct": float(limits.TOP5_CAP_PCT),
            "book_size": len(book.tickers),
        },
        ruleset_ver=RISK_RULESET_VER,
        source="COMPUTED",
        as_of=book.as_of,
    )
    return (row,)


def check_liquidity(book: BookSnapshot) -> tuple[RiskVerdictRow, ...]:
    """RISK-02. One row per HOLDING ticker, on every evaluated date.

    The fail-closed branch is written FIRST and returns before any arithmetic touches
    `adtv20_idr` -- `policy/IPS.md`: "The gate fails closed: when adtv20_idr is derived
    rather than reported -- or is null -- new entries are blocked." A PASS reached any other
    way when adtv20_idr is null, unknown-provenance, or non-positive would be the single most
    dangerous silent failure in the risk checker (threat T-05-33).

    `adtv20_idr`/`adtv20_source` are read from `TickerRisk` (sourced from the `indicators`
    table by the orchestrator) -- never from the frontmatter `position.adtv20_idr` field,
    which is permanently null in v1 with no write path (05-RESEARCH Pitfall 2).

    This check's multiple (`20 x adtv / 100`) is DELIBERATELY not the same reading as
    `T_VALUE_DRY`'s (`adtv < position_value x 20`): blueprint §7.2 governs the trigger,
    `policy/IPS.md` governs this limit, and IPS.md's own "## Portfolio Value" section records
    that both readings are intentional -- neither is a typo of the other.
    """
    rows: list[RiskVerdictRow] = []
    for ticker_risk in book.tickers:
        position = ticker_risk.position
        pv = position_value_idr(position.current_weight_pct, book.portfolio)

        fail_closed_reason: str | None = None
        if ticker_risk.adtv20_idr is None:
            fail_closed_reason = "adtv20_idr is null"
        elif ticker_risk.adtv20_source != ADTV20_SOURCE:
            fail_closed_reason = (
                f"adtv20_source is {ticker_risk.adtv20_source!r}, not the known provenance "
                f"{ADTV20_SOURCE!r}"
            )
        elif ticker_risk.adtv20_idr <= 0:
            fail_closed_reason = "adtv20_idr is not positive"

        if fail_closed_reason is not None:
            rows.append(
                RiskVerdictRow(
                    ts=book.day,
                    check_id="liquidity",
                    subject=position.ticker,
                    verdict="BLOCK",
                    limit_value=None,
                    observed_value=None,
                    grandfathered=False,
                    evidence={
                        "position_value_idr": pv,
                        "adtv20_idr": ticker_risk.adtv20_idr,
                        "adtv20_source": ticker_risk.adtv20_source,
                        "allowed_value_idr": None,
                        "multiple": float(limits.LIQUIDITY_MULTIPLE),
                        "divisor": float(limits.LIQUIDITY_DIVISOR),
                        "current_weight_pct": position.current_weight_pct,
                        "total_equity_idr": book.portfolio.total_equity_idr,
                        "fail_closed_reason": fail_closed_reason,
                    },
                    ruleset_ver=RISK_RULESET_VER,
                    source="COMPUTED",
                    as_of=book.as_of,
                )
            )
            continue

        assert ticker_risk.adtv20_idr is not None  # fail-closed branch above already returned
        allowed = (
            limits.LIQUIDITY_MULTIPLE * Decimal(ticker_risk.adtv20_idr) / limits.LIQUIDITY_DIVISOR
        )
        verdict: Verdict = "PASS" if Decimal(pv) <= allowed else "BLOCK"

        rows.append(
            RiskVerdictRow(
                ts=book.day,
                check_id="liquidity",
                subject=position.ticker,
                verdict=verdict,
                limit_value=f"Rp {int(allowed):,}",
                observed_value=f"Rp {pv:,}",
                grandfathered=False,
                evidence={
                    "position_value_idr": pv,
                    "adtv20_idr": ticker_risk.adtv20_idr,
                    "adtv20_source": ticker_risk.adtv20_source,
                    "allowed_value_idr": int(allowed),
                    "multiple": float(limits.LIQUIDITY_MULTIPLE),
                    "divisor": float(limits.LIQUIDITY_DIVISOR),
                    "current_weight_pct": position.current_weight_pct,
                    "total_equity_idr": book.portfolio.total_equity_idr,
                    "fail_closed_reason": None,
                },
                ruleset_ver=RISK_RULESET_VER,
                source="COMPUTED",
                as_of=book.as_of,
            )
        )
    return tuple(rows)


def check_ticker_flag(book: BookSnapshot) -> tuple[RiskVerdictRow, ...]:
    """RISK-03. One row per HOLDING ticker, on every evaluated date.

    `policy/IPS.md`: "Any special notation, suspension, unusual market activity, or
    full-call-auction flag blocks entry and forces review (RISK-03). No exceptions, no
    override at the IPS level." `grandfathered` is never True for this check -- IPS.md
    states plainly there is no exception mechanism for a ticker flag, unlike RISK-01's
    position/sector caps.
    """
    rows: list[RiskVerdictRow] = []
    for ticker_risk in book.tickers:
        position = ticker_risk.position
        flags = ticker_risk.flags

        if flags is None:
            # A missing ticker_flags row is not evidence of no flags -- fail closed.
            rows.append(
                RiskVerdictRow(
                    ts=book.day,
                    check_id="ticker_flag",
                    subject=position.ticker,
                    verdict="BLOCK",
                    limit_value=None,
                    observed_value=None,
                    grandfathered=False,
                    evidence={
                        "uma": None,
                        "suspended": None,
                        "special_notation": None,
                        "full_call_auction": None,
                        "listing_board": None,
                        "raised": [],
                        "fail_closed_reason": "no ticker_flags row for this date",
                    },
                    ruleset_ver=RISK_RULESET_VER,
                    source="COMPUTED",
                    as_of=book.as_of,
                )
            )
            continue

        raised: list[str] = []
        if flags.uma:
            raised.append("uma")
        if flags.suspended:
            raised.append("suspended")
        if flags.full_call_auction:
            raised.append("full_call_auction")
        if flags.special_notation:
            raised.append("special_notation")

        verdict: Verdict = "BLOCK" if raised else "PASS"

        rows.append(
            RiskVerdictRow(
                ts=book.day,
                check_id="ticker_flag",
                subject=position.ticker,
                verdict=verdict,
                limit_value="no flags",
                observed_value=", ".join(raised) if raised else "no flags",
                grandfathered=False,
                evidence={
                    "uma": flags.uma,
                    "suspended": flags.suspended,
                    "special_notation": list(flags.special_notation),
                    "full_call_auction": flags.full_call_auction,
                    "listing_board": flags.listing_board,
                    "raised": raised,
                    "fail_closed_reason": None,
                },
                ruleset_ver=RISK_RULESET_VER,
                source="COMPUTED",
                as_of=book.as_of,
            )
        )
    return tuple(rows)


CHECK_ORDER: tuple[CheckId, ...] = (
    "single_position",
    "sector",
    "top5_concentration",
    "liquidity",
    "ticker_flag",
    "correlated_cluster",
)

_CHECK_FUNCS: dict[CheckId, Callable[[BookSnapshot], tuple[RiskVerdictRow, ...]]] = {
    "single_position": check_single_position,
    "sector": check_sector,
    "top5_concentration": check_top5_concentration,
    "liquidity": check_liquidity,
    "ticker_flag": check_ticker_flag,
}


def check_correlated_cluster(book: BookSnapshot) -> tuple[RiskVerdictRow, ...]:
    """RISK-05. Exactly one row, subject=BOOK_SUBJECT. Requires `book.clusters is not None`
    (measured); run_checks only ever calls this when that holds, so an unmeasured
    (`None`) book never reaches this function -- run_checks skips the `correlated_cluster`
    slot entirely in that case rather than emitting a PASS that would assert an absence of
    correlation nobody measured (T-05-41).

    No cluster found (`book.clusters == ()`) -> PASS. One or more clusters -> WARN --
    blueprint 7.3's action for this row is Warn, never Block, the same asymmetry as
    top-5 concentration (check_top5_concentration). `grandfathered` is always False: there
    is no grandfather entry for a correlated-cluster breach in policy/grandfathered_breaches.yml.
    """
    assert book.clusters is not None  # run_checks' own precondition; see run_checks below
    clusters = book.clusters

    verdict: Verdict = "PASS" if not clusters else "WARN"

    row = RiskVerdictRow(
        ts=book.day,
        check_id="correlated_cluster",
        subject=BOOK_SUBJECT,
        verdict=verdict,
        limit_value=(
            f"< {limits.CORRELATION_THRESHOLD} over {limits.CORRELATION_WINDOW_DAYS}d, "
            f"< {limits.CORRELATION_MIN_CLUSTER} positions"
        ),
        observed_value=f"{len(clusters)} cluster(s)",
        grandfathered=False,
        evidence={
            "clusters": [list(cluster) for cluster in clusters],
            "threshold": float(limits.CORRELATION_THRESHOLD),
            "window_days": limits.CORRELATION_WINDOW_DAYS,
            "min_cluster_size": limits.CORRELATION_MIN_CLUSTER,
            "book_size": len(book.tickers),
        },
        ruleset_ver=RISK_RULESET_VER,
        source="COMPUTED",
        as_of=book.as_of,
    )
    return (row,)


def run_checks(book: BookSnapshot) -> tuple[RiskVerdictRow, ...]:
    """RISK-06. Every check, every evaluated date, one row per (check_id, subject) -- PASS
    included. `policy/IPS.md`'s limits are the only source of thresholds; the risk checker
    returns a verdict, not an opinion, and an absent row is NOT a pass.

    The correlated-cluster check is contributed by `engine/risk/correlation.py` (plan 05-08)
    and reaches this function through `book.clusters`. When `book.clusters is None` the check
    has not been run and NO `correlated_cluster` row is emitted -- a PASS would assert an
    absence of correlation that was never measured. Callers that must emit a complete verdict
    set pass `clusters=()` for "measured, no cluster found".
    """
    rows: list[RiskVerdictRow] = []
    for check_id in CHECK_ORDER:
        if check_id == "correlated_cluster":
            if book.clusters is not None:
                rows.extend(check_correlated_cluster(book))
            continue
        rows.extend(_CHECK_FUNCS[check_id](book))
    return tuple(rows)
