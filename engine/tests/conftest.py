"""Shared git fixtures. Every git-integration test in this phase uses these."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

GITATTRIBUTES = "* text=auto eol=lf\n*.md text eol=lf\n"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


def wire_origin(repo: Path) -> Path:
    """Phase 15: LocalCloneBackend fetches origin/main before every read_head/commit, so any
    scratch repo that commits through it needs a real bare `origin`. Created as a sibling
    directory of `repo` (unique per test because tmp_path is), main pushed, upstream set."""
    bare = repo.parent / f"{repo.name}-origin.git"
    git(repo.parent, "init", "--bare", "-q", "-b", "main", str(bare))
    git(repo, "remote", "add", "origin", str(bare))
    git(repo, "push", "-q", "-u", "origin", "main")
    return bare


def second_clone(bare: Path, dest: Path) -> Path:
    """A second working clone of `bare` -- stands in for another writer (e.g. the cloud)."""
    git(bare.parent, "clone", "-q", str(bare), str(dest))
    git(dest, "config", "user.email", "t2@example.invalid")
    git(dest, "config", "user.name", "test2")
    git(dest, "config", "commit.gpgsign", "false")
    return dest


@pytest.fixture
def scratch_repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.invalid")
    git(tmp_path, "config", "user.name", "test")
    git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / ".gitattributes").write_text(GITATTRIBUTES, encoding="utf-8", newline="\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "init")
    return tmp_path


@pytest.fixture
def scratch_remote(tmp_path_factory: pytest.TempPathFactory) -> Path:
    bare = tmp_path_factory.mktemp("remote.git")
    git(bare, "init", "--bare", "-q", "-b", "main")
    return bare


SCHEMA_SQL = Path(__file__).resolve().parents[2] / "infra" / "schema.sql"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-integration",
        action="store_true",
        default=False,
        help="run tests marked `integration` against the live Postgres named by "
        "IDX_POSTGRES_TEST_DSN",
    )
    parser.addoption(
        "--run-live",
        action="store_true",
        default=False,
        help="run tests marked `live` against the real GitHub API (scratch repo); needs "
        "JOURNAL_CONTRACT_GITHUB_PAT",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    run_integration = config.getoption("--run-integration")
    run_live = config.getoption("--run-live")
    skip_integration = pytest.mark.skip(
        reason="needs --run-integration and a live Postgres (docker compose up -d postgres)"
    )
    skip_live = pytest.mark.skip(
        reason="needs --run-live and JOURNAL_CONTRACT_GITHUB_PAT (real GitHub API, scratch repo)"
    )
    for item in items:
        if not run_integration and "integration" in item.keywords:
            item.add_marker(skip_integration)
        if not run_live and "live" in item.keywords:
            item.add_marker(skip_live)


@pytest.fixture
def pg_conn():  # type: ignore[no-untyped-def]
    """Disposable connection with infra/schema.sql applied. DATA-17 tests use this.

    Skips (never fails) when IDX_POSTGRES_TEST_DSN is unset -- an unconfigured machine is not
    a red test. Every test truncates the tables it touches on teardown so ordering is irrelevant.
    """
    dsn = os.environ.get("IDX_POSTGRES_TEST_DSN")
    if not dsn:
        pytest.skip("IDX_POSTGRES_TEST_DSN unset")
    import psycopg

    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        yield conn
        conn.execute(
            "TRUNCATE ohlcv, flow, index_daily, ticker_flags, announcements, corporate_actions, "
            "financials, ownership, macro, etl_run_log, price_reconciliation, indicators, "
            "trigger_runs, triggers, risk_verdicts, manual_kpis, ta_pivots"
        )
