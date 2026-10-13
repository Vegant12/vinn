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

Phone push (Phase 26, DELIV-05): `to_phone` is a second pure projection of the same
Notification -- headline + link only (D-08). Known gap (D-09): phone read-rate is not measured;
`ack_at` stays Mac-only and a phone failure never changes the return code.
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from engine.delivery.push import PhonePush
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

# Planner decision 1 (operator confirms in Plan 08): the roadmap says no notification on quiet
# days and the DELIV-02 quiet banner was never observed live, so the phone push fires on action
# days and PARTIAL/FAILED only. Quiet-vs-broken is covered because failures push and the GH
# daily watchdog alerts on absence. Flipping this is a one-line, safe change.
PHONE_PUSH_QUIET_DAYS = False
BRIEF_URL_TEMPLATE = "https://github.com/Vegant12/vinn/blob/main/reports/daily/{date}.md"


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


def to_phone(
    notification: Notification | None, row: RunLogRow, *, brief_url: str | None
) -> PhonePush | None:
    """Pure. Headline + link only (D-08): counts, never tickers, sizes or error text."""
    if notification is None or row.status == "SKIPPED":
        return None
    if row.status in ("PARTIAL", "FAILED"):
        return PhonePush(
            title=notification.title,
            body=f"{len(row.errors)} step(s) failed",
            click_url=brief_url,
            priority="high",
        )
    if notification.actions == ():
        if not PHONE_PUSH_QUIET_DAYS:
            return None
        return PhonePush(
            title=notification.title,
            body="No triggers, no risk breaches. Nothing to do.",
            click_url=None,
        )
    return PhonePush(title=notification.title, body=notification.message, click_url=brief_url)


def _default_phone_send(push: PhonePush) -> bool:
    import os

    if os.environ.get("IDX_PUSH_CHANNEL", "none").strip().lower() in ("", "none"):
        return False
    from engine.config import get_settings
    from engine.delivery.push import send

    return send(push, settings=get_settings())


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
    phone_send: Callable[[PhonePush], bool] | None = None,
) -> int:
    """Reads the row for `--date` out of `ledger/run_log.jsonl`, composes its notification, and
    dispatches it. Returns 0 in every case except an unreadable run log or a missing row for the
    date -- `main` must NEVER return non-zero merely because the operator ignored a
    notification (T-07-24: a missing `alerter` or an ignored notification is a non-event, not a
    pipeline failure)."""
    runner = run or run_alerter
    acker = ack or _default_ack
    opener = opener or _default_open
    phoner = phone_send or _default_phone_send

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

    brief_url = BRIEF_URL_TEMPLATE.format(date=day.isoformat())
    phone = to_phone(notification, row, brief_url=brief_url)
    if phone is not None:
        try:
            phoner(phone)
        except Exception as exc:  # noqa: BLE001 -- D-09/T-07-24: phone never changes the outcome
            print(f"notify: phone push failed ({type(exc).__name__})", file=sys.stderr)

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
