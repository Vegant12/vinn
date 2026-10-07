# Phase 21: TA Tier 1 - Market Structure & Levels - Pattern Map

**Mapped:** 2026-10-07
**Files analyzed:** 22 new/modified
**Analogs found:** 21 / 22 (one partial: generated 64-combination label test has no direct analog)

No CONTEXT.md. File list is taken from 21-RESEARCH.md "Recommended Project Structure", Wave 0 Gaps and Pattern 8.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `engine/ta/params.py` | config | transform (constants) | `engine/triggers/thresholds.py` | exact (Decimal-only constants + bump discipline) |
| `engine/ta/rules.py` | config/registry | transform | `engine/triggers/ruleset_lock.json` + `engine/checks/ruleset_lock.py` | role-match |
| `engine/ta/indicators.py` | utility | transform (talib boundary) | `engine/compute/indicators.py::compute_from_bars` | exact |
| `engine/ta/structure.py` | service (pure) | transform / replay | `engine/ta/pivots.py` | exact (same package, same types) |
| `engine/ta/levels.py` | service (pure) | transform | `engine/ta/pivots.py` + `indicators.window_52w_bounds` | role-match |
| `engine/ta/breakouts.py` | service (pure) | transform / replay | `engine/ta/pivots.py` | role-match |
| `engine/ta/alignment.py` | service (pure) | transform | `engine/ta/pivots.py` (pure style) | partial |
| `engine/ta/evidence.py` | service + CLI shell | request-response | `engine/ta/store.py` (`compute_ta_pivots`, `main`) | exact |
| `engine/ta/types.py` (modify: Zone, swings, events) | model | n/a | `engine/ta/types.py` itself | exact |
| `engine/ta/pivots.py` (modify: optional `swing_order`) | utility | transform | itself | exact |
| `engine/compute/version.py` (bump 1.1.0) | config | n/a | itself lines 60-90 | exact |
| `scripts/daily_engine.py` (add `ta_pivots` step) | pipeline step | batch | `_data_step_adjust` / `_data_step_indicators` | exact |
| `policy/ta-structure.md` | policy doc | n/a | `policy/report-conventions.md`, `policy/conviction-scale.md` | role-match |
| `engine/tests/walk_forward.py` (extend) | test harness | transform | itself | exact |
| `engine/tests/ta_fixtures.py` (synthetic builders) | test util | transform | itself (`_synthetic` in test_ta_walk_forward.py) | exact |
| `engine/tests/test_ta_structure.py` | test | transform | `engine/tests/test_ta_pivots.py` | exact |
| `engine/tests/test_ta_levels.py` | test | transform | `engine/tests/test_ta_pivots.py` | role-match |
| `engine/tests/test_ta_breakouts.py` | test | transform | `engine/tests/test_ta_pivots.py` | role-match |
| `engine/tests/test_ta_alignment.py` | test | transform | `engine/tests/test_ta_timeframes.py` | partial |
| `engine/tests/test_ta_policy_parity.py` | test | file-I/O | `engine/tests/test_ruleset_ver.py` + `test_policy_docs.py` | role-match |
| `engine/tests/test_ta_tier1_walk_forward.py` | test | transform | `engine/tests/test_ta_walk_forward.py` | exact |
| `engine/tests/test_ta_engine_ver.py` (extend payload) + `test_ta_pivots.py` allowlist (maybe) + `test_daily_pipeline_steps.py` (extend) | test | snapshot | themselves | exact |

## Pattern Assignments

### `engine/ta/params.py` (config, constants)

**Analog:** `engine/triggers/thresholds.py` (docstring lines 1-20, `from decimal import Decimal`, every constant `Decimal`).

**Header discipline to copy:** module docstring states "only file holding tunables; any edit requires version bump in the same commit"; every constant is `Decimal` (never float); each constant has a comment on its provenance. Use `Final`. For `params.py` the bump target is `TA_ENGINE_VER` (not `TRIGGER_RULESET_VER`). Example shape:
```python
from __future__ import annotations
from decimal import Decimal
from typing import Final

EQUAL_TOL_ATR: Final = Decimal("0.10")
CLUSTER_WIDTH_ATR: Final = Decimal("0.75")
FOLLOW_THROUGH_BARS: Final = 3   # int, not Decimal; it is a bar count
MIN_SWINGS_PER_KIND: Final = 2
```
Decide whether params are covered by the TA payload snapshot (RESEARCH Pitfall 8) or a digest lock like `ruleset_lock.json`. Simplest: payload snapshot (below) already moves when params change output; parity test (policy table == params) is the extra guard.

---

### `engine/ta/rules.py` (registry)

**Analog:** `engine/triggers/ruleset_lock.json` structure + `engine/checks/ruleset_lock.py` (`thresholds_digest`, `verify_current`, driven by `engine/tests/test_ruleset_ver.py`). Copy the idea (code-side registry verified against a committed artifact by test), not the append-only lock; the RESEARCH design uses `RULES: dict[str, str]` parity-checked against `policy/ta-structure.md`.

---

### `engine/ta/indicators.py` (tf-generic ATR14 / SMA / vol_ratio)

**Analog:** `engine/compute/indicators.py` lines 31-33 (imports), 41-45 (`talib` typing quirk), 287, 295-298.

**Imports:**
```python
import numpy as np
import talib  # type: ignore[import-untyped]
```
**Core (same calls, same windows; copy exactly):**
```python
atr14 = talib.ATR(prices.high, prices.low, close, timeperiod=14)   # line 287
vol_ma20 = talib.SMA(volume, timeperiod=20)                        # line 295
with np.errstate(divide="ignore", invalid="ignore"):
    vol_ratio = np.where(vol_ma20 > 0, volume / vol_ma20, np.nan)  # lines 296-297
```
**Float boundary (from `engine/ta/pivots.py` lines 40-41):** build `np.array([float(b.high) for b in bars], dtype=np.float64)`; prices that are emitted come from Decimal bar fields, never from the float array. NaN -> `None`; never shorten windows (precedent `window_52w_bounds`, `engine/compute/indicators.py` 210-245, returns `None` on partial coverage). Do NOT edit `compute_from_bars` (moves `ENGINE_VER`). 52-week bounds reuse `window_52w_bounds(ts, trading_days, bar_dates)` returning `(lo, hi)` row bounds.

---

### `engine/ta/structure.py`, `levels.py`, `breakouts.py`, `alignment.py` (pure compute)

**Analog:** `engine/ta/pivots.py`

**Module header + imports (lines 1-28):** docstring citing requirement ID and decision, `from __future__ import annotations`, `Sequence`/`Iterable` from `collections.abc`, imports from `engine.ta.types` and `engine.ta.timeframes`.

**Input guards (lines 31-37):** pure function validates single timeframe and strictly increasing `ts` before doing any work:
```python
if any(b.timeframe != timeframe for b in bars):
    raise ValueError("detect_pivots requires bars of a single timeframe")
if any(a.ts >= b.ts for a, b in zip(bars, bars[1:], strict=False)):
    raise ValueError("detect_pivots requires strictly increasing ts")
```
**Deterministic ordering (line 57):** always sort with a total-order key: `sorted(out, key=lambda p: (p.formation_date, p.kind))`.

**As-of gating (lines 60-62), copy for BOS/CHoCH replay and level gating:**
```python
def confirmed_as_of(pivots, as_of):
    return [p for p in pivots if p.confirmed_date <= as_of]
```
For the replay in Pattern 2 use strict `p.confirmed_date < bar.closed_on` per bar (not `<=`), with bars from `to_timeframe(..., as_of=...)` which already excludes unclosed periods.

**Frozen value types:** `engine/ta/types.py` lines 31-58: `@dataclass(frozen=True)`, `Decimal` prices, `Literal` enums with a `Final` tuple twin (`TIMEFRAMES`, `PIVOT_KINDS`). Zone/Swing/Event dataclasses go here (or alongside) with the same conventions. Zone must have no `price` field, only `price_low`/`price_high`.

**D-03 formation_date constraint:** `engine/tests/test_ta_pivots.py` lines 163-168 scan: `FORMATION_DATE_ALLOWLIST = frozenset({"engine/ta/types.py", "engine/ta/pivots.py", "engine/ta/store.py"})`. A module reading `.formation_date` outside this set fails `test_formation_date_only_in_allowlist`. Preferred: add `swing_order(pivots)` to `engine/ta/pivots.py` and have structure/levels consume it (no allowlist edit). If structure.py must read it, add the path to the allowlist in the same commit with a comment (the file's own comment at line 161-163 anticipates this). Also the dataclass fields containing the word (e.g. `level_formation_date` in the event payload) trigger the regex `\bformation_date\b`? Note `level_formation_date` does NOT match `\bformation_date\b` (underscore is a word char), so that field name is safe; a bare `formation_date` attribute is not.

**Higher-timeframe bars:** consume `to_timeframe(bars, timeframe=..., as_of=..., trading_days=...)` (`engine/ta/timeframes.py` 81-131). It filters `ts <= as_of`, drops open periods and the leading partial period. Never write a resampler.

---

### `engine/ta/evidence.py` (I/O shell + pure function + CLI)

**Analog:** `engine/ta/store.py`

**Imports (lines 11-34):** `argparse, datetime as dt, os, re, sys`, `psycopg`, `adjusted_bars`, `calendar, db`, `load_tracked_universe`, `TA_ENGINE_VER`.

**Validators to reuse, do not duplicate (lines 36-55):** `_validate_ticker` (`^[A-Z]{4}$`), `_validate_timeframe`, `_validate_as_of` (rejects `datetime`). Import them from `engine.ta.store` (or promote to a shared helper) rather than reimplementing.

**I/O shell pattern (lines 58-80):**
```python
def _oracle_days(conn, as_of):
    lo, hi = calendar.loaded_range(conn)
    end = min(as_of, hi)
    return [] if end < lo else calendar.trading_days_between(conn, lo, end)

def compute_ta_pivots(conn, *, ticker, as_of):
    _validate_ticker(ticker); _validate_as_of(as_of)
    row = conn.execute("SELECT min(ts) FROM ohlcv WHERE ticker = %(ticker)s AND ts <= %(as_of)s", {...}).fetchone()
    if row is None or row[0] is None:
        return {tf: [] for tf in TIMEFRAMES}
    bars = adjusted_bars(conn, ticker=ticker, start=cast(dt.date, row[0]), end=as_of)
```
Mirror as `compute_ta_evidence_for(conn, ticker, as_of)` calling the pure `compute_ta_evidence(bars, trading_days, as_of, pivots=None)`; live path may read pivots via `pivots_as_of` (store.py 101-123, `as_of` keyword-only, filters `confirmed_date` only), tests use `confirmed_as_of`. Bound params only (`%(name)s`).

**CLI (lines 135-191):** `_parse_args` with `prog="python -m ..."`, `--tickers` (default `load_tracked_universe().codes()`), `--as-of`, `--dsn` default `os.environ.get("IDX_POSTGRES_DSN")`; per-ticker `try/except Exception  # noqa: BLE001` so one ticker cannot abort the rest; `return 1 if had_error else 0`; `if __name__ == "__main__": raise SystemExit(main(sys.argv))`. For evidence, print JSON (convert Decimal/date explicitly).

---

### `scripts/daily_engine.py` (new `ta_pivots` DATA step)

**Analog:** `_data_step_indicators` (lines 242-264) and `_data_step_adjust` (~lines 210-240) in the same file.

**Core pattern to copy:**
```python
def _data_step_indicators(ctx: DataStepContext) -> object:
    written = 0
    failed: list[str] = []
    with run_log.run(
        ctx.conn, source=INDICATORS_SOURCE, run_key=ctx.day.isoformat(), skip_if_done=False
    ) as handle:
        for ticker in ctx.tickers:
            try:
                written += indicators.write_indicators(ctx.conn, ticker=ticker, start=ctx.day, end=ctx.day, as_of=ctx.as_of)
            except Exception as exc:  # noqa: BLE001 -- one bad ticker must not abort the rest
                failed.append(f"{ticker}: {type(exc).__name__}: {exc}")
        handle.rows_written = written
        if failed:
            handle.status = "PARTIAL"
            handle.detail = {"failed": failed}
    return {"source": INDICATORS_SOURCE, "rows_written": written, "failed": tuple(failed)}
```
New step calls `engine.ta.store.write_ta_pivots(ctx.conn, ticker=ticker, as_of=ctx.as_of)` (sum the returned per-timeframe counts). Add a `TA_PIVOTS_SOURCE` constant next to `INDICATORS_SOURCE` (line ~133) and check `FEED_TO_NAMESPACES` / `engine/brief/load.py _SOURCE_MATCHERS` expectations (comment at line 131 shows adjust was added there in 11-02). Register after `("indicators", ...)` in `DATA_STEPS` (lines 276-282); keep the ORDER IS LOAD-BEARING comment updated.

**Test to extend:** `engine/tests/test_daily_pipeline_steps.py` lines 184-197 `test_data_steps_exact_order` hard-codes the list; append `"ta_pivots"`; add an ordering assertion in the style of `test_adjust_precedes_indicators` (lines 199-204). Also run `engine/tests/test_daily_engine.py` (same module-loader idiom, lines 20-40).

---

### `engine/compute/version.py` (bump to 1.1.0)

Edit line 90: `TA_ENGINE_VER = "1.0.0"` -> `"1.1.0"` (rule at lines 62-90: minor = TA output added). Required companion steps from the file comment: `uv run pytest engine/tests/test_ta_engine_ver.py --snapshot-update`, then delete any `test_ta_change_without_version_bump_is_caught.1` entry in the `.ambr`. All in one commit.

---

### `engine/tests/test_ta_engine_ver.py` (extend payload)

**Analog:** itself, `_ta_payload()` lines 35-53 and `test_ta_payload_snapshot` 56-62.

Extend the returned dict with a `"tier1"` key: `asdict(compute_ta_evidence(...))` for BBCA from `load_replay_bars("BBCA")` / `load_replay_trading_days()` (the existing loader calls at lines 37-38). Keep `test_ta_change_without_version_bump_is_caught` (lines 76-94) working: it indexes `tampered["pivots"]["daily"][0]["price"]`, so do not restructure `pivots`. Dataclass Decimal/date values already snapshot fine in this file.

---

### `policy/ta-structure.md` (policy doc)

**Analog:** `policy/report-conventions.md` and `policy/conviction-scale.md` (human doc in git); heading assertions style is in `engine/tests/test_policy_docs.py` lines 1-40 (`REPO_ROOT = Path(__file__).resolve().parents[2]`, `_read`). Content: stable rule IDs (`STRUCT-01`, `BOS-01`, `CHOCH-01`, `ZONE-01..`, `BRK-01..`, `MTF-01..`) plus a fenced `name | value` parameter table. Phase 25 adds it to `PolicyName` Literal and `_POLICY_PATHS` in `mcp_servers/idx_journal/tools/reads.py` (lines 65-77); do NOT edit reads.py in Phase 21.

---

### `engine/tests/walk_forward.py` (extend)

**Analog:** itself. Add alongside the existing API (keep it unchanged).

**Conventions to copy:**
- Type aliases `BarFn`/`PivotFn` lines 19-21 -> add `EventFn`, `EvidenceFn = Callable[[Sequence[AdjustedBar], dt.date, Sequence[dt.date]], T]`.
- Violation class `WalkForwardViolation(AssertionError)` line 24; return a frozen `WalkForwardReport`-style dataclass.
- `truncate(bars, trading_days, as_of)` lines 43-46 and `walk_forward_dates(bars, last_n=250)` lines 39-40.
- Existing structure (lines 84-110) to mirror for `assert_events_walk_forward`:
```python
last = bars[-1].ts
fb, ftd = truncate(bars, trading_days, last)
full = set(pivot_fn(fb, last, ftd))
for d in dates:
    tb, td = truncate(bars, trading_days, d)
    got = set(pivot_fn(tb, d, td))
    expected = {p for p in full if p.confirmed_date <= d}
    if got != expected: raise WalkForwardViolation(...)
```
For events use `known_on(e) <= d` in place of `confirmed_date`. `assert_future_invariant`: per RESEARCH Code Example; note `truncate()` filters `ts <= as_of`, so for the poisoned run pass the full oracle and `tb + perturbed_future` with `as_of=d`. Events must be frozen/hashable (or compared as lists) so set comparison works.

---

### `engine/tests/test_ta_tier1_walk_forward.py` (mutants + real fixtures)

**Analog:** `engine/tests/test_ta_walk_forward.py` (exact).

- Imports and fixtures: lines 9-45 (`@cache _replay(ticker)`, `TICKERS = ("BBCA","BBRI","CBDK")`, `HIGHER`).
- Positive-control parametrization: `@pytest.mark.parametrize("timeframe", TIMEFRAMES)` + `@pytest.mark.parametrize("ticker", TICKERS)` (lines 77-83).
- Mutant pattern (lines 142-172 build leaky fns, 213-221 assert): first assert the real fn passes, then
```python
with pytest.raises(WalkForwardViolation):
    assert_pivots_walk_forward(_leaky_right_window_pivot_fn(tf), bars, oracle, dates)
```
Build the five new mutants (unconfirmed pivots via formation-date keying, post-as_of zone member, follow-through peek, in-progress week as closed, confirming-bar BOS) as small wrappers around the real fns, modeled on `_instant_confirmation_pivot_fn` (lines 175-185: `dataclasses.replace(p, confirmed_date=p.formation_date)`) and `_oracle_last_day_closes_period_bar_fn` (lines 192-205).
- Synthetic known-answer builder: `_synthetic()` lines 49-67 (flat OHLC bars on a weekday calendar with `AdjustedBar(..., adj_factor=Decimal(1))`); lift into `ta_fixtures.py` as a parametrized zigzag/breakout builder.
- Deep fixtures: `test_walk_forward_deep_fixture` lines 321-331 via `deep_fixture_paths()` / `load_deep_fixture(path)`.
- Required guard (copy verbatim, lines 244-251): `test_walk_forward_tests_are_not_integration_marked`; CI must run these.
- Runtime: decimate weekly/monthly date lists if slow (A11); measure in Wave 0.

---

### `engine/tests/ta_fixtures.py` (add synthetic builders)

**Analog:** itself. Hermetic loaders route raw rows through the REAL `adjust.adjusted_bars` via `_FixtureConn` (lines 28-53); never reimplement adjustment. Add builders (zigzag with known swings, breakout with controllable volume/distance, flat/illiquid `high == low` and zero volume, staircase) returning `tuple[list[AdjustedBar], list[dt.date]]` like `load_bbca_2022_2023` (lines 88-104). Reuse `RawRow` + `bars_from_raw_rows` for adj-factor cases.

---

### Unit test files (`test_ta_structure/levels/breakouts/alignment.py`)

**Analog:** `engine/tests/test_ta_pivots.py` (imports `D = dt.date.fromisoformat`-style helpers, synthetic series with known answers, `inspect`-based API-shape tests at lines ~150-157, parametrized edge cases). Copy:
- API-shape guard style: `assert list(inspect.signature(detect_pivots).parameters) == ["bars"]` (use to assert zone functions expose no tunable params outside `params.py`).
- Row/dataclass invariant asserts (lines 140-147).
- Source-scan style (lines 170-195) for any "no float in emitted prices" or "no formation_date outside allowlist" checks.
- Alignment: generate all 64 triples with `itertools.product` (precedent `itertools` import in `test_policy_docs.py` line 9) and assert each maps to exactly one label. Partial analog only: no existing exhaustive-table test.

---

### `engine/tests/test_ta_policy_parity.py`

**Analog:** `engine/tests/test_ruleset_ver.py` (lines 1-60: lock-matches-live test, "perturb constant without bump is caught" via `monkeypatch.setattr(thresholds_module, "MOVE_SIGMA_MULTIPLE", ...)`, no-op bump caught) and `engine/tests/test_policy_docs.py` (repo-root file reads, regex over markdown). Implement: parse fenced param table + rule IDs from `policy/ta-structure.md`; assert equals `engine.ta.params` / `engine.ta.rules.RULES`; test-coverage scan of `engine/tests/test_ta_*.py` for each rule ID (docstring or marker). If using `@pytest.mark.rule(...)`, `pyproject.toml` has `addopts = "-q --strict-markers"` (line 67) so the marker MUST be registered in the `markers = [...]` list (line 68) or collection fails. A docstring scan avoids that edit.

---

## Shared Patterns

### As-of discipline (all new pure modules)
**Source:** `engine/ta/pivots.py` lines 60-73; `engine/ta/store.py` `pivots_as_of` lines 101-123.
Availability = `confirmed_date` only; bars from `to_timeframe(..., as_of=...)`; as_of is a `dt.date` (reject `datetime`, `_validate_as_of` store.py 52-55).

### Decimal at the boundary
**Source:** `engine/ta/pivots.py` lines 40-41, 44-48; `engine/ta/types.py` line 6.
Detect/cluster in Decimal where exactness matters (cluster edges, zone ranges, distances); floats only inside numpy/talib, never emitted.

### Version gate
**Source:** `engine/compute/version.py` 60-90 and `engine/tests/test_ta_engine_ver.py`.
Any rule/param/output change: bump `TA_ENGINE_VER`, regenerate both snapshots, delete the `.1` tamper entry, same commit.

### Per-item failure isolation
**Source:** `engine/ta/store.py` lines 184-186 and `scripts/daily_engine.py` 247-263 (`except Exception  # noqa: BLE001`, accumulate `failed`, PARTIAL status).

### Hermetic real-fixture tests (no DB, not integration-marked)
**Source:** `engine/tests/ta_fixtures.py` loaders; `test_ta_walk_forward.py` 244-251 marker guard; `test_ta_engine_ver.py` 97-107.

### Output carries no advice language
New banned-terms test over the evidence schema: precedent `policy/lessons_banned_terms.yml` + `engine/tests/test_lessons_policy.py` (not read in detail; planner should check its loader before reusing).

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| Exhaustive 64-combination alignment-label test | test | generated table | No existing exhaustive decision-table test; use `itertools.product` per RESEARCH Pattern 5 |
| `assert_future_invariant` (future-perturbation harness mode) | test harness | transform | Existing harness only truncates; RESEARCH Code Example is the template |
| Sorted-gap (anchor-to-min) clustering | utility | transform | No clustering code in repo; RESEARCH "Gap clustering" snippet is the reference |

## Notes for the planner

- `ta_pivots` is read only via `engine/ta/store.py` (`test_ta_pivots_table_read_only_in_store`, `TA_PIVOTS_TABLE_ALLOWLIST`). New evidence code must call `pivots_as_of`, never `SELECT ... FROM ta_pivots`.
- No `engine/ta/__init__.py` changes needed beyond re-exports (file is 5 lines).
- `FRACTAL_K = 2` is imported from `engine.compute.indicators`, and `detect_pivots` signature is pinned to `["bars"]` by `test_k_fixed_and_no_reimplementation`; do not add parameters to it.
- After the 1.1.0 bump, live `ta_pivots` rows (BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA) carry a stale stamp; re-run `python -m engine.ta.store` as an operator step (RESEARCH Open Question 5).

## Metadata

**Analog search scope:** `engine/ta/`, `engine/compute/`, `engine/triggers/`, `engine/tests/` (ta_*, walk_forward, ruleset, policy), `scripts/daily_engine.py`, `policy/`, `mcp_servers/idx_journal/tools/reads.py`
**Files read in detail:** 11 (pivots, types, store, timeframes (partial), indicators (partial), walk_forward, ta_fixtures, test_ta_engine_ver, test_ta_walk_forward, test_ta_pivots (partial), daily_engine (partial))
**Pattern extraction date:** 2026-10-07
