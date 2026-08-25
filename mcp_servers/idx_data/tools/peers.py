"""mcp_servers/idx_data/tools/peers.py -- D-09. get_peers reads self-declared frontmatter
`sector`, not a sector/peers table (none exists in infra/schema.sql).

This is a thin, self-declared peer set scoped to the tickers this repo already covers -- see
`scope_note` below, worded exactly per 08-04-PLAN.md. `get_peers` never builds a path from the
ticker (T-08-02): it globs both directories and matches the ticker against parsed frontmatter,
so a caller-supplied string never becomes a path segment.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Literal

from fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict

from engine.journal.frontmatter_io import read_thesis_file
from mcp_servers.envelope import SRC_FRONTMATTER, Envelope, Ticker

SCOPE_NOTE = (
    "D-09: peers are derived from the free-text `sector` field on positions/*.md and "
    "watchlist/*.md. There is no sector or peers table in infra/schema.sql. This is a "
    "thin, self-declared peer set scoped to the tickers this repo already covers -- not a "
    "sector universe. A real peer dataset is M6 (screener) scope and is deliberately out "
    "of v1."
)


class PeerEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    name: str
    sector: str
    origin: Literal["positions", "watchlist"]
    status: str  # HOLDING|SOLD|WATCHLIST|REJECTED, read from frontmatter
    last_reviewed: dt.date


class PeerSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticker: str
    sector: str
    peers: list[PeerEntry]
    scope_note: str


def _load_entries() -> list[tuple[str, dict[str, object], Literal["positions", "watchlist"]]]:
    """Every (ticker, frontmatter metadata dict, origin) pair under positions/*.md and
    watchlist/*.md, relative to the current working directory -- same `Path().glob(...)`
    idiom as engine.risk.engine.load_holdings. Deliberately does NOT validate through
    PositionAdapter/WatchlistAdapter (08-04-PLAN.md action): this tool needs only four
    frontmatter fields and a schema failure on an unrelated field must not take out a
    read-only lookup."""
    entries: list[tuple[str, dict[str, object], Literal["positions", "watchlist"]]] = []
    for origin, glob in (("positions", "positions/*.md"), ("watchlist", "watchlist/*.md")):
        for path in sorted(Path().glob(glob)):
            post = read_thesis_file(path)
            entries.append((path.stem, dict(post.metadata), origin))  # type: ignore[arg-type]
    return entries


def register(mcp: FastMCP) -> None:
    @mcp.tool
    def get_peers(ticker: Ticker) -> Envelope[PeerSet]:
        """Other tickers whose frontmatter `sector` matches `ticker`'s, drawn from BOTH
        positions/*.md and watchlist/*.md, each tagged with which directory it came from
        (D-09). Excludes `ticker` itself. Returns the explicit gap envelope when `ticker`
        has no thesis file. `scope_note` states the peer set is thin and why."""
        entries = _load_entries()

        # WR-02: `_load_entries()` deliberately skips schema validation (see its docstring),
        # so every field read below -- for the subject AND every sibling -- must be treated
        # as possibly absent. A malformed sibling file must not crash every ticker's lookup;
        # it is simply excluded as a non-match.
        subject_sector: str | None = None
        subject_sector_display: str | None = None
        subject_last_reviewed: dt.date | None = None
        for entry_ticker, metadata, _origin in entries:
            if entry_ticker == ticker:
                sector_val = metadata.get("sector")
                if sector_val is None:
                    break
                subject_sector = str(sector_val).strip().lower()
                subject_sector_display = str(sector_val)
                subject_last_reviewed = metadata.get("last_reviewed")  # type: ignore[assignment]
                break

        if subject_sector is None:
            return Envelope(as_of=None, source=SRC_FRONTMATTER, data=None)

        peers: list[PeerEntry] = []
        last_reviewed_values = [subject_last_reviewed] if subject_last_reviewed else []
        for entry_ticker, metadata, origin in entries:
            if entry_ticker == ticker:
                continue
            sector_val = metadata.get("sector")
            if sector_val is None or str(sector_val).strip().lower() != subject_sector:
                continue
            name_val = metadata.get("name")
            entry_last_reviewed = metadata.get("last_reviewed")
            if name_val is None or entry_last_reviewed is None:
                continue
            last_reviewed_values.append(entry_last_reviewed)  # type: ignore[arg-type]
            peers.append(
                PeerEntry(
                    ticker=entry_ticker,
                    name=str(name_val),
                    sector=str(sector_val),
                    origin=origin,
                    status=str(metadata.get("status", "")),
                    last_reviewed=entry_last_reviewed,  # type: ignore[arg-type]
                )
            )

        max_as_of = max(last_reviewed_values) if last_reviewed_values else subject_last_reviewed

        return Envelope(
            as_of=max_as_of,
            source=SRC_FRONTMATTER,
            data=PeerSet(
                ticker=ticker,
                sector=subject_sector_display,
                peers=peers,
                scope_note=SCOPE_NOTE,
            ),
        )
