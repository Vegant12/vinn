"""mcp_servers/idx_journal/tools/reads.py -- JRNL-01, INT-01 read tools.

Seven read tools over git-backed state: a holding's stored thesis (with the CAS tokens a later
write must present, JRNL-02/03), the IPS limits and conviction scale by name, open predictions,
prior analysis artifacts, and the journal's own health.

Every path this module touches is built from `REPO_ROOT` (computed independently in this module,
not imported from mcp_servers.idx_journal.server -- see the note above its definition below)
plus either the `^[A-Z]{4}$`-constrained `Ticker` type or a literal directory name -- never a
caller-supplied path fragment. `read_policy`'s `PolicyName`
Literal maps through the fixed `_POLICY_PATHS` dict, so there is no traversal surface there at
all, not even a sanitised one (T-08-20). Every other path is re-checked with
`path.resolve().is_relative_to(REPO_ROOT.resolve())` as a second layer behind the `Ticker`
pattern constraint (T-08-02).

This module calls `read_thesis_file` only -- never `write_thesis_file` -- and issues no
`git add`/`commit`/`push` (T-08-14). Writes live in `tools/writes.py` (plans 08-07/08-08).
"""
from __future__ import annotations

import datetime as dt
import subprocess
from pathlib import Path
from typing import Annotated, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from engine.journal.cas import CASConflict, read_cas_token
from engine.journal.cas import git as git_log
from engine.journal.frontmatter_io import read_thesis_file
from engine.ledger.store import (
    LedgerFormatError,
    load_conviction_scale,
    open_predictions,
    read_predictions,
)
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
from mcp_servers.idx_journal.health import JournalHealth, check_journal

# Deliberately NOT `from mcp_servers.idx_journal.server import REPO_ROOT`: server.py's
# _register_all() imports this module (reads.register(mcp)) as part of server.py's own
# module-level execution. When the server is launched via `python -m
# mcp_servers.idx_journal.server` (exactly how .mcp.json spawns it), runpy registers the running
# module in sys.modules as `__main__`, not as `mcp_servers.idx_journal.server`. Importing
# `REPO_ROOT` from that dotted path here then forces Python to import server.py a SECOND time
# under its real name, which re-runs `_register_all()` re-entrantly and reaches
# `reads.register(mcp)` before this module has finished defining `register` -- a genuine
# circular-import AttributeError, not a hypothetical one, reproduced via
# `uv run --no-sync python -m mcp_servers.idx_journal.server`. Computing REPO_ROOT independently
# (identical value; same `Path(__file__).resolve()` trick already used in writes.py, same
# directory depth) removes the dependency on server.py entirely.
REPO_ROOT = Path(__file__).resolve().parents[3]

PositionStatus = Literal["HOLDING", "SOLD"]
WatchlistStatus = Literal["WATCHLIST", "REJECTED"]
PolicyName = Literal[
    "IPS", "conviction-scale", "conviction-scale-yml", "lessons",
    "report-conventions", "grandfathered-breaches", "muted-triggers",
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
    "grandfathered-breaches": "policy/grandfathered_breaches.yml",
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
# Path safety
# ---------------------------------------------------------------------------


def _safe_path(rel_path: str) -> Path:
    """Build REPO_ROOT / rel_path and assert it did not escape the repo root.

    A second layer behind the `Ticker` pattern constraint (T-08-02) -- every caller-influenced
    path (a ticker, a date) is re-checked here even though the type constraints should already
    have made escape impossible.
    """
    path = REPO_ROOT / rel_path
    if not path.resolve().is_relative_to(REPO_ROOT.resolve()):
        raise ToolError(f"path escapes repository root: {rel_path}")
    return path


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


def _iter_md_files(dir_name: str) -> list[Path]:
    dir_ = REPO_ROOT / dir_name
    if not dir_.is_dir():
        return []
    return sorted(dir_.glob("*.md"))


def _policy_as_of(path: Path, rel_path: str) -> dt.date:
    """The file's last-commit date, falling back to its mtime date when untracked."""
    try:
        out = git_log(REPO_ROOT, "log", "-1", "--format=%cs", "--", rel_path)
    except subprocess.CalledProcessError:
        out = ""
    if out:
        return dt.date.fromisoformat(out)
    return dt.date.fromtimestamp(path.stat().st_mtime)


def register(mcp: FastMCP) -> None:
    @mcp.tool
    def get_position(ticker: Ticker) -> Envelope[PositionDoc]:
        """A holding's stored thesis -- frontmatter and body -- plus the CAS tokens (JRNL-02/
        JRNL-03) a later write must present unchanged. A ticker with no positions/<T>.md file
        returns the explicit gap envelope, not an exception. A file whose frontmatter fails
        `PositionAdapter` still returns the raw frontmatter with `schema_valid: false` and the
        validation error text -- a broken thesis file must be readable so it can be fixed, not
        invisible (T-08-22)."""
        rel_path = f"positions/{ticker}.md"
        path = _safe_path(rel_path)
        if not path.exists():
            return Envelope(as_of=None, source=SRC_FRONTMATTER, data=None)

        post = read_thesis_file(path)
        frontmatter = dict(post.metadata)

        schema_valid = True
        schema_error: str | None = None
        try:
            PositionAdapter.validate_python(frontmatter)
        except ValidationError as exc:
            schema_valid = False
            schema_error = str(exc)

        try:
            cas_head, cas_blob = read_cas_token(REPO_ROOT, rel_path)
        except CASConflict as exc:
            raise ToolError(str(exc)) from exc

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
                cas_head=cas_head,
                cas_blob=cas_blob,
            ),
        )

    @mcp.tool
    def list_positions(
        status: PositionStatus | None = None,
    ) -> Envelope[list[PositionSummary]]:
        """Every positions/*.md summary, optionally filtered to one `status`. An empty list
        means the directory was read and held nothing. as_of is today's date because that is
        when the emptiness was observed. data=None would mean the directory itself is missing,
        which is a different fact."""
        summaries: list[PositionSummary] = []
        for path in _iter_md_files("positions"):
            post = read_thesis_file(path)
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
                    ticker=str(frontmatter.get("ticker", path.stem)),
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
        """Every watchlist/*.md summary, optionally filtered to one `status`. An empty list
        means the directory was read and held nothing. as_of is today's date because that is
        when the emptiness was observed. data=None would mean the directory itself is missing,
        which is a different fact."""
        summaries: list[WatchlistSummary] = []
        for path in _iter_md_files("watchlist"):
            post = read_thesis_file(path)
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
                    ticker=str(frontmatter.get("ticker", path.stem)),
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
        """The full text of a named policy document. `name` is an enumerated Literal mapped
        through a fixed path dict -- the caller never supplies a path fragment, so there is no
        traversal surface at all (T-08-20). `conviction-scale`/`conviction-scale-yml`
        additionally return the parsed `uncalibrated_until_graded` threshold and the
        conviction->probability map, read through
        `engine.ledger.store.load_conviction_scale` -- the single canonical source (D-13),
        never re-parsed here."""
        rel_path = _POLICY_PATHS[name]
        path = _safe_path(rel_path)
        text = path.read_text(encoding="utf-8")

        parsed: dict[str, object] | None = None
        if name in _CONVICTION_SCALE_NAMES:
            scale = load_conviction_scale(REPO_ROOT / "policy" / "conviction-scale.yml")
            parsed = {
                "schema_version": scale.schema_version,
                "conviction_probability": dict(scale.conviction_probability),
                "uncalibrated_until_graded": scale.uncalibrated_until_graded,
                "first_calibration_review_at": scale.first_calibration_review_at,
            }

        return Envelope(
            as_of=_policy_as_of(path, rel_path),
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
        ledger_path = REPO_ROOT / "ledger" / "predictions.jsonl"
        try:
            rows = read_predictions(ledger_path)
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
        artifact list and `directory_exists: false` -- an honest empty, not an error. Nothing
        writes to analysis/<T>/<date>/<agent>.md until Phase 9's PIPE-18; this reads whatever
        is there today, which is nothing."""
        rel_dir = f"analysis/{ticker}/{date.isoformat()}"
        directory = _safe_path(rel_dir)
        directory_exists = directory.is_dir()

        artifacts: list[ArtifactDoc] = []
        if directory_exists:
            for path in sorted(directory.glob("*.md")):
                agent_id = path.stem
                if agent_ids is not None and agent_id not in agent_ids:
                    continue
                artifacts.append(
                    ArtifactDoc(
                        agent_id=agent_id,
                        path=str(path.relative_to(REPO_ROOT)),
                        text=path.read_text(encoding="utf-8"),
                    )
                )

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
        return Envelope(
            as_of=dt.date.today(),
            source=SRC_HEALTH,
            data=check_journal(REPO_ROOT),
        )
