"""engine/checks/analysis_artifacts.py -- PIPE-05/06/07/10/18, T-09-70/T-09-71.

09-RESEARCH.md's three-layer mechanism for blueprint 8.2's two HARD RULEs:

  Layer 1 -- `engine/schema/analysis_artifact.py`'s validators, which run inside
             `write_analysis_artifact` on the arguments an agent sends.
  Layer 2 -- the `tools:` allowlist and the agent prompt.
  Layer 3 -- THIS module. It re-validates every artifact that is actually COMMITTED, so a hand
             edit, a bad merge, or a future tool that bypasses the MCP path cannot leave a
             rating-emitting artifact in git. It runs in CI on every push.

The schema is the primary guarantee (Pattern 2, 09-RESEARCH.md); this check exists because a
committed file is reachable by tomorrow's R3 session regardless of how it got there.
"""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from engine.analysis.artifact_io import parse_artifact

ANALYSIS_GLOB = "analysis/*/*/*.md"

# Every custom `model_validator` in engine/schema/analysis_artifact.py already puts the PIPE id
# in its own raised message (plan 09-03's convention) -- str(exc) surfaces it untouched. The one
# gap is a bare `Field(min_length=1)` constraint, which pydantic-core renders with no reference
# to the rule it enforces at all. Mapped here so a hand-edited `data_gaps: []` still names PIPE-07
# in the problem string, rather than silently relying on wording pydantic does not control.
_FIELD_PIPE_HINTS: dict[str, str] = {
    "data_gaps": "PIPE-07",
}


def _describe_validation_error(exc: ValidationError) -> str:
    msg = str(exc)
    if "PIPE-" in msg:
        return msg
    hints = {
        _FIELD_PIPE_HINTS[str(err["loc"][0])]
        for err in exc.errors()
        if err.get("loc") and str(err["loc"][0]) in _FIELD_PIPE_HINTS
    }
    return f"{msg} ({', '.join(sorted(hints))})" if hints else msg


def check_artifacts(repo_root: Path) -> list[str]:
    """Every problem found, one string per problem, empty when clean. An absent or empty
    `analysis/` tree yields no matches and therefore no problems -- the correct state before the
    first triggered day, never a failure."""
    problems: list[str] = []

    for path in repo_root.glob(ANALYSIS_GLOB):
        rel = path.relative_to(repo_root)
        text = path.read_text(encoding="utf-8")

        try:
            artifact = parse_artifact(text)
        except ValidationError as exc:
            problems.append(f"{rel}: {_describe_validation_error(exc)}")
            continue
        except ValueError as exc:
            problems.append(f"{rel}: {exc}")
            continue

        # Path/content cross-check: `read_analysis_artifacts` reports the filename stem as the
        # agent id, so a disagreement would let a citation resolve against the wrong analyst.
        if path.stem != artifact.agent_id.lower():
            problems.append(
                f"{rel}: filename stem {path.stem!r} disagrees with frontmatter agent_id "
                f"{artifact.agent_id!r}; read_analysis_artifacts reports the stem, so a "
                "citation would resolve against the wrong analyst"
            )
        if path.parent.name != artifact.date.isoformat():
            problems.append(
                f"{rel}: directory date {path.parent.name!r} disagrees with frontmatter date "
                f"{artifact.date.isoformat()!r}"
            )
        if path.parent.parent.name != artifact.ticker:
            problems.append(
                f"{rel}: directory ticker {path.parent.parent.name!r} disagrees with "
                f"frontmatter ticker {artifact.ticker!r}"
            )

    return sorted(problems)


def main(argv: Sequence[str] | None = None) -> int:
    del argv  # no CLI arguments -- signature matches the other engine/checks/ modules
    repo_root = Path(__file__).resolve().parents[2]
    problems = check_artifacts(repo_root)
    for problem in problems:
        print(problem)
    if problems:
        print(f"{len(problems)} analysis artifact problem(s)")
        return 1
    print("analysis artifacts: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
