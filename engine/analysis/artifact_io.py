"""engine/analysis/artifact_io.py -- PIPE-18.

Design decision: **all structured data lives in the YAML frontmatter and the markdown body is a
human-readable projection of it.** `parse_artifact` reads the frontmatter only -- that is what
makes PIPE-09's citation resolution exact (the resolver looks up a `Finding` by label in
structured data, never by regexing prose) and what makes the round-trip test possible.

`render_artifact`/`parse_artifact` take and return strings only -- no filesystem access here.
Writing the file at `analysis/<ticker>/<date>/<agent>.md` is the MCP tool's job (plan 09-08);
reading it back is the citation resolver's caller's job (plan 09-06).
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence

import frontmatter

from engine.journal.frontmatter_io import RuamelYAMLHandler
from engine.schema.analysis_artifact import (
    AnalysisArtifact,
    AnalysisArtifactAdapter,
    Citation,
    Finding,
)

_HANDLER = RuamelYAMLHandler()


def artifact_rel_path(*, ticker: str, date: dt.date, agent_id: str) -> str:
    """analysis/<TICKER>/<YYYY-MM-DD>/<agent>.md -- the exact convention
    mcp_servers/idx_journal/tools/reads.py::read_analysis_artifacts globs and whose `path.stem`
    it returns as the artifact's agent_id. The stem is LOWERCASE."""
    return f"analysis/{ticker}/{date.isoformat()}/{agent_id.lower()}.md"


def _escape_cell(text: str) -> str:
    """Collapse whitespace and escape `|`, exactly as writes.py::_render_event_row does -- a raw
    pipe in a Finding/Citation value would silently change the column count of the rendered
    table (T-09-14)."""
    return " ".join(text.split()).replace("|", r"\|")


def _findings_table(findings: Sequence[Finding]) -> list[str]:
    lines = ["| Figure | Value | As of | Source |", "| --- | --- | --- | --- |"]
    for f in findings:
        lines.append(
            f"| {_escape_cell(f.label)} | {_escape_cell(f.value)} | {f.as_of.isoformat()} | "
            f"{_escape_cell(f.source)} |"
        )
    return lines


def _citations_table(citations: Sequence[Citation]) -> list[str]:
    lines = ["| Agent | Figure | Value |", "| --- | --- | --- |"]
    for c in citations:
        lines.append(f"| {c.agent_id} | {_escape_cell(c.label)} | {_escape_cell(c.value)} |")
    return lines


def render_artifact(artifact: AnalysisArtifact) -> str:
    """Render `artifact` to frontmatter + markdown at the exact shape blueprint 8.4 specifies.

    `mode="json"` turns dates into `YYYY-MM-DD` strings and nested models into plain dicts;
    `exclude_none=True` keeps A-tier artifacts free of the three null R3-only keys. Model field
    definition order is the dump order, so output is deterministic across renders of the same
    artifact.
    """
    fm = artifact.model_dump(mode="json", exclude_none=True)

    lines: list[str] = []
    lines.append(f"# {artifact.ticker} — {artifact.agent_id} — {artifact.date.isoformat()}")
    lines.append("")
    lines.append(
        f"Data confidence: {artifact.data_confidence}/5 · "
        f"Data as of: {artifact.data_asof.isoformat()}"
    )
    lines.append("")

    lines.append("## Findings")
    lines.append("")
    lines.extend(_findings_table(artifact.findings))
    lines.append("")

    if artifact.narrative:
        lines.append("## Narrative")
        lines.append("")
        lines.append(artifact.narrative)
        lines.append("")

    # Never omit this heading -- blueprint 8.4 lists it even on a first run.
    lines.append("## Changes since last run")
    lines.append("")
    lines.append(artifact.changes_since_last_run or "_First run for this ticker and agent._")
    lines.append("")

    lines.append("## Data gaps")
    lines.append("")
    for note in artifact.data_gaps:
        lines.append(f"- **{note.tier}** — {note.detail}")
    lines.append("")

    if artifact.agent_id == "R3":
        lines.append("## Thesis status")
        lines.append("")
        lines.append(str(artifact.thesis_status))
        lines.append("")

        lines.append("## Disconfirming evidence")
        lines.append("")
        lines.append(artifact.disconfirming_evidence or "")
        lines.append("")

        lines.append("## Citations")
        lines.append("")
        lines.extend(_citations_table(artifact.citations))
        lines.append("")

    while lines and lines[-1] == "":
        lines.pop()
    body = "\n".join(lines)

    post = frontmatter.Post(body, handler=_HANDLER, **fm)
    text = frontmatter.dumps(post, handler=_HANDLER)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.endswith("\n"):
        text += "\n"
    return text


def parse_artifact(text: str) -> AnalysisArtifact:
    """Parse frontmatter + markdown back into an `AnalysisArtifact`. Only the frontmatter is
    read -- the markdown body is a projection, never the source of truth. Validation errors
    propagate as `ValidationError`, never swallowed."""
    post = frontmatter.loads(text, handler=_HANDLER)
    if not post.metadata:
        raise ValueError(
            "analysis artifact has no YAML frontmatter; expected '---' delimited frontmatter "
            "carrying the AnalysisArtifact fields, with the markdown body as a projection of it"
        )
    return AnalysisArtifactAdapter.validate_python(dict(post.metadata))
