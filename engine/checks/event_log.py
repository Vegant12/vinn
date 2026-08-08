"""STATE-07: the event log appends; it never rewrites history."""
from __future__ import annotations

import re
import subprocess
import sys

SECTION = re.compile(r"^##\s+Event log\s*$", re.MULTILINE)
NEXT_H2 = re.compile(r"^##\s+", re.MULTILINE)


def event_rows(markdown: str) -> list[str]:
    m = SECTION.search(markdown)
    if not m:
        return []
    rest = markdown[m.end():]
    nxt = NEXT_H2.search(rest)
    body = rest[: nxt.start()] if nxt else rest
    rows = []
    for line in body.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        if re.fullmatch(r"\|[\s|:-]+\|", s):     # separator row
            continue
        if s.lower().startswith("| date "):      # header row
            continue
        rows.append(re.sub(r"\s+", " ", s))      # normalise inner whitespace
    return rows


def is_order_preserving_superset(old: list[str], new: list[str]) -> bool:
    it = iter(new)
    return all(row in it for row in old)          # classic subsequence test


def show(rev: str, path: str) -> str | None:
    r = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None   # None == file did not exist at rev


def main(base: str, head: str = "HEAD") -> int:
    # Scoped to positions/ deliberately: D-27 gives watchlist/ files no event log, and
    # validate_watchlist.py rejects one outright. Widening this filter would be wrong.
    changed = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=ACMR", base, head, "--", "positions/"],
        check=True, capture_output=True, text=True,
    ).stdout.split()

    # Documented escape hatch: an explicit, recorded exception (POL-02 ethos).
    msgs = subprocess.run(
        ["git", "log", "--format=%B", f"{base}..{head}"],
        check=True, capture_output=True, text=True,
    ).stdout
    if "Allow-event-log-rewrite:" in msgs:
        print("STATE-07: rewrite explicitly authorised by commit trailer; skipping.")
        return 0

    failures = []
    for path in changed:
        old_text = show(base, path)
        if old_text is None:
            continue                                  # newly created file
        new_text = show(head, path) or ""
        old_rows, new_rows = event_rows(old_text), event_rows(new_text)
        if not is_order_preserving_superset(old_rows, new_rows):
            missing = [r for r in old_rows if r not in new_rows]
            failures.append(
                f"{path}: event log rows removed or reordered: {missing or 'reordered'}"
            )

    for f in failures:
        print(f"::error title=STATE-07::{f}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
