"""scripts/measure_wan_write.py -- CLOUD-04 (Phase 13). WAN-write timing harness.

CLOUD-04 says "within a measured, agreed wall-clock budget -- not 'it completed once'". This
harness exists precisely because "it completed once" is explicitly NOT the acceptance criterion:
it builds a REPRESENTATIVE ~1,850-row, five-table batch (the same shape a real nightly
`daily_engine.py` run writes, sized off real `etl_run_log` counts, never a `SELECT 1`), times it
against local Postgres and against Neon in both a warm and a deliberately-idle cold branch, and
declares PASS/FAIL against pre-declared wall-clock ceilings.

It writes ONLY synthetic rows -- every row is tagged with a `ZZWAN*` ticker (four ticker-keyed
tables) or `source == "wan_measure"` (etl_run_log), and every `ts` falls in the year 1900, a
range no real IDX market data occupies -- and it deletes every one of them on exit, so a
measurement run never pollutes real market data.

Usage:
    uv run python scripts/measure_wan_write.py --baseline
    uv run python scripts/measure_wan_write.py --local
    uv run python scripts/measure_wan_write.py --warm
    uv run python scripts/measure_wan_write.py --cold [--skip-idle-check]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import psycopg

from engine.config import Settings, load_settings
from engine.etl.db import connect, upsert_many
from engine.ledger.run_log_store import RUN_LOG_PATH, read_run_log

PHASE_DIR = Path(".planning/phases/13-cloud-foundation-sizing-cas-spike")
DEFAULT_LOG = PHASE_DIR / "13-wan-write-log.jsonl"

SYNTHETIC_TICKER_PREFIX = "ZZWAN"      # never a real IDX ticker
SYNTHETIC_SOURCE = "wan_measure"       # tags every synthetic row for cleanup
SYNTHETIC_YEAR = 1900                  # a ts range no real market data occupies
BASELINE_RUNS = 10
DAILY_RUN_KEY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Per-table minimum row counts for the representative "typical night" batch. Floors, not
# targets: the real per-source counts come from etl_run_log and win when larger.
# 7 = the current universe/tracked.yml scope; 1820 = 7 tickers x 260 trading days, the
# indicator-recompute window Phase 11 added, which is the heaviest single-night write.
FLOOR: dict[str, int] = {
    "ohlcv": 7, "flow": 7, "ticker_flags": 7, "indicators": 1820, "etl_run_log": 6,
}

# ---------------------------------------------------------------------------
# CLOUD-04 BUDGET. CONTEXT.md left this number to planning's discretion; these are it.
# Derived from the real local baseline: the last full OK nightly run (2026-09-10) took
# 348.4 s end to end, dominated by paced IDX fetches, not by database writes. The launchd
# schedule fires at 20:00 WIB with a 22:00 WIB fallback and a 23:20 WIB watchdog cutoff, so
# the whole run has a ~2 h window. Adding WAN database latency must not eat that window.
# ---------------------------------------------------------------------------
WARM_BUDGET_SECONDS = 60.0     # representative batch, Neon pooled endpoint, warm branch
COLD_BUDGET_SECONDS = 90.0     # same batch after >= COLD_IDLE_MINUTES idle; implies a
                               # cold-start tax budget of 30 s (Neon Free autosuspends at 5 min)
COLD_IDLE_MINUTES = 6.0        # idle time required before a --cold run is honest
RUN_TOTAL_BUDGET_SECONDS = 900.0   # whole-nightly-run ceiling, checked post-cutover in plan 13-06
                                   # against ledger/run_log.jsonl duration_s. 348 s observed
                                   # local + <= 90 s cold DB tax leaves > 100 min of margin.


def resolve_target_dsn(target: str, settings: Settings) -> str:
    """`target` is "local" or "neon". Raises ValueError naming the missing env var when the
    corresponding DSN is unset -- never falls back to a default database."""
    if target == "local":
        if settings.postgres_dsn is None:
            raise ValueError(
                "IDX_POSTGRES_DSN is not set. Set it in .env before measuring the local "
                "baseline or running --local."
            )
        return settings.postgres_dsn.get_secret_value()
    if target == "neon":
        if settings.neon_dsn_pooled is None:
            raise ValueError(
                "IDX_NEON_DSN_POOLED is not set. Set it in .env before running --warm or --cold."
            )
        dsn = settings.neon_dsn_pooled.get_secret_value()
        if "-pooler." not in dsn:
            raise ValueError(
                "IDX_NEON_DSN_POOLED does not look like the pooled endpoint (expected "
                "'-pooler.' in the host). Everyday traffic must use the pooled endpoint; the "
                "unpooled one is for migrations only."
            )
        return dsn
    raise ValueError(f"unknown target: {target!r}")


def local_baseline(path: Path = RUN_LOG_PATH) -> dict[str, Any]:
    """The real local wall-clock baseline from `ledger/run_log.jsonl`, over the last
    `BASELINE_RUNS` OK runs. SKIPPED/FAILED/PARTIAL rows are excluded -- they exit before, or
    fail during, a real full run and would understate the true per-night cost. A log with zero
    OK rows returns nulls rather than raising."""
    rows = read_run_log(path)
    ok_rows = [row for row in rows if row.status == "OK" and row.duration_s is not None]
    ok_rows.sort(key=lambda row: row.date)
    considered = ok_rows[-BASELINE_RUNS:]

    if not considered:
        return {
            "runs_considered": 0,
            "median_duration_s": None,
            "max_duration_s": None,
            "latest_ok_date": None,
        }

    durations = [row.duration_s for row in considered]
    return {
        "runs_considered": len(considered),
        "median_duration_s": statistics.median(durations),
        "max_duration_s": max(durations),
        "latest_ok_date": considered[-1].date.isoformat(),
    }


def db_baseline(conn: psycopg.Connection[Any]) -> dict[str, int]:
    """MAX `rows_written` per `source`, across the last 10 distinct daily `run_key` values in
    `etl_run_log` -- the real per-source write volume the synthetic batch is sized from."""
    sql = """
        SELECT source, MAX(rows_written) AS rows_written
        FROM etl_run_log
        WHERE run_key IN (
            SELECT DISTINCT run_key FROM etl_run_log
            WHERE run_key ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            ORDER BY run_key DESC LIMIT 10)
        GROUP BY source
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        return {row[0]: int(row[1]) for row in cur.fetchall()}


def batch_sizes(db_counts: dict[str, int]) -> dict[str, int]:
    """Per target table, the larger of the real db count and the documented floor.

    `db_counts` must already be keyed by physical table name (see `_table_counts_from_sources`
    for the etl_run_log.source -> table translation `db_baseline()`'s raw output needs first).
    """
    return {table: max(db_counts.get(table, 0), floor) for table, floor in FLOOR.items()}


# etl_run_log.source values (e.g. "ohlcv_flow", confirmed via each ETL module's own
# ETL_SOURCE constant) do not match the physical table names FLOOR/batch_sizes() key on -- and
# one source (ohlcv_flow) writes into TWO tables. Without this mapping, db_baseline()'s
# source-keyed counts never match a FLOOR key and the synthetic batch is silently always
# floor-sized (WR-01). `indicators` and `etl_run_log` have no etl_run_log source of their own,
# so FLOOR stays authoritative for those two -- this map intentionally has no entry for them.
SOURCE_TO_TABLES: dict[str, tuple[str, ...]] = {
    "ohlcv_flow": ("ohlcv", "flow"),
    "ticker_flags": ("ticker_flags",),
}


def _table_counts_from_sources(source_counts: dict[str, int]) -> dict[str, int]:
    """Translate `db_baseline()`'s etl_run_log.source -> rows_written mapping into a physical
    table -> rows_written mapping via SOURCE_TO_TABLES, so `batch_sizes()` can actually find a
    real production count for a table when one exists. A source that writes multiple tables
    (ohlcv_flow) contributes its count to every table it writes. Tables with no known source
    are simply absent from the result, so `batch_sizes()` falls back to FLOOR for them."""
    table_counts: dict[str, int] = {}
    for source, tables in SOURCE_TO_TABLES.items():
        count = source_counts.get(source, 0)
        for table in tables:
            table_counts[table] = max(table_counts.get(table, 0), count)
    return table_counts


def _ticker_ts(i: int) -> tuple[str, dt.date]:
    ticker = f"{SYNTHETIC_TICKER_PREFIX}{(i % 7) + 1}"
    ts = dt.date(SYNTHETIC_YEAR, 1, 1) + dt.timedelta(days=i // 7)
    return ticker, ts


def build_batch(sizes: dict[str, int]) -> dict[str, list[dict[str, Any]]]:
    """Deterministic synthetic rows for the five target tables, sized by `sizes`. Every
    ticker-keyed row is tagged `ZZWAN*`/year 1900; `etl_run_log` rows are tagged
    `source=SYNTHETIC_SOURCE`. Numeric fill is derived from the row index only -- no
    randomness, no wall-clock reads -- so two calls with the same sizes are byte-identical."""
    as_of = dt.date(SYNTHETIC_YEAR, 12, 31)

    ohlcv_rows: list[dict[str, Any]] = []
    for i in range(sizes.get("ohlcv", 0)):
        ticker, ts = _ticker_ts(i)
        price = float(100 + (i % 50))
        volume = 1_000 + i
        ohlcv_rows.append({
            "ticker": ticker, "ts": ts,
            "open": price, "high": price + 1.0, "low": price - 1.0, "close": price,
            "prev_close": price,
            "volume": volume, "value": volume * int(price), "frequency": 10 + (i % 5),
            "listed_shares": 1_000_000, "adj_factor": 1.0,
            "source": SYNTHETIC_SOURCE, "as_of": as_of,
        })

    flow_rows: list[dict[str, Any]] = []
    for i in range(sizes.get("flow", 0)):
        ticker, ts = _ticker_ts(i)
        flow_rows.append({
            "ticker": ticker, "ts": ts,
            "foreign_buy": 100 + i, "foreign_sell": 50 + i,
            "source": SYNTHETIC_SOURCE, "as_of": as_of,
        })

    flags_rows: list[dict[str, Any]] = []
    for i in range(sizes.get("ticker_flags", 0)):
        ticker, ts = _ticker_ts(i)
        flags_rows.append({
            "ticker": ticker, "ts": ts,
            "uma": False, "suspended": False, "special_notation": [],
            "full_call_auction": False, "listing_board": "Main",
            "auto_rejection_regime": None, "limit_hit": "NONE",
            "source": SYNTHETIC_SOURCE, "as_of": as_of,
        })

    indicators_rows: list[dict[str, Any]] = []
    for i in range(sizes.get("indicators", 0)):
        ticker, ts = _ticker_ts(i)
        indicators_rows.append({
            "ticker": ticker, "ts": ts, "engine_ver": "wan-measure",
            "sma20": 100.0, "sma50": 100.0, "sma200": 100.0,
            "ema12": 100.0, "ema26": 100.0,
            "macd": 0.0, "macd_signal": 0.0, "macd_hist": 0.0,
            "rsi14": 50.0, "stoch_k": 50.0, "stoch_d": 50.0, "roc20": 0.0,
            "atr14": 1.0, "bb_upper": 101.0, "bb_mid": 100.0, "bb_lower": 99.0,
            "realized_vol60": 0.2,
            "vol_ma20": 1000.0, "vol_ratio": 1.0, "obv": 1000 + i,
            # D-07 provenance pair, always set together (adtv20_provenance_complete).
            "adtv20_idr": 1_000_000 + i, "adtv20_source": "MEDIAN_OF_IDX_REPORTED_VALUE",
            "pivot_high": None, "pivot_low": None, "dist_to_sma200_pct": 0.0,
            "high_52w": 110.0, "low_52w": 90.0,
            "source": SYNTHETIC_SOURCE, "as_of": as_of,
        })

    run_log_rows: list[dict[str, Any]] = []
    for i in range(sizes.get("etl_run_log", 0)):
        run_log_rows.append({
            "source": SYNTHETIC_SOURCE, "run_key": f"wan-measure-{i}",
            "status": "OK", "rows_written": 0,
        })

    return {
        "ohlcv": ohlcv_rows,
        "flow": flow_rows,
        "ticker_flags": flags_rows,
        "indicators": indicators_rows,
        "etl_run_log": run_log_rows,
    }


def cleanup(conn: psycopg.Connection[Any]) -> dict[str, int]:
    """Delete every synthetic row this harness could have written, in dependent-first order,
    and return the per-table deleted count. Called from a `finally:` block on every writing
    path -- a leftover synthetic row is a hard failure, never a warning."""
    statements = (
        ("indicators", "DELETE FROM indicators WHERE ticker LIKE 'ZZWAN%'"),
        ("ticker_flags", "DELETE FROM ticker_flags WHERE ticker LIKE 'ZZWAN%'"),
        ("flow", "DELETE FROM flow WHERE ticker LIKE 'ZZWAN%'"),
        ("ohlcv", "DELETE FROM ohlcv WHERE ticker LIKE 'ZZWAN%'"),
        ("etl_run_log", "DELETE FROM etl_run_log WHERE source = 'wan_measure'"),
    )
    deleted: dict[str, int] = {}
    with conn.cursor() as cur:
        for table, sql in statements:
            cur.execute(sql)
            deleted[table] = cur.rowcount
    return deleted


def _count_leftover_synthetic_rows(conn: psycopg.Connection[Any]) -> int:
    sql = (
        "SELECT "
        "(SELECT count(*) FROM ohlcv WHERE ticker LIKE 'ZZWAN%') + "
        "(SELECT count(*) FROM flow WHERE ticker LIKE 'ZZWAN%') + "
        "(SELECT count(*) FROM ticker_flags WHERE ticker LIKE 'ZZWAN%') + "
        "(SELECT count(*) FROM indicators WHERE ticker LIKE 'ZZWAN%') + "
        "(SELECT count(*) FROM etl_run_log WHERE source = 'wan_measure')"
    )
    with conn.cursor() as cur:
        cur.execute(sql)
        row = cur.fetchone()
        return int(row[0]) if row else 0


def _utc_now_iso() -> str:
    return dt.datetime.now(dt.UTC).isoformat()


def _log_row(log_path: Path, row: dict[str, Any]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row) + "\n")
        fh.flush()


_TABLE_ORDER: tuple[str, ...] = ("ohlcv", "flow", "ticker_flags", "indicators", "etl_run_log")
_CONFLICT_KEYS: dict[str, list[str]] = {
    "ohlcv": ["ticker", "ts"],
    "flow": ["ticker", "ts"],
    "ticker_flags": ["ticker", "ts"],
    "indicators": ["ticker", "ts"],
    "etl_run_log": ["source", "run_key"],
}


def run_batch(
    conn: psycopg.Connection[Any],
    batch: dict[str, list[dict[str, Any]]],
    log_path: Path,
    *,
    phase: str,
) -> dict[str, Any]:
    """Write the five tables in a fixed order, ONE `upsert_many` call per table -- its batching
    is already correct and is never re-implemented here (Pitfall 3). Per-table timing is logged
    as a flushed JSONL row so a run interrupted mid-batch still leaves partial evidence."""
    per_table: list[dict[str, Any]] = []
    total_elapsed_s = 0.0
    total_rows = 0

    for table in _TABLE_ORDER:
        rows = batch.get(table, [])
        columns = list(rows[0].keys()) if rows else []
        t0 = time.monotonic()
        n = upsert_many(
            conn,
            table=table,
            columns=columns,
            conflict_key=_CONFLICT_KEYS[table],
            rows=rows,
        )
        elapsed_s = time.monotonic() - t0
        total_elapsed_s += elapsed_s
        total_rows += n
        entry = {"table": table, "rows": n, "elapsed_s": elapsed_s}
        per_table.append(entry)
        _log_row(log_path, {"ts": _utc_now_iso(), "event": "table_write", "phase": phase, **entry})

    return {
        "phase": phase,
        "total_elapsed_s": total_elapsed_s,
        "total_rows": total_rows,
        "per_table": per_table,
    }


def connect_timing(
    dsn: str, log_path: Path | None = None
) -> tuple[float, psycopg.Connection[Any]]:
    """Time a fresh connection plus one `SELECT 1` round trip, isolating Neon's cold-start tax
    (Pitfall 4) from the batch time it takes below. Logs a `connect` JSONL row when `log_path`
    is given -- the newest such row is also what `--cold`'s idle check reads."""
    t0 = time.monotonic()
    conn: psycopg.Connection[Any] = psycopg.connect(dsn, autocommit=True)
    conn.execute("SELECT 1")
    elapsed_s = time.monotonic() - t0
    if log_path is not None:
        _log_row(log_path, {"ts": _utc_now_iso(), "event": "connect", "elapsed_s": elapsed_s})
    return elapsed_s, conn


def verdict(result: dict[str, Any]) -> str:
    """Explicit named criteria, never "it ran". `warm` and `cold` are graded against separate
    budgets; `local` is always a reference measurement (BASELINE), never a gate."""
    phase = result.get("phase")
    total_elapsed_s = float(result.get("total_elapsed_s", 0.0))

    if phase == "warm":
        return "PASS" if total_elapsed_s <= WARM_BUDGET_SECONDS else "FAIL"
    if phase == "cold":
        connect_elapsed_s = float(result.get("connect_elapsed_s", 0.0))
        return "PASS" if total_elapsed_s + connect_elapsed_s <= COLD_BUDGET_SECONDS else "FAIL"
    if phase == "local":
        return "BASELINE"
    return "FAIL"


def _last_neon_activity(log_path: Path) -> dt.datetime | None:
    """The newest `connect` or `table_write` timestamp in the JSONL log -- what `--cold`'s idle
    check reads to decide whether Neon has actually had time to autosuspend."""
    if not log_path.exists():
        return None
    latest: dt.datetime | None = None
    with log_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if row.get("event") in ("connect", "table_write"):
                ts = dt.datetime.fromisoformat(row["ts"])
                if latest is None or ts > latest:
                    latest = ts
    return latest


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="measure_wan_write.py",
        description=(
            "CLOUD-04: measure a representative WAN-write batch against Neon, decomposed into "
            "cold/warm/local numbers against a pre-declared wall-clock budget. 'It completed "
            "once' is explicitly NOT the acceptance criterion."
        ),
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--baseline", action="store_true", help="print the real local baseline only, no writes"
    )
    mode.add_argument(
        "--local", action="store_true", help="time the representative batch against local Postgres"
    )
    mode.add_argument(
        "--warm", action="store_true", help="time the representative batch against Neon, warm"
    )
    mode.add_argument(
        "--cold", action="store_true", help="time the representative batch against Neon, cold"
    )
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG, help="JSONL evidence log path")
    parser.add_argument(
        "--scale", type=float, default=1.0, help="multiply every batch size (sensitivity checks)"
    )
    parser.add_argument(
        "--skip-idle-check",
        action="store_true",
        help="record a knowingly-warm --cold number without checking Neon idle time",
    )
    return parser.parse_args(argv)


def _run_writing_mode(
    *, phase: str, dsn: str, log_path: Path, scale: float, lb: dict[str, Any]
) -> int:
    connect_elapsed_s, conn = connect_timing(dsn, log_path)
    leftover = 0
    try:
        db_counts = db_baseline(conn)
        raw_sizes = batch_sizes(_table_counts_from_sources(db_counts))
        sizes = {table: max(1, round(count * scale)) for table, count in raw_sizes.items()}
        batch = build_batch(sizes)
        result = run_batch(conn, batch, log_path, phase=phase)
        result["connect_elapsed_s"] = connect_elapsed_s
        result_verdict = verdict(result)

        print(f"local_baseline: {lb}")
        print(f"db_baseline: {db_counts}")
        print(
            f"total_elapsed_s={result['total_elapsed_s']:.3f} "
            f"total_rows={result['total_rows']} connect_elapsed_s={connect_elapsed_s:.3f}"
        )
        print(f"VERDICT: {result_verdict}")

        _log_row(log_path, {
            "ts": _utc_now_iso(),
            "event": "summary",
            "phase": phase,
            "verdict": result_verdict,
            "total_elapsed_s": result["total_elapsed_s"],
            "total_rows": result["total_rows"],
            "connect_elapsed_s": connect_elapsed_s,
            "budget_warm_s": WARM_BUDGET_SECONDS,
            "budget_cold_s": COLD_BUDGET_SECONDS,
            "local_median_run_s": lb.get("median_duration_s"),
        })
        exit_code = 0 if result_verdict in ("PASS", "BASELINE") else 1
    finally:
        # Nested try/finally so a mid-batch exception (e.g. a transient network error against
        # Neon) still gets its cleanup + leftover-row diagnostic printed BEFORE the original
        # exception propagates, and so conn.close() runs even if cleanup() itself raises
        # (WR-02) -- an unclosed connection with undeleted ZZWAN*/wan_measure rows and no
        # diagnostic is exactly the "corrupted reconciliation state" this harness exists to
        # avoid against a live production Neon database.
        try:
            deleted = cleanup(conn)
            _log_row(log_path, {"ts": _utc_now_iso(), "event": "cleanup", "deleted": deleted})
            leftover = _count_leftover_synthetic_rows(conn)
            if leftover:
                print(f"FAIL: cleanup left {leftover} synthetic rows behind")
        finally:
            conn.close()

    if leftover:
        return 1
    return exit_code


def main(argv: list[str]) -> int:
    args = _parse_args(argv[1:])
    log_path: Path = args.log

    if args.baseline:
        settings = load_settings()
        local_dsn = resolve_target_dsn("local", settings)
        lb = local_baseline()
        with connect(local_dsn) as conn:
            db_counts = db_baseline(conn)
        print(f"local_baseline: {lb}")
        print(f"db_baseline: {db_counts}")
        _log_row(log_path, {
            "ts": _utc_now_iso(), "event": "baseline", "local": lb, "db": db_counts,
        })
        return 0

    phase = "local" if args.local else ("warm" if args.warm else "cold")

    if phase == "cold" and not args.skip_idle_check:
        last_activity = _last_neon_activity(log_path)
        if last_activity is not None:
            idle_s = (dt.datetime.now(dt.UTC) - last_activity).total_seconds()
            required_s = COLD_IDLE_MINUTES * 60
            if idle_s < required_s:
                print(
                    f"FAIL: last Neon activity was {idle_s:.0f}s ago; a --cold measurement "
                    f"needs >= {required_s:.0f}s idle (Neon Free autosuspends at 5 min). Wait, "
                    "or pass --skip-idle-check to record a knowingly-warm number."
                )
                return 1

    settings = load_settings()
    target = "local" if phase == "local" else "neon"
    dsn = resolve_target_dsn(target, settings)
    lb = local_baseline()

    return _run_writing_mode(phase=phase, dsn=dsn, log_path=log_path, scale=args.scale, lb=lb)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
