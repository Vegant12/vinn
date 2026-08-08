"""engine/tests/test_validate_watchlist.py -- STATE-09.

The two opposite-direction directory tests close the vacuous-pass trap (RESEARCH
L.5.1 / Pitfall 10): `Path('watchlist').glob('*.md')` and `Path('nonexistent').glob('*.md')`
both return `[]` -- without test_fails_when_watchlist_dir_missing, the whole of STATE-09
would pass vacuously whenever watchlist/ is simply never created.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from engine.checks.validate_watchlist import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_fails_when_watchlist_dir_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No watchlist/ directory at all -- must fail, not pass vacuously.

    `Path('watchlist').glob('*.md')` and `Path('nonexistent').glob('*.md')` both return
    `[]` (RESEARCH L.5.1) -- without this test the whole of STATE-09 passes vacuously.
    """
    monkeypatch.chdir(tmp_path)
    rc = main([])
    assert rc == 1


def test_passes_on_empty_watchlist_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty watchlist/ (only .gitkeep) is the expected, correct Phase-1 state (D-28)."""
    d = tmp_path / "watchlist"
    d.mkdir()
    (d / ".gitkeep").touch()
    monkeypatch.chdir(tmp_path)
    rc = main([])
    assert rc == 0


def test_passes_on_valid_entries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    d = tmp_path / "watchlist"
    d.mkdir()
    (d / "ASII.md").write_text(
        (FIXTURES / "watchlist_valid.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (d / "UNVR.md").write_text(
        (FIXTURES / "watchlist_valid_rejected.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    rc = main([])
    assert rc == 0


def test_rejects_ticker_filename_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A ticker/filename mismatch would quietly defeat the promotion whole-tree check (L.5.1)."""
    d = tmp_path / "watchlist"
    d.mkdir()
    (d / "UNVR.md").write_text(
        (FIXTURES / "watchlist_valid.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    rc = main([])
    assert rc == 1
    err = capsys.readouterr().err
    assert "ASII" in err and "UNVR" in err


def test_real_repo_watchlist_validates() -> None:
    """Standing guard that plan 01-01's watchlist/.gitkeep was really committed."""
    repo_root = Path(__file__).parent.parent.parent
    rc = main(["prog", str(repo_root)])
    assert rc == 0
