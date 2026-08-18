"""engine/triggers/positions.py -- TRIG-05. Load HOLDING-only positions directly from a git
working tree (or a shallow clone of one), with no journal service and no database in the call
graph at all.

This module imports NO database, settings or ingest module -- not `psycopg`, not the ETL
package's db helper, not the settings package, nothing under the ingest tree. That is the
entire point of TRIG-05 / ROADMAP Success Criterion 5: a shallow git clone of this repository,
with no MCP client and no Postgres DSN configured anywhere in the environment, is a sufficient
source of current position state. This is what makes Phase 8 (the journal/MCP service) a
parallel track rather than a prerequisite for the trigger engine -- the roadmap's largest
schedule win rests on this file staying exactly this small.

`engine.journal.frontmatter_io.read_thesis_file` is a plain file reader, not a service call --
importing it does not reintroduce a journal dependency.
"""
from __future__ import annotations

from pathlib import Path

from engine.journal.frontmatter_io import read_thesis_file
from engine.schema.position import PositionAdapter, PositionHolding

# Re-exported VALUE from engine.checks.validate_positions.DEFAULT_GLOB, deliberately not
# imported from that module -- this package must not depend on the CI validator package, which
# lives under engine/checks/ for a different purpose (STATE-04 CI enforcement) and could grow
# dependencies of its own over time.
DEFAULT_GLOB = "positions/*.md"


def load_holdings(
    root: Path | None = None, *, glob: str = DEFAULT_GLOB
) -> tuple[PositionHolding, ...]:
    """TRIG-05. Every positions/*.md entry with `status: HOLDING`, read DIRECTLY FROM DISK.

    No journal service, no MCP client, no database, no network. `engine.journal.frontmatter_io`
    is a file reader, not a service -- the whole point of TRIG-05 is that a shallow git clone of
    this repository is a sufficient source of position state, which is what makes Phase 8 a
    parallel track rather than a prerequisite (ROADMAP Success Criterion 5).

    `status: SOLD` entries are excluded: policy/IPS.md's Scope section is explicit that a SOLD
    entry "contributes nothing to any concentration, sector or top-5 computation", and
    blueprint 7.3 says triggers and risk checks treat it "exactly as if it were absent".
    `watchlist/*.md` is never read at all in v1.

    Returns positions sorted by ticker so evaluation order is deterministic. Raises
    pydantic.ValidationError on a malformed file -- the same failure CI already produces via
    engine/checks/validate_positions.py, surfaced here rather than skipped, because silently
    dropping an unparseable holding would silently drop its triggers.
    """
    base = root if root is not None else Path()
    paths = sorted(base.glob(glob))

    holdings: list[PositionHolding] = []
    for path in paths:
        post = read_thesis_file(path)
        position = PositionAdapter.validate_python(dict(post.metadata))
        if isinstance(position, PositionHolding):
            holdings.append(position)

    return tuple(sorted(holdings, key=lambda position: position.ticker))
