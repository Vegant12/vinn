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


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--run-integration"):
        return
    skip = pytest.mark.skip(
        reason="needs --run-integration and a live Postgres (docker compose up -d postgres)"
    )
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)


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
            "trigger_runs, triggers, risk_verdicts"
        )
