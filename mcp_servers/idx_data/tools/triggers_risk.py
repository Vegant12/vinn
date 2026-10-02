"""mcp_servers/idx_data/tools/triggers_risk.py -- D-10. get_triggers / get_risk_report.

Both default to the latest run/date, with an optional date to pull a specific historical
run -- "what's the state right now" and "why did this fire on the 12th" without a second
tool. Blueprint §6.1 names this tool `get_daily_triggers(date)`; renamed to `get_triggers`
because D-10 adds an optional ticker filter and makes the date optional.
"""
from __future__ import annotations

import datetime as dt

from fastmcp import Context, FastMCP
from pydantic import BaseModel, ConfigDict

from engine.schema.risk_verdict import CHECK_IDS
from mcp_servers.envelope import SRC_RISK, SRC_TRIGGERS, Envelope, Ticker
from mcp_servers.idx_data.db import fetch_all, fetch_one


class TriggerRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    trigger_id: str
    trigger_class: str
    always_escalates: bool
    muted: bool
    evidence: dict[str, object]  # rendered verbatim -- do not summarise or reshape


class TriggerRunView(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ts: dt.date
    tickers_evaluated: int
    trigger_count: int
    muted_count: int
    unevaluable_count: int
    ruleset_ver: str
    quiet: bool  # trigger_count == 0 for the run
    triggers: list[TriggerRow]
    ticker_filter: str | None


class RiskVerdictRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check_id: str
    subject: str
    verdict: str
    limit_value: str | None
    observed_value: str | None
    grandfathered: bool
    evidence: dict[str, object]


class RiskReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ts: dt.date
    ruleset_ver: str
    verdicts: list[RiskVerdictRow]  # includes PASS rows -- RISK-06 returns a verdict, not opinion
    blocks: int
    warns: int
    passes: int


def register(mcp: FastMCP) -> None:
    @mcp.tool
    def get_triggers(
        ctx: Context, ticker: Ticker | None = None, date: dt.date | None = None
    ) -> Envelope[TriggerRunView]:
        """The most recent `trigger_runs` row and all its `triggers` rows, or the row for
        `date` when given; `ticker` filters the trigger list but the run-level counts stay
        whole-run (D-10).

        A date with a `trigger_runs` row but zero `triggers` rows returns `data` with an
        empty `triggers` list and `quiet=True` -- NOT the gap envelope, because "ran and
        found nothing" must stay distinguishable from "never ran". `trigger_runs` exists
        precisely so those two are distinguishable (infra/schema.sql D-07 comment).
        A date with no `trigger_runs` row at all returns the gap envelope.
        """
        run_row = fetch_one(
            ctx,
            "SELECT ts, tickers_evaluated, trigger_count, muted_count, "
            "unevaluable_count, ruleset_ver, as_of FROM trigger_runs "
            "WHERE (%(date)s::date IS NULL OR ts = %(date)s) ORDER BY ts DESC LIMIT 1",
            {"date": date},
        )
        if run_row is None:
            return Envelope(as_of=None, source=SRC_TRIGGERS, data=None)

        (
            ts,
            tickers_evaluated,
            trigger_count,
            muted_count,
            unevaluable_count,
            ruleset_ver,
            as_of,
        ) = run_row

        trigger_rows = fetch_all(
            ctx,
            "SELECT ticker, trigger_id, trigger_class, always_escalates, muted, evidence "
            "FROM triggers WHERE ts = %(ts)s AND (%(ticker)s::text IS NULL OR ticker = "
            "%(ticker)s) ORDER BY ticker, trigger_id",
            {"ts": ts, "ticker": ticker},
        )
        triggers = [
            TriggerRow(
                ticker=t_ticker,
                trigger_id=trigger_id,
                trigger_class=trigger_class,
                always_escalates=bool(always_escalates),
                muted=bool(muted),
                evidence=dict(evidence or {}),
            )
            for t_ticker, trigger_id, trigger_class, always_escalates, muted, evidence in (
                trigger_rows
            )
        ]

        return Envelope(
            as_of=as_of,
            source=SRC_TRIGGERS,
            data=TriggerRunView(
                ts=ts,
                tickers_evaluated=tickers_evaluated,
                trigger_count=trigger_count,
                muted_count=muted_count,
                unevaluable_count=unevaluable_count,
                ruleset_ver=ruleset_ver,
                quiet=(trigger_count == 0),
                triggers=triggers,
                ticker_filter=ticker,
            ),
        )

    @mcp.tool
    def get_risk_report(ctx: Context, date: dt.date | None = None) -> Envelope[RiskReport]:
        """Risk verdicts for the latest date, or for `date` when given -- includes PASS
        rows (RISK-06: a verdict is a written fact, not an opinion)."""
        ts_row = fetch_one(
            ctx,
            "SELECT max(ts) FROM risk_verdicts WHERE (%(date)s::date IS NULL OR ts = %(date)s) "
            "AND check_id = ANY(%(live)s::text[])",
            {"date": date, "live": list(CHECK_IDS)},
        )
        ts = ts_row[0] if ts_row is not None else None
        if ts is None:
            return Envelope(as_of=None, source=SRC_RISK, data=None)

        rows = fetch_all(
            ctx,
            "SELECT check_id, subject, verdict, limit_value, observed_value, "
            "grandfathered, evidence, ruleset_ver, as_of FROM risk_verdicts "
            "WHERE ts = %(ts)s AND check_id = ANY(%(live)s::text[]) "
            "ORDER BY check_id, subject",
            {"ts": ts, "live": list(CHECK_IDS)},
        )
        if not rows:
            return Envelope(as_of=None, source=SRC_RISK, data=None)

        verdicts = [
            RiskVerdictRow(
                check_id=check_id,
                subject=subject,
                verdict=verdict,
                limit_value=limit_value,
                observed_value=observed_value,
                grandfathered=bool(grandfathered),
                evidence=dict(evidence or {}),
            )
            for (
                check_id,
                subject,
                verdict,
                limit_value,
                observed_value,
                grandfathered,
                evidence,
                _ruleset_ver,
                _as_of,
            ) in rows
        ]
        ruleset_ver = rows[0][7]
        max_as_of = max(row[-1] for row in rows)
        blocks = sum(1 for v in verdicts if v.verdict == "BLOCK")
        warns = sum(1 for v in verdicts if v.verdict == "WARN")
        passes = sum(1 for v in verdicts if v.verdict == "PASS")

        return Envelope(
            as_of=max_as_of,
            source=SRC_RISK,
            data=RiskReport(
                ts=ts,
                ruleset_ver=ruleset_ver,
                verdicts=verdicts,
                blocks=blocks,
                warns=warns,
                passes=passes,
            ),
        )
