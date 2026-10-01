"""Bytes-level thesis parse/render parity with the file-based reader/writer (STATE-05)."""
from __future__ import annotations

import difflib
from pathlib import Path

from engine.journal.frontmatter_io import (
    parse_thesis_bytes,
    read_thesis_file,
    render_thesis_bytes,
    write_thesis_file,
)

FIXTURE = Path("engine/tests/fixtures/position_valid.md")


def test_parse_bytes_matches_read_file() -> None:
    a = parse_thesis_bytes(FIXTURE.read_bytes())
    b = read_thesis_file(FIXTURE)
    assert dict(a.metadata) == dict(b.metadata)
    assert a.content == b.content


def test_noop_roundtrip_is_byte_identical() -> None:
    data = FIXTURE.read_bytes()
    assert render_thesis_bytes(parse_thesis_bytes(data)) == data


def test_render_ends_with_single_newline_and_one_line_diff() -> None:
    data = FIXTURE.read_bytes()
    post = parse_thesis_bytes(data)
    key = next(
        k for k, v in post.metadata.items() if isinstance(v, int) and not isinstance(v, bool)
    )
    post.metadata[key] = post.metadata[key] + 1
    out = render_thesis_bytes(post)
    assert out.endswith(b"\n") and not out.endswith(b"\n\n")
    diff = list(
        difflib.unified_diff(
            data.decode().splitlines(), out.decode().splitlines(), lineterm="", n=0
        )
    )
    minus = [x for x in diff if x.startswith("-") and not x.startswith("---")]
    plus = [x for x in diff if x.startswith("+") and not x.startswith("+++")]
    assert len(minus) == 1 and len(plus) == 1


def test_write_thesis_file_writes_render_bytes(tmp_path: Path) -> None:
    post = parse_thesis_bytes(FIXTURE.read_bytes())
    dest = tmp_path / "t.md"
    write_thesis_file(post, dest)
    assert dest.read_bytes() == render_thesis_bytes(post)
