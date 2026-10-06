# Phase 20: TA Foundation - Pattern Map

**Mapped:** 2026-10-06
**Files analyzed:** 13 new/modified
**Analogs found:** 13 / 13 (all role-match or better; no greenfield)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `engine/ta/__init__.py` | package | n/a | `engine/compute/__init__.py` | exact |
| `engine/ta/pivots.py` | utility (pure compute) | transform | `engine/compute/indicators.py` (`fractal_pivots`, `compute_from_bars`) | exact |
| `engine/ta/timeframes.py` | utility (pure compute) | transform | `engine/compute/adjust.py` (`AdjustedBar`, Decimal handling) + `indicators.window_52w` (calendar rule) | role-match |
| `engine/ta/store.py` | service (DB writer + accessor + CLI) | CRUD / batch | `engine/compute/indicators.py` (`write_indicators`, CLI `main`) | exact |
| `engine/compute/version.py` (modify) | config | n/a | itself (`RATIO_ENGINE_VER` block) | exact |
| `infra/schema.sql` (modify) | migration/DDL | CRUD | `indicators` table (L192+) | exact |
| `engine/tests/conftest.py` (modify) | test config | n/a | existing TRUNCATE list (L110-112) | exact |
| `engine/tests/walk_forward.py` | test support | transform | none in repo (use RESEARCH Pattern 3) | partial |
| `engine/tests/test_ta_pivots.py` | test | unit + integration + source scan | `test_indicators.py::test_writer_uses_upsert_many_not_raw_sql` | role-match |
| `engine/tests/test_ta_timeframes.py` | test | golden/unit | `test_indicators.py` golden + `test_ca_replay.py` | role-match |
| `engine/tests/test_ta_walk_forward.py` | test | unit | `test_indicators.py` (hermetic, non-integration) | partial |
| `engine/tests/test_ta_engine_ver.py` | test | snapshot | `test_indicators.py` L889-1015 | exact |
| `engine/tests/fixtures/ta/*.json` + capture script | fixture | file-I/O | `fixtures/indicators_bbca_2024_01.json`, `test_capture_phase3_fixtures.py`, `fixtures/ca_replay/*.json` | exact |

## Pattern Assignments

### `engine/ta/pivots.py` (pure compute, transform)

**Analog:** `engine/compute/indicators.py`

**Imports / module style** (L19-40): `from __future__ import annotations`, a module docstring stating invariants, `AdjustedBar` from `engine.compute.adjust`, `numpy as np`. Do NOT edit `fractal_pivots`; import and call it.

**Reuse as-is** (`fractal_pivots`, L150-172). The loop is `range(k, n - k)`, so `i + k < n` always holds; this is what guarantees `bars[i+k]` exists for `confirmed_date`:
```python
def fractal_pivots(high: np.ndarray, low: np.ndarray, k: int = FRACTAL_K) -> tuple[np.ndarray, np.ndarray]:
    n = len(high)
    pivot_high = np.full(n, np.nan, dtype=np.float64)
    ...
    for i in range(k, n - k):
        left_high, right_high = high[i - k : i], high[i + 1 : i + k + 1]
        if high[i] > left_high.max() and high[i] > right_high.max():
            pivot_high[i] = high[i]
```
Convert Decimal highs/lows to float64 for the call (the module already accepts this float boundary), but take the stored `price` from the Decimal bar field (`bars[i].high`/`.low`), not from the float array. Use the frozen-dataclass style of `AdjustedBar` (adjust.py L315-324) for `Pivot` so instances are hashable for the harness set comparisons.

### `engine/ta/timeframes.py` (pure compute, transform)

**Analog:** `engine/compute/adjust.py` (types) and `indicators.window_52w` (calendar-driven, not hard-coded).

**Bar type to reuse** (adjust.py L315-324):
```python
@dataclass(frozen=True)
class AdjustedBar:
    ts: dt.date; open: Decimal; high: Decimal; low: Decimal; close: Decimal
    volume: int; value: int  # RAW -- never adjusted; adj_factor: Decimal
```
Emit `AdjustedBar` for weekly/monthly (ts = period's last trading day; `adj_factor` = last bar's factor; value summed raw as `int`). Aggregate in Decimal, never float. No pandas `resample`. Group by `ts.isocalendar()[:2]` (year from isocalendar, not `ts.year`) and `(ts.year, ts.month)`. Closed-period rule is the RESEARCH Pattern 2 rule (last Mon-Fri weekday of the period `<= as_of`), NOT `max(trading_days in period)` (Pitfall 1).

**Calendar oracle:** `trading_days` view (`infra/schema.sql` L50-52, `SELECT ts FROM index_daily WHERE index_code='COMPOSITE'`); in Python use `engine.etl.calendar` (imported in indicators.py L38 as `from engine.etl import calendar, db`). Keep `timeframes.py` pure by passing `trading_days: Sequence[dt.date]` as an argument, exactly like `compute_from_bars(bars, ticker=, trading_days=, as_of=)`.

### `engine/ta/store.py` (service, batch CRUD + CLI)

**Analog:** `engine/compute/indicators.py` `write_indicators` (L408-429) and `main` (L437-554).

**Writer pattern** (L422-429), the only SQL write path; no raw `INSERT INTO` in the module (a test asserts this):
```python
rows = compute_indicators(conn, ticker=ticker, start=start, end=end, as_of=as_of)
return db.upsert_many(
    conn, table="indicators", columns=list(INDICATOR_COLUMNS),
    conflict_key=("ticker", "ts"), rows=rows,
)
```
Adapt: `table="ta_pivots"`, `conflict_key=("ticker","timeframe","formation_date","kind")`. `upsert_many` (engine/etl/db.py L67-107) validates identifiers, binds values, returns 0 for empty rows. Upsert alone leaves ghost rows (Pitfall 3): additionally `DELETE FROM ta_pivots WHERE ticker=%s AND timeframe=%s AND (formation_date, kind) NOT IN (...)` (or delete-then-upsert) in one transaction. This `DELETE` is the one hand-written write; scope the "no INSERT INTO" source test to `INSERT INTO` only.

**Data read:** `adjusted_bars(conn, ticker=, start=, end=)` (adjust.py L327-377); it raises `AdjustmentError` on NULL `adj_factor`; let it propagate.

**Accessor** (only reader; `as_of` required keyword, no default): see RESEARCH "Accessor" excerpt; bound params, validate `timeframe` against `{'daily','weekly','monthly'}` before querying.

**CLI pattern** (indicators.py L437-554): `argparse` with `prog="python -m engine.ta.store"`, `--tickers` (default `load_tracked_universe().codes()` from `engine.schema.tracked_universe`), `--dry-run`, `--dsn`; `with db.connect(args.dsn) as conn:`; per-ticker try/except printing `f"{ticker}: ERROR {exc}"`, `had_error` flag, `return 1 if had_error else 0`; `if __name__ == "__main__": raise SystemExit(main(sys.argv))`. Print line should include `ta_engine_ver=`.

### `engine/compute/version.py` (modify)

**Analog:** the `RATIO_ENGINE_VER` block (L34-62). Append a third block with the same shape: a comment explaining why it is a separate string (TA has its own snapshots; coupling to ENGINE_VER would force reflexive re-snapshots), semver meaning (major = confirmation/timeframe semantics, minor = output added/removed, patch = numeric correction), the 3-step change recipe, and an explicit rule that an ENGINE_VER bump requires a conscious TA decision (Pitfall 4). Then `TA_ENGINE_VER = "1.0.0"`. Keep `from __future__ import annotations` at top; the file has no imports besides that.

### `infra/schema.sql` (modify)

**Analog:** `indicators` (L192-...). Conventions to copy: `CREATE TABLE IF NOT EXISTS`, version column `NOT NULL` with no default and an explanatory comment (L195-197), `source`/`as_of`/`ingested_at TIMESTAMPTZ NOT NULL DEFAULT now()` bookkeeping, composite PK. Use the DDL in RESEARCH "ta_pivots DDL", renaming the write-bookkeeping column to `computed_as_of` to avoid confusion with the accessor's `as_of`. If `engine/schema/indicator.py` defines column tuples, create a sibling `engine/schema/ta_pivot.py`-style constant only if the planner wants a column-list single source; otherwise define the column tuple in `store.py`. Check `engine/tests/test_schema_sql.py` for expected-table assertions that may need `ta_pivots` added.

### `engine/tests/conftest.py` (modify)

Add `ta_pivots` to the TRUNCATE list at L110-112:
```python
"TRUNCATE ohlcv, flow, index_daily, ticker_flags, announcements, corporate_actions, "
"financials, ownership, macro, etl_run_log, price_reconciliation, indicators, "
"trigger_runs, triggers, risk_verdicts, manual_kpis"
```

### `engine/tests/test_ta_engine_ver.py` (snapshot gate)

**Analog:** `engine/tests/test_indicators.py` L889-1015. Copy verbatim in structure:
- `_load_golden_fixture()` (L860-878): JSON with `bars` (ts, open, high, low, close as Decimal strings, volume, value, adj_factor), `trading_days`, `as_of`; builds `AdjustedBar`s. Reuse the loader approach for the `fixtures/ta/` files.
- Payload snapshot `assert window == snapshot` plus `assert all(row["engine_ver"] == ENGINE_VER ...)`; here use `ta_engine_ver == TA_ENGINE_VER`.
- Version snapshot: `assert TA_ENGINE_VER == snapshot` (or the dict `{"ta_engine_ver": ..., "engine_ver": ENGINE_VER}` per RESEARCH Pattern 4, to couple to adjust.py).
- Tamper test `test_formula_change_without_version_bump_is_caught` (L976-1001): `assert tampered != window; assert window == snapshot; assert tampered != snapshot`. NEVER run with `--snapshot-update`; the `.ambr` holds exactly one entry for it. Copy the docstring caveat.
- Guard `test_golden_tests_are_not_integration_marked` (L1003-1015):
```python
source = Path(__file__).read_text(encoding="utf-8")
for name in (...):
    index = source.index(f"def {name}(")
    preceding = source[:index].rsplit("\n\n", 1)[-1]
    assert "mark.integration" not in preceding, f"{name} must run in CI"
```
Snapshots land in `engine/tests/__snapshots__/`.

### `engine/tests/test_ta_pivots.py` (unit + integration + source scan)

**Analog:** `test_indicators.py::test_writer_uses_upsert_many_not_raw_sql` (L668-671):
```python
module_source = inspect.getsource(indicators)
assert "INSERT INTO" not in module_source
assert "db.upsert_many" in inspect.getsource(indicators.write_indicators)
```
D-03 scan: walk `engine/**/*.py` excluding `engine/tests/`, allowlist `engine/ta/store.py`, `engine/ta/pivots.py`; fail on `formation_date` or `FROM ta_pivots`; include a self-test that the scanner flags a synthetic offending string. Integration tests use `@pytest.mark.integration` with the `pg_conn` fixture and `_seed_full_ticker`-style helpers (test_indicators.py L665-690); DB tests skip when `IDX_POSTGRES_TEST_DSN` unset. Add ghost-removal and stale-price-after-adj_factor-change tests (Pitfall 3).

### `engine/tests/test_ta_timeframes.py` and replay extension

**Analog:** `test_indicators.py` hermetic golden style; `engine/tests/test_ca_replay.py` plus `fixtures/ca_replay/bbri_2021_09_08.json` and `pani_2022_08_09.json` for the Pitfall 6 gate (run these through `to_weekly`/`to_monthly`, assert raw value sum preserved and no -92% step). Read `test_ca_replay.py` for the fixture loader before writing; it was not excerpted here.

### `engine/tests/walk_forward.py` + `test_ta_walk_forward.py`

No in-repo analog for a harness or mutant test; use RESEARCH Pattern 3 (`assert_walk_forward(pivot_fn, bars, as_of_dates, timeframe_fn)`) and `pytest.raises(AssertionError)` for each mutant plus a positive control. Follow the hermetic, non-integration discipline and the "not integration-marked" guard from `test_indicators.py` L1003-1015.

### `engine/tests/fixtures/ta/*.json` and capture script

**Analogs:** `fixtures/indicators_bbca_2024_01.json` (shape above), `test_capture_phase3_fixtures.py` (one-off DB export script, live DSN `IDX_POSTGRES_DSN`). Cap each file under 1 MiB (`engine/checks/repo_hygiene.py` `MAX_BYTES`, per RESEARCH Pitfall 7); store compact arrays, split per ticker if needed. Fixture capture requires live DB credentials (human step).

## Shared Patterns

### Version stamp on every persisted row
**Source:** `engine/compute/indicators.py` (`engine_ver` column, ENGINE_VER import L37) and `engine/compute/version.py`. Every `ta_pivots` row carries `ta_engine_ver = TA_ENGINE_VER`; column NOT NULL, no default.

### Writes only via `db.upsert_many`
**Source:** `engine/etl/db.py` L67-107. Identifiers regex-validated; values bound. Apply to `store.py`.

### Float boundary and Decimal storage
**Source:** `indicators.py` docstring L3-9 and adjust.py `PRICE_QUANT`/`ROUND_HALF_EVEN`. Detect in float (numpy), store/aggregate in Decimal.

### Hermetic golden tests, CI-bearing
No database, committed fixtures, never `@pytest.mark.integration` (test_indicators.py L1003-1015).

### CLI shape
`argparse` + `db.connect` + per-ticker error isolation (indicators.py L437-554).

### Quality gates
ruff line length 100, strict mypy on `engine/`, `from __future__ import annotations` in each module (matches existing files).

## No Analog Found

| File | Role | Reason |
|---|---|---|
| `engine/tests/walk_forward.py` | test harness | No existing as-of/mutant harness; build from RESEARCH Pattern 3 |
| Mutant tests (`leaky_right_window`, `no_confirm_filter`, `partial_week_included`) | test | No prior mutation-style tests in repo |
| Weekly/monthly aggregation | utility | No existing resampling code; pure Python per RESEARCH Pattern 2 |

## Open items for the planner

- Confirm A1 (refine D-06 closure wording) and Pitfall 2 holiday-week candidates against `trading_days` before fixtures.
- Decide whether pipeline wiring for `write_ta_pivots` is in-phase (default: CLI only, wiring in Phase 21).
- Check `engine/tests/test_schema_sql.py` for table-list assertions affected by the new table.

## Metadata

**Analog search scope:** `engine/compute`, `engine/etl/db.py`, `engine/tests`, `infra/schema.sql`
**Files read:** version.py, indicators.py (L1-40, 140-180, 406-554), adjust.py (L300-377), db.py (L67-107), test_indicators.py (L660-690, 860-1015), conftest.py (L105-113), schema.sql (L45-62, 190-225)
**Pattern extraction date:** 2026-10-06
