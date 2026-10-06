# Phase 20: TA Foundation - Confirmed Pivots, Timeframes & Test Harness - Research

**Researched:** 2026-10-06
**Domain:** deterministic compute-plane (numpy/pandas-free pure Python over AdjustedBar), Postgres DDL, pytest/syrupy test discipline
**Confidence:** HIGH (all integration points read in the repo this session; no new libraries needed)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01 (store):** New `ta_pivots` table, one row per (ticker, timeframe, formation_date, kind) carrying `confirmed_date`, price and `TA_ENGINE_VER`. `indicators` and its `pivot_high`/`pivot_low` columns are NOT touched, so ENGINE_VER snapshots and existing triggers do not move.
- **D-02 (k):** Fixed k=2 on every timeframe, matching `engine/compute/indicators.py::fractal_pivots`. `confirmed_date` = the close of the 2nd bar after the formation bar, in that timeframe's own bars. No per-timeframe k and no policy-file tunable.
- **D-03 (enforcement):** Consumers read pivots only through a single accessor, `pivots_as_of(ticker, timeframe, as_of)`, which filters on `confirmed_date <= as_of`. A test fails if any other module reads `formation_date` for as-of logic.
- **D-04 (basis):** Aggregate ADJUSTED daily OHLCV, with VINN's own self-computed `adj_factor` applied at read time (never Adj Close). All timeframes share the daily indicators' price basis.
- **D-05 (partial bars):** The in-progress week or month is excluded entirely. Only closed bars exist; weekly/monthly evidence carries the as-of date of the last closed bar.
- **D-06 (calendar):** ISO week and calendar month, built from the days that actually traded per the `trading_days` calendar. A holiday-shortened or one-day week is a valid closed bar. A period closes when its last trading day closes. Verified against a known historical week containing a mid-week holiday.
- **D-07 (storage):** Weekly and monthly bars are derived on demand from daily; not stored. Only `ta_pivots` is persisted.
- **D-08 (data):** Real BBCA/BBRI/CBDK fixtures plus small synthetic series whose correct answer is known by construction.
- **D-09 (bug proof):** In-test mutant (deliberately leaky pivot function reading future bars or ignoring `confirmed_date`); harness must FAIL on it; runs on every CI push.
- **D-10 (depth):** Every trading day over roughly the last 250 days per ticker. For each as-of date, recompute from data truncated at that date and compare against the full-history result for everything confirmed by then.
- **TA-23:** `TA_ENGINE_VER` third stamp, sibling to `ENGINE_VER` and `RATIO_ENGINE_VER`, enforced by a test that fails when a calculation changes without a bump. Snapshot design left to planning.

### Claude's Discretion
Task breakdown and wave structure, module layout under `engine/ta/`, exact `ta_pivots` DDL, mechanism of the TA_ENGINE_VER test (payload snapshot vs source digest) and when an ENGINE_VER change forces a TA bump, fixture contents and file layout, CI runtime tuning.

### Deferred Ideas (OUT OF SCOPE)
- Per-timeframe k; provisional in-progress weekly bars; stored weekly/monthly bar tables; everything in Tiers 1-4 beyond the foundation (Phases 21-23).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TA-01 | Pivots carry `formation_date` and `confirmed_date`; as-of consumers key off `confirmed_date` | Pivot module + `ta_pivots` DDL + `pivots_as_of` accessor + source-scan test (sections Architecture, Code Examples) |
| TA-06 | Weekly/monthly derived from stored adjusted daily, partial bars excluded, calendar aligned | `engine/ta/timeframes.py` closed-period rule; mid-week holiday fixture (Pitfalls 1, 2) |
| TA-23 | `TA_ENGINE_VER` stamps TA output; test fails on change without bump | Two-snapshot mechanism copied from IND-03/RATIO (Pattern 4) |
| TA-24 | Walk-forward golden tests using only as-of data; repainting bug fails them | Harness + mutant (Pattern 3) |
</phase_requirements>

## Summary

Phase 20 is pure compute-plane Python plus one new table; no new dependencies. Everything required already exists: `fractal_pivots` (plain numpy loop, k=2, `range(k, n-k)`), `adjusted_bars()` (applies `adj_factor` at read time, raises on NULL), the `trading_days` view over `index_daily` (IHSG rows = oracle), `db.upsert_many`, and a proven two-snapshot version-gate pattern (syrupy, `test_engine_ver_snapshot` / `test_ratio_engine_ver_snapshot`). The work is design discipline, not library choice.

The existing `fractal_pivots` is already truncation-safe: a bar's pivot status depends only on bars i-k..i+k, so recomputing on data truncated at D yields exactly the full-history pivots whose bar index <= n-1-k. That means a correct implementation passes walk-forward by construction, and the harness's value lies in the mutant (D-09) proving it can fail. The real design risks are not the fractal but (a) the definition of "closed" for weekly/monthly periods when as_of is in the live present (Pitfall 1), (b) `ta_pivots.price` going stale when `adj_factor` is recomputed (Pitfall 3), and (c) the TA_ENGINE_VER snapshot not being coupled to adjust.py changes (Pitfall 4).

**Primary recommendation:** Build `engine/ta/` as three pure modules (`pivots.py`, `timeframes.py`, `harness`-free production code) plus `engine/compute/version.py::TA_ENGINE_VER`, with all as-of logic in pure functions over `Sequence[AdjustedBar]` and a thin DB layer (`pivots_as_of`, `write_ta_pivots`); ship the walk-forward harness as a test-support module that is parameterised on the pivot function so the mutant is just another argument.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Pivot detection and confirmed_date | Compute plane (`engine/ta/pivots.py`, pure) | — | CLAUDE.md: LLMs never compute numbers code can |
| Weekly/monthly aggregation | Compute plane (`engine/ta/timeframes.py`, pure) | Database (reads `ohlcv`, `trading_days`) | D-07 derive on demand |
| Pivot persistence | Database (`ta_pivots`) | Compute plane writer | Derived data, not authoritative; no dual-write concern (recomputable from ohlcv) |
| As-of enforcement | Compute plane accessor `pivots_as_of` | Test (source scan) | D-03 |
| Version stamp | `engine/compute/version.py` | Tests | Existing home of ENGINE_VER/RATIO_ENGINE_VER |
| Walk-forward harness | Test infra (`engine/tests/`) | — | Hermetic, no DB, runs in CI `tests` job |

## Standard Stack

No new packages. [VERIFIED: codebase read, pyproject.toml]

| Library | Version | Purpose | Note |
|---------|---------|---------|------|
| Python | 3.13.9 (local) | Engine | project standard |
| numpy | existing | Reuse `fractal_pivots` array outputs | already imported by indicators.py |
| psycopg 3 + `engine.etl.db.upsert_many` | existing | `ta_pivots` writes | identifiers regex-validated |
| pytest 9.1.1 / syrupy >=5.5.3,<6 | existing | Golden + version gate | D-08 of Phase 4 chose syrupy |
| `decimal.Decimal` | stdlib | Aggregation of adjusted prices | `AdjustedBar` is Decimal-based; never float-aggregate stored prices |

**Do not add pandas `resample`.** Aggregation over `AdjustedBar` is ~30 lines of pure Python, keeps Decimal exactness, keeps the module free of pandas (pinned ~=2.3) and makes the calendar rule explicit rather than inherited from `resample('W')` semantics (Pitfall 8 warns exactly about this). [CITED: .planning/research/PITFALLS.md Pitfall 8]

## Architecture Patterns

### Data flow

```
ohlcv (raw) + adj_factor --adjusted_bars()--> list[AdjustedBar] (daily, as_of-truncated)
        |                                              |
   trading_days (oracle) ---> closed_periods(bars, as_of, trading_days)
                                      |  weekly / monthly AdjustedBar-like Bars (closed only)
                                      v
              detect_pivots(bars, k=2)  [pure; reuses fractal_pivots]
                                      |  Pivot(formation_date, confirmed_date, kind, price, timeframe)
                      +---------------+----------------+
                      v                                v
        write_ta_pivots (upsert, TA_ENGINE_VER)   pivots_as_of(conn, ticker, tf, as_of)
        [full recompute per ticker/tf]              WHERE confirmed_date <= as_of  (ONLY reader)
```

### Recommended structure
```
engine/ta/__init__.py
engine/ta/pivots.py        # Pivot dataclass, detect_pivots(bars,k), pivots_from_bars_as_of(...)  (pure)
engine/ta/timeframes.py    # to_weekly/to_monthly(bars, as_of, ...) closed-only (pure)
engine/ta/store.py         # write_ta_pivots, pivots_as_of (the ONLY module touching formation_date for as-of)
engine/compute/version.py  # + TA_ENGINE_VER = "1.0.0"
infra/schema.sql           # + ta_pivots
engine/tests/test_ta_pivots.py, test_ta_timeframes.py, test_ta_walk_forward.py, test_ta_engine_ver.py
engine/tests/walk_forward.py   # harness (support module, not a test file)
engine/tests/fixtures/ta/*.json
```

### Pattern 1: Confirmation semantics (TA-01)
Reuse `fractal_pivots(high, low, k=2)` unchanged (do NOT modify indicators.py: that would be a numeric-output change risk to ENGINE_VER). For each non-NaN index i, `formation_date = bars[i].ts`, `confirmed_date = bars[i+k].ts`. `i+k < n` is guaranteed because the loop is `range(k, n-k)`. "Close of the 2nd bar after" = the date of that bar (bars are EOD), so a pivot is usable by a run whose as_of >= confirmed_date. [VERIFIED: engine/compute/indicators.py:150-172]

For weekly/monthly, `bars` are the closed higher-timeframe bars, `formation_date` = that bar's last trading day (period close), `confirmed_date` = last trading day of the 2nd subsequent closed bar. Decide and document: store the period's last trading day (not Monday) as the bar's `ts`.

### Pattern 2: Closed-period rule (TA-06) - see Pitfall 1
Group the ticker's own adjusted daily bars (all `ts <= as_of`) by ISO (year, week) / (year, month). Bar fields: open = first bar open, high = max, low = min, close = last close, volume = sum, value = sum (raw), ts = last bar's ts. A period is CLOSED iff `period_last_weekday <= as_of` where `period_last_weekday` = Friday of the ISO week / last Mon-Fri day of the month. Equivalent evidence: this needs no knowledge of future trading days, so it cannot leak, and costs at most one calendar-day of lag when the final weekday is a holiday (week closes on the next run).

### Pattern 3: Walk-forward harness (TA-24)
```python
# engine/tests/walk_forward.py -- Source: this research; mirrors Pitfall 5 prescription
def assert_walk_forward(pivot_fn, bars, as_of_dates, timeframe_fn=lambda b, d: b):
    full = pivot_fn(timeframe_fn(bars, bars[-1].ts))          # full-history result
    for d in as_of_dates:
        trunc = pivot_fn(timeframe_fn([b for b in bars if b.ts <= d], d))
        expected = {p for p in full if p.confirmed_date <= d}
        got = set(trunc)
        assert all(p.confirmed_date <= d for p in got), f"{d}: unconfirmed pivot returned"
        assert got == expected, f"{d}: repainted {got ^ expected}"
```
Subtlety for weekly/monthly: `full` must be computed with `as_of = last date`, and the weekly bar set at truncated date d is a prefix of the full closed-bar set, so equality holds for a correct implementation. Use frozen dataclasses (hashable) with Decimal prices.

Mutants (D-09), each asserted via `pytest.raises(AssertionError)`:
1. `leaky_right_window`: allows pivots where the right window is shorter than k (treats missing future bars as -inf) -> truncated run emits a pivot at the last bar that the full run later denies (repaint).
2. `no_confirm_filter`: accessor-level mutant returning formation-based set (confirmed_date > d included) -> fails the `confirmed_date <= d` assertion.
3. `partial_week_included`: weekly builder that does not exclude the in-progress week (for TA-06 criterion).
Also a positive control: the real function passes on the same inputs (prevents a harness that always fails).

Synthetic series with known answers (D-08): hand-built highs `[1,2,5,2,1,2,1]`-style where pivot index and confirmed index are known by construction; also a tie (strictness) case.

Runtime: ~250 as-of dates x 3 tickers x (daily + weekly + monthly) with a Python loop of ~1.5k bars is on the order of seconds; slice only the last ~250 dates but feed full prefix history. If slow, precompute prefix once per date; do not mark `integration` (must run in CI `tests` job without Postgres, as the IND-03 tests do; there is already a test guarding against that mistake, replicate it).

### Pattern 4: TA_ENGINE_VER gate (TA-23)
Recommend the existing two-snapshot mechanism, not a source digest. [VERIFIED: engine/tests/test_indicators.py:889-960; test_ratios.py]
- Snapshot A: golden TA payload (pivots for each timeframe + weekly/monthly bars for a fixed committed fixture window).
- Snapshot B: `{"ta_engine_ver": TA_ENGINE_VER, "engine_ver": ENGINE_VER}` (include ENGINE_VER so a compute-plane bump forces a re-snapshot and a conscious TA decision - see Pitfall 4).
- Perturbation test copied from `test_formula_change_without_version_bump_is_caught` (tampered != snapshot). Note the documented syrupy quirk: never run that test with `--snapshot-update`; the `.ambr` must hold one entry for it.
- Test that every `ta_pivots` row/pivot output carries `TA_ENGINE_VER`, and a test that the golden tests lack `@pytest.mark.integration`.
- Semver doc block in version.py in the same style (major = confirmation/timeframe semantics change, minor = output added/removed, patch = numeric correction). Source digest rejected: it fires on comments/refactors and trains reflexive bumping, the habit the version.py comments warn against.

### Anti-Patterns
- Modifying `indicators.pivot_high/pivot_low` or `fractal_pivots` (violates D-01; moves ENGINE_VER snapshots).
- Storing weekly/monthly bars (D-07).
- Using `Adj Close` or pandas `resample`.
- Treating NULL `adj_factor` as 1.0 (adjusted_bars already raises; let it propagate).
- Reading `formation_date` anywhere outside `engine/ta/store.py` and `engine/ta/pivots.py`.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Fractal detection | New detector | `engine.compute.indicators.fractal_pivots` | Already snapshot-tested, k=2, strict inequalities |
| Adjusted prices | Own factor application | `adjust.adjusted_bars` | Raises on NULL; quantization already defined |
| Trading calendar | Weekday math / holiday list | `trading_days` view / `engine.etl.calendar` | CLAUDE/Phase 4: oracle is IHSG row presence |
| Upserts | Raw INSERT SQL | `db.upsert_many` | Identifier whitelist; idempotent |
| Snapshot tooling | Custom golden files | syrupy `snapshot` | Existing gate pattern |

## Runtime State Inventory
Omitted: greenfield additive phase (new table, no rename/migration).

## Common Pitfalls

### Pitfall 1: Weekly "closed" test using the oracle's last row (CRITICAL)
**What goes wrong:** "A period closes when its last trading day closes" (D-06) implemented as `max(trading_days in period) <= as_of`. On a Wednesday as_of, `trading_days` has no Thursday/Friday yet, so the max in-week trading day IS Wednesday and the in-progress week is judged closed - the exact leak D-05 forbids, and it only appears live, never in historical replay (where later rows exist).
**How to avoid:** use the Pattern 2 rule (last Mon-Fri weekday of the period `<= as_of`), or require a trading day in a later period `<= as_of`. Use the oracle only to validate alignment (every bar's days are trading days; the bar's `ts` is a trading day) and in tests. Add a test with oracle truncated mid-week asserting the week is excluded. Flag to planner/operator: this refines D-06's wording without changing its outcome (see Assumptions A1).

### Pitfall 2: Mid-week-holiday verification data
Criterion 3 needs a known historical week with a mid-week holiday. Candidates (ASSUMED from Indonesian public-holiday knowledge, must be confirmed against `trading_days`): week of 2024-12-23 (Dec 25 Christmas, Dec 26 cuti bersama -> traded Mon, Tue, Fri) and week of 2025-05-26 (May 29 Ascension, May 30 cuti bersama -> traded Mon-Wed). Wave 0 task: query `trading_days` for ISO weeks with 3-4 rows containing an internal weekday gap, pick one, commit the expected weekly OHLCV (hand-derived from the committed daily fixture) as an assertion. Also test a one-day week and a month spanning Lebaran (multi-day closure) and a year-boundary ISO week (e.g. 2024-12-30..2025-01-03 is ISO 2025-W01: group by `isocalendar()` year, not `ts.year`).

### Pitfall 3: Stale pivot prices after adj_factor recompute
`ta_pivots.price` is on the adjusted basis at write time; a later corporate action rewrites `adj_factor` for all earlier rows and persisted prices become wrong while formation/confirmed dates stay right. **How to avoid:** `write_ta_pivots` does a full per-(ticker, timeframe) recompute and replaces the set (delete rows not in the new set, upsert the rest) inside one transaction; wire it to run after `write_adj_factors`/indicators in the daily pipeline; add a test that changing adj_factor then rewriting updates price. Also removal semantics: a pivot present in the old set but not the new one must be deleted (upsert alone leaves ghosts).

### Pitfall 4: TA gate blind to adjust.py
The TA golden fixture is hermetic (committed adjusted bars), so an `adjust.py` change would not move the TA snapshot and ENGINE_VER bumps would not force a TA review. Mitigation: include ENGINE_VER in snapshot B (above) and document in version.py: an ENGINE_VER bump requires a conscious TA_ENGINE_VER decision (bump or explicit "no TA effect" comment).

### Pitfall 5: Bars-vs-days confusion for suspended tickers
Daily k=2 means 2 of the ticker's own subsequent bars (D-02 "in that timeframe's own bars"), so a suspension delays confirmed_date in calendar terms. Fine and conservative; document it and test with a gap fixture. Also consumers must pass a real as_of; the accessor must not default it to `date.today()` implicitly (make it a required argument).

### Pitfall 6: Replay-gate extension (CONTEXT specifics)
IND-05 gate does not cover weekly/monthly. Cheap extension: run the existing PANI/BBRI `ca_replay` fixtures through `to_weekly`/`to_monthly` and assert (1) weekly value sum == raw value sum, (2) adjusted bar spanning the ex-date has high/low within a plausible band of neighbours (no -92% step), (3) weekly OHLC recomputed after changing an unrelated day's factor leaves other bars identical (pure-function check, Pitfall 8 item 4). Recommend doing it (small); record explicitly if descoped. Note `value` must be summed raw (never adjusted) - AdjustedBar already holds raw value.

### Pitfall 7: Fixture size and capture
Repo hygiene caps files at 1 MiB (`MAX_BYTES`, GOV-02); existing BBCA fixture is 133 KB. Needed history: ~250 as-of days plus warm-up and enough monthly bars for k=2 (monthly needs >= ~5 closed months; use >= 5 years daily for BBCA/BBRI/CBDK, CBDK listed 2025-01 so monthly pivots there may be zero or few - assert on what exists, do not require non-empty monthly pivots for CBDK). Capture via a one-off script like `test_capture_phase3_fixtures.py` exporting `ts,open,high,low,close,volume,value,adj_factor` (store compact arrays to stay under 1 MiB; 5y x 3 tickers x ~1250 rows is ~400 KB as compact JSON) and the `trading_days` list. DSN `IDX_POSTGRES_TEST_DSN` is unset locally; capture needs the live DB (Neon via `IDX_POSTGRES_DSN`) - a human/credentialed step, flag as a Wave 0 dependency.

## Code Examples

### ta_pivots DDL (idempotent, add to infra/schema.sql)
```sql
CREATE TABLE IF NOT EXISTS ta_pivots (
    ticker          TEXT NOT NULL,
    timeframe       TEXT NOT NULL CHECK (timeframe IN ('daily','weekly','monthly')),
    formation_date  DATE NOT NULL,
    kind            TEXT NOT NULL CHECK (kind IN ('high','low')),
    confirmed_date  DATE NOT NULL,
    price           NUMERIC(18,4) NOT NULL,   -- adjusted basis at write time (see Pitfall 3)
    ta_engine_ver   TEXT NOT NULL,            -- no default: unversioned row == stale row
    source          TEXT NOT NULL DEFAULT 'COMPUTED',
    as_of           DATE NOT NULL,
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, timeframe, formation_date, kind),
    CHECK (confirmed_date > formation_date)
);
CREATE INDEX IF NOT EXISTS ta_pivots_confirmed ON ta_pivots (ticker, timeframe, confirmed_date);
```
Follow the `indicators` convention (source/as_of NOT NULL, engine version NOT NULL). Add `ta_pivots` to the `pg_conn` TRUNCATE list in `engine/tests/conftest.py`, and to the schema-apply path (`db.apply_schema` is idempotent). Note a stored `as_of` row column is bookkeeping about the write, NOT the consumer's as-of; name it `computed_as_of` to avoid confusion with the accessor's `as_of` parameter (recommended).

### Accessor (the only as-of reader)
```python
def pivots_as_of(conn, *, ticker: str, timeframe: str, as_of: dt.date) -> list[Pivot]:
    rows = conn.execute(
        "SELECT formation_date, confirmed_date, kind, price FROM ta_pivots "
        "WHERE ticker=%(t)s AND timeframe=%(tf)s AND confirmed_date <= %(d)s "
        "ORDER BY formation_date, kind", {"t": ticker, "tf": timeframe, "d": as_of}).fetchall()
```
Caveat: reading stored rows with as_of < last compute date is correct only because confirmation is monotone; the price may have been rewritten by a later adj recompute (acceptable: it is the current adjusted basis, same as daily indicators).

### D-03 enforcement test (source scan, style of `test_writer_uses_upsert_many_not_raw_sql`)
Walk `engine/**/*.py` (excluding `engine/tests/` and an allowlist of `engine/ta/store.py`, `engine/ta/pivots.py`, and the DDL), fail if `formation_date` appears. Also fail on `FROM ta_pivots` outside store.py. Add a self-test that the scanner flags a synthetic offending string.

## State of the Art
Pitfall 5/8 of the project's own research are the authority; nothing external needed. Williams fractal confirmation lag = k bars is standard. [CITED: .planning/research/PITFALLS.md]

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Refining D-06's "closes when its last trading day closes" to "last Mon-Fri weekday <= as_of" is acceptable (one-day extra lag when final weekday is a holiday) | Pitfall 1 | Operator may prefer a precise rule; alternative is "a later-period trading day <= as_of", same lag. Needs a one-line confirmation |
| A2 | Mid-week holiday weeks 2024-12-23 and 2025-05-26 | Pitfall 2 | Wrong candidates; must be verified against `trading_days` before fixtures are written |
| A3 | Full per-ticker recompute + delete-ghosts is cheap enough (7 tracked tickers, ~1.3k daily bars) | Pitfall 3 | Negligible; derived from tracked universe size in CLAUDE.md/fixtures |
| A4 | Hermetic fixtures of ~5y x 3 tickers fit under 1 MiB each file | Pitfall 7 | Split per ticker if over |
| A5 | Walk-forward runtime of seconds, not minutes | Pattern 3 | Reduce to every trading day of last 250 but reuse precomputed arrays |

## Open Questions (RESOLVED)

1. **Does monthly k=2 have enough history for CBDK?** (listed 2025-01; ~20 months, ~few monthly pivots.) Recommendation: harness tolerates empty pivot sets; synthetic series carry the monthly proof. RESOLVED: plan 20-07.
2. **Where does the daily pipeline invoke `write_ta_pivots`?** Phase 20 scope is foundation; recommend providing a CLI (`python -m engine.ta.store --ticker ...`, mirroring `indicators` CLI) and leaving pipeline wiring to Phase 21 unless the planner wants a minimal hook. RESOLVED: CLI only (`engine.ta.store.main`); pipeline wiring deferred to Phase 21 (plans 20-06, 20-09).
3. **Fixture capture needs live DB credentials.** RESOLVED: script in plan 20-02; credentialed capture is human-action in plan 20-09.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | all | yes | 3.13.9 | — |
| uv/pytest/syrupy | tests | yes (pyproject) | pytest 9.1.1, syrupy 5.x | — |
| docker, psql | local Postgres for `--run-integration` tests | yes (binaries present) | — | integration tests skip when DSN unset |
| IDX_POSTGRES_TEST_DSN | pg_conn tests | no (unset in this shell) | — | hermetic tests cover the core; DB tests run in operator env |
| Live DB read (fixture capture) | D-08 real fixtures | unverified | — | operator runs capture script |

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 + syrupy 5.x |
| Config file | pyproject.toml `[tool.pytest.ini_options]`, testpaths `engine/tests` |
| Quick run command | `uv run pytest engine/tests/test_ta_pivots.py engine/tests/test_ta_timeframes.py engine/tests/test_ta_walk_forward.py engine/tests/test_ta_engine_ver.py -q` |
| Full suite command | `uv run pytest -q` (add `--run-integration` with Postgres) |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TA-01 | confirmed_date = bar i+2 date; unconfirmed pivots absent from accessor | unit + integration | `pytest engine/tests/test_ta_pivots.py` | Wave 0 |
| TA-01 | no module reads formation_date outside allowlist | source scan | `pytest engine/tests/test_ta_pivots.py::test_formation_date_only_in_allowlist` | Wave 0 |
| TA-06 | partial week/month excluded (incl. oracle truncated mid-week) | unit | `pytest engine/tests/test_ta_timeframes.py` | Wave 0 |
| TA-06 | mid-week-holiday week, one-day week, ISO year boundary, Lebaran month | golden | same | Wave 0 |
| TA-06 | adj-regime: weekly bar over PANI/BBRI ex-date, value raw-summed | fixture | same | Wave 0 |
| TA-24 | walk-forward passes real fn, FAILS each mutant | unit | `pytest engine/tests/test_ta_walk_forward.py` | Wave 0 |
| TA-23 | version snapshot + payload snapshot + tamper test | snapshot | `pytest engine/tests/test_ta_engine_ver.py` | Wave 0 |

### Sampling Rate
- Per task commit: quick run command; per wave: full suite; gate: full suite green plus CI.

### Wave 0 Gaps
- [ ] `engine/tests/walk_forward.py` harness; test files above; `engine/tests/fixtures/ta/` fixtures (capture script + one-off DB export); `TA_ENGINE_VER`; `ta_pivots` DDL + conftest TRUNCATE entry; `.ambr` snapshots generated once with `--snapshot-update` (not for the tamper test).

## Security Domain

### Applicable ASVS Categories
| Category | Applies | Control |
|----------|---------|---------|
| V5 Input Validation | yes | `upsert_many` identifier whitelist; CHECK constraints on timeframe/kind; bound parameters only in accessor |
| V2/V3/V4/V6 | no | no auth, sessions, or crypto in this phase |

| Threat | STRIDE | Mitigation |
|--------|--------|------------|
| SQL injection via timeframe/ticker | Tampering | bound params; `timeframe` validated against enum before query |
| Silent lookahead feeding A2 | Information integrity | accessor-only reads + source-scan test + walk-forward CI |

## Project Constraints (from CLAUDE.md)
- Compute plane deterministic; LLMs never compute numbers code could.
- No dual-write; derived data (ta_pivots) is recomputable, authoritative source remains `ohlcv`/`corporate_actions`.
- Python 3.13, plain Postgres (no hypertable), psycopg, Pydantic where schema validation applies, ruff (line 100) and strict mypy on `engine/`.
- Version-stamp discipline (ENGINE_VER style); golden tests hermetic, no database, non-integration so CI bites.
- Never use Adj Close; adjusted via own `adj_factor`.
- GSD workflow: edits only via GSD commands. Repo must stay private; fixtures are market data only.

## Sources

### Primary (HIGH confidence, read this session)
- `engine/compute/indicators.py` (fractal_pivots L150-172), `engine/compute/adjust.py` (adjusted_bars L327-377), `engine/compute/version.py`
- `engine/etl/calendar.py`, `infra/schema.sql` (ohlcv, trading_days view, indicators), `engine/etl/db.py` (upsert_many, apply_schema)
- `engine/tests/test_indicators.py` (golden + two-snapshot gate), `engine/tests/test_ca_replay.py`, `engine/tests/conftest.py`, `.github/workflows/ci.yml`, `pyproject.toml`, `engine/checks/repo_hygiene.py`
- `.planning/research/PITFALLS.md` Pitfalls 5 and 8, `20-CONTEXT.md`, `REQUIREMENTS.md`

### Tertiary (LOW)
- Indonesian holiday dates in A2 (unverified, training knowledge)

## Metadata
**Confidence:** Standard stack HIGH (no new deps); Architecture HIGH; Pitfalls HIGH for 1,3,4 (derived from code read), MEDIUM for fixture dates.
**Research date:** 2026-10-06 | **Valid until:** 30 days
