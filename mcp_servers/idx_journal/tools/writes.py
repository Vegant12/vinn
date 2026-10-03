"""mcp_servers/idx_journal/tools/writes.py -- JRNL-02..06, INT-02.

JRNL-05 is enforced HERE, structurally: `rating` and `conviction` are not declared on
UpdatePositionPatch at all, and ConfigDict(extra="forbid") turns an attempt to pass them into a
ValidationError before a single line of tool code executes (D-13: "the guarantee lives in the
type system, not a runtime branch"). commit_decision() in this same module (plan 08-08) is the
only tool that declares those two fields, which is what makes "no unlogged rated calls" a
property of the API surface rather than of an if-statement someone could later delete.

Every CAS-carrying write in this module (update_position, append_event, commit_decision) reads
the file at the caller's CAS head, renders the new bytes in memory, and lands them through
exactly ONE JournalBackend.commit: LocalCloneBackend over stdio, GraphQLBackend on Cloud Run
(D-10). Each tool call generates ONE idempotency token (JRNL-11) that appears in the commit
headline on both backends. The frontmatter single-writer rule now reads: render_thesis_bytes is
the one serializer (STATE-05's one-line-diff property depends on it). write_analysis_artifact
follows the same path: it reads siblings at HEAD through the backend and lands one commit,
retrying only on CASConflict.

CRITICAL: never print() in this package -- stdout is the JSON-RPC protocol stream.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import re
from collections.abc import Iterator, Sequence
from typing import Annotated, Literal, NamedTuple
from uuid import UUID, uuid4

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from engine.analysis.artifact_io import artifact_rel_path, parse_artifact, render_artifact
from engine.analysis.citation_resolver import verify_synthesis
from engine.config import get_settings
from engine.etl.announcements import JAKARTA_TZ
from engine.journal.backend import (
    BackendUnavailable,
    CASConflict,
    FileChange,
    GitCommandError,
    JournalBackend,
    JournalDiverged,
    JournalLockUnavailable,
    LocalCloneBackend,
    PushRolledBack,
    RollbackRefused,
)
from engine.journal.frontmatter_io import parse_thesis_bytes, render_thesis_bytes
from engine.journal.graphql_backend import AmbiguousCommitOutcome, GraphQLCommitError
from engine.journal.message import build_message, new_idem_token
from engine.journal.paths import git_blob_sha, validate_repo_path
from engine.ledger.store import (
    LedgerFormatError,
    graded_count,
    open_predictions,
    parse_predictions,
    render_appended_prediction,
)
from engine.reflection.detectors import detect_all
from engine.reflection.evidence import EvidenceUnverifiable, gather_evidence
from engine.reflection.loaders import (
    LessonPolicyError,
    parse_banned_terms,
    parse_lesson_floor,
    parse_override_rows,
)
from engine.reflection.render import (
    LESSONS_REL_PATH,
    LessonsFormatError,
    parse_lessons,
    render_lessons,
)
from engine.reflection.validate import check_lessons_update, resolve_citation
from engine.schema.analysis_artifact import ANALYST_IDS, AnalysisArtifact
from engine.schema.lesson import Lesson, citation_key
from engine.schema.position import PositionAdapter, Price
from engine.schema.prediction import PredictionRow, Rating
from mcp_servers.envelope import SRC_COMMIT, Envelope, Ticker
from mcp_servers.idx_journal.backends import get_backend
from mcp_servers.idx_journal.health import assert_journal_writable

# Import-cycle rule: never import mcp_servers.idx_journal.server from this module. server.py's
# _register_all() imports this module while it is itself mid-import, and
# engine/tests/test_update_position_schema.py imports UpdatePositionPatch from here with no server
# machinery at all, so a back-import is a genuine circular-import AttributeError. The backend
# comes from backends.get_backend(), never from a module-level path constant.


# ---------------------------------------------------------------------------
# Task 1: UpdatePositionPatch -- JRNL-05's guarantee in the type system (D-13)
# ---------------------------------------------------------------------------


class UpdatePositionPatch(BaseModel):
    """The editable surface of a position, MINUS the rated call.

    Deliberately absent, each for a stated reason:
      rating, conviction   -- JRNL-05/D-13. Only commit_decision() may touch these, because a
                              rating change without its prediction row is an unlogged call.
      ticker, security_id  -- STATE-08: the internal security id is immutable, and the display
                              ticker changes only through a documented lifecycle procedure.
      first_covered        -- historical fact; changing it would rewrite when coverage started.
      status               -- HOLDING -> SOLD is STATE-11's lifecycle transition and needs its
                              own transactional tool (five exit fields must land together). No
                              Phase-8 requirement asks for it; it is deferred, not forgotten.
      adtv20_idr           -- computed from the indicators table (engine/risk/engine.py's
                              _fetch_adtv comment: this frontmatter field has no write path).
      exit_date, exit_reason, final_return_pct, thesis_outcome, lessons_learned
                           -- STATE-11 exit fields, part of the deferred status transition.

    Every field is optional and defaults to None meaning "leave unchanged". Clearing a field back
    to null is NOT supported in v1 -- no requirement asks for it, and a null-means-both-things
    patch is how a stop loss gets silently erased. Recorded in RUNBOOK's known-limits register.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    sector: str | None = None
    last_reviewed: dt.date | None = None
    model_version: str | None = None
    thesis_status: Literal["INTACT", "STRENGTHENED", "WEAKENED", "BROKEN"] | None = None
    analyst_coverage: Literal["NONE", "THIN", "BROAD"] | None = None
    horizon_days: Annotated[int, Field(ge=1)] | None = None
    horizon_label: str | None = None
    fair_value: Price | None = None
    fv_method: str | None = None
    fv_updated: dt.date | None = None
    buy_zone: Annotated[list[Price], Field(min_length=2, max_length=2)] | None = None
    stop: Price | None = None
    targets: list[Price] | None = None
    position_cap_pct: Annotated[float, Field(gt=0, le=100)] | None = None
    current_weight_pct: Annotated[float, Field(ge=0, le=100)] | None = None
    flags: list[str] | None = None
    invalidators: Annotated[list[str], Field(min_length=1)] | None = None

    @model_validator(mode="after")
    def _coherent_patch(self) -> UpdatePositionPatch:
        if not self.model_fields_set:
            raise ValueError("an empty patch changes nothing; supply at least one field")
        if self.targets is not None and self.targets != sorted(self.targets):
            raise ValueError("targets must be ascending")
        if self.buy_zone is not None and self.buy_zone[0] > self.buy_zone[1]:
            raise ValueError("buy_zone must be [low, high]")
        if self.fv_updated is not None and self.fair_value is None:
            raise ValueError("fv_updated set without fair_value in the same patch")
        # NOTE: `stop` must sit below `buy_zone[0]`, but a patch may set only one of them
        # (the other coming from the file already on disk), so that cross-field rule cannot
        # be checked here. It is checked AFTER the merge, against the full merged frontmatter
        # through PositionAdapter, in update_position() (Task 2, plan 08-07).
        return self

    def set_fields(self) -> dict[str, object]:
        """Only the keys the caller actually supplied -- defaults are not an edit."""
        return {k: getattr(self, k) for k in self.model_fields_set}


# ---------------------------------------------------------------------------
# Task 2: update_position -- CAS-guarded frontmatter patch with a narrative commit
# ---------------------------------------------------------------------------


class WriteResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    path: str
    committed: bool
    sha: str | None
    pushed: bool
    changed_fields: list[str]
    note: str | None
    new_cas_head: str | None  # so a caller can chain a second write without re-reading
    new_cas_blob: str | None


class ArtifactWriteResult(BaseModel):
    """PIPE-18's result shape. Deliberately NOT `WriteResult`: an analysis artifact has no CAS
    tokens to return (the path is fresh and date-stamped, so there is no prior content to
    protect -- 09-RESEARCH.md Pattern 3) and no `changed_fields` (the whole file is rewritten).
    Returning `WriteResult` with three permanently-null fields would invite a caller to chain a
    CAS write off tokens that mean nothing here."""

    model_config = ConfigDict(extra="forbid")

    ticker: str
    path: str
    agent_id: str
    committed: bool
    sha: str | None
    pushed: bool
    overwrote: bool          # True when a prior artifact existed at this path (PIPE-18 rerun)
    note: str | None
    citations_resolved: int  # R3 only; 0 for A-tier, which carries no citations by schema


class LessonsWriteResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    committed: bool
    sha: str | None
    pushed: bool
    graded_predictions: int
    floor: int
    active: int
    unpromoted: int
    superseded: int
    note: str | None
    new_cas_head: str | None
    new_cas_blob: str | None


def _lessons_subject(lessons: Sequence[Lesson]) -> str:
    def n(status: str) -> int:
        return sum(1 for x in lessons if x.status == status)

    return (
        f"policy(REFL-01): lessons.md -- {n('active')} active, {n('unpromoted')} unpromoted, "
        f"{n('superseded')} superseded"
    )


def _update_subject(ticker: str, fields: Sequence[str], reason: str) -> str:
    head = reason.strip().splitlines()[0][:100]
    # journal(STATE-02), not journal(JRNL-05): the artifact this commit changes is a position
    # thesis file (STATE-02), matching how brief(BRIEF-01) and ovr(OVR-01) name the requirement
    # the artifact serves, not the requirement that motivated the tool.
    return f"journal(STATE-02): {ticker} update {','.join(fields)} -- {head}"


def _merge_error(ticker: str, exc: ValidationError) -> ToolError:
    return ToolError(f"patch would produce an invalid position for {ticker}: {exc}")


def _cas_error_to_tool_error(exc: CASConflict) -> ToolError:
    return ToolError(
        f"CASConflict: {exc}; re-read with get_position and retry with the new "
        "cas_head/cas_blob; tokens are head-wide, so ANY commit on main (including the daily "
        "brief) invalidates them"
    )


@contextlib.contextmanager
def _map_backend_errors() -> Iterator[None]:
    """Map every backend exception to the ToolError a caller can act on (used for reads and the
    commit alike). ToolErrors raised inside pass through untouched."""
    try:
        yield
    except CASConflict as exc:
        raise _cas_error_to_tool_error(exc) from exc
    except JournalLockUnavailable as exc:
        raise ToolError(f"journal lock unavailable: {exc}") from exc
    except PushRolledBack as exc:
        raise ToolError(
            f"push to origin failed; the commit was rolled back and nothing landed -- retry: {exc}"
        ) from exc
    except (JournalDiverged, RollbackRefused) as exc:
        raise ToolError(str(exc)) from exc
    except BackendUnavailable as exc:
        raise ToolError(f"journal backend unavailable: {exc}") from exc
    except AmbiguousCommitOutcome as exc:
        raise ToolError(
            "commit outcome ambiguous -- inspect git log for the idem token before "
            f"retrying: {exc}"
        ) from exc
    except GraphQLCommitError as exc:
        raise ToolError(f"GitHub rejected the commit: {exc}") from exc
    except GitCommandError as exc:
        raise ToolError(f"git failed: {(exc.stderr or '').strip()[:300]}") from exc


def _read_at_tokens(
    backend: JournalBackend,
    rel_path: str,
    expected_head: str,
    expected_blob: str,
    *,
    tool: str,
) -> bytes:
    """Verify the caller's CAS tokens against the backend and return the file bytes AT that head.

    Never reads a working tree: every byte a write renders from comes from the verified head.
    """
    head, blob = backend.read_head(rel_path)
    if blob is None:
        raise ToolError(f"{rel_path} does not exist; {tool} does not create position files")
    eh, eb = expected_head.lower(), expected_blob.lower()
    if head != eh or blob != eb:
        raise CASConflict(f"{rel_path}: HEAD/blob moved -- expected {eh}/{eb}, now {head}/{blob}")
    data = backend.read_file(rel_path, at=eh)
    if data is None:
        raise ToolError(f"{rel_path} does not exist; {tool} does not create position files")
    return data


def _refuse_dirty(backend: JournalBackend, paths: list[str]) -> None:
    """D-10: a stdio write renders from HEAD, so it must never overwrite an uncommitted local
    edit of the same file."""
    if isinstance(backend, LocalCloneBackend):
        dirty = backend.dirty_paths(paths)
        if dirty:
            raise ToolError(
                f"{', '.join(dirty)} has uncommitted local edits; commit or stash them first "
                "-- journal tools write from HEAD and would overwrite them (D-10)"
            )


def _commit(
    backend: JournalBackend,
    changes: list[FileChange],
    *,
    expected_head: str,
    message: str,
) -> str | None:
    """The ONE doorway to backend.commit for the CAS tools; maps backend errors to ToolError."""
    _refuse_dirty(backend, [c.path for c in changes])
    with _map_backend_errors():
        return backend.commit(
            changes, expected_head=expected_head, message=message, restore_on_rollback=True
        )


# ---------------------------------------------------------------------------
# Task 3: append_event -- an append-only event log row (STATE-07, JRNL-06, INT-02)
# ---------------------------------------------------------------------------

EventType = Literal[
    "COVERAGE",  # already in use in positions/*.md
    "DELTA",  # blueprint §5.2's example
    "EARNINGS",  # blueprint §5.2's example
    "DECISION",  # a rated call was made (commit_decision writes this one, plan 08-08)
    "REVIEW",  # reviewed, thesis intact, nothing changed
    "CORPORATE_ACTION",
    "OVERRIDE",
    # D-06 / PIPE-12: R3 found a WEAKENED or BROKEN thesis but there is no D-tier to route to
    # (D1-D3 are M4 scope). The status change is PARKED here for human resolution rather than
    # acted on. Resolution is a later commit_decision() call on the same ticker -- there is no
    # explicit "resolved" flag, by D-07.
    "PENDING_DECISION",
]

_EVENT_SECTION = re.compile(r"^##\s+Event log\s*$", re.MULTILINE)
_NEXT_H2 = re.compile(r"^##\s+", re.MULTILINE)


def _render_event_row(
    day: dt.date, event_type: str, note: str, report_path: str | None
) -> str:
    """One markdown table row matching the four-column shape engine/checks/event_log.py parses.

    A pipe inside the note would split the cell and silently change the row's column count; a
    newline would break the line-based parser in event_rows() and make the row invisible to the
    STATE-07 append-only CI check. Both are neutralised here, not left to the caller.
    """
    cell = " ".join(note.split()).replace("|", r"\|")
    report = report_path if report_path else "—"
    return f"| {day.isoformat()} | {event_type} | {cell} | {report} |"


def _append_event_row(body: str, row: str) -> str:
    """Insert `row` at the end of the `## Event log` table, before the next `## ` heading.

    Raises ValueError when the section is absent -- a position file without an event log is a
    STATE-07 violation that must be fixed by hand, not papered over by inventing a section.
    Built by string slicing only, never by re-rendering the document, so every byte outside the
    insertion point survives untouched.
    """
    m = _EVENT_SECTION.search(body)
    if not m:
        raise ValueError("no '## Event log' section found in body")

    section_start = m.end()
    nxt = _NEXT_H2.search(body, section_start)
    section_end = nxt.start() if nxt else len(body)
    section = body[section_start:section_end]

    lines = section.splitlines(keepends=True)
    last_idx: int | None = None
    for i, line in enumerate(lines):
        if line.strip().startswith("|"):
            last_idx = i
    if last_idx is None:
        raise ValueError("'## Event log' section has no table rows to append after")

    insert_at = section_start + sum(len(line) for line in lines[: last_idx + 1])
    prefix = body[:insert_at]
    if not prefix.endswith("\n"):
        prefix += "\n"
    suffix = body[insert_at:]
    return prefix + row + "\n" + suffix


def _undetected_citations(
    backend: JournalBackend, lessons: Sequence[Lesson], head: str
) -> list[str]:
    """WR-01: every citation of a non-superseded lesson must be an instance the code detectors
    find at `head`, so counts and promotion cannot be forged with arbitrary real shas. Needs a
    local clone; backends without one skip the check (resolve_citation still ran)."""
    root = getattr(backend, "repo_root", None)
    if root is None:
        return []
    try:
        detected = {
            citation_key(i.citation)
            for cand in detect_all(gather_evidence(root, at=head))
            for i in cand.instances
        }
    except EvidenceUnverifiable as exc:
        return [str(exc)]
    return [
        f"{x.id}: citation {citation_key(c)} is not an instance detected at {head[:7]} (WR-01)"
        for x in lessons
        if x.status != "superseded"
        for c in x.citations
        if citation_key(c) not in detected
    ]


def _event_subject(ticker: str, event_type: str, day: dt.date, note: str) -> str:
    head = " ".join(note.split())[:100]
    return f"journal(STATE-07): {ticker} {event_type} on {day.isoformat()} -- {head}"


# ---------------------------------------------------------------------------
# Task 1: CommitDecisionParams and the in-memory transaction build (JRNL-04, D-12, D-14)
# ---------------------------------------------------------------------------


class CommitDecisionParams(BaseModel):
    """The only surface on which `rating` and `conviction` are declared (D-13/JRNL-05).

    D-14: `reason` is a mandatory free-text sentence, never a menu selection -- the same
    discipline scripts/record_override.py enforces for OVR-01. It becomes both the commit body
    and PredictionRow.note, so the reasoning behind a rated call is recoverable from git alone.
    """

    model_config = ConfigDict(extra="forbid")

    ticker: Ticker
    rating: Rating
    conviction: Annotated[int, Field(ge=1, le=5)]
    reason: Annotated[str, Field(min_length=1)]  # D-14
    horizon_days: Annotated[int, Field(ge=1)]
    ref_price: Annotated[float, Field(gt=0)]
    ref_price_source: Annotated[str, Field(min_length=1)]
    expected_head: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    expected_blob: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    made_at: dt.date | None = None  # None -> today (Jakarta)
    thesis_status: Literal["INTACT", "STRENGTHENED", "WEAKENED", "BROKEN"] | None = None
    fair_value: Price | None = None
    fv_method: str | None = None
    stop: Price | None = None
    targets: list[Price] | None = None
    event_note: str | None = None  # defaults to `reason` for the event row

    @model_validator(mode="after")
    def _coherent(self) -> CommitDecisionParams:
        if not self.reason.strip():
            raise ValueError("reason must not be blank (D-14: a real sentence, not whitespace)")
        if self.targets is not None and self.targets != sorted(self.targets):
            raise ValueError("targets must be ascending")
        if self.fv_method is not None and self.fair_value is None:
            raise ValueError("fv_method set without fair_value")
        return self


class DecisionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    prediction_id: UUID
    old_rating: str
    old_conviction: int
    new_rating: str
    new_conviction: int
    thesis_hash: str  # D-12: the PRE-edit blob
    thesis_hash_commit: str  # D-12: the PRE-edit HEAD
    matures_at: dt.date
    committed: bool
    sha: str | None
    pushed: bool
    note: str | None
    warnings: list[str]  # e.g. an already-open prediction on this ticker
    new_cas_head: str | None
    new_cas_blob: str | None


class _Transaction(NamedTuple):
    row: PredictionRow
    thesis_bytes: bytes
    ledger_bytes: bytes
    warnings: list[str]
    old_rating: str
    old_conviction: int
    rel_path: str


def _build_transaction(backend: JournalBackend, params: CommitDecisionParams) -> _Transaction:
    """Compute EVERYTHING before a single byte is committed. JRNL-12's atomicity starts here.

    Reads the thesis and the ledger AT the caller's CAS head (never a working tree), renders both
    new files in memory, and returns them. Raises before returning if anything is invalid, which
    is what makes "or neither" structural: backend.commit is not even called until this succeeds.

    D-12: thesis_hash / thesis_hash_commit are the verified head/blob, BEFORE any edit. They record
    the thesis this decision was made AGAINST, not the thesis this decision produces.
    """
    rel_path = validate_repo_path(f"positions/{params.ticker}.md")
    base = _read_at_tokens(
        backend, rel_path, params.expected_head, params.expected_blob, tool="commit_decision"
    )

    # D-12: the tokens were just verified equal to the backend's head/blob.
    thesis_hash_commit = params.expected_head.lower()
    thesis_hash = params.expected_blob.lower()

    post = parse_thesis_bytes(base)
    current = dict(post.metadata)
    for field in ("rating", "conviction", "security_id"):
        if field not in current:
            raise ToolError(
                f"{rel_path} is missing required field {field!r}; cannot commit a decision"
            )
    old_rating = str(current["rating"])
    old_conviction = int(str(current["conviction"]))
    security_id = UUID(str(current["security_id"]))

    if current.get("status") != "HOLDING":
        raise ToolError(
            f"{params.ticker} is not HOLDING (status={current.get('status')!r}); a rated call "
            "on a position that is not held is incoherent (blueprint 5.2b)"
        )

    made_at = params.made_at or dt.datetime.now(JAKARTA_TZ).date()
    recorded_at = dt.datetime.now(JAKARTA_TZ).date()
    matures_at = made_at + dt.timedelta(days=params.horizon_days)
    backdated = made_at < recorded_at

    merged: dict[str, object] = dict(current)
    merged["rating"] = params.rating
    merged["conviction"] = params.conviction
    merged["last_reviewed"] = made_at
    if params.thesis_status is not None:
        merged["thesis_status"] = params.thesis_status
    if params.fair_value is not None:
        merged["fair_value"] = params.fair_value
        merged["fv_updated"] = made_at
    if params.fv_method is not None:
        merged["fv_method"] = params.fv_method
    if params.stop is not None:
        merged["stop"] = params.stop
    if params.targets is not None:
        merged["targets"] = params.targets

    try:
        PositionAdapter.validate_python(merged)
    except ValidationError as exc:
        raise _merge_error(params.ticker, exc) from exc

    row = PredictionRow(
        schema_version=1,
        id=uuid4(),
        ticker=params.ticker,
        security_id=security_id,
        made_at=made_at,
        rating=params.rating,
        conviction=params.conviction,
        horizon_days=params.horizon_days,
        ref_price=params.ref_price,
        fair_value=params.fair_value,
        stop=params.stop,
        targets=params.targets or [],
        thesis_hash=thesis_hash,
        matures_at=matures_at,
        recorded_at=recorded_at,
        backdated=backdated,
        thesis_hash_commit=thesis_hash_commit,
        ref_price_source=params.ref_price_source,
        note=params.reason,
    )

    event_row = _render_event_row(
        made_at, "DECISION", params.event_note or params.reason, None
    )

    for key, value in merged.items():
        if post.metadata.get(key) != value:
            post.metadata[key] = value
    try:
        post.content = _append_event_row(post.content, event_row)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    thesis_bytes = render_thesis_bytes(post)

    ledger_path = "ledger/predictions.jsonl"
    existing = (backend.read_file(ledger_path, at=params.expected_head.lower()) or b"").decode(
        "utf-8"
    )
    warnings: list[str] = []
    try:
        existing_rows = parse_predictions(existing, source=ledger_path)
        ledger_bytes = render_appended_prediction(existing, row, source=ledger_path).encode(
            "utf-8"
        )
    except (LedgerFormatError, ValueError) as exc:
        raise ToolError(f"{ledger_path} cannot accept a new row: {exc}") from exc
    existing_open = open_predictions(existing_rows, ticker=params.ticker)
    if existing_open:
        ids = ", ".join(str(p.id) for p in existing_open)
        warnings.append(
            f"{len(existing_open)} open prediction(s) already exist for {params.ticker} "
            f"(ids: {ids}); this decision stacks on top of them"
        )
    if params.rating == old_rating and params.conviction == old_conviction:
        warnings.append(
            "rating and conviction are unchanged; this records a new prediction row against "
            "an unchanged call"
        )

    return _Transaction(
        row=row,
        thesis_bytes=thesis_bytes,
        ledger_bytes=ledger_bytes,
        warnings=warnings,
        old_rating=old_rating,
        old_conviction=old_conviction,
        rel_path=rel_path,
    )


# ---------------------------------------------------------------------------
# Task 2: commit_decision -- one commit or none, with a narrative message
# (JRNL-04, JRNL-06, INT-02)
# ---------------------------------------------------------------------------


def _decision_subject(
    ticker: str, old_rating: str, old_conv: int, new_rating: str, new_conv: int, reason: str
) -> str:
    """D-15/JRNL-06. `prefix(REQ-ID): subject` -- the same shape as brief(BRIEF-01) and
    ovr(OVR-01), so `git log --grep='journal(JRNL-04)'` returns every rated call ever made.
    The subject alone reads as the narrative: what changed, in which direction, and why.
    """
    head = " ".join(reason.split())[:100]
    return (
        f"journal(JRNL-04): {ticker} {old_rating} conv{old_conv} -> "
        f"{new_rating} conv{new_conv} -- {head}"
    )


def _decision_body(params: CommitDecisionParams, row: PredictionRow) -> str:
    """Full reason text, then git trailers making the ledger row findable from `git log` alone
    -- the "never lose the reasoning" property this repo exists for."""
    return (
        f"{params.reason}\n\n"
        f"Prediction-Id: {row.id}\n"
        f"Thesis-Hash: {row.thesis_hash}\n"
        f"Thesis-Hash-Commit: {row.thesis_hash_commit}\n"
        f"Matures-At: {row.matures_at.isoformat()}\n"
        "Journal-Tool: commit_decision\n"
    )


# ---------------------------------------------------------------------------
# Task 2: write_analysis_artifact -- the only write path for analysis/**  (PIPE-17/PIPE-18)
# ---------------------------------------------------------------------------


def _artifact_subject(artifact: AnalysisArtifact) -> str:
    # journal(PIPE-18), matching how _update_subject names the requirement the ARTIFACT serves.
    return (
        f"journal(PIPE-18): {artifact.ticker} {artifact.agent_id} analysis "
        f"{artifact.date.isoformat()}"
    )


def register(mcp: FastMCP) -> None:
    @mcp.tool
    def update_position(
        ticker: Ticker,
        patch: UpdatePositionPatch,
        reason: Annotated[str, Field(min_length=1)],
        expected_head: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")],
        expected_blob: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")],
    ) -> Envelope[WriteResult]:
        """Patch a holding's frontmatter -- everything except rating/conviction (JRNL-05) --
        through one CAS-guarded doorway (JRNL-02/03). `expected_head`/`expected_blob` must be
        the tokens `get_position` returned for this ticker; a stale pair refuses rather than
        silently overwriting a concurrent edit (T-08-03), and the caller must re-read and retry
        rather than have this tool blindly reapply a patch composed against content that has
        since moved. Renders from the content at the caller's head and lands ONE commit carrying
        an idempotency token (JRNL-11). Produces a one-line git diff per changed field (STATE-05)
        and a narrative commit naming the ticker, what changed, and why (JRNL-06)."""
        idem = new_idem_token()
        backend = get_backend()
        assert_journal_writable(backend)

        rel_path = validate_repo_path(f"positions/{ticker}.md")
        with _map_backend_errors():
            base = _read_at_tokens(
                backend, rel_path, expected_head, expected_blob, tool="update_position"
            )
        post = parse_thesis_bytes(base)

        # One gate: the CAS guarantee now lives in backend.commit's head check, so there is no
        # working-tree lock window between a "fast-fail" and a "real" validation.
        merged = dict(post.metadata) | patch.set_fields()
        try:
            PositionAdapter.validate_python(merged)
        except ValidationError as exc:
            raise _merge_error(ticker, exc) from exc
        for key, value in patch.set_fields().items():
            post.metadata[key] = value
        new = render_thesis_bytes(post)

        changed_fields = sorted(patch.set_fields())
        no_change = Envelope(
            as_of=dt.date.today(),
            source=SRC_COMMIT,
            data=WriteResult(
                ticker=ticker,
                path=rel_path,
                committed=False,
                sha=None,
                pushed=False,
                changed_fields=changed_fields,
                note="no_change: the patch resolved to the existing values",
                new_cas_head=None,
                new_cas_blob=None,
            ),
        )
        if new == base:
            return no_change

        subject = _update_subject(ticker, changed_fields, reason)
        body = f"{reason}\n\nJournal-Tool: update_position\n"
        sha = _commit(
            backend,
            [FileChange(rel_path, new)],
            expected_head=expected_head,
            message=build_message(subject, body, idem),
        )
        if sha is None:
            return no_change

        return Envelope(
            as_of=dt.date.today(),
            source=SRC_COMMIT,
            data=WriteResult(
                ticker=ticker,
                path=rel_path,
                committed=True,
                sha=sha,
                pushed=True,
                changed_fields=changed_fields,
                note=None,
                new_cas_head=backend.last_commit_oid,
                new_cas_blob=git_blob_sha(new),
            ),
        )

    @mcp.tool
    def append_event(
        ticker: Ticker,
        date: dt.date,
        event_type: EventType,
        note: Annotated[str, Field(min_length=1)],
        expected_head: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")],
        expected_blob: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")],
        report_path: Annotated[str, Field(pattern=r"^reports/[A-Za-z0-9/._-]+\.md$")]
        | None = None,
    ) -> Envelope[WriteResult]:
        """Append one row to the end of a holding's `## Event log` table (STATE-07) -- never
        touches frontmatter. `report_path`, if supplied, is a DISPLAY VALUE ONLY: nothing
        dereferences it, and its pattern constrains it to a markdown path under reports/ so a
        caller-supplied string cannot escape into a traversal (T-08-02). Same CAS discipline as
        update_position: a stale read refuses rather than overwriting a concurrent edit."""
        idem = new_idem_token()
        backend = get_backend()
        assert_journal_writable(backend)

        rel_path = validate_repo_path(f"positions/{ticker}.md")
        with _map_backend_errors():
            base = _read_at_tokens(
                backend, rel_path, expected_head, expected_blob, tool="append_event"
            )
        row = _render_event_row(date, event_type, note, report_path)
        post = parse_thesis_bytes(base)
        try:
            post.content = _append_event_row(post.content, row)
        except ValueError as exc:
            raise ToolError(str(exc)) from exc
        new = render_thesis_bytes(post)

        subject = _event_subject(ticker, event_type, date, note)
        body = f"{note}\n\nJournal-Tool: append_event\n"
        sha = _commit(
            backend,
            [FileChange(rel_path, new)],
            expected_head=expected_head,
            message=build_message(subject, body, idem),
        )
        if sha is None:
            return Envelope(
                as_of=dt.date.today(),
                source=SRC_COMMIT,
                data=WriteResult(
                    ticker=ticker,
                    path=rel_path,
                    committed=False,
                    sha=None,
                    pushed=False,
                    changed_fields=["event_log"],
                    note="no_change: the event row already present",
                    new_cas_head=None,
                    new_cas_blob=None,
                ),
            )

        return Envelope(
            as_of=dt.date.today(),
            source=SRC_COMMIT,
            data=WriteResult(
                ticker=ticker,
                path=rel_path,
                committed=True,
                sha=sha,
                pushed=True,
                changed_fields=["event_log"],
                note=None,
                new_cas_head=backend.last_commit_oid,
                new_cas_blob=git_blob_sha(new),
            ),
        )

    @mcp.tool
    def write_analysis_artifact(artifact: AnalysisArtifact) -> Envelope[ArtifactWriteResult]:
        """The only write path for analysis/<ticker>/<date>/<agent>.md (PIPE-17/PIPE-18).

        The parameter model IS the gate. `AnalysisArtifact._hard_rules` refuses rating or
        valuation vocabulary from an A-tier agent (PIPE-05), an empty data-gaps list (PIPE-07),
        a finding with no as-of date (PIPE-06), and an R3 artifact without a thesis status
        (PIPE-11), without a non-empty disconfirming-evidence section (PIPE-10) or without
        citations (PIPE-08) -- so those are properties of the type, not runtime branches, in the
        same way UpdatePositionPatch makes JRNL-05 a property of the type.

        For R3 this tool additionally RESOLVES every citation against the sibling A-tier
        artifacts already on disk (PIPE-09): a citation naming a real finding but asserting a
        different number is refused, which presence-only checking would pass.

        Unlike update_position/append_event/commit_decision this tool takes no CAS tokens. The
        path is fresh, date-stamped and agent-scoped, so there is no concurrent edit to protect
        and PIPE-18 explicitly wants overwrite-on-rerun rather than conflict-on-rerun
        (09-RESEARCH.md Pattern 3). It therefore retries on CASConflict (up to
        `journal_cas_max_attempts`, same idempotency token): a fresh date-stamped path has no
        content dependency on the head that moved. R3 citations resolve against sibling
        artifacts read at the same head the commit is based on; uncommitted siblings are
        invisible (D-10).

        No `report_path` or other free-form path parameter is accepted: the path is derived
        entirely from validated `AnalysisArtifact` fields, and there is no second, path-flexible
        write tool (`write_report`) -- RUNBOOK's Phase-8 known-limits list named both as Phase-9
        work, but the one other Phase-9 report (`reports/miscalibration/YYYY-MM.md`) is pure
        Python aggregation through the journal backend directly (plan 09-05), with no LLM caller to
        justify a second stdio surface.
        """
        idem = new_idem_token()
        backend = get_backend()
        assert_journal_writable(backend)

        rel_path = validate_repo_path(
            artifact_rel_path(
                ticker=artifact.ticker, date=artifact.date, agent_id=artifact.agent_id
            )
        )
        rel_dir = rel_path.rsplit("/", 1)[0]
        new = render_artifact(artifact).encode("utf-8")
        attempts = get_settings().journal_cas_max_attempts
        message = build_message(
            _artifact_subject(artifact), "Journal-Tool: write_analysis_artifact\n", idem
        )

        def _result(
            *, committed: bool, sha: str | None, overwrote: bool, note: str | None, cites: int
        ) -> Envelope[ArtifactWriteResult]:
            return Envelope(
                as_of=artifact.date,
                source=SRC_COMMIT,
                data=ArtifactWriteResult(
                    ticker=artifact.ticker,
                    path=rel_path,
                    agent_id=artifact.agent_id,
                    committed=committed,
                    sha=sha,
                    pushed=committed,
                    overwrote=overwrote,
                    note=note,
                    citations_resolved=cites,
                ),
            )

        for attempt in range(1, attempts + 1):
            with _map_backend_errors():
                head, blob = backend.read_head(rel_path)
                existing = backend.read_file(rel_path, at=head) if blob is not None else None
                siblings: dict[str, AnalysisArtifact] = {}
                if artifact.agent_id == "R3":
                    names = backend.list_dir(rel_dir, at=head) or []
                    sibling_paths = [
                        f"{rel_dir}/{n}"
                        for n in sorted(names)
                        if n.endswith(".md") and n != "r3.md"
                    ]
                    contents = backend.read_files(sibling_paths, at=head) if sibling_paths else {}
                    for sibling_path, raw in contents.items():
                        if raw is None:
                            continue
                        try:
                            parsed = parse_artifact(raw.decode("utf-8"))
                        except (ValueError, ValidationError) as exc:
                            raise ToolError(
                                f"sibling artifact {sibling_path.rsplit('/', 1)[1]} is "
                                f"unparseable and cannot be cited against: {exc}"
                            ) from exc
                        siblings[parsed.agent_id] = parsed

            overwrote = existing is not None
            citations_resolved = 0
            if artifact.agent_id == "R3":
                verdict = verify_synthesis(artifact, artifacts=siblings)
                if not verdict.ok:
                    raise ToolError("synthesis refused -- " + "; ".join(verdict.problems))
                citations_resolved = len(verdict.citation_report.results)
            else:
                assert artifact.agent_id in ANALYST_IDS  # schema-guaranteed; A-tier carries no
                # citations at all (engine/schema/analysis_artifact.py forbids them on A-tier).

            no_change = _result(
                committed=False,
                sha=None,
                overwrote=overwrote,
                note="no_change: the artifact is byte-identical to what is on disk",
                cites=citations_resolved,
            )
            if existing == new:
                return no_change

            _refuse_dirty(backend, [rel_path])
            try:
                with _map_backend_errors():
                    # restore_on_rollback: a failed stdio push must not leave the file written.
                    sha = backend.commit(
                        [FileChange(rel_path, new)],
                        expected_head=head,
                        message=message,
                        restore_on_rollback=True,
                    )
            except ToolError as exc:
                # A CASConflict means this attempt never landed, so a retry with the SAME idem
                # token is safe: the path is fresh and date-stamped, so the content does not
                # depend on the head that moved (16-RESEARCH Pattern 3).
                if isinstance(exc.__cause__, CASConflict) and attempt < attempts:
                    continue
                raise
            if sha is None:
                return no_change
            return _result(
                committed=True, sha=sha, overwrote=overwrote, note=None, cites=citations_resolved
            )
        raise ToolError(  # pragma: no cover - the loop always returns or raises
            f"CASConflict: {rel_path} could not be committed after {attempts} attempts"
        )

    @mcp.tool
    def commit_decision(params: CommitDecisionParams) -> Envelope[DecisionResult]:
        """The ONLY way a rating or conviction changes (JRNL-04/JRNL-05, INT-02).

        Writes the thesis frontmatter, an event-log DECISION row and a prediction-ledger row as
        ONE JournalBackend.commit with both FileChanges (JRNL-12): one GraphQL mutation or one
        git commit, or nothing. "Or neither" is structural: every byte is rendered in memory
        from the content at the caller's CAS head (_build_transaction) before commit is called,
        and no working tree is mutated beforehand, so there is nothing to restore on failure."""
        idem = new_idem_token()
        backend = get_backend()
        assert_journal_writable(backend)

        with _map_backend_errors():
            tx = _build_transaction(backend, params)

        subject = _decision_subject(
            params.ticker, tx.old_rating, tx.old_conviction, params.rating, params.conviction,
            params.reason,
        )
        body = _decision_body(params, tx.row)
        sha = _commit(
            backend,
            [
                FileChange(tx.rel_path, tx.thesis_bytes),
                FileChange("ledger/predictions.jsonl", tx.ledger_bytes),
            ],
            expected_head=params.expected_head,
            message=build_message(subject, body, idem),
        )
        if sha is None:
            # Not a no-op: the ledger append always changes the ledger, so an empty staged
            # diff means the write silently did nothing. That is an anomaly, not a success.
            raise ToolError(
                "commit_decision produced an empty staged diff -- the ledger append always "
                "changes something, so this indicates the write silently did nothing"
            )

        row = tx.row
        return Envelope(
            as_of=row.made_at,
            source=SRC_COMMIT,
            data=DecisionResult(
                ticker=params.ticker,
                prediction_id=row.id,
                old_rating=tx.old_rating,
                old_conviction=tx.old_conviction,
                new_rating=params.rating,
                new_conviction=params.conviction,
                thesis_hash=row.thesis_hash,
                thesis_hash_commit=row.thesis_hash_commit,
                matures_at=row.matures_at,
                committed=True,
                sha=sha,
                pushed=True,
                note=None,
                warnings=tx.warnings,
                new_cas_head=backend.last_commit_oid,
                new_cas_blob=git_blob_sha(tx.thesis_bytes),
            ),
        )

    @mcp.tool
    def write_lessons(
        lessons: list[Lesson],
        evidence_through: dt.date | None,
        expected_head: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")],
        expected_blob: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")],
    ) -> Envelope[LessonsWriteResult]:
        """REFL-01 / D-03 / R-02 -- the only writer of policy/lessons.md. The caller supplies
        prose and the code-built drafts; this tool re-derives the floor, banned terms, ledger
        count and overrides at the verified head, resolves every citation, and refuses any
        disagreement. The path is fixed, never caller-supplied (T-08-02)."""
        idem = new_idem_token()
        backend = get_backend()
        assert_journal_writable(backend)

        rel_path = validate_repo_path(LESSONS_REL_PATH)
        with _map_backend_errors():
            base = _read_at_tokens(
                backend, rel_path, expected_head, expected_blob, tool="write_lessons"
            )

            def _required(path: str) -> str:
                data = backend.read_file(path, at=expected_head)
                if data is None:
                    raise ToolError(f"{path} does not exist at {expected_head[:7]}")
                return data.decode("utf-8")

            def _optional(path: str) -> str:
                data = backend.read_file(path, at=expected_head)
                return "" if data is None else data.decode("utf-8")

            ips_text = _required("policy/IPS.md")
            banned_text = _required("policy/lessons_banned_terms.yml")
            predictions_text = _optional("ledger/predictions.jsonl")
            overrides_text = _optional("ledger/overrides.jsonl")

        try:
            existing = parse_lessons(base.decode("utf-8")).lessons
            floor = parse_lesson_floor(ips_text, source="policy/IPS.md")
            banned = parse_banned_terms(banned_text, source="policy/lessons_banned_terms.yml")
            graded = graded_count(
                parse_predictions(predictions_text, source="ledger/predictions.jsonl")
            )
            overrides = parse_override_rows(overrides_text, source="ledger/overrides.jsonl")
        except (LessonsFormatError, LessonPolicyError, LedgerFormatError) as exc:
            raise ToolError(str(exc)) from exc

        if evidence_through is not None and evidence_through > dt.datetime.now(JAKARTA_TZ).date():
            raise ToolError("evidence_through is in the future")
        latest = max((c.date for x in lessons for c in x.citations), default=None)
        if evidence_through is not None and latest is not None and evidence_through < latest:
            raise ToolError(f"evidence_through {evidence_through} precedes cited evidence {latest}")

        with _map_backend_errors():
            errors = check_lessons_update(
                existing,
                lessons,
                floor=floor,
                banned=banned,
                resolve=lambda c: resolve_citation(
                    c, backend=backend, head=expected_head, overrides=overrides
                ),
            )
        if not errors:
            errors = _undetected_citations(backend, lessons, expected_head)
        if errors:
            raise ToolError("write_lessons refused: " + "; ".join(errors))

        new = render_lessons(lessons, graded_predictions=graded, evidence_through=evidence_through)
        sha = _commit(
            backend,
            [FileChange(rel_path, new)],
            expected_head=expected_head,
            message=build_message(
                _lessons_subject(lessons), "Journal-Tool: write_lessons\n", idem
            ),
        )

        def _count(status: str) -> int:
            return sum(1 for x in lessons if x.status == status)

        committed = sha is not None
        return Envelope(
            as_of=dt.date.today(),
            source=SRC_COMMIT,
            data=LessonsWriteResult(
                path=rel_path,
                committed=committed,
                sha=sha,
                pushed=committed,
                graded_predictions=graded,
                floor=floor,
                active=_count("active"),
                unpromoted=_count("unpromoted"),
                superseded=_count("superseded"),
                note=None if committed else "no_change: lessons.md already matches",
                new_cas_head=backend.last_commit_oid if committed else None,
                new_cas_blob=git_blob_sha(new) if committed else None,
            ),
        )
