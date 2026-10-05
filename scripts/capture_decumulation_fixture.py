"""scripts/capture_decumulation_fixture.py -- IND-08 / D-07.

Extract a compact JSON fixture of real BBCA/BBRI cumulative-period payloads from the
gitignored var/raw zips so the de-cumulation golden test runs in CI without them.
GOV-02: no zip is ever committed; only the handful of payload fields the test needs.

Usage: uv run python scripts/capture_decumulation_fixture.py [--raw-dir var/raw] [--check]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

import psycopg

from engine.compute.ratio_registry import load_fundamental_ratios
from engine.etl.financials import reextract_from_cache
from engine.schema.fundamental_ratios import slot_item_keys

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = REPO_ROOT / "engine" / "tests" / "fixtures" / "decumulation_bbca_bbri.json"
FIXTURE_MAX_BYTES = 900_000
FIXTURE_AS_OF = dt.date(2026, 10, 4)  # fixed, so the output is byte-stable
FILINGS: tuple[tuple[str, int, str], ...] = (
    ("BBCA", 2024, "tw2"),
    ("BBCA", 2024, "tw3"),
    ("BBCA", 2024, "audit"),
    ("BBCA", 2025, "tw1"),
    ("BBCA", 2025, "tw2"),
    ("BBCA", 2025, "tw3"),
    ("BBCA", 2025, "audit"),
    ("BBRI", 2024, "tw2"),
    ("BBRI", 2024, "tw3"),
    ("BBRI", 2024, "audit"),
    ("BBRI", 2025, "tw1"),
    ("BBRI", 2025, "tw2"),
    ("BBRI", 2025, "tw3"),
    ("BBRI", 2025, "audit"),
)
RATIO_KEYS_IN_SCOPE = ("net_interest_margin", "credit_cost")
KEPT_FIELDS = ("value", "context_ref", "prior_value", "prior_context_ref")


class _RecordingCursor:
    def __init__(self, sink: list[Any]) -> None:
        self._sink = sink

    def __enter__(self) -> _RecordingCursor:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def executemany(self, sql: str, params_seq: Sequence[Any]) -> None:
        self._sink.extend(params_seq)

    def execute(self, *args: object, **kwargs: object) -> _RecordingCursor:
        return self

    def fetchone(self) -> None:
        return None


class _RecordingConn:
    def __init__(self) -> None:
        self.rows: list[Any] = []

    def cursor(self) -> _RecordingCursor:
        return _RecordingCursor(self.rows)

    def execute(self, *args: object, **kwargs: object) -> _RecordingCursor:
        return _RecordingCursor(self.rows)


def item_keys_in_scope() -> tuple[str, ...]:
    registry = load_fundamental_ratios(REPO_ROOT / "policy" / "fundamental-ratios.yml")
    keys: set[str] = set()
    for ratio in registry.ratios:
        if ratio.key not in RATIO_KEYS_IN_SCOPE:
            continue
        for slot in (*ratio.numerator, *ratio.numerator_less, *ratio.denominator):
            keys.update(slot_item_keys(slot))
    return tuple(sorted(keys))


def extract_payload(
    raw_dir: Path, *, ticker: str, year: int, periode: str
) -> dict[str, dict[str, object]]:
    conn = _RecordingConn()
    outcome = reextract_from_cache(
        cast(psycopg.Connection[Any], conn),
        ticker=ticker,
        year=year,
        periode=periode,
        as_of=FIXTURE_AS_OF,
        raw_dir=raw_dir,
    )
    acceptable = outcome.status == "OK" or (
        outcome.status == "PARTIAL"
        and conn.rows
        and (outcome.reason or "").startswith("no_items_matched:")
    )
    if not acceptable:
        raise RuntimeError(f"{ticker} {year} {periode}: {outcome.status} {outcome.reason}")
    in_scope = set(item_keys_in_scope())
    merged: dict[str, dict[str, object]] = {}
    for row in conn.rows:
        payload = row["payload"]
        obj = getattr(payload, "obj", payload)
        for key, entry in obj.items():
            if key in in_scope:
                merged[key] = {f: entry.get(f) for f in KEPT_FIELDS}
    return merged


def build_fixture(raw_dir: Path) -> dict[str, object]:
    filings: dict[str, dict[str, dict[str, object]]] = {}
    for ticker, year, periode in FILINGS:
        filings.setdefault(ticker, {}).setdefault(str(year), {})[periode] = {
            "source_zip": f"{ticker}_{year}_{periode}.zip",
            "payload": extract_payload(raw_dir, ticker=ticker, year=year, periode=periode),
        }
    return {
        "schema": 1,
        "generated_by": "scripts/capture_decumulation_fixture.py",
        "item_keys": list(item_keys_in_scope()),
        "filings": filings,
    }


def render(fixture: dict[str, object]) -> str:
    return json.dumps(fixture, indent=1, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=REPO_ROOT / "var" / "raw")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    text = render(build_fixture(args.raw_dir))
    if args.check:
        current = FIXTURE_PATH.read_text(encoding="utf-8") if FIXTURE_PATH.exists() else ""
        if current != text:
            print("fixture drift")
            return 1
        return 0
    size = len(text.encode("utf-8"))
    if size > FIXTURE_MAX_BYTES:
        print(f"refusing: fixture {size} bytes exceeds {FIXTURE_MAX_BYTES}")
        return 1
    with FIXTURE_PATH.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(f"wrote {FIXTURE_PATH} ({size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
