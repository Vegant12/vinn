"""engine/tests/test_daily_engine.py -- BRIEF-01/02, LEDGER-04/05, T-06-33..39.

Unit tests (no database) cover the zero-token import proof and the CLI's argument handling.
Integration tests (`@pytest.mark.integration`, `pg_conn`) seed a scratch git repo -- with the
real repo's `policy/` and `universe/` config copied in, since `engine.ledger.store`,
`engine.triggers.mutes`, `engine.risk.portfolio`, `engine.risk.grandfather` and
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

from engine.config import get_settings
from engine.journal.frontmatter_io import HANDLER
from engine.ledger.store import LEDGER_PATH, read_predictions
from engine.schema.prediction import PredictionRow
from engine.tests.conftest import git as scratch_git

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


def _write_position(path: Path, *, ticker: str = TICKER, weight_pct: float = 5.0) -> None:
    metadata = {
        "ticker": ticker,
        "security_id": str(uuid.uuid4()),
        "name": f"{ticker} Test Co",
        "sector": SECTOR,
        "status": "HOLDING",
        "first_covered": dt.date(2025, 1, 1),
        "last_reviewed": DAY,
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


def _copy_config(scratch_repo: Path) -> None:
    """policy/ and universe/ are static config read by module default paths relative to CWD
    (engine.ledger.store, engine.triggers.mutes, engine.risk.portfolio,
    engine.risk.grandfather, engine.schema.tracked_universe) -- copy the real repo's copies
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
    # CR-01: scratch_repo has no configured remote, so a real _push would always fail here --
    # not a bug, just irrelevant to what this file tests (brief/ledger content, not push
    # semantics). test_push_reaches_remote in test_daily_engine_idempotent.py exercises the
    # real push against scratch_remote.
    monkeypatch.setattr(de, "_push", lambda repo_root: None)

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
    path can even import an LLM or MCP client. Fresh interpreter, so this test cannot be fooled
    by a module some earlier test already imported."""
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
            "or n.startswith('mcp') or 'claude' in n.lower()]",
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
    before = _commit_count(daily_repo)
    outcome = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

    assert outcome.committed is True
    assert _commit_count(daily_repo) == before + 1

    brief_path = daily_repo / "reports" / "daily" / "2026-06-15.md"
    scorecard_path = daily_repo / "reports" / "scorecard.md"
    assert brief_path.exists()
    assert scorecard_path.exists()

    lines = brief_path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "---"
    assert lines[1] == "model_version: deterministic"

    subject = _git_log_subjects(daily_repo)[0]
    assert subject.startswith("brief(BRIEF-01): 2026-06-15 ")
    assert "NO CHANGE" in subject or "ACTION REQUIRED" in subject

    show = scratch_git(daily_repo, "show", "--name-only", "--format=", "HEAD")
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
    de.run_date(pg_conn, day=DAY, repo_root=daily_repo)
    before = _commit_count(daily_repo)

    second = de.run_date(pg_conn, day=DAY, repo_root=daily_repo)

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
    non_trading = dt.date(2026, 1, 1)  # never inserted into index_daily, but inside
    # index_daily's loaded [min, max] range (DAY - 199 days .. DAY covers this).
    before = _commit_count(daily_repo)
    outcome = de.run_date(pg_conn, day=non_trading, repo_root=daily_repo)

    assert outcome.skipped is True
    assert outcome.skip_reason is not None
    assert "not a trading day" in outcome.skip_reason
    assert not (daily_repo / "reports" / "daily" / "2026-01-01.md").exists()
    assert _commit_count(daily_repo) == before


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
    made_at = DAY - dt.timedelta(days=365)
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
    ]
    result = de.main(argv)

    assert result == 1
    out = capsys.readouterr().out
    assert "ERROR" in out
    assert other_day.isoformat() in out
