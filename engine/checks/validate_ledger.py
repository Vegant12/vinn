"""engine/checks/validate_ledger.py -- LEDGER-02 CI-callable JSONL validator.

Validates ledger/predictions.jsonl (or an override path) line by line against
PredictionRow, and checks file-level invariants: unique ids, sort order,
trailing-newline hygiene, and ticker<->security_id consistency.

Deliberately does NOT check that every ledger ticker has a corresponding
holding file elsewhere in the repo -- that cross-artifact assertion belongs
to plan 01-11's test_ledger.py::test_one_row_per_holding, which runs against
the real repository where both artifacts exist. Putting it here would make
this validator fail during waves where the ledger is deliberately empty.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic import ValidationError

from engine.schema.prediction import PredictionRow

DEFAULT_LEDGER_PATH = Path("ledger/predictions.jsonl")


def main(argv: list[str]) -> int:
    target = Path(argv[1]) if len(argv) > 1 else DEFAULT_LEDGER_PATH

    if not target.exists():
        print("LEDGER-02 OK: no ledger file yet.")
        return 0

    raw = target.read_text(encoding="utf-8")

    errors: list[str] = []

    lines = raw.split("\n")
    # A well-formed file ends with exactly one trailing newline: split("\n")
    # on "a\nb\n" yields ["a", "b", ""] -- the trailing empty string is expected.
    if lines and lines[-1] == "":
        content_lines = lines[:-1]
    else:
        content_lines = lines
        if raw and not raw.endswith("\n"):
            errors.append("file must end with exactly one trailing newline")

    if raw.endswith("\n\n"):
        errors.append("file must end with exactly one trailing newline")

    rows: list[PredictionRow] = []
    for lineno, line in enumerate(content_lines, start=1):
        if line.strip() == "":
            errors.append(f"line {lineno}: blank line not allowed")
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {lineno}: invalid JSON: {exc}")
            continue
        try:
            row = PredictionRow.model_validate(obj)
        except ValidationError as exc:
            errors.append(f"line {lineno}: schema validation failed: {exc}")
            continue
        rows.append(row)

    if errors:
        for msg in errors:
            print(f"::error title=LEDGER-02::{msg}")
        return 1

    # Unique ids.
    seen_ids: dict[str, int] = {}
    for idx, row in enumerate(rows, start=1):
        key = str(row.id)
        if key in seen_ids:
            errors.append(f"line {idx}: duplicate id {key} (first seen at line {seen_ids[key]})")
        else:
            seen_ids[key] = idx

    # Sort order: (made_at, ticker).
    sort_keys = [(row.made_at, row.ticker) for row in rows]
    if sort_keys != sorted(sort_keys):
        errors.append("file is not sorted by (made_at, ticker)")

    # ticker <-> security_id consistency: same ticker never appears with two
    # different security_id values.
    ticker_to_security: dict[str, str] = {}
    for idx, row in enumerate(rows, start=1):
        existing = ticker_to_security.get(row.ticker)
        if existing is None:
            ticker_to_security[row.ticker] = str(row.security_id)
        elif existing != str(row.security_id):
            errors.append(
                f"line {idx}: ticker {row.ticker} has security_id {row.security_id}, "
                f"but a prior row used security_id {existing}"
            )

    if errors:
        for msg in errors:
            print(f"::error title=LEDGER-02::{msg}")
        return 1

    print(f"LEDGER-02 OK: {len(rows)} prediction row(s) valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
