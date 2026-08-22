"""engine/checks/ledger_coverage.py -- LEDGER-07. Warn when a HELD position has no open prediction.

An "open" prediction is a ledger row whose `graded_at` is null: a call that has been made and has
not yet matured. A HOLDING position with none of those is capital deployed against no falsifiable,
dated, scored claim -- the exact state ledger/predictions.jsonl exists to make impossible to reach
without noticing.

WARNS, does not fail. LEDGER-07's own wording is "CI warns", and a hard failure here would block
the legitimate window between buying a name and writing its first prediction row. `--strict`
promotes the warning to an error so a later phase can turn this into a gate without rewriting it.

Matching is on `security_id`, never on the display ticker. STATE-08/STATE-10 make security_id the
stable identity across a ticker change and across a watchlist/ -> positions/ promotion; matching on
ticker would report a false gap the day a ticker is renamed.

positions/ is filtered to `status == HOLDING` (policy/report-conventions.md, Security lifecycle
rule 2). A SOLD position's prediction is graded or abandoned, and reporting it here would make the
check noisy forever.
"""
from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from engine.journal.frontmatter_io import read_thesis_file
from engine.ledger.store import LEDGER_PATH, LedgerFormatError, read_predictions
from engine.schema.position import PositionAdapter, PositionHolding
from engine.schema.prediction import PredictionRow

DEFAULT_POSITIONS_GLOB = "positions/*.md"


@dataclass(frozen=True)
class Uncovered:
    ticker: str
    security_id: UUID
    reason: str


def find_uncovered(
    *,
    holdings: Sequence[PositionHolding] = (),
    predictions: Sequence[PredictionRow] = (),
) -> tuple[Uncovered, ...]:
    """Pure. No filesystem, no database. Matches on security_id, never on ticker."""
    open_by_security = {p.security_id for p in predictions if p.graded_at is None}
    any_by_security = {p.security_id for p in predictions}
    tickers_by_security = {p.security_id: p.ticker for p in predictions}

    uncovered: list[Uncovered] = []
    for holding in sorted(holdings, key=lambda h: h.ticker):
        if holding.security_id in open_by_security:
            continue
        if holding.security_id in any_by_security:
            reason = (
                f"{holding.ticker} is HOLDING but has no open prediction -- every ledger row "
                f"for security_id {holding.security_id} is already graded"
            )
        else:
            ticker_match = any(
                p.ticker == holding.ticker and p.security_id != holding.security_id
                for p in predictions
            )
            if ticker_match:
                reason = (
                    f"{holding.ticker} is HOLDING and has no prediction row for security_id "
                    f"{holding.security_id}; a row exists for ticker {holding.ticker} under a "
                    "DIFFERENT security_id -- check STATE-08 identity continuity"
                )
            else:
                reason = (
                    f"{holding.ticker} is HOLDING and has no prediction row at all "
                    f"(security_id {holding.security_id})"
                )
        uncovered.append(
            Uncovered(ticker=holding.ticker, security_id=holding.security_id, reason=reason)
        )

    # tickers_by_security computed for readability/documentation of the matching keyspace;
    # not otherwise consumed.
    del tickers_by_security
    return tuple(uncovered)


def load_holdings_from(
    glob: str = DEFAULT_POSITIONS_GLOB,
) -> tuple[list[PositionHolding], list[str]]:
    """Every `status: HOLDING` position under `glob`, sorted by path, plus a list of per-file
    parse errors. `glob` may be relative (resolved against cwd) or absolute (a test pointing at a
    tmp_path fixture repo) -- CPython 3.13's Path.glob rejects an absolute pattern outright."""
    pattern = Path(glob)
    paths = (
        sorted(pattern.parent.glob(pattern.name))
        if pattern.is_absolute()
        else sorted(Path().glob(glob))
    )

    holdings: list[PositionHolding] = []
    errors: list[str] = []
    for path in paths:
        try:
            post = read_thesis_file(path)
            position = PositionAdapter.validate_python(dict(post.metadata))
        except Exception as exc:  # noqa: BLE001 -- deliberately broad: any parse failure is
            # reported as a CI annotation, never an unhandled traceback (T-06-20).
            errors.append(f"{path}: {exc}")
            continue
        if isinstance(position, PositionHolding):
            holdings.append(position)
    return holdings, errors


def main(argv: list[str]) -> int:
    strict = "--strict" in argv[1:]
    positional = [a for a in argv[1:] if a != "--strict"]
    positions_glob = positional[0] if len(positional) > 0 else DEFAULT_POSITIONS_GLOB
    ledger_path = Path(positional[1]) if len(positional) > 1 else LEDGER_PATH

    holdings, parse_errors = load_holdings_from(positions_glob)
    if parse_errors:
        for msg in parse_errors:
            print(f"::error title=LEDGER-07::{msg}")
        return 1

    try:
        predictions = read_predictions(ledger_path)
    except LedgerFormatError as exc:
        print(f"::error title=LEDGER-07::{exc}")
        return 1

    uncovered = find_uncovered(holdings=holdings, predictions=predictions)

    if uncovered and strict:
        for u in uncovered:
            print(f"::error title=LEDGER-07::{u.reason}")
        return 1

    if uncovered:
        for u in uncovered:
            print(f"::warning title=LEDGER-07::{u.reason}")
        print(
            f"LEDGER-07: {len(uncovered)} of {len(holdings)} HOLDING position(s) have no open "
            "prediction (warning only; pass --strict to fail)."
        )
        return 0

    print(
        f"LEDGER-07 OK: {len(holdings)} HOLDING position(s) checked, "
        "all covered by an open prediction."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
