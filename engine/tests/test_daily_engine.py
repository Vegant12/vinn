"""engine/tests/test_daily_engine.py -- BRIEF-01/02, LEDGER-04/05, T-06-33..39.

Unit tests (no database) cover the zero-token import proof and the CLI's argument handling.
Integration tests (`@pytest.mark.integration`, `pg_conn`) seed a scratch git repo -- with the
real repo's `policy/` and `universe/` config copied in, since `engine.ledger.store`,
`engine.triggers.mutes`, `engine.risk.portfolio` and
`engine.schema.tracked_universe` all resolve their paths relative to the current working
directory -- plus a minimal date's worth of `index_daily`/`ohlcv`/`ticker_flags` rows and a single
HOLDING position, then call the real `run_date` end to end.

scripts/ is intentionally not a package (no __init__.py) -- load the module by file location,
matching engine/tests/test_manual_ca_entry.py's loader.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import shutil
import subprocess
import sys
import uuid
from collections.abc import Generator
from decimal import Decimal
from pathlib import Path
from typing import Any

import frontmatter
import psycopg
import pytest

from engine.analysis.budget import LlmCeilingError
from engine.analysis.dispatch import AgentCall, DispatchOutcome
from engine.analysis.miscalibration import EscalationStats
from engine.analysis.routing import DispatchPlan, TickerDispatch
from engine.config import get_settings
from engine.journal.frontmatter_io import HANDLER
from engine.ledger.run_log_store import read_run_log
from engine.ledger.store import LEDGER_PATH, read_predictions
from engine.schema.prediction import PredictionRow
from engine.schema.trigger import (
    ALWAYS_ESCALATING,
    TRIGGER_CLASS,
    TriggerId,
    TriggerRow,
    TriggerRunRow,
)
from engine.tests.conftest import git as scratch_git
from engine.tests.conftest import wire_origin
from engine.triggers.engine import TriggerRunOutcome

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "daily_engine.py"
_spec = importlib.util.spec_from_file_location("daily_engine", SCRIPT)
assert _spec and _spec.loader
de = importlib.util.module_from_spec(_spec)
# Registered in sys.modules BEFORE exec_module: the module defines a `@dataclass`, and
# dataclasses.fields() looks up `sys.modules[cls.__module__]` while evaluating string
# annotations -- an unregistered module makes that lookup return None and crash.
sys.modules["daily_engine"] = de
_spec.loader.exec_module(de)

REAL_REPO_ROOT = Path(__file__).resolve().parents[2]

TICKER = "TEST"
SECTOR = "Financials"
DAY = dt.date(2026, 6, 15)


@pytest.fixture(autouse=True)
def _stub_settings_env(monkeypatch: pytest.MonkeyPatch) -> Generator[None]:
    """Phase 8 / JRNL-02 retrofit: the commit step now calls journal_lock(repo_root), which
    falls back to get_settings().journal_lock_timeout_seconds when no explicit timeout is
    given. This repo has no committed .env (OPS-08/D-06), so the one REQUIRED Settings field
    needs stubbing here or every commit-path test fails on a pydantic ValidationError before it
    ever reaches git. Mirrors test_idx_journal_cas.py's identical fixture."""
    monkeypatch.setenv("IDX_EGRESS_LABEL", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# seeding helpers
# ---------------------------------------------------------------------------


def _calendar_dates(end: dt.date, n: int) -> list[dt.date]:
    return [end - dt.timedelta(days=i) for i in range(n - 1, -1, -1)]


def _seed_index_daily(conn: psycopg.Connection[Any], dates: list[dt.date]) -> None:
    from engine.etl import db

    rows = [
        {"index_code": "COMPOSITE", "ts": ts, "close": Decimal("7000.0000"),
         "source": "TEST", "as_of": ts}
        for ts in dates
    ]
    db.upsert_many(
        conn, table="index_daily", columns=("index_code", "ts", "close", "source", "as_of"),
        conflict_key=("index_code", "ts"), rows=rows,
    )


def _seed_ohlcv(conn: psycopg.Connection[Any], *, ticker: str, dates: list[dt.date]) -> None:
    from engine.etl import db

    rows = [
        {
            "ticker": ticker, "ts": ts,
            "open": Decimal("1000.0000"), "high": Decimal("1000.0000"),
            "low": Decimal("1000.0000"), "close": Decimal("1000.0000"),
            "volume": 1_000_000, "value": 1_000_000_000,
            "adj_factor": Decimal("1.00000000"),
            "source": "TEST", "as_of": ts,
        }
        for ts in dates
    ]
    db.upsert_many(
        conn, table="ohlcv",
        columns=("ticker", "ts", "open", "high", "low", "close", "volume", "value",
                  "adj_factor", "source", "as_of"),
        conflict_key=("ticker", "ts"), rows=rows,
    )


def _seed_indicators(conn: psycopg.Connection[Any], *, ticker: str, day: dt.date) -> None:
    from engine.etl import db

    row: dict[str, object] = {
        "ticker": ticker, "ts": day, "engine_ver": "test-1.0.0",
        "adtv20_idr": 999_000_000_000,
        "adtv20_source": "MEDIAN_OF_IDX_REPORTED_VALUE",
        "source": "TEST", "as_of": day,
    }
    db.upsert_many(
        conn, table="indicators", columns=tuple(row), conflict_key=("ticker", "ts"), rows=[row],
    )


def _seed_ticker_flags(conn: psycopg.Connection[Any], *, ticker: str, day: dt.date) -> None:
    from engine.etl import db

    row: dict[str, object] = {
        "ticker": ticker, "ts": day, "uma": False, "suspended": False,
        "special_notation": [], "full_call_auction": False, "listing_board": "Main",
        "auto_rejection_regime": None, "limit_hit": None, "source": "TEST", "as_of": day,
    }
    db.upsert_many(
        conn, table="ticker_flags", columns=tuple(row), conflict_key=("ticker", "ts"), rows=[row],
    )


def _write_position(
    path: Path, *, ticker: str = TICKER, weight_pct: float = 5.0,
    last_reviewed: dt.date = DAY,
) -> None:
    metadata = {
        "ticker": ticker,
        "security_id": str(uuid.uuid4()),
        "name": f"{ticker} Test Co",
        "sector": SECTOR,
        "status": "HOLDING",
        "first_covered": dt.date(2025, 1, 1),
        "last_reviewed": last_reviewed,
        "model_version": "test-1.0.0",
        "rating": "HOLD",
        "conviction": 3,
        "thesis_status": "INTACT",
        "analyst_coverage": "THIN",
        "horizon_days": 365,
        "position_cap_pct": 30.0,
        "current_weight_pct": weight_pct,
        "invalidators": ["synthetic test invalidator"],
    }
    post = frontmatter.Post("Synthetic test position.\n")
    post.metadata = metadata
    text = frontmatter.dumps(post, handler=HANDLER)
    if not text.endswith("\n"):
        text += "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------
# plan 09-12 helpers -- LLM analysis step fixtures
# ---------------------------------------------------------------------------


def _trigger_row(
    *, ticker: str = TICKER, trigger_id: TriggerId = "T_MOVE", ts: dt.date = DAY,
    muted: bool = False,
) -> TriggerRow:
    return TriggerRow(
        ticker=ticker,
        ts=ts,
        trigger_id=trigger_id,
        trigger_class=TRIGGER_CLASS[trigger_id],
        always_escalates=trigger_id in ALWAYS_ESCALATING,
        muted=muted,
        evidence={},
        ruleset_ver="test-1",
        as_of=ts,
    )


def _trigger_run_outcome(
    *, fired: tuple[TriggerRow, ...] = (), day: dt.date = DAY, tickers_evaluated: int = 1,
) -> TriggerRunOutcome:
    return TriggerRunOutcome(
        day=day,
        tickers_evaluated=tickers_evaluated,
        fired=fired,
        run=TriggerRunRow(
            ts=day,
            tickers_evaluated=tickers_evaluated,
            trigger_count=len([t for t in fired if not t.muted]),
            muted_count=len([t for t in fired if t.muted]),
            unevaluable_count=0,
            ruleset_ver="test-1",
            as_of=day,
        ),
        results={},
    )


def _dispatch_outcome(
    *, day: dt.date = DAY, tokens: int = 0, ticker: str = TICKER, agent_id: str = "A2",
) -> DispatchOutcome:
    return DispatchOutcome(
        day=day,
        calls=(
            AgentCall(
                ticker=ticker, agent_id=agent_id, ok=True, tokens=tokens, cost_usd=0.01,
                error=None,
            ),
        ),
        escalated=(),
        aborted=False,
        errors=(),
    )


def _escalation_stats(
    *, evaluated_days: int, escalated_days: int, day: dt.date = DAY,
) -> EscalationStats:
    return EscalationStats(
        window_start=day - dt.timedelta(days=evaluated_days),
        window_end=day,
        evaluated_days=evaluated_days,
        escalated_days=escalated_days,
        by_ticker=(),
        by_class=(),
    )


class _FakeHealth:
    """Duck-types `mcp_servers.idx_journal.health.JournalHealth`'s two fields that
    `_llm_analysis_step` reads -- the real model requires many more fields this test has no
    reason to construct."""

    def __init__(self, *, writable: bool, reasons: list[str]) -> None:
        self.writable = writable
        self.reasons = reasons


def _spy(return_value: Any = None) -> Any:
    """A monkeypatch replacement that records every call (args, kwargs) on `.calls` and returns
    a fixed value -- used everywhere this suite needs to assert a stubbed function was (or was
    not) invoked, and with what."""
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []

    def _fn(*args: Any, **kwargs: Any) -> Any:
        calls.append((args, kwargs))
        return return_value

    _fn.calls = calls  # type: ignore[attr-defined]
    return _fn


def _copy_config(scratch_repo: Path) -> None:
    """policy/ and universe/ are static config read by module default paths relative to CWD
    (engine.ledger.store, engine.triggers.mutes, engine.risk.portfolio,
    engine.schema.tracked_universe) -- copy the real repo's copies
    rather than reinventing a second, drifting set of fixtures."""
    for name in ("policy", "universe"):
        shutil.copytree(REAL_REPO_ROOT / name, scratch_repo / name)


@pytest.fixture
def daily_repo(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch, pg_conn: psycopg.Connection[Any]
) -> Path:
    """A scratch git repo with policy/universe config, one HOLDING position, an empty
    ledger/, and DAY plus 200 prior calendar days seeded into index_daily/ohlcv/indicators/
    ticker_flags for TICKER. CWD is changed to the scratch repo for the duration of the test,
    since every module this pipeline touches resolves its config path relative to CWD."""
    _copy_config(scratch_repo)
    (scratch_repo / "ledger").mkdir()
    (scratch_repo / "positions").mkdir()
    _write_position(scratch_repo / "positions" / f"{TICKER}.md")

    dates = _calendar_dates(DAY, 200)
    _seed_index_daily(pg_conn, dates)
    _seed_ohlcv(pg_conn, ticker=TICKER, dates=dates)
    _seed_indicators(pg_conn, ticker=TICKER, day=DAY)
    _seed_ticker_flags(pg_conn, ticker=TICKER, day=DAY)

    # 07-OPS-RECORD.md "Observed integrations": run_date calls the real notify_daily.main,
    # which shells out to the real `alerter` binary. Once `alerter` is actually installed (as
    # OPS-01's checkpoint requires), an unmocked action-day row here blocks this test on a real
    # desktop notification's Acknowledge button -- confirmed by hanging the full suite. This
    # file tests the brief/ledger pipeline, not DELIV-01..04 (that's test_notify_daily.py's job).
    monkeypatch.setattr(de.notify_daily, "main", lambda argv: 0)
    # Phase 15: origin is now a real bare repo (LocalCloneBackend fetches and pushes every commit
    # itself); the trailing catch-all _push stays stubbed because this file tests brief/ledger
    # content.
    monkeypatch.setattr(de, "_push", lambda repo_root: None)

    wire_origin(scratch_repo)
    monkeypatch.chdir(scratch_repo)
    return scratch_repo


def _git_log_subjects(repo: Path) -> list[str]:
    out = scratch_git(repo, "log", "--format=%s")
    return [line for line in out.splitlines() if line]


def _commit_count(repo: Path) -> int:
    return len(scratch_git(repo, "log", "--format=%H").splitlines())


# ---------------------------------------------------------------------------
# unit tests -- no database
# ---------------------------------------------------------------------------


def test_zero_token_no_llm_or_mcp_import_anywhere_on_the_brief_path() -> None:
    """BRIEF-02 / T-06-33..39 preamble: a quiet day costs zero tokens because nothing on this
    path can even import an LLM client or the MCP protocol SDK. Fresh interpreter, so this test
    cannot be fooled by a module some earlier test already imported.

    Plan 09-12 / PIPE-17 (09-RESEARCH.md Pitfall 4): `scripts/daily_engine.py` now imports
    `check_journal` from `mcp_servers.idx_journal.health` at module level, as a direct Python
    function call rather than a token-spending `claude -p` subprocess -- that is the whole point
    of the preflight gate. `mcp_servers` is this project's OWN package name, distinct from the
    `mcp`/`fastmcp` SDKs the filter below still forbids, and `health.py` imports no LLM client
    (verified: only `pydantic`, `subprocess`, `pathlib` and this project's own `engine.*`
    modules) -- so allowing it here does not weaken BRIEF-02's zero-token guarantee.
    """
    repo_root = REAL_REPO_ROOT
    script = "\n".join(
        [
            "import importlib.util, sys",
            "from pathlib import Path",
            f'SCRIPT = Path(r"{SCRIPT}")',
            'spec = importlib.util.spec_from_file_location("daily_engine", SCRIPT)',
            "mod = importlib.util.module_from_spec(spec)",
            'sys.modules["daily_engine"] = mod',
            "spec.loader.exec_module(mod)",
            "import engine.brief, engine.ledger",
            "bad = [n for n in sys.modules if 'anthropic' in n or 'openai' in n "
            "or n == 'fastmcp' or n.startswith('fastmcp.') "
            "or n == 'mcp' or n.startswith('mcp.') "
            "or 'claude' in n.lower()]",
            "print(bad)",
            "sys.exit(1 if bad else 0)",
        ]
    )
    result = subprocess.run(
        [sys.executable, "-c", script], cwd=repo_root, capture_output=True, text=True,
    )
    assert result.returncode == 0, f"forbidden import found: {result.stdout} {result.stderr}"


def test_brief_path_for_is_reports_daily_isodate() -> None:
    path = de.brief_path_for(DAY, repo_root=Path("/tmp/repo"))
    assert path == Path("/tmp/repo/reports/daily/2026-06-15.md")


def test_main_with_no_date_and_no_range_prints_usage_and_returns_1(capsys: Any) -> None:
    result = de.main(["daily_engine.py"])
    assert result == 1
    out = capsys.readouterr().out
    assert "--date" in out or "--start" in out


# ---------------------------------------------------------------------------
# integration tests -- pg_conn, scratch git repo
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_quiet_day_writes_brief_and_scorecard_and_makes_one_commit(
    daily_repo: Path, pg_conn: psycopg.Connection[Any]
) -> None:
    """One BRIEF commit per day, plus the ops(OPS-02) run-log commit that has followed it since
    Phase 7 -- two commits total, in that order. The function name predates that second commit and
    is kept for the audit trail in .planning/phases/06-* and 09-*; the contract asserted here is
    the real one. Sibling: test_journal_lock_retrofit.py::
    test_daily_engine_commit_succeeds_when_lock_is_free, corrected to +2 in plan 08-10."""
    before = _commit_count(daily_repo)
    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is True
    assert _commit_count(daily_repo) == before + 2

    brief_path = daily_repo / "reports" / "daily" / "2026-06-15.md"
    scorecard_path = daily_repo / "reports" / "scorecard.md"
    assert brief_path.exists()
    assert scorecard_path.exists()

    lines = brief_path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "---"
    assert lines[1] == "model_version: deterministic"

    subjects = _git_log_subjects(daily_repo)
    assert subjects[0].startswith("ops(OPS-02): 2026-06-15 run ")
    assert subjects[1].startswith("brief(BRIEF-01): 2026-06-15 ")
    assert "NO CHANGE" in subjects[1] or "ACTION REQUIRED" in subjects[1]

    show = scratch_git(daily_repo, "show", "--name-only", "--format=", "HEAD~1")
    named = {line for line in show.splitlines() if line}
    assert "reports/daily/2026-06-15.md" in named
    assert "reports/scorecard.md" in named


@pytest.mark.integration
def test_rerun_overwrites_the_same_file_not_a_duplicate(
    daily_repo: Path, pg_conn: psycopg.Connection[Any]
) -> None:
    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)
    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    daily_dir = daily_repo / "reports" / "daily"
    assert [p.name for p in daily_dir.iterdir()] == ["2026-06-15.md"]


@pytest.mark.integration
def test_rerun_with_identical_content_makes_no_commit(
    daily_repo: Path, pg_conn: psycopg.Connection[Any]
) -> None:
    """OPS-03. Diagnosed in Phase 12 (12-RESEARCH.md Summary #3): this was a REAL duplicate-commit
    bug, not test-state leakage -- reproduced with this test running completely alone, which
    supersedes 09-12 deferred-items.md's 'likely shared Postgres state... or calendar-fixture
    drift' hypothesis. RunLogRow's started_at/finished_at/duration_s are captured fresh every run,
    so _persist_run_log's `git diff --cached --quiet` check could never suppress the rerun's
    ops(OPS-02) commit. Fixed in plan 12-03 by comparing the freshly upserted row against git
    HEAD's row for the same date on every field EXCEPT RUN_LOG_TIMING_FIELDS (D-01), and by
    carrying committed/commit_sha forward in upsert_run_row so a no-commit rerun cannot null the
    day's real brief-commit sha.

    `generated_at` is pinned to the SAME value on both calls: render_brief embeds it at
    second resolution (`isoformat(timespec="seconds")`), and `run_date` captures a fresh
    `dt.datetime.now(JAKARTA_TZ)` per call when it is omitted (line 731's `resolved_generated_at`)
    -- a real, pre-existing, already-documented defect (see the `skip_if_complete` comment block
    a few lines above `resolved_generated_at`'s definition) that makes two back-to-back calls
    straddling a wall-clock second produce a genuinely different brief body and a genuinely new
    brief(BRIEF-01) commit, unrelated to this test's own subject (the run-log's OPS-02 commit).
    Production works around that defect for its one same-day-rerun case (the 22:00 WIB fallback
    fire) via `skip_if_complete`, which refuses to re-run an already-OK day at all rather than
    relying on content-level dedup. This test isolates the variable it actually means to prove --
    identical BUSINESS content producing no new commit -- by holding the clock still, exactly as
    it already holds `day` still."""
    fixed_generated_at = dt.datetime.combine(DAY, dt.time(20, 0), tzinfo=de.JAKARTA_TZ)
    de.run_date(pg_conn, day=DAY, repo_root=daily_repo, generated_at=fixed_generated_at)
    before = _commit_count(daily_repo)

    second = de.run_date(pg_conn, day=DAY, repo_root=daily_repo, generated_at=fixed_generated_at)

    assert second.committed is False
    assert second.commit_sha is None
    assert _commit_count(daily_repo) == before


@pytest.mark.integration
def test_dry_run_writes_nothing_and_returns_markdown(
    daily_repo: Path, pg_conn: psycopg.Connection[Any]
) -> None:
    before = _commit_count(daily_repo)
    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo, dry_run=True)

    assert not (daily_repo / "reports" / "daily").exists()
    assert not (daily_repo / "reports" / "scorecard.md").exists()
    assert outcome.committed is False
    assert outcome.brief_path is None
    assert outcome.brief_markdown.startswith("---\n")
    assert _commit_count(daily_repo) == before


@pytest.mark.integration
def test_dry_run_writes_no_trigger_or_risk_rows_to_postgres(
    daily_repo: Path, pg_conn: psycopg.Connection[Any]
) -> None:
    """The documented `--dry-run` contract ('writes nothing') must hold at the database, not
    just at the filesystem -- WR-02 / 06-VERIFICATION.md gap #2."""
    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo, dry_run=True)
    assert outcome.committed is False

    with pg_conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM triggers WHERE ts = %s", (DAY,))
        row = cur.fetchone()
        assert row is not None and row[0] == 0
        cur.execute("SELECT count(*) FROM trigger_runs WHERE ts = %s", (DAY,))
        row = cur.fetchone()
        assert row is not None and row[0] == 0
        cur.execute("SELECT count(*) FROM risk_verdicts WHERE ts = %s", (DAY,))
        row = cur.fetchone()
        assert row is not None and row[0] == 0


@pytest.mark.integration
def test_non_trading_date_is_a_clean_skip(
    daily_repo: Path, pg_conn: psycopg.Connection[Any]
) -> None:
    """DATA-08: 'not a trading day' is answered by ROW ABSENCE in the trading_days view, never a
    weekday calculation. The daily_repo fixture seeds index_daily for EVERY calendar day in
    _calendar_dates(DAY, 200) -- weekends and holidays included -- so 2026-01-01 genuinely WAS a
    trading day for this fixture and the old comment ('never inserted into index_daily') was wrong
    about its own fixture (12-RESEARCH.md Pitfall 4). Punch the hole explicitly instead: delete the
    interior COMPOSITE row so the date is truly absent while loaded_range's [min, max] is unchanged
    (2026-01-01 is interior to 2025-11-28 .. 2026-06-15, so is_trading_day answers False rather
    than raising CalendarRangeError). A clean skip still writes and COMMITS its SKIPPED run-log row
    -- OPS-02/OPS-09: a skipped day that never reaches the remote is indistinguishable from a Mac
    that never woke."""
    non_trading = dt.date(2026, 1, 1)
    pg_conn.execute(
        "DELETE FROM index_daily WHERE index_code = 'COMPOSITE' AND ts = %(ts)s",
        {"ts": non_trading},
    )
    before = _commit_count(daily_repo)

    outcome = de.run_date(pg_conn, day=non_trading, repo_root=daily_repo)

    assert outcome.skipped is True
    assert outcome.skip_reason is not None
    assert "not a trading day" in outcome.skip_reason
    assert not (daily_repo / "reports" / "daily" / "2026-01-01.md").exists()
    assert _commit_count(daily_repo) == before + 1
    assert _git_log_subjects(daily_repo)[0].startswith("ops(OPS-02): 2026-01-01 run SKIPPED")


@pytest.mark.integration
def test_a_broken_risk_step_does_not_suppress_the_brief(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("synthetic risk engine failure")

    monkeypatch.setattr(de, "write_risk", _boom)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is True
    assert any("risk" in e for e in outcome.errors)
    brief_text = (daily_repo / "reports" / "daily" / "2026-06-15.md").read_text(encoding="utf-8")
    assert "## Risk" in brief_text
    # No risk_verdicts rows were written for this date, so the section renders the empty form.
    assert "_None._" in brief_text


@pytest.mark.integration
def test_a_broken_grading_step_leaves_matured_empty_and_records_the_error(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("synthetic grading failure")

    monkeypatch.setattr(de.grading, "grade_matured", _boom)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is True
    assert any("grading" in e for e in outcome.errors)
    assert outcome.graded == 0
    assert outcome.skipped_grades == 0


@pytest.mark.integration
def test_a_broken_render_step_still_writes_a_degraded_brief(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """06-VERIFICATION.md gap #3 / WR-05: render_brief blowing up must never cost the day its
    committed file -- BRIEF-01 has no exception for 'rendering itself broke'."""

    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("synthetic render_brief failure")

    monkeypatch.setattr(de, "render_brief", _boom)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is True
    assert any("render_brief" in e for e in outcome.errors)
    brief_path = daily_repo / "reports" / "daily" / "2026-06-15.md"
    assert brief_path.exists()
    brief_text = brief_path.read_text(encoding="utf-8")
    assert "model_version: deterministic" in brief_text
    assert "BRIEF UNAVAILABLE" in brief_text


@pytest.mark.integration
def test_a_broken_load_brief_inputs_step_still_writes_a_degraded_brief(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("synthetic load_brief_inputs failure")

    monkeypatch.setattr(de, "load_brief_inputs", _boom)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is True
    assert any("load_brief_inputs" in e for e in outcome.errors)
    brief_path = daily_repo / "reports" / "daily" / "2026-06-15.md"
    assert brief_path.exists()
    brief_text = brief_path.read_text(encoding="utf-8")
    assert "model_version: deterministic" in brief_text
    assert "BRIEF UNAVAILABLE" in brief_text


@pytest.mark.integration
def test_a_broken_scorecard_step_does_not_suppress_the_brief_or_clobber_existing_scorecard(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A scorecard-rendering failure must never overwrite an existing reports/scorecard.md with
    empty or garbage content -- the pre-existing file's content must survive byte-identical."""
    # Seed an existing scorecard.md from a prior good run.
    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)
    scorecard_path = daily_repo / "reports" / "scorecard.md"
    existing_content = scorecard_path.read_text(encoding="utf-8")
    assert existing_content  # sanity: the seed run actually wrote something

    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("synthetic scorecard failure")

    monkeypatch.setattr(de, "render_scorecard", _boom)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is True or outcome.committed is False  # brief may be identical
    assert any("scorecard" in e for e in outcome.errors)
    brief_path = daily_repo / "reports" / "daily" / "2026-06-15.md"
    assert brief_path.exists()
    assert scorecard_path.read_text(encoding="utf-8") == existing_content


def _prediction_row(
    *, id_: str, made_at: dt.date, matures_at: dt.date, ref_price: float = 1000.0
) -> PredictionRow:
    horizon_days = (matures_at - made_at).days
    return PredictionRow(
        schema_version=1,
        id=id_,  # type: ignore[arg-type]
        ticker=TICKER,
        security_id="00000000-0000-0000-0000-0000000000a1",  # type: ignore[arg-type]
        made_at=made_at,
        rating="HOLD",
        conviction=3,
        horizon_days=horizon_days,
        ref_price=ref_price,
        fair_value=None,
        stop=None,
        targets=[],
        thesis_hash="a" * 40,
        matures_at=matures_at,
        recorded_at=made_at,
        backdated=False,
        thesis_hash_commit="b" * 40,
        ref_price_source="test",
        note=None,
        graded_at=None,
        outcome_px=None,
        raw_return=None,
        bench_return=None,
        alpha=None,
        hit=None,
    )


@pytest.mark.integration
def test_ledger04_grades_a_matured_prediction_and_the_scorecard_reflects_it(
    daily_repo: Path, pg_conn: psycopg.Connection[Any]
) -> None:
    # 12-RESEARCH.md Summary #2 / LEDGER-04: made_at MUST fall inside the daily_repo fixture's
    # seeded index_daily window, _calendar_dates(DAY, 200) = 2025-11-28 .. 2026-06-15. At
    # DAY - 365 the benchmark leg's _index_close_on_or_before() finds no row within
    # grading.MAX_PRICE_LOOKBACK_DAYS (10 calendar days) and grade_matured correctly returns a
    # SkippedGrade per its D-11 contract ("a prediction with no usable price is left UNGRADED,
    # never graded against a substituted price") -- so outcome.graded was 0 because the test asked
    # for a price the fixture never had, not because grading is broken. 180 days still exercises
    # the real maturity + benchmark-return path and needs no fixture change (ROADMAP phase-12
    # success criterion 2 forbids widening the fixture).
    made_at = DAY - dt.timedelta(days=180)
    row = _prediction_row(
        id_="11111111-1111-1111-1111-111111111111", made_at=made_at, matures_at=DAY
    )
    ledger_path = daily_repo / LEDGER_PATH
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_text(row.model_dump_json() + "\n", encoding="utf-8", newline="\n")
    scratch_git(daily_repo, "add", str(LEDGER_PATH))
    scratch_git(daily_repo, "commit", "-qm", "seed one matured prediction")

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.graded == 1
    graded_rows = read_predictions(ledger_path)
    assert graded_rows[0].graded_at is not None
    assert graded_rows[0].outcome_px is not None

    before = json.loads(row.model_dump_json())
    after = json.loads(graded_rows[0].model_dump_json())
    changed_fields = {k for k in after if after[k] != before.get(k)}
    assert changed_fields <= {"graded_at", "outcome_px", "raw_return", "bench_return", "alpha",
                               "hit"}

    scorecard_text = (daily_repo / "reports" / "scorecard.md").read_text(encoding="utf-8")
    assert "| Graded (matured) | 1 |" in scorecard_text


@pytest.mark.integration
def test_main_with_start_end_iterates_and_continues_past_a_failing_date(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
    capsys: Any,
) -> None:
    import os

    other_day = DAY - dt.timedelta(days=1)
    real_run_date = de.run_date

    def _flaky(conn: Any, *, day: dt.date, **kwargs: Any) -> Any:
        if day == other_day:
            raise RuntimeError("synthetic date-level failure")
        return real_run_date(conn, day=day, **kwargs)

    monkeypatch.setattr(de, "run_date", _flaky)

    argv = [
        "daily_engine.py",
        "--start", other_day.isoformat(),
        "--end", DAY.isoformat(),
        "--dsn", os.environ["IDX_POSTGRES_TEST_DSN"],
        # Root-cause fix (post-12-04 verification): main() defaults repo_root to REPO_ROOT (the
        # real checkout) when unset. This is the only test in the file that calls de.main()
        # end-to-end rather than de.run_date(..., repo_root=daily_repo) directly, and it was
        # silently reading/writing/committing into the live repository -- confirmed live,
        # corrupting the real ledger/run_log.jsonl row and reports for 2026-06-15 four times in a
        # row during phase-12 verification (restored in commit e7d715d, then again after this
        # bug recurred). --repo-root closes the hole for every future caller of main(), not just
        # this test.
        "--repo-root", str(daily_repo),
    ]
    result = de.main(argv)

    assert result == 1
    out = capsys.readouterr().out
    assert "ERROR" in out
    assert other_day.isoformat() in out


# ---------------------------------------------------------------------------
# plan 09-12 -- D-03's LLM analysis step and its four preflight gates
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_llm_step_skipped_when_no_triggers(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PIPE-01: a quiet day (no fired triggers, the default seeded scenario) runs the LLM step
    and it returns having spawned nothing."""
    dispatch_spy = _spy(return_value=_dispatch_outcome())
    monkeypatch.setattr(de, "dispatch", dispatch_spy)

    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert dispatch_spy.calls == []
    rows = read_run_log(daily_repo / de.RUN_LOG_PATH)
    row = next(r for r in rows if r.date == DAY)
    assert row.token_usage == 0


@pytest.mark.integration
def test_pipe17_preflight_abort(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With `check_journal` stubbed unwritable, dispatch is NOT called, an error naming the
    journal and its reasons is recorded, and the brief is still written and committed."""
    monkeypatch.setattr(
        de, "write_triggers",
        lambda conn, *, day: _trigger_run_outcome(fired=(_trigger_row(),), day=day),
    )
    monkeypatch.setattr(
        de, "check_journal",
        lambda repo_root: _FakeHealth(writable=False, reasons=["synthetic: lock held"]),
    )
    dispatch_spy = _spy(return_value=_dispatch_outcome())
    monkeypatch.setattr(de, "dispatch", dispatch_spy)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert dispatch_spy.calls == []
    assert any("journal" in e and "unwritable" in e for e in outcome.errors)
    assert outcome.committed is True


@pytest.mark.integration
def test_pipe15_monthly_budget_exceeded_aborts(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PIPE-15: a run log whose trailing-month token_usage already exceeds the monthly ceiling
    (policy/IPS.md's real 12,600,000) aborts before dispatch, naming BudgetExceeded."""
    prior_day = DAY - dt.timedelta(days=1)
    started = dt.datetime.combine(prior_day, dt.time(9, 0), tzinfo=de.JAKARTA_TZ)
    finished = dt.datetime.combine(prior_day, dt.time(9, 30), tzinfo=de.JAKARTA_TZ)
    # Built directly against RunLogRow (not _build_run_log_row) so this seed does not depend on
    # plan 09-12 Task 2's token_usage wiring -- Task 1's own gate needs only a prior high-spend
    # row to exist in the log, regardless of which code path writes token_usage in general.
    seed_row = de.RunLogRow(
        schema_version=1, date=prior_day, started_at=started, finished_at=finished,
        duration_s=(finished - started).total_seconds(), status="OK", tickers_covered=(),
        quiet=True, decisions=0, blocking_gap=False, graded=0, token_usage=13_000_000,
        committed=True, commit_sha="deadbeef", errors=(),
    )
    de.upsert_run_row(daily_repo / de.RUN_LOG_PATH, seed_row)

    monkeypatch.setattr(
        de, "write_triggers",
        lambda conn, *, day: _trigger_run_outcome(fired=(_trigger_row(),), day=day),
    )
    dispatch_spy = _spy(return_value=_dispatch_outcome())
    monkeypatch.setattr(de, "dispatch", dispatch_spy)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert dispatch_spy.calls == []
    assert any("BudgetExceeded" in e for e in outcome.errors)
    assert outcome.committed is True


@pytest.mark.integration
def test_pipe15_unparseable_ceilings_aborts(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PIPE-15: an IPS.md section that will not parse (LlmCeilingError) skips the LLM step with
    a recorded error and does not crash the run."""

    def _raise_llm_ceiling_error(path: Path) -> Any:
        raise LlmCeilingError(f"{path}: synthetic -- no parseable LLM Run Ceilings section")

    monkeypatch.setattr(de, "load_ceilings", _raise_llm_ceiling_error)
    monkeypatch.setattr(
        de, "write_triggers",
        lambda conn, *, day: _trigger_run_outcome(fired=(_trigger_row(),), day=day),
    )
    dispatch_spy = _spy(return_value=_dispatch_outcome())
    monkeypatch.setattr(de, "dispatch", dispatch_spy)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert dispatch_spy.calls == []
    assert any("LlmCeilingError" in e for e in outcome.errors)
    assert outcome.committed is True


@pytest.mark.integration
def test_pipe16_gate_breach_files_report_and_aborts(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PIPE-16: with `load_escalation_stats` stubbed to a 35% rate (over the 30% gate), dispatch
    is NOT called, `write_miscalibration_report` IS called, and the error names the rate and
    the gate."""
    stats = _escalation_stats(evaluated_days=20, escalated_days=7)  # 35% > 30% gate
    monkeypatch.setattr(de, "load_escalation_stats", lambda conn, *, day: stats)
    write_report_spy = _spy(return_value=(True, "abc1234"))
    monkeypatch.setattr(de, "write_miscalibration_report", write_report_spy)
    monkeypatch.setattr(
        de, "write_triggers",
        lambda conn, *, day: _trigger_run_outcome(fired=(_trigger_row(),), day=day),
    )
    dispatch_spy = _spy(return_value=_dispatch_outcome())
    monkeypatch.setattr(de, "dispatch", dispatch_spy)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert dispatch_spy.calls == []
    assert len(write_report_spy.calls) == 1
    assert any("35.0%" in e and "30% automated gate" in e for e in outcome.errors)


@pytest.mark.integration
def test_pipe16_kpi_breach_under_gate_still_dispatches(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D-11: a 25% rate breaches the 20% informational KPI but not the 30% gate -- dispatch
    still happens."""
    stats = _escalation_stats(evaluated_days=20, escalated_days=5)  # 25%: KPI yes, gate no
    monkeypatch.setattr(de, "load_escalation_stats", lambda conn, *, day: stats)
    monkeypatch.setattr(
        de, "write_triggers",
        lambda conn, *, day: _trigger_run_outcome(fired=(_trigger_row(),), day=day),
    )
    dispatch_spy = _spy(return_value=_dispatch_outcome(tokens=500))
    monkeypatch.setattr(de, "dispatch", dispatch_spy)

    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert len(dispatch_spy.calls) == 1


@pytest.mark.integration
def test_dry_run_never_calls_dispatch(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A dry run never spends: `dispatch` is not called even when triggers fired."""
    monkeypatch.setattr(
        de, "evaluate_triggers",
        lambda conn, *, day: _trigger_run_outcome(fired=(_trigger_row(),), day=day),
    )
    dispatch_spy = _spy(return_value=_dispatch_outcome())
    monkeypatch.setattr(de, "dispatch", dispatch_spy)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo, dry_run=True)

    assert dispatch_spy.calls == []
    assert outcome.committed is False


@pytest.mark.integration
def test_triggered_day_dispatches_once_with_plan_and_cooling_off(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """On a triggered day with all gates open, `dispatch` is called exactly once with a
    `DispatchPlan` built from the fired triggers and the real `policy/routing.yml`, and with a
    `cooling_off` mapping keyed by ticker."""
    monkeypatch.setattr(
        de, "write_triggers",
        lambda conn, *, day: _trigger_run_outcome(
            fired=(_trigger_row(trigger_id="T_MOVE"),), day=day,
        ),
    )
    dispatch_spy = _spy(return_value=_dispatch_outcome(tokens=100))
    monkeypatch.setattr(de, "dispatch", dispatch_spy)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert len(dispatch_spy.calls) == 1
    args, kwargs = dispatch_spy.calls[0]
    plan = args[0]
    assert isinstance(plan, DispatchPlan)
    assert [t.ticker for t in plan.dispatching] == [TICKER]
    assert plan.dispatching[0].analysts == ("A2",)
    assert kwargs["repo_root"] == daily_repo
    assert TICKER in kwargs["cooling_off"]
    assert kwargs["triggers_by_ticker"][TICKER][0].trigger_id == "T_MOVE"
    assert callable(kwargs["post_analyst_check"])  # PIPE-20 guard wired (plan 25-06)
    assert callable(kwargs["post_synthesis_check"])  # WR-01 R3 citation audit wired (plan 25-10)
    assert outcome.committed is True


@pytest.mark.integration
def test_cooling_off_map_suppresses_unless_always_escalating(
    daily_repo: Path, pg_conn: psycopg.Connection[Any],
) -> None:
    """PIPE-14: a position reviewed 2 trading days ago with no always-escalating trigger is
    suppressed; the same review age with an always-escalating trigger is not."""
    two_days_ago = DAY - dt.timedelta(days=2)
    _write_position(daily_repo / "positions" / "AAAA.md", ticker="AAAA", last_reviewed=two_days_ago)
    _write_position(daily_repo / "positions" / "BBBB.md", ticker="BBBB", last_reviewed=two_days_ago)

    plan = DispatchPlan(
        day=DAY,
        tickers=(
            TickerDispatch(
                ticker="AAAA", analysts=("A2",), escalated=False,
                routed_classes=("Price",), always_escalating=False, reason="test",
            ),
            TickerDispatch(
                ticker="BBBB", analysts=("A2",), escalated=False,
                routed_classes=("Level",), always_escalating=True, reason="test",
            ),
        ),
    )

    cooling = de._cooling_off_map(pg_conn, day=DAY, plan=plan, repo_root=daily_repo)

    assert cooling["AAAA"].suppressed is True
    assert cooling["BBBB"].suppressed is False


@pytest.mark.integration
def test_llm_step_exception_does_not_suppress_the_brief(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An exception raised inside the LLM step is recorded in errors and the run still produces
    and commits a brief -- the step() contract holds."""

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("synthetic llm-analysis failure")

    monkeypatch.setattr(de, "_llm_analysis_step", _boom)

    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is True
    assert any("llm-analysis" in e for e in outcome.errors)
    brief_path = daily_repo / "reports" / "daily" / "2026-06-15.md"
    assert brief_path.exists()


@pytest.mark.integration
def test_llm_step_runs_after_risk_and_before_load_brief_inputs(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The LLM step runs AFTER write_risk and BEFORE load_brief_inputs -- call ordering,
    recorded with spies wrapping the real functions so the rest of the pipeline behaves
    normally."""
    order: list[str] = []

    real_write_risk = de.write_risk

    def _write_risk_spy(conn: Any, *, day: dt.date) -> Any:
        order.append("risk")
        return real_write_risk(conn, day=day)

    real_llm_step = de._llm_analysis_step

    def _llm_step_spy(conn: Any, **kwargs: Any) -> Any:
        order.append("llm-analysis")
        return real_llm_step(conn, **kwargs)

    real_load_brief_inputs = de.load_brief_inputs

    def _load_brief_inputs_spy(conn: Any, **kwargs: Any) -> Any:
        order.append("load_brief_inputs")
        return real_load_brief_inputs(conn, **kwargs)

    monkeypatch.setattr(de, "write_risk", _write_risk_spy)
    monkeypatch.setattr(de, "_llm_analysis_step", _llm_step_spy)
    monkeypatch.setattr(de, "load_brief_inputs", _load_brief_inputs_spy)

    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert order == ["risk", "llm-analysis", "load_brief_inputs"]


# ---------------------------------------------------------------------------
# plan 09-12 -- token accounting into RunLogRow and the escalation KPI in status.md
# ---------------------------------------------------------------------------


def test_build_run_log_row_token_usage() -> None:
    now = dt.datetime(2026, 6, 15, 9, 0, tzinfo=de.JAKARTA_TZ)
    row = de._build_run_log_row(
        day=DAY, started_at=now, finished_at=now, skipped=False, skip_reason=None,
        tickers_covered=(), quiet=True, decisions=0, blocking_gap=False, graded=0,
        committed=True, commit_sha="abc1234", errors=(), token_usage=12345,
    )
    assert row.token_usage == 12345


@pytest.mark.integration
def test_triggered_run_writes_dispatch_token_usage(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        de, "write_triggers",
        lambda conn, *, day: _trigger_run_outcome(fired=(_trigger_row(),), day=day),
    )
    monkeypatch.setattr(de, "dispatch", lambda *a, **kw: _dispatch_outcome(tokens=47_000))

    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    rows = read_run_log(daily_repo / de.RUN_LOG_PATH)
    row = next(r for r in rows if r.date == DAY)
    assert row.token_usage == 47_000


@pytest.mark.integration
def test_quiet_run_writes_zero_token_usage(
    daily_repo: Path, pg_conn: psycopg.Connection[Any],
) -> None:
    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    rows = read_run_log(daily_repo / de.RUN_LOG_PATH)
    row = next(r for r in rows if r.date == DAY)
    assert row.token_usage == 0


@pytest.mark.integration
def test_gate_aborted_run_writes_zero_token_usage(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        de, "write_triggers",
        lambda conn, *, day: _trigger_run_outcome(fired=(_trigger_row(),), day=day),
    )
    monkeypatch.setattr(
        de, "check_journal",
        lambda repo_root: _FakeHealth(writable=False, reasons=["synthetic: locked"]),
    )
    dispatch_spy = _spy(return_value=_dispatch_outcome(tokens=999))
    monkeypatch.setattr(de, "dispatch", dispatch_spy)

    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert dispatch_spy.calls == []
    rows = read_run_log(daily_repo / de.RUN_LOG_PATH)
    row = next(r for r in rows if r.date == DAY)
    assert row.token_usage == 0


@pytest.mark.integration
def test_persist_run_log_passes_escalation_to_status_md(
    daily_repo: Path, pg_conn: psycopg.Connection[Any],
) -> None:
    now = dt.datetime(2026, 6, 15, 9, 0, tzinfo=de.JAKARTA_TZ)
    row = de._build_run_log_row(
        day=DAY, started_at=now, finished_at=now, skipped=False, skip_reason=None,
        tickers_covered=(), quiet=True, decisions=0, blocking_gap=False, graded=0,
        committed=True, commit_sha="deadbeef", errors=(),
    )
    stats = _escalation_stats(evaluated_days=20, escalated_days=3)

    de._persist_run_log(repo_root=daily_repo, row=row, generated_at=now, escalation=stats)

    content = (daily_repo / "reports" / "status.md").read_text(encoding="utf-8")
    assert "## Escalation rate (KPI)" in content


@pytest.mark.integration
def test_persist_run_log_without_escalation_matches_pre_change_render(
    daily_repo: Path, pg_conn: psycopg.Connection[Any],
) -> None:
    """`_persist_run_log` called with `escalation=None` (the default) renders `reports/status.md`
    exactly as `render_status_markdown` would with no escalation argument -- pre-09-12
    callers/tests keep working unchanged."""
    now = dt.datetime(2026, 6, 15, 9, 0, tzinfo=de.JAKARTA_TZ)
    row = de._build_run_log_row(
        day=DAY, started_at=now, finished_at=now, skipped=False, skip_reason=None,
        tickers_covered=(), quiet=True, decisions=0, blocking_gap=False, graded=0,
        committed=True, commit_sha="deadbeef", errors=(),
    )

    de._persist_run_log(repo_root=daily_repo, row=row, generated_at=now)

    content = (daily_repo / "reports" / "status.md").read_text(encoding="utf-8")
    expected = de.render_status_markdown(
        read_run_log(daily_repo / de.RUN_LOG_PATH), generated_at=now,
    )
    assert content == expected
    assert "## Escalation rate (KPI)" not in content


@pytest.mark.integration
def test_rerun_replaces_token_usage_not_accumulate(
    daily_repo: Path, pg_conn: psycopg.Connection[Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`upsert_run_row`'s existing contract, asserted here because a double-counted month would
    silently move the budget gate: a rerun REPLACES the row for a date, and the second run's
    token figure is the one that survives."""
    monkeypatch.setattr(
        de, "write_triggers",
        lambda conn, *, day: _trigger_run_outcome(fired=(_trigger_row(),), day=day),
    )

    monkeypatch.setattr(de, "dispatch", lambda *a, **kw: _dispatch_outcome(tokens=1_000))
    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    monkeypatch.setattr(de, "dispatch", lambda *a, **kw: _dispatch_outcome(tokens=2_000))
    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    rows = [r for r in read_run_log(daily_repo / de.RUN_LOG_PATH) if r.date == DAY]
    assert len(rows) == 1
    assert rows[0].token_usage == 2_000


# ---------------------------------------------------------------------------
# Phase 25 plan 06 -- PIPE-20 post-A2 guard (D-25-05)
# ---------------------------------------------------------------------------


class _RecordingBackend:
    def __init__(self, raw: bytes | None) -> None:
        self.raw = raw
        self.reads: list[tuple[str, str]] = []

    def read_file(self, path: str, *, at: str = "HEAD") -> bytes | None:
        self.reads.append((path, at))
        return self.raw


def test_a2_ta_check_non_a2_agent_returns_empty_without_backend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _boom(repo_root: Path) -> Any:
        raise AssertionError("backend must not be touched for non-A2")

    monkeypatch.setattr(de, "_journal_backend", _boom)
    check = de._a2_ta_check(None, Path("/tmp/repo"))
    assert check("BBCA", "A4", DAY) == ()


def test_a2_ta_check_missing_artifact_is_a_problem(monkeypatch: pytest.MonkeyPatch) -> None:
    backend = _RecordingBackend(None)
    monkeypatch.setattr(de, "_journal_backend", lambda repo_root: backend)
    check = de._a2_ta_check(None, Path("/tmp/repo"))
    problems = check("BBCA", "A2", DAY)
    assert len(problems) == 1
    assert "PIPE-20" in problems[0]
    assert f"analysis/BBCA/{DAY.isoformat()}/a2.md" in problems[0]


def test_a2_ta_check_delegates_to_live_verifier(monkeypatch: pytest.MonkeyPatch) -> None:
    from engine.analysis.artifact_io import render_artifact
    from engine.schema.analysis_artifact import AnalysisArtifact, Finding, GapNote
    from engine.ta.finding_grammar import ta_source

    art = AnalysisArtifact(
        ticker="BBCA", date=DAY, agent_id="A2", data_confidence=4, data_asof=DAY,
        sources=["computed:ta_engine"],
        findings=[
            Finding(
                label="TA daily swing 2026-07-13 high price", value="9000", as_of=DAY,
                source=ta_source("1"),
            )
        ],
        narrative="Short technical read.", changes_since_last_run="None.",
        data_gaps=[GapNote(tier="STRUCTURAL", detail="No gaps")],
    )
    backend = _RecordingBackend(render_artifact(art).encode("utf-8"))
    monkeypatch.setattr(de, "_journal_backend", lambda repo_root: backend)
    monkeypatch.setattr(
        "engine.analysis.ta_evidence_check.verify_ta_findings_live",
        lambda conn, a: ["PIPE-20 MISMATCH: y"],
    )
    check = de._a2_ta_check(None, Path("/tmp/repo"))
    assert check("BBCA", "A2", DAY) == ("PIPE-20 MISMATCH: y",)
    assert backend.reads == [(f"analysis/BBCA/{DAY.isoformat()}/a2.md", "HEAD")]


def _r3_raw(citations: list[dict[str, str]]) -> bytes:
    from engine.analysis.artifact_io import render_artifact
    from engine.schema.analysis_artifact import AnalysisArtifact

    art = AnalysisArtifact.model_validate(
        {
            "schema_version": 1,
            "ticker": "BBCA",
            "date": DAY.isoformat(),
            "data_asof": DAY.isoformat(),
            "agent_id": "R3",
            "data_confidence": 4,
            "sources": [f"analysis/BBCA/{DAY.isoformat()}/a4.md"],
            "findings": [
                {
                    "label": "synthesis note", "value": "n/a",
                    "as_of": DAY.isoformat(), "source": "analysis",
                }
            ],
            "narrative": "Thesis holds on the analyst evidence.",
            "changes_since_last_run": "None.",
            "data_gaps": [{"tier": "STRUCTURAL", "detail": "No gaps"}],
            "thesis_status": "INTACT",
            "disconfirming_evidence": "None found.",
            "citations": citations,
        }
    )
    return render_artifact(art).encode("utf-8")


_CITE_A4 = {"agent_id": "A4", "label": "net income", "value": "1,000"}
_CITE_A2 = {"agent_id": "A2", "label": "TA daily close", "value": "9,000"}


def test_r3_citation_audit_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    backend = _RecordingBackend(_r3_raw([_CITE_A4]))
    monkeypatch.setattr(de, "_journal_backend", lambda repo_root: backend)
    assert de._r3_citation_audit(Path("/tmp/repo"))("BBCA", DAY, ("A4",)) == ()
    assert backend.reads == [(f"analysis/BBCA/{DAY.isoformat()}/r3.md", "HEAD")]


def test_r3_citation_audit_flags_excluded_analyst(monkeypatch: pytest.MonkeyPatch) -> None:
    backend = _RecordingBackend(_r3_raw([_CITE_A4, _CITE_A2]))
    monkeypatch.setattr(de, "_journal_backend", lambda repo_root: backend)
    problems = de._r3_citation_audit(Path("/tmp/repo"))("BBCA", DAY, ("A4",))
    assert len(problems) == 1
    assert "PIPE-20 R3 cited excluded analyst(s) ['A2']" in problems[0]
    assert f"analysis/BBCA/{DAY.isoformat()}/r3.md" in problems[0]


def test_r3_citation_audit_allows_verified_a2(monkeypatch: pytest.MonkeyPatch) -> None:
    backend = _RecordingBackend(_r3_raw([_CITE_A2]))
    monkeypatch.setattr(de, "_journal_backend", lambda repo_root: backend)
    assert de._r3_citation_audit(Path("/tmp/repo"))("BBCA", DAY, ("A2", "A4")) == ()


def test_r3_citation_audit_missing_artifact_is_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    backend = _RecordingBackend(None)
    monkeypatch.setattr(de, "_journal_backend", lambda repo_root: backend)
    assert de._r3_citation_audit(Path("/tmp/repo"))("BBCA", DAY, ("A4",)) == ()
