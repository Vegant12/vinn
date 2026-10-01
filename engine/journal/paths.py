"""The single repo-path guard and git blob hash shared by both journal backends.

T-08-02 / T-16-06: every journal read and write passes through `validate_repo_path`. It replaces
the two REPO_ROOT-relative `_safe_path` helpers, which cannot work without a local clone (D-01).
Pure functions only; no filesystem access.
"""
from __future__ import annotations

import hashlib
from pathlib import PurePosixPath


def validate_repo_path(path: str) -> str:
    """Return `path` unchanged if it is a safe repo-relative POSIX path, else raise ValueError.

    Rejects: empty, absolute, any ".." component, a leading ".git" component, backslash, NUL,
    and a trailing slash (a directory, not a file).
    """
    bad = (
        path == ""
        or "\\" in path
        or "\x00" in path
        or path.endswith("/")
    )
    if not bad:
        p = PurePosixPath(path)
        bad = p.is_absolute() or ".." in p.parts or (bool(p.parts) and p.parts[0] == ".git")
    if bad:
        raise ValueError(f"illegal journal path: {path!r}")
    return path


def git_blob_sha(data: bytes) -> str:
    """The git blob object id for `data` (equals `git hash-object --stdin`)."""
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()  # noqa: S324 - git object id, not security
