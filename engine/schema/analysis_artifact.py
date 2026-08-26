"""engine/schema/analysis_artifact.py -- PIPE-05/06/07/08/10/11.

This module is the PRIMARY enforcement point for blueprint 8.2's two HARD RULEs:

  HARD RULE 1 -- an analyst (A-tier: A2/A4/A5) may not emit a rating, recommendation or
                 valuation judgment. Only `commit_decision()` (mcp_servers/idx_journal) may
                 set a rating (D-07).
  HARD RULE 2 -- a researcher (R-tier: R3) may not introduce facts not cited from an A-tier
                 artifact; every synthesis claim must resolve back to a `Finding` some analyst
                 actually measured.

Per 09-RESEARCH.md Pattern 2, the schema is the guarantee -- the agent prompt and the CI check
(plan 09-13) are the second and third layers, never the primary one. An `AnalysisArtifact` that
violates either HARD RULE must be structurally unconstructible, the same discipline
`mcp_servers/idx_journal/tools/writes.py::UpdatePositionPatch` already uses to make JRNL-05 "a
property of the type system, not a runtime branch".

`GapTier` is imported from `engine.brief.gaps` rather than re-declared here, because
09-CONTEXT.md's Claude's-Discretion note explicitly asks for that reuse -- there must never be a
fourth taxonomy of data-gap tiers in this codebase.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from engine.brief.gaps import GapTier
from engine.schema.position import ThesisStatus

AgentId = Literal["A2", "A4", "A5", "R3"]
ANALYST_IDS: frozenset[str] = frozenset({"A2", "A4", "A5"})  # the A-tier; R3 is R-tier

# Identical to engine/schema/position.py::PositionBase.ticker and mcp_servers/envelope.py::
# Ticker. NOT imported from mcp_servers -- engine must never import from mcp_servers, per
# engine/schema/trigger.py's existing convention of declaring the alias locally instead.
_Ticker = Annotated[str, Field(pattern=r"^[A-Z]{4}$")]

# Case-SENSITIVE. IDX's own data carries `ForeignBuy`, `foreign_buy`, "buy volume" -- all
# legitimate A-tier evidence. Only the uppercase rating TOKENS are forbidden, which is exactly
# the vocabulary engine/schema/position.py::Rating uses.
RATING_LITERALS = re.compile(
    r"\b(STRONG_BUY|STRONG_SELL|BUY|SELL|HOLD|ACCUMULATE|REDUCE|OVERWEIGHT|UNDERWEIGHT)\b"
)

# Case-INSENSITIVE. Judgment phrases with no measurement reading -- blueprint 8.2's
# "recommendation or valuation judgment". Each entry is a PHRASE, never a bare adjective:
# "cheap" alone would fire on "cheap financing", which is a real balance-sheet observation.
VALUATION_PHRASES = re.compile(
    r"\b("
    r"undervalued|overvalued|fairly\s+valued|"
    r"fair\s+value|intrinsic\s+value|target\s+price|price\s+target|"
    r"we\s+recommend|i\s+recommend|recommendation|"
    r"should\s+(?:buy|sell|add|trim|exit)|worth\s+(?:buying|selling|owning)|"
    r"attractive\s+(?:valuation|entry|risk[-\s]reward)|unattractive\s+valuation|"
    r"compelling\s+(?:value|entry|risk[-\s]reward)|"
    r"cheap\s+(?:relative|versus|vs\.?|on\s+a)|expensive\s+(?:relative|versus|vs\.?|on\s+a)|"
    r"deserves?\s+a\s+re-?rating|implies?\s+(?:a\s+)?upside|implies?\s+(?:a\s+)?downside"
    r")\b",
    re.IGNORECASE,
)


def rating_vocabulary_hits(text: str) -> tuple[str, ...]:
    """Every forbidden term in `text`, deduped and sorted. Exported so the CI check (plan 09-13)
    and the agent-definition test use the SAME word list as the schema -- there must never be a
    second copy of this vocabulary in the codebase."""
    hits = {m.group(0) for m in RATING_LITERALS.finditer(text)}
    hits.update(m.group(0) for m in VALUATION_PHRASES.finditer(text))
    return tuple(sorted(hits))


class Finding(BaseModel):
    """One measured figure. PIPE-06: `as_of` is REQUIRED with no default -- an undated figure
    is not constructible, so 'every analyst figure carries an as-of date' is a property of the
    type, not a reviewer's job."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    label: Annotated[str, Field(min_length=1, max_length=120)]
    value: Annotated[str, Field(min_length=1, max_length=200)]
    as_of: dt.date
    source: Annotated[str, Field(min_length=1, max_length=120)]  # e.g. "postgres:indicators"


class Citation(BaseModel):
    """R3's pointer at one A-tier Finding. PIPE-08/09: `label` must match a `Finding.label` in
    the named artifact and `value` must match that Finding's value -- resolution, not presence."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    agent_id: Literal["A2", "A4", "A5"]
    label: Annotated[str, Field(min_length=1, max_length=120)]
    value: Annotated[str, Field(min_length=1, max_length=200)]

    @model_validator(mode="after")
    def _numeric_claims_are_resolvable(self) -> Citation:
        """A numerically-labelled claim whose asserted value carries no digit at all cannot be
        compared against its source figure -- PIPE-09 needs an exact resolution, not a prose
        paraphrase."""
        if re.search(r"\d", self.label) and not re.search(r"\d", self.value):
            raise ValueError(
                f"Citation {self.label!r} looks numeric but value {self.value!r} has no digit -- "
                "PIPE-09: a numeric claim must carry the value it asserts so it can be resolved"
            )
        return self


class GapNote(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tier: GapTier  # imported from engine.brief.gaps -- no fourth taxonomy
    detail: Annotated[str, Field(min_length=1, max_length=400)]


class AnalysisArtifact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    ticker: _Ticker
    date: dt.date
    agent_id: AgentId
    data_confidence: Annotated[int, Field(ge=1, le=5)]
    data_asof: dt.date
    sources: Annotated[list[str], Field(min_length=1)]
    findings: Annotated[list[Finding], Field(min_length=1)]
    narrative: Annotated[str, Field(max_length=8000)] = ""
    changes_since_last_run: Annotated[str, Field(max_length=4000)] = ""
    data_gaps: Annotated[list[GapNote], Field(min_length=1)]  # PIPE-07: structurally non-empty
    # R3-only:
    thesis_status: ThesisStatus | None = None
    disconfirming_evidence: Annotated[str, Field(max_length=4000)] | None = None
    citations: list[Citation] = Field(default_factory=list)

    @model_validator(mode="after")
    def _hard_rules(self) -> AnalysisArtifact:
        # 1. Vocabulary gate (PIPE-05 / HARD RULE 1).
        #
        # Every agent (A-tier AND R3) is checked against RATING_LITERALS in narrative and
        # changes_since_last_run -- R3 proposes a thesis status, never a rating; only
        # commit_decision() may set one (D-06/D-07). A-tier agents are ADDITIONALLY checked
        # against VALUATION_PHRASES across narrative, changes_since_last_run, every
        # Finding.label/value and every GapNote.detail. R3 is exempt from the valuation-phrase
        # gate because R3's job is to compare evidence against the STORED thesis, which
        # requires naming concepts like "fair value" or "target price" when the thesis itself
        # does -- that is describing the thesis, not proposing a new valuation judgment.
        rating_only_fields: list[tuple[str, str]] = [
            ("narrative", self.narrative),
            ("changes_since_last_run", self.changes_since_last_run),
        ]
        for field_name, text in rating_only_fields:
            hits = tuple(m.group(0) for m in RATING_LITERALS.finditer(text))
            if hits:
                raise ValueError(
                    f"{self.agent_id} output contains rating/valuation vocabulary {hits!r} in "
                    f"{field_name} -- blueprint 8.2 HARD RULE 1 / PIPE-05: an analyst may not "
                    "emit a rating, recommendation or valuation judgment"
                )

        if self.agent_id in ANALYST_IDS:
            checked: list[tuple[str, str]] = [
                ("narrative", self.narrative),
                ("changes_since_last_run", self.changes_since_last_run),
            ]
            for finding in self.findings:
                checked.append((f"findings[{finding.label!r}].label", finding.label))
                checked.append((f"findings[{finding.label!r}].value", finding.value))
            for gap in self.data_gaps:
                checked.append((f"data_gaps[{gap.tier}].detail", gap.detail))

            for field_name, text in checked:
                hits = rating_vocabulary_hits(text)
                if hits:
                    raise ValueError(
                        f"{self.agent_id} output contains rating/valuation vocabulary {hits!r} "
                        f"in {field_name} -- blueprint 8.2 HARD RULE 1 / PIPE-05: an analyst may "
                        "not emit a rating, recommendation or valuation judgment"
                    )

        # 2. A-tier may not carry R-tier fields.
        if self.agent_id in ANALYST_IDS:
            if self.thesis_status is not None:
                raise ValueError(
                    f"{self.agent_id}: an analyst may not emit a thesis verdict; that is R3's "
                    "output, PIPE-11"
                )
            if self.disconfirming_evidence is not None:
                raise ValueError(
                    f"{self.agent_id}: an analyst may not emit a disconfirming-evidence section; "
                    "that is R3's output, PIPE-10"
                )
            if self.citations:
                raise ValueError(
                    f"{self.agent_id}: an analyst cites `sources`, not sibling artifacts -- "
                    "PIPE-04 keeps analysts isolated"
                )

        # 3. R3 must carry R-tier fields.
        if self.agent_id == "R3":
            if self.thesis_status is None:
                raise ValueError(
                    "R3 output has no thesis_status -- blueprint 8.2 HARD RULE 2 / PIPE-11: "
                    "a synthesis must propose a thesis status"
                )
            if not (self.disconfirming_evidence or "").strip():
                raise ValueError(
                    "R3 output has no mandatory disconfirming-evidence section -- blueprint 8.2 "
                    "HARD RULE 2 / PIPE-10"
                )
            if not self.citations:
                raise ValueError(
                    "R3 output has no citations -- blueprint 8.2 HARD RULE 2 / PIPE-08: every "
                    "synthesis claim cites an analyst artifact"
                )

        return self


AnalysisArtifactAdapter: TypeAdapter[AnalysisArtifact] = TypeAdapter(AnalysisArtifact)
