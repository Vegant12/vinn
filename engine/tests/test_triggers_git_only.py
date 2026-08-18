"""engine/tests/test_triggers_git_only.py -- Phase 5's Success Criterion 5 demonstration.

Proves: position state is readable from a shallow git clone with no journal service, no MCP
client, and no database configured anywhere in the environment (TRIG-05). Mirrors
test_ca_replay.py's own scope register: this suite proves exactly the claim above, and nothing
more -- it does NOT prove the whole daily pipeline runs without Postgres, since the market-fact
half of the trigger engine (plan 05-06 Task 2/3) genuinely needs the database. Only
`engine.triggers.positions.load_holdings` -- reading `positions/*.md` from a git working tree --
is exercised here.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import frontmatter
import pytest

from engine.journal.frontmatter_io import HANDLER
from engine.tests.conftest import git
from engine.triggers.positions import load_holdings

POSITION_FIXTURE = Path(__file__).parent / "fixtures" / "position_valid.md"
SOLD_FIXTURE = Path(__file__).parent / "fixtures" / "position_valid_sold.md"
WATCHLIST_FIXTURE = Path(__file__).parent / "fixtures" / "watchlist_valid.md"


def _commit_fixture(repo: Path, fixture: Path, relpath: str) -> Path:
    dest = repo / relpath
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(fixture.read_bytes())
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", f"add {relpath}")
    return dest


def test_load_holdings_filters_sold_and_watchlist(scratch_repo: Path) -> None:
    _commit_fixture(scratch_repo, POSITION_FIXTURE, "positions/BBCA.md")
    _commit_fixture(scratch_repo, SOLD_FIXTURE, "positions/TLKM.md")
    _commit_fixture(scratch_repo, WATCHLIST_FIXTURE, "watchlist/ASII.md")

    holdings = load_holdings(scratch_repo)

    assert len(holdings) == 1
    assert holdings[0].ticker == "BBCA"
    assert holdings[0].status == "HOLDING"


def test_load_holdings_over_the_real_repository() -> None:
    holdings = load_holdings()
    assert tuple(position.ticker for position in holdings) == ("BBCA", "BBRI", "CBDK")


def test_load_holdings_from_a_shallow_clone(tmp_path: Path, scratch_repo: Path) -> None:
    _commit_fixture(scratch_repo, POSITION_FIXTURE, "positions/BBCA.md")
    _commit_fixture(scratch_repo, SOLD_FIXTURE, "positions/TLKM.md")

    dest = tmp_path / "shallow_clone"
    subprocess.run(
        ["git", "clone", "--depth", "1", f"file://{scratch_repo}", str(dest)],
        check=True, capture_output=True, text=True,
    )
    is_shallow = subprocess.run(
        ["git", "-C", str(dest), "rev-parse", "--is-shallow-repository"],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    assert is_shallow == "true"

    holdings = load_holdings(dest)
    assert tuple(position.ticker for position in holdings) == ("BBCA",)


def test_load_holdings_needs_no_database_dsn(
    monkeypatch: pytest.MonkeyPatch, scratch_repo: Path
) -> None:
    monkeypatch.delenv("IDX_POSTGRES_DSN", raising=False)
    monkeypatch.delenv("IDX_POSTGRES_TEST_DSN", raising=False)
    _commit_fixture(scratch_repo, POSITION_FIXTURE, "positions/BBCA.md")

    holdings = load_holdings(scratch_repo)
    assert tuple(position.ticker for position in holdings) == ("BBCA",)


def test_positions_module_imports_no_database_or_service() -> None:
    # A fresh interpreter is required -- an in-process check would see modules pytest (or an
    # earlier test in this file) already imported, which would make the assertion meaningless.
    code = (
        "import sys; import engine.triggers.positions as m; "
        "bad = [n for n in sys.modules if n.split('.')[0] in {'psycopg'} "
        "or n.startswith('engine.etl') or n.startswith('engine.ingest')]; "
        "print(bad); sys.exit(1 if bad else 0)"
    )
    repo_root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=repo_root, capture_output=True, text=True,
    )
    assert result.returncode == 0, (
        f"engine.triggers.positions pulled in a database/service module: {result.stdout}"
    )


def test_load_holdings_glob_override(scratch_repo: Path) -> None:
    """The `glob` parameter is exercised directly, not merely defaulted, so a caller pointing
    load_holdings at an alternate layout (e.g. a tmp_path fixture repo in plan 05-06 Task 3's
    integration tests) is proven to work here too."""
    (scratch_repo / "custom").mkdir()
    post = frontmatter.loads(POSITION_FIXTURE.read_text(encoding="utf-8"))
    text = frontmatter.dumps(post, handler=HANDLER)
    if not text.endswith("\n"):
        text += "\n"
    (scratch_repo / "custom" / "BBCA.md").write_text(text, encoding="utf-8", newline="\n")
    git(scratch_repo, "add", "-A")
    git(scratch_repo, "commit", "-qm", "custom layout")

    holdings = load_holdings(scratch_repo, glob="custom/*.md")
    assert tuple(position.ticker for position in holdings) == ("BBCA",)
