"""scripts/notify_daily.py -- DELIV-01/02/03/04's delivery transport.

Fires exactly one macOS notification per run (DELIV-01, never one per trigger), composed from
that day's already-committed `ledger/run_log.jsonl` row.

Tool decision, recorded here because it is easy to get wrong twice: this module shells out to
`alerter` (`brew install vjeantet/tap/alerter`), NOT `terminal-notifier` and NOT
`osascript display notification`. `terminal-notifier` 2.0 REMOVED action buttons, and
`osascript display notification` never had a per-button callback at all -- neither tool can make
DELIV-04's acknowledgement a real, measurable interaction rather than an inferred proxy
(07-RESEARCH.md finding 1). This supersedes 07-CONTEXT.md D-04's tentative "via terminal-notifier
or osascript" tool list.

Composition (`compose`) is pure -- same `RunLogRow` in, byte-identical `Notification` out, no
subprocess, no clock. Dispatch (`main`) is the only place a subprocess is invoked, and the only
place a repository write (the ack callback) can be triggered.
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from engine.ledger.run_log_store import RUN_LOG_PATH, read_run_log
from engine.schema.run_log import RunLogRow

REPO_ROOT = Path(__file__).resolve().parents[1]

ALERTER = "alerter"
ACK_ACTION = "Acknowledge"
ACK_TIMEOUT_S = 3600
# alerter's sentinel stdout values for a notification that was NOT actioned via a labelled
# button -- a non-read, not a failure (T-07-21: dispatch matches ONLY the exact ACK_ACTION
# string; every one of these, and empty output, dispatches nothing).
NON_ACTION_RESULTS = ("@TIMEOUT", "@CLOSED", "@CONTENTCLICKED")


@dataclass(frozen=True)
class Notification:
    title: str
    message: str
    actions: tuple[str, ...] = ()
    open_url: str | None = None

    def argv(self) -> list[str]:
        """T-07-20: a LIST argv, never a shell string -- a ticker list or an error string
        embedded in `message` must never be interpretable as shell syntax. This is the single
        place argv is built; `run_alerter` must never construct its own.

        Double-dash flags (07-OPS-RECORD.md "Observed integrations"): the installed `alerter`
        (vjeantet/alerter 26.5, a Swift rewrite) accepts only `--flag` long options, confirmed
        against the real binary's `--help` -- `-title`/`-message` etc. are silently rejected
        with a usage error and the notification never displays. There is also no `--open`/URL
        flag in this build at all; `open_url` is deliberately NOT passed to alerter here --
        `main` opens it itself via `open(1)` when the operator clicks Acknowledge."""
        args = [ALERTER, "--title", self.title, "--message", self.message]
        if self.actions:
            args += ["--actions", ",".join(self.actions), "--timeout", str(ACK_TIMEOUT_S)]
        return args


def compose(row: RunLogRow, *, brief_path: Path | None) -> Notification | None:
    """Pure. `None` means 'fire nothing today' -- a market holiday (SKIPPED) fires no
    notification at all (DELIV-01: one push per *run day*, and a holiday is not one)."""
    if row.status == "SKIPPED":
        return None

    open_url = f"file://{brief_path}" if brief_path is not None else None

    if row.status in ("PARTIAL", "FAILED"):
        first_error = row.errors[0][:80] if row.errors else ""
        return Notification(
            title=f"IDX Brief {row.date.isoformat()} — RUN {row.status}",
            message=f"{len(row.errors)} step(s) failed: {first_error}",
            actions=(ACK_ACTION,),
            open_url=open_url,
        )

    is_action = row.decisions > 0 or row.blocking_gap
    if not is_action:
        # DELIV-02: quiet day -- complete in the banner itself, nothing to open.
        message = (
            f"{len(row.tickers_covered)} tickers covered. No triggers, no risk breaches. "
            "Nothing to do."
        )
        if row.graded:
            message += f" {row.graded} prediction(s) graded."
        return Notification(
            title=f"IDX Brief {row.date.isoformat()} — no change",
            message=message,
            actions=(),
            open_url=None,
        )

    # DELIV-03: action day -- short, deep-links to the report, carries a real Acknowledge button.
    gap = ", BLOCKING data gap" if row.blocking_gap else ""
    return Notification(
        title=f"IDX Brief {row.date.isoformat()} — ACTION REQUIRED ({row.decisions})",
        message=f"{row.decisions} to decide{gap} — tap to open, then Acknowledge.",
        actions=(ACK_ACTION,),
        open_url=open_url,
    )


def run_alerter(argv: list[str]) -> str:
    """Mirrors scripts/record_override.py's subprocess helper. List argv, never a shell string.
    `check=False` -- a nonzero alerter exit is not this function's concern; `main` only cares
    about the printed result string (or a `FileNotFoundError` when alerter is not installed)."""
    return subprocess.run(argv, check=False, capture_output=True, text=True).stdout.strip()


def _default_ack(argv: Sequence[str]) -> int:
    from scripts import ack_callback

    return ack_callback.main(list(argv))


def _default_open(url: str) -> None:
    """Best-effort: `alerter` has no click-to-open flag (see `Notification.argv`), so a
    successful Acknowledge opens the brief here instead, via macOS's own `open(1)`. A failure
    to open must never block the acknowledgement itself -- `main` calls the ack callback either
    way."""
    subprocess.run(["open", url], check=False)


def main(
    argv: Sequence[str],
    *,
    run: Callable[[list[str]], str] | None = None,
    ack: Callable[[Sequence[str]], int] | None = None,
    opener: Callable[[str], None] | None = None,
) -> int:
    """Reads the row for `--date` out of `ledger/run_log.jsonl`, composes its notification, and
    dispatches it. Returns 0 in every case except an unreadable run log or a missing row for the
    date -- `main` must NEVER return non-zero merely because the operator ignored a
    notification (T-07-24: a missing `alerter` or an ignored notification is a non-event, not a
    pipeline failure)."""
    runner = run or run_alerter
    acker = ack or _default_ack
    opener = opener or _default_open

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, help="ISO date (YYYY-MM-DD) to notify for")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT, help="repo root")
    args = parser.parse_args(list(argv))

    try:
        day = dt.date.fromisoformat(args.date)
    except ValueError:
        print(f"--date must be an ISO date (YYYY-MM-DD): {args.date!r}", file=sys.stderr)
        return 1

    repo_root: Path = args.repo_root
    store = repo_root / RUN_LOG_PATH

    try:
        rows = read_run_log(store)
    except Exception as exc:  # noqa: BLE001 -- an unreadable log is this function's one failure
        print(f"notify: could not read run log at {store}: {exc}", file=sys.stderr)
        return 1

    row = next((r for r in rows if r.date == day), None)
    if row is None:
        print(f"notify: no run-log row for {day.isoformat()} in {store}", file=sys.stderr)
        return 1

    brief_path = repo_root / "reports" / "daily" / f"{day.isoformat()}.md"
    notification = compose(row, brief_path=brief_path if brief_path.exists() else None)

    if notification is None:
        print(f"notify: nothing to send for {day.isoformat()}")
        return 0

    try:
        result = runner(notification.argv())
    except FileNotFoundError:
        print(
            "notify: `alerter` not found -- install it with "
            "`brew install vjeantet/tap/alerter`; the run itself is unaffected",
            file=sys.stderr,
        )
        return 0

    if result == ACK_ACTION:
        if notification.open_url:
            opener(notification.open_url)
        acker(["--date", day.isoformat(), "--repo-root", str(repo_root)])
    # result in NON_ACTION_RESULTS, or empty: no dispatch -- a measurable non-read, not a failure.

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
