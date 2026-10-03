"""mcp_servers/idx_journal/tools/reads.py -- JRNL-01, INT-01 read tools.

Seven read tools over git-backed state: a holding's stored thesis (with the CAS tokens a later
write must present, JRNL-02/03), the IPS limits and conviction scale by name, open predictions,
prior analysis artifacts, and the journal's own health.

Phase 16 (D-01/D-03): every read goes through `JournalBackend` (`get_backend()`) at ONE head
snapshot, so the same code path serves stdio (LocalCloneBackend) and Cloud Run (GraphQLBackend).
There is no repo-root constant, no git process calls and no filesystem path here. Stdio reads are
at HEAD (D-10): an uncommitted working-tree file is invisible by design. `get_position` uses
`read_head` (fetch and fast-forward under stdio) so the CAS tokens it returns are commit-able.
`read_policy` reads policy at HEAD through the backend and never the policy/ copy baked into
the image.

Paths come from the `^[A-Z]{4}$`-constrained `Ticker` type or a literal directory name and are
re-checked with `validate_repo_path` (T-08-02). `read_policy`'s `PolicyName` Literal maps
through the fixed `_POLICY_PATHS` dict, so there is no traversal surface there at all (T-08-20).

No write calls (T-08-14): writes live in `tools/writes.py`.
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from engine.journal.backend import BackendUnavailable, JournalBackend, JournalDiverged
from engine.journal.cas import CASConflict
from engine.journal.frontmatter_io import parse_thesis_bytes
from engine.journal.paths import validate_repo_path
from engine.ledger.store import (
    LedgerFormatError,
    open_predictions,
    parse_conviction_scale,
    parse_predictions,
)
from engine.reflection.loaders import LessonPolicyError, parse_lesson_floor
from engine.reflection.render import (
    LESSONS_REL_PATH,
    LessonsFormatError,
    banner_sentence,
    parse_lessons,
)
from engine.reflection.select import select_active
from engine.schema.position import PositionAdapter
from engine.schema.prediction import PredictionRow
from engine.schema.watchlist import WatchlistAdapter
from mcp_servers.envelope import (
    SRC_ANALYSIS,
    SRC_FRONTMATTER,
    SRC_HEALTH,
    SRC_LEDGER,
    SRC_POLICY,
    Envelope,
    Ticker,
)
from mcp_servers.idx_journal.backends import get_backend
from mcp_servers.idx_journal.health import JournalHealth, check_journal_backend

PositionStatus = Literal["HOLDING", "SOLD"]
WatchlistStatus = Literal["WATCHLIST", "REJECTED"]
PolicyName = Literal[
    "IPS", "conviction-scale", "conviction-scale-yml", "lessons",
    "report-conventions", "muted-triggers",
    "auto-rejection-regimes",
]

# The caller never supplies a path fragment: `read_policy`'s Literal name maps through this
# fixed dict of relative paths only (T-08-20).
_POLICY_PATHS: dict[str, str] = {
    "IPS": "policy/IPS.md",
    "conviction-scale": "policy/conviction-scale.md",
    "conviction-scale-yml": "policy/conviction-scale.yml",
    "lessons": "policy/lessons.md",
    "report-conventions": "policy/report-conventions.md",
    "muted-triggers": "policy/muted_triggers.yml",
    "auto-rejection-regimes": "policy/auto_rejection_regimes.yml",
}
_CONVICTION_SCALE_NAMES = ("conviction-scale", "conviction-scale-yml")


# ---------------------------------------------------------------------------
# Payload models
# ---------------------------------------------------------------------------


class PositionDoc(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    path: str
    frontmatter: dict[str, object]
    body: str
    schema_valid: bool
    schema_error: str | None
    cas_head: str
    cas_blob: str


class PositionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    name: str
    sector: str
    status: str
    rating: str | None
    conviction: int | None
    thesis_status: str | None
    current_weight_pct: float | None
    last_reviewed: dt.date | None
    schema_valid: bool


class WatchlistSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    name: str
    sector: str
    status: str
    conviction: int | None
    watch_priority: str | None
    last_reviewed: dt.date | None
    schema_valid: bool


class PolicyDoc(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    path: str
    text: str
    parsed: dict[str, object] | None


class ArtifactDoc(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_id: str
    path: str
    text: str


class ArtifactSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str
    date: dt.date
    directory: str
    directory_exists: bool
    artifacts: list[ArtifactDoc]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _rel(path: str) -> str:
    """Validate a repo-relative path (T-08-02); keep the pre-Phase-16 error message."""
    try:
        return validate_repo_path(path)
    except ValueError as exc:
        raise ToolError(f"path escapes repository root: {path}") from exc


def _unavailable(exc: BackendUnavailable) -> ToolError:
    return ToolError(f"journal backend unavailable: {exc}")


LESSONS_NOTE = (
    "Process-conformance reminders drawn from git history. They are never evidence: do not "
    "list a lesson in citations and do not let one change a thesis_status on its own."
)


class InjectedLesson(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    observation: str
    hypothesis: str
    instance_count: int
    last_seen: dt.date


class LessonsDoc(BaseModel):
    model_config = ConfigDict(extra="forbid")

    banner: str
    graded_predictions: int
    floor: int
    lessons: list[InjectedLesson]
    omitted: int
    note: str


def _opt_str(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _opt_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _opt_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _read_md_dir(backend: JournalBackend, dir_name: str) -> list[tuple[str, bytes]]:
    """(name, bytes) for every *.md directly under `dir_name` at one head snapshot, name-sorted.
    A missing directory yields []."""
    head = backend.head()
    names = backend.list_dir(_rel(dir_name), at=head) or []
    md = sorted(n for n in names if n.endswith(".md"))
    contents = backend.read_files([f"{dir_name}/{n}" for n in md], at=head)
    out: list[tuple[str, bytes]] = []
    for n in md:
        raw = contents.get(f"{dir_name}/{n}")
        if raw is not None:
            out.append((n, raw))
    return out


def register(mcp: FastMCP) -> None:
    @mcp.tool
    def get_position(ticker: Ticker) -> Envelope[PositionDoc]:
        """A holding's stored thesis -- frontmatter and body -- plus the CAS tokens (JRNL-02/
        JRNL-03) a later write must present unchanged. A ticker with no positions/<T>.md file
        at HEAD returns the explicit gap envelope, not an exception. A file whose frontmatter
        fails `PositionAdapter` still returns the raw frontmatter with `schema_valid: false`
        and the validation error text -- a broken thesis file must be readable so it can be
        fixed, not invisible (T-08-22)."""
        rel_path = _rel(f"positions/{ticker}.md")
        try:
            backend = get_backend()
            try:
                head, blob = backend.read_head(rel_path)
            except (JournalDiverged, CASConflict) as exc:
                raise ToolError(str(exc)) from exc
            if blob is None:
                return Envelope(as_of=None, source=SRC_FRONTMATTER, data=None)
            data = backend.read_file(rel_path, at=head)
        except BackendUnavailable as exc:
            raise _unavailable(exc) from exc
        if data is None:
            return Envelope(as_of=None, source=SRC_FRONTMATTER, data=None)

        post = parse_thesis_bytes(data)
        frontmatter = dict(post.metadata)

        schema_valid = True
        schema_error: str | None = None
        try:
            PositionAdapter.validate_python(frontmatter)
        except ValidationError as exc:
            schema_valid = False
            schema_error = str(exc)

        last_reviewed = frontmatter.get("last_reviewed")
        as_of = last_reviewed if isinstance(last_reviewed, dt.date) else dt.date.today()

        return Envelope(
            as_of=as_of,
            source=SRC_FRONTMATTER,
            data=PositionDoc(
                ticker=ticker,
                path=rel_path,
                frontmatter=frontmatter,
                body=post.content,
                schema_valid=schema_valid,
                schema_error=schema_error,
                cas_head=head,
                cas_blob=blob,
            ),
        )

    @mcp.tool
    def list_positions(
        status: PositionStatus | None = None,
    ) -> Envelope[list[PositionSummary]]:
        """Every positions/*.md summary at HEAD, optionally filtered to one `status`. An empty
        list means the directory was read and held nothing. as_of is today's date because that
        is when the emptiness was observed. data=None would mean the directory itself is
        missing, which is a different fact."""
        try:
            backend = get_backend()
            contents = _read_md_dir(backend, "positions")
        except BackendUnavailable as exc:
            raise _unavailable(exc) from exc

        summaries: list[PositionSummary] = []
        for name, raw in contents:
            post = parse_thesis_bytes(raw)
            frontmatter = dict(post.metadata)
            file_status = frontmatter.get("status")
            if status is not None and file_status != status:
                continue

            try:
                PositionAdapter.validate_python(frontmatter)
                schema_valid = True
            except ValidationError:
                schema_valid = False

            last_reviewed = frontmatter.get("last_reviewed")
            weight = frontmatter.get("current_weight_pct")
            summaries.append(
                PositionSummary(
                    ticker=str(frontmatter.get("ticker", name[:-3])),
                    name=str(frontmatter.get("name", "")),
                    sector=str(frontmatter.get("sector", "")),
                    status=str(file_status or ""),
                    rating=_opt_str(frontmatter.get("rating")),
                    conviction=_opt_int(frontmatter.get("conviction")),
                    thesis_status=_opt_str(frontmatter.get("thesis_status")),
                    current_weight_pct=_opt_float(weight),
                    last_reviewed=(
                        last_reviewed if isinstance(last_reviewed, dt.date) else None
                    ),
                    schema_valid=schema_valid,
                )
            )

        as_of = (
            max((s.last_reviewed for s in summaries if s.last_reviewed is not None), default=None)
            or dt.date.today()
        )
        return Envelope(as_of=as_of, source=SRC_FRONTMATTER, data=summaries)

    @mcp.tool
    def list_watchlist(
        status: WatchlistStatus | None = None,
    ) -> Envelope[list[WatchlistSummary]]:
        """Every watchlist/*.md summary at HEAD, optionally filtered to one `status`. An empty
        list means the directory was read and held nothing. as_of is today's date because that
        is when the emptiness was observed. data=None would mean the directory itself is
        missing, which is a different fact."""
        try:
            backend = get_backend()
            contents = _read_md_dir(backend, "watchlist")
        except BackendUnavailable as exc:
            raise _unavailable(exc) from exc

        summaries: list[WatchlistSummary] = []
        for name, raw in contents:
            post = parse_thesis_bytes(raw)
            frontmatter = dict(post.metadata)
            file_status = frontmatter.get("status")
            if status is not None and file_status != status:
                continue

            try:
                WatchlistAdapter.validate_python(frontmatter)
                schema_valid = True
            except ValidationError:
                schema_valid = False

            last_reviewed = frontmatter.get("last_reviewed")
            summaries.append(
                WatchlistSummary(
                    ticker=str(frontmatter.get("ticker", name[:-3])),
                    name=str(frontmatter.get("name", "")),
                    sector=str(frontmatter.get("sector", "")),
                    status=str(file_status or ""),
                    conviction=_opt_int(frontmatter.get("conviction")),
                    watch_priority=_opt_str(frontmatter.get("watch_priority")),
                    last_reviewed=(
                        last_reviewed if isinstance(last_reviewed, dt.date) else None
                    ),
                    schema_valid=schema_valid,
                )
            )

        as_of = (
            max((s.last_reviewed for s in summaries if s.last_reviewed is not None), default=None)
            or dt.date.today()
        )
        return Envelope(as_of=as_of, source=SRC_FRONTMATTER, data=summaries)

    @mcp.tool
    def read_policy(name: PolicyName) -> Envelope[PolicyDoc]:
        """The full text of a named policy document at HEAD, read through the journal backend
        -- never the policy/ directory baked into the image (T-16-42). `name` is an enumerated
        Literal mapped through a fixed path dict -- the caller never supplies a path fragment,
        so there is no traversal surface at all (T-08-20). `conviction-scale`/
        `conviction-scale-yml` additionally return the parsed `uncalibrated_until_graded`
        threshold and the conviction->probability map, parsed by
        `engine.ledger.store.parse_conviction_scale` -- the single canonical parser (D-13)."""
        rel_path = _rel(_POLICY_PATHS[name])
        try:
            backend = get_backend()
            head = backend.head()
            data = backend.read_file(rel_path, at=head)
            if data is None:
                raise ToolError(f"{rel_path} does not exist at HEAD {head[:7]}")
            text = data.decode("utf-8")

            parsed: dict[str, object] | None = None
            if name in _CONVICTION_SCALE_NAMES:
                scale_rel = "policy/conviction-scale.yml"
                scale_data = (
                    data if rel_path == scale_rel else backend.read_file(scale_rel, at=head)
                )
                if scale_data is None:
                    raise ToolError(f"{scale_rel} does not exist at HEAD {head[:7]}")
                scale = parse_conviction_scale(scale_data.decode("utf-8"), source=scale_rel)
                parsed = {
                    "schema_version": scale.schema_version,
                    "conviction_probability": dict(scale.conviction_probability),
                    "uncalibrated_until_graded": scale.uncalibrated_until_graded,
                    "first_calibration_review_at": scale.first_calibration_review_at,
                }

            as_of = backend.last_commit_date(rel_path, at=head)
        except BackendUnavailable as exc:
            raise _unavailable(exc) from exc
        if as_of is None:
            raise ToolError(f"{rel_path} has no commit history reachable from HEAD")

        return Envelope(
            as_of=as_of,
            source=SRC_POLICY,
            data=PolicyDoc(name=name, path=rel_path, text=text, parsed=parsed),
        )

    @mcp.tool
    def get_open_predictions(
        ticker: Ticker | None = None,
    ) -> Envelope[list[PredictionRow]]:
        """Ungraded ledger rows (graded_at is null), newest made_at first, optionally
        restricted to one ticker. An empty result means the ledger was read and held no open
        row -- as_of is today's date, not a phantom observation."""
        ledger_rel = "ledger/predictions.jsonl"
        try:
            backend = get_backend()
            data = backend.read_file(ledger_rel, at=backend.head())
        except BackendUnavailable as exc:
            raise _unavailable(exc) from exc
        try:
            rows = parse_predictions((data or b"").decode("utf-8"), source=ledger_rel)
        except LedgerFormatError as exc:
            raise ToolError(str(exc)) from exc

        open_rows = open_predictions(rows, ticker=ticker)
        as_of = max((r.made_at for r in open_rows), default=None) or dt.date.today()
        return Envelope(as_of=as_of, source=SRC_LEDGER, data=list(open_rows))

    @mcp.tool
    def read_analysis_artifacts(
        ticker: Ticker,
        date: dt.date,
        agent_ids: Annotated[list[str], Field(max_length=16)] | None = None,
    ) -> Envelope[ArtifactSet]:
        """Prior analysis artifacts for `ticker` on `date`, optionally restricted to
        `agent_ids`. Against an empty/missing analysis/ directory this returns an empty
        artifact list and `directory_exists: false` -- an honest empty, not an error."""
        rel_dir = _rel(f"analysis/{ticker}/{date.isoformat()}")
        artifacts: list[ArtifactDoc] = []
        try:
            backend = get_backend()
            head = backend.head()
            names = backend.list_dir(rel_dir, at=head)
            directory_exists = names is not None
            if names is not None:
                md = sorted(
                    n
                    for n in names
                    if n.endswith(".md") and (agent_ids is None or n[:-3] in agent_ids)
                )
                contents = backend.read_files([f"{rel_dir}/{n}" for n in md], at=head)
                for n in md:
                    raw = contents.get(f"{rel_dir}/{n}")
                    if raw is None:
                        continue
                    artifacts.append(
                        ArtifactDoc(
                            agent_id=n[:-3],
                            path=f"{rel_dir}/{n}",
                            text=raw.decode("utf-8"),
                        )
                    )
        except BackendUnavailable as exc:
            raise _unavailable(exc) from exc

        as_of = date if directory_exists else dt.date.today()
        return Envelope(
            as_of=as_of,
            source=SRC_ANALYSIS,
            data=ArtifactSet(
                ticker=ticker,
                date=date,
                directory=rel_dir,
                directory_exists=directory_exists,
                artifacts=artifacts,
            ),
        )

    @mcp.tool
    def journal_health() -> Envelope[JournalHealth]:
        """The journal's own writability report (JRNL-07) -- probes, never writes."""
        try:
            health = check_journal_backend(get_backend())
        except BackendUnavailable as exc:
            raise _unavailable(exc) from exc
        return Envelope(as_of=dt.date.today(), source=SRC_HEALTH, data=health)

    @mcp.tool
    def get_lessons() -> Envelope[LessonsDoc]:
        """REFL-02 / D-10 / D-11 / R-01 -- the injection read for R-tier judgment (r3 today, a
        future D3 reuses it unchanged). Returns only active, floor-met lessons, newest first,
        capped by engine/reflection/select.py; unpromoted and superseded entries never leave
        this function. Citations are deliberately omitted so a lesson cannot be cited as
        evidence."""
        rel = _rel(LESSONS_REL_PATH)
        ips_rel = _rel("policy/IPS.md")
        try:
            backend = get_backend()
            head = backend.head()
            data = backend.read_file(rel, at=head)
            if data is None:
                raise ToolError(f"{rel} does not exist at HEAD {head[:7]}")
            ips = backend.read_file(ips_rel, at=head)
            if ips is None:
                raise ToolError(f"{ips_rel} does not exist at HEAD {head[:7]}")
            as_of = backend.last_commit_date(rel, at=head)
        except BackendUnavailable as exc:
            raise _unavailable(exc) from exc
        if as_of is None:
            raise ToolError(f"{rel} has no commit history reachable from HEAD")
        try:
            parsed = parse_lessons(data.decode("utf-8"))
            floor = parse_lesson_floor(ips.decode("utf-8"), source=ips_rel)
        except (LessonsFormatError, LessonPolicyError) as exc:
            raise ToolError(str(exc)) from exc
        selected, omitted = select_active(parsed.lessons, floor=floor)
        return Envelope(
            as_of=as_of,
            source=SRC_POLICY,
            data=LessonsDoc(
                banner=banner_sentence(parsed.graded_predictions),
                graded_predictions=parsed.graded_predictions,
                floor=floor,
                lessons=[
                    InjectedLesson(
                        id=x.id,
                        kind=x.kind,
                        observation=x.observation,
                        hypothesis=x.hypothesis or "",
                        instance_count=x.instance_count,
                        last_seen=x.last_seen,
                    )
                    for x in selected
                ],
                omitted=omitted,
                note=LESSONS_NOTE,
            ),
        )
