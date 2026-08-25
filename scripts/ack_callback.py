"""scripts/ack_callback.py -- DELIV-04's acknowledgement callback.

Invoked by `alerter`'s "Acknowledge" action button (see `scripts/notify_daily.py`) with the run
date. Its ONLY effect is to stamp `ack_at` on that date's `ledger/run_log.jsonl` row and commit
the one-line diff. It is non-interactive by design -- it runs from a notification click with no
terminal attached, so it must never read from stdin and must never prompt.

Usage:
    uv run python scripts/ack_callback.py --date 2026-08-24
    uv run python scripts/ack_callback.py --date 2026-08-24 --no-commit
    uv run python scripts/ack_callback.py --list
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from engine.etl.announcements import JAKARTA_TZ
from engine.ledger.run_log_store import RUN_LOG_PATH, RunLogFormatError, read_run_log, write_ack
from engine.schema.run_log import RunLogRow

REPO_ROOT = Path(__file__).resolve().parents[1]


def git(*args: str, cwd: Path) -> str:
    """Mirrors scripts/record_override.py::git."""
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def acknowledge(path: Path, *, day: dt.date, ack_at: dt.datetime) -> int:
    """Stamp ack_at on `day`'s run-log row. Delegates the mutation allow-list, the
    already-acked guard and the validate-first-write-second guarantee to
    run_log_store.write_ack -- this function adds no second write path.

    Deviation from the plan's literal one-line body (Rule 1 -- bug): `write_ack` patches the
    row via `RunLogRow.model_copy(update=...)`, which Pydantic v2 does NOT re-validate. Left
    alone, that means a naive or pre-finished_at `ack_at` would silently pass straight through
    to disk instead of being refused by `RunLogRow._coherent`, contradicting this plan's own
    <behavior> contract and the run_log schema's docstring guarantee. The read-only pre-check
    below re-runs that validator on the candidate row before write_ack ever opens the file for
    writing -- it performs no write of its own, so the "no second write path" guarantee holds.
    """
    rows = read_run_log(path)
    for row in rows:
        if row.date == day:
            candidate = row.model_copy(update={"ack_at": ack_at})
            RunLogRow.model_validate(candidate.model_dump(mode="json"))
            break

    return write_ack(path, {day: {"ack_at": ack_at}})


def _push(repo_root: Path, *, branch: str = "main") -> None:
    """Mirrors scripts/daily_engine.py::_push -- see its docstring for why this is load-bearing
    for OPS-04, not cosmetic. Failure here is non-fatal to the acknowledgment itself (the commit
    already succeeded locally by the time this runs) but must still be visible to the operator."""
    subprocess.run(
        ["git", "push", "origin", branch],
        cwd=repo_root, check=True, capture_output=True, text=True,
    )


def _commit_subject(day: dt.date, ack_at: dt.datetime) -> str:
    stamp = ack_at.isoformat(timespec="seconds")
    return f"ack(DELIV-04): {day.isoformat()} acknowledged at {stamp}"


def commit_ack(*, repo_root: Path, store: Path, day: dt.date, ack_at: dt.datetime) -> str:
    rel_store = store.relative_to(repo_root)
    subprocess.run(
        ["git", "add", str(rel_store)], cwd=repo_root, check=True, capture_output=True, text=True
    )
    subprocess.run(
        ["git", "commit", "-m", _commit_subject(day, ack_at)],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    )
    return git("rev-parse", "--short", "HEAD", cwd=repo_root)


def _list_rows(store: Path) -> int:
    try:
        rows = read_run_log(store)
    except RunLogFormatError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    for row in rows[-10:]:
        ack = row.ack_at.isoformat() if row.ack_at else "-"
        print(f"{row.date.isoformat()}  {row.status:<8}  ack={ack}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", default=None, help="ISO date (YYYY-MM-DD) to acknowledge")
    parser.add_argument(
        "--repo-root", type=Path, default=REPO_ROOT, help="repo root containing ledger/"
    )
    parser.add_argument(
        "--no-commit", action="store_true", help="stamp ack_at but do not commit"
    )
    parser.add_argument(
        "--list", action="store_true", help="print the last 10 run-log rows and exit"
    )
    parser.add_argument(
        "--at", default=None, help="ISO-8601 timezone-aware timestamp to use instead of now()"
    )
    return parser


def main(argv: Sequence[str], *, now: Callable[[], dt.datetime] | None = None) -> int:
    clock = now or (lambda: dt.datetime.now(JAKARTA_TZ))
    parser = _build_parser()
    args = parser.parse_args(list(argv))

    if args.list and args.date:
        print("--list and --date are mutually exclusive", file=sys.stderr)
        return 2
    if not args.list and not args.date:
        print("usage: ack_callback.py --date YYYY-MM-DD | --list", file=sys.stderr)
        return 2

    repo_root: Path = args.repo_root
    store = repo_root / RUN_LOG_PATH

    if args.list:
        return _list_rows(store)

    try:
        day = dt.date.fromisoformat(args.date)
    except ValueError:
        print(f"--date must be an ISO date (YYYY-MM-DD): {args.date!r}", file=sys.stderr)
        return 2

    if args.at is not None:
        try:
            ack_at = dt.datetime.fromisoformat(args.at)
        except ValueError:
            print(f"--at must be an ISO-8601 timestamp: {args.at!r}", file=sys.stderr)
            return 2
        if ack_at.tzinfo is None or ack_at.utcoffset() is None:
            print(
                "--at must be timezone-aware (e.g. 2026-08-24T18:02:00+07:00)", file=sys.stderr
            )
            return 2
    else:
        ack_at = clock()

    try:
        acknowledge(store, day=day, ack_at=ack_at)
    except (KeyError, ValueError, RunLogFormatError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if not args.no_commit:
        try:
            commit_ack(repo_root=repo_root, store=store, day=day, ack_at=ack_at)
        except subprocess.CalledProcessError as exc:
            # WR-03: acknowledge() already mutated `store` on disk before this runs, and
            # write_ack's already-acknowledged guard would refuse a bare retry against that
            # uncommitted stamp. Roll the file back to its last committed state so a retry
            # starts clean instead of being permanently stuck.
            rel_store = store.relative_to(repo_root)
            subprocess.run(
                ["git", "checkout", "--", str(rel_store)],
                cwd=repo_root, check=False, capture_output=True, text=True,
            )
            print(f"ack_callback: commit failed, rolled back: {exc}", file=sys.stderr)
            return 1

        try:
            _push(repo_root)
        except subprocess.CalledProcessError as exc:
            # Non-fatal: the ack is safely committed locally. But an unpushed ack commit is
            # operationally invisible to anything reading the remote (CR-01) -- say so loudly.
            print(
                f"ack_callback: push failed (acknowledged and committed locally, not yet on "
                f"remote): {exc}",
                file=sys.stderr,
            )

    print(f"acknowledged {day.isoformat()} at {ack_at.isoformat(timespec='seconds')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
