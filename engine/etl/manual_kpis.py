"""DATA-19. Load the git-authoritative ledger/manual_kpis.jsonl into the manual_kpis cache table.

Clone of corporate_actions.import_manual_ledger. Git is authoritative and Postgres is a derived
cache (no dual-write). For a correction (same ticker, kpi_key, period) the entry with the
greatest entered_at wins. An absent or empty ledger is 0 rows (a fresh checkout must not
error). Never wired into the daily pipeline -- the operator runs it after an entry.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import psycopg

from engine.etl import db
from engine.schema.manual_kpi import ManualKpiAdapter, ManualKpiEntry

MANUAL_KPIS_LEDGER_PATH = Path("ledger") / "manual_kpis.jsonl"
MANUAL_KPI_COLUMNS: tuple[str, ...] = (
    "ticker",
    "kpi_key",
    "period",
    "basis",
    "value",
    "unit",
    "disclosed_on",
    "source_title",
    "source_url",
    "entered_at",
    "entered_reason",
    "source",
    "as_of",
)
MANUAL_KPI_CONFLICT_KEY: tuple[str, ...] = ("ticker", "kpi_key", "period")


def rows_from_ledger(path: Path | None = None) -> list[dict[str, object]]:
    resolved = path if path is not None else MANUAL_KPIS_LEDGER_PATH
    if not resolved.exists():
        return []
    best: dict[tuple[str, str, str], ManualKpiEntry] = {}
    for line_no, line in enumerate(resolved.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            entry = ManualKpiAdapter.validate_json(line)
        except Exception as exc:
            raise ValueError(
                f"{resolved}:{line_no}: invalid manual KPI entry -- {exc}"
            ) from exc
        key = (entry.ticker, entry.kpi_key, entry.period)
        current = best.get(key)
        if current is None or entry.entered_at > current.entered_at:
            best[key] = entry
    return [
        {col: getattr(e, col) for col in MANUAL_KPI_COLUMNS if col != "as_of"}
        | {"as_of": e.disclosed_on}
        for _, e in sorted(best.items())
    ]


def import_manual_kpis(conn: psycopg.Connection[Any], *, path: Path | None = None) -> int:
    rows = rows_from_ledger(path)
    if not rows:
        return 0
    return db.upsert_many(
        conn,
        table="manual_kpis",
        columns=list(MANUAL_KPI_COLUMNS),
        conflict_key=MANUAL_KPI_CONFLICT_KEY,
        rows=rows,
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m engine.etl.manual_kpis",
        description="DATA-19: load ledger/manual_kpis.jsonl into the manual_kpis table.",
    )
    parser.add_argument("--path", type=Path, default=MANUAL_KPIS_LEDGER_PATH)
    parser.add_argument("--dsn", default=None, help="default: IDX_POSTGRES_DSN")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv[1:])

    if args.dry_run:
        print(f"manual kpis: {len(rows_from_ledger(args.path))} row(s) parsed (dry run)")
        return 0
    with db.connect(args.dsn) as conn:
        n = import_manual_kpis(conn, path=args.path)
    print(f"manual kpis: {n} row(s) submitted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
