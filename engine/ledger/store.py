"""engine/ledger/store.py -- the single read/write path for ledger/predictions.jsonl and the
single reader of policy/conviction-scale.yml's calibration constants.

`ledger/README.md`'s immutability rule is enforced here in code, not by convention: only the six
graded fields may ever change on an existing row, and only once. Every other field is copied
through unchanged, in the original line order, with the original key order -- so a grading run
produces one added value per line and nothing else in the git diff.

`parse_predictions` / `render_graded_fields` are the pure text-in/text-out cores behind
`read_predictions` / `write_graded_fields`; scripts/daily_engine.py's `_write_graded` uses them via
JournalBackend to render from the content at HEAD (Phase 15 / JRNL-09).

D-13 (revised 2026-08-22): policy/conviction-scale.yml is the SINGLE canonical source of the
UNCALIBRATED threshold and the conviction->probability mapping. Nothing in this codebase may
hardcode either number or declare a second copy in policy/IPS.md -- that is exactly the drift
engine/tests/test_policy_docs.py::test_conviction_prose_matches_yaml already guards against for
the probability mapping.
"""
from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from ruamel.yaml import YAML

from engine.schema.prediction import PredictionRow

LEDGER_PATH = Path("ledger/predictions.jsonl")
CONVICTION_SCALE_PATH = Path("policy/conviction-scale.yml")

GRADED_FIELDS: tuple[str, ...] = (
    "graded_at", "outcome_px", "raw_return", "bench_return", "alpha", "hit",
)
PREDICTION_COLUMNS: tuple[str, ...] = tuple(PredictionRow.model_fields)


class LedgerFormatError(ValueError):
    """The ledger file violates ledger/README.md's JSONL format contract."""


def parse_predictions(text: str, *, source: str) -> tuple[PredictionRow, ...]:
    """Pure core of read_predictions: parse and validate ledger `text` (e.g. a git blob at HEAD).
    `source` names the origin in every LedgerFormatError message. Empty text is an empty ledger,
    mirroring a not-yet-created file."""
    raw = text
    lines = raw.split("\n")
    # A well-formed file ends with exactly one trailing newline: split("\n") on "a\nb\n" yields
    # ["a", "b", ""] -- the trailing empty string is expected and stripped here.
    if lines and lines[-1] == "":
        content_lines = lines[:-1]
    else:
        raise LedgerFormatError(f"{source}: file must end with exactly one trailing newline")

    if raw.endswith("\n\n"):
        raise LedgerFormatError(f"{source}: file must end with exactly one trailing newline")

    rows: list[PredictionRow] = []
    for lineno, line in enumerate(content_lines, start=1):
        if line.strip() == "":
            raise LedgerFormatError(f"{source}: line {lineno}: blank line not allowed")
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise LedgerFormatError(f"{source}: line {lineno}: invalid JSON: {exc}") from exc
        try:
            row = PredictionRow.model_validate(obj)
        except ValidationError as exc:
            raise LedgerFormatError(
                f"{source}: line {lineno}: schema validation failed: {exc}"
            ) from exc
        rows.append(row)

    return tuple(rows)


def read_predictions(path: Path = LEDGER_PATH) -> tuple[PredictionRow, ...]:
    """Read and validate every row of `path`. A not-yet-created ledger is not an error -- it
    returns an empty tuple, mirroring engine/checks/validate_ledger.py's "no ledger file yet"
    branch. Format violations (missing/duplicate trailing newline, blank interior line, invalid
    JSON, schema failure) raise LedgerFormatError naming the file and, where applicable, the
    line number."""
    if not path.exists():
        return ()
    return parse_predictions(path.read_text(encoding="utf-8"), source=str(path))


def render_graded_fields(
    text: str, updates: Mapping[UUID, Mapping[str, object]], *, source: str
) -> tuple[str, int]:
    """Pure core of write_graded_fields: apply `updates` (prediction id -> patch of graded
    fields only) to ledger `text` and return `(new_text, rows_changed)`. Validates every update
    FIRST and touches no file. Used by scripts/daily_engine.py's `_write_graded` via
    JournalBackend to render from the content at HEAD (Phase 15 / JRNL-09)."""
    rows = parse_predictions(text, source=source)
    by_id: dict[UUID, PredictionRow] = {row.id: row for row in rows}

    for row_id, patch in updates.items():
        unknown = set(patch) - set(GRADED_FIELDS)
        if unknown:
            raise ValueError(
                f"only the graded fields {GRADED_FIELDS} may be mutated; refused "
                f"{sorted(unknown)} (ledger/README.md immutability rule)"
            )
        row = by_id.get(row_id)
        if row is None:
            raise KeyError(f"no prediction with id {row_id} in {source}")
        if row.graded_at is not None:
            raise ValueError(
                f"prediction {row_id} is already graded ({row.graded_at}); regrading would "
                "rewrite an immutable row"
            )

    new_rows: list[PredictionRow] = []
    changed = 0
    for row in rows:
        row_patch: Mapping[str, object] | None = updates.get(row.id)
        if row_patch is not None:
            new_rows.append(row.model_copy(update=dict(row_patch)))
            changed += 1
        else:
            new_rows.append(row)

    lines = [row.model_dump_json() for row in new_rows]
    content = "\n".join(lines) + "\n" if lines else ""

    assert len(new_rows) == len(rows), "render_graded_fields must not change the row count"

    return content, changed


def write_graded_fields(path: Path, updates: Mapping[UUID, Mapping[str, object]]) -> int:
    """Rewrite `path` applying `updates`, a mapping of prediction id -> a patch of graded
    fields only. Validates every update FIRST, writes SECOND -- the whole new file content is
    built in memory (render_graded_fields) and only written if every update is valid, so a
    rejected update leaves the file byte-identical. Returns the number of rows changed."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    content, changed = render_graded_fields(text, updates, source=str(path))

    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)

    return changed


def render_appended_prediction(text: str, row: PredictionRow, *, source: str) -> str:
    """Pure core of append_prediction: validate ledger `text` and `row`, and return `text` with
    one new line appended. The prefix is returned byte-identical. Touches no file; the path
    wrapper reads and writes. `source` names the origin in error messages."""
    existing = parse_predictions(text, source=source)  # raises LedgerFormatError if malformed

    if any(r.id == row.id for r in existing):
        raise ValueError(f"prediction id {row.id} already exists in {source}")

    # Re-validate through the full schema: `row` is typed as PredictionRow, but nothing stops a
    # caller from building one via `model_construct` (bypassing __init__ validation). An invalid
    # row must never reach the ledger.
    validated = PredictionRow.model_validate(row.model_dump(mode="json"))
    return text + validated.model_dump_json() + "\n"


def append_prediction(path: Path, row: PredictionRow) -> None:
    """Append one new prediction row. LEDGER-02 / JRNL-04 / INT-02.

    Follows write_graded_fields' discipline: validate everything FIRST, write SECOND. The whole
    new content is rendered in memory (render_appended_prediction), so a malformed ledger or an
    invalid row is refused before a byte is written. Every existing line is left byte-identical
    because the rendered text is the old text plus one line.

    Raises ValueError if `row.id` already exists: a duplicate id would make
    write_graded_fields' `by_id` lookup ambiguous and silently grade the wrong row.
    """
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    new = render_appended_prediction(text, row, source=str(path))

    path.parent.mkdir(parents=True, exist_ok=True)
    # Exactly one trailing "\n" per line preserves parse_predictions' "file must end with exactly
    # one trailing newline" invariant -- getting this wrong breaks the very next read.
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new)


def open_predictions(
    rows: Sequence[PredictionRow], *, ticker: str | None = None
) -> tuple[PredictionRow, ...]:
    """Ungraded rows (graded_at is None), newest made_at first, optionally one ticker."""
    filtered = [r for r in rows if r.graded_at is None]
    if ticker is not None:
        filtered = [r for r in filtered if r.ticker == ticker]
    return tuple(sorted(filtered, key=lambda r: r.made_at, reverse=True))


@dataclass(frozen=True)
class ConvictionScale:
    schema_version: int
    conviction_probability: Mapping[int, float]
    uncalibrated_until_graded: int
    first_calibration_review_at: int


def load_conviction_scale(path: Path = CONVICTION_SCALE_PATH) -> ConvictionScale:
    """Load policy/conviction-scale.yml, the single canonical source of the UNCALIBRATED
    threshold and the conviction->probability mapping. A missing file raises FileNotFoundError
    -- this fails closed rather than substituting a default (D-13)."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    return parse_conviction_scale(text, source=str(path))


def parse_conviction_scale(text: str, *, source: str) -> ConvictionScale:
    """Pure core of load_conviction_scale: parse conviction-scale YAML `text`. `source` names the
    origin in every error message."""
    yaml = YAML(typ="safe")
    raw: Any = yaml.load(text)

    if raw is None:
        raise ValueError(f"{source}: empty or unparseable YAML")

    uncalibrated_until_graded = raw.get("uncalibrated_until_graded")
    if uncalibrated_until_graded is None:
        raise ValueError(f"{source}: missing required key 'uncalibrated_until_graded'")

    first_calibration_review_at = raw.get("first_calibration_review_at")
    if first_calibration_review_at is None:
        raise ValueError(f"{source}: missing required key 'first_calibration_review_at'")

    conviction_probability_raw = raw.get("conviction_probability")
    if conviction_probability_raw is None:
        raise ValueError(f"{source}: missing required key 'conviction_probability'")
    conviction_probability = {
        int(key): float(value) for key, value in conviction_probability_raw.items()
    }

    schema_version = raw.get("schema_version")
    if schema_version is None:
        raise ValueError(f"{source}: missing required key 'schema_version'")

    return ConvictionScale(
        schema_version=int(schema_version),
        conviction_probability=conviction_probability,
        uncalibrated_until_graded=int(uncalibrated_until_graded),
        first_calibration_review_at=int(first_calibration_review_at),
    )


def graded_count(rows: Sequence[PredictionRow]) -> int:
    return sum(1 for r in rows if r.graded_at is not None)
