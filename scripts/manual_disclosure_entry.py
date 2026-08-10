"""scripts/manual_disclosure_entry.py -- ACCESS-06. Record a disclosure by hand when the feed
is blocked.

The automated disclosure feed (IDX GetAnnouncement) sits behind Cloudflare bot management and
can be blocked outright. This script is the degraded path: five prompts, one validated record,
one commit -- so a blocked scraper degrades the pipeline instead of halting it.

Deliberately does NOT deduplicate by content hash and does NOT write into any `announcements`
storage -- that is Phase 3 / DATA-14's design to make, not this phase's to guess.

Usage: uv run python scripts/manual_disclosure_entry.py
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from engine.schema.disclosure import ManualDisclosureAdapter, ManualDisclosureEntry

REPO_ROOT = Path(__file__).resolve().parents[1]
STORE_PATH = REPO_ROOT / "ledger" / "manual_disclosures.jsonl"
DEFAULT_REASON = "automated disclosure feed blocked"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def prompt_entry(read: Callable[[str], str], *, now: dt.datetime) -> ManualDisclosureEntry:
    ticker = read("Ticker (4 letters, e.g. BBCA): ").strip().upper()
    date = read("Disclosure date (YYYY-MM-DD): ").strip()
    title = read("Title: ").strip()
    announcement_type = read(
        "Announcement type (free text, e.g. Pengumuman / Keterbukaan Informasi): "
    ).strip()
    url = read("URL (blank if none): ").strip()
    reason = read(f"Why entered manually [{DEFAULT_REASON}]: ").strip()

    return ManualDisclosureAdapter.validate_python(
        {
            "schema_version": 1,
            "ticker": ticker,
            "date": date,
            "title": title,
            "announcement_type": announcement_type,
            "url": url or None,
            "source": "MANUAL",
            "entered_at": now,
            "entered_reason": reason or DEFAULT_REASON,
        }
    )


def is_duplicate(entry: ManualDisclosureEntry, store: Path) -> bool:
    """Operator-typo guard only -- NOT DATA-14 content-hash deduplication."""
    if not store.exists():
        return False
    for line in store.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if (
            row.get("ticker") == entry.ticker
            and row.get("date") == entry.date.isoformat()
            and row.get("title") == entry.title
        ):
            return True
    return False


def append_entry(entry: ManualDisclosureEntry, store: Path) -> None:
    with open(store, "a", encoding="utf-8", newline="\n") as f:
        f.write(entry.model_dump_json() + "\n")


def commit_entry(entry: ManualDisclosureEntry, *, repo_root: Path, store: Path) -> str:
    rel_store = store.relative_to(repo_root)
    subprocess.run(
        ["git", "add", str(rel_store)], cwd=repo_root, check=True, capture_output=True, text=True
    )
    subject = f"chore(ACCESS-06): manual disclosure entry {entry.ticker} {entry.date.isoformat()}"
    subprocess.run(
        ["git", "commit", "-m", subject], cwd=repo_root, check=True, capture_output=True, text=True
    )
    return subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def main(argv: list[str]) -> int:
    if "--help" in argv[1:] or "-h" in argv[1:]:
        print(__doc__)
        return 0

    try:
        entry = prompt_entry(input, now=dt.datetime.now(dt.UTC))
    except ValidationError as exc:
        print(exc)
        return 1

    if is_duplicate(entry, STORE_PATH):
        print("refused: an entry with this ticker/date/title already exists")
        return 1

    append_entry(entry, STORE_PATH)
    sha = commit_entry(entry, repo_root=REPO_ROOT, store=STORE_PATH)
    print(f"recorded {entry.ticker} {entry.date} -> {STORE_PATH.relative_to(REPO_ROOT)} @ {sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
