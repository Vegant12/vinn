"""STATE-05: a one-field change must be a one-line git diff, in both positions/ and watchlist/.

This suite FAILS if someone swaps the ruamel handler back to PyYAML, raises yaml.width back
to the 80 default, or drops the trailing-newline fix. See engine/journal/frontmatter_io.py.
"""
from __future__ import annotations

from pathlib import Path
from typing import cast

import frontmatter

from engine.journal.frontmatter_io import read_thesis_file, write_thesis_file
from engine.tests.conftest import git

POSITION_FIXTURE = Path(__file__).parent / "fixtures" / "position_valid.md"
WATCHLIST_FIXTURE = Path(__file__).parent / "fixtures" / "watchlist_valid.md"


def _numstat(repo: Path) -> tuple[int, int]:
    out = git(repo, "diff", "--numstat").strip()
    if not out:
        return (0, 0)
    added, removed, _path = out.split("\t")
    return (int(added), int(removed))


def _commit_fixture(scratch_repo: Path, fixture: Path, relpath: str) -> Path:
    dest = scratch_repo / relpath
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(fixture.read_bytes())
    git(scratch_repo, "add", "-A")
    git(scratch_repo, "commit", "-qm", "fixture")
    return dest


def test_noop_roundtrip_is_byte_identical(scratch_repo: Path) -> None:
    f = _commit_fixture(scratch_repo, POSITION_FIXTURE, "positions/BBCA.md")
    before = f.read_bytes()
    write_thesis_file(read_thesis_file(f), f)
    assert f.read_bytes() == before, "read+write must not change a single byte"
    assert _numstat(scratch_repo) == (0, 0)


def test_single_field_change_is_a_one_line_diff(scratch_repo: Path) -> None:
    f = _commit_fixture(scratch_repo, POSITION_FIXTURE, "positions/BBCA.md")
    post = read_thesis_file(f)
    assert post["conviction"] == 3
    post["conviction"] = 4
    write_thesis_file(post, f)
    assert _numstat(scratch_repo) == (1, 1), (
        "STATE-05 violated. Check: (a) RuamelYAMLHandler is wired in, "
        "(b) yaml.width is 4096 not 80, (c) the trailing newline is restored.\n"
        + git(scratch_repo, "diff")
    )


def test_long_invalidator_does_not_reflow(scratch_repo: Path) -> None:
    """Regression guard for yaml.width. The fixture MUST contain a >80-char invalidator."""
    f = _commit_fixture(scratch_repo, POSITION_FIXTURE, "positions/BBCA.md")
    invalidators = cast("list[str]", read_thesis_file(f)["invalidators"])
    longest = max(len(s) for s in invalidators)
    assert longest > 80, "fixture no longer exercises the width bug; lengthen an invalidator"
    post = read_thesis_file(f)
    post["conviction"] = 4
    write_thesis_file(post, f)
    assert _numstat(scratch_repo) == (1, 1)


def test_watchlist_single_field_change(scratch_repo: Path) -> None:
    f = _commit_fixture(scratch_repo, WATCHLIST_FIXTURE, "watchlist/ASII.md")
    longest_line = max(len(line) for line in f.read_text().splitlines())
    assert longest_line > 80, (
        "watchlist fixture no longer exercises the width guard; lengthen an invalidator"
    )
    post = read_thesis_file(f)
    assert post["conviction"] == 3
    post["conviction"] = 4
    write_thesis_file(post, f)
    assert _numstat(scratch_repo) == (1, 1)


def test_watchlist_null_field_becomes_a_value_in_one_line(scratch_repo: Path) -> None:
    f = _commit_fixture(scratch_repo, WATCHLIST_FIXTURE, "watchlist/ASII.md")
    post = read_thesis_file(f)
    assert post["fair_value"] is None
    post["fair_value"] = 7200
    write_thesis_file(post, f)
    assert _numstat(scratch_repo) == (1, 1)


def test_pyyaml_handler_would_fail(scratch_repo: Path) -> None:
    """Meta-test: proves the suite would catch a regression to PyYAML.

    Loads and dumps with no ``handler=`` at all -- python-frontmatter's default YAMLHandler
    (PyYAML) both ways, exactly the regression that would occur if frontmatter_io.py stopped
    passing ``handler=HANDLER``. post.handler sticks after load(), so the handler must be
    unset on *load*, not just on dump, or this test silently exercises ruamel again.
    If this test ever passes trivially (added <= 1), the whole STATE-05 suite is worthless.
    """
    f = _commit_fixture(scratch_repo, POSITION_FIXTURE, "positions/BBCA.md")
    post = frontmatter.load(f)  # no handler= -> default PyYAML handler, both load and dump
    post["conviction"] = 4
    text = frontmatter.dumps(post)  # default PyYAML handler, no handler= passed
    if not text.endswith("\n"):
        text += "\n"
    f.write_text(text, encoding="utf-8", newline="\n")
    added, _removed = _numstat(scratch_repo)
    assert added > 1, (
        "PyYAML handler unexpectedly produced a one-line diff -- STATE-05 suite broken"
    )
