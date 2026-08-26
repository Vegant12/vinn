"""scripts/daily_engine.py -- the daily orchestrator. BRIEF-01/02, LEDGER-04/05.

The first "run everything for this date" entry point in this codebase. engine/triggers/engine.py
and engine/risk/engine.py are two separate CLIs, each opening its own connection; this composes
them, adds LEDGER-04's maturity scan and the brief/scorecard render, and makes one commit.

Order is fixed:
    1. triggers.write_date -- persists triggers / trigger_runs (Phase 5)
    2. risk.write_date     -- persists risk_verdicts (Phase 5)
    3. LEDGER-04           -- maturity scan, grade(), write the six graded fields back
    4. load_brief_inputs   -- read everything back out, including THIS run's RuleResults, which
                              are the only source from which a BRIEF-09 blocking gap can be
                              derived
    5. render_brief        -- pure function -> markdown
    6. render_scorecard    -- pure function -> markdown
    7. one git add + one git commit covering both files (and the ledger, when a grade landed)

ZERO TOKENS on a quiet day (BRIEF-02, blueprint 7.4): nothing in this script, or anywhere under
engine/brief/ or engine/ledger/, imports an LLM or MCP client. That is asserted by a test, not
merely intended.

Every step after the first is wrapped so its failure is RECORDED and the brief is still written.
A day without a brief is worse than a brief with a section saying the risk engine failed --
Phase 7's dead-man's switch alarms on absence, and a missing file is the loudest possible failure
mode for the one artifact this whole project exists to produce.
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

import psycopg

from engine.brief.load import load_brief_inputs
from engine.brief.render import MODEL_VERSION, render_brief
from engine.brief.scorecard import compute_scorecard, render_scorecard
from engine.etl import calendar, db
from engine.etl.announcements import JAKARTA_TZ
from engine.journal.cas import JournalLockUnavailable, journal_lock
from engine.ledger import grading, store
from engine.ledger.run_log_store import RUN_LOG_PATH, read_run_log, upsert_run_row
from engine.ops.heartbeat import STATUS_PATH, render_status_markdown
from engine.risk.engine import evaluate_date as evaluate_risk
from engine.risk.engine import write_date as write_risk
from engine.schema.run_log import RunLogRow, run_status
from engine.triggers.engine import TriggerRunOutcome
from engine.triggers.engine import evaluate_date as evaluate_triggers
from engine.triggers.engine import write_date as write_triggers
from scripts import notify_daily

REPO_ROOT = Path(__file__).resolve().parents[1]

T = TypeVar("T")


@dataclass(frozen=True)
class DailyRunOutcome:
    day: dt.date
    skipped: bool
    skip_reason: str | None
    quiet: bool
    decisions: int
    brief_path: Path | None
    brief_markdown: str
    scorecard_markdown: str
    graded: int
    skipped_grades: int
    committed: bool
    commit_sha: str | None
    errors: tuple[str, ...]


def brief_path_for(day: dt.date, *, repo_root: Path = REPO_ROOT) -> Path:
    """reports/daily/YYYY-MM-DD.md -- one file per trading day. A rerun overwrites it, which is
    what makes OPS-03's 'a rerun produces the same result rather than a duplicate' true here."""
    return repo_root / "reports" / "daily" / f"{day.isoformat()}.md"


def _empty_outcome(day: dt.date, *, skip_reason: str) -> DailyRunOutcome:
    return DailyRunOutcome(
        day=day,
        skipped=True,
        skip_reason=skip_reason,
        quiet=False,
        decisions=0,
        brief_path=None,
        brief_markdown="",
        scorecard_markdown="",
        graded=0,
        skipped_grades=0,
        committed=False,
        commit_sha=None,
        errors=(),
    )


def _push(repo_root: Path, *, branch: str = "main") -> None:
    """CR-01: `.github/workflows/daily-watchdog.yml` checks out the REMOTE repo -- it can only
    ever see commits that have actually reached `origin`. Without this, a healthy local run and
    a Mac that never woke up are indistinguishable to the watchdog: both leave the remote's
    `ledger/run_log.jsonl` unchanged. Failure-tolerant by design (the caller wraps this in
    `step()`) -- a push failure must not cost the day its local brief/commits, but it IS
    operationally equivalent to the run never having happened from OPS-04's point of view, so it
    must still surface loudly rather than being swallowed."""
    subprocess.run(
        ["git", "push", "origin", branch],
        cwd=repo_root, check=True, capture_output=True, text=True,
    )


def _commit_subject(day: dt.date, *, quiet: bool, decisions: int) -> str:
    state = "NO CHANGE" if quiet else f"ACTION REQUIRED ({decisions})"
    return f"brief(BRIEF-01): {day.isoformat()} {state}"


def _degraded_brief_markdown(
    day: dt.date, *, generated_at: dt.datetime, errors: Sequence[str]
) -> str:
    """The floor every trading day must clear: a committed file exists even when everything
    downstream of trigger/risk evaluation failed. BRIEF-01 has no exception for 'rendering
    itself broke'."""
    lines = [
        "---",
        f"model_version: {MODEL_VERSION}",
        f"generated_at: {generated_at.isoformat(timespec='seconds')}",
        "pipeline: daily-brief",
        "---",
        "",
        f"# {day.isoformat()} — BRIEF UNAVAILABLE",
        "",
        "This day's brief could not be assembled. Trigger and risk evaluation for this date "
        "may still have succeeded and be readable directly in Postgres — only the rendering "
        "step failed. Errors recorded for this run:",
        "",
    ]
    lines.extend(f"- {e}" for e in errors) if errors else lines.append("- (no error recorded)")
    lines.append("")
    return "\n".join(lines)


def _persist_run_log(
    *,
    repo_root: Path,
    row: RunLogRow,
    generated_at: dt.datetime,
) -> None:
    """OPS-02/OPS-07. Upsert this run's row, re-render reports/status.md from the whole log, and
    commit both.

    This is a SECOND commit, deliberately, after the brief's own commit. The row records
    `committed` and `commit_sha` of the brief commit -- facts that do not exist until that commit
    has been made, so the row cannot honestly ride inside it. The brief commit stays exactly one
    per day (DELIV-01 is about pushes, not commits); this adds one small ops commit alongside it.
    """
    run_log_path = repo_root / RUN_LOG_PATH
    upsert_run_row(run_log_path, row)

    status_path = repo_root / STATUS_PATH
    status_path.parent.mkdir(parents=True, exist_ok=True)
    with open(status_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_status_markdown(read_run_log(run_log_path), generated_at=generated_at))

    add_paths = [str(run_log_path.relative_to(repo_root)), str(status_path.relative_to(repo_root))]
    # Phase 8 / JRNL-02 (plan 08-10): this is daily_engine's SECOND git-committing path, and
    # plan 08-05's retrofit missed it -- it committed with no lock at all. `git commit` with no
    # pathspec commits the ENTIRE staged index, so an unlocked commit here could sweep a
    # concurrent commit_decision()'s staged positions/<T>.md + ledger/predictions.jsonl into an
    # `ops(OPS-02)` commit, under the wrong message and with no CAS re-validation. Same shared
    # advisory lock as _commit_brief() and record_override.py::commit_entry -- one lock path
    # (engine/journal/cas.py), never a second FileLock. The file writes above stay OUTSIDE it:
    # a refused commit must still leave the run recorded on disk for the next run to pick up,
    # or OPS-04's watchdog loses the signal. No push happens here, so nothing network-bound
    # holds the lock.
    try:
        with journal_lock(repo_root):
            subprocess.run(
                ["git", "add", *add_paths], cwd=repo_root, check=True,
                capture_output=True, text=True,
            )
            diff_check = subprocess.run(
                ["git", "diff", "--cached", "--quiet"], cwd=repo_root, capture_output=True
            )
            if diff_check.returncode != 0:
                subprocess.run(
                    ["git", "commit", "-m",
                     f"ops(OPS-02): {row.date.isoformat()} run {row.status}"],
                    cwd=repo_root, check=True, capture_output=True, text=True,
                )
    except JournalLockUnavailable as exc:
        # OPS-05, mirroring _commit_brief: re-raise with the date attached so step()'s recorded
        # message names which day's run-log commit was refused. On the trading-day path this
        # lands in DailyRunOutcome.errors via step("run-log", ...); on the skipped-day path the
        # caller's try/except prints it to stderr. Either way it is loud, never silent.
        raise JournalLockUnavailable(
            f"{row.date.isoformat()} run-log/status commit could not acquire the journal lock: "
            f"{exc}"
        ) from exc


def _build_run_log_row(
    *,
    day: dt.date,
    started_at: dt.datetime,
    finished_at: dt.datetime,
    skipped: bool,
    skip_reason: str | None,
    tickers_covered: tuple[str, ...],
    quiet: bool,
    decisions: int,
    blocking_gap: bool,
    graded: int,
    committed: bool,
    commit_sha: str | None,
    errors: tuple[str, ...],
) -> RunLogRow:
    return RunLogRow(
        schema_version=1,
        date=day,
        started_at=started_at,
        finished_at=finished_at,
        duration_s=(finished_at - started_at).total_seconds(),
        status=run_status(skipped=skipped, committed=committed, errors=errors),
        skip_reason=skip_reason,
        tickers_covered=tickers_covered,
        quiet=quiet,
        decisions=decisions,
        blocking_gap=blocking_gap,
        graded=graded,
        # BRIEF-02: this pipeline imports no LLM client at all. Zero is the honest value, and
        # OPS-02 requires the field to be present and honest rather than omitted.
        token_usage=0,
        committed=committed,
        commit_sha=commit_sha,
        errors=errors,
    )


def run_date(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    repo_root: Path = REPO_ROOT,
    generated_at: dt.datetime | None = None,
    dry_run: bool = False,
    notify: bool = True,
) -> DailyRunOutcome:
    """Compose triggers -> risk -> grading -> brief -> scorecard -> one commit for `day`.

    Every step after trigger evaluation is wrapped in `step()`, which records the exception in
    `errors` and lets the run continue -- a broken risk or grading step must not cost the day its
    brief. Only an unassemblable `BriefInputs` aborts the date (nothing to render at that point),
    matching the caller's per-date try/except in `main`.

    `notify=False` (WR-02): the desktop notification blocks for up to an hour on an
    action/error-day banner waiting for a real Acknowledge click. `main`'s `--start`/`--end`
    backfill sets this False for any multi-date run -- a range spanning even one such day would
    otherwise stall the whole backfill for a click that may not be physically possible to give
    once per date in the range.
    """
    started_at = dt.datetime.now(JAKARTA_TZ)

    if not calendar.is_trading_day(conn, day):
        outcome = _empty_outcome(day, skip_reason=f"{day.isoformat()} is not a trading day")
        if not dry_run:
            # OPS-02/OPS-09: a market holiday must still leave a SKIPPED row, otherwise the
            # OPS-04 watchdog cannot tell a holiday from a Mac that never woke.
            try:
                _persist_run_log(
                    repo_root=repo_root,
                    row=_build_run_log_row(
                        day=day, started_at=started_at, finished_at=dt.datetime.now(JAKARTA_TZ),
                        skipped=True, skip_reason=outcome.skip_reason, tickers_covered=(),
                        quiet=False, decisions=0, blocking_gap=False, graded=0,
                        committed=False, commit_sha=None, errors=(),
                    ),
                    generated_at=generated_at or dt.datetime.now(JAKARTA_TZ),
                )
                # CR-01: a SKIPPED row must reach the remote too, or the OPS-04 watchdog cannot
                # tell "holiday" from "Mac never woke" -- see _push's docstring.
                _push(repo_root)
            except Exception as exc:  # noqa: BLE001 -- a skip must still return cleanly
                print(f"{day.isoformat()}: failed to persist/push SKIPPED run-log row: {exc}",
                      file=sys.stderr)
        return outcome

    resolved_generated_at = generated_at or dt.datetime.now(JAKARTA_TZ)

    errors: list[str] = []

    def step(name: str, fn: Callable[[], T]) -> T | None:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 -- a broken step must not cost the day its brief
            errors.append(f"{name}: {exc}")
            return None

    trigger_outcome: TriggerRunOutcome | None = step(
        "triggers",
        lambda: evaluate_triggers(conn, day=day) if dry_run else write_triggers(conn, day=day),
    )
    step(
        "risk",
        lambda: evaluate_risk(conn, day=day) if dry_run else write_risk(conn, day=day),
    )

    ledger_path = repo_root / store.LEDGER_PATH

    ledger_rows = store.read_predictions()
    grading_outcome = step(
        "grading", lambda: grading.grade_matured(conn, ledger_rows, today=day)
    )
    if grading_outcome is not None and grading_outcome.graded and not dry_run:
        step(
            "ledger-write",
            lambda: store.write_graded_fields(
                ledger_path,
                {g.prediction.id: g.patch() for g in grading_outcome.graded},
            ),
        )
        ledger_rows = store.read_predictions()  # re-read so this run's scorecard sees the grades

    rule_results = trigger_outcome.results if trigger_outcome is not None else None

    inputs = step(
        "load_brief_inputs",
        lambda: load_brief_inputs(
            conn,
            day=day,
            generated_at=resolved_generated_at,
            grading=grading_outcome,
            rule_results=rule_results,
            repo_root=repo_root,
        ),
    )
    brief_md = step("render_brief", lambda: render_brief(inputs)) if inputs is not None else None
    if brief_md is None:
        brief_md = _degraded_brief_markdown(day, generated_at=resolved_generated_at, errors=errors)

    scorecard_md = step(
        "scorecard",
        lambda: render_scorecard(
            compute_scorecard(rows=ledger_rows, scale=store.load_conviction_scale()),
            generated_at=resolved_generated_at,
        ),
    ) or ""

    graded_count = len(grading_outcome.graded) if grading_outcome is not None else 0
    skipped_grades = len(grading_outcome.skipped) if grading_outcome is not None else 0
    quiet = inputs.is_quiet if inputs is not None else False
    decisions = (len(inputs.decisions_needed) + len(inputs.breaches)) if inputs is not None else 0

    if dry_run:
        return DailyRunOutcome(
            day=day,
            skipped=False,
            skip_reason=None,
            quiet=quiet,
            decisions=decisions,
            brief_path=None,
            brief_markdown=brief_md,
            scorecard_markdown=scorecard_md,
            graded=graded_count,
            skipped_grades=skipped_grades,
            committed=False,
            commit_sha=None,
            errors=tuple(errors),
        )

    brief_path = brief_path_for(day, repo_root=repo_root)
    brief_path.parent.mkdir(parents=True, exist_ok=True)
    with open(brief_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(brief_md)

    scorecard_path = repo_root / "reports" / "scorecard.md"
    if scorecard_md:
        scorecard_path.parent.mkdir(parents=True, exist_ok=True)
        with open(scorecard_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(scorecard_md)

    add_paths = [str(brief_path.relative_to(repo_root))]
    if scorecard_md and scorecard_path.exists():
        add_paths.append(str(scorecard_path.relative_to(repo_root)))
    if ledger_path.exists():
        add_paths.append(str(ledger_path.relative_to(repo_root)))

    def _commit_brief() -> tuple[bool, str | None]:
        # Phase 8 / D-02/D-03: idx-journal writes to THIS working tree. Both writers stage
        # ledger/predictions.jsonl, so an interleaved `git add` here and in commit_decision() would
        # let one process's staged content land in the other's commit. The advisory lock in
        # engine/journal/cas.py is shared by every writer of this tree. Push stays outside it --
        # network I/O must not hold a lock an interactive tool call is waiting on.
        try:
            with journal_lock(repo_root):
                subprocess.run(
                    ["git", "add", *add_paths], cwd=repo_root, check=True,
                    capture_output=True, text=True,
                )

                diff_check = subprocess.run(
                    ["git", "diff", "--cached", "--quiet"], cwd=repo_root, capture_output=True
                )
                if diff_check.returncode == 0:
                    return False, None

                subject = _commit_subject(day, quiet=quiet, decisions=decisions)
                subprocess.run(
                    ["git", "commit", "-m", subject],
                    cwd=repo_root,
                    check=True,
                    capture_output=True,
                    text=True,
                )
                sha = subprocess.run(
                    ["git", "rev-parse", "--short", "HEAD"],
                    cwd=repo_root,
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout.strip()
                return True, sha
        except JournalLockUnavailable as exc:
            # A partial run is surfaced as loudly as a failed one (OPS-05): re-raise with the
            # date attached so `step()`'s recorded message names which day's commit was refused,
            # not just "the lock timed out" with no context.
            raise JournalLockUnavailable(
                f"{day.isoformat()} brief/ledger commit could not acquire the journal lock: {exc}"
            ) from exc

    commit_result = step("commit", _commit_brief)
    committed, commit_sha = commit_result if commit_result is not None else (False, None)

    tickers_covered = (
        tuple(sorted(trigger_outcome.results)) if trigger_outcome is not None else ()
    )
    blocking_gap = bool(inputs.gaps.blocking) if inputs is not None else False
    finished_at = dt.datetime.now(JAKARTA_TZ)
    # `errors` is snapshotted BEFORE the run-log step runs, so a run-log failure appears in
    # the returned DailyRunOutcome.errors but not inside the row it failed to write -- which
    # is correct, since that row does not exist.
    step(
        "run-log",
        lambda: _persist_run_log(
            repo_root=repo_root,
            row=_build_run_log_row(
                day=day, started_at=started_at, finished_at=finished_at,
                skipped=False, skip_reason=None, tickers_covered=tickers_covered,
                quiet=quiet, decisions=decisions, blocking_gap=blocking_gap,
                graded=graded_count, committed=committed, commit_sha=commit_sha,
                errors=tuple(errors),
            ),
            generated_at=resolved_generated_at,
        ),
    )

    # CR-01: push whatever this run committed (brief + run-log) to the remote now. See _push's
    # docstring for why this is load-bearing for OPS-04, not cosmetic.
    step("push", lambda: _push(repo_root))

    # DELIV-01: exactly one notification per run, fired here and nowhere else -- never inside a
    # trigger loop, since one notification per trigger is precisely what DELIV-01 forbids.
    # Wrapped in step() like every other non-first step: a broken notifier must not cost the day
    # its brief. Runs AFTER the run-log step because the notifier reads the row it describes out
    # of ledger/run_log.jsonl. Suppressed for a multi-date backfill (WR-02) -- see `notify`'s
    # docstring on run_date.
    if notify:
        notify_rc = step(
            "notify",
            lambda: notify_daily.main(
                ["--date", day.isoformat(), "--repo-root", str(repo_root)]
            ),
        )
        # IN-02: notify_daily.main communicates some failures via return code, not exception
        # (e.g. "no run-log row for <date>") -- step() only catches raises, so a non-zero exit
        # would otherwise vanish silently instead of appearing in errors like every other step.
        if notify_rc:
            errors.append(f"notify: exit code {notify_rc}")

    return DailyRunOutcome(
        day=day,
        skipped=False,
        skip_reason=None,
        quiet=quiet,
        decisions=decisions,
        brief_path=brief_path,
        brief_markdown=brief_md,
        scorecard_markdown=scorecard_md,
        graded=graded_count,
        skipped_grades=skipped_grades,
        committed=committed,
        commit_sha=commit_sha,
        errors=tuple(errors),
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python scripts/daily_engine.py",
        description="BRIEF-01/02, LEDGER-04/05: compose the trigger engine, the risk engine, "
        "LEDGER-04's maturity scan and the brief/scorecard render into one committed run "
        "for a trading date (or a range of trading dates).",
    )
    parser.add_argument("--date", type=str, default=None, help="YYYY-MM-DD, a single date")
    parser.add_argument(
        "--start", type=str, default=None, help="YYYY-MM-DD, start of a date range"
    )
    parser.add_argument("--end", type=str, default=None, help="YYYY-MM-DD, end of a date range")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="evaluate and print a summary, writing nothing",
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    return parser.parse_args(argv)


def _summarize(outcome: DailyRunOutcome) -> str:
    if outcome.skipped:
        return f"{outcome.day.isoformat()} skipped: {outcome.skip_reason}"
    return (
        f"{outcome.day.isoformat()} quiet={outcome.quiet} decisions={outcome.decisions} "
        f"graded={outcome.graded} skipped_grades={outcome.skipped_grades} "
        f"committed={outcome.committed} errors={len(outcome.errors)}"
    )


def main(argv: Sequence[str]) -> int:
    """One line per evaluated date. Returns 1 if any date raised, after attempting every other
    date -- one bad date must not silently abort the rest of the run, mirroring
    engine/triggers/engine.py::main and engine/risk/engine.py::main's own per-date try/except
    loops. The connection is opened once, via the ETL package's db.connect() helper, and reused
    across every date in the run."""
    args = _parse_args(list(argv[1:]))

    if not args.date and not (args.start and args.end):
        print("one of --date or --start/--end is required")
        return 1

    had_error = False
    with db.connect(args.dsn) as conn:
        if args.date:
            dates = [dt.date.fromisoformat(args.date)]
        else:
            start = dt.date.fromisoformat(args.start)
            end = dt.date.fromisoformat(args.end)
            dates = calendar.trading_days_between(conn, start, end)

        # WR-02: a multi-date backfill never notifies -- see run_date's `notify` docstring.
        notify = len(dates) <= 1

        for day in dates:
            try:
                outcome = run_date(conn, day=day, dry_run=args.dry_run, notify=notify)
                print(_summarize(outcome))
                if outcome.errors:
                    had_error = True
            except Exception as exc:  # noqa: BLE001 -- one bad date must not abort the rest
                print(f"{day.isoformat()}: ERROR {exc}")
                had_error = True

    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
