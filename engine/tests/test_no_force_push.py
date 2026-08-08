"""GOV-04: the pre-push hook refuses non-fast-forward pushes and deletions of main."""
from __future__ import annotations

import subprocess
from pathlib import Path

from .conftest import git

HOOK = Path(__file__).resolve().parents[2] / "scripts" / "hooks" / "no-force-push.sh"
ZERO = "0" * 40


def run_hook(repo: Path, stdin_text: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(HOOK)],
        input=stdin_text,
        cwd=repo,
        capture_output=True,
        text=True,
    )


def test_rejects_non_fast_forward_to_main(scratch_repo: Path, scratch_remote: Path) -> None:
    git(scratch_repo, "remote", "add", "origin", str(scratch_remote))
    git(scratch_repo, "push", "-q", "origin", "main")
    old_sha = git(scratch_repo, "rev-parse", "HEAD").strip()

    # Rewrite history: amend the commit so the new SHA is NOT a descendant of old_sha's
    # ancestry the way a normal fast-forward would be (it replaces old_sha entirely).
    (scratch_repo / "rewritten.txt").write_text("rewrite\n", encoding="utf-8")
    git(scratch_repo, "add", "-A")
    git(scratch_repo, "commit", "--amend", "-qm", "amended")
    new_sha = git(scratch_repo, "rev-parse", "HEAD").strip()

    stdin_text = f"refs/heads/main {new_sha} refs/heads/main {old_sha}\n"
    result = run_hook(scratch_repo, stdin_text)

    assert result.returncode == 1
    assert "non-fast-forward" in result.stderr


def test_rejects_deletion_of_main(scratch_repo: Path, scratch_remote: Path) -> None:
    git(scratch_repo, "remote", "add", "origin", str(scratch_remote))
    git(scratch_repo, "push", "-q", "origin", "main")
    old_sha = git(scratch_repo, "rev-parse", "HEAD").strip()

    stdin_text = f"refs/heads/main {ZERO} refs/heads/main {old_sha}\n"
    result = run_hook(scratch_repo, stdin_text)

    assert result.returncode == 1
    assert "refusing to delete main" in result.stderr


def test_accepts_fast_forward_to_main(scratch_repo: Path, scratch_remote: Path) -> None:
    git(scratch_repo, "remote", "add", "origin", str(scratch_remote))
    git(scratch_repo, "push", "-q", "origin", "main")
    old_sha = git(scratch_repo, "rev-parse", "HEAD").strip()

    (scratch_repo / "new.txt").write_text("new\n", encoding="utf-8")
    git(scratch_repo, "add", "-A")
    git(scratch_repo, "commit", "-qm", "genuine fast-forward")
    new_sha = git(scratch_repo, "rev-parse", "HEAD").strip()

    stdin_text = f"refs/heads/main {new_sha} refs/heads/main {old_sha}\n"
    result = run_hook(scratch_repo, stdin_text)

    assert result.returncode == 0


def test_ignores_other_branches(scratch_repo: Path, scratch_remote: Path) -> None:
    git(scratch_repo, "remote", "add", "origin", str(scratch_remote))
    git(scratch_repo, "checkout", "-q", "-b", "feature")
    git(scratch_repo, "push", "-q", "-u", "origin", "feature")
    old_sha = git(scratch_repo, "rev-parse", "HEAD").strip()

    (scratch_repo / "rewritten.txt").write_text("rewrite\n", encoding="utf-8")
    git(scratch_repo, "add", "-A")
    git(scratch_repo, "commit", "--amend", "-qm", "amended on feature")
    new_sha = git(scratch_repo, "rev-parse", "HEAD").strip()

    stdin_text = f"refs/heads/feature {new_sha} refs/heads/feature {old_sha}\n"
    result = run_hook(scratch_repo, stdin_text)

    assert result.returncode == 0
