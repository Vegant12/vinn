# Phase 4: Adjusted Series, Indicators & Grading Primitives - Pattern Map

**Mapped:** 2026-08-17
**Files analyzed:** 17 (7 new production, 3 modified production, 6 new tests, 1 modified test)
**Analogs found:** 15 / 17

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|--------------------|------|-----------|-----------------|----------------|
| `engine/compute/__init__.py` | package init | — | `engine/etl/__init__.py` | exact |
| `engine/compute/adjust.py` | service (compute) | transform (batch, DB-read + pure arithmetic) | `engine/etl/reconcile.py` | role-match (compute-not-ETL, but identical Decimal/pure-function/DB-read shape) |
| `engine/compute/indicators.py` | service (compute) | batch (DB-read, compute, `db.upsert_many` write) | `engine/etl/ohlcv_flow.py` | role-match (fetch→transform→upsert shape, minus network fetch) |
| `engine/compute/lot_tick.py` | utility | transform (pure lookup table) | `engine/etl/auto_rejection.py` (`tier_for_price`/`classify_limit_hit`) | exact (same band-lookup shape, explicitly noted in RESEARCH) |
| `engine/compute/grader.py` | service (compute) | request-response (pure function, single call) | `engine/etl/reconcile.py` (`divergence_pct`/`compare`) | role-match (pure Decimal/float arithmetic, frozen dataclass result) |
| `engine/schema/indicator.py` | model | CRUD (validation for one stored row) | `engine/schema/prediction.py` | role-match (flat typed-column model) + `engine/schema/corporate_action.py` for cross-field validation style |
| `engine/schema/corporate_action.py` (MODIFY: add `subscription_price`) | model | CRUD | itself — `cash_amount`/DIVIDEND coherence check | exact (mirror same pattern for `subscription_price`/RIGHTS) |
| `infra/schema.sql` (MODIFY: add `indicators` table + `corporate_actions.subscription_price` column) | config/migration | — | itself — `ohlcv`/`flow`/`corporate_actions` table DDL | exact |
| `ledger/manual_corporate_actions.jsonl` (MODIFY: backfill `subscription_price`) | data/ledger | file-I/O | itself (existing 2 JSONL rows) | exact |
| `pyproject.toml` (MODIFY: add `ta-lib`, `syrupy`) | config | — | itself — existing `dependencies`/`dev` blocks | exact |
| `engine/tests/test_adjust.py` | test | unit | `engine/tests/test_reconcile.py` + `engine/tests/test_auto_rejection.py` | role-match |
| `engine/tests/test_ca_replay.py` | test | integration | `engine/tests/test_phase3_coverage.py` (`live_conn` fixture) | role-match (needs real backfilled data, not disposable schema) |
| `engine/tests/test_indicators.py` | test | golden (syrupy) | none in-repo (new pattern) | no analog — see below |
| `engine/tests/test_lot_tick.py` | test | unit | `engine/tests/test_auto_rejection.py` | exact |
| `engine/tests/test_grader.py` | test | unit (no DB) | `engine/tests/test_reconcile.py` (Task-1 pure-function section) | exact |
| `engine/tests/test_corporate_action_schema.py` (MODIFY: add `subscription_price` cases) | test | unit | itself — existing DIVIDEND/`cash_amount` test pairs | exact |
| `engine/tests/test_schema_sql.py` (MODIFY: add `indicators` table assertions) | test | unit | itself — `table_body`/`FACT_TABLES_REQUIRING_SOURCE_AS_OF` helpers | exact |

## Pattern Assignments

### `engine/compute/adjust.py` (service, transform)

**Analog:** `engine/etl/reconcile.py`

**Imports pattern** (reconcile.py lines 21-38):
```python
from __future__ import annotations

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

import psycopg

from engine.etl import db
from engine.etl.calendar import previous_trading_day
from engine.schema.corporate_action import CorporateAction
```
Follow this exactly for `adjust.py`: `Decimal` throughout (never `float`), a bound-DSN read
helper mirroring `idx_closes` (lines 161-172) for pulling `P_cum` out of `ohlcv`, and
`engine.etl.calendar.previous_trading_day` (not a hand-rolled date walk) to find the cum-date
row per IND-06's "calendar oracle, never weekdays" rule.

**Core pure-function pattern — cumulative multiplicative factor** (RESEARCH Code Example 1,
directly modeled on `reconcile.py`'s `divergence_pct`, lines 64-73 — pure `Decimal` in,
`Decimal` out, no I/O, explicit `None`/zero-guard rather than a silent wrong number):
```python
def cumulative_factor(
    as_of: dt.date, events: list[tuple[dt.date, Decimal]]
) -> Decimal:
    """events: [(ex_date, per_event_factor), ...] for one ticker, any order.
    Returns the product of every event's factor whose ex_date is strictly
    after `as_of`."""
    factor = Decimal("1")
    for ex_date, event_factor in events:
        if ex_date > as_of:
            factor *= event_factor
    return factor
```

**TERP formula (RIGHTS only)** — pure function of `(p_cum, ratio_old, ratio_new,
subscription_price)`, same "no float anywhere" discipline as `reconcile.divergence_pct`:
```python
def terp_factor(
    p_cum: Decimal, ratio_old: int, ratio_new: int, subscription_price: Decimal
) -> Decimal:
    n, m = Decimal(ratio_old), Decimal(ratio_new)
    terp = (p_cum * n + subscription_price * m) / (n + m)
    return terp / p_cum
```

**Simple ratio pattern (SPLIT/REVERSE_SPLIT/BONUS, D-03)** — `ratio_old_shares /
ratio_new_shares`, no TERP; see RESEARCH Architecture Patterns §2 for the exact per-type
formula and the BONUS-semantics caveat (`[ASSUMED: A3]`, flag for confirmation if a real BONUS
fixture ever appears).

**DB-read helper pattern** (mirror `reconcile.py`'s `idx_closes`, lines 161-172 — parameterized
SELECT, ticker/dates always bound, never interpolated):
```python
def idx_closes(
    conn: psycopg.Connection[Any], *, ticker: str, start: dt.date, end: dt.date
) -> dict[dt.date, Decimal]:
    result = conn.execute(
        "SELECT ts, close FROM ohlcv WHERE ticker = %(ticker)s AND ts BETWEEN %(start)s "
        "AND %(end)s",
        {"ticker": ticker, "start": start, "end": end},
    )
    return {row[0]: Decimal(str(row[1])) for row in result.fetchall()}
```

**Write pattern (`ohlcv.adj_factor` update)** — reuse `engine/etl/db.py`'s `upsert_many`
verbatim (same file, lines 67-125): `table="ohlcv"`, `conflict_key=("ticker", "ts")`,
`columns=("ticker", "ts", "adj_factor")`, letting `ON CONFLICT ... DO UPDATE SET adj_factor =
EXCLUDED.adj_factor` handle the in-place update. Do not write ad-hoc `UPDATE` SQL — the
identifier-whitelisting discipline in `db.py`'s `_validate_identifier` is why every ETL module
in this repo goes through `upsert_many` instead.

**Error handling pattern:** no bespoke exception type needed — `adjust.py` is pure arithmetic
over already-validated `CorporateAction` rows (Pydantic already enforces `MAX_RATIO_SIDE`,
ratio-pair completeness, etc. at ingestion). If a P_cum lookup finds no row,
`engine/etl/calendar.CalendarRangeError` (calendar.py lines 20-23) is the precedent for "raise a
named error rather than silently defaulting" — mirror that, don't invent a new bare
`ValueError`.

---

### `engine/compute/indicators.py` (service, batch)

**Analog:** `engine/etl/ohlcv_flow.py`

**Imports pattern** (ohlcv_flow.py lines 20-39, trimmed to what indicators.py actually needs —
no `Fetcher`/`curl_cffi` since this module never touches the network):
```python
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import Any

import numpy as np
import psycopg
import talib

from engine.etl import calendar, db
```

**Core pattern — row-builder-then-upsert**, mirroring `to_ohlcv_row`/`run_for_date`
(ohlcv_flow.py lines 101-139, 171-256): compute one dict-per-row, collect into a list, then a
single `db.upsert_many(conn, table="indicators", columns=INDICATOR_COLUMNS,
conflict_key=("ticker", "ts"), rows=rows)` call. Every row is stamped with `engine_ver` exactly
as every Phase 3 row is stamped with `source`/`as_of` (see Shared Patterns below).

**TA-Lib calling convention (Pitfall 3):** always the plain Function API over `numpy` arrays,
never the Abstract API's dict form:
```python
close = np.asarray([float(row) for row in closes], dtype="float64")
assert not np.isnan(close).any()  # Pitfall 2 -- TA-Lib does not do pandas-style NaN skipping
rsi14 = talib.RSI(close, timeperiod=14)
```

**Rolling-window sourcing (IND-06):** never assume 252 trading days for a "52 weeks" window —
pull the count from the calendar oracle exactly as the reused module already does:
```python
from engine.etl.calendar import count_trading_days
window = count_trading_days(conn, start=start_52w, end=end)
fifty_two_wk_high = talib.MAX(high, timeperiod=window)
```

**`adtv20_idr` pattern (D-07, IND-02)** — RESEARCH Code Example 3, fixed-provenance median over
the raw (never adjusted) `value` column:
```python
ADTV_SOURCE = "MEDIAN_OF_IDX_REPORTED_VALUE"

def adtv20_idr(last_20_trading_days_value: list[int]) -> int:
    return int(statistics.median(last_20_trading_days_value))
```

**Write pattern:** identical to `ohlcv_flow.py`'s `db.upsert_many` call (lines 229-241) —
`conflict_key=("ticker", "ts")`, whitelisted identifiers, bound parameters throughout.

**Error handling pattern:** `ohlcv_flow.py`'s "malformed shape returns None rather than
raising, caller records it as missing" convention (`to_ohlcv_row`, lines 106-107) does **not**
transfer directly — indicators reads its own already-validated `ohlcv` rows, so the equivalent
guard is the `assert not np.isnan(...)` defensive check above (Pitfall 2), not a silent-skip.

---

### `engine/compute/lot_tick.py` (utility, transform)

**Analog:** `engine/etl/auto_rejection.py`

**Core pattern — band lookup by ordered tiers**, directly parallel to `Tier`/`tier_for_price`
(auto_rejection.py lines 44-59, 95-101). Reuse the exact "walk tiers, `price_max=None` means
unbounded top tier" shape already proven correct there:
```python
from decimal import Decimal

LOT_SIZE = 100

TICK_BANDS = [  # (upper_bound_exclusive, tick)
    (Decimal("200"), Decimal("1")),
    (Decimal("500"), Decimal("2")),
    (Decimal("2000"), Decimal("5")),
    (Decimal("5000"), Decimal("10")),
    (None, Decimal("25")),
]

def tick_for_price(prev_close: Decimal) -> Decimal:
    for upper, tick in TICK_BANDS:
        if upper is None or prev_close < upper:
            return tick
    raise AssertionError("unreachable")
```
Note explicitly in the module docstring — mirroring `auto_rejection.py`'s own docstring (lines
1-15) — that this is a **separate** IDX rule system from the ARA/ARB bands
`policy/auto_rejection_regimes.yml` already encodes; do not merge the two lookup tables (per
RESEARCH Architecture Patterns §4 and CONTEXT.md's discretion note on IND-07).

**Do NOT** follow `auto_rejection.py`'s YAML-file-plus-Pydantic-`Regime`-model pattern here —
IND-07's bands are stable, code-level constants (CONTEXT.md's discretion note: "a research
question... not a user preference," and RESEARCH confirms no 2024-2026 revision), so a hardcoded
`TICK_BANDS` list is correct; reserve the YAML+Pydantic machinery for genuinely
operator-editable policy like the ARA/ARB regimes.

**Error handling pattern:** `shares_to_lots` should raise `ValueError` on a non-whole-lot share
count, matching `auto_rejection.py`'s `RegimeUnknownError`/`RegimeUnconfirmedError` style of
"a genuinely invalid input state gets a named/typed error, not a silently wrong number."

---

### `engine/compute/grader.py` (service, request-response)

**Analog:** `engine/etl/reconcile.py` (`divergence_pct`/`compare`, lines 64-125)

**Core pure-function pattern** — RESEARCH Code Example 5, directly modeled on `reconcile.py`'s
"no I/O, `None`-safe, frozen dataclass result" shape:
```python
from __future__ import annotations

from dataclasses import dataclass

from engine.schema.prediction import PredictionRow, Rating

@dataclass(frozen=True)
class GradedResult:
    raw_return: float
    bench_return: float
    alpha: float
    hit: bool | None  # D-05: None for HOLD

_DIRECTIONAL: dict[Rating, int] = {
    "STRONG_BUY": 1, "BUY": 1, "SELL": -1, "STRONG_SELL": -1,
}  # HOLD deliberately absent

def grade(
    prediction: PredictionRow, outcome_px: float, bench_start: float, bench_end: float
) -> GradedResult:
    raw_return = (outcome_px / prediction.ref_price) - 1.0
    bench_return = (bench_end / bench_start) - 1.0
    alpha = raw_return - bench_return
    direction = _DIRECTIONAL.get(prediction.rating)
    hit = (alpha * direction > 0) if direction is not None else None
    return GradedResult(raw_return=raw_return, bench_return=bench_return, alpha=alpha, hit=hit)
```
This is an exact match to D-04 (alpha-relative sign rule, identical for BUY and STRONG_BUY) and
D-05 (HOLD → `hit=None`, other three fields still populated) — no deviation needed from the
RESEARCH sketch.

**Testing pattern:** `engine/tests/test_reconcile.py`'s Task-1 section (lines 24-217) is the
template — every test constructs inputs in-memory and asserts on the returned dataclass, zero
DB, zero mocking. `PredictionRow` construction in tests should follow
`engine/tests/test_prediction_schema.py`'s existing fixture-builder convention (see that file
for the exact required-field list).

---

### `engine/schema/indicator.py` (model, CRUD)

**Analog:** `engine/schema/prediction.py` (flat structure) + `engine/schema/corporate_action.py`
(cross-field validation idiom)

**Imports/structure pattern** (prediction.py lines 1-18):
```python
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

class IndicatorRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: Annotated[str, Field(pattern=r"^[A-Z]{4}$")]
    ts: dt.date
    engine_ver: str
    sma20: float | None = None
    sma50: float | None = None
    rsi14: float | None = None
    adtv20_idr: int | None = None
    adtv20_source: Literal["MEDIAN_OF_IDX_REPORTED_VALUE"] | None = None
    # ... one typed field per D-06 indicator column
```
`extra="forbid"` is non-negotiable — same rationale as every other schema in this repo
(`corporate_action.py` line 6: "makes passing an unexpected field a ValidationError, not a
silently-stored string").

**Validation pattern:** if any indicator field needs cross-field coherence (e.g. `adtv20_idr`
non-null implies `adtv20_source` non-null), mirror `corporate_action.py`'s
`model_validator(mode="after")` idiom (lines 46-72) rather than inventing a new validation
style.

---

### `engine/schema/corporate_action.py` (MODIFY — add `subscription_price`)

**Analog:** itself — the existing `cash_amount`/DIVIDEND coherence check (lines 40, 64-67) is
the exact template to mirror for `subscription_price`/RIGHTS:

**Current pattern to mirror:**
```python
cash_amount: Annotated[Decimal, Field(gt=0)] | None = None
...
if self.action_type == "DIVIDEND" and self.cash_amount is None:
    raise ValueError("DIVIDEND requires cash_amount")
if self.action_type != "DIVIDEND" and self.cash_amount is not None:
    raise ValueError(f"{self.action_type} must not carry cash_amount; only DIVIDEND does")
```

**New field + coherence check, same shape:**
```python
subscription_price: Annotated[Decimal, Field(gt=0)] | None = None
...
if self.action_type == "RIGHTS" and self.subscription_price is None:
    raise ValueError("RIGHTS requires subscription_price")
if self.action_type != "RIGHTS" and self.subscription_price is not None:
    raise ValueError(
        f"{self.action_type} must not carry subscription_price; only RIGHTS does"
    )
```
This is Pitfall 1 in RESEARCH.md — treat it as an explicit Wave 0 task since it touches a
Phase-3-owned file and the ledger data, not a silent mid-implementation patch.

---

### `infra/schema.sql` (MODIFY — add `indicators` table + `corporate_actions.subscription_price`)

**Analog:** itself — `ohlcv`/`flow`/`corporate_actions` table DDL (schema.sql lines 4-22, 86-110)

**DDL conventions to mirror exactly:**
- `source TEXT NOT NULL` + `as_of DATE NOT NULL` on every fact table (enforced by
  `engine/tests/test_schema_sql.py::test_every_fact_table_requires_source_and_as_of`, which will
  need `indicators` added to `FACT_TABLES_REQUIRING_SOURCE_AS_OF`, lines 18-27).
- `engine_ver TEXT NOT NULL` as a top-level column per D-06 — same style as `adj_factor`'s
  explanatory inline comment (`ohlcv` line 16-17: "No 1.0 default: a default would make an
  unadjusted row look adjusted").
- `PRIMARY KEY (ticker, ts)` matching `ohlcv`/`flow`'s composite natural key.
- `CREATE INDEX IF NOT EXISTS indicators_ts_brin ON indicators USING BRIN (ts)` matching
  `ohlcv_ts_brin` (line 23).
- New `corporate_actions.subscription_price NUMERIC(18,4)` column, plus a `CHECK` constraint
  mirroring the existing `ratio_pair_complete`/`ratio_required_for_share_actions` constraints
  (lines 105-109) — e.g. `CONSTRAINT subscription_price_required_for_rights CHECK
  (action_type != 'RIGHTS' OR subscription_price IS NOT NULL)`.

---

### `ledger/manual_corporate_actions.jsonl` (MODIFY — backfill `subscription_price`)

**Analog:** itself — the file's existing two lines are the exact format to extend. Add
`"subscription_price":"3400"` to the BBRI row and `"subscription_price":"500"` to the PANI row
(both `[CITED]` per RESEARCH — re-verify against the project's own ingested `ohlcv` P_cum before
treating as final per Assumption A4). Preserve the existing `evidence` prose convention (long,
citation-bearing free text) and append a note on where the subscription price came from, same
style as the existing evidence strings.

---

### `pyproject.toml` (MODIFY — add `ta-lib`, `syrupy`)

**Analog:** itself — existing `dependencies`/`dev` blocks (lines 1-30)

```toml
dependencies = [
    ...
    "ta-lib>=0.7.1,<1",
]

[dependency-groups]
dev = [
    ...
    "syrupy>=5.5.3,<6",
]
```
Follow the file's existing convention of a comment above `dependencies` explaining *why* each
Phase's additions were made (see the current comment block at lines 6-9) — add a Phase 4 comment
in the same voice.

---

### `engine/tests/test_adjust.py` (unit)

**Analog:** `engine/tests/test_reconcile.py` (Decimal-precision pure-function tests, source-guard
tests) + `engine/tests/test_auto_rejection.py` (boundary/tier-edge-case parametrization)

**Pattern to mirror** (test_reconcile.py lines 24-48, "never float" source-inspection guard):
```python
def test_terp_factor_never_uses_float() -> None:
    source = inspect.getsource(adjust)
    assert "float(" not in source
```
Combine with `test_auto_rejection.py`'s style of one test per boundary condition
(`test_classify_limit_hit_tier_selected_by_prev_close_not_close`, lines 228-252) — for
`adjust.py`, the equivalent is one test per action type (SPLIT, REVERSE_SPLIT, BONUS, RIGHTS)
against the real BBCA/PTRO split fixtures (D-03) and worked-example numbers from RESEARCH
Architecture Patterns §1.

---

### `engine/tests/test_ca_replay.py` (integration — the IND-05 phase gate)

**Analog:** `engine/tests/test_phase3_coverage.py` (`live_conn` fixture, lines 49-56)

**Why this analog, not `pg_conn`:** IND-05 must replay against the **real** backfilled BBRI/PANI
history already sitting in Postgres from Phase 3 — `conftest.py`'s `pg_conn` fixture applies the
schema to a disposable connection and truncates every fact table on teardown (conftest.py lines
62-80), which would destroy exactly the data this test needs to read. `live_conn` resolves
`IDX_POSTGRES_DSN` first, falls back to `IDX_POSTGRES_TEST_DSN`, and truncates nothing — copy it
verbatim (or import it) rather than reusing `pg_conn`.

**Core pattern** (RESEARCH Code Example 2, using the `live_conn` fixture in place of the
sketch's generic `pg_conn` name):
```python
RIGHTS_FIXTURES = [
    ("BBRI", "2021-09-08", 0.10),
    ("PANI", "2022-08-09", 0.10),
]

@pytest.mark.integration
@pytest.mark.parametrize("ticker,ex_date,tolerance", RIGHTS_FIXTURES)
def test_ca_replay_rights_issue(live_conn, ticker, ex_date, tolerance):
    assert adjusted_turnover(live_conn, ticker) == raw_turnover(live_conn, ticker)
    ex_date_return = adjusted_return_across(live_conn, ticker, ex_date)
    assert abs(ex_date_return) <= tolerance
    vol_event = realized_vol60(live_conn, ticker, window="spanning_event", ex_date=ex_date)
    vol_baseline = realized_vol60(live_conn, ticker, window="baseline", ex_date=ex_date)
    assert vol_event <= 2 * vol_baseline
```
`@pytest.mark.integration` + skip-when-unset is already wired globally by
`conftest.py::pytest_collection_modifyitems` (lines 51-59) — no new plumbing needed for the
`--run-integration` gate itself, only for the fixture choice.

---

### `engine/tests/test_indicators.py` (golden, syrupy)

**No in-repo analog** — this is the first syrupy-based test in the project (`syrupy` is a new
dev dependency per D-08). Follow RESEARCH Code Example 4 verbatim as the pattern source:
```python
def test_indicator_payload_snapshot(snapshot):
    payload = compute_indicators(ticker="BBCA", start="2024-01-02", end="2024-01-31")
    assert payload["engine_ver"] == ENGINE_VER
    assert payload == snapshot

def test_engine_ver_bumped_when_snapshot_changes(snapshot):
    assert ENGINE_VER == snapshot
```
Structural conventions to still borrow from the rest of the test suite: `from __future__ import
annotations`, module docstring explaining the file's one job (every existing test file in
`engine/tests/` opens this way — see `test_reconcile.py` lines 1-6 for the tone/format), and a
fixed ticker/date-range with **no** corporate action in it (per RESEARCH's own recommendation,
so the golden snapshot tests indicator math in isolation from adjustment math, which
`test_adjust.py`/`test_ca_replay.py` already cover separately).

---

### `engine/tests/test_lot_tick.py` (unit)

**Analog:** `engine/tests/test_auto_rejection.py` (`classify_limit_hit` test block, lines
194-281) — copy the exact style: one test per band (below/at/above each of the 5 tick tiers),
one test for `LOT_SIZE`'s `shares_to_lots` non-whole-lot rejection (mirroring
`test_classify_limit_hit_unknown_prev_close_returns_none`'s "invalid input → defined error, not
a guess" shape), one test asserting the band table itself is contiguous/ordered (mirroring
`test_load_regimes_rejects_overlapping_tiers`, lines 121-147, adapted to a plain constant list
rather than a YAML-loaded model since `lot_tick.py` has no YAML layer).

---

### `engine/tests/test_grader.py` (unit, no DB)

**Analog:** `engine/tests/test_reconcile.py` Task-1 section — parametrize over the 5 `Rating`
values (`STRONG_BUY`, `BUY`, `HOLD`, `SELL`, `STRONG_SELL`) crossing positive/negative alpha, per
D-04/D-05:
```python
@pytest.mark.parametrize("rating,alpha_sign,expected_hit", [
    ("BUY", 1, True), ("BUY", -1, False),
    ("STRONG_BUY", 1, True), ("STRONG_BUY", -1, False),
    ("SELL", -1, True), ("SELL", 1, False),
    ("STRONG_SELL", -1, True), ("STRONG_SELL", 1, False),
    ("HOLD", 1, None), ("HOLD", -1, None),
])
def test_grade_hit_rule(rating, alpha_sign, expected_hit) -> None:
    ...
```
No DB fixture, no monkeypatching — every test builds a `PredictionRow` in-memory (see
`engine/tests/test_prediction_schema.py` for the required-field builder convention) and passes
plain floats.

---

### `engine/tests/test_corporate_action_schema.py` (MODIFY — add `subscription_price` cases)

**Analog:** itself — the existing `_dividend_kwargs`/DIVIDEND coherence tests are the direct
template. Add a `_rights_kwargs()` builder (mirroring `_split_kwargs`/`_dividend_kwargs`, lines
17-42) and mirror every existing DIVIDEND/`cash_amount` test pair
(`test_split_with_complete_ratio_validates` and its DIVIDEND counterpart) for
RIGHTS/`subscription_price` — including a negative test asserting a non-RIGHTS action with
`subscription_price` set raises `ValidationError`.

---

### `engine/tests/test_schema_sql.py` (MODIFY — add `indicators` table assertions)

**Analog:** itself — add `"indicators"` to `FACT_TABLES_REQUIRING_SOURCE_AS_OF` (lines 18-27) so
the existing `test_every_fact_table_requires_source_and_as_of` test automatically covers it; add
a dedicated `test_indicators_has_engine_ver_not_null` using the `table_body("indicators")` helper
(lines 30-35) already proven for `ohlcv`/`corporate_actions`.

## Shared Patterns

### Postgres access — never ad-hoc SQL
**Source:** `engine/etl/db.py` (`connect`, `apply_schema`, `upsert_many`, `_validate_identifier`)
**Apply to:** `adjust.py` (the `ohlcv.adj_factor` writer), `indicators.py` (the `indicators`
table writer)
```python
db.upsert_many(
    conn,
    table="indicators",
    columns=list(INDICATOR_COLUMNS),
    conflict_key=("ticker", "ts"),
    rows=rows,
)
```
Every identifier is regex-whitelisted (`_IDENT_RE`), every value a bound parameter — no new
module in this phase should hand-write `INSERT`/`UPDATE` SQL text.

### Trading-day counting — the calendar oracle, never weekdays
**Source:** `engine/etl/calendar.py` (`is_trading_day`, `trading_days_between`,
`previous_trading_day`, `count_trading_days`)
**Apply to:** `adjust.py` (finding the cum-date row before an ex-date), `indicators.py` (sizing
every rolling window, especially the 52-week high/low — never hardcode 252)
```python
cum_date = previous_trading_day(conn, action.ex_date)
window = count_trading_days(conn, start=start_52w, end=end)
```
This module already exists and is read-only from Phase 4's perspective — do not reimplement any
part of it (RESEARCH's "Don't Hand-Roll" table, row 4).

### Decimal-only arithmetic — no float in money-adjacent compute
**Source:** `engine/etl/reconcile.py` (`divergence_pct`), enforced by
`test_reconcile.py::test_divergence_pct_never_uses_float` (source-inspection guard)
**Apply to:** `adjust.py` (TERP, cumulative factor), `lot_tick.py` (tick rounding) — `grader.py`
is the one deliberate exception, since `PredictionRow.ref_price`/`outcome_px` are already typed
`float` in `engine/schema/prediction.py` (lines 27, 43), so `grader.py` should match that
existing schema's type rather than introduce a mixed Decimal/float boundary.
```python
def some_pure_function(...) -> Decimal:
    ...  # never float(), never a bare division without Decimal operands
```
Add the same `test_..._never_uses_float` source-inspection guard test to `test_adjust.py` and
`test_lot_tick.py`.

### Pydantic schema conventions — `extra="forbid"`, `model_validator(mode="after")`
**Source:** `engine/schema/corporate_action.py`, `engine/schema/prediction.py`
**Apply to:** `engine/schema/indicator.py` (new), `engine/schema/corporate_action.py`'s
`subscription_price` addition
```python
model_config = ConfigDict(extra="forbid")

@model_validator(mode="after")
def _coherent(self) -> Self:
    if <cross-field rule violated>:
        raise ValueError("<specific, actionable message>")
    return self
```

### Fact-table DDL conventions
**Source:** `infra/schema.sql`, enforced by `engine/tests/test_schema_sql.py`
**Apply to:** the new `indicators` table
- `source TEXT NOT NULL`, `as_of DATE NOT NULL` on every fact table (D-06 makes `engine_ver`
  the derived-table equivalent, also `NOT NULL`).
- Composite natural-key `PRIMARY KEY (ticker, ts)`.
- A `BRIN` index on `ts` for a time-ordered append-mostly table.
- Explanatory inline SQL comments wherever a column's NULL-ability or default choice needs
  justification (see `ohlcv.adj_factor`'s comment as the house style).

### Integration test skip/gate machinery
**Source:** `engine/tests/conftest.py` (`pytest_addoption`, `pytest_collection_modifyitems`)
**Apply to:** `test_ca_replay.py` — `@pytest.mark.integration` is already globally wired to
`--run-integration`; no new conftest changes needed, only the fixture choice (`live_conn`-style,
not `pg_conn`) documented above.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `engine/tests/test_indicators.py` | test | golden (syrupy) | First syrupy-based test in the repo — no prior golden-file test exists to copy structurally. Use RESEARCH.md's Code Example 4 as the primary pattern source instead of an in-repo analog; borrow only the module-docstring/import-order conventions from the rest of `engine/tests/`. |

## Metadata

**Analog search scope:** `engine/etl/`, `engine/schema/`, `engine/checks/`, `engine/tests/`,
`infra/schema.sql`, `ledger/`, `pyproject.toml`
**Files scanned:** `engine/etl/db.py`, `engine/etl/calendar.py`, `engine/etl/ohlcv_flow.py`,
`engine/etl/auto_rejection.py`, `engine/etl/reconcile.py`, `engine/etl/corporate_actions.py`,
`engine/ingest/ca_ratio.py`, `engine/schema/corporate_action.py`, `engine/schema/prediction.py`,
`engine/checks/validate_ledger.py`, `engine/tests/conftest.py`, `engine/tests/test_reconcile.py`,
`engine/tests/test_auto_rejection.py`, `engine/tests/test_corporate_action_schema.py`,
`engine/tests/test_schema_sql.py`, `engine/tests/test_phase3_coverage.py`,
`infra/schema.sql`, `ledger/manual_corporate_actions.jsonl`, `pyproject.toml`
**Pattern extraction date:** 2026-08-17
