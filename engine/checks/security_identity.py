"""engine/checks/security_identity.py -- STATE-08 immutability + STATE-10 promotion continuity.

Supersedes the narrower engine/checks/security_id_stable.py (D-23c): the same predicate, widened
to span the watchlist/ <-> positions/ boundary.

Both checks are whole-tree / whole-history over a repo of ~50 files. Neither needs
github.event.before, so neither has the initial-commit / force-push / merge-commit edge cases
that a diff-based check has (see RESEARCH B.2 for the same argument applied to GOV-02).
Requires full history in CI: actions/checkout with fetch-depth: 0.
"""
from __future__ import annotations

import re
import subprocess
import sys

SEC_ID = re.compile(r"^security_id:\s*([0-9a-fA-F-]{36})\s*$", re.MULTILINE)
DIRS = ("positions/", "watchlist/")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def _security_id(rev: str, path: str) -> str | None:
    """security_id of <rev>:<path>, or None if the file did not exist there."""
    r = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    parts = r.stdout.split("---", 2)            # only look inside the frontmatter block
    m = SEC_ID.search(parts[1] if len(parts) > 2 else "")
    return m.group(1).lower() if m else None


def _thesis_files(rev: str) -> list[str]:
    return [p for p in _git("ls-tree", "-r", "--name-only", rev).split()
            if p.startswith(DIRS) and p.endswith(".md")]


def check_tree(rev: str = "HEAD") -> list[str]:
    """Layer 1: security_id unique, ticker in at most one directory."""
    by_id: dict[str, list[str]] = {}
    by_ticker: dict[str, list[str]] = {}
    fails: list[str] = []
    for path in _thesis_files(rev):
        sid = _security_id(rev, path)
        if sid is None:
            fails.append(f"{path}: no parseable security_id in the frontmatter block")
            continue
        by_id.setdefault(sid, []).append(path)
        by_ticker.setdefault(path.rsplit("/", 1)[1], []).append(path)
    for sid, paths in sorted(by_id.items()):
        if len(paths) > 1:
            fails.append(
                f"security_id {sid} appears in {len(paths)} files {sorted(paths)} — "
                "STATE-10: a promotion moves the file, it never copies it"
            )
    for ticker, paths in sorted(by_ticker.items()):
        if len(paths) > 1:
            fails.append(
                f"{ticker} exists in both directories {sorted(paths)} — "
                "a security lives in positions/ OR watchlist/, never both"
            )
    return fails


def check_first_appearance(rev: str = "HEAD") -> list[str]:
    """Layer 2: security_id equals its value when the ticker first appeared in either directory."""
    fails: list[str] = []
    for path in _thesis_files(rev):
        ticker_file = path.rsplit("/", 1)[1]
        commits = _git("log", "--format=%H", rev, "--",
                       f"positions/{ticker_file}", f"watchlist/{ticker_file}").split()
        if not commits:
            continue
        first = commits[-1]                      # git log is newest-first
        original = (_security_id(first, f"watchlist/{ticker_file}")
                    or _security_id(first, f"positions/{ticker_file}"))
        current = _security_id(rev, path)
        if original and original != current:
            fails.append(
                f"{path}: security_id changed since first appearance in commit {first[:12]} "
                f"({original} -> {current}). STATE-08/STATE-10: it is generated once and carried "
                "forward unchanged, including across a watchlist -> positions promotion."
            )
    return fails


def main() -> int:
    fails = check_tree() + check_first_appearance()
    for f in fails:
        print(f"::error title=STATE-10::{f}", file=sys.stderr)
    if fails:
        print(f"\n{len(fails)} security-identity violation(s).", file=sys.stderr)
        return 1
    print(f"STATE-08/10 OK: {len(_thesis_files('HEAD'))} thesis files, identities stable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
