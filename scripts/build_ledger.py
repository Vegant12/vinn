"""scripts/build_ledger.py -- LEDGER-01/02. Mechanically build ledger/predictions.jsonl.

Reads thesis_hash straight from the committed git object (never hand-transcribed), discovers
tickers from positions/*.md rather than hardcoding them (positions/ is ever-held, not
currently-held -- see D-26), and writes one honestly-backdated PredictionRow per HOLDING position.

Usage: uv run python scripts/build_ledger.py [commit-ish]
    commit-ish defaults to HEAD.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import uuid
from pathlib import Path

from engine.journal.frontmatter_io import read_thesis_file
from engine.schema.position import PositionAdapter, PositionHolding
from engine.schema.prediction import PredictionRow

REPO_ROOT = Path(__file__).resolve().parents[1]
LEDGER_PATH = REPO_ROOT / "ledger" / "predictions.jsonl"

# D-07 / operator-confirmed 2026-08-10: no rights issue (HMETD) for any of the three names
# since their respective first_covered dates. Values are the raw, unadjusted Close pulled by
# scripts/lookup_ref_price.py and exactly reproduced RESEARCH's 2026-08-06 figures.
MADE_AT: dict[str, dt.date] = {
    "BBCA": dt.date(2025, 12, 19),
    "BBRI": dt.date(2026, 6, 10),
    "CBDK": dt.date(2026, 3, 2),
}
REF_PRICE: dict[str, float] = {
    "BBCA": 8050.0,
    "BBRI": 2880.0,
    "CBDK": 5350.0,
}
REF_PRICE_RETRIEVED = "2026-08-10"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def discover_holdings() -> dict[str, PositionHolding]:
    """Glob positions/*.md, validate, keep only PositionHolding -- never a hardcoded list."""
    holdings: dict[str, PositionHolding] = {}
    for path in sorted((REPO_ROOT / "positions").glob("*.md")):
        post = read_thesis_file(path)
        position = PositionAdapter.validate_python(post.metadata)
        if isinstance(position, PositionHolding):
            holdings[position.ticker] = position
    return holdings


def main(argv: list[str]) -> int:
    commit_arg = argv[1] if len(argv) > 1 else "HEAD"
    thesis_hash_commit = git("rev-parse", commit_arg)

    holdings = discover_holdings()
    ticker_set = set(holdings)
    expected = {"BBCA", "BBRI", "CBDK"}
    assert ticker_set == expected, (
        f"discovered HOLDING ticker set {ticker_set} != expected {expected} -- "
        "positions/ is ever-held, not currently-held; a hardcoded list would silently "
        "start writing rows for archived (SOLD) names"
    )

    recorded_at = dt.date.today()
    rows: list[PredictionRow] = []
    for ticker in sorted(ticker_set):
        position = holdings[ticker]

        # git rev-parse only. The other git command that reads blob content skips
        # .gitattributes filters and can diverge on a machine with different checkout
        # settings (RESEARCH H.3) -- rev-parse reads the committed object, filter-independent.
        thesis_hash = git("rev-parse", f"{thesis_hash_commit}:positions/{ticker}.md")

        made_at = MADE_AT[ticker]
        matures_at = made_at + dt.timedelta(days=position.horizon_days)

        row = PredictionRow.model_validate(
            {
                "schema_version": 1,
                "id": uuid.uuid4(),
                "ticker": ticker,
                "security_id": position.security_id,
                "made_at": made_at,
                "rating": position.rating,
                "conviction": position.conviction,
                "horizon_days": position.horizon_days,
                "ref_price": REF_PRICE[ticker],
                "fair_value": position.fair_value,
                "stop": position.stop,
                "targets": list(position.targets),
                "thesis_hash": thesis_hash,
                "matures_at": matures_at,
                "recorded_at": recorded_at,
                "backdated": made_at < recorded_at,
                "thesis_hash_commit": thesis_hash_commit,
                "ref_price_source": (
                    "yfinance==1.5.2, .JK, raw Close (auto_adjust=False), "
                    f"retrieved {REF_PRICE_RETRIEVED}"
                ),
                "note": (
                    f"Backdated at first ledger construction. The thesis text was written "
                    f"{recorded_at.isoformat()} from the operator's recollection of the "
                    "original rationale; the file is not a contemporaneous record. ref_price "
                    "confirmed by the operator against broker records."
                ),
                "graded_at": None,
                "outcome_px": None,
                "raw_return": None,
                "bench_return": None,
                "alpha": None,
                "hit": None,
            }
        )
        rows.append(row)
        print(f"{ticker}: thesis_hash={thesis_hash} id={row.id}")

    rows.sort(key=lambda r: (r.made_at, r.ticker))

    lines = [row.model_dump_json() for row in rows]
    LEDGER_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"Wrote {len(rows)} row(s) to {LEDGER_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
