"""scripts/spike3_probe.py -- the Spike 3 reachability probe (ROADMAP Phase 9 Success
Criterion #1).

Verifies a headless `claude -p` session reaches the configured MCP servers with no blocking
approval prompt, for both tier scopes (a-tier and r3), and records the measured token/cost
overhead that plan 09-07 uses to set the per-agent run ceilings.

This script does not evaluate its own probe results as a pass/fail proof of Spike 3 by itself --
it is the mechanism plan 09-07 runs, against the operator's own logged-in CLI, spending real
subscription tokens. It is NOT run as part of this plan.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from engine.analysis.cli_result import AgentDispatchError, parse_cli_result
from engine.etl.announcements import JAKARTA_TZ

REPO_ROOT = Path(__file__).resolve().parents[1]

PROMPT = "Call the journal_health tool and report the writable flag verbatim. Do nothing else."

PROBES = {
    "a-tier": ".claude/mcp-configs/a-tier.json",
    "r3": ".claude/mcp-configs/r3.json",
}


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python scripts/spike3_probe.py",
        description="Spike 3 proof: probe both MCP tier configs from a headless `claude -p` "
        "session and write the raw JSON results to disk.",
    )
    parser.add_argument(
        "--out-dir",
        type=str,
        default=".planning/phases/09-analysis-pipeline/spike3",
        help="directory to write raw stdout/stderr and summary.json into",
    )
    parser.add_argument(
        "--max-budget-usd",
        type=float,
        default=3.00,
        help="per-probe --max-budget-usd ceiling (default 3.00 -- deliberately generous: "
        "09-RESEARCH.md Pitfall 1 measured 44k-69k tokens of pure MCP schema-loading overhead "
        "per fresh session, and a tight ceiling aborts on that overhead alone before any tool "
        "call runs)",
    )
    return parser.parse_args(argv)


def _run_probe(probe_name: str, mcp_config: str, *, max_budget_usd: float, out_dir: Path) -> dict:
    stdout_path = out_dir / f"{probe_name}.stdout.json"
    stderr_path = out_dir / f"{probe_name}.stderr.txt"

    result = subprocess.run(
        [
            "claude",
            "-p",
            PROMPT,
            "--mcp-config",
            mcp_config,
            "--strict-mcp-config",
            "--allowedTools",
            "mcp__idx-journal__journal_health",
            "--permission-mode",
            "dontAsk",
            "--output-format",
            "json",
            "--max-budget-usd",
            str(max_budget_usd),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=600,
    )

    # Write raw stdout/stderr BEFORE parsing, so a crash still leaves evidence on disk.
    stdout_path.write_text(result.stdout, encoding="utf-8")
    stderr_path.write_text(result.stderr, encoding="utf-8")

    ok: bool
    tokens: int | None
    cost_usd: float | None
    error: str | None
    try:
        parsed = parse_cli_result(probe_name, result.stdout)
        ok = True
        tokens = parsed.tokens
        cost_usd = parsed.cost_usd
        error = None
    except AgentDispatchError as exc:
        ok = False
        tokens = None
        cost_usd = None
        error = str(exc)

    return {
        "probe": probe_name,
        "ok": ok,
        "tokens": tokens,
        "cost_usd": cost_usd,
        "error": error,
    }


def _claude_version() -> str:
    try:
        result = subprocess.run(
            ["claude", "--version"], capture_output=True, text=True, check=False
        )
        return result.stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return "unknown"


def main(argv: Sequence[str]) -> int:
    args = _parse_args(argv)
    out_dir = REPO_ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        results = [
            _run_probe(
                probe_name,
                mcp_config,
                max_budget_usd=args.max_budget_usd,
                out_dir=out_dir,
            )
            for probe_name, mcp_config in PROBES.items()
        ]
    except FileNotFoundError:
        print(
            "claude CLI not found on PATH -- Spike 3 cannot be probed from this shell",
            file=sys.stderr,
        )
        return 2

    for r in results:
        print(
            f"{r['probe']}: ok={r['ok']} tokens={r['tokens']} "
            f"cost_usd=${(r['cost_usd'] or 0.0):.4f} error={r['error']}"
        )

    summary = {
        "probes": results,
        "claude_version": _claude_version(),
        "probed_at": dt.datetime.now(JAKARTA_TZ).isoformat(timespec="seconds"),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
