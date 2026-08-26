"""engine/analysis/budget.py -- PIPE-15's token-budget gate (D-09/D-10).

This module fails closed exactly like `engine/risk/portfolio.py`: it never defaults, never
returns 0, and never falls back to a hard-coded ceiling figure. An invented ceiling would
silently disable the gate, and CLAUDE.md's own precedent (`fair_value: null` rather than a
guessed valuation) forbids inventing one.

It performs the pre-run check BEFORE any subprocess is spawned. 09-RESEARCH.md Pitfall 4: a gate
that costs tokens to evaluate is not a gate -- `assert_budget_available` is pure arithmetic over
already-read `RunLogRow`s, and the caller is responsible for calling it before dispatching a
single analyst.

No subprocess, no LLM, no database in this module. The only I/O this package performs anywhere
is reading `policy/IPS.md` (here) and `ledger/run_log.jsonl` (at the call site, via
`engine.ledger.run_log_store.read_run_log`) -- this module takes already-read rows.
"""
from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from engine.schema.run_log import RunLogRow

DEFAULT_PATH = Path("policy/IPS.md")

_SECTION_RE = re.compile(r"^## LLM Run Ceilings\s*$", re.MULTILINE)
_NEXT_HEADING_RE = re.compile(r"^## ", re.MULTILINE)
_AS_OF_RE = re.compile(r"^\*\*As of:\*\* (\d{4}-\d{2}-\d{2})$", re.MULTILINE)
_MONTHLY_RE = re.compile(r"^\*\*Monthly token ceiling:\*\* ([\d,]+) tokens$", re.MULTILINE)
_PER_RUN_RE = re.compile(r"^\*\*Per-run token ceiling:\*\* ([\d,]+) tokens$", re.MULTILINE)
_PER_AGENT_RE = re.compile(r"^\*\*Per-agent token ceiling:\*\* ([\d,]+) tokens$", re.MULTILINE)
_PER_AGENT_USD_RE = re.compile(
    r"^\*\*Per-agent USD circuit-breaker:\*\* \$([\d.]+)$", re.MULTILINE
)


class LlmCeilingError(LookupError):
    """policy/IPS.md has no parseable `## LLM Run Ceilings` section. Raised rather than
    defaulting: an invented ceiling silently disables PIPE-15's abort, and CLAUDE.md's own
    precedent (`fair_value: null` rather than a guessed valuation) forbids inventing one."""


class BudgetExceeded(RuntimeError):
    """The trailing-month or per-run token ceiling would be breached. Abort before spend --
    PIPE-15 says abort, not warn."""


@dataclass(frozen=True)
class BudgetCeilings:
    monthly_tokens: int
    per_run_tokens: int
    per_agent_tokens: int
    per_agent_usd: float
    as_of: dt.date


def _section_slice(text: str, path: Path) -> str:
    match = _SECTION_RE.search(text)
    if match is None:
        raise LlmCeilingError(f"{path}: no '## LLM Run Ceilings' heading found")
    rest = text[match.end():]
    next_heading = _NEXT_HEADING_RE.search(rest)
    return rest[: next_heading.start()] if next_heading else rest


def load_ceilings(path: Path | None = None) -> BudgetCeilings:
    """Parse the `## LLM Run Ceilings` section of `policy/IPS.md` (or an equivalent file).

    Slices the text between the `## LLM Run Ceilings` heading and the next `\\n## ` heading, and
    applies every regex to that slice only -- never the whole file, so a neighbouring section's
    `**As of:**` line is never mistaken for this one's.

    Raises `LlmCeilingError` naming which line is missing or malformed. Never returns a default,
    never returns 0, never falls back to a hard-coded figure.
    """
    target = path if path is not None else DEFAULT_PATH
    text = target.read_text(encoding="utf-8")
    section = _section_slice(text, target)

    monthly_match = _MONTHLY_RE.search(section)
    if monthly_match is None:
        raise LlmCeilingError(
            f"{target}: '## LLM Run Ceilings' section has no parseable "
            "'**Monthly token ceiling:** <digits> tokens' line"
        )
    per_run_match = _PER_RUN_RE.search(section)
    if per_run_match is None:
        raise LlmCeilingError(
            f"{target}: '## LLM Run Ceilings' section has no parseable "
            "'**Per-run token ceiling:** <digits> tokens' line"
        )
    per_agent_match = _PER_AGENT_RE.search(section)
    if per_agent_match is None:
        raise LlmCeilingError(
            f"{target}: '## LLM Run Ceilings' section has no parseable "
            "'**Per-agent token ceiling:** <digits> tokens' line"
        )
    per_agent_usd_match = _PER_AGENT_USD_RE.search(section)
    if per_agent_usd_match is None:
        raise LlmCeilingError(
            f"{target}: '## LLM Run Ceilings' section has no parseable "
            "'**Per-agent USD circuit-breaker:** $<digits>' line"
        )
    as_of_match = _AS_OF_RE.search(section)
    if as_of_match is None:
        raise LlmCeilingError(
            f"{target}: '## LLM Run Ceilings' section has no parseable "
            "'**As of:** YYYY-MM-DD' line"
        )

    return BudgetCeilings(
        monthly_tokens=int(monthly_match.group(1).replace(",", "")),
        per_run_tokens=int(per_run_match.group(1).replace(",", "")),
        per_agent_tokens=int(per_agent_match.group(1).replace(",", "")),
        per_agent_usd=float(per_agent_usd_match.group(1)),
        as_of=dt.date.fromisoformat(as_of_match.group(1)),
    )


def trailing_month_tokens(rows: Sequence[RunLogRow], *, as_of: dt.date) -> int:
    """Sum `token_usage` over the calendar month containing `as_of`, up to and including it.
    Takes already-read rows -- I/O stays at the call site, matching this package's pure-compute
    discipline. The caller reads them with
    engine.ledger.run_log_store.read_run_log(repo_root / RUN_LOG_PATH)."""
    month_start = as_of.replace(day=1)
    return sum(r.token_usage for r in rows if month_start <= r.date <= as_of)


def assert_budget_available(
    rows: Sequence[RunLogRow], *, as_of: dt.date, ceilings: BudgetCeilings
) -> None:
    """Raise `BudgetExceeded` when the month cannot afford this run. Returns None (does not
    raise) when there is headroom.

    Two distinct checks, both aborting before any subprocess is spawned:
      1. The trailing-month spend has already reached or passed the monthly ceiling.
      2. The trailing-month spend PLUS this run's per-run ceiling would exceed the monthly
         ceiling -- the gate refuses to start a run it could not afford to finish, rather than
         aborting mid-way with half the analysts done and R3 unrun.
    """
    spent = trailing_month_tokens(rows, as_of=as_of)

    if spent >= ceilings.monthly_tokens:
        raise BudgetExceeded(
            f"trailing-month spend {spent:,} tokens has reached or exceeded the monthly "
            f"ceiling {ceilings.monthly_tokens:,} tokens (as of {ceilings.as_of.isoformat()}) -- "
            "aborting before any subprocess is spawned"
        )

    if spent + ceilings.per_run_tokens > ceilings.monthly_tokens:
        raise BudgetExceeded(
            f"trailing-month spend {spent:,} tokens plus this run's per-run ceiling "
            f"{ceilings.per_run_tokens:,} tokens would exceed the monthly ceiling "
            f"{ceilings.monthly_tokens:,} tokens (as of {ceilings.as_of.isoformat()}) -- refusing "
            "to start a run that could not be afforded to completion; aborting before any "
            "subprocess is spawned"
        )


def assert_run_within_ceiling(spent_this_run: int, *, ceilings: BudgetCeilings) -> None:
    """Raise `BudgetExceeded` naming `spent_this_run` and `ceilings.per_run_tokens` when the
    former exceeds the latter. Called by the orchestrator after each agent returns, so the next
    agent is never spawned once the run's own ceiling is hit."""
    if spent_this_run > ceilings.per_run_tokens:
        raise BudgetExceeded(
            f"this run has spent {spent_this_run:,} tokens, exceeding the per-run ceiling "
            f"{ceilings.per_run_tokens:,} tokens -- no further agent will be dispatched this run"
        )
