"""The single choke point for reading and writing thesis-file frontmatter.

Serves BOTH positions/*.md and watchlist/*.md. Verified unchanged on a 19-key watchlist
fixture (RESEARCH L.3): (0,0) on a no-op round trip, (1,1) on a one-field change.
There must never be a second frontmatter writer in this codebase -- a clone is how the
one-line-diff property gets lost.

STATE-05: a one-field change must produce a one-line git diff.
Every writer in every later phase MUST go through read_thesis_file/write_thesis_file.
Verified against python-frontmatter 1.3.0 / ruamel.yaml 0.19.1 / CPython 3.13.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import frontmatter
from frontmatter.default_handlers import YAMLHandler
from ruamel.yaml import YAML


class RuamelYAMLHandler(YAMLHandler):
    """python-frontmatter handler backed by ruamel round-trip mode.

    PyYAML (the library default) alphabetises keys, expands flow sequences,
    strips quotes and reflows long scalars -- measured at 49 changed lines for a
    single-field edit. This handler measures at 1.
    """

    def __init__(self) -> None:
        super().__init__()
        y = YAML(typ="rt")
        y.preserve_quotes = True                       # keep "..." around invalidators
        y.indent(mapping=2, sequence=4, offset=2)      # match the authored style
        y.width = 4096                                 # CRITICAL: default 80 reflows long
        self.yaml = y                                  #   invalidator strings -> 5-line diff

    def load(self, fm: str, **kwargs: object) -> Any:
        return self.yaml.load(fm)

    def export(self, metadata: dict[str, object], **kwargs: object) -> str:
        buf = io.StringIO()
        self.yaml.dump(metadata, buf)
        return buf.getvalue().rstrip("\n")


HANDLER = RuamelYAMLHandler()


def parse_thesis_bytes(data: bytes) -> frontmatter.Post:
    """In-memory twin of read_thesis_file (e.g. for a git blob). Same handler."""
    return frontmatter.loads(data.decode("utf-8"), handler=HANDLER)


def render_thesis_bytes(post: frontmatter.Post) -> bytes:
    """The ONE serializer for thesis files; write_thesis_file and both journal backends use it."""
    text = frontmatter.dumps(post, handler=HANDLER)
    if not text.endswith("\n"):
        text += "\n"                                   # CRITICAL: dumps() strips the final
    return text.encode("utf-8")                        #   newline -> "\ No newline at end
                                                       #   of file" + a spurious diff line


def read_thesis_file(path: str | Path) -> frontmatter.Post:
    """Read positions/<T>.md or watchlist/<T>.md. Same handler, same guarantees."""
    return frontmatter.load(Path(path), handler=HANDLER)


def write_thesis_file(post: frontmatter.Post, path: str | Path) -> None:
    Path(path).write_bytes(render_thesis_bytes(post))


# Back-compat aliases. RESEARCH E.2 named these read_position/write_position before the
# watchlist/ directory existed; the names are misleading now but are kept so no caller
# breaks. Prefer the *_thesis_file names in new code.
read_position = read_thesis_file
write_position = write_thesis_file
