"""engine/checks/validate_positions.py -- STATE-04, STATE-08, STATE-11 CI-callable validator.

Validates every positions/*.md file against the PositionHolding|PositionSold discriminated
union (engine.schema.position). Also enforces two cross-file invariants the schema itself
cannot see: unique security_id across the whole tree (STATE-08), and ticker == filename stem
(so the whole-tree checks in plan 01-08 that key on the basename are not quietly defeated).

Deliberately does NOT check positions against the legacy universe-level membership YAML --
that file no longer exists (RESEARCH L.7); positions/ and watchlist/ are disjoint directories
by design (plan 01-08), so a position appearing in the watchlist would be a failure, not a
requirement.
"""
from __future__ import annotations

import sys
from pathlib import Path

from pydantic import ValidationError

from engine.journal.frontmatter_io import read_thesis_file
from engine.schema.position import PositionAdapter, PositionHolding, PositionSold

DEFAULT_GLOB = "positions/*.md"


def _frontmatter_block(path: Path) -> str:
    """Return the raw text between the two --- fences, without stripping them."""
    raw = path.read_text(encoding="utf-8")
    parts = raw.split("---", 2)
    # A well-formed file is ["", "<frontmatter>", "<body>"] after splitting on the
    # first two `---` fences.
    if len(parts) < 3:
        return ""
    return parts[1]


def _has_frontmatter_comment(path: Path) -> bool:
    block = _frontmatter_block(path)
    for line in block.splitlines():
        if line.strip().startswith("#"):
            return True
    return False


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        paths = [Path(p) for p in argv[1:]]
    else:
        paths = sorted(Path().glob(DEFAULT_GLOB))

    errors: list[str] = []
    seen_security_ids: dict[str, str] = {}
    holding_count = 0
    sold_count = 0

    for path in paths:
        if _has_frontmatter_comment(path):
            errors.append(
                f"::error title=STATE-04::{path}: frontmatter block contains a '#' comment "
                "line -- python-frontmatter silently destroys YAML comments on round trip"
            )
            continue

        post = read_thesis_file(path)
        try:
            position = PositionAdapter.validate_python(dict(post.metadata))
        except ValidationError as exc:
            errors.append(f"::error title=STATE-04::{path}: {exc}")
            continue

        # The basename check only applies inside positions/ -- that is the directory the
        # plan 01-08 whole-tree check actually keys on (L.5.1). Ad-hoc validation of fixture
        # files living elsewhere (e.g. engine/tests/fixtures/) is not subject to it.
        if path.parent.name == "positions" and position.ticker != path.stem:
            errors.append(
                f"::error title=STATE-04::{path}: ticker {position.ticker!r} does not match "
                f"the filename stem {path.stem!r}"
            )
            continue

        security_id = str(position.security_id)
        if security_id in seen_security_ids:
            errors.append(
                f"::error title=STATE-08::{path}: security_id {security_id} is already used by "
                f"{seen_security_ids[security_id]} -- security_id must be unique across all "
                "position files"
            )
            continue
        seen_security_ids[security_id] = str(path)

        if isinstance(position, PositionHolding):
            holding_count += 1
        elif isinstance(position, PositionSold):
            sold_count += 1

    if errors:
        for msg in errors:
            print(msg)
        return 1

    print(
        f"STATE-04 OK: {len(paths)} position file(s) valid "
        f"({holding_count} HOLDING, {sold_count} SOLD)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
