# Phase 20: TA Foundation — Confirmed Pivots, Timeframes & Test Harness - Context

**Gathered:** 2026-10-06
**Status:** Ready for planning
**Source:** discuss-phase with the operator. Roadmap success criteria are the locked scope.

<domain>
## Phase Boundary

Settle and prove the three decisions every later TA tier inherits, before any TA output exists: (TA-01) pivot confirmation semantics, (TA-06) higher-timeframe derivation, (TA-23, TA-24) the TA_ENGINE_VER stamp and the walk-forward test discipline. No market structure, levels, patterns or A2 changes here (Phases 21+). See ROADMAP.md Phase 20.
</domain>

<decisions>
## Implementation Decisions

### Pivot storage and confirmation (TA-01)
- **D-01 (store):** New `ta_pivots` table, one row per (ticker, timeframe, formation_date, kind) carrying `confirmed_date`, price and `TA_ENGINE_VER`. `indicators` and its `pivot_high`/`pivot_low` columns are NOT touched, so ENGINE_VER snapshots and existing triggers do not move.
- **D-02 (k):** Fixed k=2 on every timeframe, matching `engine/compute/indicators.py::fractal_pivots`. `confirmed_date` = the close of the 2nd bar after the formation bar, in that timeframe's own bars. No per-timeframe k and no policy-file tunable.
- **D-03 (enforcement):** Consumers read pivots only through a single accessor, `pivots_as_of(ticker, timeframe, as_of)`, which filters on `confirmed_date <= as_of`. A test fails if any other module reads `formation_date` for as-of logic.

### Weekly and monthly bars (TA-06)
- **D-04 (basis):** Aggregate ADJUSTED daily OHLCV, with VINN's own self-computed `adj_factor` applied at read time (never Adj Close). All timeframes share the daily indicators' price basis, so a bar spanning an ex-date is consistent by construction.
- **D-05 (partial bars):** The in-progress week or month is excluded entirely. Only closed bars exist; weekly/monthly evidence lags until the period closes and carries the as-of date of the last closed bar.
- **D-06 (calendar):** ISO week and calendar month, built from the days that actually traded per the `trading_days` calendar. A holiday-shortened or one-day week is a valid closed bar. A period closes when its last trading day closes. Verified against a known historical week containing a mid-week holiday.
- **D-07 (storage):** Weekly and monthly bars are derived on demand from daily; they are not stored (no second copy to invalidate when `adj_factor` changes). Only `ta_pivots` is persisted.

### Walk-forward harness (TA-24)
- **D-08 (data):** Real BBCA/BBRI/CBDK fixtures plus small synthetic series whose correct answer is known by construction.
- **D-09 (bug proof):** The suite contains an in-test mutant, a deliberately leaky pivot function that reads future bars or ignores `confirmed_date`, and asserts the harness FAILS on it. It runs on every CI push so the harness cannot silently decay.
- **D-10 (depth):** Every trading day over roughly the last 250 days per ticker. For each as-of date, recompute from data truncated at that date and compare against the full-history result for everything confirmed by then.

### TA_ENGINE_VER (TA-23)
- Already decided at roadmap level: a third stamp, `TA_ENGINE_VER`, sibling to `ENGINE_VER` and `RATIO_ENGINE_VER`, enforced by a test that fails when a calculation changes without a bump. The mechanical snapshot design was not discussed and is left to planning.

### Claude's Discretion
Task breakdown and wave structure, module layout under `engine/ta/`, the exact `ta_pivots` DDL, the mechanism of the TA_ENGINE_VER test (payload snapshot vs source digest) and when an ENGINE_VER change forces a TA bump, fixture contents and file layout, CI runtime tuning.
</decisions>

<canonical_refs>
## Canonical References
- `.planning/ROADMAP.md` (Phase 20), `.planning/REQUIREMENTS.md` (TA-01, TA-06, TA-23, TA-24)
- `.planning/research/PITFALLS.md` (Pitfall 5 repainting/confirmation lag; Pitfall 8 resampling across adjustment regimes), `.planning/research/SUMMARY.md`
- `engine/compute/indicators.py` (`fractal_pivots`), `engine/compute/version.py` (version-stamp pattern), `engine/compute/adjust.py`
- `infra/schema.sql` (`ohlcv`, `indicators`), `engine/etl/calendar.py` (trading-day oracle)
- `VINN Technical Analysis Enhancement — Implementation Request.md` (untracked; the source TA request, full four-tier scope)
- `CLAUDE.md` (no dual-write, four planes, deterministic compute)
</canonical_refs>

<specifics>
## Specific Ideas
- The implementation request wants A2 to say things like "this pivot low confirmed 2 sessions after it printed"; the research recommends disclosing the lag on every pivot-derived claim.
- Extend the IND-05 corporate-action replay gate to the weekly and monthly series, or record why not (Pitfall 8).
</specifics>

<deferred>
## Deferred Ideas
- Per-timeframe k (rejected: tunable, invites overfitting).
- Provisional in-progress weekly bars (rejected: contradicts roadmap criterion 3).
- Stored weekly/monthly bar tables (rejected: stale-copy risk).
- Everything in Tiers 1 to 4 beyond the foundation: Phases 21 to 23.
</deferred>
