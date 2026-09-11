"""engine/ledger/run_log_store.py -- the single read/write/patch path for
`ledger/run_log.jsonl` (OPS-02/OPS-03/DELIV-04).

Mirrors `engine/ledger/store.py`'s reader discipline (trailing-newline / blank-line /
bad-JSON-or-schema checks, each raising with the offending line number) and its
validate-first-write-second mutation guard (`write_graded_fields`). `upsert_run_row` is this
file's OPS-03 idempotency guarantee: a rerun for an already-logged date REPLACES that date's row
rather than appending a second one, so the row count per date is always exactly one.
"""
from __future__ import annotations

import datetime as dt
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from engine.schema.run_log import RunLogRow

RUN_LOG_PATH = Path("ledger/run_log.jsonl")
ACK_FIELDS: tuple[str, ...] = ("ack_at",)


class RunLogFormatError(ValueError):
    """The run log violates ledger/README.md's JSONL format contract."""


def read_run_log(path: Path = RUN_LOG_PATH) -> tuple[RunLogRow, ...]:
    """Read and validate every row of `path`. A not-yet-created run log is not an error -- it
    returns an empty tuple. Format violations (missing/duplicate trailing newline, blank interior
    line, invalid JSON, schema failure) raise RunLogFormatError naming the file and, where
    applicable, the line number."""
    if not path.exists():
        return ()

    raw = path.read_text(encoding="utf-8")
    lines = raw.split("\n")
    if lines and lines[-1] == "":
        content_lines = lines[:-1]
    else:
        raise RunLogFormatError(f"{path}: file must end with exactly one trailing newline")

    if raw.endswith("\n\n"):
        raise RunLogFormatError(f"{path}: file must end with exactly one trailing newline")

    rows: list[RunLogRow] = []
    for lineno, line in enumerate(content_lines, start=1):
        if line.strip() == "":
            raise RunLogFormatError(f"{path}: line {lineno}: blank line not allowed")
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RunLogFormatError(f"{path}: line {lineno}: invalid JSON: {exc}") from exc
        try:
            row = RunLogRow.model_validate(obj)
        except ValidationError as exc:
            raise RunLogFormatError(
                f"{path}: line {lineno}: schema validation failed: {exc}"
            ) from exc
        rows.append(row)

    return tuple(rows)


def upsert_run_row(path: Path, row: RunLogRow) -> Literal["appended", "replaced"]:
    """OPS-03's idempotency guarantee. Replace the existing row for `row.date` if one exists
    (carrying forward its `ack_at` when the incoming row's `ack_at` is None, and carrying forward
    its `committed`/`commit_sha` when the incoming row records no commit of its own AND is not
    itself FAILED -- plan 12-03 D-01, narrowed by plan 12-04 D-02), otherwise insert and re-sort
    ascending by `date`. Returns whether the row was appended or replaced."""
    rows = read_run_log(path)

    existing_index: int | None = None
    for i, existing in enumerate(rows):
        if existing.date == row.date:
            existing_index = i
            break

    if existing_index is not None:
        existing = rows[existing_index]
        if row.ack_at is None and existing.ack_at is not None:
            row = row.model_copy(update={"ack_at": existing.ack_at})
        # OPS-03 (Phase 12, plan 12-03 D-01): `committed`/`commit_sha` record THE DAY's brief
        # commit, not "did this particular invocation commit". A rerun whose brief was
        # byte-identical makes no new commit and arrives with committed=False/commit_sha=None;
        # letting that overwrite the day's row would null out the sha of a commit that
        # demonstrably exists -- a fact engine/ops/heartbeat.py renders into reports/status.md and
        # OPS-04's watchdog reads off the remote. Carry the existing pair forward, exactly as
        # ack_at is carried forward above. A rerun that DOES make a new commit arrives with
        # commit_sha set and overwrites normally. The invocation-level fact is not lost: it stays
        # on DailyRunOutcome.committed, which is what the caller and its tests assert.
        # OPS-03 gap-closure (Phase 12, plan 12-04 D-02; 12-VERIFICATION.md truth #8): the rule
        # above is a NO-OP-RERUN rule, not an unconditional one. `row.status == "FAILED"` means
        # THIS invocation made no commit because it FAILED -- e.g. a journal-lock refusal inside
        # _commit_brief on the 22:00 WIB fallback fire, which by design re-runs exactly the
        # SKIPPED/PARTIAL/FAILED days most likely to already carry a real commit_sha. Inheriting
        # the earlier invocation's committed=True/commit_sha there would persist a combination
        # run_status() can never produce ("errors and not committed -> FAILED"; committed with
        # errors is PARTIAL), and because `status` differs from HEAD's row,
        # _persist_run_log's no-op check lets it through and COMMITS the lie to git history --
        # after which reports/status.md and OPS-04's watchdog read a valid committed brief off a
        # day whose own status says FAILED. The day's earlier brief commit is not lost (it is in
        # git log, and alert_gate.py alerts on FAILED regardless); the row just stops claiming it.
        if (
            row.status != "FAILED"
            and not row.committed
            and row.commit_sha is None
            and existing.commit_sha is not None
        ):
            row = row.model_copy(
                update={"committed": existing.committed, "commit_sha": existing.commit_sha}
            )
        new_rows = list(rows)
        new_rows[existing_index] = row
        outcome: Literal["appended", "replaced"] = "replaced"
    else:
        new_rows = [*rows, row]
        outcome = "appended"

    new_rows.sort(key=lambda r: r.date)

    path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(r.model_dump_json() for r in new_rows) + "\n" if new_rows else ""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)

    expected_count = len(rows) if outcome == "replaced" else len(rows) + 1
    assert len(new_rows) == expected_count, (
        "upsert_run_row must leave exactly one row per date"
    )

    return outcome


def write_ack(path: Path, updates: Mapping[dt.date, Mapping[str, object]]) -> int:
    """Rewrite `path` applying `updates`, a mapping of run-log date -> a patch of ack fields
    only. Validates every update FIRST, writes SECOND -- the whole new file content is built in
    memory and only written if every update is valid, so a rejected update leaves the file
    byte-identical. Returns the number of rows changed."""
    rows = read_run_log(path)
    by_date: dict[dt.date, RunLogRow] = {row.date: row for row in rows}

    for day, patch in updates.items():
        unknown = set(patch) - set(ACK_FIELDS)
        if unknown:
            raise ValueError(
                f"only {ACK_FIELDS} may be mutated; refused {sorted(unknown)} "
                "(ledger/README.md immutability rule)"
            )
        row = by_date.get(day)
        if row is None:
            raise KeyError(f"no run_log row for {day} in {path}")
        if row.ack_at is not None:
            raise ValueError(
                f"run {day} is already acknowledged ({row.ack_at}); re-acknowledging would "
                "rewrite an immutable field"
            )

    new_rows: list[RunLogRow] = []
    changed = 0
    for row in rows:
        row_patch: Mapping[str, object] | None = updates.get(row.date)
        if row_patch is not None:
            new_rows.append(row.model_copy(update=dict(row_patch)))
            changed += 1
        else:
            new_rows.append(row)

    lines = [row.model_dump_json() for row in new_rows]
    content = "\n".join(lines) + "\n" if lines else ""

    assert len(new_rows) == len(rows), "write_ack must not change the row count"

    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)

    return changed
