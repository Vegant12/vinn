"""scripts/capture_replay_fixtures.py -- TRIG-06. One-shot capture of a year of ohlcv /
indicators / ticker_flags / announcements / corporate_actions / financials / macro /
index_daily rows from the LIVE development database into committed JSON fixtures under
engine/tests/fixtures/trigger_replay/.

Scope boundary: `ohlcv.adj_factor` is captured AS STORED and seeded directly by the replay
harness -- this script does not re-run engine.compute.adjust.write_adj_factors, and the
fixtures it produces are not a corporate-action-adjustment test. IND-05's own CI-gated replay
(engine/tests/test_ca_replay.py) already owns adjustment correctness; TRIG-06 owns trigger
threshold/rate correctness and simply trusts whatever adj_factor the live pipeline already
computed.

Window selection is COMPUTED, never hard-coded:
  end   = the latest `indicators.ts` present for EVERY tracked HOLDING ticker (an inner
          intersection over tickers, so no ticker is short at the right edge)
  start = the 252nd trading day at or before `end`, read from the trading_days oracle
          (`index_daily` where index_code = 'COMPOSITE') via
          `... ORDER BY ts DESC OFFSET 251 LIMIT 1`

`start` must fall on or after engine.etl.announcements.RETENTION_FLOOR (2023-07-01) -- a window
straddling the retention floor would fill the replay with T_ANNOUNCE UNEVALUABLE results and
misstate what the TRIG-06 gate measures. The script asserts this and fails with a clear message
(suggesting a shorter window) rather than silently capturing a misleading fixture set.

Output shape: one COLUMNAR JSON file per concern (never a JSONB blob, matching this repo's
typed-column discipline) --
    {"table": "indicators", "ticker": "BBCA", "columns": [...], "rows": [[...], ...]}
Column lists are read from the schema itself (engine.schema.indicator.INDICATOR_COLUMNS for
`indicators`; information_schema.columns, minus `ingested_at`, for every other table) so this
script can never drift from a hand-typed literal. Decimal -> JSON number, date -> "YYYY-MM-DD",
datetime -> ISO-8601, NULL -> null, Postgres TEXT[] -> a JSON array (psycopg already adapts
TEXT[] to a Python list, so no special handling is needed there).

Two further scope boundaries, both because the trigger engine never reads the excluded data:
  - `ticker_flags` is captured for the WINDOW'S TRADING DAYS ONLY, not every weekday in
    [start, end]. `engine/etl/ticker_flags.py` writes one row per WEEKDAY (holidays included),
    so a plain `ts BETWEEN` capture would pull in ~130 extra non-trading-day rows per ticker
    that `engine.triggers.engine._load_flags` can never look up (it only ever queries the exact
    trading-day `ts` values the replay evaluates) -- and would break `--verify`'s "every
    captured ts is a trading day" invariant for no functional reason.
  - `financials` is captured WITHOUT its `payload`/`unmapped_tags`/`xbrl_format` columns.
    `engine.triggers.engine._load_filings`/`_count_undated_filings` read only `ticker`,
    `period`, `statement`, `filed_at` -- the JSONB `payload` (the full extracted financial
    statement) is exactly what pushed `financials.json` over GOV-02's 1 MiB cap in practice.
    The fixture instead carries a constant `payload: {}` placeholder (satisfying the column's
    NOT NULL constraint on reseed) and omits `unmapped_tags`/`xbrl_format` entirely, letting
    Postgres apply their own defaults (`'[]'::jsonb` / `NULL`) when the replay's `_seed` helper
    reinserts the row.

Usage:
    docker compose up -d postgres
    uv run python scripts/capture_replay_fixtures.py            # capture + write fixtures
    uv run python scripts/capture_replay_fixtures.py --verify    # re-read and cross-check only
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg

from engine.compute.version import ENGINE_VER
from engine.etl import db
from engine.etl.announcements import RETENTION_FLOOR
from engine.schema.indicator import INDICATOR_COLUMNS
from engine.triggers.positions import load_holdings

FIXTURES_DIR = (
    Path(__file__).resolve().parents[1] / "engine" / "tests" / "fixtures" / "trigger_replay"
)
MAX_BYTES = 1_000_000  # GOV-02's 1 MiB cap (1_048_576) with headroom, per the plan's criterion

WINDOW_TRADING_DAYS = 252  # the 252nd trading day at or before `end`, 0-indexed OFFSET 251

# Tables captured together for all tickers -- "low row counts" per the plan.
_MULTI_TICKER_TABLES = ("announcements", "corporate_actions", "financials")


class CaptureError(RuntimeError):
    """Raised for any condition that would make the captured fixture set misleading rather
    than merely empty -- e.g. a window straddling RETENTION_FLOOR, or an output file over
    GOV-02's size cap. Never silently truncated or silently committed oversized."""


# ---------------------------------------------------------------------------
# JSON serialization -- Decimal -> JSON number, date/datetime -> ISO-8601 text, else native.
# ---------------------------------------------------------------------------


def _json_default(value: object) -> object:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (dt.datetime, dt.date)):
        return value.isoformat()
    raise TypeError(f"not JSON serializable: {value!r} ({type(value).__name__})")


def _write_json(path: Path, payload: dict[str, Any]) -> int:
    text = json.dumps(payload, default=_json_default, indent=2, sort_keys=False) + "\n"
    path.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


# ---------------------------------------------------------------------------
# Column discovery -- never a hand-typed literal that can drift from the schema.
# ---------------------------------------------------------------------------


def _table_columns(
    conn: psycopg.Connection[Any], table: str, *, exclude: tuple[str, ...] = ("ingested_at",)
) -> list[str]:
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = %(table)s "
        "ORDER BY ordinal_position",
        {"table": table},
    ).fetchall()
    columns = [row[0] for row in rows if row[0] not in exclude]
    if not columns:
        raise CaptureError(f"no columns found for table {table!r} -- is the schema applied?")
    return columns


def _select_rows(
    conn: psycopg.Connection[Any],
    *,
    table: str,
    columns: list[str],
    where: str,
    params: dict[str, Any],
) -> list[list[Any]]:
    column_list = ", ".join(columns)
    query = f"SELECT {column_list} FROM {table} WHERE {where}"
    rows = conn.execute(query, params).fetchall()
    return [list(row) for row in rows]


# ---------------------------------------------------------------------------
# Window resolution
# ---------------------------------------------------------------------------


def _resolve_end(conn: psycopg.Connection[Any], tickers: tuple[str, ...]) -> dt.date:
    """The latest ts present in `indicators` for EVERY ticker -- an inner intersection via
    min(max(ts)), so the resolved window never runs a ticker short at the right edge."""
    per_ticker_max: list[dt.date] = []
    for ticker in tickers:
        row = conn.execute(
            "SELECT max(ts) FROM indicators WHERE ticker = %(ticker)s", {"ticker": ticker}
        ).fetchone()
        if row is None or row[0] is None:
            raise CaptureError(f"{ticker}: no indicators rows in the live database")
        per_ticker_max.append(row[0])
    return min(per_ticker_max)


def _resolve_start(conn: psycopg.Connection[Any], *, end: dt.date) -> dt.date:
    row = conn.execute(
        "SELECT ts FROM trading_days WHERE ts <= %(end)s "
        "ORDER BY ts DESC OFFSET %(offset)s LIMIT 1",
        {"end": end, "offset": WINDOW_TRADING_DAYS - 1},
    ).fetchone()
    if row is None:
        raise CaptureError(
            f"fewer than {WINDOW_TRADING_DAYS} trading days are loaded at or before {end} -- "
            "the live database needs a longer backfill before this window can be resolved"
        )
    resolved: dt.date = row[0]
    return resolved


def resolve_window(
    conn: psycopg.Connection[Any], tickers: tuple[str, ...]
) -> tuple[dt.date, dt.date, list[dt.date]]:
    end = _resolve_end(conn, tickers)
    start = _resolve_start(conn, end=end)
    if start < RETENTION_FLOOR:
        raise CaptureError(
            f"resolved window start {start} is before RETENTION_FLOOR {RETENTION_FLOOR} -- "
            "a window straddling the retention floor would fill the replay with T_ANNOUNCE "
            "UNEVALUABLE results and misstate what TRIG-06 measures. Shorten the window "
            "(fewer WINDOW_TRADING_DAYS) or extend the live backfill further back and retry."
        )
    trading_days = conn.execute(
        "SELECT ts FROM trading_days WHERE ts BETWEEN %(start)s AND %(end)s ORDER BY ts",
        {"start": start, "end": end},
    ).fetchall()
    days = [row[0] for row in trading_days]
    if len(days) != WINDOW_TRADING_DAYS:
        raise CaptureError(
            f"resolved window {start}..{end} contains {len(days)} trading days, expected "
            f"exactly {WINDOW_TRADING_DAYS} -- the OFFSET query and this count disagree, which "
            "should be impossible; investigate before capturing"
        )
    return start, end, days


# ---------------------------------------------------------------------------
# Row-count report -- printed BEFORE writing anything, per the plan.
# ---------------------------------------------------------------------------


def _print_coverage(
    conn: psycopg.Connection[Any], *, tickers: tuple[str, ...], start: dt.date, end: dt.date
) -> None:
    print(f"RESOLVED WINDOW: {start} .. {end} ({WINDOW_TRADING_DAYS} trading days)")
    print(f"TICKERS: {list(tickers)}")
    for ticker in tickers:
        for table in ("ohlcv", "indicators", "ticker_flags"):
            row = conn.execute(
                f"SELECT count(*) FROM {table} WHERE ticker = %(t)s AND ts BETWEEN %(s)s AND %(e)s",
                {"t": ticker, "s": start, "e": end},
            ).fetchone()
            print(f"  {table}[{ticker}]: {row[0] if row else 0} row(s) in window")
    ticker_list = list(tickers)
    ann = conn.execute(
        "SELECT count(*) FROM announcements WHERE ticker = ANY(%(t)s::text[]) "
        "AND published_at::date BETWEEN %(s)s AND %(e)s",
        {"t": ticker_list, "s": start, "e": end},
    ).fetchone()
    print(f"  announcements[{ticker_list}] in window: {ann[0] if ann else 0}")
    ca = conn.execute(
        "SELECT count(*) FROM corporate_actions WHERE ticker = ANY(%(t)s::text[])",
        {"t": ticker_list},
    ).fetchone()
    print(f"  corporate_actions[{ticker_list}] (all history): {ca[0] if ca else 0}")
    fin = conn.execute(
        "SELECT count(*) FROM financials WHERE ticker = ANY(%(t)s::text[])", {"t": ticker_list}
    ).fetchone()
    print(f"  financials[{ticker_list}] (all history): {fin[0] if fin else 0}")
    macro = conn.execute("SELECT count(*) FROM macro").fetchone()
    print(f"  macro (all series, all history): {macro[0] if macro else 0}")
    idx = conn.execute(
        "SELECT count(*) FROM index_daily WHERE index_code = 'COMPOSITE' "
        "AND ts BETWEEN %(s)s AND %(e)s",
        {"s": start, "e": end},
    ).fetchone()
    print(f"  index_daily[COMPOSITE] in window: {idx[0] if idx else 0}")


# ---------------------------------------------------------------------------
# Capture -- one file per concern.
# ---------------------------------------------------------------------------


def capture(conn: psycopg.Connection[Any]) -> dict[str, int]:
    """Writes every fixture file, returns {relative_filename: byte_size}. Raises CaptureError
    (before writing anything further) if any produced file exceeds MAX_BYTES."""
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)

    holdings = load_holdings()
    tickers = tuple(position.ticker for position in holdings)
    if not tickers:
        raise CaptureError("load_holdings() returned no HOLDING positions -- nothing to capture")

    start, end, trading_days = resolve_window(conn, tickers)
    _print_coverage(conn, tickers=tickers, start=start, end=end)

    sizes: dict[str, int] = {}

    # window.json
    window_payload = {
        "start": start,
        "end": end,
        "tickers": list(tickers),
        "captured_at": dt.datetime.now(dt.UTC),
        "engine_ver": ENGINE_VER,
        "trading_days": trading_days,
    }
    sizes["window.json"] = _write_json(FIXTURES_DIR / "window.json", window_payload)

    # index_daily.json -- the trading-day oracle, COMPOSITE only, [start, end].
    idx_columns = _table_columns(conn, "index_daily")
    idx_rows = _select_rows(
        conn,
        table="index_daily",
        columns=idx_columns,
        where="index_code = 'COMPOSITE' AND ts BETWEEN %(start)s AND %(end)s ORDER BY ts",
        params={"start": start, "end": end},
    )
    sizes["index_daily.json"] = _write_json(
        FIXTURES_DIR / "index_daily.json",
        {"table": "index_daily", "columns": idx_columns, "rows": idx_rows},
    )

    # Per-ticker: ohlcv, indicators, ticker_flags -- [start, end].
    ohlcv_columns = _table_columns(conn, "ohlcv")
    flags_columns = _table_columns(conn, "ticker_flags")
    for ticker in tickers:
        ohlcv_rows = _select_rows(
            conn,
            table="ohlcv",
            columns=ohlcv_columns,
            where="ticker = %(ticker)s AND ts BETWEEN %(start)s AND %(end)s ORDER BY ts",
            params={"ticker": ticker, "start": start, "end": end},
        )
        sizes[f"ohlcv_{ticker}.json"] = _write_json(
            FIXTURES_DIR / f"ohlcv_{ticker}.json",
            {"table": "ohlcv", "ticker": ticker, "columns": ohlcv_columns, "rows": ohlcv_rows},
        )

        indicator_query_columns = list(INDICATOR_COLUMNS)
        indicator_rows = _select_rows(
            conn,
            table="indicators",
            columns=indicator_query_columns,
            where="ticker = %(ticker)s AND ts BETWEEN %(start)s AND %(end)s ORDER BY ts",
            params={"ticker": ticker, "start": start, "end": end},
        )
        sizes[f"indicators_{ticker}.json"] = _write_json(
            FIXTURES_DIR / f"indicators_{ticker}.json",
            {
                "table": "indicators",
                "ticker": ticker,
                "columns": indicator_query_columns,
                "rows": indicator_rows,
            },
        )

        # Trading days only (see module docstring's scope boundary) -- ticker_flags is
        # weekday-keyed at the ETL layer, and the trigger engine only ever looks up exact
        # trading-day ts values.
        flags_rows = _select_rows(
            conn,
            table="ticker_flags",
            columns=flags_columns,
            where=(
                "ticker = %(ticker)s AND ts = ANY(%(trading_days)s::date[]) ORDER BY ts"
            ),
            params={"ticker": ticker, "trading_days": trading_days},
        )
        sizes[f"ticker_flags_{ticker}.json"] = _write_json(
            FIXTURES_DIR / f"ticker_flags_{ticker}.json",
            {
                "table": "ticker_flags",
                "ticker": ticker,
                "columns": flags_columns,
                "rows": flags_rows,
            },
        )

    # All-three-tickers-together tables -- low row counts.
    ticker_list = list(tickers)

    ann_columns = _table_columns(conn, "announcements")
    ann_rows = _select_rows(
        conn,
        table="announcements",
        columns=ann_columns,
        where=(
            "ticker = ANY(%(tickers)s::text[]) AND published_at::date BETWEEN %(start)s "
            "AND %(end)s ORDER BY published_at"
        ),
        params={"tickers": ticker_list, "start": start, "end": end},
    )
    sizes["announcements.json"] = _write_json(
        FIXTURES_DIR / "announcements.json",
        {
            "table": "announcements",
            "tickers": ticker_list,
            "columns": ann_columns,
            "rows": ann_rows,
        },
    )

    ca_columns = _table_columns(conn, "corporate_actions")
    ca_rows = _select_rows(
        conn,
        table="corporate_actions",
        columns=ca_columns,
        where="ticker = ANY(%(tickers)s::text[]) ORDER BY ex_date NULLS LAST, id",
        params={"tickers": ticker_list},
    )
    sizes["corporate_actions.json"] = _write_json(
        FIXTURES_DIR / "corporate_actions.json",
        {
            "table": "corporate_actions",
            "tickers": ticker_list,
            "columns": ca_columns,
            "rows": ca_rows,
        },
    )

    # payload/unmapped_tags/xbrl_format excluded -- see module docstring's scope boundary.
    # The trigger engine never reads them, and payload's full extracted-statement JSONB is
    # what pushed this file past GOV-02's 1 MiB cap. `payload` still needs SOME value on
    # reseed (NOT NULL, no DEFAULT), so a constant placeholder is appended to every captured
    # row and "payload" is added to the OUTPUT column list (never queried from the database).
    _FINANCIALS_EXCLUDE = frozenset({"payload", "unmapped_tags", "xbrl_format"})
    fin_query_columns = [
        c for c in _table_columns(conn, "financials") if c not in _FINANCIALS_EXCLUDE
    ]
    fin_rows = _select_rows(
        conn,
        table="financials",
        columns=fin_query_columns,
        where="ticker = ANY(%(tickers)s::text[]) ORDER BY ticker, period, statement",
        params={"tickers": ticker_list},
    )
    fin_output_columns = [*fin_query_columns, "payload"]
    fin_output_rows = [[*row, {}] for row in fin_rows]
    sizes["financials.json"] = _write_json(
        FIXTURES_DIR / "financials.json",
        {
            "table": "financials",
            "tickers": ticker_list,
            "columns": fin_output_columns,
            "rows": fin_output_rows,
        },
    )

    macro_columns = _table_columns(conn, "macro")
    macro_rows = _select_rows(
        conn,
        table="macro",
        columns=macro_columns,
        where="TRUE ORDER BY series_id, ts",
        params={},
    )
    sizes["macro.json"] = _write_json(
        FIXTURES_DIR / "macro.json",
        {"table": "macro", "columns": macro_columns, "rows": macro_rows},
    )

    print()
    print("WRITTEN FILES:")
    oversized: list[str] = []
    for name, size in sorted(sizes.items()):
        flag = ""
        if size > MAX_BYTES:
            flag = " *** EXCEEDS MAX_BYTES ***"
            oversized.append(name)
        print(f"  {name}: {size} bytes{flag}")

    if oversized:
        raise CaptureError(
            f"{len(oversized)} fixture file(s) exceed {MAX_BYTES} bytes: {oversized}. "
            f"Shorten WINDOW_TRADING_DAYS and re-run rather than committing an oversized file."
        )

    return sizes


# ---------------------------------------------------------------------------
# --verify: re-read the written fixtures, cross-check row counts and ts membership.
# ---------------------------------------------------------------------------


def _load_json(path: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def verify(conn: psycopg.Connection[Any]) -> None:
    window_path = FIXTURES_DIR / "window.json"
    if not window_path.exists():
        raise CaptureError(f"{window_path} does not exist -- run the capture first")
    window = _load_json(window_path)
    trading_days = set(window["trading_days"])
    tickers = window["tickers"]
    start = dt.date.fromisoformat(window["start"])
    end = dt.date.fromisoformat(window["end"])

    if len(trading_days) != WINDOW_TRADING_DAYS:
        raise CaptureError(
            f"window.json trading_days has {len(trading_days)} unique entries, expected "
            f"{WINDOW_TRADING_DAYS}"
        )

    errors: list[str] = []

    idx_fixture = _load_json(FIXTURES_DIR / "index_daily.json")
    ts_col = idx_fixture["columns"].index("ts")
    fixture_ts = {row[ts_col] for row in idx_fixture["rows"]}
    if fixture_ts != trading_days:
        errors.append("index_daily.json ts set does not match window.json trading_days")

    live_idx_count = conn.execute(
        "SELECT count(*) FROM index_daily WHERE index_code = 'COMPOSITE' "
        "AND ts BETWEEN %(s)s AND %(e)s",
        {"s": start, "e": end},
    ).fetchone()
    if live_idx_count is not None and live_idx_count[0] != len(idx_fixture["rows"]):
        errors.append(
            f"index_daily.json has {len(idx_fixture['rows'])} rows, live database has "
            f"{live_idx_count[0]} for the same window"
        )

    for ticker in tickers:
        for table, filename_prefix in (
            ("ohlcv", "ohlcv"),
            ("indicators", "indicators"),
            ("ticker_flags", "ticker_flags"),
        ):
            fixture = _load_json(FIXTURES_DIR / f"{filename_prefix}_{ticker}.json")
            fixture_ts_col = fixture["columns"].index("ts")
            fixture_dates = {row[fixture_ts_col] for row in fixture["rows"]}
            not_in_window = fixture_dates - trading_days
            if not_in_window:
                errors.append(
                    f"{filename_prefix}_{ticker}.json: {len(not_in_window)} ts value(s) not in "
                    f"window.json's trading_days: {sorted(not_in_window)[:5]}"
                )

            # ticker_flags is trading-days-only in the fixture (see capture()'s scope
            # boundary) -- compare against the same exact date set, not the calendar range,
            # or this would always disagree with the live (weekday-keyed) row count.
            if table == "ticker_flags":
                trading_day_list = [dt.date.fromisoformat(d) for d in trading_days]
                live_count = conn.execute(
                    f"SELECT count(*) FROM {table} WHERE ticker = %(t)s "
                    "AND ts = ANY(%(days)s::date[])",
                    {"t": ticker, "days": trading_day_list},
                ).fetchone()
            else:
                live_count = conn.execute(
                    f"SELECT count(*) FROM {table} WHERE ticker = %(t)s "
                    "AND ts BETWEEN %(s)s AND %(e)s",
                    {"t": ticker, "s": start, "e": end},
                ).fetchone()
            if live_count is not None and live_count[0] != len(fixture["rows"]):
                errors.append(
                    f"{filename_prefix}_{ticker}.json has {len(fixture['rows'])} rows, live "
                    f"database has {live_count[0]} for the same window"
                )

    if errors:
        detail = "\n  ".join(errors)
        raise CaptureError(f"--verify found {len(errors)} problem(s):\n  {detail}")

    print(f"VERIFY OK: window {start}..{end}, {len(trading_days)} trading days, "
          f"tickers={tickers}, all fixture ts values are within window.json's trading_days, "
          f"and every per-ticker row count matches the live database.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="capture_replay_fixtures.py",
        description="TRIG-06: capture a year of replay fixtures from the live database, or "
        "verify already-written fixtures against it.",
    )
    parser.add_argument(
        "--verify", action="store_true", help="re-read written fixtures and cross-check only"
    )
    parser.add_argument(
        "--dsn", type=str, default=None, help="Postgres DSN, default: IDX_POSTGRES_DSN"
    )
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])
    try:
        with db.connect(args.dsn) as conn:
            if args.verify:
                verify(conn)
            else:
                capture(conn)
    except CaptureError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
