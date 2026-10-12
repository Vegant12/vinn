"""scripts/daily_engine.py -- the daily orchestrator. BRIEF-01/02, LEDGER-04/05.

The first "run everything for this date" entry point in this codebase. engine/triggers/engine.py
and engine/risk/engine.py are two separate CLIs, each opening its own connection; this composes
them, adds LEDGER-04's maturity scan and the brief/scorecard render, and makes one commit.

Order is fixed:
    0. ingest (ingest=True only) -- ihsg top-up BEFORE the trading-day gate, then
       ohlcv_flow / ticker_flags / announcements / reconcile / adjust / indicators after it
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
import functools
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

import psycopg

from engine.analysis.budget import (
    BudgetExceeded,
    LlmCeilingError,
    assert_budget_available,
    load_ceilings,
)
from engine.analysis.cooling_off import (
    CoolingOffVerdict,
    evaluate_cooling_off,
    load_trading_days_since,
)
from engine.analysis.dispatch import DispatchOutcome, dispatch
from engine.analysis.miscalibration import (
    EscalationStats,
    load_escalation_stats,
    write_miscalibration_report,
)
from engine.analysis.routing import DispatchPlan, load_routing, plan_dispatch
from engine.brief.load import load_brief_inputs
from engine.brief.render import MODEL_VERSION, render_brief
from engine.brief.scorecard import compute_scorecard, render_scorecard
from engine.compute import adjust, indicators
from engine.config import Settings, load_settings
from engine.etl import (
    announcements,
    calendar,
    db,
    ihsg,
    ohlcv_flow,
    reconcile,
    run_log,
    ticker_flags,
)
from engine.etl.announcements import JAKARTA_TZ
from engine.journal.backend import FileChange, JournalBackend, LocalCloneBackend
from engine.journal.cas import JournalLockUnavailable
from engine.ledger import grading, store
from engine.ledger.run_log_store import RUN_LOG_PATH, read_run_log, upsert_run_row
from engine.ops.heartbeat import STATUS_PATH, render_status_markdown
from engine.risk.engine import evaluate_date as evaluate_risk
from engine.risk.engine import load_holdings
from engine.risk.engine import write_date as write_risk
from engine.schema.run_log import RUN_LOG_TIMING_FIELDS, RunLogRow, run_status
from engine.schema.tracked_universe import load_tracked_universe
from engine.schema.trigger import TriggerRow
from engine.ta import store as ta_store
from engine.triggers.engine import TriggerRunOutcome
from engine.triggers.engine import evaluate_date as evaluate_triggers
from engine.triggers.engine import write_date as write_triggers

# D-03 / 09-RESEARCH.md Pitfall 4: check_journal is called as a plain Python function,
# deliberately -- never through a `claude -p` subprocess. Calling it through a token-spending
# subprocess would spend real tokens to answer a question code can answer directly, which is
# the exact judgment/compute boundary violation CLAUDE.md's four-plane rule forbids.
from mcp_servers.idx_journal.health import check_journal
from scripts import notify_daily

REPO_ROOT = Path(__file__).resolve().parents[1]

T = TypeVar("T")

# -----------------------------------------------------------------------
# Phase 11 / OPS-01, D-04: the ingestion + compute half of the daily chain.
#
# These run IN-PROCESS inside run_date's existing step() wrapper -- not as a shell addition
# to run_daily.sh, and not as subprocesses. One Python process, one run-log row, one failure
# channel. Each runner calls the module's own public callable with the same arguments
# RUNBOOK.md's "daily-cadence subset" recipe passes on the command line; no ETL or compute
# module is refactored for this (D-04).
#
# Failure semantics (D-05/D-06), and they are deliberate:
#   - EXPECTED degradation (a Cloudflare STALE, a PARTIAL window, one bad ticker) never
#     reaches `errors`. It is already recorded in etl_run_log, and engine/brief/load.py's
#     load_stale_feeds() turns that into a DEGRADED gap in today's brief. Silent
#     operationally, visible in the brief -- exactly OPS-06's ~1-alert-per-week budget.
#   - An UNEXPECTED raise (dead database, import error, bad config) escapes to step(), lands
#     in `errors`, and run_status() makes the day PARTIAL/FAILED -> Phase 7's existing
#     OPS-05 alert condition. No third failure-recording path is invented.
# -----------------------------------------------------------------------

# engine/etl/ihsg.py::_parse_args --period default. VALID_CHART_PERIODS caps at "1Y", which
# is why D-01's historical catch-up is a separate operator-run script, not this step.
IHSG_TOP_UP_PERIOD = "1M"
# RUNBOOK.md "daily-cadence subset": announcements --start <yesterday> --end <today>
ANNOUNCEMENTS_LOOKBACK_DAYS = 1
# engine/etl/reconcile.py::_parse_args: --start defaults to --end minus 30 days. Matched
# here rather than re-picked, so the scheduled step and the manual CLI cover one window.
RECONCILE_WINDOW_DAYS = 30
# etl_run_log.source values for the two compute steps. engine/brief/gaps.py's
# FEED_TO_NAMESPACES already declares "indicators"; plan 11-02 adds "adjust".
ADJUST_SOURCE = "adjust"
INDICATORS_SOURCE = "indicators"
# Phase 21 / Pattern 8: run_key = day.isoformat(). engine.brief.gaps.FEED_TO_NAMESPACES maps it
# to () so a PARTIAL row stays in etl_run_log and adds no brief gap (D-21-15).
TA_PIVOTS_SOURCE = "ta_pivots"


@dataclass(frozen=True)
class DataStepContext:
    """Everything the ETL/compute runners need. `conn` is the connection run_date already
    holds -- no runner opens a second one, matching how evaluate_triggers / write_risk are
    called with the same conn."""

    conn: psycopg.Connection[Any]
    settings: Settings
    day: dt.date
    tickers: tuple[str, ...]
    as_of: dt.date


def _data_step_context(conn: psycopg.Connection[Any], *, day: dt.date) -> DataStepContext:
    return DataStepContext(
        conn=conn,
        settings=load_settings(),
        day=day,
        tickers=load_tracked_universe().codes(),
        as_of=day,
    )


def _data_step_ihsg(ctx: DataStepContext) -> object:
    """DATA-08's oracle. Called BEFORE the trading-day gate (see run_date) because
    calendar.is_trading_day raises CalendarRangeError for any date past index_daily's max."""
    return ihsg.top_up(
        ctx.conn,
        ihsg.FETCHER_FACTORY(ctx.settings),
        as_of=ctx.as_of,
        period=IHSG_TOP_UP_PERIOD,
    )


def _data_step_ohlcv_flow(ctx: DataStepContext) -> object:
    return ohlcv_flow.run_for_date(
        ctx.conn,
        ohlcv_flow.FETCHER_FACTORY(ctx.settings),
        ctx.day,
        tickers=ctx.tickers,
        as_of=ctx.as_of,
    )


def _data_step_ticker_flags(ctx: DataStepContext) -> object:
    return ticker_flags.run_for_date(
        ctx.conn,
        ticker_flags.FETCHER_FACTORY(ctx.settings),
        ctx.day,
        tickers=ctx.tickers,
        as_of=ctx.as_of,
    )


def _data_step_announcements(ctx: DataStepContext) -> object:
    return announcements.run_for_window(
        ctx.conn,
        announcements.FETCHER_FACTORY(ctx.settings),
        date_from=ctx.day - dt.timedelta(days=ANNOUNCEMENTS_LOOKBACK_DAYS),
        date_to=ctx.day,
        tickers=ctx.tickers,
        as_of=ctx.as_of,
    )


def _data_step_reconcile(ctx: DataStepContext) -> object:
    """DATA-18 cross-check, not a write-of-record: it never sources a fact, it only reports
    IDX-vs-yfinance divergence as a stored number. Needs no fetcher (yfinance is its own
    client)."""
    return reconcile.backfill(
        ctx.conn,
        tickers=ctx.tickers,
        start=ctx.day - dt.timedelta(days=RECONCILE_WINDOW_DAYS),
        end=ctx.day,
    )


def _data_step_adjust(ctx: DataStepContext) -> object:
    """DATA-06/DATA-07. write_adj_factors recomputes adj_factor for a ticker's ENTIRE ohlcv
    history -- there is no date range -- so this step is self-healing: the first run after an
    ingest fills every NULL that ever existed for the tracked universe.

    MUST run before _data_step_indicators: adjust.adjusted_bars() raises AdjustmentError on a
    NULL adj_factor, and every row ohlcv_flow just inserted has one.

    One etl_run_log row per DAY (not per ticker), keyed on the plain ISO date, so
    engine/brief/load.py's default `_match_exact_day` matcher recognises it with no change to
    _SOURCE_MATCHERS. A per-ticker failure is a PARTIAL row, never a raise (D-06).
    """
    written = 0
    failed: list[str] = []
    with run_log.run(
        ctx.conn, source=ADJUST_SOURCE, run_key=ctx.day.isoformat(), skip_if_done=False
    ) as handle:
        for ticker in ctx.tickers:
            try:
                written += adjust.write_adj_factors(ctx.conn, ticker=ticker)
            except Exception as exc:  # noqa: BLE001 -- one bad ticker must not abort the rest
                failed.append(f"{ticker}: {type(exc).__name__}: {exc}")
        handle.rows_written = written
        if failed:
            handle.status = "PARTIAL"
            handle.detail = {"failed": failed}
    return {"source": ADJUST_SOURCE, "rows_written": written, "failed": tuple(failed)}


def _data_step_indicators(ctx: DataStepContext) -> object:
    """IND-01/03/06 for this date only. compute_indicators resolves its own warm-up start
    (WARMUP_ROWS=260 prior ohlcv rows), so a single-day [start, end] still produces a correct
    sma200 and 52-week structure. The HISTORICAL gap is closed by the one-time catch-up
    (scripts/catchup_phase11.py, D-03), not by widening this window -- the daily job stays
    small and fast (D-02)."""
    written = 0
    failed: list[str] = []
    with run_log.run(
        ctx.conn, source=INDICATORS_SOURCE, run_key=ctx.day.isoformat(), skip_if_done=False
    ) as handle:
        for ticker in ctx.tickers:
            try:
                written += indicators.write_indicators(
                    ctx.conn, ticker=ticker, start=ctx.day, end=ctx.day, as_of=ctx.as_of
                )
            except Exception as exc:  # noqa: BLE001 -- one bad ticker must not abort the rest
                failed.append(f"{ticker}: {type(exc).__name__}: {exc}")
        handle.rows_written = written
        if failed:
            handle.status = "PARTIAL"
            handle.detail = {"failed": failed}
    return {"source": INDICATORS_SOURCE, "rows_written": written, "failed": tuple(failed)}


def _data_step_ta_pivots(ctx: DataStepContext) -> object:
    """TA-01 pivots for every timeframe as of the run date. It needs adjusted bars, so it MUST
    run after adjust and indicators. write_ta_pivots is a full per-ticker replace, so this step
    is self-healing after an adj_factor recompute. A per-ticker failure is PARTIAL, never a
    raise (D-06)."""
    written = 0
    failed: list[str] = []
    with run_log.run(
        ctx.conn, source=TA_PIVOTS_SOURCE, run_key=ctx.day.isoformat(), skip_if_done=False
    ) as handle:
        for ticker in ctx.tickers:
            try:
                written += sum(
                    ta_store.write_ta_pivots(ctx.conn, ticker=ticker, as_of=ctx.as_of).values()
                )
            except Exception as exc:  # noqa: BLE001 -- one bad ticker must not abort the rest
                failed.append(f"{ticker}: {type(exc).__name__}: {exc}")
        handle.rows_written = written
        if failed:
            handle.status = "PARTIAL"
            handle.detail = {"failed": failed}
    return {"source": TA_PIVOTS_SOURCE, "rows_written": written, "failed": tuple(failed)}


# ORDER IS LOAD-BEARING, three ways:
#   ohlcv_flow before adjust/indicators -- they read the bars it writes;
#   adjust before indicators            -- indicators calls adjusted_bars(), which raises
#                                          AdjustmentError on the NULL adj_factor ohlcv_flow
#                                          just inserted;
#   adjust/indicators before ta_pivots -- write_ta_pivots reads adjusted_bars().
# `ihsg` is absent on purpose: it runs pre-gate in run_date, before is_trading_day can
# answer at all. Kept as a module-level tuple, mirroring scripts/backfill_phase3.py's
# STAGE_RUNNERS, so a test can assert the order and monkeypatch a single entry.
DATA_STEPS: tuple[tuple[str, Callable[[DataStepContext], object]], ...] = (
    ("ohlcv_flow", _data_step_ohlcv_flow),
    ("ticker_flags", _data_step_ticker_flags),
    ("announcements", _data_step_announcements),
    ("reconcile", _data_step_reconcile),
    ("adjust", _data_step_adjust),
    ("indicators", _data_step_indicators),
    ("ta_pivots", _data_step_ta_pivots),
)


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


def _empty_outcome(
    day: dt.date,
    *,
    skip_reason: str | None,
    errors: tuple[str, ...] = (),
    skipped: bool = True,
) -> DailyRunOutcome:
    return DailyRunOutcome(
        day=day,
        skipped=skipped,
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
        errors=errors,
    )


def _exc_detail(exc: BaseException) -> str:
    """git-push-fails-under-launchd (2026-09-18): `subprocess.CalledProcessError.__str__`
    renders ONLY `"Command [...] returned non-zero exit status N."` -- never `.stderr`, even
    though `subprocess.run(..., capture_output=True)` already captured it. Every exception
    logged by `step()` and `_finish_without_brief` used bare `f"...: {exc}"`, which is why a
    real, self-explanatory git error ("remote: Repository not found.") was silently
    discarded in favor of an uninformative exit code, turning a one-line diagnosis into a
    multi-step debug session. Routed through here so any future subprocess failure is
    diagnosable straight from the log."""
    stderr = getattr(exc, "stderr", None)
    if stderr:
        return f"{exc}: {stderr.strip() if isinstance(stderr, str) else stderr!r}"
    return str(exc)


def _journal_backend(repo_root: Path) -> JournalBackend:
    """Phase 15 / JRNL-09: the ONE place daily_engine obtains its journal writer. A module-level
    seam (not a constructor call inline at each site) so tests can inject a backend without
    mocking git. The Mac's clone is a cache of origin/main that re-validates before every write."""
    return LocalCloneBackend(repo_root)


def _a2_ta_check(
    conn: psycopg.Connection[Any], repo_root: Path
) -> Callable[[str, str, dt.date], tuple[str, ...]]:
    """Phase 25 / PIPE-20 (D-25-05). Post-A2 numeric-equality guard.

    Reads the A2 artifact just committed (stdio idx-journal writes through LocalCloneBackend, so it
    is at HEAD) and verifies every TA finding against a recompute. Imports are lazy so the
    quiet-day brief path imports no extra compute modules."""

    def check(ticker: str, agent_id: str, day: dt.date) -> tuple[str, ...]:
        if agent_id != "A2":
            return ()
        from engine.analysis.artifact_io import artifact_rel_path, parse_artifact
        from engine.analysis.ta_evidence_check import verify_ta_findings_live

        rel = artifact_rel_path(ticker=ticker, date=day, agent_id="A2")
        raw = _journal_backend(repo_root).read_file(rel, at="HEAD")
        if raw is None:
            return (f"PIPE-20: no committed A2 artifact at HEAD:{rel}; nothing to verify",)
        return tuple(verify_ta_findings_live(conn, parse_artifact(raw.decode("utf-8"))))

    return check


def _r3_citation_audit(
    repo_root: Path,
) -> Callable[[str, dt.date, tuple[str, ...]], tuple[str, ...]]:
    """Phase 25 gap WR-01 (D-25-05 backstop). After R3 commits, prove it cited only analysts
    that passed today's dispatch-time checks. Read-only; imports are lazy so the quiet-day
    brief path imports nothing extra."""

    def check(ticker: str, day: dt.date, citable: tuple[str, ...]) -> tuple[str, ...]:
        from engine.analysis.artifact_io import artifact_rel_path, parse_artifact

        rel = artifact_rel_path(ticker=ticker, date=day, agent_id="R3")
        raw = _journal_backend(repo_root).read_file(rel, at="HEAD")
        if raw is None:
            return ()
        art = parse_artifact(raw.decode("utf-8"))
        excluded = sorted({c.agent_id for c in art.citations} - set(citable))
        if not excluded:
            return ()
        return (
            f"PIPE-20 R3 cited excluded analyst(s) {excluded}: only {sorted(citable)} passed "
            f"today's dispatch-time checks; HEAD:{rel} rests on unverified evidence",
        )

    return check


def _file_changes(repo_root: Path, rel_paths: Sequence[str]) -> list[FileChange]:
    """Bytes as they stand on disk right now -- callers write their files first (a refused commit
    must still leave the run recorded on disk), then hand the same bytes to the backend."""
    return [FileChange(p, (repo_root / p).read_bytes()) for p in rel_paths]


def _ledger_rows_at_head(backend: JournalBackend) -> tuple[Any, ...]:
    """Phase 15 / D-01: grade from COMMITTED truth, not the working tree. After a rolled-back
    grading commit the working tree still holds graded rows; grading from it would skip them and
    they would never be committed. Grading from HEAD regrades them and supersedes the stale
    working-tree bytes rather than double-applying."""
    rel = store.LEDGER_PATH.as_posix()
    raw = backend.read_file(rel, at="HEAD")
    if raw is None:
        return ()
    return store.parse_predictions(raw.decode("utf-8"), source=f"HEAD:{rel}")


def _push(repo_root: Path, *, branch: str = "main") -> None:
    """CR-01: `.github/workflows/daily-watchdog.yml` checks out the REMOTE repo -- it can only
    ever see commits that have actually reached `origin`. Without this, a healthy local run and
    a Mac that never woke up are indistinguishable to the watchdog: both leave the remote's
    `ledger/run_log.jsonl` unchanged. Failure-tolerant by design (the caller wraps this in
    `step()`) -- a push failure must not cost the day its local brief/commits, but it IS
    operationally equivalent to the run never having happened from OPS-04's point of view, so it
    must still surface loudly rather than being swallowed.

    Since Phase 15 every daily_engine commit pushes itself through LocalCloneBackend (and rolls
    back if it cannot); this trailing push is now a catch-all that carries any commits other
    writers left unpushed -- idx-journal's push-tolerant writes.py commits keep that behaviour
    until Phase 16 (D-02)."""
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


def _committed_run_row(repo_root: Path, day: dt.date) -> RunLogRow | None:
    """OPS-03 (plan 12-03 D-01). The run-log row for `day` as it exists in git HEAD, or None when
    HEAD has no run log, no row for that date, or is unreadable.

    Anchored on HEAD, not on the working-tree file, because the question _persist_run_log needs
    answered is "does git history already hold this row?" -- and the working-tree file has already
    been rewritten by this very run. HEAD-anchoring also keeps the refused-commit case correct: if
    an earlier invocation's commit was blocked by a held journal lock, HEAD has no row for the date
    and the next run commits rather than suppressing forever.
    """
    proc = subprocess.run(
        ["git", "show", f"HEAD:{RUN_LOG_PATH.as_posix()}"],
        cwd=repo_root, capture_output=True, text=True,
    )
    if proc.returncode != 0:          # no HEAD yet, or the path is absent in HEAD
        return None
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        try:
            candidate = RunLogRow.model_validate_json(line)
        except Exception:  # noqa: BLE001 -- a malformed historical row must never block a commit
            continue
        if candidate.date == day:
            return candidate
    return None


def _same_run_row_ignoring_timing(left: RunLogRow, right: RunLogRow) -> bool:
    """OPS-03 (plan 12-03 D-01). Equality on every RunLogRow field EXCEPT the three wall-clock
    fields in RUN_LOG_TIMING_FIELDS, which differ on every invocation by construction and are the
    sole reason a rerun's row was never byte-identical. Every other field -- including any field
    added to RunLogRow in future -- is compared, so an unclassified new field causes a commit
    rather than a silent suppression."""
    left_fields = left.model_dump()
    right_fields = right.model_dump()
    for name in RUN_LOG_TIMING_FIELDS:
        left_fields.pop(name, None)
        right_fields.pop(name, None)
    return left_fields == right_fields


def _persist_run_log(
    *,
    repo_root: Path,
    row: RunLogRow,
    generated_at: dt.datetime,
    escalation: EscalationStats | None = None,
) -> None:
    """OPS-02/OPS-07. Upsert this run's row, re-render reports/status.md from the whole log, and
    commit both.

    This is a SECOND commit, deliberately, after the brief's own commit. The row records
    `committed` and `commit_sha` of the brief commit -- facts that do not exist until that commit
    has been made, so the row cannot honestly ride inside it. The brief commit stays exactly one
    per day (DELIV-01 is about pushes, not commits); this adds one small ops commit alongside it.

    `escalation` (PIPE-16, D-11) is keyword-only with a `None` default: the SKIPPED-day call site
    has no stats to pass, and every pre-existing caller/test keeps working unchanged. When
    supplied, `render_status_markdown` appends the "## Escalation rate (KPI)" section.
    """
    run_log_path = repo_root / RUN_LOG_PATH
    prior_committed = _committed_run_row(repo_root, row.date)
    upsert_run_row(run_log_path, row)

    rows = read_run_log(run_log_path)
    effective_row = next((r for r in rows if r.date == row.date), row)

    status_path = repo_root / STATUS_PATH
    status_path.parent.mkdir(parents=True, exist_ok=True)
    with open(status_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            render_status_markdown(rows, generated_at=generated_at, escalation=escalation)
        )

    # OPS-03 (plan 12-03 D-01): "a rerun for the same date produces the same result". Both files
    # above are ALWAYS written -- the run log and status page always reflect the latest run's
    # timing. But git history only gains a commit when something meaningful changed. The three
    # wall-clock fields differ on every invocation by construction, so the `git diff --cached
    # --quiet` check below could never suppress the rerun's ops(OPS-02) commit, and a rerun
    # produced a brand-new sha every time.
    #
    # `git add` is skipped ENTIRELY on the suppressed path rather than staged-then-reverted:
    # _commit_brief's `git commit -m` carries no pathspec and therefore commits the whole index,
    # so a staged-but-suppressed run_log.jsonl would be swept into the next brief(BRIEF-01) commit
    # under the wrong subject. Unstaged content cannot be. The files stay modified-but-unstaged
    # until the next run whose row differs meaningfully, which stages and commits both -- the
    # working tree self-heals rather than drifting.
    if prior_committed is not None and _same_run_row_ignoring_timing(
        prior_committed, effective_row
    ):
        return

    add_paths = [str(run_log_path.relative_to(repo_root)), str(status_path.relative_to(repo_root))]
    # Phase 15 / JRNL-09: the backend holds the shared journal lock for the CAS re-check + commit,
    # commits only these two paths (pathspec -- it can no longer sweep another writer's staged
    # file), and fetches/pushes outside the lock. On push failure it rolls the commit back (D-01),
    # leaving both files modified-but-unstaged -- exactly the self-heal state the OPS-03
    # suppression comment above documents; `_committed_run_row` (HEAD-anchored) then sees no row
    # for the date, so the next run commits rather than suppressing. The file writes above stay
    # OUTSIDE the lock: a refused commit must still leave the run recorded on disk.
    backend = _journal_backend(repo_root)
    try:
        head, _ = backend.read_head(add_paths[0])
        backend.commit(
            _file_changes(repo_root, add_paths),
            expected_head=head,
            message=f"ops(OPS-02): {row.date.isoformat()} run {row.status}",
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
    token_usage: int = 0,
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
        # D-09 / PIPE-15: this is now a LIVE SUM of every agent subprocess this run actually
        # spawned, read from each `claude -p --output-format json` result's `usage` block
        # (engine/analysis/cli_result.py). It is 0 on a quiet day, on a dry run, and on any run
        # whose LLM step aborted at a gate -- all of which are honest zeros, not placeholders.
        # engine/analysis/budget.py sums this field across the trailing month to decide whether
        # the next run may start at all, so an inflated or double-counted value here would move
        # that gate.
        token_usage=token_usage,
        committed=committed,
        commit_sha=commit_sha,
        errors=errors,
    )


def _cooling_off_map(
    conn: psycopg.Connection[Any], *, day: dt.date, plan: DispatchPlan, repo_root: Path
) -> dict[str, CoolingOffVerdict]:
    """PIPE-14 per dispatched ticker. Reads `last_reviewed` from `positions/*.md` (the same
    `load_holdings` the risk engine uses) and counts trading days from the calendar oracle.

    A ticker with no position file (a watchlist name) gets no entry -- `dispatch` already treats
    a missing key as "no cooling-off constraint". A bad `last_reviewed` on one position must not
    silence the pipeline for the others, so the per-ticker computation is wrapped in
    try/except and that ticker is skipped (with no entry) rather than failing the whole map;
    `evaluate_cooling_off` will already have raised a named `ValueError` naming the file to fix,
    and that message is swallowed here deliberately -- the caller has no error channel for this
    helper, matching PIPE-14's "missing key means no constraint" contract rather than treating a
    single bad position file as fatal to the whole day's dispatch.
    """
    last_reviewed_by_ticker = {
        h.ticker: h.last_reviewed
        for h in load_holdings(str(repo_root / "positions" / "*.md"))
    }
    result: dict[str, CoolingOffVerdict] = {}
    for td in plan.dispatching:
        last_reviewed = last_reviewed_by_ticker.get(td.ticker)
        if last_reviewed is None:
            continue
        try:
            trading_days_since_review = load_trading_days_since(
                conn, last_reviewed=last_reviewed, day=day
            )
            result[td.ticker] = evaluate_cooling_off(
                ticker=td.ticker,
                last_reviewed=last_reviewed,
                trading_days_since_review=trading_days_since_review,
                always_escalating=td.always_escalating,
            )
        except Exception:  # noqa: BLE001 -- one bad position must not silence the whole map
            continue
    return result


def _llm_analysis_step(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    repo_root: Path,
    fired: Sequence[TriggerRow],
    generated_at: dt.datetime,
) -> tuple[DispatchOutcome | None, EscalationStats | None, list[str]]:
    """D-03's LLM analysis step: routing -> analysts -> R3, run synchronously inside run_date
    between risk evaluation and brief assembly.

    Returns (outcome, escalation_stats, errors). `outcome is None` means the step declined to
    spend anything, and `errors` says why. Nothing in this function writes a file except
    write_miscalibration_report, which goes through the journal lock (PIPE-17): all analysis
    persistence happens inside the dispatched subprocesses, via write_analysis_artifact and
    append_event.

    The four gates below are NOT wrapped in run_date's step(). step() records an error and
    continues, which is right for a broken renderer but wrong here: spending tokens after an
    abort condition is precisely what these gates exist to prevent. Each gate returns early.
    """
    # 1. PIPE-01 -- empty trigger set. No error: a quiet day is the normal case, not a failure.
    # This return happens before check_journal, before load_ceilings, before any import-time
    # cost of the dispatcher matters, and -- critically -- before anything could spawn a
    # process. scripts/daily_engine.py's docstring claims zero tokens on a quiet day and a test
    # asserts it; this gate is what keeps that true.
    unmuted = [t for t in fired if not t.muted]
    if not unmuted:
        return None, None, []

    # 2. PIPE-17 -- journal writable. Blueprint 10.2 [HARD RULE]: if the journal MCP is
    # unreachable, LLM pipelines abort rather than produce analysis they cannot persist.
    health = check_journal(repo_root)
    if not health.writable:
        return None, None, [
            f"llm-analysis: journal unwritable, aborting before any token is spent: "
            f"{'; '.join(health.reasons)}"
        ]

    # 3. PIPE-15 -- budget.
    try:
        ceilings = load_ceilings(repo_root / "policy" / "IPS.md")
        assert_budget_available(
            read_run_log(repo_root / RUN_LOG_PATH), as_of=day, ceilings=ceilings
        )
    except (LlmCeilingError, BudgetExceeded) as exc:
        return None, None, [f"llm-analysis: {type(exc).__name__}: {exc}"]

    # 4. PIPE-16 -- escalation gate. A failure inside load_escalation_stats or
    # write_miscalibration_report must NOT block the run: the gate is a noise-reduction circuit
    # breaker, not a safety interlock; failing closed on a broken aggregation would silence the
    # LLM tier over a SQL error, whereas the budget gate above already bounds the worst case.
    stats: EscalationStats | None = None
    gate_errors: list[str] = []
    try:
        stats = load_escalation_stats(conn, day=day)
        if stats.gate_breached:
            write_miscalibration_report(repo_root, stats, generated_at=generated_at)
            return None, stats, [
                f"llm-analysis: escalation rate {stats.rate:.1%} over the 30% automated gate "
                f"(PIPE-16); filed reports/miscalibration/{day:%Y-%m}.md instead of dispatching"
            ]
    except Exception as exc:  # noqa: BLE001 -- see docstring: this gate fails OPEN, deliberately
        stats = None
        gate_errors = [f"llm-analysis: escalation gate could not be evaluated: {exc}"]

    routing = load_routing(repo_root / "policy" / "routing.yml")
    plan = plan_dispatch(unmuted, routing=routing, day=day)
    if not plan.dispatching and not plan.escalated:
        return None, stats, gate_errors  # every fired class routed to no_analyst -- D-05
    cooling = _cooling_off_map(conn, day=day, plan=plan, repo_root=repo_root)
    triggers_by_ticker = {
        t: tuple(x for x in unmuted if x.ticker == t) for t in {x.ticker for x in unmuted}
    }
    outcome = dispatch(
        plan, repo_root=repo_root, ceilings=ceilings,
        triggers_by_ticker=triggers_by_ticker, cooling_off=cooling,
        post_analyst_check=_a2_ta_check(conn, repo_root),
        post_synthesis_check=_r3_citation_audit(repo_root),
    )
    return outcome, stats, gate_errors + list(outcome.errors)


def run_date(
    conn: psycopg.Connection[Any],
    *,
    day: dt.date,
    repo_root: Path = REPO_ROOT,
    generated_at: dt.datetime | None = None,
    dry_run: bool = False,
    notify: bool = True,
    ingest: bool = False,
    skip_if_complete: bool = False,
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

    `ingest=True` (Phase 11 / OPS-01, D-04): also run the ETL/compute half of the chain in this
    same process -- the `ihsg` top-up BEFORE the trading-day gate (it is what makes that gate
    answerable at all), then ohlcv_flow / ticker_flags / announcements / reconcile / adjust /
    indicators after it. Off by default so a historical re-run or a --dry-run never issues a
    network fetch or a write.

    `skip_if_complete=False` (quick-260909-ubs / OPS-01): the guard that makes the 22:00 WIB
    fallback launchd fire safe alongside the 20:00 WIB primary. When True and `day`'s
    `ledger/run_log.jsonl` row already has `status == "OK"`, this returns immediately -- before
    the ihsg pre-gate, before any network call, before any commit or notification -- with a
    diagnosable `skip_reason`. It deliberately does NOT skip a SKIPPED/PARTIAL/FAILED row: that
    retry is the entire point of the fallback fire. Off by default so every existing caller
    (a historical re-run, a `--start`/`--end` backfill, `--dry-run`) is unaffected; `main` resolves
    it via `_resolve_skip_if_complete` and `--force` overrides it back to False.
    """
    started_at = dt.datetime.now(JAKARTA_TZ)

    errors: list[str] = []

    def step(name: str, fn: Callable[[], T]) -> T | None:
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 -- a broken step must not cost the day its brief
            errors.append(f"{name}: {_exc_detail(exc)}")
            return None

    resolved_generated_at = generated_at or dt.datetime.now(JAKARTA_TZ)

    # quick-260909-ubs / OPS-01: the repeat same-day fallback fire (22:00 WIB) exists to retry a
    # SKIPPED/PARTIAL/FAILED day, not to re-run an already-OK one. Without this guard a second
    # same-day invocation would (1) re-commit the brief -- `generated_at` differs between fires
    # so `git diff --cached --quiet` inside `_commit_brief` does NOT suppress a second
    # `brief(BRIEF-01)` commit for the same date; (2) re-fire the desktop notification --
    # `notify_daily.compose` returns None only for a SKIPPED row, so an OK/ACTION row re-composes
    # and re-fires the banner (a DELIV-01 violation), and a click on that second banner hits
    # `write_ack`'s re-acknowledge raise if the first banner was already acknowledged; (3)
    # re-spend real LLM tokens via `_llm_analysis_step`, whose gate is "no unmuted triggers", not
    # "already analysed today". Placed here, before the `if ingest:` pre-gate below, so an
    # already-complete day makes NO network call at all -- `_data_step_ihsg` would be the first.
    #
    # Four deliberate restrictions:
    #   1. Returns `_empty_outcome` and writes NOTHING. Calling `_persist_run_log` here would
    #      upsert a SKIPPED row over the day's real OK row, destroying the record OPS-04's
    #      watchdog reads off the remote.
    #   2. Triggers only on `status == "OK"`. SKIPPED/PARTIAL/FAILED all fall through and
    #      re-run -- that retry IS the entire point of the 22:00 fallback: 2026-09-09's row is
    #      SKIPPED, and a second fire that refused to retry it would deliver nothing.
    #   3. Fails OPEN on an unreadable log: proceed with the full run rather than skip the day.
    #      `engine/checks/watchdog_logic.py` already fails CLOSED on a corrupt log and alerts; a
    #      guard that ALSO refused to run would turn one alert into a missing brief.
    #   4. The skip_reason is diagnosable: names the date, that this was the repeat same-day
    #      fire, the existing row's status and its `started_at` -- `main`'s `_summarize` prints
    #      this straight into the launchd log, which is where the operator will read it.
    if skip_if_complete:
        try:
            existing = next(
                (r for r in read_run_log(repo_root / RUN_LOG_PATH) if r.date == day), None
            )
        except Exception as exc:  # noqa: BLE001 -- fail OPEN, see comment above
            print(
                f"{day.isoformat()}: skip_if_complete could not read the run log, proceeding "
                f"with a full run instead of skipping: {exc}",
                file=sys.stderr,
            )
            existing = None
        if existing is not None and existing.status == "OK":
            skip_reason = (
                f"{day.isoformat()} already completed OK at "
                f"{existing.started_at.isoformat(timespec='seconds')} -- repeat same-day run "
                "exited before any work (use --force to re-run)"
            )
            return _empty_outcome(day, skip_reason=skip_reason, skipped=True)

    # Phase 11 / OPS-01. The ihsg top-up runs BEFORE the trading-day gate, not after it: the
    # gate IS index_daily, and calendar.is_trading_day RAISES CalendarRangeError for any date
    # past the loaded range. With the top-up after the gate, a stale oracle aborts the date with
    # no run-log row at all -- which is exactly how the calendar went 18 months stale unnoticed.
    data_ctx: DataStepContext | None = None
    oracle_refreshed = False
    if ingest:
        data_ctx = step("ingest-context", lambda: _data_step_context(conn, day=day))
        if data_ctx is not None:
            ihsg_outcome = step("ingest-ihsg", functools.partial(_data_step_ihsg, data_ctx))
            # 'SKIPPED' means top_up saw an OK run for chart:{day} AND `day`'s bar already in
            # index_daily -- the oracle was refreshed by an earlier invocation today, which is
            # just as authoritative as refreshing it again. (An OK run whose chart lacked the
            # bar is not skipped: top_up refetches it, see ihsg.top_up.)
            oracle_refreshed = (
                ihsg_outcome is not None
                and getattr(ihsg_outcome, "status", None) in ("OK", "SKIPPED")
            )

    def _finish_without_brief(
        *, skipped: bool, skip_reason: str | None, do_notify: bool
    ) -> DailyRunOutcome:
        """The two no-brief exits: a non-trading day, and an oracle that cannot answer for
        `day`.

        OPS-02/OPS-09 + CR-01: both must leave a run-log row on the REMOTE. The
        .github/workflows/daily-watchdog.yml dead-man's switch checks out the remote repo, so a
        row that never reaches origin is indistinguishable from a Mac that never woke -- which
        is why the push happens here and not only on the brief path. Never a bare raise.
        """
        outcome = _empty_outcome(
            day, skip_reason=skip_reason, errors=tuple(errors), skipped=skipped
        )
        if dry_run:
            return outcome
        try:
            _persist_run_log(
                repo_root=repo_root,
                row=_build_run_log_row(
                    day=day, started_at=started_at, finished_at=dt.datetime.now(JAKARTA_TZ),
                    skipped=skipped, skip_reason=skip_reason, tickers_covered=(),
                    quiet=False, decisions=0, blocking_gap=False, graded=0,
                    committed=False, commit_sha=None, errors=tuple(errors),
                ),
                generated_at=resolved_generated_at,
            )
            _push(repo_root)
        except Exception as exc:  # noqa: BLE001 -- a skip/abort must still return cleanly
            print(
                f"{day.isoformat()}: failed to persist/push run-log row: {_exc_detail(exc)}",
                file=sys.stderr,
            )
        if do_notify:
            notify_rc = step(
                "notify",
                lambda: notify_daily.main(
                    ["--date", day.isoformat(), "--repo-root", str(repo_root)]
                ),
            )
            if notify_rc:
                errors.append(f"notify: exit code {notify_rc}")
        return outcome

    try:
        trading_day = calendar.is_trading_day(conn, day)
    except calendar.CalendarRangeError as exc:
        if not ingest:
            # Historical/manual path, unchanged: asking for a date outside the loaded oracle is
            # a caller error, and main()'s per-date try/except already reports it.
            raise
        errors.append(f"calendar: {exc}")
        if oracle_refreshed:
            # The oracle WAS refreshed this run and still has no row at or after `day`: the
            # market did not trade. Same silent SKIPPED path as any holiday (D-06) -- the
            # CalendarRangeError text still rides in the row's `errors` for forensics, and
            # run_status() returns SKIPPED because `skipped` wins over `errors`.
            return _finish_without_brief(
                skipped=True,
                skip_reason=(
                    f"{day.isoformat()} has no index_daily row after the ihsg top-up -- the "
                    "market did not trade, or the IHSG chart had not published at run time"
                ),
                do_notify=False,
            )
        # The oracle could not be refreshed and cannot answer for `day`. This is the failure
        # this phase exists to close: record it FAILED, push it, and tell the operator (D-05:
        # "prevents the brief from committing at all").
        return _finish_without_brief(skipped=False, skip_reason=None, do_notify=notify)

    if not trading_day:
        return _finish_without_brief(
            skipped=True,
            skip_reason=f"{day.isoformat()} is not a trading day",
            do_notify=False,
        )

    # The whole point of Phase 11: these run before triggers/risk read ohlcv/indicators, in the
    # same process and through the same step() wrapper, so one launchd invocation covers
    # ingest -> compute -> decide -> persist -> notify (OPS-01, ROADMAP criterion 1).
    if ingest and data_ctx is not None:
        for _step_name, _runner in DATA_STEPS:
            step(f"ingest-{_step_name}", functools.partial(_runner, data_ctx))

    trigger_outcome: TriggerRunOutcome | None = step(
        "triggers",
        lambda: evaluate_triggers(conn, day=day) if dry_run else write_triggers(conn, day=day),
    )
    step(
        "risk",
        lambda: evaluate_risk(conn, day=day) if dry_run else write_risk(conn, day=day),
    )

    def _write_graded(updates: dict[Any, Any]) -> int:
        """Phase 15 / JRNL-09: grading is its own commit through the backend. The CAS token is
        HEAD at read_head; content is rendered from HEAD's blob, never the working-tree file, so a
        concurrent commit_decision append that already landed is inside `base` and cannot be
        reverted; a commit_decision that lands after read_head moves HEAD and this commit refuses
        with CASConflict -> graded next run.

        restore_on_rollback=True here only: the graded bytes are a pure derivation of HEAD, so
        after a rolled-back push they are discarded rather than left unstaged -- otherwise a
        later origin change to the same file would make every future fast-forward refuse.
        """
        backend = _journal_backend(repo_root)
        rel = store.LEDGER_PATH.as_posix()
        try:
            head, _ = backend.read_head(rel)
            base = backend.read_file(rel, at=head)
            content, changed = store.render_graded_fields(
                "" if base is None else base.decode("utf-8"), updates, source=f"{head[:7]}:{rel}"
            )
            backend.commit(
                [FileChange(rel, content.encode("utf-8"))],
                expected_head=head,
                message=(
                    f"ledger(LEDGER-04): {day.isoformat()} graded {changed} "
                    "matured prediction(s)"
                ),
                restore_on_rollback=True,
            )
            return changed
        except JournalLockUnavailable as exc:
            raise JournalLockUnavailable(
                f"{day.isoformat()} ledger grading write could not acquire the journal lock: "
                f"{exc}"
            ) from exc

    ledger_rows = step(
        "ledger-read",
        lambda: (
            store.read_predictions(repo_root / store.LEDGER_PATH)
            if dry_run
            else _ledger_rows_at_head(_journal_backend(repo_root))
        ),
    ) or ()
    grading_outcome = step(
        "grading", lambda: grading.grade_matured(conn, ledger_rows, today=day)
    )
    graded_written: int | None = None
    if grading_outcome is not None and grading_outcome.graded and not dry_run:
        graded_written = step(
            "ledger-write",
            lambda: _write_graded(
                {g.prediction.id: g.patch() for g in grading_outcome.graded}
            ),
        )
        # re-read so this run's scorecard sees the grades
        ledger_rows = step(
            "ledger-reread",
            lambda: _ledger_rows_at_head(_journal_backend(repo_root)),
        ) or ledger_rows

    rule_results = trigger_outcome.results if trigger_outcome is not None else None

    # D-03: the LLM analysis step runs synchronously here -- after triggers/risk are written and
    # before the brief is assembled -- so one launchd invocation, one script and one commit
    # sequence cover the whole day. Blueprint 7.4's two-stage "signal a Routine" picture is
    # explicitly not adopted (09-CONTEXT.md D-01/D-03).
    llm_outcome: DispatchOutcome | None = None
    escalation_stats: EscalationStats | None = None
    if not dry_run:
        # dry_run skips the step entirely: plan 06-10 made --dry-run a zero-DB-writes gate, and
        # a dry run that spent subscription tokens and committed artifacts would violate that
        # contract far more expensively than a database write.
        llm_result = step(
            "llm-analysis",
            lambda: _llm_analysis_step(
                conn, day=day, repo_root=repo_root,
                fired=trigger_outcome.fired if trigger_outcome is not None else (),
                generated_at=resolved_generated_at,
            ),
        )
        # The step() wrapper around the call is deliberate and is NOT a contradiction of the
        # "gates are not wrapped" rule: the gates return early INSIDE _llm_analysis_step, and
        # step() here catches only an unexpected crash of the step itself, preserving Phase 6's
        # guarantee that a broken step never costs the day its brief.
        if llm_result is not None:
            llm_outcome, escalation_stats, llm_errors = llm_result
            errors.extend(llm_errors)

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
            compute_scorecard(
                rows=ledger_rows,
                scale=store.load_conviction_scale(repo_root / store.CONVICTION_SCALE_PATH),
            ),
            generated_at=resolved_generated_at,
        ),
    ) or ""

    graded_count = len(grading_outcome.graded) if grading_outcome is not None else 0
    if not dry_run and graded_count and graded_written is None:
        # WR-04: the ledger-write step failed/rolled back/refused -- those grades never landed.
        graded_count = 0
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
    # The grading commit (_write_graded) is now the Mac's only committer of
    # ledger/predictions.jsonl; sweeping the working-tree ledger into the brief commit would be a
    # second, CAS-less writer of that file.

    def _commit_brief() -> tuple[bool, str | None]:
        # Phase 15 / JRNL-09: the backend does lock + CAS + fetch-and-fast-forward check +
        # path-limited commit + push-outside-lock. PushRolledBack/CASConflict/JournalDiverged
        # propagate to step("commit", ...), which records them via _exc_detail and the run
        # continues; committed/commit_sha are then False/None, so the run-log row honestly
        # reports an un-landed brief.
        backend = _journal_backend(repo_root)
        try:
            head, _ = backend.read_head(add_paths[0])
            sha = backend.commit(
                _file_changes(repo_root, add_paths),
                expected_head=head,
                message=_commit_subject(day, quiet=quiet, decisions=decisions),
            )
        except JournalLockUnavailable as exc:
            # A partial run is surfaced as loudly as a failed one (OPS-05): re-raise with the
            # date attached so `step()`'s recorded message names which day's commit was refused,
            # not just "the lock timed out" with no context.
            raise JournalLockUnavailable(
                f"{day.isoformat()} brief/ledger commit could not acquire the journal lock: {exc}"
            ) from exc
        return (sha is not None), sha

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
    # D-09: token_usage is the real summed count of every agent subprocess this run actually
    # spawned (0 on a quiet day, a dry run, or a run whose LLM step aborted at a gate). This is
    # deliberately NOT folded into decisions, quiet, or tickers_covered: tickers_covered means
    # "tickers the trigger engine evaluated", decisions drives the notification, and quiet
    # drives the push format -- all three are Phase 6/7 semantics that this phase must not
    # redefine. An analysed ticker whose R3 raised a PENDING_DECISION already surfaces through
    # plan 09-10's brief section. No cost_usd field is added to RunLogRow either: D-02 makes the
    # CLI's total_cost_usd an estimate against a subscription, not a charged amount, and
    # RunLogRow is a Phase 7 schema with an existing extra="forbid" contract and an ack_at-only
    # mutation guard -- the USD figure's job is the per-invocation --max-budget-usd breaker,
    # which needs no persistence.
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
                token_usage=(llm_outcome.total_tokens if llm_outcome is not None else 0),
            ),
            generated_at=resolved_generated_at,
            escalation=escalation_stats,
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
    parser.add_argument(
        "--ingest",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="run the ETL/compute half of the chain in-process (OPS-01). Default: on only for "
             "a single-date, non-dry run whose date is today in Asia/Jakarta.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-run a date even if its ledger/run_log.jsonl row is already OK (defeats the "
             "same-day repeat-fire guard)",
    )
    parser.add_argument(
        "--repo-root",
        type=str,
        default=None,
        help="path to the git-backed journal repo to read/write/commit into, default: this "
             "script's own checkout (REPO_ROOT). Tests exercising main() end-to-end MUST pass "
             "this pointed at an isolated scratch repo -- run_date's every write and `git commit` "
             "targets this path, and the bare default is the live production repo.",
    )
    return parser.parse_args(argv)


def _resolve_ingest(
    flag: bool | None, *, dates: Sequence[dt.date], dry_run: bool, today: dt.date
) -> bool:
    """OPS-01 / D-04. The ETL+compute half runs only for the scheduled shape: one date,
    that date is today in Asia/Jakarta, and writes are allowed.

    - `--dry-run` is a zero-DB-writes gate (plan 06-10); ETL writes rows, so it is off.
    - A multi-date `--start/--end` backfill must not run it: ihsg.top_up fetches a TRAILING
      chart window and keys its run_log row `chart:{as_of}`, so labelling today's chart with
      a 2024 date would poison the oracle's provenance.
    - A single historical date is the same problem with one row.
    An explicit `--ingest` / `--no-ingest` overrides all of it.
    """
    if flag is not None:
        return flag
    if dry_run:
        return False
    return len(dates) == 1 and dates[0] == today


def _resolve_skip_if_complete(
    force: bool, *, dates: Sequence[dt.date], dry_run: bool, today: dt.date
) -> bool:
    """quick-260909-ubs / OPS-01. The repeat same-day fallback fire's guard resolver, mirroring
    `_resolve_ingest`'s shape.

    Returns True only for the narrow scheduled shape the guard exists to protect: a single date
    equal to today in Asia/Jakarta, with writes enabled and no explicit override.

    - A `--start`/`--end` backfill must never be short-circuited per-date -- a range is an
      operator-initiated historical pass, not a repeat fire, so `len(dates) == 1` excludes it.
    - `--dry-run` writes nothing and costs nothing, so there is nothing for the guard to protect
      -- and `run_date`'s own `dry_run` branch never reaches the guard's write paths anyway.
    - A historical single date is RUNBOOK's own documented manual-repair path (the OPS-04
      troubleshooting row) and must keep working exactly as it does today -- only a date equal to
      `today` is in scope, hence `dates[0] == today`.
    - `--force` is the explicit escape hatch for deliberately re-running today even though it is
      already OK.
    """
    return not force and not dry_run and len(dates) == 1 and dates[0] == today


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

    repo_root = Path(args.repo_root) if args.repo_root else REPO_ROOT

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

        today = dt.datetime.now(JAKARTA_TZ).date()
        ingest = _resolve_ingest(
            args.ingest,
            dates=dates,
            dry_run=args.dry_run,
            today=today,
        )
        # Resolved independently of `ingest` -- do not reuse that boolean. `--no-ingest` on
        # today should still get the guard; the two flags answer different questions.
        skip_if_complete = _resolve_skip_if_complete(
            args.force,
            dates=dates,
            dry_run=args.dry_run,
            today=today,
        )

        for day in dates:
            try:
                outcome = run_date(
                    conn, day=day, dry_run=args.dry_run, notify=notify, ingest=ingest,
                    skip_if_complete=skip_if_complete, repo_root=repo_root,
                )
                print(_summarize(outcome))
                if outcome.errors:
                    had_error = True
            except Exception as exc:  # noqa: BLE001 -- one bad date must not abort the rest
                print(f"{day.isoformat()}: ERROR {exc}")
                had_error = True

    return 1 if had_error else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
