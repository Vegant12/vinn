"""scripts/manual_kpi_entry.py -- DATA-19 / SEED-002. Record a disclosed KPI that is not an XBRL
fact (e.g. CBDK marketing sales).

A separate ledger from ACCESS-06's manual_disclosures.jsonl (D-01): that one records
announcements, this one records numeric KPIs. Only discrete-quarter and point-in-time values
are accepted (D-03). If the source reports a year-to-date figure, enter the discrete quarter
(this quarter's YTD minus the previous quarter's YTD, both from cited documents) and name both
documents in source_title.

Usage:
    uv run python scripts/manual_kpi_entry.py
    uv run python scripts/manual_kpi_entry.py --correct   # append a correction for an existing
        ticker/kpi_key/period; the loader keeps the latest entered_at
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from engine.schema.manual_kpi import ManualKpiAdapter, ManualKpiEntry

REPO_ROOT = Path(__file__).resolve().parents[1]
STORE_PATH = REPO_ROOT / "ledger" / "manual_kpis.jsonl"
DEFAULT_REASON = "KPI disclosed outside XBRL filings"


def prompt_entry(read: Callable[[str], str], *, now: dt.datetime) -> ManualKpiEntry:
    ticker = read("Ticker (4 letters, e.g. CBDK): ").strip().upper()
    kpi_key = read("KPI key (snake_case, e.g. marketing_sales): ").strip().lower()
    period = read("Period (e.g. 2026Q2 or 2026FY): ").strip().upper()
    basis = read(
        "Basis [discrete_quarter|point_in_time] "
        "(YTD/cumulative is NOT accepted -- convert to the discrete quarter first): "
    ).strip().lower()
    value = read("Value (plain number, full units -- IDR in full rupiah, not billions): ")
    unit = read("Unit [IDR|ratio|count|sqm|hectare]: ").strip()
    disclosed_on = read("Source document date (YYYY-MM-DD): ").strip()
    source_title = read("Source title (e.g. CBDK 2Q26 investor update): ").strip()
    source_url = read("Source URL (http/https, required): ").strip()
    reason = read(f"Why entered manually [{DEFAULT_REASON}]: ").strip()

    return ManualKpiAdapter.validate_python(
        {
            "schema_version": 1,
            "ticker": ticker,
            "kpi_key": kpi_key,
            "period": period,
            "basis": basis,
            "value": value.strip().replace(",", ""),
            "unit": unit,
            "disclosed_on": disclosed_on,
            "source_title": source_title,
            "source_url": source_url,
            "source": "MANUAL",
            "entered_at": now,
            "entered_reason": reason or DEFAULT_REASON,
        }
    )


def is_duplicate(entry: ManualKpiEntry, store: Path) -> bool:
    """Operator-typo guard keyed on (ticker, kpi_key, period)."""
    if not store.exists():
        return False
    for line in store.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if (
            row.get("ticker") == entry.ticker
            and row.get("kpi_key") == entry.kpi_key
            and row.get("period") == entry.period
        ):
            return True
    return False


def append_entry(entry: ManualKpiEntry, store: Path) -> None:
    with open(store, "a", encoding="utf-8", newline="\n") as f:
        f.write(entry.model_dump_json() + "\n")


def commit_entry(
    entry: ManualKpiEntry, *, repo_root: Path, store: Path, correction: bool = False
) -> str:
    rel_store = store.relative_to(repo_root)
    subprocess.run(
        ["git", "add", str(rel_store)], cwd=repo_root, check=True, capture_output=True, text=True
    )
    kind = "correction" if correction else "entry"
    subject = f"chore(DATA-19): manual KPI {kind} {entry.ticker} {entry.kpi_key} {entry.period}"
    subprocess.run(
        ["git", "commit", "-m", subject], cwd=repo_root, check=True, capture_output=True, text=True
    )
    return subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def main(argv: list[str]) -> int:
    if "--help" in argv[1:] or "-h" in argv[1:]:
        print(__doc__)
        return 0

    correction = "--correct" in argv[1:]
    try:
        entry = prompt_entry(input, now=dt.datetime.now(dt.UTC))
    except ValidationError as exc:
        print(exc)
        return 1

    if is_duplicate(entry, STORE_PATH) and not correction:
        print(
            "refused: an entry for this ticker/kpi_key/period already exists "
            "-- rerun with --correct to append a correction"
        )
        return 1

    append_entry(entry, STORE_PATH)
    sha = commit_entry(entry, repo_root=REPO_ROOT, store=STORE_PATH, correction=correction)
    print(
        f"recorded {entry.ticker} {entry.kpi_key} {entry.period} "
        f"-> {STORE_PATH.relative_to(REPO_ROOT)} @ {sha}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
