"""engine/checks/validate_watchlist.py -- STATE-09.

Validates every watchlist/*.md file against the WatchlistActive|WatchlistRejected
discriminated union (engine.schema.watchlist), and hard-fails when watchlist/ itself
does not exist.

The directory's *existence* is the requirement (D-28: zero entries is the correct
Phase-1 state). `Path("watchlist").glob("*.md")` returns `[]` for both an empty and a
missing directory (RESEARCH L.5.1 / Pitfall 10) -- a glob-based validator with no
separate is_dir() assertion would pass vacuously on a directory that was never
created. Do NOT add a guard that fails when the file list is empty: that breaks D-28's
explicit zero-entry requirement and would fail CI on day one.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from pydantic import ValidationError

from engine.journal.frontmatter_io import read_thesis_file
from engine.schema.watchlist import WatchlistAdapter

EVENT_LOG_RE = re.compile(r"^##\s+Event log\s*$", re.MULTILINE)
EVENT_LOG_MESSAGE = (
    "watchlist files carry no event log (D-27) -- an event log implies an "
    "acted-on decision, which means the file belongs in positions/"
)


def _frontmatter_comment_lines(raw: str) -> list[str]:
    """Return any line inside the YAML frontmatter block that looks like a comment.

    python-frontmatter destroys YAML comments on round trip (RESEARCH E.2) -- reject
    them here so an author gets an error instead of a silent deletion on next write.
    """
    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        return []
    bad: list[str] = []
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.lstrip().startswith("#"):
            bad.append(line)
    return bad


def main(argv: list[str]) -> int:
    root = Path(argv[1]) if len(argv) > 1 else Path(".")
    d = root / "watchlist"

    # SEPARATE assertion from the per-file loop -- see module docstring / Pitfall 10.
    if not d.is_dir():
        print("::error title=STATE-09::watchlist/ does not exist", file=sys.stderr)
        return 1

    files = sorted(d.glob("*.md"))  # zero is legal and expected in Phase 1 (D-28)

    fails: list[str] = []
    security_ids: dict[str, str] = {}

    for f in files:
        raw = f.read_text(encoding="utf-8")
        comment_lines = _frontmatter_comment_lines(raw)
        if comment_lines:
            fails.append(f"{f}: comment line(s) in frontmatter are not allowed: {comment_lines!r}")
            continue

        post = read_thesis_file(f)

        if EVENT_LOG_RE.search(post.content):
            fails.append(f"{f}: {EVENT_LOG_MESSAGE}")
            continue

        try:
            entry = WatchlistAdapter.validate_python(dict(post.metadata))
        except ValidationError as e:
            fails.append(f"{f}: {e}")
            continue

        if entry.ticker != f.stem:
            fails.append(f"{f}: ticker {entry.ticker!r} does not match the filename")
            continue

        sid = str(entry.security_id)
        if sid in security_ids:
            fails.append(
                f"{f}: security_id {sid} duplicates {security_ids[sid]}"
            )
        else:
            security_ids[sid] = str(f)

    if fails:
        for msg in fails:
            print(f"::error title=STATE-09::{msg}", file=sys.stderr)
        return 1

    print(f"STATE-09 OK: watchlist/ present, {len(files)} entries validated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
