"""Spawn-safe worker functions for engine/tests/test_split_brain.py.

Leading underscore: not collected by pytest. Real git, real fcntl flock, no mocks. The body of
`grade_one_row` is the exact production call shape of scripts/daily_engine.py::_write_graded
(read_head -> read_file -> render_graded_fields -> commit), run in its own OS process so the
journal lock and git's ref locks are genuinely contended.
"""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any
from uuid import UUID

from engine.journal.backend import FileChange, LocalCloneBackend
from engine.ledger.store import LEDGER_PATH, render_graded_fields

_RETRYABLE = ("CASConflict", "PushRolledBack")


def _attempt(
    b: LocalCloneBackend, row_id: str, patch: dict[str, object], barrier: Any | None
) -> None:
    rel = LEDGER_PATH.as_posix()
    graded = dict(patch)
    if isinstance(graded.get("graded_at"), str):
        graded["graded_at"] = dt.date.fromisoformat(str(graded["graded_at"]))
    head, _ = b.read_head(rel)
    base = b.read_file(rel, at=head)
    assert base is not None
    text, _ = render_graded_fields(
        base.decode("utf-8"), {UUID(row_id): graded}, source=f"{head[:7]}:{rel}"
    )
    if barrier is not None:
        barrier.wait(timeout=30)
    b.commit(
        [FileChange(rel, text.encode("utf-8"))],
        expected_head=head,
        message=f"ledger(test): grade {row_id[:8]}",
        restore_on_rollback=True,
    )


def grade_one_row(
    repo: str,
    row_id: str,
    patch: dict[str, object],
    barrier: Any,
    out: Any,
    *,
    retry: bool,
) -> None:
    os.environ.setdefault("IDX_EGRESS_LABEL", "test")
    b = LocalCloneBackend(Path(repo))
    first: str = "ok"
    final: str | None = "ok"
    try:
        _attempt(b, row_id, patch, barrier)
    except Exception as exc:  # noqa: BLE001 - recorded, asserted on by the parent
        name = type(exc).__name__
        first = name if name in _RETRYABLE else f"{name}: {exc}"
        final = None
        if retry and name in _RETRYABLE:
            try:
                _attempt(b, row_id, patch, None)
                final = "ok"
            except Exception as exc2:  # noqa: BLE001
                final = f"{type(exc2).__name__}: {exc2}"
    out.put({"row": row_id, "first": first, "final": final})
