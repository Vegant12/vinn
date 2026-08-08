"""Shared git fixtures. Every git-integration test in this phase uses these."""
from __future__ import annotations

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
