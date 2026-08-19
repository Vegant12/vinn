"""engine/triggers/replay.py -- TRIG-06. The replay harness: `replay_range` walks a range of
trading dates calling the REAL `engine.triggers.engine.write_date` (or `evaluate_date` when
`write=False`) once per date, and `ReplayReport`/`format_report` turn the results into the
quiet-day rate ROADMAP criterion 2 gates on.

This module lives in `engine/`, not in `engine/tests/`, because plan 05-10's hand-tuning loop
and any future recalibration both need it as a reusable instrument (D-05), not a one-off script.

WHAT THIS MEASURES: the fraction of evaluated trading dates on which no UNMUTED trigger fired,
for the HOLDING book, under one specific `TRIGGER_RULESET_VER`.

THIS IS A SYNTHETIC BACKTEST (D-03), not a historical simulation. Today's live position levels
(`buy_zone`/`stop`/`targets`/`conviction`/`last_reviewed`) are projected BACKWARD as a constant
across the whole replay window, because BBCA/BBRI/CBDK were only formally covered a matter of
weeks before this phase was built (`first_covered` in the real position files) -- a
`first_covered`-forward window would be far too short to say anything meaningful about an 80%
rate. No output of this module, or of anything that consumes `ReplayReport`, may phrase the
result as a claim about what the system's past behavior actually was on those calendar days --
it never ran on them; it is running TODAY's rules against THOSE days' market data, with
TODAY's position levels held fixed.

Two named consequences of the backward projection, so a reader of a low or high quiet-day rate
is not surprised by them:
  - `T_STALE` sees a NEGATIVE `days_since_review` on every historical evaluation date (today's
    `last_reviewed` is always later than any date in the window), and is therefore QUIET
    throughout the replay -- never FIRED, never a source of noise here.
  - The Level-class rules (`T_ZONE_IN`, `T_STOP`, `T_TARGET`) are NOT_APPLICABLE throughout,
    because all three real positions carry `buy_zone: null`, `stop: null`, `targets: []` --
    they have never had a subject to test, in the replay or in production.

Scope boundary matching `scripts/capture_replay_fixtures.py`: `ohlcv.adj_factor` is read as
stored by the fixtures this harness replays against; this module does not re-run
`engine.compute.adjust.write_adj_factors`. IND-05's own gate (`engine/tests/test_ca_replay.py`)
owns adjustment correctness; TRIG-06 owns trigger threshold/rate correctness.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

import psycopg

from engine.etl import calendar
from engine.risk.portfolio import PortfolioValue
from engine.schema.mute import Mute
from engine.schema.position import PositionHolding
from engine.schema.trigger import ALWAYS_ESCALATING, TRIGGER_IDS
from engine.triggers.engine import TriggerRunOutcome, evaluate_date, write_date
from engine.triggers.floors import Floors, floors_series
from engine.triggers.positions import load_holdings
from engine.triggers.version import TRIGGER_RULESET_VER

QUIET_RATE_QUANT = Decimal("0.0001")
BUSIEST_DATES_TOP_N = 10


@dataclass(frozen=True)
class ReplayReport:
    ruleset_ver: str
    start: dt.date
    end: dt.date
    dates_evaluated: int  # the denominator (D-07): trading_runs row count for the window
    quiet_dates: int  # trigger_count == 0
    quiet_rate: Decimal  # quiet_dates / dates_evaluated, quantized to 4dp
    fired_by_rule: Mapping[str, int]  # UNMUTED fired count, per trigger_id
    muted_by_rule: Mapping[str, int]  # fired-but-suppressed count, per trigger_id
    unevaluable_by_rule: Mapping[str, int]
    not_applicable_by_rule: Mapping[str, int]
    fired_by_ticker: Mapping[str, int]  # UNMUTED fired count, per ticker
    always_escalating_fires: Mapping[str, int]  # TRIG-03 breakdown, subset of fired_by_rule
    busiest_dates: tuple[tuple[dt.date, int], ...]  # top BUSIEST_DATES_TOP_N by trigger_count


def _precompute_floors(
    conn: psycopg.Connection[Any],
    *,
    tickers: Sequence[str],
    start: dt.date,
    end: dt.date,
) -> dict[str, dict[dt.date, Floors]]:
    """Precomputes floors ONCE per ticker via `floors_series`, rather than once per (ticker,
    date) pair inside the per-date loop -- the replay evaluates ~250 dates per ticker and a
    per-date reload would dominate its runtime. `floors_series`'s own expanding-window
    construction (no lookahead) is unchanged; this is purely a call-site optimization."""
    return {
        ticker: floors_series(conn, ticker=ticker, start=start, end=end) for ticker in tickers
    }


def replay_range(
    conn: psycopg.Connection[Any],
    *,
    start: dt.date,
    end: dt.date,
    holdings: Sequence[PositionHolding] | None = None,
    mutes: tuple[Mute, ...] | None = None,
    portfolio: PortfolioValue | None = None,
    write: bool = True,
) -> ReplayReport:
    """Evaluate every trading day in [start, end] by calling the REAL
    `engine.triggers.engine.write_date` (or `evaluate_date` when `write=False`) once per date --
    never a reimplementation of rule logic, which would only test itself.

    Precomputes floors ONCE per ticker via `floors_series(conn, ticker=..., start=start,
    end=end)` and passes them through as `floors_by_ticker`, so the ~250 evaluations per ticker
    do not each reload the ticker's whole history. `floors_series`'s expanding-window
    construction guarantees no lookahead -- a date's floor never depends on a bar from after
    that date.

    `holdings`/`mutes`/`portfolio` default exactly as `evaluate_date`/`write_date` do (None is
    passed straight through, letting those functions resolve `load_holdings()` /
    `load_mutes()` / `load_portfolio_value()` themselves) -- EXCEPT that the ticker list used to
    precompute floors is always resolved locally first (via `holdings` if given, else
    `load_holdings()`), since floors must be computed before the per-date loop begins.

    Raises `ValueError` when `dates_evaluated == 0` (an empty date range) rather than dividing
    by zero or returning a rate of 1.0 -- an empty replay is not a perfect one. Does NOT catch
    per-date exceptions: `write_date`/`evaluate_date` already isolate per-ticker failures into
    UNEVALUABLE results internally, so an exception reaching this level is a real bug and must
    propagate rather than being silently absorbed into the report.
    """
    resolved_holdings = list(holdings) if holdings is not None else list(load_holdings())
    tickers = [position.ticker for position in resolved_holdings]

    trading_days = calendar.trading_days_between(conn, start, end)
    if not trading_days:
        raise ValueError(
            f"no trading days in [{start.isoformat()}, {end.isoformat()}] -- an empty replay "
            "range has no meaningful quiet-day rate"
        )

    floors_by_ticker = _precompute_floors(conn, tickers=tickers, start=start, end=end)

    fired_by_rule: Counter[str] = Counter()
    muted_by_rule: Counter[str] = Counter()
    unevaluable_by_rule: Counter[str] = Counter()
    not_applicable_by_rule: Counter[str] = Counter()
    fired_by_ticker: Counter[str] = Counter()
    always_escalating_fires: Counter[str] = Counter()
    quiet_dates = 0
    per_date_trigger_count: list[tuple[dt.date, int]] = []

    for day in trading_days:
        outcome: TriggerRunOutcome = (
            write_date(
                conn,
                day=day,
                holdings=resolved_holdings,
                mutes=mutes,
                portfolio=portfolio,
                floors_by_ticker=floors_by_ticker,
            )
            if write
            else evaluate_date(
                conn,
                day=day,
                holdings=resolved_holdings,
                mutes=mutes,
                portfolio=portfolio,
                floors_by_ticker=floors_by_ticker,
            )
        )

        if outcome.run.trigger_count == 0:
            quiet_dates += 1
        per_date_trigger_count.append((day, outcome.run.trigger_count))

        # RuleResult status tallies (UNEVALUABLE/NOT_APPLICABLE), from every evaluated ticker's
        # full 17-rule result set -- independent of muting, which does not apply to these two
        # statuses at all (only FIRED results are ever candidates for a mute).
        for ticker_results in outcome.results.values():
            for result in ticker_results:
                if result.status == "UNEVALUABLE":
                    unevaluable_by_rule[result.trigger_id] += 1
                elif result.status == "NOT_APPLICABLE":
                    not_applicable_by_rule[result.trigger_id] += 1

        # FIRED/muted tallies come from outcome.fired -- the persisted TriggerRow set, which is
        # the only place `muted` is recorded (RuleResult itself carries no mute information;
        # mutes are applied AFTER evaluation in evaluate_date).
        for row in outcome.fired:
            if row.muted:
                muted_by_rule[row.trigger_id] += 1
                continue
            fired_by_rule[row.trigger_id] += 1
            fired_by_ticker[row.ticker] += 1
            if row.trigger_id in ALWAYS_ESCALATING:
                always_escalating_fires[row.trigger_id] += 1

    dates_evaluated = len(trading_days)
    if dates_evaluated == 0:
        raise ValueError("dates_evaluated == 0 -- an empty replay has no meaningful rate")

    quiet_rate = (Decimal(quiet_dates) / Decimal(dates_evaluated)).quantize(
        QUIET_RATE_QUANT, rounding=ROUND_HALF_EVEN
    )

    busiest = tuple(
        sorted(per_date_trigger_count, key=lambda pair: (-pair[1], pair[0]))[:BUSIEST_DATES_TOP_N]
    )

    return ReplayReport(
        ruleset_ver=TRIGGER_RULESET_VER,
        start=start,
        end=end,
        dates_evaluated=dates_evaluated,
        quiet_dates=quiet_dates,
        quiet_rate=quiet_rate,
        fired_by_rule=dict(fired_by_rule),
        muted_by_rule=dict(muted_by_rule),
        unevaluable_by_rule=dict(unevaluable_by_rule),
        not_applicable_by_rule=dict(not_applicable_by_rule),
        fired_by_ticker=dict(fired_by_ticker),
        always_escalating_fires=dict(always_escalating_fires),
        busiest_dates=busiest,
    )


def format_report(report: ReplayReport) -> str:
    """A plain-text report for a CI failure message and for the calibration record.

    Its FIRST line is the synthetic-backtest label (T-05-45 / Pitfall 7). The rate line reads
    `quiet-day rate: X.XX% (N quiet / M evaluated dates)` so both terms of the fraction are
    visible without cross-referencing anything else. The per-rule breakdown lists
    fired/muted/unevaluable/not_applicable for every one of the 17 trigger ids (zero-filled when
    a rule contributed nothing), so a reader can see WHICH rule is producing the noise -- or WHY
    a rule contributes nothing -- without re-running anything.
    """
    lines: list[str] = []
    lines.append(
        "SYNTHETIC BACKTEST -- today's position levels (buy_zone/stop/targets/conviction/"
        "last_reviewed) held constant across the whole window. This is NOT a record of the "
        "system's actual past behavior on these calendar days."
    )
    lines.append("")
    lines.append(f"ruleset_ver: {report.ruleset_ver}")
    lines.append(f"window: {report.start.isoformat()} .. {report.end.isoformat()}")
    pct = report.quiet_rate * 100
    lines.append(
        f"quiet-day rate: {pct:.2f}% ({report.quiet_dates} quiet / "
        f"{report.dates_evaluated} evaluated dates)"
    )
    lines.append("")
    lines.append("Per-rule breakdown (fired / muted / unevaluable / not_applicable):")
    for trigger_id in TRIGGER_IDS:
        fired_n = report.fired_by_rule.get(trigger_id, 0)
        muted_n = report.muted_by_rule.get(trigger_id, 0)
        unevaluable_n = report.unevaluable_by_rule.get(trigger_id, 0)
        not_applicable_n = report.not_applicable_by_rule.get(trigger_id, 0)
        escalating = " (ALWAYS ESCALATES)" if trigger_id in ALWAYS_ESCALATING else ""
        lines.append(
            f"  {trigger_id}: {fired_n} / {muted_n} / {unevaluable_n} / "
            f"{not_applicable_n}{escalating}"
        )
    lines.append("")
    lines.append("Fired by ticker (unmuted):")
    for ticker in sorted(report.fired_by_ticker):
        lines.append(f"  {ticker}: {report.fired_by_ticker[ticker]}")
    if not report.fired_by_ticker:
        lines.append("  (none)")
    lines.append("")
    lines.append("Always-escalating fires (TRIG-03):")
    for escalating_id in sorted(ALWAYS_ESCALATING):
        lines.append(f"  {escalating_id}: {report.always_escalating_fires.get(escalating_id, 0)}")
    lines.append("")
    lines.append(f"Busiest dates (top {BUSIEST_DATES_TOP_N} by trigger_count):")
    for day, count in report.busiest_dates:
        lines.append(f"  {day.isoformat()}: {count}")
    if not report.busiest_dates:
        lines.append("  (none)")

    return "\n".join(lines)
