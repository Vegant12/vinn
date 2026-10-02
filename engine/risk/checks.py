"""engine/risk/checks.py -- RISK-02, RISK-03, RISK-05, RISK-06. Three deterministic, pure
per-date checks over the current book (liquidity, ticker flags, correlated clusters) plus
`run_checks`, the RISK-06 assembler. The single-position, sector and top-5 concentration
checks (RISK-01, RISK-04 grandfathering) were retired 2026-10-02 in Phase 17; see
docs/archive/phase-17-retired-caps/.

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
from engine.risk.book import BookSnapshot
from engine.risk.portfolio import position_value_idr
from engine.risk.version import RISK_RULESET_VER
from engine.schema.indicator import ADTV20_SOURCE
from engine.schema.risk_verdict import BOOK_SUBJECT, CheckId, RiskVerdictRow, Verdict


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
    states plainly there is no exception mechanism for a ticker flag.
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


CHECK_ORDER: tuple[CheckId, ...] = ("liquidity", "ticker_flag", "correlated_cluster")

_CHECK_FUNCS: dict[CheckId, Callable[[BookSnapshot], tuple[RiskVerdictRow, ...]]] = {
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
    blueprint 7.3's action for this row is Warn, never Block. `grandfathered` is always
    False (the column is retained for history only).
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
