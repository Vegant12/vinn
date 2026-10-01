from __future__ import annotations

import subprocess

import pytest

from engine.journal.paths import git_blob_sha, validate_repo_path


def test_valid_path_returned_unchanged() -> None:
    assert validate_repo_path("positions/BBCA.md") == "positions/BBCA.md"


@pytest.mark.parametrize(
    "bad",
    [
        "", "/etc/passwd", "../x", "positions/../../x", ".git/config", ".git",
        "a\\b", "a\x00b", "positions/",
    ],
)
def test_illegal_paths_rejected(bad: str) -> None:
    with pytest.raises(ValueError, match="illegal journal path"):
        validate_repo_path(bad)


def test_blob_sha_empty() -> None:
    assert git_blob_sha(b"") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"


@pytest.mark.parametrize("data", [b"v1\n", b"line1\r\nline2\r\n", "Rp 1.000 — ü\n".encode()])
def test_blob_sha_matches_git_hash_object(data: bytes) -> None:
    out = subprocess.run(
        ["git", "hash-object", "--stdin"], input=data, capture_output=True, check=True
    ).stdout.decode().strip()
    assert git_blob_sha(data) == out
