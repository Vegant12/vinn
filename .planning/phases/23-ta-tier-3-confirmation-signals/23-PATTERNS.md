# Phase 23: TA Tier 3 - Confirmation Signals - Pattern Map

**Mapped:** 2026-10-09
**Files analyzed:** 27 (new or modified)
**Analogs found:** 27 / 27 (every file has a Phase 21/22 analog; two are partial)

All analogs are Phase 21/22 modules. No CONTEXT.md exists. Excerpts below were read from the repo this session; line numbers are from that read.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match |
|---|---|---|---|---|
| `engine/ta/confirm_params.py` | config | n/a (constants) | `engine/ta/pattern_params.py` | exact |
| `engine/ta/confirm_rules.py` | config (rule registry) | n/a | `engine/ta/pattern_rules.py` | exact |
| `policy/ta-confirmation.md` | doc/policy | n/a | `policy/ta-patterns.md` | exact |
| `engine/ta/momentum.py` | utility (indicator series) | transform | `engine/ta/indicators.py` | exact |
| `engine/ta/volume.py` | service (pure fn) | transform, causal replay | `engine/ta/breakouts.py` (trigger/status split) + `pattern_confidence.py` (vol_ratio ladder) | role-match |
| `engine/ta/divergence.py` | service (pure fn) | transform, event replay | `engine/ta/swings.py` (settled swings) + `breakouts.py` (fact vs event split) | role-match |
| `engine/ta/failures.py` | service (pure fn) | event replay | `engine/ta/breakouts.py` `_classify` | role-match |
| `engine/ta/conflicts.py` | service (pure fn) | transform | `engine/ta/patterns.py` PAT-06 conflicts, `engine/ta/alignment.py` MTF conflicts | role-match |
| `engine/ta/types.py` (modify) | model | n/a | existing Phase 21/22 sections of same file | exact |
| `engine/ta/evidence.py` (modify) | service (assembler) | request-response | same file, `patterns = pattern_evidence(...)` wiring | exact |
| `engine/ta/patterns.py` (modify, small) | service | transform | same file `pattern_evidence` lines 345-350 | exact |
| `engine/compute/version.py` (modify) | config | n/a | same file, 1.1.0/1.2.0/1.2.1 entries | exact |
| `engine/tests/ta_fixtures.py` (modify) | test util | n/a | same file `path_bars`, `spike_volumes` | exact |
| `engine/tests/test_ta_momentum.py` | test | unit/parity | `engine/tests/test_ta_indicators.py` | exact |
| `engine/tests/test_ta_volume.py` | test | unit | `engine/tests/test_ta_breakouts.py` | role-match |
| `engine/tests/test_ta_divergence.py` | test | unit + mutant | `engine/tests/test_ta_swings.py`, `test_ta_patterns_reversal.py` | role-match |
| `engine/tests/test_ta_failures.py` | test | unit | `engine/tests/test_ta_breakouts.py` | role-match |
| `engine/tests/test_ta_conflicts.py` | test | unit | `engine/tests/test_ta_patterns_matrix.py` (conflicts) | partial |
| `engine/tests/test_ta_confirmation_walk_forward.py` | test | walk-forward | `engine/tests/test_ta_patterns_walk_forward.py` | exact |
| `engine/tests/test_ta_confirmation_policy_parity.py` | test | parity | `engine/tests/test_ta_pattern_policy_parity.py` | exact |
| `engine/tests/test_ta_confirmation_vocab.py` | test | scan | `BANNED` regex in `engine/tests/test_ta_types.py` + AST scan in parity test lines 163-187 | partial |
| `engine/tests/test_ta_tier3_report.py` | test | smoke + bite | `engine/tests/test_ta_pattern_report.py` | exact |
| `scripts/ta_tier3_report.py` | utility (CLI) | batch | `scripts/ta_pattern_report.py` | exact |
| `engine/tests/test_ta_engine_ver.py` + `__snapshots__` (regenerate) | test | snapshot | same file | exact |
| `engine/tests/test_ta_evidence.py`, `test_ta_types.py` (extend) | test | unit | same files | exact |

## Pattern Assignments

### `engine/ta/confirm_params.py` (config)

**Analog:** `engine/ta/pattern_params.py` (91 lines)

Module docstring and header (lines 1-14), copy structure verbatim, changing names:
```python
"""engine/ta/pattern_params.py -- the ONLY file holding Tier 2 tunables (D-22-10).
Mirrored in policy/ta-patterns.md and parity-tested by ... Modules read these at call time
(`pp.NAME`, never `from ... import NAME`, never cached in a module-level dict) so the report's
sensitivity grid can patch them. ..."""
from __future__ import annotations
from decimal import Decimal
from typing import Final
from engine.ta.types import Timeframe
```
Constant style (lines 16-17, 25-27): `NAME: Final = Decimal("3.0")  # RULE-IDS` and per-timeframe ints `REVERSAL_MIN_SPAN_BARS_DAILY/WEEKLY/MONTHLY: Final = 10/5/3  # DBL-03`. Every constant carries a trailing `# RULE-ID` comment.

Per-timeframe accessor (lines 57-62), copy exactly (use for `DIV_MIN_SPAN_BARS`, `DIV_MAX_SPAN_BARS`, `FAIL_LATE_WINDOW_BARS`, `TREND_STRENGTH_BARS`):
```python
def per_timeframe(name: str, timeframe: Timeframe) -> int:
    value = globals()[f"{name}_{timeframe.upper()}"]
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name}_{timeframe.upper()} is not an int bar count")
    return value
```
Naming constraints enforced by parity test (`PATTERN_INT_PARAM_RE`, parity test lines 26-28, 66-72): int params must match `(_BARS(_(DAILY|WEEKLY|MONTHLY))?|_POINTS|_COUNT)$|^MAX_`; everything else must be `Decimal`. No floats, no bools. Name must match `^[A-Z][A-Z0-9_]*$` (`NAME_RE`). Names must not collide with `params.py` (Tier 1) or `pattern_params.py`: `test_no_tier1_names_leak_into_pattern_params` (lines 105-107) should be extended to cover Tier 3.
Do NOT redefine volume thresholds: read `params.BREAKOUT_VOL_RATIO_MIN` (1.5, `params.py` line 33) and `pattern_params.CONF_VOL_RATIO_HIGH` (2.0, line 51) at call time (RESEARCH Pitfall 5). Payload bounds: `MAX_DIVERGENCES_REPORTED`, `MAX_FAILURES_REPORTED` mirror `params.MAX_BREAKOUTS_REPORTED` (`params.py` line 36). Note `params.RATIO_QUANT_DP` / `PRICE_QUANT_DP` already exist for quantization.

---

### `engine/ta/confirm_rules.py` (config, rule registry)

**Analog:** `engine/ta/pattern_rules.py` (96 lines)

Header (lines 1-13):
```python
# ruff: noqa: E501
from __future__ import annotations
from typing import Final
# Statements are byte-identical to policy/ta-patterns.md and are not wrapped.
PATTERN_RULES: Final[dict[str, str]] = {
    "SWING-01": "Significant swings are built only from ...",
```
Module map (lines 80-95):
```python
PATTERN_RULE_MODULES: Final[dict[str, str]] = {
    "SWING": "engine/ta/swings.py", ... "PAT": "engine/ta/patterns.py",
}
```
Use `CONFIRM_RULES` and `CONFIRM_RULE_MODULES`, prefixes `VOL`, `MOM`, `DIV`, `FAIL`, `CFL` (NOT `CONF`; already used by Tier 2 and by `engine/ta/pattern_confidence.py`). Existing prefixes to avoid: STRUCT, BOS, CHOCH, ZONE, BRK, MTF, SWING, TL, PAT, PSTAT, CONF, DBL, HS, TRI, WEDGE, FLAG, CUP. Each rule text is identical to the policy bullet, unwrapped.

---

### `policy/ta-confirmation.md` (doc/policy)

**Analog:** `policy/ta-patterns.md`

Structure to copy (parity test `test_policy_structure`, lines 110-124 requires these headings): intro paragraph with the "never carries BUY, SELL or HOLD, a rating, a target or a prediction, and A-tier agents never rate (CLAUDE.md)" sentence, then `## Rules` (with `###` subsections per requirement, bullets `- **VOL-01**: statement`), `## Parameters` table, `## Decisions` (`**D-23-NN**`), `## Instrumentation`, `## Known limitations`, `## Out of scope`.
Parameter table format (policy lines 107-115):
```
| Name | Value | Rules | Status |
|---|---|---|---|
| `SWING_MIN_ATR_REVERSAL` | 3.0 | SWING-02, SWING-05 | APPROVED |
```
Status column carries sign-off state; all Tier 3 numbers start as `ASSUMED` until operator sign-off (see Open Question 2 in RESEARCH). Intro line to mirror: "Rule IDs are stable. `engine/ta/pattern_rules.py` and `engine/ta/pattern_params.py` mirror this file, ... enforces the match, and any rule or parameter change bumps `TA_ENGINE_VER`." Include the PAT-06 style sentence for CFL: "conflicts list ... and no code resolves a conflict."

---

### `engine/ta/momentum.py` (utility, transform)

**Analog:** `engine/ta/indicators.py` (80 lines) - copy imports, dataclass, validation, talib boundary

Imports and docstring (lines 1-18):
```python
from __future__ import annotations
import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
import numpy as np
import talib
from engine.compute.indicators import PRICE_QUANT, RATIO_QUANT, _dec, window_52w_bounds
from engine.ta import params
from engine.ta.types import TimeframeBar
```
Core pattern (lines 34-61): empty guard, single-timeframe check, strictly-increasing `ts` check, float arrays only inside the talib boundary, NaN -> None via `_dec`, and "insufficient history is None, never a shortened window":
```python
n = len(bars)
if n == 0:
    return TimeframeIndicators((), (), (), (), ())
timeframe = bars[0].timeframe
if any(b.timeframe != timeframe for b in bars):
    raise ValueError("compute_tf_indicators requires bars of a single timeframe")
if any(a.ts >= b.ts for a, b in zip(bars, bars[1:], strict=False)):
    raise ValueError("compute_tf_indicators requires strictly increasing ts")
close = np.array([float(b.close) for b in bars], dtype=np.float64)
nan = np.full(n, np.nan, dtype=np.float64)
atr = talib.ATR(high, low, close, timeperiod=_ATR_PERIOD) if n >= _ATR_PERIOD else nan
atr_out = tuple(_dec(float(atr[i]), PRICE_QUANT) for i in range(n))
```
For `TimeframeMomentum` (new frozen dataclass, tuple fields, parallel to `TimeframeIndicators`, lines 25-31): rsi14 `talib.RSI(close, timeperiod=14)`, MACD `talib.MACD(close, fastperiod=12, slowperiod=26, signalperiod=9)`, OBV `talib.OBV(close, volume)` on adjusted `b.volume`. Guard the talib call with `n >= period` as ATR does (talib on too-short arrays). Module-level period constants mirror `_ATR_PERIOD = params.ATR_PERIOD` (lines 20-22); put RSI/MACD periods in `confirm_params.py` and add them to the parity table. Parity target: `engine/compute/indicators.py::compute_from_bars` (never edit it; `ENGINE_VER`). ADTV: use `engine.compute.indicators.adtv20_idr(values: Sequence[int]) -> int` (line 136, MEDIAN of RAW `TimeframeBar.value`, window `ADTV_WINDOW`); never `volume * close`.

---

### `engine/ta/volume.py` (service, transform)

**Analogs:** `engine/ta/breakouts.py` (reads `vol_ratio`, frozen fact/evolving split, `params.X` read at call time); `engine/ta/pattern_confidence.py` for the `CONF_VOL_RATIO_HIGH/LOW` ladder (CONF-08). Read `pattern_confidence.py` lines about CONF-08 when planning to reuse its exact comparison (not read in full this session).

Reuse precedent (breakouts.py lines 133-139), thresholds read through module attribute at call time:
```python
passes = (
    trigger.vol_ratio is not None
    and trigger.vol_ratio >= params.BREAKOUT_VOL_RATIO_MIN
    and trigger.distance_atr is not None
    and trigger.distance_atr >= params.BREAKOUT_DIST_ATR_MIN
)
status: BreakoutStatus = "confirmed" if passes else "weak"
```
Inputs available without recomputation: `BreakoutTrigger.vol_ratio` (breakouts.py line 105, types.py `BreakoutTrigger`), `TimeframeIndicators.vol_ratio[i]` (indicators.py lines 53-60), `PatternContext.vol_ratio` (types.py line ~452). Pattern confirmation bar: `PatternRecord.confirmed_index` (not on reported `PatternEvent`; see Open Question 4: either map `closed_on -> index` as `swings.raw_swings` does at swings.py line 31 `index_of_close = {b.closed_on: i ...}`, or have `evidence.py` call `detect_patterns` once and feed both).
Replay style: forward loops over bar indices with explicit index math, e.g. `follow = bars[i + 1 : i + 1 + follow_n]` (breakouts.py line 126); never look at final status alone. Public signatures must have no tunables (see parity test `test_pattern_public_signatures_have_no_tunables`, lines 190-225; add a Tier 3 equivalent).
Use `Literal` enum for `VolumeSubject` and `quality` with a parallel `Final` tuple twin (see types.py "Shared type conventions" below).

---

### `engine/ta/divergence.py` (service, event replay)

**Analogs:** `engine/ta/swings.py` (anchors), `engine/ta/breakouts.py` (immutable fact vs evolving event split), `engine/ta/structure.py` (events to link as `confirming_ref`).

Anchor access, settled swings only (swings.py lines 71-73, 81-106):
```python
def settled_by(swings: Sequence[Swing], on: dt.date) -> tuple[Swing, ...]:
    """SWING-04: swings whose settled_on is on or before `on`."""
    return tuple(s for s in swings if s.settled_on is not None and s.settled_on <= on)
```
`pattern_context(tf_bars, pivots, ind, trend_by_bar, timeframe=tf)` returns `PatternContext(... raw, reversal, converging)`; use `ctx.reversal`. `Swing` fields (types.py ~326): `timeframe, kind, formed_on, confirmed_date, price, index, settled_on`. `Swing.index` is the PIVOT bar index (`idx - FRACTAL_K`, swings.py line 40), so read `rsi14[swing.index]`, not the confirmation bar (RESEARCH Pitfall 2). `formed_on` is identity/ordering only, never as-of logic. `detected_on` = the later swing's `settled_on` (the confirmed_date of the pivot that appended its successor).
Immutable fact vs evolving event split, copy shape from `BreakoutTrigger` / `BreakoutEvent` (types.py ~lines 197-215, listed in file above): frozen dataclass of immutable facts (walk-forward-compared with `assert_events_walk_forward`) plus a wrapper with `status`, `resolved_on`, `confirming_ref` (compared with `assert_future_invariant`).
Equality guard for "equal highs do not count": `params.EQUAL_TOL_ATR` (params.py line 15, `STRUCT-02`) is the existing precedent; if a new `DIV_PRICE_MIN_ATR` is introduced it goes in `confirm_params.py`.
Confirming link: `StructureEvent` (types.py lines 140-151: `type, direction, level_kind, level_formed_on, broken_on`) and `BreakoutTrigger.trigger_date`. Reference by identity tuple `(level_kind, level_formed_on)` + `broken_on` rather than embedding the object (keeps payload small and hashable).
Provisional-tail rule: the last swing is never an anchor (SWING-04, patterns policy line 17). Add a final-history-context mutant test modelled on the existing `test_swing_04_final_history_context_mutant_is_rejected` (locate in `engine/tests/test_ta_swings.py`) plus an "adjacent candles" mutant.
Warm-up: RSI NaN under 14 bars, MACD under 33 bars -> `None` -> no divergence for the pair (never shorten the window; indicators.py docstring).

---

### `engine/ta/failures.py` (service, event replay)

**Analog:** `engine/ta/breakouts.py` `_classify` (lines 118-150) and `detect_triggers`' guard/alignment checks (lines 65-70)

Core pattern to extend, not modify (lines 123-130):
```python
follow_n, retest_n = params.FOLLOW_THROUGH_BARS, params.RETEST_WINDOW_BARS
up = trigger.direction == "breakout"
edge = trigger.edge
follow = bars[i + 1 : i + 1 + follow_n]
for b in follow:
    back_inside = b.close <= edge if up else b.close >= edge  # BRK-03 "at or inside"
    if back_inside:
        return "failed", observed, b.closed_on, None  # BRK-03, terminal (D-21-04)
```
Late failure: forward replay over bars `i + 1 + follow_n` up to `FAIL_LATE_WINDOW_BARS` with the same `<= edge` / `>= edge` close comparison. Needs the trigger's bar index: `detect_triggers` returns `(i, trigger)` pairs (line 66) but `detect_breakouts` (lines 153-157) discards `i`. Options for the plan: map `trigger_date -> index` with `{b.closed_on: i}` (as `swings.raw_swings` does) or add a sibling accessor; do NOT change `detect_breakouts`' return type (Tier 1 snapshot, D-21-04, BRK-08).
Alignment guard to copy (line 69-70): `if len(structure.trend_by_bar) != len(bars): raise ValueError("detect_triggers: structure not aligned to bars")`.
Link fields copied from `BreakoutTrigger` (types.py `BreakoutTrigger`): `zone_low, zone_high, zone_sources, edge, trigger_date, trend_at_trigger`; add `trend_at_failure = structure.trend_by_bar[idx]`. Retest link: `BreakoutEvent.retest` (`tested_failed`) is referenced, not duplicated.
Re-arm context: `_REARM_LOOKBACK` (lines 34-38) maps timeframe to bar counts; mirror this dict style for a per-timeframe window or use `cp.per_timeframe`.

---

### `engine/ta/conflicts.py` (service, transform)

**Analogs:** `engine/ta/alignment.py` (MTF conflict names, `conflicts: tuple[str, ...]` in `Alignment`, types.py ~line 250) and PAT-06 in `engine/ta/patterns.py` (`pattern_set`, `PatternSet.conflicts: tuple[str, ...]`, types.py lines 439-445; names formatted `<family>_vs_<family>` in `PATTERN_FAMILIES` order, policy PAT-06 line 33).
Read `alignment.py` (129 lines) and `patterns.py::pattern_set` when writing; they were located but their conflict bodies were not excerpted here. Key conventions: conflict output is a sorted tuple of enum-like strings; sideways/insufficient trends produce no structure-vs-X conflicts (BOS-04 convention); no function maps conflicts to a `Direction`/`Trend`.
Use a closed `Literal` ConflictName plus `CONFLICT_NAMES: Final[tuple[...]]` twin; add the twin to the `test_literal_twins_match_literals` pair list (test_ta_types.py).

---

### `engine/ta/types.py` (modify, model)

**Analog:** same file. Shared type conventions to follow:
- Phase header comment (lines 60-65): "Enum-only labels: no prose fields and no rating vocabulary (T-21-02). Collections are tuples so every instance stays hashable."
- Literal + Final tuple twin (lines 66-70, 266, 280):
```python
Trend = Literal["bullish", "bearish", "sideways", "insufficient_data"]
TRENDS: Final[tuple[Trend, ...]] = ("bullish", "bearish", "sideways", "insufficient_data")
PatternStatus = Literal["developing", "confirmed", "invalidated"]
PATTERN_STATUSES: Final[tuple[PatternStatus, ...]] = ("developing", "confirmed", "invalidated")
```
- Frozen dataclasses with `tuple[...]` collections and `Decimal | None` for unavailable values (`BreakoutTrigger`, `PatternSet`).
- Attach to `TimeframeEvidence` as a trailing defaulted field (lines 227-240); the Phase 22 precedent:
```python
    breakouts: tuple[BreakoutEvent, ...]
    # Phase 22 Tier 2 (TA-08..14); None only for direct constructions in tests
    patterns: PatternSet | None = None
```
Add `confirmation: ConfirmationSet | None = None` after `patterns`, with the same comment style. `Direction` already exists (line 70: `Literal["bullish", "bearish"]`); reuse it for divergence `kind` if desired but give new enums distinct names (`DivergenceIndicator`, `DivergenceKind`, `DivergenceStatus`, `VolumeSubject`, `VolumeQuality`, `FailureKind`, `ConflictName`). Word choice must pass the banned scan (below): no `buy/sell/hold/target/rating/signal` actions.

---

### `engine/ta/evidence.py` (modify, assembler)

**Analog:** same file, `compute_ta_evidence` (lines 55-100). Insert after patterns and before `state` (lines 79-80):
```python
        ind = compute_tf_indicators(tf_bars, trading_days=days)
        structure = analyze_structure(tf_bars, pv, ind.atr14)
        ctx = level_context(tf_bars, pv, ind)
        events = detect_breakouts(ctx, structure)
        zones = tag_broken_levels(build_zones(ctx), broken_edges(events), tf_bars=tf_bars)
        patterns = pattern_evidence(tf_bars, pv, ind, structure.trend_by_bar, timeframe=tf)
```
Add `mom = compute_tf_momentum(tf_bars)` and `confirmation = confirmation_evidence(...)`, then pass it as the new trailing positional/keyword arg in the `TimeframeEvidence(...)` call (lines 82-95, positional currently; use `confirmation=confirmation` keyword for safety). Do not pass `events[-params.MAX_BREAKOUTS_REPORTED:]` truncated lists to Tier 3; use the full `events` list (failures need events older than the reported window only if they remain in the reported window; the reported window is the contract, per RESEARCH Pattern 3).
`evidence_to_jsonable` (lines 115-116) uses `dataclasses.asdict` + `_jsonable` (Decimal -> str, date -> isoformat, tuples -> lists), so new frozen dataclasses with Decimal/date/tuple fields serialize with no change. Do not add Mapping or set fields.
Input validation stays in `compute_ta_evidence` via `_validate_ticker` / `_validate_as_of` (lines 63-64); pure modules raise `ValueError` on misalignment.

### `engine/ta/patterns.py` (modify, small, optional)

**Analog:** same file lines 345-353:
```python
def pattern_evidence(tf_bars, pivots, ind, trend_by_bar, *, timeframe) -> PatternSet:
    ctx = pattern_context(tf_bars, pivots, ind, trend_by_bar, timeframe=timeframe)
    return pattern_set(detect_patterns(ctx), ctx)
```
Per Open Question 4, add a sibling function returning `(ctx, records, PatternSet)` without changing `pattern_evidence`'s output, and update `__all__`. `test_pattern_public_signatures_have_no_tunables` (parity test lines 190-225) pins `pattern_evidence`'s parameter names `["tf_bars", "pivots", "ind", "trend_by_bar", "timeframe"]`; keep them.

---

### `engine/compute/version.py` (modify)

**Analog:** same file, lines ~79-98. Version-history comment style to extend:
```
# 1.2.0 (Phase 22 / TA-08..TA-14): Tier 2 chart patterns added ... (minor: outputs added; pivots and Tier 1 outputs
# unchanged).
# 1.2.1 (Phase 22 / 22-16, firing-review gap closure): ... (patch: numeric correction to existing pattern outputs).
TA_ENGINE_VER = "1.2.1"
```
Add `# 1.3.0 (Phase 23 / TA-15..TA-18): Tier 3 confirmation evidence added ... (minor: outputs added; Tier 1 and Tier 2 outputs unchanged)` and set `TA_ENGINE_VER = "1.3.0"`. Procedure is documented in the same file (lines ~79-95): change under `engine/ta/`, bump, `uv run pytest engine/tests/test_ta_engine_ver.py --snapshot-update`, delete any `test_ta_change_without_version_bump_is_caught.1` entry, commit all together. Note: if `confirmation` is attached to `TimeframeEvidence` the `tier1` key in `test_ta_payload_snapshot` (`asdict(compute_ta_evidence(...))`, test_ta_engine_ver.py ~line 56) will change; that is expected and is the reason for the bump. Do not regenerate unrelated snapshots.

---

### `engine/tests/ta_fixtures.py` (modify)

**Analog:** same file. Builders to extend, copy signatures and docstring style.
`path_bars` (lines 273-310):
```python
def path_bars(points, legs, *, spread=1, volumes: Sequence[int] | None = None, start=_DEFAULT_START
) -> tuple[list[AdjustedBar], list[dt.date]]:
    """Close path piecewise-linear through points with legs[i] bars from points[i] to points[i+1]. ..."""
```
`spike_volumes` (line 318):
```python
def spike_volumes(n: int, *, at: Sequence[int], base: int = 1000, spike: int = 5000) -> list[int]:
    idx = set(at)
    return [spike if i in idx else base for i in range(n)]
```
New builders to add next to these: a divergence path builder (price path with `volumes`/closes shaped so RSI/MACD fades between two swings; since RSI derives from close only, momentum fade is controlled by leg lengths/slopes via `path_bars` points+legs), a climax/contraction volume profile (`volumes=` series), a failed-breakout path (breakout then close back at/inside the edge, using `spike_volumes`). `synthetic_bars`, `zigzag_bars`, `staircase_bars`, `flat_bars`, `mirror_points` (line 312, for bearish/bullish symmetry) are also available. Real fixtures: `deep_fixture_paths()` (line 107, bbca/bbri/cbdk 5y), `load_deep_fixture(path)` (line 111), `load_replay_bars(ticker)` / `load_replay_trading_days()` (lines 56, 77).

---

### `engine/tests/test_ta_momentum.py`, `test_ta_volume.py`, `test_ta_divergence.py`, `test_ta_failures.py`, `test_ta_conflicts.py` (tests)

**Analogs:** `test_ta_indicators.py` (parity vs `compute_from_bars`), `test_ta_breakouts.py` (synthetic positive/negative), `test_ta_swings.py`, `test_ta_patterns_matrix.py`.
Convention that is mechanically enforced: every rule ID must appear as a test docstring opening, regex `"""RULE-ID(?!\d)` (parity test lines 151-160):
```python
untested = [r for r in pattern_rules.PATTERN_RULES
            if not any(re.search(rf'"""{re.escape(r)}(?!\d)', t) for t in texts)]
```
so every `VOL-xx/MOM-xx/DIV-xx/FAIL-xx/CFL-xx` needs a test whose docstring begins `"""VOL-01: ...`. Likewise every rule needs a `# RULE-ID` marker comment in its owning module (`test_every_pattern_rule_marked_in_its_module`, lines 138-148, via `missing_markers`).
Module headers: `from __future__ import annotations`, hermetic (no `integration` mark), see test_ta_patterns_walk_forward.py lines 1-5.
Non-vacuity: assert deep fixtures actually produce divergences/failures (RESEARCH TA-16 row).

---

### `engine/tests/test_ta_confirmation_walk_forward.py` (test, walk-forward)

**Analog:** `engine/tests/test_ta_patterns_walk_forward.py` (copy structure)
Constants (lines 50-57): `TICKERS = ("BBCA","BBRI","CBDK")`, `PERTURBS = (spike_future, crash_future)`, `REPLAY_STEP = 5`, `DEEP_STEP = 25`, `REPLAY_TFS`, `ALL_TFS`.
Cached loaders (lines 59-76) and `_ctx` builder (lines 80-86):
```python
def _ctx(tf, bars, d, td) -> PatternContext:
    tf_bars = to_timeframe(bars, timeframe=tf, as_of=d, trading_days=td)
    pv = pivots_from_bars(bars, timeframe=tf, as_of=d, trading_days=td)
    ind = compute_tf_indicators(tf_bars, trading_days=[x for x in td if x <= d])
    trend = analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar
    return pattern_context(tf_bars, pv, ind, trend, timeframe=tf)
```
Harness calls (lines 179, 192, 206-208, 227-229). Exact signatures from `engine/tests/walk_forward.py`:
```python
def assert_events_walk_forward[E](event_fn, bars, trading_days, dates, *, known_on: Callable[[E], dt.date])
def assert_future_invariant[T](fn, bars, trading_days, dates, *, perturb: PerturbFn)
# event_fn / fn signature: (bars, as_of, trading_days) -> value
assert_future_invariant(set_fn(tf), bars, days, dates, perturb=perturb)   # perturb keyword, one adversary per call
assert_events_walk_forward(creations_fn(tf), bars, days, dates, known_on=lambda k: k.created_on)
```
Note: the RESEARCH code sample passes `adversaries=(...)`, which is wrong; the real keyword is `perturb=` and tests parametrize over `PERTURBS`. Mapping: divergence identity facts -> `assert_events_walk_forward(known_on=lambda f: f.detected_on)`; divergence status, failures, volume and conflicts -> `assert_future_invariant`. Failures' known-on is `failed_on`. Use `decimate(walk_forward_dates(bars), step=...)`. Add the replay-order pinning test (Phase 22 A14 analogue; see `_Transition` helper in the Phase 22 walk-forward file after line 232 for the transition-stream pattern).

---

### `engine/tests/test_ta_confirmation_policy_parity.py` (test, parity)

**Analog:** `engine/tests/test_ta_pattern_policy_parity.py` (225 lines). Copy all of: imports from `engine.tests.test_ta_policy_parity` (`NAME_RE, missing_markers, param_mismatches, parse_params, parse_rules`, lines 16-22), `POLICY = REPO_ROOT / "policy" / "ta-confirmation.md"`, `code_params()` (lines 35-39), `test_rule_counts_by_prefix` (hard-coded per-prefix counts and total, lines 42-52), `test_policy_rules_equal_registry`, `test_policy_params_equal_code`, `test_params_are_decimal_or_int_by_name`, `test_param_edit_is_detected` (monkeypatch), `test_rule_text_edit_is_detected`, `test_tier1_tier2_tier3_registries_disjoint` (lines 88-93, extend to three registries and `set(CONFIRM_RULE_MODULES) == prefixes3`), `test_per_timeframe_reads_at_call_time`, `test_no_tier1_names_leak...`, `test_policy_structure`, `test_every_*_rule_marked_in_its_module`, `test_every_*_rule_has_a_test` (add the new test files; keep `skip = {"test_ta_policy_parity.py", "test_ta_pattern_policy_parity.py", <this file>}`), `test_no_fractional_literals_in_*_modules` (AST scan lines 163-187: no `Decimal("x.y")` literal or float constant assigned to a tunable-named variable inside the Tier 3 modules, so every threshold lives in `confirm_params.py`), and `test_*_public_signatures_have_no_tunables` (lines 190-225, `inspect.signature` parameter names pinned).

---

### `engine/tests/test_ta_confirmation_vocab.py` (test, scan) and `test_ta_conflicts.py` no-verdict checks

**Analog (partial):** `BANNED` regex defined at `engine/tests/test_ta_types.py` line ~42 (includes `"target price"`; asserted at line ~150, `assert BANNED.search(text) is None`) and RESEARCH's T-21-02 / T-22-01 convention. Read the `BANNED` definition in full when writing; there is no pre-existing scan over Literal values or `dataclasses.fields` of Tier 3 types, nor an AST scan for conflicts-to-Direction mapping, so those parts are new (planner should use RESEARCH Pattern 5 items 1-4). Reuse `typing.get_args` as in `test_literal_twins_match_literals` (test_ta_types.py lines ~126-140) to enumerate Literal values and run `BANNED` over them and over every dataclass field name; forbidden conflict field names: `bias, verdict, net, score, resolved, winner, direction`. For the AST scan, copy the `ast.parse(path.read_text("utf-8"))` + `ast.walk` skeleton from the parity test lines 163-187.

---

### `scripts/ta_tier3_report.py` and `engine/tests/test_ta_tier3_report.py`

**Analog:** `scripts/ta_pattern_report.py` (about 380 lines) and `engine/tests/test_ta_pattern_report.py`
Header (lines 1-48): docstring citing "RESEARCH Pitfall 6 ... reads committed fixtures only (no DB, no network). Evidence only, never a rating."; imports include `from unittest import mock`, `from engine.ta import pattern_params` (use `confirm_params as cp`), `deep_fixture_paths, load_deep_fixture`, `TA_ENGINE_VER`.
Plausibility ceilings mirrored in the policy doc (lines 53-55):
```python
DEFAULT_OUT = ".planning/phases/22-ta-tier-2-chart-patterns/22-PATTERN-MEASUREMENTS.md"
WINDOW = 250
PATTERN_ACTIVE_SHARE_MAX = Decimal("0.12")       # mirrored in policy/ta-patterns.md (D-22-14)
ANY_PATTERN_ACTIVE_SHARE_MAX = Decimal("0.50")   # mirrored in policy/ta-patterns.md (D-22-14)
SENSITIVITY_GRID: Final[dict[str, tuple[Decimal | int, ...]]] = {
    "SWING_MIN_ATR_REVERSAL": (Decimal("2.5"), Decimal("3.0"), Decimal("4.0")), ...
}
Fixture = tuple[str, list[AdjustedBar], list[dt.date]]
```
New `DEFAULT_OUT` -> `.planning/phases/23-ta-tier-3-confirmation-signals/23-TIER3-MEASUREMENTS.md`. Function layout to copy: `_pct`, `tier1_inputs(...)` (line 65), `contexts(fixtures)` (line 78), `build_report(fixtures, *, detector)` (line 153; detector is injectable so tests can bite), `build_sensitivity` (line 288, patches module attributes via `mock.patch.object(pattern_params, name, value)` which is why params are read via `cp.NAME` at call time), and `main` (lines 349-383: argparse with `--out`, `--sensitivity`, `--extra-fixtures`, returns 0, `raise SystemExit(main(sys.argv))`). Bite test pattern: `test_ta_pattern_report.py` constructs a synthetic record/context (`_record`, lines 31-50) and asserts the report prints an `IMPLAUSIBLE` flag; copy for the Tier 3 detectors. Also the test reads the policy doc (`POLICY = ... / "policy" / "ta-patterns.md"`) to check that report constants equal the documented ones; mirror with `ta-confirmation.md`.
Wave 0 measurement (RESEARCH Open Question 1): the report should count divergences per timeframe and indicator for settled swings vs raw swings (`settled_by(ctx.reversal, ...)` vs `ctx.raw`).

---

### `engine/tests/test_ta_engine_ver.py` and snapshots (regenerate)

**Analog:** same file. Two snapshots (`test_ta_payload_snapshot`, `test_ta_engine_ver_snapshot`) built from `_ta_payload()` (lines 36-57), which already includes `"tier1": asdict(compute_ta_evidence("BBCA", bars, trading_days, as_of))`; Tier 3 flows into it automatically. Regenerate only this file's snapshots with `--snapshot-update`. Also update `test_ta_evidence.py` (serialization of the new field) and `test_ta_types.py` (twins, frozen/hashable checks, lines ~120-125 loop over instances asserting `FrozenInstanceError` and hashability) for the new types.

---

## Shared Patterns

### Call-time parameter reads
**Source:** `engine/ta/breakouts.py` lines 77, 123-124, 135 (`params.REARM_MARGIN_ATR`, `params.FOLLOW_THROUGH_BARS`, `params.BREAKOUT_VOL_RATIO_MIN`) and `engine/ta/swings.py` line 49 (`pp.SWING_MIN_ATR_REVERSAL`).
**Apply to:** every Tier 3 module. `from engine.ta import confirm_params as cp`, then `cp.NAME` inside functions; never `from ... import NAME`, never module-level caches of values. Required so the report's sensitivity grid and `monkeypatch.setattr` tests work.

### Decimal/float boundary
**Source:** `engine/ta/indicators.py` lines 46-61 and `engine.compute.indicators._dec, PRICE_QUANT, RATIO_QUANT`; `breakouts.py` line 33 `_RATIO_Q: Final = Decimal(1).scaleb(-params.RATIO_QUANT_DP)` with `.quantize(_RATIO_Q)` (line 95).
**Apply to:** momentum, volume, divergence, failures. Floats only inside talib calls; all emitted values Decimal; unavailable is `None`, never a shortened window.

### Causality and replay
**Source:** `engine/ta/breakouts.py` docstring lines 1-11 ("Strictly causal: never reads a pivot's hindsight formation timestamp"; "Pitfall 2 split"), `swings.py` docstring lines 1-6 ("availability keys off confirmed_date; formed_on is identity only"), `breakouts.py` line 73 (`zone_bands(ctx, end_index=i - 1)`: data through t-1 only).
**Apply to:** all Tier 3 modules; status found by forward bar replay, never by scanning final lists.

### Fact vs status split
**Source:** `BreakoutTrigger` / `BreakoutEvent` (types.py `BreakoutTrigger`, `BreakoutEvent`) and `walk_forward.py` two modes.
**Apply to:** divergence (facts walk-forward, status future-invariant), failures, volume-at-trigger.

### Evidence-only vocabulary (no ratings, no verdicts)
**Source:** types.py lines 60-65 header; policy intro sentence; `BANNED` in `engine/tests/test_ta_types.py`; PAT-06 "no code resolves a conflict".
**Apply to:** all types, enum values, conflict names, policy text. Names describe observations (`bearish_rsi_divergence`, `weak_volume`, `failed_breakout`).

### Validation/errors
**Source:** `engine/ta/indicators.py` lines 41-44, `breakouts.py` lines 69-70, `swings.py` lines 90-95 (`raise ValueError(...)` on misaligned or wrong-timeframe input; no try/except in pure modules). Shell-level validation stays in `evidence.py` (`_validate_ticker`, `_validate_as_of`).
**Apply to:** all pure Tier 3 functions: check parallel-series lengths equal `len(tf_bars)`.

### Persistence and boundaries
**Source:** evidence.py docstring lines 1-6 (D-21-01: computed on demand, nothing persisted); PAT-08.
**Apply to:** nothing in Tier 3 touches Postgres, MCP, or `store.py`; no migration.

## No Analog Found

| File / aspect | Role | Reason |
|---|---|---|
| Static/AST scan proving no code maps conflicts to `Direction`/`Trend` | test | Only the fractional-literal AST scan exists (parity test lines 163-187); the consumer-scan logic is new |
| Scan of every Literal value and dataclass field name against `BANNED` | test | `BANNED` is applied to rendered text in `test_ta_types.py`, not yet to Literal values; extension is new |
| OBV/RSI/MACD series at weekly/monthly | utility | Existing indicators produce these only daily, in `engine/compute/indicators.py::compute_from_bars` (not to be edited); `engine/ta/indicators.py` is the pattern, the content is new |
| Divergence (same-kind swing pair + indicator comparison) | service | No existing code compares an indicator to swing price; pair iteration over `PatternContext.reversal` is new (modelled on `patterns_reversal.py` DBL pair/triple scans, not excerpted here) |

## Metadata

**Analog search scope:** `engine/ta/*.py`, `engine/tests/test_ta_*.py`, `engine/tests/{walk_forward,ta_fixtures}.py`, `engine/compute/{version,indicators}.py`, `scripts/ta_pattern_report.py`, `policy/ta-patterns.md`.
**Files read in whole or in relevant part:** pattern_params, pattern_rules (header, tail), indicators, swings, breakouts, evidence, types (Phase 21/22 sections), params, walk_forward (harness functions), ta_fixtures (builders), test_ta_pattern_policy_parity, test_ta_patterns_walk_forward (top), test_ta_engine_ver (top), test_ta_pattern_report (top), ta_pattern_report (header/main), version.py (comment block), policy/ta-patterns.md (head, params table).
**Not read in full (planner should skim):** `engine/ta/alignment.py`, `pattern_confidence.py`, `patterns.py` `pattern_set`, `patterns_reversal.py`, `structure.py`, `test_ta_breakouts.py`, `test_ta_swings.py`, `test_ta_patterns_matrix.py`, and `.planning/phases/22-ta-tier-2-chart-patterns/22-*-PLAN.md` for plan-shape precedent (e.g. 22-14 coverage plan, 22-16 sign-off checkpoint).
**Pattern extraction date:** 2026-10-09
