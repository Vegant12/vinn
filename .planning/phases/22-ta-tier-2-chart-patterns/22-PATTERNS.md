# Phase 22: TA Tier 2 - Chart Patterns - Pattern Map

**Mapped:** 2026-10-08
**Files analyzed:** 28 new/modified (13 source/policy/script, 11 new tests, 4 modified)
**Analogs found:** 28 / 28 (all Phase 20/21 in-repo; no CONTEXT.md exists, file list taken from 22-RESEARCH.md "Recommended Project Structure")

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `engine/ta/pattern_params.py` | config | none (constants) | `engine/ta/params.py` | exact |
| `engine/ta/pattern_rules.py` | config (registry) | none | `engine/ta/rules.py` | exact |
| `policy/ta-patterns.md` | policy doc | none | `policy/ta-structure.md` | exact |
| `engine/ta/swings.py` | utility | transform (stream over confirmed pivots) | `engine/ta/structure.py` (`label_swings`, `analyze_structure`) | role-match |
| `engine/ta/trendlines.py` | utility | transform | `engine/ta/levels.py` (`zone_bands`, `cluster_candidates`) | partial |
| `engine/ta/patterns_reversal.py` | service | transform (stateless gate) | `engine/ta/breakouts.py` (`detect_triggers`) | role-match |
| `engine/ta/patterns_converging.py` | service | transform | `engine/ta/breakouts.py` | role-match |
| `engine/ta/patterns_flags.py` | service | transform | `engine/ta/breakouts.py` | role-match |
| `engine/ta/patterns_cup.py` | service | transform | `engine/ta/breakouts.py` | role-match |
| `engine/ta/pattern_confidence.py` | utility | transform (points to band) | `engine/ta/levels.py::_strength` | role-match |
| `engine/ta/patterns.py` | service (orchestrator) | event-driven + per-bar replay | `engine/ta/breakouts.py` (`detect_triggers` + `_classify` + `detect_breakouts`) | exact |
| `engine/ta/types.py` (modify: append Tier 2 types) | model | n/a | same file, Phase 21 block (lines 70-258) | exact |
| `engine/ta/evidence.py` (modify: add `patterns`) | service | request-response | same file `compute_ta_evidence` | exact |
| `engine/compute/version.py` (modify: `1.1.1` to `1.2.0`) | config | n/a | same file line 93 | exact |
| `scripts/ta_pattern_report.py` | script | batch / file-I/O (fixtures) | `scripts/ta_tier1_report.py` | exact |
| `engine/tests/ta_fixtures.py` (modify: Tier 2 builders) | test util | transform | same file `zigzag_bars`/`synthetic_bars` (lines 173-250) | exact |
| `engine/tests/test_ta_swings.py` | test | unit | `engine/tests/test_ta_structure.py` | role-match |
| `engine/tests/test_ta_trendlines.py` | test | unit | `engine/tests/test_ta_levels.py` | role-match |
| `engine/tests/test_ta_patterns_reversal.py` | test | unit (synthetic) | `engine/tests/test_ta_breakouts.py` | role-match |
| `engine/tests/test_ta_patterns_converging.py` | test | unit + generated grid | `engine/tests/test_ta_alignment.py` (64-combination table) | role-match |
| `engine/tests/test_ta_patterns_flags.py` | test | unit | `engine/tests/test_ta_breakouts.py` | role-match |
| `engine/tests/test_ta_patterns_cup.py` | test | unit + property + mutant | `engine/tests/test_ta_breakouts.py` | partial |
| `engine/tests/test_ta_pattern_confidence.py` | test | unit + property | `engine/tests/test_ta_levels.py` (strength tests) | role-match |
| `engine/tests/test_ta_patterns_lifecycle.py` | test | unit + fixture-matrix | `engine/tests/test_ta_breakouts.py` | role-match |
| `engine/tests/test_ta_pattern_policy_parity.py` | test | file-scan | `engine/tests/test_ta_policy_parity.py` | exact |
| `engine/tests/test_ta_patterns_walk_forward.py` | test | walk-forward + mutants | `engine/tests/test_ta_tier1_walk_forward.py` | exact |
| `engine/tests/test_ta_pattern_report.py` | test | smoke + bite | `engine/tests/test_ta_tier1_report.py` | exact |
| `engine/tests/test_ta_engine_ver.py` (modify: add patterns to payload, regenerate snapshots) | test | snapshot | same file | exact |

## Pattern Assignments

### `engine/ta/pattern_params.py` (config)

**Analog:** `engine/ta/params.py` (whole file, 40 lines)

Copy the docstring contract, `Final` typing, rule-ID trailing comments, Decimal for ratios and `int` for `*_BARS`/`*_CAP`/`MAX_*`/`*_DP`. The parity test's `INT_PARAM_RE` (`(_BARS(_.*)?|_PERIOD|_CAP|_DP)$|^STRENGTH_.*_MIN$|^MIN_SWINGS_PER_KIND$|^MAX_`) decides int vs Decimal, so name new params to fit it (for example `DOUBLE_MIN_SEP_BARS_DAILY` int, `POLE_MIN_ATR` Decimal; a points param like `CONF_HIGH_MIN` would be Decimal under that regex, so either extend the regex copy in the new parity test or name it `CONF_HIGH_MIN_CAP`-style; decide explicitly).

```python
"""engine/ta/params.py -- the ONLY file holding Tier 1 tunables (D-21-09).

Mirrored in policy/ta-structure.md and parity-tested by engine/tests/test_ta_policy_parity.py.
Any edit changes TA output and requires a TA_ENGINE_VER bump in the same commit.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Final

EQUAL_TOL_ATR: Final = Decimal("0.10")  # STRUCT-02
LEVEL_LOOKBACK_BARS_DAILY: Final = 250  # ZONE-01, ZONE-05
LEVEL_LOOKBACK_BARS_WEEKLY: Final = 104  # ZONE-01, ZONE-05
LEVEL_LOOKBACK_BARS_MONTHLY: Final = 60  # ZONE-01, ZONE-05
MAX_BREAKOUTS_REPORTED: Final = 3  # evidence payload bound
PRICE_QUANT_DP: Final = 4
RATIO_QUANT_DP: Final = 2
```

Per-timeframe triplets (`*_BARS_DAILY/_WEEKLY/_MONTHLY`) follow the `LEVEL_LOOKBACK_BARS_*` precedent and are looked up through a `dict[Timeframe, int]` as in `breakouts.py` lines 38-42. Reuse (import) `ATR_PERIOD`, `PRICE_QUANT_DP`, `RATIO_QUANT_DP` from `engine.ta.params`; do not redeclare them (the Tier 1 parity test pins 29 params in `params.py` and the new module must not add to it).

---

### `engine/ta/pattern_rules.py` (config registry)

**Analog:** `engine/ta/rules.py`

```python
# ruff: noqa: E501
from __future__ import annotations
from typing import Final

# Statements are byte-identical to policy/ta-structure.md and are not wrapped.
RULES: Final[dict[str, str]] = {
    "STRUCT-01": "Each confirmed swing is labelled ...",
}

RULE_MODULES: Final[dict[str, str]] = {
    "STRUCT": "engine/ta/structure.py",
    "ZONE": "engine/ta/levels.py",
}
```

New prefixes per RESEARCH Pattern 8: `SWING`, `TL` (TL-01..TL-06), `DBL`, `HS`, `TRI`, `WEDGE`, `FLAG`, `CUP`, `CONF`, `PSTAT`. Rule ID format must match `[A-Z]+-\d{2}`. Each ID needs a `# RULE-ID` marker comment in its owning module and a test whose docstring begins with the ID.

---

### `policy/ta-patterns.md` (policy doc)

**Analog:** `policy/ta-structure.md`

Copy exactly: H1, intro paragraph (evidence-only sentence is asserted verbatim: `"never carries BUY, SELL or HOLD, a rating"`), and headings `## Rules`, `## Parameters`, `## Decisions`, `## Known limitations`. Rule line format (regex `^- \*\*([A-Z]+-\d{2})\*\*: (.+)$`):

```
- **STRUCT-01**: Each confirmed swing is labelled against ...
```

Parameter table row format (regex `^\| \`([A-Z][A-Z0-9_]*)\` \| ([0-9]+(?:\.[0-9]+)?) \|`): `` | `EQUAL_TOL_ATR` | 0.10 | ``. Decisions go under `## Decisions` as `D-22-01..` (D-22-01 = trendline convention, TA-14, must be written before any family module depends on it). Also mirror the report's `PATTERN_ACTIVE_SHARE_MAX` cap here (RESEARCH Pattern 7).

---

### `engine/ta/swings.py` (utility, transform over confirmed pivots)

**Analog:** `engine/ta/structure.py` (`label_swings`, lines 66-100; `analyze_structure` lines 122-195) and `engine/ta/pivots.py::swing_order` (lines 60-63).

Core idiom to copy: ordering via `swing_order`, ATR looked up at the later pivot's confirmation bar (STRUCT-02), `None` ATR means skip, `confirmed_date`-keyed availability pointer (`ptr`) in a per-bar loop:

```python
for bar in tf_bars:
    while ptr < len(swings) and swings[ptr].confirmed_date <= bar.closed_on:  # STRUCT-04
        s = swings[ptr]
        latest[s.kind] = s
        counts[s.kind] += 1
        ptr += 1
```

Types: frozen dataclass carrying `formed_on` (NOT `formation_date`) as in `LabeledSwing` (`types.py` lines 111-130, `from_pivot` classmethod). Add `settled_on`.

**Hard constraint (D-03 scan):** the string `formation_date` must not appear in any new module, docstring or comment (`engine/tests/test_ta_pivots.py` regex `\bformation_date\b` over engine/, mcp_servers/, scripts/). Use `p.formation_date` only via `swing_order` and `LabeledSwing.from_pivot`-style constructors... but note `Pivot.formation_date` is an attribute name; if a new module must read it, check the allowlist in `test_ta_pivots.py` first (structure.py/levels.py precedent: they read it through `LabeledSwing.from_pivot` which lives in `types.py`). Add a `Swing.from_pivot` classmethod in `types.py` (already allowlisted) and have `swings.py` call it.

Entry-point input pattern (from `breakouts.py` lines 79-83, a `ValueError` on misaligned inputs):

```python
if len(structure.trend_by_bar) != len(bars):
    raise ValueError("detect_triggers: structure not aligned to bars")
```

---

### `engine/ta/trendlines.py` (utility, transform)

**Analog:** `engine/ta/levels.py` (pure Decimal helpers over bars; read `cluster_candidates` lines 80-95 and `zone_bands` lines 96-152 for style: Decimal arithmetic, `params.X` read at call time, no float).

Code sketch comes from RESEARCH "Two-anchor line and containment". Use `Decimal` only; slope in price per BAR index; project with `at(line, index)`. Keep the module the only constructor of `Line` (a source-scan test in `test_ta_pattern_policy_parity.py` or `test_ta_trendlines.py`, copying the `ast.walk` idiom from `test_no_fractional_literals_outside_params`).

---

### `engine/ta/patterns_reversal.py`, `patterns_converging.py`, `patterns_flags.py`, `patterns_cup.py` (service, stateless gates)

**Analog:** `engine/ta/breakouts.py` (`detect_triggers`, lines 76-131)

**Imports pattern** (lines 14-41):
```python
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Final

from engine.ta import params
from engine.ta.levels import LevelContext, zone_bands
from engine.ta.structure import StructureResult
from engine.ta.types import (BreakoutDirection, BreakoutEvent, ..., Timeframe, TimeframeBar, ZoneBand)

_RATIO_Q: Final = Decimal(1).scaleb(-params.RATIO_QUANT_DP)
_REARM_LOOKBACK: Final[dict[Timeframe, int]] = {
    "daily": params.LEVEL_LOOKBACK_BARS_DAILY,
    "weekly": params.LEVEL_LOOKBACK_BARS_WEEKLY,
    "monthly": params.LEVEL_LOOKBACK_BARS_MONTHLY,
}
```
Use `from engine.ta import pattern_params as pp` in the same way.

**Core pattern** (breakouts.py 79-131): causal loop over bar index `i`, read ATR at the right bar (`ctx.ind.atr14[i - 1]`), skip when `None`, `Decimal` quantize via `_RATIO_Q`, cite rule ID as `# BRK-01` inline markers, deterministic final `out.sort(key=...)`. Params are read at call time (`rearm = params.REARM_MARGIN_ATR  # BRK-09, read at call time`) so the report sensitivity grid can monkeypatch them.

**Zero-ATR handling** (lines 112-114):
```python
dist: Decimal | None = None
if atr_prev is not None and atr_prev != 0:  # BRK-02: unavailable when ATR is zero
    dist = (beyond / atr_prev).quantize(_RATIO_Q)
```
Gate functions take `(swings, ctx/ATR, tf)` only; no tunables in signatures (enforced by a signature test copied from `test_public_signatures_have_no_tunables`).

---

### `engine/ta/pattern_confidence.py` (utility, points to band)

**Analog:** `engine/ta/levels.py::_strength` (lines 170-196), the integer-points-to-ordinal-band precedent (ZONE-06: `STRENGTH_STRONG_MIN`/`STRENGTH_MODERATE_MIN` thresholds, capped components). Read it before writing `compose`. Code sketch for the single ceiling site is in RESEARCH "Confidence composer with the single ceiling site". `compose` must be the only constructor of the band; the `inspect`/source-scan test copies the `ast` scan style from `test_no_fractional_literals_outside_params`.

---

### `engine/ta/patterns.py` (orchestrator, event-driven creation + per-bar lifecycle replay)

**Analog:** `engine/ta/breakouts.py` structure as a whole: immutable-fact dataclass plus evolving-status dataclass, `detect_triggers` (candidate creation, event-driven) then `_classify` (as_of-evolving status) then `detect_breakouts` wrapper.

Module docstring precedent (lines 1-13) states the Pitfall-2 split: "`BreakoutTrigger` holds immutable facts known at trigger_date (walk-forward compared). `BreakoutEvent.status / bars_observed / resolved_on / retest` evolve with as_of (future-invariance compared)." Mirror: `PatternAnchorSet`/identity `(family, timeframe, anchor formed_on dates)` + `created_on` immutable; `status`, `resolved_on` evolve.

Wrapper idiom (lines 150-154):
```python
def detect_breakouts(ctx: LevelContext, structure: StructureResult) -> list[BreakoutEvent]:
    return [
        BreakoutEvent(t, *_classify(t, ctx.tf_bars, i))
        for i, t in detect_triggers(ctx, structure)
    ]
```
Close-based status transitions: copy the `_classify` shape (lines 134-147): loop later bars, compare `b.close` to the level, return `(status, observed, resolved_on, ...)`; terminal states return early.

Trend context input: `analyze_structure(tf_bars, pv, ind.atr14).trend_by_bar[i]` (same as `trend_at_trigger=structure.trend_by_bar[i]` at breakouts.py line 125).

---

### `engine/ta/types.py` (modify, append Tier 2 types)

**Analog:** same file, Phase 21 block.

Conventions to copy: banner comment, `Literal` plus matching `Final` tuple constant, frozen dataclasses, tuples for collections, enum-only labels (no prose fields, T-21-02):

```python
BreakoutStatus = Literal["developing", "confirmed", "weak", "failed"]
BREAKOUT_STATUSES: Final[tuple[BreakoutStatus, ...]] = ("developing", "confirmed", "weak", "failed")

@dataclass(frozen=True)
class BreakoutEvent:
    trigger: BreakoutTrigger
    status: BreakoutStatus
    bars_observed: int
    resolved_on: dt.date | None
    retest: RetestStatus | None
```
New: `PatternFamily`/`PATTERN_FAMILIES` (13), `PatternStatus` (developing/confirmed/invalidated), `Confidence` (low/medium/high), `PatternLevel(role, side, price)`, `PatternPoint`, `PatternEvent`, `PatternSet`, `Swing` (with `from_pivot`, see swings.py note). Append `patterns` as the LAST field of `TimeframeEvidence` WITH a default (`patterns: PatternSet | tuple = ()`); the Phase 21 class (lines 226-239) is constructed positionally in `evidence.py` and in `test_ta_alignment.py`/`test_ta_types.py`, so a non-default or mid-class field breaks them.

---

### `engine/ta/evidence.py` (modify)

**Analog:** `compute_ta_evidence` (lines 54-98). Add the pattern call after `zones`/`events` are built and append the result positionally last in the `TimeframeEvidence(...)` call:

```python
ind = compute_tf_indicators(tf_bars, trading_days=days)
structure = analyze_structure(tf_bars, pv, ind.atr14)
ctx = level_context(tf_bars, pv, ind)
events = detect_breakouts(ctx, structure)
...
tuple(events[-params.MAX_BREAKOUTS_REPORTED:]),
```
Reuse the already-computed `pv`, `ind`, `structure` (do not recompute pivots; one pivot series). `_jsonable`/`evidence_to_jsonable` (lines 100-115) must handle the new dataclasses; check it before adding types.

---

### `engine/compute/version.py` (modify)

Line 93 `TA_ENGINE_VER = "1.1.1"` to `"1.2.0"` in the same commit that adds `patterns` to evidence. Read lines 79-92 (bump rules) first. Both `test_ta_engine_ver.py` snapshots regenerate; delete any stray `.1` entry the tamper test leaves (quirk documented in that test file).

---

### `scripts/ta_pattern_report.py` (script, batch over committed fixtures)

**Analog:** `scripts/ta_tier1_report.py`

**Imports/constants pattern** (lines 11-47):
```python
from engine.compute.version import TA_ENGINE_VER
from engine.ta import params
from engine.ta.indicators import compute_tf_indicators
from engine.ta.pivots import confirmed_as_of, detect_pivots
from engine.ta.timeframes import to_timeframe
from engine.ta.types import TIMEFRAMES
from engine.tests.ta_fixtures import deep_fixture_paths, load_deep_fixture

DEFAULT_OUT = ".planning/phases/21-ta-tier-1-market-structure-levels/21-TIER1-MEASUREMENTS.md"
WINDOW = 250
TRIGGER_SHARE_MAX = Decimal("0.20")
SENSITIVITY_GRID: Final[dict[str, tuple[Decimal | int, ...]]] = {...}
Fixture = tuple[str, list[AdjustedBar], list[dt.date]]
```
New `DEFAULT_OUT` = `.planning/phases/22-ta-tier-2-chart-patterns/22-PATTERN-MEASUREMENTS.md`; `PATTERN_ACTIVE_SHARE_MAX` (start 0.12) lives in the script's constants.

**Core pattern** (lines 66-90): `build_report(fixtures, *, ...)` validates args (`raise ValueError`), deterministic header date from last fixture bar (`generated = max(f[1][-1].ts for f in fixtures)`, IN-05, never wall clock), per-ticker `for tf in TIMEFRAMES:` rebuild `to_timeframe` -> `confirmed_as_of(detect_pivots(...))` -> `compute_tf_indicators`, accumulate row strings plus `flags: list[str]`. Flags use the literal prefix `IMPLAUSIBLE: {ticker} {tf} ...` (lines 106, 124, 139, 156). Also copy `build_sensitivity(fixtures, grid=...)` which uses `unittest.mock` to patch params and must restore them (test: `test_build_sensitivity_restores_params`) and `main(argv)` with `--out`. Report both active share and onset rate (RESEARCH Pattern 7).

---

### `engine/tests/ta_fixtures.py` (modify, Tier 2 synthetic builders)

**Analog:** same file `zigzag_bars` (lines 208-234) and `synthetic_bars` (173-205).

```python
def zigzag_bars(points, *, leg_bars: int = 4, volumes=None, start=_DEFAULT_START):
    """Close path piecewise-linear through points, leg_bars bars per leg.
    high = close + 1, low = close - 1. Points must alternate direction so every turning point
    is a strict k=2 fractal."""
    ...
    return synthetic_bars([c + 1 for c in closes], [c - 1 for c in closes],
                          closes=closes, volumes=volumes, start=start)
```
Builders return `(bars, trading_days)` with Decimal-exact prices, `adj_factor == 1`, deterministic. Build double top/bottom, H&S, converging two-line (controllable slopes), pole+consolidation, cup with controllable dwell by composing `zigzag_bars` point lists with large enough legs that the 3x-ATR zigzag filter accepts them (note: `high = close + 1` fixes ATR small, so point amplitudes of tens of price units clear the filter easily; use `synthetic_bars` directly where the dwell/slope needs bar-level control). `flat_bars(n, volume=0)` already gives the no-pattern/illiquid fixture. Real data: `load_replay_bars`, `load_replay_trading_days`, `deep_fixture_paths`, `load_deep_fixture` (BBCA/BBRI/CBDK 5y).

---

### `engine/tests/test_ta_pattern_policy_parity.py` (test, file-scan)

**Analog:** `engine/tests/test_ta_policy_parity.py` (exact)

Import the helpers rather than copy: `from engine.tests.test_ta_policy_parity import parse_rules, parse_params, param_mismatches, missing_markers, NAME_RE, INT_PARAM_RE`. Note `code_params()` there is hard-wired to `engine.ta.params`; write a local `code_params()` over `pattern_params` using the same comprehension:

```python
def code_params() -> dict[str, Decimal | int]:
    return {n: v for n, v in vars(params).items()
            if NAME_RE.match(n) and isinstance(v, (Decimal, int))}
```
Tests to replicate: rule counts by prefix, `policy rules == registry`, `policy params == code` (with a `len(doc) == N` pin), `params are Decimal or int` (no float/bool), bite tests for param drift and rule drift (monkeypatch + `.replace(...)` on the policy text), `RULE_MODULES` prefix coverage, doc structure + evidence-only sentence, every rule has `# ID` marker in its module (`missing_markers`), every rule has a test (regex `rf'"""{re.escape(r)}(?!\d)'` over test files), no fractional `Decimal("x.y")` literals outside `pattern_params.py` (copy the `ast.walk` block, with a new module tuple `PATTERN_MODULES = ("swings", "trendlines", "patterns_reversal", ..., "patterns")`), public signatures have no tunables (`inspect.signature` list equality), plus the new `formation_date` absence (already covered globally by test_ta_pivots).

**Caution:** the existing `test_every_rule_has_a_test` globs `test_ta_*.py` excluding only `test_ta_policy_parity.py`; new `test_ta_pattern_*`/`test_ta_patterns_*` files will be included in that Tier 1 scan too, harmlessly (it only needs Tier 1 IDs somewhere). For the new test, scan only the new files plus exclude `test_ta_pattern_policy_parity.py` itself.

---

### `engine/tests/test_ta_patterns_walk_forward.py` (test, walk-forward + mutants)

**Analog:** `engine/tests/test_ta_tier1_walk_forward.py` and `engine/tests/walk_forward.py`

Header constants to copy (lines 47-57 of the analog):
```python
TICKERS = ("BBCA", "BBRI", "CBDK")
PERTURBS = (spike_future, crash_future)
REPLAY_STEP = 5
DEEP_STEP = 25
@cache
def _replay(ticker: str) -> tuple[list[AdjustedBar], list[dt.date]]:
```
Harness calls (signatures in `walk_forward.py` lines 170-260):
```python
assert_future_invariant(fn, bars, days, decimate(dates, step=REPLAY_STEP), perturb=spike_future)
assert_events_walk_forward(settled_swings_fn, bars, days, dates, known_on=lambda s: s.settled_on)
```
`fn(bars, as_of, trading_days)` is the `EvidenceFn` signature. Mutant tests assert `pytest.raises(WalkForwardViolation)` for each deliberately broken variant (anchor on provisional swing; confirm on settle bar; breakout reading bar after as_of; trendline anchor from future swing; cup ceiling removed). Keep it hermetic (no integration mark; Tier 1 `INTEGRATION_ALLOWLIST` convention).

---

### `engine/tests/test_ta_pattern_report.py` (test, smoke + bite)

**Analog:** `engine/tests/test_ta_tier1_report.py` (exact). Copy: `build_report` has all section headings and `< 30` s via `time.monotonic()`; `build_report` rejects bad step; `main(["prog", "--out", str(out), ...]) == 0` writes tickers `BBCA/BBRI/CBDK`; `build_sensitivity` restores params and rejects unknown names. Add (new): bite test where a stub detector firing every day must yield an `IMPLAUSIBLE` flag, and regression that committed fixtures at frozen params produce zero flags.

---

### Family/lifecycle/confidence/swings/trendline unit tests

**Analog:** `engine/tests/test_ta_breakouts.py`, `test_ta_structure.py`, `test_ta_levels.py`, `test_ta_alignment.py` (read each for assertion style before planning; not excerpted here). Conventions that are enforced by parity tests and must be copied:
- Each test whose rule it covers begins its docstring with the rule ID: `"""BOS-01 ..."""` (regex `"""RULEID(?!\d)`).
- Synthetic series from `ta_fixtures` builders only; assertions on Decimal-exact values.
- Generated exhaustive tables (alignment: 64 combos) are the model for the geometry decision-table test (sweep a grid of (upper, lower) slope pairs; each maps to exactly one outcome).
- TA-25 matrix test: parametrize 13 families x 7 case classes and assert no missing cell.

---

### `engine/tests/test_ta_engine_ver.py` (modify)

**Analog:** same file. Extend `_ta_payload()` (lines 38-60) so the `"tier1"` entry (already `asdict(compute_ta_evidence(...))`) includes patterns automatically via the new default field, or add an explicit `"tier2"` key. Regenerate both snapshots (`test_ta_payload_snapshot`, `test_ta_engine_ver_snapshot`) with the version bump in one commit, per the file docstring.

## Shared Patterns

### Rule-ID markers and policy parity
**Source:** `engine/ta/breakouts.py` (inline `# BRK-09`, `# BRK-01` comments), `engine/ta/rules.py`, `engine/tests/test_ta_policy_parity.py::missing_markers`
**Apply to:** every new `engine/ta/*` module. Every rule ID must appear as `# ID` in its owning module (`RULE_MODULES`); cite IDs in docstrings.

### Causal as-of discipline (no leakage)
**Source:** `engine/ta/structure.py` lines ~155-160 (`swings[ptr].confirmed_date <= bar.closed_on`), `engine/ta/pivots.py::confirmed_as_of`, `breakouts.py` BRK-01 (only data through t-1)
**Apply to:** `swings.py`, `patterns.py`, all families. Key availability on `confirmed_date` only; confirmation requires a close strictly after the last anchor's `settled_on`; ATR read at the proper earlier bar.

### Params read at call time, no tunables in signatures
**Source:** `breakouts.py` line `rearm = params.REARM_MARGIN_ATR  # BRK-09, read at call time`; `test_public_signatures_have_no_tunables`
**Apply to:** all new modules (the sensitivity grid monkeypatches `pattern_params`).

### Decimal-only, quantized emission
**Source:** `breakouts.py` `_RATIO_Q: Final = Decimal(1).scaleb(-params.RATIO_QUANT_DP)`; `test_no_fractional_literals_outside_params`
**Apply to:** all new modules (floats only at numpy/talib boundary, which already lives in `indicators.py`; Tier 2 needs none).

### Evidence-only output vocabulary
**Source:** `types.py` Phase 21 block comment ("Enum-only labels: no prose fields and no rating vocabulary (T-21-02)"); policy intro sentence asserted by `test_policy_doc_structure_and_evidence_only`
**Apply to:** all Tier 2 types and `policy/ta-patterns.md`. Add a banned-terms test over the output schema (BUY/SELL/HOLD, rating, target, valuation words).

### Deterministic ordering and bounded payload
**Source:** `breakouts.py` `out.sort(key=lambda p: (...))`; `params.MAX_*_REPORTED`; `evidence.py` slicing `[-params.MAX_BREAKOUTS_REPORTED:]`
**Apply to:** `patterns.py` (`MAX_PATTERNS_REPORTED`, family-order then anchors sort).

### Frozen, hashable types
**Source:** `types.py` (`@dataclass(frozen=True)`, tuples not lists)
**Apply to:** all new types, so `assert_events_walk_forward` can compare events with `==`.

### D-03 scan
**Source:** `engine/tests/test_ta_pivots.py` (`\bformation_date\b` allowlist)
**Apply to:** every new file under `engine/`, `mcp_servers/`, `scripts/`, including comments and docstrings. Use `formed_on`.

## No Analog Found

| File / concern | Role | Data Flow | Reason |
|----------------|------|-----------|--------|
| ATR-zigzag significant-swing filter (`swings.py` core algorithm) | utility | transform | No existing significance filter; Tier 1 uses raw confirmed pivots. Use RESEARCH "Significant-swing zigzag" sketch and settle A14 (replay order) with a pinning test in Wave 0. |
| Two-anchor trendline + containment (`trendlines.py` core) | utility | transform | No line construction exists anywhere in `engine/ta/`. Use RESEARCH Pattern 2 and the sketch. |
| Cup dwell-time-near-low proxy (`patterns_cup.py`) | service | transform | No U-vs-V analog; project-specific convention per RESEARCH Pattern 5. |
| Family ceiling in a single composer (`pattern_confidence.compose`) | utility | transform | `_strength` is the closest (points to band) but has no ceiling concept; use RESEARCH composer sketch. |
| Geometry decision-table family classifier | service | transform | Only the test idiom exists (alignment 64-combination table); classifier logic is new. |

## Metadata

**Analog search scope:** `engine/ta/`, `engine/tests/` (ta_*, walk_forward, fixtures builders), `engine/compute/version.py`, `scripts/`, `policy/`
**Files read:** `params.py`, `rules.py`, `breakouts.py`, `types.py` (1-130, 195-258), `pivots.py` (31-101), `structure.py` (120-195), `indicators.py` (20-80), `evidence.py` (40-100), `walk_forward.py` (150-300), `ta_fixtures.py` (150-260), `test_ta_policy_parity.py` (1-260), `test_ta_tier1_report.py`, `test_ta_tier1_walk_forward.py` (1-60), `test_ta_engine_ver.py` (1-60), `scripts/ta_tier1_report.py` (1-90), `policy/ta-structure.md` (1-40), `22-RESEARCH.md`
**Not read in depth (read before planning):** `levels.py` body, `test_ta_breakouts.py`, `test_ta_structure.py`, `test_ta_levels.py`, `test_ta_alignment.py`, `test_ta_types.py`
**Pattern extraction date:** 2026-10-08
