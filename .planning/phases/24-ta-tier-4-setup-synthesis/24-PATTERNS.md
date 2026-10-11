# Phase 24: TA Tier 4 Setup Synthesis - Pattern Map

**Mapped:** 2026-10-11
**Files analyzed:** 22 new/modified
**Analogs found:** 22 / 22 (all Tier 3 / Phase 23 precedent; no external analog needed)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `engine/ta/types.py` (modify: add Tier 4 Literals, `*_NAMES` tuples, frozen dataclasses, `TAEvidence.synthesis`) | model | transform | same file, Tier 3 block (lines 465-698) | exact |
| `engine/ta/setups.py` | service (pure rules) | transform | `engine/ta/failures.py` + `engine/ta/conflicts.py` | role-match |
| `engine/ta/synth_zones.py` | service (pure) | transform | `engine/ta/levels.py` (`build_zones`, `_RATIO_Q`) + `alignment.higher_timeframe_proximity` | role-match |
| `engine/ta/scenarios.py` | service (template table) | transform | `engine/ta/alignment.py` (`alignment_label` ordered first-match enums) | role-match |
| `engine/ta/components.py` | service (pure) | transform | `engine/ta/conflicts.py` (closed vocab, fixed order) | role-match |
| `engine/ta/synth_rules.py` | config (rule registry) | n/a | `engine/ta/confirm_rules.py` | exact |
| `engine/ta/synth_params.py` | config (tunables) | n/a | `engine/ta/confirm_params.py` | exact |
| `engine/ta/evidence.py` (modify: attach `synthesis=`) | assembler | transform | same file `compute_ta_evidence` (lines 49-98) | exact |
| `engine/compute/version.py` (modify: 1.4.2 -> 1.5.0) | config | n/a | history comments at lines 96-104 | exact |
| `policy/ta-setups.md` | policy doc | n/a | `policy/ta-confirmation.md` | exact |
| `engine/tests/test_ta_synth_policy_parity.py` | test | file-I/O | `engine/tests/test_ta_confirmation_policy_parity.py` | exact |
| `engine/tests/test_ta_synth_vocab.py` | test | transform | `engine/tests/test_ta_confirmation_vocab.py` | exact |
| `engine/tests/test_ta_setups.py` | test | transform | `engine/tests/test_ta_confirmation.py` + `test_ta_breakouts.py` | role-match |
| `engine/tests/test_ta_scenarios.py` | test | transform | `engine/tests/test_ta_alignment.py` | role-match |
| `engine/tests/test_ta_synth_zones.py` | test | transform | `engine/tests/test_ta_levels.py` | role-match |
| `engine/tests/test_ta_synth_walk_forward.py` | test | batch | `engine/tests/test_ta_confirmation_walk_forward.py` | exact |
| `engine/tests/ta_fixtures.py` (modify: per-setup synthetic builders) | test util | transform | same file `breakout_series`, `divergence_path`, `staircase_bars` | exact |
| `engine/tests/__snapshots__/test_ta_engine_ver.ambr` (regenerate) | test snapshot | n/a | existing snapshot | exact |
| `engine/tests/test_ta_engine_ver.py` (modify: assert `synthesis` key) | test | snapshot | same file lines 59-77 | exact |
| `engine/tests/test_ta_confirmation_vocab.py` (modify: extend `DIRECTIONAL_RETURN_TOKENS` only) | test | scan | same file lines 79-83 | exact |
| `scripts/ta_tier4_report.py` (optional) | script | batch | `scripts/ta_tier3_report.py` | exact |
| `engine/tests/test_ta_tier4_report.py` (optional) | test | batch | `engine/tests/test_ta_tier3_report.py` | exact |

## Pattern Assignments

### `engine/ta/types.py` (model, transform)

**Analog:** same file, Tier 3 block.

**Literal + explicit `*_NAMES` tuple convention** (lines 489-495, 511):
```python
FailedMove = Literal["failed_breakout", "failed_breakdown"]
FAILED_MOVES: Final[tuple[FailedMove, ...]] = ("failed_breakout", "failed_breakdown")
FailureKind = Literal["within_follow_through", "after_follow_through"]
FAILURE_KINDS: Final[tuple[FailureKind, ...]] = ("within_follow_through", "after_follow_through")
```
Do the same for `SetupType`/`SETUP_TYPES` (precedence order = tuple order), `ScenarioCondition`, `ScenarioImplication`, `ReasonCode`, `ComponentName`, `ComponentState`, `ZoneRole`, `ZoneLabel`. Do not use `typing.get_args` shortcuts.

**Enum-only frozen dataclass with `__post_init__` invariant** (lines 168-188 `Zone`, 679-688 `Conflict`):
```python
@dataclass(frozen=True)
class Conflict:
    name: ConflictName
    timeframe: Timeframe
    evidence_on: tuple[dt.date, ...]

    def __post_init__(self) -> None:
        e = self.evidence_on
        if not e or any(a > b for a, b in zip(e, e[1:], strict=False)):
            raise ValueError("CFL-08: evidence_on must be non-empty and ascending")
```
Prefix error messages with the rule ID (`"ZON-xx: ..."`). `SetupZone.__post_init__` must mirror `Zone`'s `price_low < price_high` guard (ZONE-03) when `status == "available"`.

**Attachment on `TAEvidence`** (lines 255-262): add `synthesis: SynthesisSet | None = None` as the LAST field with a default, same as `TimeframeEvidence.patterns`/`.confirmation` (lines 238-241, "None only for direct constructions in tests"). Existing positional constructions in tests keep working.

**Traceability types:** model `EvidenceRef` after `StructureRef` (types.py ~539, `StructureRef.from_event`): small frozen dataclass of (tier/kind enum, timeframe, date, optional price). Dates are `confirmed_date`/`trigger_date`/`failed_on`/`detected_on`, never `formed_on` (D-21-11).

---

### `engine/ta/setups.py` (service, transform)

**Analog:** `engine/ta/failures.py` (pure detector, rule-ID comments, deterministic sort, param reads at call time) and `engine/ta/conflicts.py` (closed vocab, vocabulary-order output, no import of other tiers' resolution logic).

**Imports / param-access pattern** (failures.py lines 7-21):
```python
from engine.ta import confirm_params as cp
from engine.ta import params
from engine.ta.types import FAILED_MOVES, BreakoutEvent, FailedBreakout, ...
```
Read tunables as `params.X` / `cp.X` / `sp.X` at call time; never `from ... import NAME`. Reuse existing `params.FOLLOW_THROUGH_BARS`, `params.RETEST_WINDOW_BARS`, `params.MTF_NEAR_ATR`, `cp.per_timeframe("FAILED_MOVE_LIVE_BARS", tf)`, `cp.per_timeframe("DIV_CONFIRMED_LIVE_BARS", tf)` before inventing a new one.

**Rule-ID marker pattern** (failures.py): `if e.status == "failed":  # FAIL-01` and `# FAIL-05: deterministic order`. Every rule ID in `SYNTH_RULES` needs a `# SET-01` style marker in the owning module (enforced by `missing_markers`).

**Deterministic ordering** (failures.py lines 71-72):
```python
out.sort(key=lambda f: (f.failed_on, f.trigger.trigger_date, FAILED_MOVES.index(f.move)))
```
Sort setups by `SETUP_TYPES.index(...)`; primary = first active in that fixed precedence tuple (an ordering, not a weight).

**Empty / unavailable branch** (confirmation.py lines 38-46): return a neutral, fully-typed object when `not tf_bars`; never raise. Every rule needs an explicit unavailable branch with a `ReasonCode` (atr14/close/distance_atr can be `None`; `state.status == "no_closed_bars"`).

**Reading Tier 3 conflicts (CFL-01 constraint):** conflicts are read only as `tfe.confirmation.conflicts` (attribute access) and copied verbatim onto setups as `risk_factors`. Do NOT `import engine.ta.conflicts` (see Shared Patterns / CFL-01). Do not use conflicts to demote, rank or select the primary setup.

**Inputs available (all read-only, no recompute):** `TimeframeEvidence.trend`, `.last_break` (`StructureEvent.type/direction`), `.swings` (`LabeledSwing.label` HL/LH/HH/LL), `.zones` (`Zone.type/price_low/price_high/distance_pct/distance_atr`), `.breakouts` (`BreakoutEvent.trigger/status/retest`), `.patterns.events` (`PatternEvent.status/confirmed_side/levels/candidate.height/textbook_bias`), `.confirmation.{momentum,volume,divergences,failures,conflicts}`, `Alignment`.

---

### `engine/ta/synth_zones.py` (service, transform)

**Analog:** `engine/ta/levels.py` for quantisation and zone shape; `engine/ta/alignment.py` lines 46-65 for "nearest zone above/below price" selection.

**Quantisation convention** (levels.py line 43, 232-233):
```python
_RATIO_Q: Final = Decimal(1).scaleb(-params.RATIO_QUANT_DP)
...
distance_pct=(num / close * 100).quantize(_RATIO_Q),  # ZONE-07
distance_atr=(num / atr).quantize(_RATIO_Q) if atr != 0 else None,
```
Reuse for `distance_pct`, `distance_atr` and the descriptive ratio; guard `atr in (None, 0)` -> `None`, and zero invalidation distance -> `None`.

**Nearest zone beyond price** (alignment.py lines 54-65):
```python
above: list[Zone] = [z for z in ev.zones if z.price_low > price]
if above:
    nearest_above = min(above, key=lambda z: z.price_low)
...
below: list[Zone] = [z for z in ev.zones if z.price_high < price]
    nearest_below = max(below, key=lambda z: z.price_high)
```
Copy for the D-04 `next_level` target and for the pullback entry zone. Zones reuse Tier 1 `price_low/price_high` verbatim (D-06, no ATR padding). Traceable ID: derive a `ZoneRef(timeframe, type, price_low, price_high, sources)` from the Tier 1 `Zone`; do NOT add a field to `Zone` (would move the Tier 1 snapshot).

**Measured move** (Open Question 1): `PatternCandidate.height` plus the `PatternLevel(role in {"neckline","breakout"})` price gives a projected price, not a zone. Follow the research default: expose it only if a Tier 1 zone contains the projection, else `status="unavailable", reason="no_zone_at_projection"`. Never emit a bare price (ZONE-03 guard).

---

### `engine/ta/scenarios.py` (service, transform)

**Analog:** `engine/ta/alignment.py` `alignment_label` (lines 68-93): ordered first-match rules returning closed-vocabulary enums, rule-ID comments (`# MTF-02`), no free text.

**Core pattern to copy:** condition and implication are Literal enums; the only text lives in a module constant `SCENARIO_TEMPLATES: Final[dict[tuple[ScenarioCondition, ScenarioImplication], str]]` (D-01). Always return exactly three scenarios (bullish, neutral, bearish) ordered by a `SCENARIO_SIDES` tuple; an unformable one is `status="unavailable"` with a `ReasonCode` (D-03), like `TimeframeState(..., "no_closed_bars", ...)` in alignment.py line 41. Avoid the word "likely" (Tier 3 banned token); use "evidence strengthens/weakens".

---

### `engine/ta/components.py` (service, transform)

**Analog:** `engine/ta/conflicts.py` (closed vocab, fixed order, each item carries the dates/refs of its evidence per CFL-08).

Emit the 8 component names as a `COMPONENT_NAMES` tuple in the brief's order, each with enum state (`supportive|neutral|contradicting|unavailable`) plus `EvidenceRef`s. No total/composite/weight/rank/score field (TA-22 deliberate non-ship; recorded in policy `## Decisions`). The `conflicts` component derives from list length only and never feeds setup selection.

---

### `engine/ta/synth_rules.py` (config)

**Analog:** `engine/ta/confirm_rules.py` (lines 1-47). Copy verbatim:
```python
# ruff: noqa: E501
from __future__ import annotations
from typing import Final

# Statements are byte-identical to policy/ta-confirmation.md and are not wrapped.
CONFIRM_RULES: Final[dict[str, str]] = {
    "MOM-01": "...",
}
CONFIRM_RULE_MODULES: Final[dict[str, str]] = {
    "MOM": "engine/ta/momentum.py",
    ...
}
```
New names `SYNTH_RULES` / `SYNTH_RULE_MODULES`. Prefixes must be disjoint from Tier 1-3 (`STRUCT BOS CHOCH ZONE BRK MTF`, pattern prefixes, `MOM VOL DIV FAIL CFL`); suggested `SET`, `ZON`, `SCN`, `CMP`. Note `ZONE-` already exists in Tier 1, so use `ZON-`/`SZN-` to stay disjoint (verified by `test_tier_registries_disjoint`).

### `engine/ta/synth_params.py` (config)

**Analog:** `engine/ta/confirm_params.py` (lines 1-70): module docstring stating "the ONLY file holding Tier 4 tunables", `Final` constants with `# RULE-ID` comments, `per_timeframe(name, tf)` reading `globals()` at call time. Constants are `Decimal` or `int` only (no float). Names must not collide with `params`, `pattern_params`, `confirm_params` (`test_no_tier1_or_tier2_names_leak...`). Prefer zero new params (D-06); any new one gets status UNSIGNED in the policy table. Int-ness is decided by name regex (`_BARS`, `_PERIOD`, `MAX_`), so name accordingly.

---

### `engine/ta/evidence.py` (assembler, modify)

**Analog:** same file lines 90-98:
```python
daily_close = per_tf[0].close
return TAEvidence(
    ticker, as_of, TA_ENGINE_VER, tuple(per_tf), align(per_tf, price=daily_close)
)
```
Change to add `synthesis=synthesize(per_tf, alignment)` after computing `alignment = align(...)`. `synthesize` is pure and takes only `per_tf` + `alignment` (no bars, no I/O). `evidence_to_jsonable` (lines 101-108) already walks nested frozen dataclasses via `asdict`; tuples, Decimal and dates are handled, so no serializer change. `compute_ta_evidence_for` is untouched (shell stays I/O only).

### `engine/compute/version.py` (modify)

**Analog:** lines 96-104. Add a history comment line and bump:
```python
# 1.3.0 (Phase 23 / TA-15..TA-18): Tier 3 confirmation evidence added ... (minor: outputs added; pivots, Tier 1 and Tier 2 outputs unchanged).
TA_ENGINE_VER = "1.4.2"
```
New entry: `# 1.5.0 (Phase 24 / TA-19..TA-22): Tier 4 setup synthesis added (minor: outputs added; Tier 1-3 outputs unchanged).` then `TA_ENGINE_VER = "1.5.0"`.

---

### `policy/ta-setups.md` (policy doc)

**Analog:** `policy/ta-confirmation.md`. Required structure (asserted by the parity test): preamble containing the phrase `never carries BUY, SELL or HOLD, a rating` (preamble line 3; adjust the word "target" since a target zone now exists, e.g. "a rating or a prediction"); a "Rule IDs are stable ..." paragraph; headings `## Rules`, `## Parameters`, `## Decisions`, `## Instrumentation`, `## Known limitations`, `## Out of scope`.

**Rule line format** (parsed by `RULE_RE = ^- \*\*([A-Z]+-\d{2})\*\*: (.+)$`):
```
- **MOM-01**: Tier 3 computes RSI14, ... never computed over a shortened window.
```
**Parameter table format** (parsed by `PARAM_RE = ^\| `([A-Z][A-Z0-9_]*)` \| ([0-9]+(?:\.[0-9]+)?) \|`):
```
| Name | Value | Rules | Status |
| `RSI_PERIOD` | 14 | MOM-01 | FIXED |
```
Decisions use `**D-24-NN**` IDs (precedent `**D-23-01**`..`D-23-21`). Must contain a Decision stating the composite is deliberately not shipped (TA-22), the daily-anchored scope, the primary-precedence order, and the reward/risk descriptive-only wording (D-07).

---

### `engine/tests/test_ta_synth_policy_parity.py` (test, file-I/O)

**Analog:** `engine/tests/test_ta_confirmation_policy_parity.py`. Copy structure and reuse helpers by import (do not redefine):
```python
from engine.tests.test_ta_policy_parity import (
    NAME_RE, missing_markers, param_mismatches, parse_params, parse_rules,
)
```
Tests to mirror: `test_rule_counts_by_prefix` (lines 38-45), `test_policy_rules_equal_registry`, `test_policy_params_equal_code` (47-52), `test_params_are_decimal_or_int_by_name` (55-62), `test_param_edit_is_detected` / `test_rule_text_edit_is_detected` (monkeypatch bite tests), `test_tier_registries_disjoint` (extend the `regs` tuple to four registries), `test_no_tier1_or_tier2_names_leak_...` (extend to Tier 3 params), `test_policy_structure` (headings + phrase + `D-24-NN` loop), `test_every_synth_rule_marked_in_its_module` (via `SYNTH_RULE_MODULES` + `missing_markers`), `test_every_synth_rule_has_a_test` (regex `"""RULE-ID(?!\d)` in docstrings of `test_ta_*.py`; add the new parity file to the `skip` set), `test_no_fractional_literals_in_synth_modules` (AST scan for `Decimal("x.y")` in new modules), and `test_synth_public_signatures_have_no_tunables` (`inspect.signature` list per public function). Also add a test that `SCENARIO_TEMPLATES` equals the template table in the policy doc.

### `engine/tests/test_ta_synth_vocab.py` (test, scan)

**Analog:** `engine/tests/test_ta_confirmation_vocab.py`. Reuse `tokens()` and `vocab_offenders()` (import them) but define a NEW Tier 4 banned list; do NOT edit Tier 3 `BANNED_TOKENS` (Pitfall 1):
```python
def tokens(name: str) -> set[str]:
    return {t for t in re.split(r"[_\W]+", name.lower()) if t}
def vocab_offenders(values, banned):
    return [v for v in values if v not in INDICATOR_NAMES and tokens(v) & banned]
```
Tier 4 list: hard-ban buy/sell/hold/accumulate/overweight/underweight/recommend*/undervalued/overvalued/fair/outperform/underperform/likely/verdict/rating, plus sizing/order tokens (size, qty, quantity, lots, shares, stop, limit, order, allocation, weight, stake, leverage) and TA-22 tokens (composite, total, overall, aggregate, rank, score). Allow `entry`/`target` only as a token adjacent to `zone` (`entry_zone`, `target_zone`) via a narrow whitelist of exact identifiers.

Scans to implement (D-02, TA-21, TA-22): Literal values, dataclass field names (`dataclasses.fields` over a `TIER4_TYPES` tuple, with an assertion on the tuple length as in `assert len(TIER3_TYPES) == 13`), `BANNED` regex from `test_ta_evidence.py` over all emitted JSON strings, and a recursive walk of `evidence_to_jsonable` output on synthetic and every `deep_fixture_paths()` fixture (pattern from `test_conflicts_listed_in_vocabulary_order_on_real_fixtures`, lines ~206-217). Include a scanner-bites test like `test_vocab_scanner_bites` (line 82).

**CFL-01 scanners to extend, not weaken** (same file lines 79-83): add Tier 4 enum type names (`SetupType`, `ScenarioCondition`, `ScenarioImplication`) to `DIRECTIONAL_RETURN_TOKENS`, so no function that reads `conflicts` may return them. `test_only_confirmation_consumes_conflicts` must keep returning `["engine/ta/confirmation.py"]`.

### `engine/tests/test_ta_setups.py` / `test_ta_scenarios.py` / `test_ta_synth_zones.py` (tests, transform)

**Analogs:** `test_ta_confirmation.py` (lines 34-45 `_confirm` helper building each tier from synthetic bars via the same idiom as `compute_ta_evidence`; `test_assembler_on_deep_fixtures`), `test_ta_alignment.py` (enum-label known-answer tests), `test_ta_levels.py` (zone bound/distance assertions). Every rule gets a test whose docstring starts with the rule ID (`"""SET-01: ...`), required by `test_every_*_rule_has_a_test`. Per setup: one positive synthetic fixture, one negative. Include: always three scenarios; unavailable carries a reason; every `EvidenceRef` resolves to an object actually present on the input; entry zone only for pullback/retest setups; no zone for breakouts; missing invalidation -> entry/target unavailable; ratio is `Decimal | None`.

### `engine/tests/ta_fixtures.py` (test util, modify)

**Analog:** `breakout_series(tail, vols, *, lows, mirror)` (line 359), `divergence_path`, `staircase_bars`, `zigzag_bars`, `flat_bars`, `path_bars`. Add per-setup builders (e.g. `pullback_series`, `range_series`, `failed_breakout_series`) in the same signature style returning `(list[AdjustedBar], list[dt.date])`, with `mirror=` for the bearish twin. Check Open Question 4: confirm which of the 10 setups fire on real `*_5y.json` fixtures; hand-build the rest.

### `engine/tests/test_ta_synth_walk_forward.py` (test, batch)

**Analog:** `engine/tests/test_ta_confirmation_walk_forward.py` (lines 1-120). Copy imports from `engine.tests.walk_forward` (`assert_future_invariant`, `spike_future`, `crash_future`, `decimate`, `walk_forward_dates`, `WalkForwardViolation`), constants (`TICKERS`, `PERTURBS`, `REPLAY_STEP=5`, `DEEP_STEP=25`), `_replay`/`_deep`/`_load`/`_cases`, and:
```python
def _confirmations(b, d, td) -> object:
    return tuple(t.confirmation for t in compute_ta_evidence("BBCA", b, td, d).timeframes)

@pytest.mark.parametrize("perturb", PERTURBS)
@pytest.mark.parametrize(("name", "step"), _cases())
def test_confirmation_is_future_invariant(name, step, perturb) -> None:
    ...
    report = assert_future_invariant(_confirmations, bars, days, dates, perturb=perturb)
    assert report.dates_with_future == report.dates_checked - 1
```
Swap the extractor to `compute_ta_evidence(...).synthesis`. Also copy `test_assembler_leak_mutant_is_rejected` (leak mutant must raise `WalkForwardViolation`, with a positive control) and `test_confirmation_is_not_vacuous` (assert at least one setup of several types fires across fixtures).

### `engine/tests/test_ta_engine_ver.py` and snapshots (modify)

**Analog:** same file lines 59-77. `_ta_payload()` already includes `asdict(compute_ta_evidence("BBCA", ...))`, so `synthesis` appears automatically. Add a presence assertion next to the `confirmation` one:
```python
synthesis = payload["tier1"]["synthesis"]
assert isinstance(synthesis, dict)
```
Regenerate in ONE commit with the version bump: `uv run pytest engine/tests/test_ta_engine_ver.py --snapshot-update`; delete the stale `test_ta_change_without_version_bump_is_caught.1` entry if present (research Pitfall 3).

### `scripts/ta_tier4_report.py` (optional, batch)

**Analog:** `scripts/ta_tier3_report.py` (docstring "firing-rate instrumentation ... committed fixtures only", `compute_ta_evidence` at sampled as-of dates over `deep_fixture_paths`, `mock.patch` sensitivity grid reading params at call time, `TA_ENGINE_VER` stamp). Reads `evidence.synthesis`. Report firing share per setup type and `*_SHARE_MAX` guard constants mirrored in policy `## Instrumentation` (see `DIVERGENCE_ACTIVE_SHARE_MAX = 0.40` lines asserted in `test_policy_structure`).

---

## Shared Patterns

### Evidence-only language
**Source:** `policy/ta-confirmation.md` line 3; `engine/tests/test_ta_evidence.py` lines 42-46 (`BANNED` regex); `test_ta_confirmation_vocab.py` lines 18-29.
**Apply to:** every Tier 4 type, enum value, field name, template string, policy preamble.
Output never carries BUY/SELL/HOLD, a rating or prediction. The Tier 3 `BANNED_TOKENS` bans `entry`/`target`/`score`/`bias`/`likely`, which collide with TA-21/22 wording, so Tier 4 uses its own list and leaves Tier 3's untouched.

### CFL-01: conflicts listed, never resolved
**Source:** `engine/tests/test_ta_confirmation_vocab.py` lines 85-185; `engine/ta/conflicts.py` docstring.
**Apply to:** `setups.py`, `scenarios.py`, `components.py`.
Only `engine/ta/confirmation.py` may import `engine.ta.conflicts` (AST test). Tier 4 reads `tfe.confirmation.conflicts` by attribute only, copies it onto setups as risk factors, and never uses it to pick a primary or to return a directional type.

### Rule registry + policy parity + code markers
**Source:** `engine/ta/confirm_rules.py`, `engine/ta/confirm_params.py`, `policy/ta-confirmation.md`, `engine/tests/test_ta_confirmation_policy_parity.py`.
**Apply to:** `synth_rules.py`, `synth_params.py`, `policy/ta-setups.md`, all new modules.
Byte-identical rule text in registry and policy; params read at call time (`sp.NAME`); `# RULE-ID` marker in the owning module; docstring-led test per rule.

### Closed-vocabulary enums with explicit tuples
**Source:** `engine/ta/types.py` lines 489-526.
**Apply to:** all new Literals. `Literal[...]` plus a `Final[tuple[...]]` `*_NAMES` constant defining canonical order.

### Decimal quantisation and unavailable handling
**Source:** `engine/ta/levels.py` lines 43, 143-144, 232-233; `engine/ta/params.py` `RATIO_QUANT_DP`, `PRICE_QUANT_DP`.
**Apply to:** `synth_zones.py`. Decimal only (no float; AST test), `None` for unavailable ATR/close, never divide by zero.

### Closed-bar / as-of safety
**Source:** `engine/ta/alignment.py` `timeframe_state` (MTF-01), `TimeframeState.provisional`; Phase 20 D-21-11.
**Apply to:** `setups.py` and all refs. Key off `confirmed_date`/`trigger_date`/`failed_on`/`detected_on`; disclose `provisional` on weekly/monthly refs; use higher timeframes only through `Alignment`.

### Version gate
**Source:** `engine/compute/version.py` lines 71-104; `engine/tests/test_ta_engine_ver.py`.
**Apply to:** the single commit that touches `engine/ta/`: bump to 1.5.0, history comment, regenerate both snapshots.

## No Analog Found

None at file level. Two behaviours have no precedent in the codebase and need RESEARCH.md guidance plus an operator-visible decision in the policy `## Decisions`:

| Concern | Reason |
|---|---|
| Measured-move target expressed as a zone | No existing code projects a pattern height into a price band; ZONE-03 forbids single prices (Open Question 1) |
| Descriptive distance ratio (`zone_distance_ratio`) and sizing/order field scan | New in D-07; closest idiom is `levels.py` quantised ratios plus the Tier 3 vocab scanners |

## Metadata

**Analog search scope:** `engine/ta/`, `engine/tests/`, `engine/compute/version.py`, `policy/`, `scripts/`
**Files scanned/read:** engine/ta/{evidence,confirmation,confirm_rules,confirm_params,alignment,failures,conflicts,params,rules,types,levels}.py, policy/ta-confirmation.md, tests {confirmation policy parity, confirmation vocab, engine_ver, walk_forward, ta_fixtures, policy_parity}, scripts/ta_tier3_report.py
**Pattern extraction date:** 2026-10-11
