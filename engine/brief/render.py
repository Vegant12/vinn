"""engine/brief/render.py -- BRIEF-02..09. The daily brief's markdown renderer.

PURE. No database handle, no filesystem, no git, no LLM. Takes a BriefInputs, returns a string.
The orchestrator (scripts/daily_engine.py, plan 06-08) does every side effect.

No templating library, deliberately: this codebase has none, and every other generated artifact
here (position files via ruamel, ledger rows via model_dump_json) is built from typed models by
direct serialization. A handful of fixed sections over typed rows does not justify introducing
Jinja2 as the first templating dependency in the project.

D-05: an entry renders the trigger id plus the evidence values that fired it, straight out of
TriggerRow.evidence. It NEVER synthesizes interpretive text. Blueprint Appendix A.2's example
narrative assessment prose was written for a pipeline with an LLM tier; this phase has none, and
inventing that prose deterministically would be fabricating an assessment.

BRIEF-02: the quiet-day form is the PRIMARY format and must be complete and self-contained --
every standing section renders even when empty, so "the corporate-action calendar is empty today"
is visibly distinguishable from "the corporate-action section was omitted".
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from engine.brief.contracts import BriefInputs
from engine.brief.gaps import GapItem
from engine.schema.risk_verdict import BOOK_SUBJECT, RiskVerdictRow
from engine.schema.trigger import TriggerRow

MODEL_VERSION = "deterministic"  # GOV-05 header line: "model_version: deterministic"
PIPELINE = "daily-brief"
NO_CHANGE_HEADLINE = "## NO CHANGE"
ACTION_HEADLINE = "## ACTION REQUIRED — {n} decision(s)"
EMPTY_SECTION = "_None._"

# Evidence keys a whole-book (BOOK_SUBJECT) breach may carry its member tickers under.
# 'clusters' is what engine/risk/checks.py::check_correlated_cluster actually writes, and it
# nests one level deeper than the others (a list OF clusters, each a list of tickers) --
# _contributing_line flattens that. WA-02 (06-REVIEW.md) was this key simply being absent.
_CONTRIBUTOR_KEYS: tuple[str, ...] = ("contributors", "tickers", "members", "clusters")


def _na(value: object | None) -> str:
    return "n/a" if value is None else str(value)


def _idr(amount: int | Decimal | None) -> str:
    if amount is None:
        return "n/a"
    return f"Rp {amount:,.0f}"


def _pct(rate: Decimal | float | None) -> str:
    if rate is None:
        return "n/a"
    return f"{float(rate):+.2f}%"


def _evidence(payload: Mapping[str, object]) -> str:
    return ", ".join(f"{k}={payload[k]}" for k in sorted(payload))


def _header(inputs: BriefInputs) -> list[str]:
    return [
        "---",
        f"model_version: {MODEL_VERSION}",
        f"generated_at: {inputs.generated_at.isoformat(timespec='seconds')}",
        f"pipeline: {PIPELINE}",
        "---",
    ]


def _headline(inputs: BriefInputs) -> str:
    if inputs.is_quiet:
        return NO_CHANGE_HEADLINE
    n = len(inputs.decisions_needed) + len(inputs.breaches)
    return ACTION_HEADLINE.format(n=n)


def _section_market(inputs: BriefInputs) -> list[str]:
    m = inputs.market
    lines = ["## Market", "", "| Metric | Value |", "|---|---|"]

    ihsg_value = _na(m.ihsg_close)
    change = m.ihsg_change_pct
    if m.ihsg_close is not None and change is not None:
        ihsg_value = f"{m.ihsg_close} ({_pct(change)})"
    lines.append(f"| IHSG close | {ihsg_value} |")

    usdidr_value = _na(m.usdidr)
    if m.usdidr is not None and m.usdidr_as_of is not None:
        usdidr_value = f"{m.usdidr} (as of {m.usdidr_as_of.isoformat()})"
    lines.append(f"| USD/IDR | {usdidr_value} |")

    foreign_label = f"{m.foreign_net_label} ({m.tracked_ticker_count} tickers)"
    lines.append(f"| {foreign_label} | {_idr(m.foreign_net_idr)} |")

    lines.append("")
    return lines


def _decisions_needed_block(inputs: BriefInputs, row: TriggerRow) -> list[str]:
    lines = [f"### {row.ticker} — {row.trigger_id} ({row.trigger_class})"]
    lines.append(f"- Evidence: {_evidence(row.evidence)}")
    if row.always_escalates:
        lines.append("- Always escalates: yes")
    if inputs.gaps.rating_change_refused(row.ticker):
        lines.append(
            "- See `## Data gaps` — a RATING CHANGE REFUSED block is recorded for this ticker."
        )
    lines.append("")
    return lines


def _section_decisions_needed(inputs: BriefInputs) -> list[str]:
    lines = ["## Decisions needed", ""]
    rows = inputs.decisions_needed
    if not rows:
        lines.append(EMPTY_SECTION)
        lines.append("")
        return lines
    for row in rows:
        lines.extend(_decisions_needed_block(inputs, row))
    return lines


def _escape_cell(text: str) -> str:
    """Collapse whitespace and escape '|', matching _render_event_row's write-time
    neutralisation (T-09-50) so a note round-trips symmetrically."""
    return " ".join(text.split()).replace("|", r"\|")


# PLANNER DECISION: an open pending decision renders on EVERY brief including quiet ones
# (D-08), but it does NOT flip is_quiet and does NOT count toward the `decisions` figure
# scripts/daily_engine.py passes to the notifier. Rationale: on the day it is raised the run
# is already non-quiet (R3 only runs when triggers fired), so the operator is alerted once.
# Re-alarming every subsequent day would send an action-day push daily until resolution, and
# Phase 7's notes name alert volume as a design constraint, not an ops detail -- "alert fatigue
# destroys the read rate the whole system depends on". The item stays visible in the committed
# brief, which is where D-08 requires it, without becoming a daily notification. Do not "fix"
# this by adding it to decisions_needed.
def _section_pending_decisions(inputs: BriefInputs) -> list[str]:
    items = inputs.pending_decisions
    if not items:
        return []
    lines = [
        "## Open pending decisions",
        "",
        "R3 parked these thesis-status changes for human resolution. Each stays here until a "
        "`commit_decision` call on that ticker records the new rating and conviction (D-07).",
        "",
        "| Ticker | Raised | Note | Report |",
        "|---|---|---|---|",
    ]
    for item in items:
        report = item.report_path if item.report_path else "—"
        lines.append(
            f"| {item.ticker} | {item.raised_on.isoformat()} | {_escape_cell(item.note)} | "
            f"{report} |"
        )
    lines.append("")
    return lines


def _section_no_action(inputs: BriefInputs) -> list[str]:
    lines = ["## Triggered — no action", ""]
    rows = inputs.no_action
    if not rows:
        lines.append(EMPTY_SECTION)
        lines.append("")
        return lines
    for row in rows:
        lines.append(f"- {row.ticker} {row.trigger_id}: {_evidence(row.evidence)} (muted)")
    lines.append("")
    return lines


def _flatten_tickers(value: object) -> list[str]:
    """One level of nesting, flattened. `clusters` is a list of lists; `contributors`,
    `tickers` and `members` are flat. Sorted and de-duplicated so an overlapping-cluster
    payload never names the same position twice."""
    if not isinstance(value, (list, tuple, set)):
        return []
    out: set[str] = set()
    for item in value:
        if isinstance(item, (list, tuple, set)):
            out.update(str(t) for t in item)
        else:
            out.add(str(item))
    return sorted(out)


def _contributing_line(row: RiskVerdictRow) -> str:
    for key in _CONTRIBUTOR_KEYS:
        tickers = _flatten_tickers(row.evidence.get(key))
        if tickers:
            return f"  - Contributing: {', '.join(tickers)}"
    return "  - Contributing: not recorded in evidence"


def _section_risk(inputs: BriefInputs) -> list[str]:
    lines = ["## Risk", ""]
    rows = inputs.risk
    if not rows:
        lines.append(EMPTY_SECTION)
        lines.append("")
        return lines

    order = {"BLOCK": 0, "WARN": 1, "PASS": 2}
    sorted_rows = sorted(rows, key=lambda r: (order[r.verdict], r.check_id, r.subject))

    lines.append("| Check | Subject | Verdict | Observed | Limit |")
    lines.append("|---|---|---|---|---|")
    n_pass = 0
    for row in sorted_rows:
        if row.verdict == "PASS":
            n_pass += 1
        verdict_cell: str = row.verdict
        if row.grandfathered:
            verdict_cell = f"{verdict_cell} (grandfathered)"
        observed = _na(row.observed_value)
        limit = _na(row.limit_value)
        lines.append(f"| {row.check_id} | {row.subject} | {verdict_cell} | {observed} | {limit} |")
        if row.subject == BOOK_SUBJECT and row.verdict in ("WARN", "BLOCK"):
            lines.append(_contributing_line(row))
    lines.append("")
    lines.append(f"PASS: {n_pass} of {len(rows)} checks.")
    lines.append("")
    return lines


def _section_corporate_actions(inputs: BriefInputs) -> list[str]:
    heading = "## Corporate actions"
    if inputs.lookahead_label:
        heading = f"## Corporate actions ({inputs.lookahead_label})"
    lines = [heading, ""]
    entries = inputs.corporate_actions
    if not entries:
        lines.append(EMPTY_SECTION)
        lines.append("")
        return lines

    def _sort_key(ca: object) -> tuple[int, str]:
        d = ca.ex_date or ca.cum_date  # type: ignore[attr-defined]
        # None-dates sort after dated entries.
        return (0, d.isoformat()) if d is not None else (1, ca.ticker)  # type: ignore[attr-defined]

    sorted_entries = sorted(entries, key=_sort_key)
    lines.append("| Ticker | Action | Cum | Ex | Detail |")
    lines.append("|---|---|---|---|---|")
    for ca in sorted_entries:
        cum = ca.cum_date.isoformat() if ca.cum_date else "n/a"
        ex = ca.ex_date.isoformat() if ca.ex_date else "n/a"
        lines.append(f"| {ca.ticker} | {ca.action_type} | {cum} | {ex} | {ca.detail} |")
    lines.append("")
    return lines


def _hit_cell(view: object) -> str:
    hit = view.hit  # type: ignore[attr-defined]
    rating = view.rating  # type: ignore[attr-defined]
    if hit is None:
        return f"n/a ({rating})"
    return "yes" if hit else "no"


def _section_matured_predictions(inputs: BriefInputs) -> list[str]:
    lines = ["## Predictions matured", ""]
    views = inputs.matured
    graded_views = [v for v in views if v.graded]
    ungraded_views = [v for v in views if not v.graded]

    if not views:
        lines.append(EMPTY_SECTION)
        lines.append("")
        return lines

    if graded_views:
        lines.append(
            "| Ticker | Made | Matured | Rating | Conv | Raw | Bench | Alpha | Hit |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for v in graded_views:
            raw = _pct(v.raw_return * 100 if v.raw_return is not None else None)
            bench = _pct(v.bench_return * 100 if v.bench_return is not None else None)
            alpha = _pct(v.alpha * 100 if v.alpha is not None else None)
            lines.append(
                f"| {v.ticker} | {v.made_at.isoformat()} | {v.matures_at.isoformat()} | "
                f"{v.rating} | {v.conviction} | {raw} | {bench} | {alpha} | {_hit_cell(v)} |"
            )
        lines.append("")

    for v in ungraded_views:
        lines.append(
            f"- {v.ticker} matured {v.matures_at.isoformat()} but was NOT graded: {v.skip_reason}"
        )
    if ungraded_views:
        lines.append("")

    return lines


def _degraded_line(item: GapItem) -> str:
    return f"- ⚠ {item.ticker} {item.field} — {item.reason}"


def _refusal_block(item: GapItem) -> list[str]:
    return [
        f"- **{item.ticker}**: {item.trigger_id} fired, but `{item.field}` is unevaluable or "
        "stale for this date — rating change refused (BRIEF-09).",
        f"  - {item.reason}",
    ]


def _section_data_gaps(inputs: BriefInputs) -> list[str]:
    lines = ["## Data gaps", ""]
    visible = inputs.gaps.visible
    if not visible:
        lines.append(EMPTY_SECTION)
        lines.append("")
        return lines

    degraded = inputs.gaps.degraded
    blocking = inputs.gaps.blocking

    if degraded:
        lines.append("### Degraded")
        lines.append("")
        for item in degraded:
            lines.append(_degraded_line(item))
        lines.append("")

    if blocking:
        lines.append("### RATING CHANGE REFUSED")
        lines.append("")
        for item in blocking:
            lines.extend(_refusal_block(item))
        lines.append("")

    return lines


def _sections_tail(inputs: BriefInputs) -> list[str]:
    lines: list[str] = []
    lines.extend(_section_corporate_actions(inputs))
    lines.extend(_section_matured_predictions(inputs))
    lines.extend(_section_data_gaps(inputs))
    return lines


def render_brief(inputs: BriefInputs) -> str:
    lines: list[str] = []
    lines.extend(_header(inputs))
    lines.append(f"# Daily Brief — {inputs.day.isoformat()}")
    lines.append("")
    lines.append(_headline(inputs))
    lines.append("")

    if inputs.uncalibrated_threshold > 0 and inputs.graded_total < inputs.uncalibrated_threshold:
        lines.append(
            f"> **UNCALIBRATED** — {inputs.graded_total} of "
            f"{inputs.uncalibrated_threshold} graded predictions."
        )
        lines.append("")

    lines.extend(_section_market(inputs))
    lines.extend(_section_decisions_needed(inputs))
    lines.extend(_section_pending_decisions(inputs))
    lines.extend(_section_no_action(inputs))
    lines.extend(_section_risk(inputs))
    lines.extend(_sections_tail(inputs))

    while lines and lines[-1] == "":
        lines.pop()

    return "\n".join(lines) + "\n"
