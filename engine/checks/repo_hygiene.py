"""Reject forbidden file types and oversized blobs. Used by CI and pre-commit. GOV-02."""
from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from pathlib import PurePosixPath

MAX_BYTES = 1_048_576  # 1 MiB, GOV-02

# Named in GOV-02.
FORBIDDEN_SUFFIXES = frozenset({".csv", ".pdf", ".png", ".parquet"})
# D-22: extended deliberately. Identical leak risk (broker statements, position
# screenshots), and adding an extension after a violating file is committed means
# rewriting history -- which GOV-04 forbids.
ALSO_FORBIDDEN = frozenset(
    {".xlsx", ".xls", ".zip", ".jpg", ".jpeg", ".gif", ".webp", ".db", ".sqlite"}
)


def tracked_blobs(rev: str = "HEAD") -> list[tuple[str, int]]:
    out = subprocess.run(
        ["git", "ls-tree", "-r", "-l", rev],
        check=True, capture_output=True, text=True,
    ).stdout
    rows: list[tuple[str, int]] = []
    for line in out.splitlines():
        meta, path = line.split("\t", 1)
        _mode, objtype, _sha, size = meta.split()
        if objtype != "blob":
            continue
        rows.append((path, int(size)))
    return rows


def violations(rows: list[tuple[str, int]]) -> Iterator[str]:
    for path, size in rows:
        suffix = PurePosixPath(path).suffix.lower()
        if suffix in FORBIDDEN_SUFFIXES:
            yield f"{path}: forbidden extension '{suffix}' (GOV-02)"
        elif suffix in ALSO_FORBIDDEN:
            yield f"{path}: forbidden extension '{suffix}' (GOV-02, extended denylist D-22)"
        if size > MAX_BYTES:
            yield f"{path}: {size} bytes exceeds {MAX_BYTES} (GOV-02)"


def main(argv: list[str]) -> int:
    rev = argv[1] if len(argv) > 1 else "HEAD"
    rows = tracked_blobs(rev)
    found = list(violations(rows))
    for v in found:
        print(f"::error title=GOV-02::{v}", file=sys.stderr)
    if found:
        print(f"\n{len(found)} GOV-02 violation(s).", file=sys.stderr)
        return 1
    print(f"GOV-02 OK: {len(rows)} tracked blobs clean.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
