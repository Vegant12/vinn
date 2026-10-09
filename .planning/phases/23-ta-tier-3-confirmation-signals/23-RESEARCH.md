# Phase 23: TA Tier 3 — Confirmation Signals - Research

**Researched:** 2026-10-09
**Domain:** Deterministic technical-analysis evidence (volume confirmation, RSI/MACD divergence, failed breakouts, momentum/structure conflicts) built on the existing Phase 20-22 TA compute plane
**Confidence:** HIGH on architecture and reuse points (read from the real code); MEDIUM on rule shapes (standard, from FEATURES.md research); LOW on every numeric threshold (all `[ASSUMED]`, need Wave-0 measurement and operator sign-off, exactly as Phase 22 did)

<user_constraints>
## User Constraints (from CONTEXT.md)

No CONTEXT.md exists for this phase (operator chose to continue without discuss-phase). Binding constraints therefore come from CLAUDE.md, ROADMAP.md Phase 23 and REQUIREMENTS.md:

### Locked Decisions
- Phase goal: "Volume, divergence, failure and conflict evidence that qualifies what Tiers 1-2 detected — exposed as structured evidence and never resolved into a directional verdict."
- Success criteria (ROADMAP): (1) volume confirmation for breakouts, breakdowns, pattern confirmations, trend strength, exhaustion, consolidation contraction, reusing existing `vol_ma20`/`vol_ratio`/`obv`/`adtv20_idr` rather than recomputing; (2) bullish/bearish RSI and MACD divergence over confirmed swing points, never adjacent candles, passing the walk-forward harness; (3) failed breakouts/breakdowns linked to the specific level and structure state; (4) momentum-vs-structure conflicts as named structured evidence, no code path resolves a conflict into a directional conclusion.
- CLAUDE.md: LLMs never compute numbers code could compute; A-tier never rates; no BUY/SELL/HOLD, no valuation language; four planes with no boundary crossing; no dual-write; free tiers only; private repo.
- Inherited TA conventions (Phases 20-22): confirmed_date-only availability, close-based breaks, Decimal outputs with floats only inside the talib boundary, enum-only labels (no prose fields), frozen dataclasses with tuple collections, params in one file mirrored in a policy doc with a parity test, any numeric output change bumps `TA_ENGINE_VER`, computed on demand and never persisted (D-21-01).

### Claude's Discretion
- Everything else: module layout, rule IDs, thresholds, evidence type shapes, which swings feed divergence, the conflict taxonomy details.

### Deferred Ideas (OUT OF SCOPE)
- Hidden divergence (FEATURES.md 4.8: not in the brief's Tier 3 scope).
- Setups, scenarios, zones, composite score (Phase 24).
- A2 consumption, MCP bundled tools `get_technical_setup` / `get_technical_levels`, citation-resolver extension (Phase 25).
- Persisting Tier 3 evidence to Postgres (D-21-01: on-demand only).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TA-15 | Volume confirmation for breakouts, breakdowns, pattern confirmations, trend strength, exhaustion, consolidation contraction, reusing vol_ma20/vol_ratio/obv/adtv20_idr | `TimeframeIndicators.vol_ratio` already exists per timeframe; `BreakoutTrigger.vol_ratio` is recorded at trigger; `PatternRecord.confirmed_index` gives the confirmation bar; `talib.OBV` and `compute.indicators.adtv20_idr` are the existing primitives. New module `engine/ta/volume.py` plus a small per-timeframe OBV/ADTV helper. |
| TA-16 | RSI and MACD bull/bear divergence over confirmed swings, never adjacent candles | `engine/ta/swings.py` settled reversal-scale swings (immutable, ATR-zigzag over confirmed k=2 pivots); RSI14/MACD via the same talib calls as `compute_from_bars`; walk-forward harness in `engine/tests/walk_forward.py`. New module `engine/ta/divergence.py`. |
| TA-17 | Failed breakouts/breakdowns linked to level and structure engines | Tier 1 `BreakoutEvent` (status `failed` only inside the follow-through window, D-21-04 explicitly defers later invalidation to this phase), `Zone` bands, `StructureEvent`, `trend_by_bar`. New module `engine/ta/failures.py`, additive only; Tier 1 statuses must not change. |
| TA-18 | Momentum/structure conflicts as structured evidence, never resolved | Enumerated truth table over already-computed typed fields; mirrors PAT-06 ("listed, never resolved") and MTF-04 naming. New module `engine/ta/conflicts.py`. |
</phase_requirements>

## Summary

Phase 23 is almost entirely composition over a mature compute plane. The code you build on (all read this session) is: per-timeframe closed bars (`TimeframeBar`, with adjusted `volume` and RAW IDR `value`), `compute_tf_indicators` (ATR14, `vol_ratio`, SMA200/52w on daily), `analyze_structure` (labelled swings, trend_by_bar, BOS/CHoCH replay), `build_zones`/`detect_breakouts` (zones, `BreakoutTrigger` immutable facts and `BreakoutEvent` evolving status), and the Phase 22 pattern lifecycle (`PatternRecord` with `confirmed_index`, significant swings in `PatternContext.reversal`). `compute_ta_evidence` assembles all of this into `TimeframeEvidence`, which already carries an optional `patterns` field added in Phase 22. Tier 3 follows the identical recipe: a new optional `confirmation` field on `TimeframeEvidence`, new pure modules under `engine/ta/`, a tunables file, a rules registry, a policy doc with a parity test, and a `TA_ENGINE_VER` minor bump (1.2.1 -> 1.3.0) with regenerated snapshots.

The only genuinely new numeric computation is RSI14, MACD(12,26,9) and OBV over weekly/monthly `TimeframeBar` series (the stored `indicators` row only exists daily, and `TimeframeIndicators` today holds only ATR14/vol_ratio/SMA200/52w). Use the same `talib` calls and parameters as `engine.compute.indicators.compute_from_bars` so a daily value equals the stored row (the same parity contract `engine/ta/indicators.py` already documents). `compute_from_bars` must never be edited (it would move `ENGINE_VER` snapshots). Do not widen `TimeframeIndicators` positionally; add a separate `TimeframeMomentum` dataclass in a new module.

The two design decisions that most affect plan shape: (a) divergence must use settled significant swings (the Phase 22 rule "the provisional tail is never an anchor") so that its identity facts are append-only and pass `assert_events_walk_forward`; its `detected -> confirmed/invalidated` status is evolving state and passes `assert_future_invariant` (the same two-mode split Phase 21 used for breakout triggers vs status). (b) "no code path resolves a conflict into a directional conclusion" must be enforced mechanically by tests (type/AST scans for forbidden field names and for any function that maps conflicts to a `Direction`/`Trend`), not by convention.

**Primary recommendation:** Add five pure modules (`volume.py`, `momentum.py`, `divergence.py`, `failures.py`, `conflicts.py`), one params file, one rules file, one policy doc, wire a single optional `confirmation: ConfirmationSet | None` into `TimeframeEvidence`, bump `TA_ENGINE_VER` to 1.3.0, and prove it with synthetic positive/negative fixtures, the two walk-forward modes, mutants, a bite-tested firing report on the three deep 5y fixtures, and a banned-vocabulary/no-verdict scan.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| RSI/MACD/OBV/ADTV series per timeframe | Compute plane (`engine/ta/momentum.py`) | — | Numbers computed by code (talib), never by an LLM; Decimal at the boundary |
| Volume confirmation of breakouts/patterns/trend/exhaustion/contraction | Compute plane (`engine/ta/volume.py`) | — | Pure functions over closed bars + Tier 1/2 outputs |
| Divergence detection | Compute plane (`engine/ta/divergence.py`) | — | Over settled swings from `swings.py` |
| Failed breakout/breakdown linkage | Compute plane (`engine/ta/failures.py`) | — | Additive over Tier 1 `BreakoutEvent`/zones/structure |
| Conflict naming | Compute plane (`engine/ta/conflicts.py`) | — | Enumerated truth table; listing only |
| Narrative explanation of conflicts | Judgment plane (A2, Phase 25) | — | Out of scope here; this phase only exposes evidence |
| Persistence | None (on demand) | State plane untouched | D-21-01: nothing persisted; no migration, no new table |
| Exposure via MCP | Deferred (Phase 25) | — | No existing TA MCP tool; Phase 25 builds bundled tools |

## Standard Stack

### Core (all already in the repo; no new dependency)
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| TA-Lib (`ta-lib`) | 0.7.1 [VERIFIED: `uv run python -c "import talib"` in repo env] | `talib.RSI(14)`, `talib.MACD(12,26,9)`, `talib.OBV` | Same calls as `engine/compute/indicators.py::compute_from_bars`; guarantees daily parity with the stored `indicators` row |
| numpy | repo-pinned | float arrays inside the talib boundary only | Existing convention (`engine/ta/indicators.py`) |
| Python `decimal` | stdlib | every emitted value | Existing convention; `_dec`, `PRICE_QUANT`, `RATIO_QUANT` imported from `engine.compute.indicators` |
| pytest + syrupy | 9.1.1 / 5.x [CITED: 22-VALIDATION.md] | unit, snapshot, walk-forward | Existing harness |
| mypy strict + ruff | repo-pinned (pyproject `[tool.mypy]`) | typing/lint on `engine/ta/` | Phase 22 sign-off gate |

### Supporting (existing internal reuse points)
| Module | Symbol | Use in Phase 23 |
|--------|--------|-----------------|
| `engine.ta.indicators` | `compute_tf_indicators`, `TimeframeIndicators.vol_ratio/atr14/sma200` | `vol_ma20`/`vol_ratio` are NOT recomputed: read `vol_ratio` (vol_ma20 is implicit and identical to `compute_from_bars`) |
| `engine.compute.indicators` | `adtv20_idr`, `_dec`, `PRICE_QUANT`, `RATIO_QUANT`, `FRACTAL_K`, `ADTV_WINDOW` | ADTV via the MEDIAN of RAW IDR `TimeframeBar.value` (never close*volume, never adjusted) |
| `engine.ta.swings` | `pattern_context`, `settled_by`, `significant_swings`, `PatternContext.reversal/raw` | divergence anchors |
| `engine.ta.structure` | `analyze_structure`, `StructureResult.trend_by_bar/events` | structure state for failure linkage and conflicts |
| `engine.ta.breakouts` | `detect_breakouts`, `BreakoutEvent`, `BreakoutTrigger`, `_REARM_LOOKBACK` | failure linkage; trigger `vol_ratio` already recorded at BRK-02 |
| `engine.ta.patterns` | `detect_patterns` -> `PatternRecord.confirmed_index`, `pattern_set` | pattern-confirmation volume; contraction window from anchors |
| `engine.ta.pattern_params` | `CONF_VOL_RATIO_HIGH` (2.0), `CONF_VOL_RATIO_LOW` (1.5); `params.BREAKOUT_VOL_RATIO_MIN` (1.5) | Reuse these as the volume ladder; do NOT introduce a third, inconsistent threshold set |
| `engine.tests.walk_forward` | `assert_events_walk_forward`, `assert_future_invariant`, `spike_future`, `crash_future`, `decimate`, `walk_forward_dates` | proof of TA-16 (and all Tier 3 outputs) |
| `engine.tests.ta_fixtures` | `load_deep_fixture`, `deep_fixture_paths` (bbca/bbri/cbdk 5y), `zigzag_bars`, `path_bars`, `spike_volumes`, `synthetic_bars` | fixtures; add a divergence builder |
| `scripts/ta_pattern_report.py` | firing-rate + sensitivity-grid + flag-bite pattern | template for `scripts/ta_tier3_report.py` |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| New `TimeframeMomentum` dataclass | Add fields to `TimeframeIndicators` | Adding fields changes a frozen dataclass constructed positionally in `compute_tf_indicators` and in tests; separate type is zero-risk |
| Settled significant swings for divergence | Raw k=2 pivots | Raw pivots are immutable too but noisy (k=2 means same-kind pivots can be 3 bars apart, close to "adjacent candles"). Settled swings guarantee ATR-significant separation. Cost: detection lags until the swing settles. Measure both in Wave 0 (Open Question 1) |
| Recompute RSI/MACD on the fly | Read the stored `indicators` rows | Stored rows exist daily only, are written as of a past engine run, and would break the on-demand, causal, as-of discipline and weekly/monthly support |

**Installation:** none. **Version verification:** talib 0.7.1 confirmed importable in the project env this session.

## Architecture Patterns

### System Architecture Diagram

```
 ohlcv + calendar ──► adjusted_bars ──► to_timeframe (daily/weekly/monthly closed bars)
                                              │
                ┌─────────────────────────────┼─────────────────────────────┐
                ▼                             ▼                             ▼
   compute_tf_indicators            confirmed_as_of(pivots)        compute_tf_momentum  (NEW)
   (atr14, vol_ratio, sma200)       (Tier 0, confirmed_date)       (rsi14, macd/signal/hist,
                │                             │                     obv, adtv20_idr[native tf])
                ▼                             ▼                             │
        level_context/zones ◄──── analyze_structure ──► trend_by_bar, BOS/CHoCH
                │                             │                             │
                ▼                             ▼                             │
         detect_breakouts            pattern_context ──► detect_patterns    │
        (trigger + status)           (settled swings)     (PatternRecord)   │
                │                             │                │            │
                └────────────┬────────────────┴───────┬────────┘            │
                             ▼                        ▼                     │
              volume.py (NEW)                divergence.py (NEW) ◄──────────┤
   breakout/breakdown/pattern/trend/        settled reversal swings, RSI+MACD at swing bars
   exhaustion/contraction confirmation      detected -> confirmed | invalidated (bar replay)
                             │                        │
              failures.py (NEW)                       │
   late-failure window over Tier 1 events;            │
   link to zone, edge, structure state                │
                             └──────────┬─────────────┘
                                        ▼
                              conflicts.py (NEW)  truth table -> sorted tuple of
                              named conflicts (listed, NEVER resolved, no direction output)
                                        ▼
                  ConfirmationSet ──► TimeframeEvidence.confirmation ──► evidence_to_jsonable
```
Nothing is persisted; the output is evidence (enums and numbers), consumed later by Phase 24/25.

### Recommended Project Structure
```
engine/ta/
├── confirm_params.py   # ONLY file with Tier 3 tunables (mirror of pattern_params.py; read via `cp.NAME` at call time)
├── confirm_rules.py    # RULES dict: VOL-xx, DIV-xx, FAIL-xx, CONF-xx(or CFL-xx) -> statement, RULE_MODULES
├── momentum.py         # TimeframeMomentum: rsi14, macd, macd_signal, macd_hist, obv, adtv20_idr over TimeframeBar
├── volume.py           # TA-15
├── divergence.py       # TA-16
├── failures.py         # TA-17
├── conflicts.py        # TA-18
├── types.py            # + Tier 3 enums/dataclasses; TimeframeEvidence.confirmation (default None)
└── evidence.py         # compute_ta_evidence wires Tier 3 after patterns
policy/ta-confirmation.md          # human-authoritative rules + parameter table (parity-tested)
scripts/ta_tier3_report.py         # firing-rate instrumentation (TA-26 analogue)
engine/tests/test_ta_{momentum,volume,divergence,failures,conflicts,confirmation_walk_forward,confirmation_policy_parity,confirmation_vocab}.py
```
Rule-ID prefixes must not collide with Tier 1/2: existing are STRUCT, BOS, CHOCH, ZONE, BRK, MTF, SWING, TL, PAT, PSTAT, CONF, DBL, HS, TRI, FLAG, CUP. **`CONF-` is already used by Tier 2 confidence; use `VOL-`, `MOM-`, `DIV-`, `FAIL-`, `CFL-`.** [VERIFIED: pattern_params.py / policy/ta-patterns.md]

### Pattern 1: Immutable facts vs evolving status (the Phase 21 Pitfall-2 split)
**What:** Each Tier 3 object separates facts known at an identity date (compared with `assert_events_walk_forward`) from status that legitimately evolves with `as_of` (compared with `assert_future_invariant`). Replay status bar by bar on closes; never scan the final list.
**Applies to:** divergence (`anchors, indicator values at anchors, detected_on` immutable; `status` evolves), failure (`trigger ref, failed_on` immutable once it happens), volume-at-trigger (immutable), contraction/trend-strength (evolving, as-of only).
**Example shape:**
```python
# Source: modelled on engine/ta/breakouts.py BreakoutTrigger/BreakoutEvent (read this session)
@dataclass(frozen=True)
class DivergenceFact:            # immutable, walk-forward compared
    timeframe: Timeframe
    indicator: DivergenceIndicator      # "rsi" | "macd"
    kind: DivergenceKind                # "bullish" | "bearish"
    first_formed_on: dt.date            # identity/ordering only, never as-of logic (D-21-11)
    second_formed_on: dt.date
    first_price: Decimal
    second_price: Decimal
    first_value: Decimal                # RSI/MACD AT the pivot bar (causal)
    second_value: Decimal
    span_bars: int
    detected_on: dt.date                # settled_on of the second swing's successor: first date fully knowable

@dataclass(frozen=True)
class DivergenceEvent:           # evolving
    fact: DivergenceFact
    status: DivergenceStatus            # "detected" | "confirmed" | "invalidated"
    resolved_on: dt.date | None
    confirming_ref: StructureRef | None # the Tier 1 StructureEvent/breakout that confirmed it
```

### Pattern 2: Divergence over settled swings (TA-16)
- Anchors: consecutive same-kind SETTLED swings from `PatternContext.reversal` (`settled_by(ctx.reversal, as_of)`). The provisional tail is replaceable (SWING-02/04), so using it would repaint; exclude it exactly as Phase 22 does for pattern anchors.
- Indicator is read AT THE PIVOT BAR (`Swing.index`), a closed bar with data `<= index`; the pair becomes knowable only at `detected_on` (the later swing's `settled_on`). This is why "adjacent candles" is impossible by construction; also enforce a documented span window (FEATURES.md suggests 5-60 daily bars; per-timeframe constants via `cp.per_timeframe`).
- Regular bearish: price higher high (beyond `EQUAL_TOL_ATR * ATR14` so equal highs do not count) AND indicator lower high by more than a minimum delta. Regular bullish: price lower low AND indicator higher low. Hidden divergence is out of scope.
- RSI and MACD are independent detectors over the same pairs (`indicator` field); MACD should use the MACD line (not histogram), 12/26/9, same as the stored `macd` column. Insufficient warm-up (RSI NaN < 14 bars, MACD NaN < 33 bars) -> no divergence for that pair (monthly history will often be too short; report nothing, never a shortened window, mirroring `indicators.py`).
- Status replay: `detected` at `detected_on`; `confirmed` when a Tier 1 `StructureEvent` (BOS/CHoCH) or a `BreakoutEvent` trigger in the implied direction occurs after `detected_on` (bearish divergence -> bearish event; this directly implements "supporting evidence, not an automatic signal" as a structural field, per FEATURES.md 4.8); `invalidated` when a close takes out the second swing's price extreme in the opposite direction (bearish: close above the second high). `confirming_ref` carries the identity of the Tier 1 event so the link is traceable. Terminal states stay terminal.

### Pattern 3: Failed breakout linkage (TA-17)
- Tier 1 already emits `failed` only inside the 3-bar follow-through window and deliberately keeps it terminal; BRK-08 and D-21-04 say later invalidation belongs to this phase. Do NOT modify `breakouts._classify` or `BreakoutStatus` (that moves Tier 1 snapshots and the documented semantic).
- Add `FailedBreakout` evidence in `failures.py`: for every `BreakoutEvent` (reported window), emit when (a) `status == "failed"` (`failure_kind="within_follow_through"`), or (b) status confirmed/weak and a later close within `FAIL_LATE_WINDOW_BARS` after trigger is back at or inside the edge (`failure_kind="after_follow_through"`; FEATURES.md suggests 5-10 daily bars, scaled per timeframe, `[ASSUMED]`). Retest `tested_failed` is a related, already-existing field: link it, do not duplicate it.
- Link fields (the TA-17 "specific level and structure state"): the trigger's `zone_low/zone_high/zone_sources/edge` (copied, identity of the level), `trigger_date`, `failed_on`, `trend_at_trigger` (already on the trigger) plus `trend_at_failure` from `StructureResult.trend_by_bar[idx]`, and an optional reference to the BOS/CHoCH `StructureEvent` that occurred between trigger and failure (by `(level_kind, level_formed_on)`, `broken_on`). Direction naming: `failed_breakout` / `failed_breakdown`, enum only, no bias word.
- Must be strictly causal: the failure bar index is found by forward replay from the trigger index, never by looking at the final status only.

### Pattern 4: Volume confirmation (TA-15)
- One reusable ladder from existing constants: `vol_ratio >= params.BREAKOUT_VOL_RATIO_MIN (1.5)` -> adequate; `>= pp.CONF_VOL_RATIO_HIGH (2.0)` -> strong; below -> weak; `None` -> unavailable. Reuse by reading `params`/`pattern_params` at call time (no copies), so the tiers cannot silently drift apart.
- Subjects (enum `VolumeSubject`): `breakout`, `breakdown` (use `BreakoutTrigger.vol_ratio`, already recorded at BRK-02; optionally add OBV agreement over the trigger window), `pattern_confirmation` (vol_ratio at `PatternRecord.confirmed_index`; reported `PatternEvent` has only `confirmed_on`, so map via `closed_on -> index` or take records from `detect_patterns` before `pattern_set` trims), `trend_strength` (OBV direction agrees with structure trend over the last N bars, and/or mean vol_ratio on impulse legs vs corrective legs between the latest labelled swings), `exhaustion` (volume climax: `vol_ratio >= EXHAUST_VOL_RATIO` on a bar that extends ATR-wise in the trend direction, and/or impulse-leg volume declining across successive legs), `consolidation_contraction` (mean vol_ratio over the span of a developing triangle/flag/pennant/cup-handle or a sideways window below `CONTRACTION_VOL_RATIO_MAX` with a non-positive slope).
- Emit every result with the raw numbers (`vol_ratio`, `obv_agrees`, `adtv20_idr`) plus an enum `quality`. Never change `BreakoutEvent.status` or `PatternEvent.confidence`; Tier 2 already folds breakout volume into confidence points (CONF-08), so Tier 3 is a separate, citeable evidence field, not a rewrite.
- `adtv20_idr`: report it as liquidity CONTEXT on the volume evidence (median of RAW `TimeframeBar.value`, window `ADTV_WINDOW`); on weekly/monthly the 20-bar median is a different quantity (20 weeks/months), so either report it daily-only or label it timeframe-native. Recommend daily-only plus `vol_ratio` for all timeframes. IDX-specific: a `vol_ratio` on a thin name is dominated by single block trades, so always emit `adtv20_idr` beside it (this is also why the median is used).

### Pattern 5: Conflicts as a closed enumerated truth table (TA-18)
- `ConflictName` is a `Literal` of a fixed list (closed vocabulary, like `AlignmentLabel`), named `<structure_side>_vs_<evidence>` as in MTF-04 and PAT-06. Starter set from the operator's request (Tier 3 section 10) and FEATURES.md 4.10:
  - `bullish_structure_vs_bearish_rsi_divergence`, `bullish_structure_vs_bearish_macd_divergence`
  - `bearish_structure_vs_bullish_rsi_divergence`, `bearish_structure_vs_bullish_macd_divergence`
  - `bullish_breakout_vs_weak_volume`, `bearish_breakdown_vs_weak_volume`
  - `bullish_structure_vs_failed_breakout`, `bearish_structure_vs_failed_breakdown`
  - `bullish_structure_vs_extended_above_sma200` (daily only; `(close/sma200 - 1)` or ATR distance vs `EXTENSION_*` param)
  - `bearish_structure_vs_improving_momentum` (needs a precise definition: e.g. MACD histogram rising for `MOMENTUM_IMPROVING_BARS` consecutive bars and RSI14 above its value `N` bars ago; `[ASSUMED]`, or limit to the divergence-based names to avoid an extra subjective definition)
- Output is a sorted tuple of `Conflict(name, timeframe, refs...)` where refs point to the contributing items. `structure_side` derives only from `trend` in {bullish, bearish}; sideways/insufficient_data produce no structure-vs-X conflicts (mirrors BOS-04).
- **No-verdict enforcement (success criterion 4):** (1) no Tier 3 dataclass has a field named `bias`, `verdict`, `net`, `score`, `resolved`, `winner`, `direction` on conflicts (type scan over `dataclasses.fields`, as T-21-02/T-22-01 did for rating vocabulary); (2) an AST/import scan asserts nothing consumes `conflicts` to produce a `Direction`/`Trend`/`TextbookBias`; (3) the policy doc states "listed, never resolved" like PAT-06; (4) a test builds an input where one conflict is present and asserts output is a plain tuple of names with no ordering by implied strength.

### Anti-Patterns to Avoid
- **Editing `compute_from_bars` or `fractal_pivots`:** moves `ENGINE_VER` snapshots (D-01). Add new functions only.
- **Recomputing `vol_ma20`/`vol_ratio`:** read `TimeframeIndicators.vol_ratio`; the requirement forbids recomputation.
- **Float in outputs / `from x import NAME` for params:** read `cp.NAME` at call time so the report's sensitivity grid (which patches module attributes) works.
- **Using the provisional last swing or raw adjacent bars for divergence:** repaints; the "adjacent candles" mutant must be rejected by a test.
- **Changing Tier 1/2 statuses to encode Tier 3 findings:** additive evidence only; otherwise Tier 1/2 golden snapshots and A2 citation semantics move.
- **Prose or rating vocabulary in types:** enum labels only; `quality`/`status` words must pass the banned-term scan (avoid buy/sell/hold/bullish-signal phrasing as an action).
- **Emitting a "net momentum vs structure" resolution of any kind.**

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| RSI / MACD / OBV | own loops | `talib.RSI/MACD/OBV` with the same parameters as `compute_from_bars` | Wilder smoothing and EMA seeding details; daily parity with stored rows |
| Volume MA / ratio | new rolling mean | `TimeframeIndicators.vol_ratio` | Requirement explicitly forbids recomputing |
| ADTV | close*volume | `compute.indicators.adtv20_idr` over RAW `value` | CLAUDE.md finding 1; median, not mean |
| Significant swings | a second pivot/zigzag detector | `swings.significant_swings` / `PatternContext.reversal` | One pivot series for all engines (FEATURES.md foundational point) |
| Breakout detection / re-arm | new level-break logic | `detect_breakouts`, `broken_edges`, `_armed` semantics | Failure must link to the SAME zone/edge identity |
| Walk-forward proof | ad hoc truncation loops | `engine/tests/walk_forward.py` | Designed for Phases 21-24 reuse |
| Policy/params parity | manual doc check | copy `test_ta_pattern_policy_parity.py` pattern | Existing mechanical gate |
| Banned vocabulary | one-off asserts | extend the existing T-21-02/T-22-01 scan (locate in `test_ta_types.py`) | Single enforcement point |

**Key insight:** every Tier 3 number is either an existing indicator value or a comparison of two existing values; the only risk surface is causality (what was known at which bar) and vocabulary (no verdicts), both of which have mechanical gates already built.

## Runtime State Inventory

Not a rename/refactor/migration phase. Skipped. (No stored data, service config, OS registration, secrets or build artifacts are touched: Tier 3 is on-demand and persists nothing.)

## Common Pitfalls

### Pitfall 1: Repainting divergence via the provisional swing
**What goes wrong:** Last swing of a kind is replaceable until the opposite swing appends (SWING-02/04); a divergence using it changes retroactively.
**How to avoid:** settled swings only; identity facts walk-forward tested with `assert_events_walk_forward`; add a final-history-context mutant like `test_swing_04_final_history_context_mutant_is_rejected`.
**Warning signs:** divergence set at date d differs from truncated recompute at d.

### Pitfall 2: Reading the indicator at the wrong bar
**What goes wrong:** Using RSI at the confirmation bar (i+2) instead of the pivot bar (i), or at "now".
**How to avoid:** `Swing.index` is the pivot bar's index in closed bars; read `rsi14[index]`. Note `Swing.index` equals `idx - FRACTAL_K` where `idx` is the confirmation bar (swings.raw_swings); test with a hand-built case where RSI differs between i and i+2.

### Pitfall 3: Weekly/monthly warm-up and provisional bars
**What goes wrong:** RSI/MACD NaN on short monthly history; or the in-progress period leaking in.
**How to avoid:** use only closed `TimeframeBar`s (already guaranteed by `to_timeframe`); None -> no divergence/volume subject, never a shortened window; surface `TimeframeState.provisional` as-is (do not duplicate).

### Pitfall 4: Volume on adjusted vs raw basis
**What goes wrong:** `TimeframeBar.volume` is adjusted share count, `value` is RAW IDR (never adjusted). Mixing them (e.g. OBV on value, or ADTV on volume*close) breaks liquidity semantics and creates fake discontinuities at rights-issue ex-dates.
**How to avoid:** OBV on adjusted `volume` (matches stored `obv`); ADTV on RAW `value` only. Add a CA-replay style test with an adjustment step (pattern in `test_ta_timeframes_ca_replay.py`).

### Pitfall 5: Double-counting volume already in Tier 1/2
**What goes wrong:** BRK-05 (confirmed vs weak) and CONF-08 already use `vol_ratio` thresholds; a Tier 3 ladder with different cutoffs produces contradictory messages ("confirmed" breakout with "weak" volume).
**How to avoid:** reuse the same constants; add a test asserting consistency: for every Tier 1 `confirmed` breakout, Tier 3 volume quality is never `weak` by vol_ratio.

### Pitfall 6: Threshold miscalibration / over-firing
**What goes wrong:** exhaustion, contraction, divergence or extension fire on an implausible share of ticker-days (Phase 22 Pitfall 6).
**How to avoid:** firing-rate report on the three deep fixtures with plausibility ceilings and a bite test (an IMPLAUSIBLE flag must be provable), operator review before freezing numbers.

### Pitfall 7: Evidence payload bloat
**What goes wrong:** per-bar volume lists and every historical divergence inflate `evidence_to_jsonable` (A2 context cost).
**How to avoid:** bounded reported counts (`MAX_DIVERGENCES_REPORTED`, `MAX_FAILURES_REPORTED`, reported-window bars), like `MAX_BREAKOUTS_REPORTED`; summarize series into scalars.

### Pitfall 8: Verdict creep in naming
**What goes wrong:** enum values like `bullish_confirmation_strong`, `likely_reversal`, `trap`, `buy_signal` imply direction/advice.
**How to avoid:** names describe the observation (`bearish_rsi_divergence`, `weak_volume`, `failed_breakout`); run the banned-term scan over every Literal value, not just field names.

### Pitfall 9: Snapshot discipline
**What goes wrong:** adding `confirmation` to `TimeframeEvidence` changes the Tier 1 `asdict` payload in `test_ta_engine_ver.py`.
**How to avoid:** bump `TA_ENGINE_VER` to 1.3.0 (minor: outputs added) in the same commit as the engine change and regenerate BOTH snapshots (`--snapshot-update`), delete any `test_ta_change_without_version_bump_is_caught.1` entry per the documented procedure, and write the reason in the commit message. Do not blindly update other snapshots (operator instruction in the Implementation Request).

## Code Examples

### RSI/MACD/OBV over TimeframeBar (same calls as the daily stored row)
```python
# Source: engine/compute/indicators.py::compute_from_bars and engine/ta/indicators.py (both read this session)
close = np.array([float(b.close) for b in bars], dtype=np.float64)
volume = np.array([float(b.volume) for b in bars], dtype=np.float64)
rsi = talib.RSI(close, timeperiod=14)
macd, macd_signal, macd_hist = talib.MACD(close, fastperiod=12, slowperiod=26, signalperiod=9)
obv = talib.OBV(close, volume)
rsi_out = tuple(_dec(float(rsi[i]), RATIO_QUANT) for i in range(n))   # NaN -> None
```

### Divergence candidate test over a settled same-kind pair
```python
# Source: shape modelled on engine/ta/swings.py and structure.py conventions (read this session)
def _bearish(prev: Swing, cur: Swing, ind: Sequence[Decimal | None], atr: Decimal) -> bool:
    a, b = ind[prev.index], ind[cur.index]
    if a is None or b is None:
        return False
    price_hh = cur.price - prev.price > cp.DIV_PRICE_MIN_ATR * atr        # not "equal high"
    ind_lh = a - b >= cp.DIV_RSI_MIN_DELTA                                # per-indicator delta
    span_ok = cp.per_timeframe("DIV_MIN_SPAN_BARS", tf) <= cur.index - prev.index \
        <= cp.per_timeframe("DIV_MAX_SPAN_BARS", tf)
    return price_hh and ind_lh and span_ok
```

### Walk-forward proof (reuse the harness unchanged)
```python
# Source: engine/tests/walk_forward.py signatures (assert_events_walk_forward / assert_future_invariant),
# usage pattern in engine/tests/test_ta_patterns_walk_forward.py
assert_events_walk_forward(divergence_facts_fn("daily"), bars, days, dates)   # immutable facts
assert_future_invariant(divergence_set_fn("daily"), bars, days, dates, adversaries=(spike_future, crash_future))
```
(Exact parameter names must be taken from the harness file; check `walk_forward.py` lines 207-260 when writing the plan.)

## State of the Art

| Old Approach | Current Approach | Impact |
|--------------|------------------|--------|
| Adjacent-candle or ad hoc divergence scans | Divergence over ATR-significant confirmed swings with a bar-span window | The brief mandates it; avoids noise and repaint |
| Divergence as a signal | Divergence as `detected` -> `confirmed`/`invalidated` evidence | Encodes "supporting evidence, not an automatic signal" structurally [CITED: .planning/research/FEATURES.md 4.8] |
| Intraday 5-bar failed-breakout window | Wider, explicit daily/weekly/monthly windows | FEATURES.md 4.9 warns against porting intraday convention unscaled |

**Deprecated/outdated:** none relevant; `pandas-ta` is dead (CLAUDE.md) and unnecessary here since talib covers RSI/MACD/OBV.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Settled significant swings (not raw k=2 pivots) are the right divergence anchors despite detection lag | Pattern 2 | Too few divergences, or late ones; fall back to raw pivots with a prominence filter; decide from Wave-0 measurement |
| A2 | Divergence span window ~5-60 daily bars (weekly/monthly scaled) | Pattern 2 | Mis-gating; tune via firing report. Source is a FEATURES.md suggestion, not verified |
| A3 | Late-failure window ~5-10 daily bars after trigger | Pattern 3 | Failures over/under-reported |
| A4 | Volume ladder reuse: 1.5 adequate / 2.0 strong | Pattern 4 | Low risk (reuses signed-off constants) |
| A5 | Exhaustion climax threshold (e.g. vol_ratio >= 3.0 with ATR extension), contraction cutoff (e.g. <= 0.8), trend-strength window N, extension vs SMA200 threshold, `MOMENTUM_IMPROVING_BARS` | Patterns 4-5 | All numeric, all unverified; need Wave-0 measurement and operator sign-off like Phase 22 |
| A6 | MACD divergence uses the MACD line (not histogram), 12/26/9 | Pattern 2 | Different detections; low risk, document in policy |
| A7 | `confirmed` divergence = subsequent Tier 1 BOS/CHoCH/breakout in implied direction; `invalidated` = close beyond the second swing extreme | Pattern 2 | Semantics need operator sign-off (it is a definition choice) |
| A8 | ADTV reported daily-only as liquidity context | Pattern 4 | Minor |
| A9 | Version bump is 1.3.0 (minor, outputs added) | Pitfall 9 | Wrong class only affects history readability |
| A10 | No existing MCP tool or daily pipeline consumer of TA evidence needs changes this phase (grep showed `engine.ta` used only by scripts/daily_engine.py via `store`, scripts/ta_*_report.py and tests) | Architecture | If a consumer exists, wiring would need a plan task |

## Open Questions (RESOLVED)

1. **Settled swings vs raw pivots for divergence anchors.**
   - Known: settled swings are append-only but lag; raw pivots are immutable but dense.
   - Unclear: how many divergences each yields on BBCA/BBRI/CBDK 5y.
   - Recommendation: Wave 0 measurement script (count per timeframe, per indicator) before freezing; default to settled swings.
   - RESOLVED: default to settled swings (D-23-*); measured in plan 23-09, operator decision at the 23-10 gate.
2. **Exact definitions needing operator sign-off:** divergence `confirmed`/`invalidated`, "improving momentum", extension-above-SMA200 metric (percent vs ATR), exhaustion rule. Recommend a checkpoint plan mirroring 22-16 / 22-HUMAN-UAT.
   - RESOLVED: plan 23-10 operator checkpoint.
3. **Should `TimeframeEvidence.confirmation` be reported for weekly/monthly?** Short history makes RSI/MACD mostly unavailable on monthly; recommendation: compute for all three, return unavailable/empty cleanly, never error.
   - RESOLVED: computed for all three timeframes in plan 23-08.
4. **Pattern-confirmation volume access:** reported `PatternEvent` has only `confirmed_on`. Either map `closed_on -> index` over `tf_bars`, or have `compute_ta_evidence` call `detect_patterns` once and feed both `pattern_set` and Tier 3 (avoid running detectors twice; `pattern_evidence` currently returns only the `PatternSet`). Recommend a small refactor that returns records too, without changing `pattern_evidence`'s output, or adding a sibling function.
   - RESOLVED: `pattern_analysis` sibling in plan 23-02 (D-23-16).
5. **Liquidity qualifier:** does any existing threshold (IPS.md / sizing gate) define "thin" for a `low_liquidity` flag? Not checked; if one exists, reuse it rather than inventing a constant.
   - RESOLVED: decision D-23-05 in plan 23-01 (no `low_liquidity` flag; ADTV reported as context only).

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.13 + uv | all | assumed present (project env ran `uv run python`) | — | — |
| TA-Lib wheel | RSI/MACD/OBV | yes | 0.7.1 [VERIFIED] | — |
| Postgres | live shell only | not required for tests | — | Tests are hermetic (committed fixtures `engine/tests/fixtures/ta/{bbca,bbri,cbdk}_5y.json`, trigger replay) |
| Network | none | not needed | — | — |

No blocking dependencies.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 + syrupy 5.x [CITED: 22-VALIDATION.md] |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]`, testpaths `engine/tests` |
| Quick run command | `uv run pytest engine/tests/test_ta_momentum.py engine/tests/test_ta_volume.py engine/tests/test_ta_divergence.py engine/tests/test_ta_failures.py engine/tests/test_ta_conflicts.py engine/tests/test_ta_confirmation_*.py engine/tests/test_ta_engine_ver.py -q` |
| Full suite command | `uv run pytest -q` (known pre-existing failures: 2 in `test_phase9_coverage.py`, though commit 12bc2d8 retired two coverage guards; confirm current baseline at plan time) |
| Static gates | `uv run mypy engine/ta` (strict) and `uv run ruff check engine/ta engine/tests scripts` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TA-15 | RSI/MACD/OBV daily parity with `compute_from_bars`; ladder reuses params; breakout/breakdown/pattern/trend/exhaustion/contraction positive+negative fixtures; consistency with BRK-05/CONF-08; ADTV uses RAW value | unit + parity | `pytest engine/tests/test_ta_momentum.py engine/tests/test_ta_volume.py` | Wave 0 |
| TA-16 | Bull/bear x RSI/MACD positive and negative fixtures; anchors are settled swings only; span window; adjacent-candle mutant rejected; identity walk-forward; status future-invariance; non-vacuity (real deep fixtures actually produce events) | unit + walk-forward + mutant | `pytest engine/tests/test_ta_divergence.py engine/tests/test_ta_confirmation_walk_forward.py` | Wave 0 |
| TA-17 | within-window and late failures; links equal Tier 1 zone/edge/trigger identity and structure state; Tier 1 statuses unchanged (snapshot of Tier 1 output untouched); causality | unit + walk-forward | `pytest engine/tests/test_ta_failures.py` | Wave 0 |
| TA-18 | each conflict name fires on its truth-table input and not otherwise; sideways/insufficient produce none; no verdict fields; no code path maps conflicts to Direction/Trend (AST scan); banned vocabulary over all Literal values | unit + scan | `pytest engine/tests/test_ta_conflicts.py engine/tests/test_ta_confirmation_vocab.py` | Wave 0 |
| TA-15..18 | policy doc == `confirm_rules.RULES` and parameter table == `confirm_params` | parity | `pytest engine/tests/test_ta_confirmation_policy_parity.py` | Wave 0 |
| TA-15..18 | `TA_ENGINE_VER` bump + both snapshots regenerated together | snapshot gate | `pytest engine/tests/test_ta_engine_ver.py` | exists; needs regeneration |
| TA-15..18 | Firing-rate plausibility + IMPLAUSIBLE bite | smoke + bite | `pytest engine/tests/test_ta_tier3_report.py` | Wave 0 |

### Sampling Rate
- **Per task commit:** the quick run command above
- **Per wave merge:** `uv run pytest -q`
- **Phase gate:** full suite green, mypy strict + ruff clean on `engine/ta/`, firing report with zero unreviewed flags, operator sign-off on definitions/thresholds before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `confirm_params.py`, `confirm_rules.py`, `policy/ta-confirmation.md` skeletons + parity test
- [ ] `engine/ta/types.py` Tier 3 types (enums + frozen dataclasses) and vocabulary scan extension
- [ ] `engine/tests/ta_fixtures.py`: divergence builders (price path with a controlled momentum fade between two swings), volume-profile builders (climax, contraction), failed-breakout builders (reuse `spike_volumes`, `path_bars`)
- [ ] Measurement run of candidate counts on bbca/bbri/cbdk (raw vs settled swings, per timeframe) before freezing params (as 22-PATTERN-MEASUREMENTS did)
- [ ] `scripts/ta_tier3_report.py` skeleton + flag-bite test
- [ ] Pinning test for replay order of the status replay (Phase 22 A14 analogue)

## Security Domain

Applicable ASVS categories are minimal: this phase adds pure compute, no network surface, no MCP tool, no persistence, no secrets.

| ASVS Category | Applies | Standard Control |
|---------------|---------|------------------|
| V2/V3/V4 (authn/session/access) | no | no endpoint added (MCP exposure is Phase 25) |
| V5 Input Validation | yes (shell only) | reuse `store._validate_ticker` / `_validate_as_of` already called by `compute_ta_evidence`; pure functions validate alignment (lengths of bars/indicators) and raise ValueError like existing modules |
| V6 Cryptography | no | — |

| Threat pattern | STRIDE | Mitigation |
|----------------|--------|------------|
| Lookahead leakage producing falsely "confirmed" evidence | Tampering (integrity of evidence) | confirmed_date-only availability, walk-forward + peek mutants |
| Evidence read as advice (regulatory: output must never be investment advice / distribution) | — (compliance) | enum-only types, banned-vocabulary scan, no verdict fields, conflicts listed not resolved |
| Payload injection of free text into A2 | Tampering | no free-text fields; closed Literal vocabularies |

## Project Constraints (from CLAUDE.md)
- Compute plane computes all numbers; LLMs never; analysts never emit ratings; no BUY/SELL/HOLD or valuation language anywhere in outputs.
- No dual-write; Tier 3 persists nothing (matches D-21-01).
- Python 3.13, plain Postgres, free tiers; no new dependency is needed.
- Use `ENGINE_VER`/`TA_ENGINE_VER` discipline; never edit `compute_from_bars`/`fractal_pivots`.
- Private repo; output never distributed.
- GSD workflow: all edits through GSD commands (this research is written under `/gsd-plan-phase`/`research-phase`).
- Do not modify existing snapshots blindly; explain every change (Implementation Request, final section).

## Sources

### Primary (HIGH confidence) — read directly from the repository this session
- `engine/ta/{types,evidence,breakouts,structure,swings,pivots,store,indicators,params,rules,levels,patterns,pattern_params}.py`
- `engine/compute/{indicators,version}.py`
- `engine/tests/walk_forward.py`, `engine/tests/ta_fixtures.py`, `engine/tests/test_ta_engine_ver.py`, `engine/tests/test_ta_patterns_walk_forward.py`
- `policy/ta-patterns.md`, `scripts/ta_pattern_report.py`, `.planning/phases/22-ta-tier-2-chart-patterns/22-VALIDATION.md`
- `.planning/ROADMAP.md`, `.planning/REQUIREMENTS.md`, `CLAUDE.md`
- `VINN Technical Analysis Enhancement — Implementation Request.md` (Tier 3 sections 7-10)
- `.planning/research/FEATURES.md` sections 4.8-4.10 (project research, earlier milestone)
- Runtime check: `ta-lib` 0.7.1 importable in the project env

### Secondary / Tertiary
- Not consulted this session: external web sources. The 22-RESEARCH.md/22-PATTERNS.md/21-RESEARCH.md bodies were not read in full (only 22-VALIDATION.md and the code they describe); the planner should skim 22-PATTERNS.md for file-by-file analogues when writing plans. Practitioner window conventions (5-60 bars, 5-10 bar failure window) come only from FEATURES.md and are `[ASSUMED]` until measured.

## Metadata

**Confidence breakdown:**
- Standard stack / reuse points: HIGH — read from code
- Architecture (modules, wiring, versioning, test harness): HIGH — mirrors Phases 21-22 exactly
- Rule shapes (divergence confirmed/invalidated, conflict taxonomy): MEDIUM — standard but definitional, need sign-off
- Numeric thresholds: LOW — all `[ASSUMED]`; must be measured

**Research date:** 2026-10-09
**Valid until:** 2026-11-08 (internal codebase; stable unless Tier 1/2 types change)
