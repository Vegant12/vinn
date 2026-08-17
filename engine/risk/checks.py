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

from decimal import Decimal

from engine.risk import limits
from engine.risk.book import BookSnapshot, TickerRisk
from engine.risk.grandfather import grandfather_for
from engine.risk.version import RISK_RULESET_VER
from engine.schema.risk_verdict import RiskVerdictRow, Verdict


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
