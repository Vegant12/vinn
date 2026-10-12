"""engine/analysis/dispatch.py -- PIPE-01/03/04/15. The ONLY module in this project that spawns
a model process: one `claude -p --agent <id>` OS process per dispatched analyst, and one per R3.

**Never invoke the CLI's bare mode** (the two-dash flag that disables project config loading).
09-RESEARCH.md Pitfall 2: bare mode skips `.mcp.json`, `.claude/agents/`, hooks and `CLAUDE.md`
entirely. Passing it would make `--allowedTools` silently inert and turn every agent into a
generic assistant with no tools and no role. If startup latency ever matters, narrow
`--mcp-config` instead. (This module's own acceptance test greps the literal flag spelling and
requires zero occurrences anywhere in this file, including this docstring -- so the flag name is
deliberately not spelled out here.)

**Never point a subprocess at the repo-root `.mcp.json`.** Each tier gets its own config plus
`--strict-mcp-config`. For R3 the omission of `idx-data` IS the HARD RULE 2 enforcement, not a
cost optimisation.

Process-boundary isolation gives PIPE-04 a structural guarantee rather than a session-scoping
property that could regress on a version bump, and it puts PIPE-03 and PIPE-15 in code rather
than in a model's tool-call sequencing. This module writes NO file and calls NO git command --
all persistence happens inside the subprocesses, through `write_analysis_artifact` and
`append_event` (PIPE-17).
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import frontmatter

from engine.analysis.budget import BudgetCeilings, BudgetExceeded, assert_run_within_ceiling
from engine.analysis.cli_result import (
    AgentDispatchError,
    AgentResult,
    parse_cli_result,
)
from engine.analysis.cooling_off import CoolingOffVerdict
from engine.analysis.routing import DispatchPlan
from engine.schema.trigger import TriggerRow

PostAnalystCheck = Callable[[str, str, dt.date], Sequence[str]]
PostSynthesisCheck = Callable[[str, dt.date, tuple[str, ...]], Sequence[str]]

A_TIER_MCP_CONFIG = Path(".claude/mcp-configs/a-tier.json")
R3_MCP_CONFIG = Path(".claude/mcp-configs/r3.json")
AGENTS_DIR = Path(".claude/agents")
DEFAULT_TIMEOUT_S = 900  # 15 minutes. An agent that has not finished is looping; the per-agent
                          # USD breaker is the other half of the same guard.

_AGENT_IDS: tuple[str, ...] = ("A2", "A4", "A5", "R3")


class AgentDefinitionMissing(AgentDispatchError):
    """A `.claude/agents/<id>.md` named by policy/routing.yml does not exist. Raised rather than
    substituting a default allowlist -- a hardcoded fallback would silently grant a tool set
    nobody reviewed."""


@dataclass(frozen=True)
class AgentSpec:
    agent_id: str  # upper case: "A2" | "A4" | "A5" | "R3"
    mcp_config: Path  # relative to repo root
    allowed_tools: str  # comma-joined, read from the agent file's `tools:` frontmatter
    definition_path: Path  # relative to repo root


def load_agent_specs(repo_root: Path) -> Mapping[str, AgentSpec]:
    """Read each of A2/A4/A5/R3's `.claude/agents/<id>.md` and build its `AgentSpec`.

    **The allowlist has exactly one home.** `--allowedTools` is derived from the agent file
    rather than restated here, so `tools:` and `--allowedTools` cannot drift.

    Raises `AgentDefinitionMissing` (a subclass of `AgentDispatchError`) naming the missing path
    when a definition file is absent, and `AgentDispatchError` when `tools:` is absent or empty
    -- never falls back to a hardcoded allowlist.
    """
    specs: dict[str, AgentSpec] = {}
    for agent_id in _AGENT_IDS:
        rel_path = AGENTS_DIR / f"{agent_id.lower()}.md"
        abs_path = repo_root / rel_path
        if not abs_path.is_file():
            raise AgentDefinitionMissing(
                f"{agent_id}: no agent definition found at {abs_path}"
            )
        post = frontmatter.load(abs_path)
        raw = post.metadata.get("tools")
        if not raw or not str(raw).strip():
            raise AgentDispatchError(
                f"{agent_id}: {abs_path} has no 'tools:' frontmatter value"
            )
        allowed_tools = ", ".join(
            t.strip() for t in str(raw).replace("\n", " ").split(",") if t.strip()
        )
        mcp_config = R3_MCP_CONFIG if agent_id == "R3" else A_TIER_MCP_CONFIG
        specs[agent_id] = AgentSpec(
            agent_id=agent_id,
            mcp_config=mcp_config,
            allowed_tools=allowed_tools,
            definition_path=rel_path,
        )
    return specs


def build_argv(spec: AgentSpec, *, prompt: str, max_budget_usd: float) -> list[str]:
    """The empirically verified invocation shape (09-RESEARCH.md). Exactly this list, in this
    order. Do not add the bare-mode flag, the skip-all-permission-checks flag, `--add-dir`, or
    any flag not listed here."""
    return [
        "claude", "-p", prompt,
        "--agent", spec.agent_id.lower(),
        "--mcp-config", str(spec.mcp_config),
        "--strict-mcp-config",
        "--allowedTools", spec.allowed_tools,
        "--permission-mode", "dontAsk",
        "--output-format", "json",
        "--max-budget-usd", str(max_budget_usd),
    ]


def build_analyst_prompt(*, ticker: str, day: dt.date, triggers: Sequence[TriggerRow]) -> str:
    """A short, literal instruction naming the ticker, the ISO date, and the fired trigger ids
    with their classes -- nothing else. Must not mention other agents, the `analysis/`
    directory, or any sibling artifact: an analyst that learns a sibling exists is one prompt
    away from asking for it, and PIPE-04's whole point is that it cannot. Includes only each
    fired trigger's `trigger_id` and `trigger_class`, never the full `evidence` payload -- the
    agent fetches evidence itself via `get_triggers`, which keeps the artifact's `source` fields
    honest."""
    if triggers:
        trigger_lines = "\n".join(
            f"- {t.trigger_id} ({t.trigger_class})" for t in triggers
        )
    else:
        trigger_lines = "- none recorded"
    return (
        f"Ticker: {ticker}\n"
        f"Date: {day.isoformat()}\n"
        f"Fired triggers for this ticker on this date:\n{trigger_lines}\n\n"
        "You were dispatched because of the trigger(s) listed above. Call get_triggers yourself "
        "to fetch their full evidence -- do not treat this list as the evidence itself. Extract "
        "the price, volume, disclosure or macro evidence bearing on this ticker for this date "
        "per your role file, and produce exactly one write_analysis_artifact call. You never "
        "rate."
    )


def build_r3_prompt(
    *,
    ticker: str,
    day: dt.date,
    analysts_run: Sequence[str],
    cooling_off: CoolingOffVerdict | None,
) -> str:
    """Names the ticker, the ISO date, which analyst ids produced artifacts today, and the
    cooling-off instruction. Embeds NO analyst findings: R3 fetches them with
    `read_analysis_artifacts`, which is how HARD RULE 2's citation chain stays real.

    Names the verified analyst ids as an explicit read filter (WR-01); never names an excluded
    analyst -- telling R3 a failed artifact exists is one step from it reading it."""
    ids = ", ".join(f'"{a.lower()}"' for a in analysts_run)
    if cooling_off is not None and cooling_off.suppressed:
        cooling_line = (
            f"PIPE-14 cooling-off applies: this position was reviewed "
            f"{cooling_off.trading_days_since_review} trading day(s) ago and no "
            "always-escalating trigger fired. Write your artifact, open your narrative by "
            "stating this, and recommend no action."
        )
    else:
        cooling_line = (
            "PIPE-14 cooling-off does not apply: either this position is outside the "
            "five-trading-day review window, or an always-escalating trigger fired today. "
            "Proceed with your normal synthesis."
        )
    return (
        f"Ticker: {ticker}\n"
        f"Date: {day.isoformat()}\n"
        f"Analysts that produced an artifact today: {', '.join(analysts_run)}\n\n"
        f"{cooling_line}\n\n"
        "Fetch today's analyst artifacts yourself: call read_analysis_artifacts with "
        f"ticker={ticker}, date={day.isoformat()}, agent_ids=[{ids}]. Read and cite only those "
        "artifacts -- they are the ones that passed today's dispatch-time checks (PIPE-20); "
        "nothing else in that directory is evidence. Fetch the stored thesis with get_position. "
        "Do not assume any finding not fetched this run. Emit a thesis_status and cite every "
        "figure back to the artifact that asserted it."
    )


@dataclass(frozen=True)
class AgentCall:
    ticker: str
    agent_id: str
    ok: bool
    tokens: int
    cost_usd: float
    error: str | None


@dataclass(frozen=True)
class DispatchOutcome:
    day: dt.date
    calls: tuple[AgentCall, ...]
    escalated: tuple[str, ...]  # tickers that hit the PIPE-03 cap; zero tokens spent
    aborted: bool  # True when the per-run ceiling stopped the run early
    errors: tuple[str, ...]

    @property
    def total_tokens(self) -> int:
        return sum(c.tokens for c in self.calls)

    @property
    def total_cost_usd(self) -> float:
        return sum(c.cost_usd for c in self.calls)

    @property
    def tickers_analysed(self) -> tuple[str, ...]:
        seen: list[str] = []
        for c in self.calls:
            if c.ok and c.ticker not in seen:
                seen.append(c.ticker)
        return tuple(seen)


def run_agent(
    spec: AgentSpec,
    *,
    prompt: str,
    repo_root: Path,
    max_budget_usd: float,
    timeout_s: int = DEFAULT_TIMEOUT_S,
) -> AgentResult:
    """Spawn exactly one `claude -p --agent <id>` subprocess and parse its result.

    `cwd=repo_root` is mandatory: `.claude/agents/` and the relative `--mcp-config` path both
    resolve from the working directory.
    """
    argv = build_argv(spec, prompt=prompt, max_budget_usd=max_budget_usd)
    try:
        proc = subprocess.run(
            argv, cwd=repo_root, capture_output=True, text=True, check=False, timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        raise AgentDispatchError(
            f"{spec.agent_id}: no result after {timeout_s}s -- treating as a loop; the "
            "--max-budget-usd breaker did not fire first"
        ) from exc
    except FileNotFoundError as exc:
        raise AgentDispatchError(
            "claude CLI not found on PATH; the launchd job's environment must include it "
            "(see RUNBOOK.md)"
        ) from exc

    try:
        return parse_cli_result(spec.agent_id, proc.stdout)
    except AgentDispatchError as exc:
        raise type(exc)(f"{exc} -- stderr[:300]={proc.stderr[:300]!r}") from exc


def dispatch(
    plan: DispatchPlan,
    *,
    repo_root: Path,
    ceilings: BudgetCeilings,
    specs: Mapping[str, AgentSpec] | None = None,
    triggers_by_ticker: Mapping[str, Sequence[TriggerRow]],
    cooling_off: Mapping[str, CoolingOffVerdict] | None = None,
    post_analyst_check: PostAnalystCheck | None = None,
    post_synthesis_check: PostSynthesisCheck | None = None,
) -> DispatchOutcome:
    """Dispatch a whole day's `DispatchPlan`: two analysts (at most) then R3, per ticker.

    Both budget layers are wired deliberately (09-RESEARCH.md Assumption A3): `--max-budget-usd`
    can interrupt a single runaway turn mid-flight but has no memory across invocations;
    `assert_run_within_ceiling` has the memory but cannot interrupt an in-flight call. Neither
    replaces the other.

    Phase 25 / PIPE-20 (D-25-05): `post_analyst_check` is called after each SUCCESSFUL analyst
    subprocess. Non-empty problems -- or an exception, which fails closed -- mark that call not-ok
    so R3 is not pointed at the artifact. This module still writes no file and calls no git
    command; the check only reads.

    WR-01 (D-25-05 backstop): `post_synthesis_check` is called after each SUCCESSFUL R3
    subprocess with the citable (verified) analyst ids; non-empty problems -- or an exception,
    which fails closed -- mark the R3 call not-ok. Read-only; this module still writes no file
    and calls no git command.
    """
    if not plan.tickers:
        # PIPE-01: this return happens before `load_agent_specs` and before any subprocess
        # exists. Zero tokens on a day with no triggers is a guarantee `scripts/daily_engine.py`
        # already asserts by test for the deterministic pipeline, and this step must not weaken
        # it.
        return DispatchOutcome(day=plan.day, calls=(), escalated=(), aborted=False, errors=())

    resolved_specs = specs if specs is not None else load_agent_specs(repo_root)

    spent = 0
    calls: list[AgentCall] = []
    errors: list[str] = []
    escalated: list[str] = []
    aborted = False

    for td in plan.tickers:
        if td.escalated:
            # PIPE-03 collision spends nothing (plan 09-02's planner decision).
            escalated.append(td.ticker)
            errors.append(f"{td.ticker}: {td.reason}")
            continue
        if not td.analysts:
            # Every fired class routed to `no_analyst`.
            continue
        if aborted:
            break

        for analyst_id in td.analysts:
            if aborted:
                break
            spec = resolved_specs[analyst_id]
            triggers = triggers_by_ticker.get(td.ticker, ())
            prompt = build_analyst_prompt(ticker=td.ticker, day=plan.day, triggers=triggers)
            try:
                result = run_agent(
                    spec,
                    prompt=prompt,
                    repo_root=repo_root,
                    max_budget_usd=ceilings.per_agent_usd,
                )
            except AgentDispatchError as exc:
                calls.append(
                    AgentCall(
                        ticker=td.ticker, agent_id=analyst_id, ok=False,
                        tokens=0, cost_usd=0.0, error=str(exc),
                    )
                )
                errors.append(f"{td.ticker}/{analyst_id}: {exc}")
                # One failed analyst must not cost the ticker its other one.
                continue

            calls.append(
                AgentCall(
                    ticker=td.ticker, agent_id=analyst_id, ok=True,
                    tokens=result.tokens, cost_usd=result.cost_usd, error=None,
                )
            )
            if post_analyst_check is not None:
                try:
                    problems = tuple(post_analyst_check(td.ticker, analyst_id, plan.day))
                except Exception as exc:  # noqa: BLE001 -- D-25-05: a check that cannot run fails closed
                    problems = (f"PIPE-20 check could not run: {type(exc).__name__}: {exc}",)
                if problems:
                    joined = "; ".join(problems)
                    calls[-1] = dataclasses.replace(calls[-1], ok=False, error=joined[:1000])
                    errors.append(f"{td.ticker}/{analyst_id}: {joined}")
            spent += result.tokens
            try:
                assert_run_within_ceiling(spent, ceilings=ceilings)
            except BudgetExceeded as exc:
                aborted = True
                errors.append(str(exc))
                break

        succeeded = tuple(c.agent_id for c in calls if c.ticker == td.ticker and c.ok)
        if not succeeded:
            # Synthesising over nothing would produce an artifact with no citations, which
            # `write_analysis_artifact` would refuse anyway (PIPE-08). Fail here, cheaply.
            errors.append(f"{td.ticker}: no analyst produced an artifact; R3 not dispatched")
            continue
        if aborted:
            break

        r3_spec = resolved_specs["R3"]
        r3_prompt = build_r3_prompt(
            ticker=td.ticker,
            day=plan.day,
            analysts_run=succeeded,
            cooling_off=(cooling_off or {}).get(td.ticker),
        )
        try:
            r3_result = run_agent(
                r3_spec,
                prompt=r3_prompt,
                repo_root=repo_root,
                max_budget_usd=ceilings.per_agent_usd,
            )
        except AgentDispatchError as exc:
            calls.append(
                AgentCall(
                    ticker=td.ticker, agent_id="R3", ok=False,
                    tokens=0, cost_usd=0.0, error=str(exc),
                )
            )
            errors.append(f"{td.ticker}/R3: {exc}")
            continue

        calls.append(
            AgentCall(
                ticker=td.ticker, agent_id="R3", ok=True,
                tokens=r3_result.tokens, cost_usd=r3_result.cost_usd, error=None,
            )
        )
        if post_synthesis_check is not None:
            try:
                r3_problems = tuple(post_synthesis_check(td.ticker, plan.day, succeeded))
            except Exception as exc:  # noqa: BLE001 -- WR-01: an audit that cannot run fails closed
                r3_problems = (
                    f"PIPE-20 R3 citation audit could not run: {type(exc).__name__}: {exc}",
                )
            if r3_problems:
                joined = "; ".join(r3_problems)
                calls[-1] = dataclasses.replace(calls[-1], ok=False, error=joined[:1000])
                errors.append(f"{td.ticker}/R3: {joined}")
        spent += r3_result.tokens
        try:
            assert_run_within_ceiling(spent, ceilings=ceilings)
        except BudgetExceeded as exc:
            aborted = True
            errors.append(str(exc))

    return DispatchOutcome(
        day=plan.day,
        calls=tuple(calls),
        escalated=tuple(escalated),
        aborted=aborted,
        errors=tuple(errors),
    )
