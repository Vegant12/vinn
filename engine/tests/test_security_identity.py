"""engine/tests/test_security_identity.py -- STATE-08 immutability + STATE-10 promotion continuity.

Uses real git in tmp_path, never a mock: the entire RESEARCH §L.2.1 finding is about what git does
and does not record in its object store, so a mocked subprocess would only validate the mock.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest

from engine.checks.security_identity import check_first_appearance, check_tree, main
from engine.tests.conftest import git as _git

WL = (Path(__file__).parent / "fixtures" / "watchlist_valid.md").read_text()
_m = re.search(r"^security_id:\s*(\S+)\s*$", WL, re.MULTILINE)
assert _m is not None
ORIGINAL_ID = _m.group(1)

FRESH_ID = "99999999-0000-4000-8000-000000000000"
FRESH_ID_2 = "88888888-0000-4000-8000-000000000000"

# [VERIFIED: RESEARCH §L.2.1, executed 2026-08-07, git 2.39.5] -- `git mv` and `cp` + `git rm`
# in a single commit produce a byte-identical tree SHA: 394760700ff94a9ebd7ff09bc99b3ff3ec2e20c8
# for both. That finding is why this module is content-based, not rename-based, and is recorded
# here so it is not re-litigated by a future change to this test file.
MEASURED_IDENTICAL_TREE_SHA = "394760700ff94a9ebd7ff09bc99b3ff3ec2e20c8"


def _promoted_text(*, new_security_id: str | None = None) -> str:
    text = WL.replace("status: WATCHLIST", "status: HOLDING").replace(
        "date_added:", "first_covered:"
    )
    if new_security_id:
        text = re.sub(r"^security_id: .*$", f"security_id: {new_security_id}", text, flags=re.M)
    return text


@pytest.fixture
def wl_repo(tmp_path: Path) -> Path:
    """A scratch repo with watchlist/ASII.md committed and an empty positions/ dir."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.invalid")
    _git(tmp_path, "config", "user.name", "test")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / ".gitattributes").write_text(
        "* text=auto eol=lf\n*.md text eol=lf\n", newline="\n"
    )
    (tmp_path / "watchlist").mkdir()
    (tmp_path / "positions").mkdir()
    (tmp_path / "positions" / ".gitkeep").touch()
    (tmp_path / "watchlist" / "ASII.md").write_text(WL, newline="\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "watchlist entry")
    return tmp_path


def _promote(repo: Path, *, new_security_id: str | None = None) -> None:
    _git(repo, "mv", "watchlist/ASII.md", "positions/ASII.md")
    p = repo / "positions" / "ASII.md"
    text = p.read_text().replace("status: WATCHLIST", "status: HOLDING").replace(
        "date_added:", "first_covered:"
    )
    if new_security_id:
        text = re.sub(r"^security_id: .*$", f"security_id: {new_security_id}", text, flags=re.M)
    p.write_text(text, newline="\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "[promote] ASII watchlist -> holding")


def test_promotion_preserving_security_id_passes(
    wl_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(wl_repo)
    _promote(wl_repo)
    assert check_tree() == []
    assert check_first_appearance() == []


def test_promotion_regenerating_security_id_fails(
    wl_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(wl_repo)
    _promote(wl_repo, new_security_id=FRESH_ID)
    fails = check_first_appearance()
    assert len(fails) == 1
    assert "security_id changed" in fails[0]
    assert ORIGINAL_ID.lower() in fails[0].lower()
    assert FRESH_ID.lower() in fails[0].lower()


def test_copy_without_delete_fails(wl_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The real 'copy' failure mode -- and the only one git can see."""
    monkeypatch.chdir(wl_repo)
    shutil.copy(wl_repo / "watchlist" / "ASII.md", wl_repo / "positions" / "ASII.md")
    _git(wl_repo, "add", "-A")
    _git(wl_repo, "commit", "-qm", "copy")
    fails = check_tree()
    assert any("appears in 2 files" in f for f in fails)
    assert any("exists in both directories" in f for f in fails)


def test_promotion_split_across_two_commits_with_fresh_id_fails(
    wl_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A diff-range check keyed on github.event.before would miss this across two pushes."""
    monkeypatch.chdir(wl_repo)
    _git(wl_repo, "rm", "-q", "watchlist/ASII.md")
    _git(wl_repo, "commit", "-qm", "drop from watchlist")
    (wl_repo / "positions" / "ASII.md").write_text(
        _promoted_text(new_security_id=FRESH_ID), newline="\n"
    )
    _git(wl_repo, "add", "-A")
    _git(wl_repo, "commit", "-qm", "re-add with a fresh id")
    assert check_first_appearance() != []


def test_duplicate_security_id_across_tickers_fails(
    wl_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(wl_repo)
    other = WL.replace("ticker: ASII", "ticker: BBRI")   # same security_id, different ticker
    (wl_repo / "watchlist" / "BBRI.md").write_text(other, newline="\n")
    _git(wl_repo, "add", "-A")
    _git(wl_repo, "commit", "-qm", "add BBRI sharing ASII's security_id")
    fails = check_tree()
    assert any("appears in 2 files" in f for f in fails)


def test_heavy_rewrite_still_checked(wl_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression guard for RESEARCH L.2.1: rename detection dies here (R018).

    The check must not.
    """
    monkeypatch.chdir(wl_repo)
    _promote(wl_repo)
    p = wl_repo / "positions" / "ASII.md"
    p.write_text(p.read_text() + "\n".join(f"- research line {i}" for i in range(60)) + "\n")
    _git(wl_repo, "add", "-A")
    _git(wl_repo, "commit", "-qm", "expand body")
    raw = _git(wl_repo, "diff", "--raw", "-M", "HEAD~2", "HEAD")
    assert "R0" not in raw or "R018" in raw, "fixture no longer exercises the detection failure"
    assert check_first_appearance() == []


def test_copy_then_delete_is_indistinguishable_from_git_mv(
    wl_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The honest-limits test: STATE-10's literal 'never a copy' wording is not enforceable.

    RESEARCH §L.2.1: `git mv` and `cp` + `git rm` in a single commit produce a byte-identical
    tree SHA, measured as MEASURED_IDENTICAL_TREE_SHA (see module constant above), and this
    check deliberately does not claim to distinguish them.
    """
    monkeypatch.chdir(wl_repo)
    shutil.copy(wl_repo / "watchlist" / "ASII.md", wl_repo / "positions" / "ASII.md")
    (wl_repo / "positions" / "ASII.md").write_text(_promoted_text(), newline="\n")
    _git(wl_repo, "rm", "-q", "watchlist/ASII.md")
    _git(wl_repo, "add", "-A")
    _git(wl_repo, "commit", "-qm", "[promote] ASII watchlist -> holding (copy + rm)")
    assert check_tree() == []
    assert check_first_appearance() == []


def test_rejects_regenerated_id_within_positions(
    scratch_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """STATE-08, no promotion involved -- covers what the superseded security_id_stable.py did."""
    monkeypatch.chdir(scratch_repo)
    (scratch_repo / "positions").mkdir(exist_ok=True)
    holding = WL.replace("status: WATCHLIST", "status: HOLDING").replace(
        "date_added:", "first_covered:"
    )
    (scratch_repo / "positions" / "ASII.md").write_text(holding, newline="\n")
    _git(scratch_repo, "add", "-A")
    _git(scratch_repo, "commit", "-qm", "add BBCA-style holding")
    regenerated = re.sub(r"^security_id: .*$", f"security_id: {FRESH_ID_2}", holding, flags=re.M)
    (scratch_repo / "positions" / "ASII.md").write_text(regenerated, newline="\n")
    _git(scratch_repo, "add", "-A")
    _git(scratch_repo, "commit", "-qm", "regenerate security_id (bug)")
    assert check_first_appearance() != []


def test_accepts_unchanged_id(wl_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(wl_repo)
    changed = WL.replace("conviction: 3", "conviction: 4")
    (wl_repo / "watchlist" / "ASII.md").write_text(changed, newline="\n")
    _git(wl_repo, "add", "-A")
    _git(wl_repo, "commit", "-qm", "bump conviction")
    assert check_tree() == []
    assert check_first_appearance() == []


def test_real_repo_is_clean() -> None:
    """In wave 3 the tree has zero thesis files, exercising the empty-tree path; from plan
    01-10 onward this becomes the standing guard on the real position files."""
    assert main() == 0
