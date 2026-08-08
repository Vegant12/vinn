"""GOV-02 tests: forbidden extensions, size cap, and the watchlist/.gitkeep permission.

Every test that needs a git tree uses the `scratch_repo` fixture and `git` helper from
conftest.py, writes a file, commits it, then calls `violations(tracked_blobs("HEAD"))` with
cwd set to the scratch repo.
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from engine.checks.repo_hygiene import main, tracked_blobs, violations
from engine.tests.conftest import git


def _commit_file(repo: Path, relpath: str, content: bytes) -> None:
    target = repo / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    git(repo, "add", relpath)
    git(repo, "commit", "-qm", f"add {relpath}")


def test_rejects_csv(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _commit_file(scratch_repo, "data.csv", b"a,b\n1,2\n")
    monkeypatch.chdir(scratch_repo)
    found = list(violations(tracked_blobs("HEAD")))
    matches = [v for v in found if ".csv" in v]
    assert len(matches) == 1, found


def test_rejects_pdf(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _commit_file(scratch_repo, "statement.pdf", b"%PDF-1.4\n")
    monkeypatch.chdir(scratch_repo)
    found = list(violations(tracked_blobs("HEAD")))
    matches = [v for v in found if ".pdf" in v]
    assert len(matches) == 1, found


def test_rejects_png(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _commit_file(scratch_repo, "chart.png", b"\x89PNG\r\n\x1a\n")
    monkeypatch.chdir(scratch_repo)
    found = list(violations(tracked_blobs("HEAD")))
    matches = [v for v in found if ".png" in v]
    assert len(matches) == 1, found


def test_rejects_parquet(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _commit_file(scratch_repo, "bars.parquet", b"PAR1")
    monkeypatch.chdir(scratch_repo)
    found = list(violations(tracked_blobs("HEAD")))
    matches = [v for v in found if ".parquet" in v]
    assert len(matches) == 1, found


@pytest.mark.parametrize(
    "suffix",
    [".xlsx", ".xls", ".zip", ".jpg", ".jpeg", ".gif", ".webp", ".db", ".sqlite"],
)
def test_rejects_extended_denylist(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    _commit_file(scratch_repo, f"file{suffix}", b"binary-ish-content")
    monkeypatch.chdir(scratch_repo)
    found = list(violations(tracked_blobs("HEAD")))
    matches = [v for v in found if suffix in v and "D-22" in v]
    assert len(matches) == 1, found


def test_rejects_oversize_blob(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _commit_file(scratch_repo, "big.bin", b"\x00" * 2_000_000)
    monkeypatch.chdir(scratch_repo)
    found = list(violations(tracked_blobs("HEAD")))
    matches = [v for v in found if "exceeds" in v]
    assert len(matches) == 1, found


def test_size_boundary(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _commit_file(scratch_repo, "exactly.bin", b"\x00" * 1_048_576)
    monkeypatch.chdir(scratch_repo)
    rows = tracked_blobs("HEAD")
    exactly_violations = [
        v for v in violations(rows) if "exactly.bin" in v and "exceeds" in v
    ]
    assert exactly_violations == []

    _commit_file(scratch_repo, "over.bin", b"\x00" * 1_048_577)
    rows = tracked_blobs("HEAD")
    over_violations = [v for v in violations(rows) if "over.bin" in v and "exceeds" in v]
    assert len(over_violations) == 1, over_violations


def test_accepts_clean_tree(scratch_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _commit_file(scratch_repo, "a.md", b"# hello\n")
    _commit_file(scratch_repo, "b.yml", b"key: value\n")
    monkeypatch.chdir(scratch_repo)
    found = list(violations(tracked_blobs("HEAD")))
    assert found == []


def test_accepts_gitkeep_in_watchlist(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _commit_file(scratch_repo, "watchlist/.gitkeep", b"")
    _commit_file(scratch_repo, "positions/.gitkeep", b"")
    monkeypatch.chdir(scratch_repo)
    found = list(violations(tracked_blobs("HEAD")))
    assert found == []
    # Pin the reason the denylist ignores .gitkeep, rather than leaving it incidental.
    assert PurePosixPath("watchlist/.gitkeep").suffix == ""


def test_real_repo_is_clean() -> None:
    assert main([""]) == 0
