# Phase 21: TA Tier 1 — Market Structure & Levels - Research

**Researched:** 2026-10-07
**Domain:** Deterministic technical-analysis compute plane (pure Python/Decimal/numpy over confirmed pivots and closed timeframe bars)
**Confidence:** HIGH on the codebase foundation (read directly); MEDIUM on rule/parameter choices (design decisions with no external authority; all are `[ASSUMED]` until the operator approves them)

No CONTEXT.md exists for this phase, so there are no locked user decisions. The roadmap success criteria and the TA-02..TA-07 text are the scope. Everything under "Recommended rules" is a proposal the planner should carry into plans and the operator can veto.

<user_constraints>
## User Constraints (from CONTEXT.md)

No CONTEXT.md exists for Phase 21 (discuss-phase was skipped). Binding constraints come from the roadmap, REQUIREMENTS.md and CLAUDE.md:

### Locked (roadmap / requirements / CLAUDE.md)
- Scope is TA-02, TA-03, TA-04, TA-05, TA-07 only (success criteria 1-5 in ROADMAP.md Phase 21).
- Built on Phase 20: pivots are consumed by `confirmed_date` only; weekly/monthly bars are closed-only, derived on demand from adjusted daily bars; `TA_ENGINE_VER` stamp and the walk-forward harness are reused.
- Compute plane is deterministic: no LLM, no number an LLM could compute. A-tier may not rate: output is evidence, never BUY/SELL/HOLD, never a prediction system.
- No dual-write; every fact has one authoritative home.
- Output never single-IDR where evidence is a zone.

### Claude's Discretion
Everything else: module layout, rule definitions, parameter values, persistence choice, output schema, test design.

### Deferred Ideas (OUT OF SCOPE)
Chart patterns (Phase 22), volume-confirmation / divergence / failed-breakout-to-structure linkage / momentum conflicts (Phase 23), setups and scenarios (Phase 24), A2/MCP exposure (Phase 25), screener/digest (Phase 27).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TA-02 | Market structure labels HH/HL/LH/LL from confirmed pivots; trend bullish/bearish/sideways | Swing labelling + trend rule (Pattern 1); reuses `Pivot` list from `pivots_as_of`/`confirmed_as_of` |
| TA-03 | BOS and CHoCH by documented deterministic rules | Close-based break state machine (Pattern 2); policy doc + rule registry + conformance test (Pattern 7) |
| TA-04 | S/R clustered into zones with type, range, strength, touch count, source, last-tested, distance | 1-D gap clustering + dynamic sources (Pattern 3); zone dataclass never allows `price_low == price_high` |
| TA-05 | Breakout/breakdown classified developing/confirmed/weak/failed | Event lifecycle from close, vol ratio, ATR distance, follow-through (Pattern 4) |
| TA-07 | Cross-timeframe alignment and conflict, deterministic | Per-timeframe state + rule-table label (Pattern 5) |
</phase_requirements>

## Summary

Phase 20 left a clean foundation: `engine/ta/` has frozen `Pivot`/`TimeframeBar` types, `detect_pivots`, `confirmed_as_of`, `to_timeframe` (closed-only weekly/monthly, assumption A1 approved), a `ta_pivots` store with the sole `pivots_as_of` accessor, a walk-forward harness (`engine/tests/walk_forward.py`) with four proven leaky mutants, and a two-snapshot `TA_ENGINE_VER` gate (currently `1.0.0`). All of Tier 1 can be written as pure functions over `(Sequence[TimeframeBar], Sequence[Pivot], as_of)` with no new I/O, no new tables and no new dependency. Everything needed numerically (ATR, SMA200, 52-week bounds, volume ratio) is already produced by `engine/compute/indicators.py` for daily bars (`compute_from_bars`) and can be reproduced with the same `talib` calls on weekly/monthly `TimeframeBar`s. [VERIFIED: codebase read]

The dominant risk is not algorithmic difficulty but lookahead and unfalsifiability. Structure, zones and breakout status are all functions of the pivot sequence, so each inherits the k=2 confirmation lag (PITFALLS Pitfall 5). The existing harness checks pivot SETS; Tier 1 outputs are stateful (a breakout's status legitimately evolves as bars arrive), so the harness needs a second mode: perturb or truncate the future and assert the answer as of `d` does not move. Criterion 2 ("the documented rule set is what the code implements — verified, not asserted") needs a mechanism: a policy document with stable rule IDs and a parameter table, a code-side rule registry, and a conformance test that diffs the two and requires at least one test per rule ID.

**Primary recommendation:** Implement Tier 1 as four pure modules (`structure.py`, `levels.py`, `breakouts.py`, `alignment.py`) plus `params.py` and `rules.py` under `engine/ta/`, computed on demand (not persisted, except that the Phase 20 `ta_pivots` writer is finally wired into the daily engine); bump `TA_ENGINE_VER` to `1.1.0`; extend the walk-forward harness with a future-perturbation mode and new mutants; document rules in `policy/ta-structure.md` and enforce policy/code parity by test.

## Architectural Responsibility Map

VINN's tiers are the four planes, not web tiers.

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Swing labelling, trend, BOS/CHoCH | Compute plane (`engine/ta/`) | — | Pure function of confirmed pivots and closes; no LLM may derive it |
| S/R zone clustering and metrics | Compute plane | — | Numeric clustering; LLM would hallucinate ranges |
| Breakout classification | Compute plane | — | Close/volume/ATR arithmetic |
| Cross-timeframe alignment | Compute plane | — | Rule table over per-timeframe states |
| Pivot persistence (`ta_pivots`) | State plane (Postgres, derived) | Compute plane writer | Derived data; Phase 20 D-01. Only `engine/ta/store.py` touches it |
| Rule documentation | Judgment/policy plane (`policy/*.md`, git) | — | Authoritative human-readable rules; read by A2 later via `read_policy` |
| Exposure to A2 / MCP | Not this phase | Phase 25 | No new MCP tool here |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | 3.13 | engine | project stack [VERIFIED: python3 --version 3.13.13] |
| `decimal.Decimal` | stdlib | prices, zone edges, distances | `engine/ta/` is Decimal-exact; floats only inside numpy/talib boundary, stored/emitted prices come from Decimal bar fields (`pivots.py` precedent) |
| numpy | already pinned | float boundary for ATR/volume MA | used in `pivots.py` [VERIFIED: codebase] |
| `ta-lib` | `>=0.7.1,<1` | `ATR`, `SMA` on weekly/monthly `TimeframeBar` arrays | same calls as `compute_from_bars`, so daily and higher-timeframe definitions match [VERIFIED: pyproject.toml, indicators.py] |
| pytest 9.1.1 + syrupy 5.x | existing | tests and golden snapshots | project standard [VERIFIED: pyproject.toml] |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `engine.ta.pivots` / `engine.ta.timeframes` / `engine.ta.store` | Phase 20 | pivots, bars, as-of accessor | all Tier 1 inputs |
| `engine.compute.indicators.compute_from_bars` | existing | daily `atr14`, `vol_ratio`, `sma200`, `high_52w`, `low_52w` | daily series only; do not edit it (would move `ENGINE_VER`) |
| `engine.tests.walk_forward` | Phase 20 | harness | extend, do not fork |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Hand-written 1-D gap clustering | scikit-learn DBSCAN / KDE / scipy `find_peaks` | New heavy dependency, tie-breaking and float nondeterminism, harder to document as a rule; 1-D sorted-gap clustering is ~30 lines, exact, and fully explainable `[ASSUMED]` |
| On-demand compute | New `ta_structure`/`ta_levels` tables | Second copy to invalidate when `adj_factor` changes (D-07 rationale); no Phase 21 consumer reads it. Defer until Phase 25 proves a read-latency need |
| Params in `params.py` | Tunables in a policy YAML | Phase 20 rejected tunables for k (overfitting invitation); keep params in code, mirror them in the policy doc, test parity |

**Installation:** none. No new dependencies. `[VERIFIED: pyproject.toml]`

**Version verification:** no new packages are introduced, so no registry check applies.

## Architecture Patterns

### System Architecture Diagram

```
 ohlcv + adj_factor --(adjusted_bars)--> AdjustedBar[]  --(to_timeframe: daily|weekly|monthly,
 trading_days oracle                                       closed bars only, as_of)--> TimeframeBar[]
                                                                    |
                         detect_pivots + confirmed_as_of  <---------+---------> ATR14 / vol_ratio / SMA200 / 52w
                         (live: ta_pivots via pivots_as_of)                    (talib on the same bars)
                                    |                                                   |
                                    v                                                   |
                    structure.py: swing labels HH/HL/LH/LL/EH/EL -> trend              |
                                    |  \                                                |
                                    |   +--> BOS / CHoCH events (close vs last confirmed swing)
                                    v                                                   |
                    levels.py: pivot prices --gap-cluster (ATR tol)--> zones <----- sma200, 52w H/L,
                       + touches, strength, last_tested, distance                  prior breakout levels
                                    |                                                   |
                                    v                                                   |
                    breakouts.py: close beyond zone edge -> lifecycle ------------------+
                       developing | confirmed | weak | failed  (vol_ratio, ATR distance, follow-through)
                                    |
                      (one TimeframeEvidence per timeframe)
                                    v
                    alignment.py: daily + weekly + monthly states -> alignment label + conflicts
                                    v
                    TAEvidence (frozen dataclass, JSON-serialisable) --> CLI dump / golden snapshot
                                    (Phase 25 later wraps this for A2; nothing persists it)
```

### Recommended Project Structure
```
engine/ta/
├── params.py        # every Tier 1 constant (Decimal), one place; edits bump TA_ENGINE_VER
├── rules.py         # RULES registry: rule_id -> one-line statement (parity-tested vs policy doc)
├── indicators.py    # tf-generic atr14 / vol_ratio / sma over TimeframeBar (talib, same defs as daily)
├── structure.py     # swing labels, trend, BOS/CHoCH events
├── levels.py        # candidate sources, clustering, zone metrics
├── breakouts.py     # event detection and lifecycle classification
├── alignment.py     # per-timeframe summary + cross-timeframe label
├── evidence.py      # compute_ta_evidence(bars, trading_days, as_of) -> TAEvidence (pure)
└── store.py         # (existing) + nothing new except daily-pipeline wiring helper if needed
policy/ta-structure.md        # rule IDs + parameter table (human, git-authoritative)
engine/tests/test_ta_structure.py, test_ta_levels.py, test_ta_breakouts.py,
             test_ta_alignment.py, test_ta_policy_parity.py, test_ta_tier1_walk_forward.py
```

### Pattern 1: Swing labelling and trend (TA-02)
**What:** Take confirmed pivots in `formation_date` order. Label each high against the previous confirmed high (HH / LH / EH) and each low against the previous confirmed low (HL / LL / EL), independently per kind. EH/EL when `|delta| <= EQUAL_TOL_ATR x ATR(tf)` at the pivot's confirmation bar. Trend: bullish iff last high is HH and last low is HL; bearish iff LH and LL; else sideways; `insufficient_data` when fewer than two confirmed highs or two confirmed lows. Report `sequence` (last N labels in formation order), each with `confirmed_date`.
**When to use:** every timeframe, identical rule.
**Why per-kind, not alternating:** raw k=2 fractals do not strictly alternate (two highs can be adjacent with no low between); forcing alternation needs a tie-break rule that adds parameters. Per-kind comparison needs none. `[ASSUMED]`
**Disclosure:** each label carries `confirmed_date`, and the evidence reports `lag_sessions` between the formation and confirmation, so A2 can later say "confirmed 2 sessions after it printed" (PITFALLS Pitfall 5, point 5).
```python
# Source: derived from engine/ta/pivots.py conventions (this repo)
def label_swings(pivots: Sequence[Pivot], atr_at: Callable[[dt.date], Decimal | None]) -> list[LabeledSwing]:
    ...  # pivots are already confirmed_as_of(as_of); caller guarantees it
```

### Pattern 2: BOS / CHoCH as a replayed state machine (TA-03)
**What:** Replay bars in order. At bar `t` the known swings are those with `confirmed_date < closed_on(t)` (strictly before; a pivot confirmed on `t` cannot yet be broken by `t`'s close, and by construction cannot be on the confirming bar anyway). Using the trend at `t`:
- `BOS` = close beyond the last confirmed swing in the direction of the prevailing trend (bullish trend: `close > last confirmed swing high`; bearish: `close < last confirmed swing low`).
- `CHoCH` = close beyond the opposing protected swing (bullish trend: `close < last confirmed swing low`; bearish: `close > last confirmed swing high`).
- Close-based only (wicks do not count), matching the request's "price closing beyond the level".
- Each swing level is consumed once: key `(kind, formation_date)`. A level already broken does not re-fire.
- In `sideways`/`insufficient_data` no BOS/CHoCH is emitted; range breaks belong to the zone breakout analysis (Pattern 4). Flag for operator approval. `[ASSUMED]`
- Event payload: `type`, `direction`, `level_price`, `level_formation_date`, `level_confirmed_date`, `broken_on` (bar `closed_on`), `close`, `bars_ago`. `trend` stays label-derived (lagging); `last_break` is reported beside it so "bullish trend with a bearish CHoCH 3 bars ago" is expressible. Do not mutate `trend` from a CHoCH, otherwise there are two competing definitions of trend.
**Replay is essential:** computing events only from the final pivot list at `as_of` would use pivots that were not yet known at earlier bars, so the event history would differ from what a live run saw. Replay with pivot availability gated per bar, which also makes events walk-forward-stable by construction.

### Pattern 3: Zone clustering (TA-04)
**Candidate sources (each tagged):** confirmed pivot highs/lows (`pivot_high`/`pivot_low`), `sma200` (daily only, flagged `dynamic`), 52-week high/low (daily only, via `window_52w_bounds` semantic: `None` when the window is not fully covered, never a shortened window), prior breakout/breakdown levels from Pattern 4 (`broken_level`). The "other levels" in the request (round numbers, volume profile) are not recommended in v1: no data-backed rule.
**Algorithm:** sort candidate prices ascending; start a cluster; append the next price when `price - cluster_min <= CLUSTER_WIDTH_ATR x ATR(tf)` (anchor-to-min, not chain-to-previous, so a staircase cannot snowball into one giant zone); otherwise close the cluster. Zone range = `[min, max]` of members. A zone built from one member is widened to `+/- SINGLE_SOURCE_HALF_BAND_ATR x ATR` and flagged `band_basis: "atr"`; `price_low < price_high` is an invariant tested for every zone (criterion 3: never a single IDR value). The dynamic SMA200 level is a band around today's SMA200, `source: "sma200"`.
**Metrics:**
- `type`: `support` if zone upper edge < last close, `resistance` if zone lower edge > last close, `contested` if the close is inside. Role reversal needs no special case: a broken resistance zone sits below price and is therefore support, with `source` including `broken_level`.
- `touch_count`: distinct visits. A touch is a bar whose `[low, high]` intersects the zone; consecutive touching bars (and any run separated by fewer than `TOUCH_COOLDOWN_BARS`) count once. Pivot members count as touches.
- `source`: sorted tuple of source tags (a cluster of pivots plus 52w high is `("52w_high", "pivot_high")`).
- `last_tested`: `closed_on` date of the most recent touch. `distance_from_price`: signed percent from last close to the nearest zone edge, plus the same in ATR units.
- `strength`: do NOT emit a pseudo-probability. Emit an integer points breakdown (touches, recency, source diversity, timeframe) and an ordinal `weak|moderate|strong` from fixed documented cut-offs. Decomposable, consistent with PITFALLS Pitfall 6 and the Phase 22 "decomposable confidence" requirement. `[ASSUMED]`
- Cap the number of zones returned (nearest N above and below price, e.g. 3 each) so A2 later is not flooded (PITFALLS Pitfall 7).
**Look-ahead rule:** zones as of `d` use only pivots confirmed by `d` and bars `<= d`. Touches after `d` do not exist.

### Pattern 4: Breakout / breakdown lifecycle (TA-05)
**Trigger:** first close beyond a zone edge (`close > zone.high` for a breakout through resistance, `close < zone.low` for a breakdown through support), where the zone was already established at the bar before (zones computed from data `< t`, so the breaking bar cannot create or move its own zone).
**Quality measures at the trigger bar:** `vol_ratio` (volume / 20-bar volume SMA incl. current bar, identical to `indicators.vol_ratio`), `distance_beyond` = `(close - edge) / ATR`, and follow-through over the next `FOLLOW_THROUGH_BARS` bars of the same timeframe.
**States (mutually exclusive, exhaustive for a triggered event):**
- `developing`: triggered, follow-through window not yet complete, and no close back through the edge.
- `failed`: any close back at or inside the broken edge within the window.
- `confirmed`: window complete, price held beyond the edge, `vol_ratio >= BREAKOUT_VOL_RATIO_MIN` and `distance_beyond >= BREAKOUT_DIST_ATR_MIN`.
- `weak`: window complete, price held, but volume or distance criteria not met.
Status is a function of data up to `as_of`; it legitimately changes as bars arrive (developing becomes confirmed/weak/failed). That is evolution, not repainting, and the harness mode in Pattern 6 is built for it. After the window the record is terminal for Phase 21. Later invalidation of a confirmed breakout is Phase 23's failed-breakout work (TA-17); boundary question logged below.
**Volume on weekly/monthly:** same definition over tf bars; for illiquid tickers with `vol_ma20 == 0` the ratio is `None` and classification falls to `weak` rather than inventing a number. `[ASSUMED]`
**Retest:** the request lists "retest of a broken level" but no roadmap criterion requires it. Cheap to include as a field on the event (`retest: none|tested_held|tested_failed`, price returned to the broken zone after the window). Recommend including; planner decision.

### Pattern 5: Cross-timeframe alignment (TA-07)
Per timeframe, summarise `{trend, last_break, nearest_support_zone, nearest_resistance_zone, as_of_bar, provisional, status}`. `as_of_bar` is the last closed bar date and weekly/monthly carry how many sessions old it is (D-05: evidence lags until the period closes, and PITFALLS says the summary must say so rather than treat partial data as final).
Alignment label from a fixed decision table over `(monthly, weekly, daily)` trends, e.g. `aligned_bullish`, `aligned_bearish`, `bullish_short_term_with_higher_timeframe_resistance` (daily and weekly bullish, nearest monthly or weekly resistance zone within `MTF_NEAR_ATR` of price in higher-timeframe ATR), `bearish_short_term_with_higher_timeframe_support`, `daily_counter_trend_to_higher_timeframe`, `mixed`, `insufficient_data`. Plus an explicit `conflicts` list (e.g. `daily_bullish_vs_weekly_bearish`). Enumerate the table in the policy doc and test it exhaustively: 4 states cubed (bullish/bearish/sideways/insufficient) = 64 combinations, every one must map to exactly one label (a generated test, no hand-picking). Insufficient history is real: CBDK listed 2025-01, so it has roughly 20 monthly bars. `monthly: insufficient_data` is a normal outcome and must not poison the label.
SMA200 and 52-week levels are daily-sourced only and appear in the daily zone set; the "higher-timeframe resistance" test uses weekly/monthly pivot zones.

### Pattern 6: Walk-forward harness, second mode (success criterion 5)
The existing `assert_pivots_walk_forward` compares sets of immutable facts. Tier 1 needs two additions in `engine/tests/walk_forward.py`:
1. `assert_events_walk_forward(event_fn, ..., known_on=lambda e: e.<date>)`: for each as-of `d`, truncated recompute must equal the full-history events with `known_on <= d` (immutable events: swing labels, BOS/CHoCH, breakout trigger identity (level, trigger date)).
2. `assert_future_invariant(fn, bars, trading_days, dates, perturb)`: for each `d`, run `fn` on truncated data, then run `fn` on `bars[:d] + perturbed_future` (future bars replaced with an adversarial tail, e.g. extreme spike, reversed prices) with `as_of=d`; outputs must be equal. This is the right test for stateful outputs (zone set, breakout status, alignment label) that cannot be compared to a "final answer" because they correctly differ by date. A function that peeks at `bars` after `as_of` fails immediately. Note `to_timeframe` already filters `ts <= as_of`, so the perturbation test also guards every new module that accepts raw bars.
New mutants (in-test, must be proven to FAIL, run in CI like the Phase 20 ones, D-09): structure using unconfirmed pivots (formation-date keyed); zone clustering that includes a pivot confirmed after `d`; breakout classifier that reads follow-through bars beyond `as_of`; alignment that treats the in-progress week as closed; BOS check that counts the confirming bar itself.
Runtime: Phase 20 budget is about 30 s for the quick suite. Each Tier 1 evaluation over 250 as-of dates x 3 tickers x 3 timeframes must stay hermetic and fast; use the committed 5y fixtures (`engine/tests/fixtures/ta/*_5y.json`) and restrict full-depth replays to daily plus a decimated date list for weekly/monthly if runtime bites. `[ASSUMED]` (not yet measured)

### Pattern 7: "Documented rules are what the code implements" (success criterion 2)
Mechanism, not assertion:
1. `policy/ta-structure.md` states rules with stable IDs (`STRUCT-01`, `BOS-01`, `CHOCH-01`, `ZONE-01`.., `BRK-01`.., `MTF-01`..) and a fenced parameter table `name | value`.
2. `engine/ta/rules.py` holds `RULES: dict[str, str]` and `engine/ta/params.py` holds the constants.
3. `test_ta_policy_parity.py` parses the markdown and asserts: set of rule IDs equals `RULES` keys; parameter table equals `params.py` values exactly; every rule ID appears in at least one test (scan tests for the ID in a docstring/marker or a `@pytest.mark.rule("BOS-01")`); and a synthetic fixture per rule exercises the positive and negative case.
4. Rule or parameter change requires a `TA_ENGINE_VER` bump, enforced by the existing payload snapshot (extend it with Tier 1 output).
This copies the repo's own precedents (`RATIO_ENGINE_VER` + registry snapshot, trigger `ruleset_lock.json`, D-03 source scans) rather than inventing a pattern. Check whether `read_policy`'s enumerated `PolicyName` Literal must gain the new doc so A2 can cite it later (`mcp_servers/idx_journal/tools/reads.py`); adding it is Phase 25's concern but the file location should be chosen now. `[VERIFIED: reads.py uses an enumerated Literal and fixed path dict]`

### Pattern 8: Persistence and pipeline wiring
- Do NOT persist Tier 1 output. It is a pure function of `ohlcv`, `adj_factor`, the trading calendar and `ta_pivots`/recomputed pivots. A stored copy would be a second home that goes stale on every `adj_factor` recompute (Phase 20 D-07, CLAUDE.md no-dual-write). `[ASSUMED]`, flag as a decision.
- Phase 20 explicitly deferred "daily-pipeline wiring (`scripts/daily_engine.py`) ... to Phase 21, when the first TA consumer exists." Add a `ta_pivots` DATA step after `indicators` in `DATA_STEPS` (it needs adjusted bars, which `adjust` and `indicators` establish first), wrapped like the other steps so a failure is recorded and the brief is still written. Re-check that adding a step does not disturb `test_daily_pipeline_steps.py` expectations and the run-log step names. `[VERIFIED: DATA_STEPS order seen in scripts/daily_engine.py lines 276-281]`
- Live consumers read pivots only via `engine.ta.store.pivots_as_of`; pure functions and tests use the in-memory twin `confirmed_as_of`. The evidence builder should accept pivots as a parameter so tests and live paths share one code path, and a test should assert the twin and the accessor agree (Phase 20 already has twin-equality tests in `test_ta_store.py`).
- `compute_ta_evidence` needs a thin I/O shell (`compute_ta_evidence_for(conn, ticker, as_of)`) mirroring `compute_ta_pivots`, plus a CLI `python -m engine.ta.evidence --tickers BBCA --as-of ...` that prints JSON for operator inspection. Validate ticker with the existing `^[A-Z]{4}$` regex via store helpers.

### Anti-Patterns to Avoid
- **Reading `formation_date` for as-of logic.** The D-03 source scan fails any module outside `FORMATION_DATE_ALLOWLIST`. Structure labelling legitimately needs formation order and the swing's own date. The test file comment anticipates this ("a Phase 21+ module that needs formation_date for NON-as-of purposes (e.g. labelling swing order) is added here with a comment"). Add `engine/ta/structure.py` (and `levels.py` only if needed) with a justification comment. Availability checks must still use `confirmed_date`. Alternative with no allowlist growth: add `swing_order(pivots)` to `engine/ta/pivots.py` (already allowlisted) and have modules consume the ordered list. Prefer the alternative when it suffices, since it keeps the allowlist small. `[VERIFIED: test_ta_pivots.py lines 163-168]`
- **Using wicks or unconfirmed pivots for BOS.** Close-based only; swings must be confirmed.
- **Chain clustering** (merge when within tolerance of the previous price): zones balloon across a staircase. Anchor to cluster min.
- **Mutating `trend` on CHoCH**, creating two trend definitions.
- **Reporting a level as a bare price.** The dataclass should not even have a `price` field for zones, only `price_low`/`price_high`.
- **Recomputing indicators with different definitions on weekly/monthly.** Same `talib` calls, same windows (ATR 14, volume MA 20). Weekly "20" means 20 weeks; a monthly ATR14 needs 14 months, so most tickers have insufficient monthly history. Return `None`/`insufficient_data`, never a shortened window (precedent: `window_52w` returns `None` for partial coverage).
- **Adding a nondeterministic dependency** (sklearn/scipy) or iteration over unordered sets. Sort explicitly with a total order tie-break.
- **Emitting prose or recommendations.** Enumerated labels and numbers only.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Weekly/monthly bars | New resampler or `pandas.resample` | `engine.ta.timeframes.to_timeframe` | Closed-only, holiday-correct, adjusted-basis, replay-gated (Phase 20) |
| Pivot detection / confirmation | New swing detector | `detect_pivots`, `confirmed_as_of`, `store.pivots_as_of` | k=2, `confirmed_date` semantics settled and tested |
| ATR, SMA, volume MA | Own rolling math | `talib.ATR/SMA` exactly as `indicators.compute_from_bars` | Same definitions across timeframes; matches stored daily values |
| 52-week bounds | Row-count window | `indicators.window_52w_bounds` semantics | Handles Lebaran gaps, suspensions, returns `None` on partial coverage |
| Adjusted prices | Anything touching `Adj Close` | `adjust.adjusted_bars` | CLAUDE.md: never trust vendor adjustment |
| Walk-forward replay | Ad hoc truncation loops | `engine/tests/walk_forward.py` (extend) | Four mutants already prove it bites |
| Version gate | New digest mechanism | `test_ta_engine_ver.py` payload + `{ta_engine_ver, engine_ver}` snapshots | TA-23 mechanism exists |
| Statistical clustering libs | sklearn/DBSCAN/KDE | ~30-line sorted-gap clustering | Determinism, explainability, no dependency |

**Key insight:** every hard part of Tier 1 (confirmation lag, closed bars, adjusted basis, version discipline, leak detection) is already solved by Phase 20. The new work is rule design and proving the rules are what the code does.

## Runtime State Inventory

Not a rename/refactor/migration phase. Omitted. The one runtime-state touchpoint is the live `ta_pivots` table on Neon (already applied and stamped `ta_engine_ver=1.0.0` for BBCA, BBRI, CBDK, PANI, PTRO, AMMN, RAJA as of 2026-09-10). Phase 21 does not change pivot semantics, so those rows stay valid; bumping `TA_ENGINE_VER` to 1.1.0 for a minor (output added) change makes existing rows carry a stale stamp. Decide: re-run `python -m engine.ta.store` after the bump (full per-ticker replace, idempotent) as an operator step, or note that the pivot payload is unchanged. `[VERIFIED: 20-09-SUMMARY.md]`

## Common Pitfalls

### Pitfall 1: Structure computed from the final pivot list (repainting)
**What goes wrong:** BOS/CHoCH history differs from what a live run on that date would have said.
**Why:** a break at bar `t` evaluated against pivots that were confirmed after `t`.
**How to avoid:** replay bar by bar with `confirmed_date < closed_on(t)` gating; future-perturbation test; mutant "unconfirmed pivots".
**Warning signs:** a historical structure label changes when new data is appended.

### Pitfall 2: Breakout status mistaken for repainting, or hiding genuine repainting
**What goes wrong:** either the harness falsely fails on legitimate status evolution, or a real leak is excused as evolution.
**How to avoid:** separate immutable facts (trigger date, level, zone at trigger) from evolving status; walk-forward-compare the former, future-perturbation-test the latter.

### Pitfall 3: Zone chaining and tolerance overfit
**What goes wrong:** one huge zone spanning a trend, or tolerances tuned on BBCA that misbehave on CBDK (about 3% daily moves vs BBCA about 1.15% per Phase 5 calibration notes).
**How to avoid:** ATR-relative tolerances (not fixed percent), anchor-to-min clustering with a max width, single parameter set across all tickers, and a cross-ticker sanity test (zone width in ATR bounded; zone count per timeframe within a plausible range). Phase 22 will treat implausible firing rates as threshold bugs; apply the same discipline here with a measured zones-per-ticker and breakout-rate report from the first real run. `[CITED: .planning/research/PITFALLS.md Pitfall 6 and 8]`

### Pitfall 4: Unreliable ATR/volume on low-priced or illiquid IDX tickers
**What goes wrong:** zero-volume days, flat bars (`high == low`), and low prices where one tick is a large percentage make ATR tiny and zones degenerate; strict fractals (`>` not `>=`) skip equal highs.
**How to avoid:** enforce a minimum zone half-width (a documented floor such as a percent of price) and a `None` volume ratio on zero MA; test a synthetic flat-bar series. IDX tick sizes vary by price band, so a tick-based floor is plausible, but adjusted prices no longer sit on the tick grid, so prefer a percent floor. Tick table not verified this session. `[ASSUMED]`

### Pitfall 5: Weekly/monthly mixing adjustment regimes or spanning ARA/ARB regime changes
**What goes wrong:** a higher-timeframe ATR or zone spanning a regime boundary (April 2025 asymmetric band change) blends two volatility ceilings.
**How to avoid:** Phase 20 already proved adjusted-basis correctness at weekly/monthly (replay gate, `ta-ca-replay` CI step). For Tier 1 either accept and document ATR blending as a known limitation, or flag zones whose lookback spans the regime boundary. Pluang research noted a stale ARB regime in the repo; no regime table was found in `infra/schema.sql` (grep for `price_band` found nothing), so the practical choice is to document the limitation. `[VERIFIED: grep found no price_band in schema.sql]`

### Pitfall 6: Provisional higher-timeframe evidence presented as current
**What goes wrong:** a daily run on Wednesday reports weekly structure that is really last week's.
**How to avoid:** every timeframe block carries `as_of_bar`, `sessions_since_bar_close`, and `provisional` (true whenever the in-progress period has already started trading; the structure shown excludes it). Test mid-week, month-end and holiday-shortened-week as-of dates.

### Pitfall 7: A2-bound evidence volume
**What goes wrong:** richer output makes later A2 prose longer and more confident without being more correct (PITFALLS Pitfall 7).
**How to avoid:** keep the Tier 1 payload small and bounded now (cap zones, last N swings, last K events); no prose fields; leave the bundling to Phase 25.

### Pitfall 8: Silent version drift
**What goes wrong:** a threshold edit without a `TA_ENGINE_VER` bump.
**How to avoid:** extend the payload snapshot to include Tier 1 output on BBCA; Phase 20 proved the gate bites. Bump to `1.1.0` (minor: outputs added) in the same commit that adds them. Known quirk from 20-08: bumping `ENGINE_VER` also moves the payload snapshot; and the tamper test leaves a `.1` snapshot entry to delete after regeneration.

## Code Examples

### Frozen output types (sketch)
```python
# Source: engine/ta/types.py conventions (frozen, hashable, Decimal)
@dataclass(frozen=True)
class Zone:
    timeframe: Timeframe
    type: Literal["support", "resistance", "contested"]
    price_low: Decimal            # invariant: price_low < price_high, always
    price_high: Decimal
    strength_points: tuple[tuple[str, int], ...]   # decomposable
    strength: Literal["weak", "moderate", "strong"]
    touch_count: int
    sources: tuple[str, ...]      # sorted
    last_tested: dt.date | None
    distance_pct: Decimal         # signed, from last close to nearest edge
    distance_atr: Decimal | None
```

### Future-invariance test shape
```python
# Source: pattern proposed here; builds on engine/tests/walk_forward.truncate
def assert_future_invariant(fn, bars, trading_days, dates, perturb):
    for d in dates:
        tb, td = truncate(bars, trading_days, d)
        clean = fn(tb, d, td)
        poisoned = fn(tb + perturb(bars, d), d, trading_days)   # future bars replaced/garbled
        if clean != poisoned:
            raise WalkForwardViolation(f"{d}: output depends on data after as_of")
```

### Gap clustering (anchor-to-min)
```python
# Source: proposed rule ZONE-02 (this research); deterministic, no dependency
def cluster(prices: Sequence[Decimal], width: Decimal) -> list[list[Decimal]]:
    out: list[list[Decimal]] = []
    for p in sorted(prices):
        if out and p - out[-1][0] <= width:
            out[-1].append(p)
        else:
            out.append([p])
    return out
```

## Proposed rule set and starting parameters

All values are `[ASSUMED]` starting points, to be fixed in `params.py`, mirrored in `policy/ta-structure.md`, and reviewed against the first real-ticker run. They are deliberately few and ATR-relative so they are not tuned per ticker.

| Parameter | Start | Used by |
|-----------|-------|---------|
| `EQUAL_TOL_ATR` | 0.10 | EH/EL labelling |
| `CLUSTER_WIDTH_ATR` | 0.75 | zone cluster width cap |
| `SINGLE_SOURCE_HALF_BAND_ATR` | 0.25 | one-member / SMA200 / 52w band |
| `MIN_ZONE_HALF_WIDTH_PCT` | 0.25% of price | degenerate-ATR floor |
| `TOUCH_COOLDOWN_BARS` | 3 | touch de-duplication |
| `MAX_ZONES_PER_SIDE` | 3 | payload bound |
| `BREAKOUT_VOL_RATIO_MIN` | 1.5 | confirmed vs weak |
| `BREAKOUT_DIST_ATR_MIN` | 0.5 | confirmed vs weak |
| `FOLLOW_THROUGH_BARS` | 3 (same-timeframe bars) | developing window |
| `MTF_NEAR_ATR` | 2.0 (higher-timeframe ATR) | "near higher-timeframe resistance" |
| `MIN_SWINGS_PER_KIND` | 2 | trend, else `insufficient_data` |

The existing `vol_ratio` triggers calibrated `T_VOLUME` at 3.0x after tuning (Phase 5), so 1.5x for breakout confirmation is a confirmation bar, not an anomaly bar. `[CITED: engine/triggers/thresholds.py comments]`

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Pivot as "known" at formation | Pivot known at `confirmed_date` | Phase 20 | All Tier 1 gating keys off it |
| Snapshot-only golden tests | Walk-forward + future-perturbation + mutants | Phase 20, extended here | Detects repainting, not just determinism |
| Fixed percent S/R tolerance | ATR-relative tolerance | convention | Comparable across BBCA (about 1.15% daily) and CBDK (about 3%) |

**Deprecated/outdated:** `pandas-ta` (repo deleted) and `pandas 3.x` remain excluded per CLAUDE.md; nothing in Tier 1 needs pandas at all.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Per-kind swing comparison (no forced alternation) is acceptable for HH/HL/LH/LL | Pattern 1 | Different labels than a conventional alternating-swing reader expects; operator may prefer alternation |
| A2 | Trend = last high label and last low label only (one-pair rule) | Pattern 1 | Flips faster than a 3-swing rule; more whipsaw |
| A3 | BOS/CHoCH emitted only when trend is bullish/bearish, not in sideways | Pattern 2 | Range breaks left to the zone breakout layer; user may want a range-break event |
| A4 | Close-based breaks, level consumed once per swing | Pattern 2 | Wick-based users disagree |
| A5 | Tier 1 output computed on demand, not persisted | Pattern 8 | If Phase 25 needs fast reads, a table gets added later (small cost) |
| A6 | Starting parameter values in the table above | Proposed rule set | Zones too wide/narrow, breakout rate implausible; mitigated by first-run firing-rate report |
| A7 | Strength as ordinal from points, not a score | Pattern 3 | Operator may want a numeric score; Phase 24 composite score is separately gated |
| A8 | `failed` breakout is a terminal lifecycle state in Phase 21 within the follow-through window, with Phase 23 owning linkage to structure state | Pattern 4 | Overlap/duplication with TA-17 if boundaries are drawn differently |
| A9 | Retest field included as optional | Pattern 4 | Scope creep if operator does not want it |
| A10 | IDX tick-size bands make a tick-based floor adjacent to adjusted prices unreliable | Pitfall 4 | Minor; a percent floor is used instead |
| A11 | Test runtime acceptable with decimated weekly/monthly replay | Pattern 6 | CI slows; measure in Wave 0 |

## Open Questions (RESOLVED)

All seven are resolved in planning by adopting the recommendations below (decisions D-21-01..16 in 21-01-PLAN.md). Operator confirmation of the [ASSUMED] items (Q2, Q3, Q5) is gated at the 21-10 checkpoint.

1. **RESOLVED — Failed-breakout boundary with Phase 23 (TA-17).**
   - Known: TA-05 requires a `failed` class now; TA-17 later requires failed breakouts "linked back to the specific level and structure state they failed against."
   - Unclear: whether Phase 21 `failed` should already carry the structure-state link.
   - Recommendation: carry `level_zone_ref` and the trend at trigger time in the event now (cheap), leave volume/momentum qualification to Phase 23.
2. **RESOLVED — Should structure events fire in sideways trends?** Recommend no (A3). Operator confirmation wanted.
3. **RESOLVED — Persist or not?** Recommend no (A5). Confirm.
4. **RESOLVED — Policy doc name/visibility via `read_policy`.** Pick `policy/ta-structure.md`; wiring into `PolicyName` can wait for Phase 25.
5. **RESOLVED — Re-stamp live `ta_pivots` after the `TA_ENGINE_VER` bump?** Operator step; recommend yes (idempotent CLI).
6. **RESOLVED — Retest in or out?** Recommend in as an optional event field.
7. **RESOLVED — Insufficient monthly history.** About 60 monthly bars from a 5-year database and about 20 for CBDK: monthly pivots are few, so monthly trend is often `insufficient_data`. Accept, or add a documented rule that monthly needs at least two confirmed swings of each kind. Recommend the latter (already `MIN_SWINGS_PER_KIND`). Real data should be checked in Wave 0 before the label table is finalised.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | all | yes | 3.13.13 | — |
| `ta-lib`, numpy, pytest, syrupy | indicators, tests | yes (declared in pyproject; Phase 20 ran them) | ta-lib >=0.7.1 | — |
| Local Postgres / `--run-integration` | store integration tests | partial (20-06 used a scratch `pgserver`; no Docker) | — | hermetic fixtures cover Tier 1 itself; integration only for the pipeline step |
| Neon DB (`IDX_POSTGRES_DSN`) | live evidence CLI, `ta_pivots` re-stamp | operator-credentialed | — | fixtures for everything else |

Missing with no fallback: none. Tier 1 compute itself needs no network.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 + syrupy 5.x (existing) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]`, testpaths `engine/tests` |
| Quick run command | `uv run pytest engine/tests/test_ta_structure.py engine/tests/test_ta_levels.py engine/tests/test_ta_breakouts.py engine/tests/test_ta_alignment.py engine/tests/test_ta_policy_parity.py engine/tests/test_ta_tier1_walk_forward.py engine/tests/test_ta_engine_ver.py engine/tests/test_ta_pivots.py -q` |
| Full suite command | `uv run pytest -q` (add `--run-integration` with Postgres) |
| Known pre-existing failures | 2 in `test_phase9_coverage.py` (unrelated); "snapshot failed" lines from the intentional tamper test are expected `[VERIFIED: 20-08/20-09 summaries]` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TA-02 | Labels HH/HL/LH/LL/EH/EL and trend on synthetic zigzags with known answers; `insufficient_data` below 2 swings per kind; labels use only confirmed pivots | unit + golden | `pytest engine/tests/test_ta_structure.py` | no, Wave 0 |
| TA-02 | structure identical across truncation and future perturbation on BBCA/BBRI/CBDK 5y, daily/weekly/monthly | walk-forward | `pytest engine/tests/test_ta_tier1_walk_forward.py -k structure` | no, Wave 0 |
| TA-03 | BOS/CHoCH per rule ID on synthetic series (positive and negative per rule); level consumed once; confirming-bar close cannot break | unit | `pytest engine/tests/test_ta_structure.py -k "bos or choch"` | no, Wave 0 |
| TA-03 | Policy doc rule IDs and parameter table equal code registry and params; every rule ID referenced by a test | parity | `pytest engine/tests/test_ta_policy_parity.py` | no, Wave 0 |
| TA-04 | Zones always have `price_low < price_high`; clustering anchor-to-min; single-source band; touch de-dup; type by close; distance sign; sources sorted; zone cap | unit | `pytest engine/tests/test_ta_levels.py` | no, Wave 0 |
| TA-04 | zones as of `d` unchanged by future perturbation | walk-forward | `pytest ... -k levels` | no, Wave 0 |
| TA-05 | All four states reachable on synthetic breakouts (volume high/low, distance high/low, follow-through hold/fail); trigger bar cannot move its own zone | unit | `pytest engine/tests/test_ta_breakouts.py` | no, Wave 0 |
| TA-05 | trigger identity immutable under walk-forward; status future-invariant | walk-forward | `pytest ... -k breakout` | no, Wave 0 |
| TA-07 | All 64 trend triples map to exactly one label; provisional/as_of_bar correct mid-week, month-end, holiday week; insufficient monthly does not poison | unit (generated) | `pytest engine/tests/test_ta_alignment.py` | no, Wave 0 |
| TA-02..07 | Harness fails every new mutant (unconfirmed pivots, post-as_of zone member, follow-through peek, in-progress week as closed, confirming-bar BOS) | mutant | `pytest engine/tests/test_ta_tier1_walk_forward.py -k mutant` | no, Wave 0 |
| TA-23 | `TA_ENGINE_VER` 1.1.0; payload snapshot includes Tier 1 output; bump required for any param edit | snapshot | `pytest engine/tests/test_ta_engine_ver.py` | exists, extend |
| TA-01 (guard) | D-03 allowlist scan still green after new modules | source scan | `pytest engine/tests/test_ta_pivots.py -k allowlist` | exists |
| Pipeline | `ta_pivots` step added to `DATA_STEPS`, failure recorded and brief still written | integration/hermetic | `pytest engine/tests/test_daily_pipeline_steps.py engine/tests/test_daily_engine.py` | exists, extend |

### Sampling Rate
- **Per task commit:** the quick run command
- **Per wave merge:** `uv run pytest -q`
- **Phase gate:** full suite green (modulo the 2 known unrelated failures), mypy strict and ruff clean on `engine/ta/` and the new test files, before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `engine/tests/walk_forward.py`: add `assert_events_walk_forward` and `assert_future_invariant` (extend, keep existing API)
- [ ] `engine/tests/test_ta_tier1_walk_forward.py`: new mutants (must be proven to FAIL) and real-fixture runs
- [ ] Synthetic series builder in `engine/tests/ta_fixtures.py` (zigzag with known swings, breakout with controllable volume/distance, flat/illiquid, staircase for chain-clustering)
- [ ] `engine/ta/params.py`, `rules.py`, `policy/ta-structure.md` skeletons so parity test can exist first
- [ ] Measure: zones per ticker, breakout rate, BOS/CHoCH counts, monthly swing counts on the three 5y fixtures before fixing parameters
- [ ] Framework install: none

## Security Domain

`security_enforcement` is absent from `.planning/config.json`, so treated as enabled. This phase adds pure compute and no new network surface, endpoint, secret or MCP tool.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | — |
| V3 Session Management | no | — |
| V4 Access Control | no (no new tool exposed; Phase 25 will gate by allowlist) | — |
| V5 Input Validation | yes | CLI/store entry points validate ticker `^[A-Z]{4}$`, timeframe enum, `as_of` is a `date` not `datetime` (reuse store validators); parameterised SQL only |
| V6 Cryptography | no | — |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| SQL injection via ticker/date args to new CLI | Tampering | bound parameters and the existing validators in `engine/ta/store.py` |
| Output interpreted as advice/distribution | Information disclosure (regulatory) | no BUY/SELL/HOLD or valuation language, enum labels only; repo stays private; a banned-terms test over the output schema |
| Stale derived data presented as current | Repudiation/integrity | `as_of_bar`, `provisional`, `ta_engine_ver` on every block |

## Sources

### Primary (HIGH confidence)
- Codebase read this session: `engine/ta/{types,pivots,timeframes,store}.py`, `engine/compute/{indicators,version}.py`, `engine/tests/{walk_forward,ta_fixtures,test_ta_pivots}.py`, `infra/schema.sql` (indicators), `scripts/daily_engine.py` DATA_STEPS, `engine/triggers/{thresholds,version}.py`, `mcp_servers/idx_journal/tools/reads.py::read_policy`
- `.planning/phases/20-*/20-CONTEXT.md`, `20-01..09-SUMMARY.md`, `20-VALIDATION.md`
- `.planning/ROADMAP.md` (Phase 21-25), `.planning/REQUIREMENTS.md` (TA-02..07), `CLAUDE.md`
- `.planning/research/PITFALLS.md` Pitfalls 5, 6 (referenced), 7, 8
- `VINN Technical Analysis Enhancement — Implementation Request.md` Tier 1 sections

### Secondary / Tertiary
- None. No external library documentation was needed (no new dependencies). BOS/CHoCH, zone clustering and breakout parameter choices are design decisions drawn from common technical-analysis convention and are `[ASSUMED]`; no authoritative external specification of "BOS/CHoCH" exists to verify against.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, no new dependencies; verified in-repo
- Architecture / integration points: HIGH, read directly
- Rule definitions and parameter values: MEDIUM-LOW, design proposals needing operator approval and first-run calibration
- Pitfalls: HIGH for lookahead/version/adjustment (documented in repo research), MEDIUM for IDX illiquidity specifics

**Research date:** 2026-10-07
**Valid until:** stable internal codebase; re-verify if Phase 20 modules or `walk_forward.py` change before planning (30 days)
