# Phase 24: TA Tier 4 — Setup Synthesis - Research

**Researched:** 2026-10-11
**Domain:** Deterministic synthesis layer over existing Tier 1-3 TA evidence (pure Python, frozen dataclasses, policy-parity tests). No new library, no external service.
**Confidence:** HIGH (all findings come from reading this repo's code, tests and policy docs; nothing depends on external docs)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01 (text production):** Scenarios are enum-coded. The engine emits condition and implication enums plus numeric parameters (zone bounds etc.); wording comes from a fixed template table. No ad hoc sentence building.
- **D-02 (language ban):** A CI banned-vocabulary test walks every emitted string and enum across synthetic and real fixtures and fails on BUY/SELL/HOLD, valuation language and similar terms.
- **D-03 (shape):** Bullish, neutral and bearish scenarios are always all emitted. A scenario whose condition cannot be formed (e.g. no support zone) is marked unavailable with a reason code, never silently dropped.
- **D-04 (targets):** Default target zone is the next Tier 1 level zone. When a confirmed pattern defines a mathematical measured move, expose it as a second, labelled target zone.
- **D-05 (invalidation required):** Every setup type has a defined invalidation source (broken level, pattern boundary, last confirmed pivot). If none can be derived, the setup still ships but its entry/target zones are marked unavailable.
- **D-06 (zone shape):** Zones reuse Tier 1 zone bounds with traceable IDs; no ATR padding or new tunable. An entry zone exists only where a retest/pullback setup defines one; breakouts get none.
- **D-07 (distances / ratio):** Zone distance from last close is exposed as percent and ATR multiples. The operator chose to also expose a reward/risk ratio. It is a descriptive ratio of zone distances only, never an input to sizing, orders or ratings; a test must show no output field carries sizing or order semantics.
- Carried forward: on-demand compute, nothing persisted (D-21-01); outputs are evidence, never ratings; `TA_ENGINE_VER` bump enforced by test; every setup traceable to the specific Tier 1-3 evidence that composed it (Success Criterion 1).

### Claude's Discretion
- **Setup taxonomy & precedence:** not discussed. Default: all 10 setups from the operator brief (bullish/bearish breakout, bullish/bearish reversal, trend continuation, range-bound, pullback in bullish/bearish trend, failed breakout, failed breakdown) as rule-based synthesis; multiple may be active with a primary flag; tie/conflict resolution via existing `conflicts.py` evidence.
- **Composite score (TA-22):** not discussed. Default: ship decomposed sub-scores only (trend_structure, pattern, volume_confirmation, momentum, support_resistance, divergence, multi_timeframe_alignment, conflicts) and record that as a deliberate decision, not an omission, unless a fully documented policy weighting is produced.
- Module layout under `engine/ta/`, rule/parameter file structure (following `rules.py`/`params.py` precedent), task and wave breakdown.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TA-19 | Setups synthesised from lower-tier evidence using a documented taxonomy | Taxonomy table + rule IDs (SET-xx) in `policy/ta-setups.md`; each setup carries an `EvidenceRef` tuple pointing at Tier 1-3 facts (see Architecture) |
| TA-20 | Bullish/neutral/bearish scenarios as condition -> implication | Enum-coded `Scenario` with fixed template table; banned-vocab test over every emitted string |
| TA-21 | Entry/target/invalidation as zones, never orders | `SetupZone` reusing Tier 1 `Zone` bounds + `ZoneRef` identity; pattern measured move from `PatternCandidate.height` + `PatternLevel`; no-sizing/no-order field test |
| TA-22 | Composite only if documented | Recommendation: do NOT ship composite; ship 8 enum-state components; record as deliberate decision in policy `## Decisions` and enforce with a test |
</phase_requirements>

## Summary

Phase 24 is a pure-function layer that consumes the already-computed `TimeframeEvidence` / `Alignment` objects. Everything it needs exists: `TimeframeEvidence.trend`, `last_break` (BOS/CHoCH), `zones` (support/resistance/contested with bounds, strength, `distance_pct`, `distance_atr`), `breakouts` (with `retest`), `patterns.events` (with `status`, `levels` of role neckline/breakout/invalidation, `candidate.height`, `textbook_bias`), `confirmation.{momentum, volume, divergences, failures, conflicts}` and `Alignment`. [VERIFIED: engine/ta/types.py, engine/ta/evidence.py] The new code must NOT recompute any indicator or pattern (CONTEXT domain boundary).

The main planning risks are not algorithmic but conventions: (1) the repository's existing banned-token vocabulary (`entry`, `target`, `score`, `bias`, `likely`, `signal`, `action`) collides with words TA-20..22 mandate (entry/target zones, sub-scores, "more likely" scenario wording), so Tier 4 needs its own vocabulary test with an explicit, narrow allowance; (2) the CFL-01 invariants (conflicts listed, never resolved; only `confirmation.py` imports `engine.ta.conflicts`) constrain how "tie/conflict resolution via conflicts.py" can be realised; (3) the `TAEvidence` snapshot and `TA_ENGINE_VER` gate force a minor bump (1.4.2 -> 1.5.0) with snapshot regeneration in one commit.

**Primary recommendation:** Add `engine/ta/setups.py` (+ `synth_rules.py`, `synth_params.py`, `policy/ta-setups.md`, policy-parity test, vocab test), a pure `synthesize(tf_evidence, alignment) -> SynthesisSet`, attached as `TAEvidence.synthesis: SynthesisSet | None = None` (daily-anchored, using weekly/monthly only through `Alignment` and zone proximity); bump `TA_ENGINE_VER` to 1.5.0; ship 8 enum-state evidence components and no composite.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Setup synthesis rules | Compute plane (`engine/ta/`) | — | Deterministic, no LLM (CLAUDE.md: LLMs never compute what code can) |
| Scenario wording | Compute plane (template table) | Judgment plane (A2 reads in Phase 25) | D-01: fixed templates; A2 only explains |
| Zones / distances / reward-risk ratio | Compute plane | — | Reuse Tier 1 bounds; descriptive numbers only |
| Composite decision | Policy (git `policy/ta-setups.md`) | Compute plane test | TA-22 gate is documentation-conditioned |
| Exposure to A2 | Phase 25 (`get_technical_setup`) | — | Out of scope here; only attach to `TAEvidence` |
| Persistence | None | — | D-21-01: on-demand, nothing stored |

## Standard Stack

No new dependencies. Use what Tier 1-3 already use. [VERIFIED: engine/ta/*.py]

| Library | Version | Purpose |
|---------|---------|---------|
| Python stdlib `dataclasses`, `decimal.Decimal`, `typing.Literal/Final` | 3.13 | Frozen enum-only types, Decimal prices (same adjusted basis as Tier 1) |
| pytest + syrupy (`snapshot`) | repo-pinned | Snapshot + parity + vocab tests (existing `test_ta_engine_ver.py` uses `snapshot`) |
| ruff, mypy strict on `engine/` | repo-pinned | Existing gates |

**Installation:** none. Do not add pandas/TA-Lib usage in the new modules (no new calculations).

## Architecture Patterns

### Data flow
```
compute_ta_evidence(): per timeframe -> TimeframeEvidence (Tier1 + patterns + confirmation)
                         \                                  |
                          +--> align() -> Alignment         |
                                   |                        |
                                   v                        v
              synthesize(per_tf, alignment)  [pure; reads attributes only]
                 1. setup rules (ordered, first-match per type, each cites EvidenceRef[])
                 2. invalidation source per setup (D-05)  --none--> zones unavailable(reason)
                 3. zones: entry (pullback/retest only), target (next Tier1 zone; measured move 2nd), invalidation
                 4. distances (pct, ATR) + descriptive reward/risk ratio
                 5. scenarios bullish/neutral/bearish (condition enum -> implication enum, always 3)
                 6. evidence components (8, enum states) ; composite NOT emitted
                 7. primary flag by fixed documented precedence (not weights)
                                   |
                                   v
        TAEvidence.synthesis: SynthesisSet | None = None  (stamped by TA_ENGINE_VER)
```

### Recommended structure
```
engine/ta/setups.py          # setup rules + primary selection  (markers  # SET-01 ...)
engine/ta/synth_zones.py     # zone refs, targets, measured move, distances, ratio (# ZON-xx)
engine/ta/scenarios.py       # scenario enums + TEMPLATES table (# SCN-xx)
engine/ta/components.py      # 8 evidence components, TA-22 decision (# CMP-xx)
engine/ta/synth_rules.py     # SYNTH_RULES dict + SYNTH_RULE_MODULES (mirrors policy byte-identical)
engine/ta/synth_params.py    # only NEW tunables (prefer reuse of params/confirm_params)
policy/ta-setups.md          # Rules / Parameters / Decisions / Known limitations
engine/tests/test_ta_synth_policy_parity.py, test_ta_setups.py, test_ta_scenarios.py,
  test_ta_synth_zones.py, test_ta_synth_vocab.py, test_ta_synth_walk_forward.py
scripts/ta_tier4_report.py   # optional: firing-rate report like ta_tier3_report.py
```
Mirror the Phase 23 precedent exactly: rules registry + params module read at call time (`sp.NAME`), policy doc parity test, rule-marker test (`# RULE-ID` comment in module), no hidden tunables test. [VERIFIED: engine/tests/test_ta_confirmation_policy_parity.py, test_ta_policy_parity.py]

### Setup taxonomy (proposed rules; operator sign-off lives in policy Status column)

All evaluated on daily `TimeframeEvidence`; each rule cites exact refs. Reuse existing parameters (`FOLLOW_THROUGH_BARS`, `RETEST_WINDOW_BARS`, `MTF_NEAR_ATR`, `FAILED_MOVE_LIVE_BARS_*`, `DIV_CONFIRMED_LIVE_BARS_*`) before inventing any new one. [ASSUMED: the exact activation windows below; operator should confirm]

| Setup | Activation evidence | Invalidation source (D-05) | Entry zone (D-06) |
|-------|--------------------|----------------------------|-------------------|
| bullish_breakout | Tier 1 `BreakoutEvent` direction=breakout, status in developing/confirmed/weak, trigger within live window; cites Tier 3 `BreakoutVolume` for same trigger, trend, momentum, any confirmed up-side pattern | broken zone `zone_low` (BreakoutTrigger) | none |
| bearish_breakdown | mirror with breakdown | trigger `zone_high` | none |
| bullish_reversal | prior trend not bullish AND (last_break is bullish CHoCH OR confirmed bullish-family pattern with `confirmed_side=="up"`) | pattern `invalidation` PatternLevel, else last confirmed swing low | none |
| bearish_reversal | mirror | pattern invalidation, else last confirmed swing high | none |
| trend_continuation | trend bullish/bearish AND last_break is BOS in trend direction (or aligned label), no live opposing breakout | last confirmed higher-low / lower-high swing (`LabeledSwing` HL/LH) | none |
| range_bound | trend sideways AND support and resistance zones both exist | opposite-edge zone beyond range (support zone low / resistance zone high) | none |
| pullback_bullish_trend | trend bullish AND (price within/near nearest support zone OR breakout retest pending/tested_held) | support zone low | support zone (Tier 1 bounds) |
| pullback_bearish_trend | mirror | resistance zone high | resistance zone |
| failed_breakout | live `FailedBreakout` move=failed_breakout (reuse CFL-05 live window) | failed trigger edge | none |
| failed_breakdown | mirror | failed trigger edge | none |

Multiple setups may be active. Primary flag = first active setup in a **fixed documented precedence list** (e.g. failed moves > reversal > breakout/breakdown > pullback > continuation > range). This is an ordering, not a weight or score. Conflicts (`ConfirmationSet.conflicts`) are copied onto each setup as `risk_factors` (names + evidence dates) and are NOT used to demote, rank or net setups. This honours CFL-01 ("never ranked, weighted, netted or resolved"). [VERIFIED: policy/ta-confirmation.md CFL-01; engine/tests/test_ta_confirmation_vocab.py]

### Zones
- `ZoneRef(timeframe, type, price_low, price_high, sources)` is the traceable identity (Tier 1 `Zone` has no id field today). Derive deterministically; do not add fields to `Zone` (would move the Tier 1 snapshot). [VERIFIED: types.py Zone]
- Target (D-04): nearest Tier 1 zone beyond price in setup direction (resistance above for bullish; support below for bearish); label `next_level`. Measured move (second, labelled `measured_move`): only for a confirmed pattern; projected = pattern `breakout`/`neckline` PatternLevel price +/- `candidate.height` (PatternCandidate.height exists for every family; pole height for flags). Expressed as a zone: Tier 1 zones need `price_low < price_high` (ZONE-03) -- a single projected price is not a zone. Resolve by reusing the Tier 1 zone that contains/ is nearest the projection if one exists, else the projection is exposed as a one-sided bound with explicit `bound_kind` enum. **Open question 1.**
- No ATR padding, no new tunable (D-06).
- Distances: percent and ATR multiples from last close, quantised with `params.RATIO_QUANT_DP` (existing Tier 1 convention; `Zone.distance_pct/distance_atr` already do this). Reward/risk ratio = distance(nearest target edge) / distance(invalidation edge) as Decimal, `None` when either unavailable or invalidation distance is zero. Field name must avoid sizing/order semantics (do not name it anything with size/qty/lots/stop/limit/order; call it `zone_distance_ratio`, labelled descriptive in policy) -- the operator called it reward/risk; keep that term only in policy prose if the vocabulary test forbids it. [ASSUMED: naming]

### Scenarios
Fixed set of three always emitted (bullish, neutral, bearish). Each has `condition: ScenarioCondition` enum, `implication: ScenarioImplication` enum, numeric params (reference zone bounds), `status: available|unavailable` + `reason: ReasonCode|None`. Text comes only from `SCENARIO_TEMPLATES: dict[(condition, implication), str]`, a module constant parity-tested against the policy doc. Example enums: conditions `close_above_resistance_with_volume`, `price_stays_in_range`, `support_breaks`; implications `continuation_evidence_strengthens`, `consolidation_continues`, `bullish_structure_weakens`. Avoid the word "likely" (existing banned list) -- use "evidence strengthens/weakens". [VERIFIED: BANNED_TOKENS in test_ta_confirmation_vocab.py includes "likely"]

### TA-22 components
Ship 8 components named exactly as the brief (`trend_structure, pattern, volume_confirmation, momentum, support_resistance, divergence, multi_timeframe_alignment, conflicts`), each an enum state (`supportive | neutral | contradicting | unavailable`) plus its evidence refs. No summed total, no weights, no composite field. Record in `policy/ta-setups.md ## Decisions`: "A composite technical evidence score is deliberately not shipped: no weighting is documented; revisit only when a documented weighting exists." Enforce with a test: no dataclass field/literal token in {composite, total, overall, aggregate, weight, rank, rating} and the policy text contains the decision. Avoid the field name `score` (already a RESOLUTION_TOKEN in Tier 3); use `components`. `conflicts` component state must be derived from list length only (e.g. none -> neutral... define in policy) and never feed setup selection. [ASSUMED: enum state values; Tier 2 uses integer `confidence_points`, an acceptable alternative]

## Don't Hand-Roll

| Problem | Don't Build | Use Instead |
|---------|-------------|-------------|
| Zone bounds, distances | new S/R logic or ATR padding | `levels.build_zones` output already on `TimeframeEvidence.zones` (D-06) |
| Volume/divergence/failure qualification | recompute | `ConfirmationSet` fields |
| Pattern measured move height | recompute heights | `PatternCandidate.height`, `PatternLevel` |
| Timeframe agreement | new MTF logic | `Alignment` label, `near_higher_timeframe_*` |
| JSON output | new serializer | `evidence_to_jsonable` (`dataclasses.asdict` walks nested frozen dataclasses; tuples ok, Decimal -> str) |
| Policy/code drift | manual checks | `parse_rules`/`parse_params` helpers from `engine/tests/test_ta_policy_parity.py` |
| Banned-term scan | ad hoc grep | extend `vocab_offenders` / `tokens` pattern + the regex `BANNED` from `test_ta_evidence.py` |

## Common Pitfalls

### Pitfall 1: Mandated words collide with the repo banned vocabulary
**What goes wrong:** `entry`, `target`, `score`, `bias`, `signal`, `likely`, `action`, `exit` are in Tier 3's `BANNED_TOKENS`; TA-21 requires entry/target zones. A naive reuse of the Tier 3 test fails on correct code, or someone relaxes the test globally.
**How to avoid:** Tier 4 gets its own list: hard-ban advice/valuation terms (buy, sell, hold, accumulate, overweight, underweight, recommend*, undervalued, overvalued, fair value, outperform, underperform, price target/target price, stop loss, take profit, position size, order, lots, qty, limit order); allow `entry_zone`/`target_zone`/`invalidation_zone` only as whole exact identifiers or tokens adjacent to `zone`. Keep the existing Tier 3 test untouched. Scan both enum values and every emitted string in the JSON (D-02), on synthetic and real deep fixtures (`deep_fixture_paths`).
**Warning signs:** a PR that edits `BANNED_TOKENS` in the Tier 3 test.

### Pitfall 2: Violating CFL-01 invariants
`test_only_confirmation_consumes_conflicts` asserts `engine/ta/conflicts` is imported only by `confirmation.py`; `test_no_function_resolves_conflicts_to_a_direction` flags functions reading `conflicts` and returning Direction/Trend/etc. Read `cs.conflicts` as an attribute (no module import). Add the new setup/scenario enum names to `DIRECTIONAL_RETURN_TOKENS` in that scanner so no Tier 4 function that reads conflicts may return a directional type; keep primary selection independent of conflicts. Do not interpret "tie/conflict resolution via conflicts.py" as using conflicts to pick a winner.

### Pitfall 3: Snapshot/version gate
Attaching `synthesis` to `TAEvidence` changes `asdict(compute_ta_evidence(...))` in `test_ta_payload_snapshot`. Required in ONE commit: edit under `engine/ta/`, bump `TA_ENGINE_VER` 1.4.2 -> 1.5.0 (minor: outputs added) with a history comment in `engine/compute/version.py`, regenerate both snapshots (`uv run pytest engine/tests/test_ta_engine_ver.py --snapshot-update`, then delete any stale `test_ta_change_without_version_bump_is_caught.1` entry). Existing `test_ta_evidence.py` tests that build `TAEvidence(...)` positionally keep working if the new field has a default (`= None`, last position).

### Pitfall 4: Zone single-value trap
Measured move is a price; zones must have `price_low < price_high` (ZONE-03). Never emit a bare price as a target. Also `Zone.__post_init__` raises on equal bounds.

### Pitfall 5: Repainting / as-of leakage
Walk-forward tests (TA-24) must cover Tier 4: synthesise at each historical as-of using truncated data and assert earlier setups are unchanged except through legitimately later-confirmed evidence. Setup activation must key off confirmed dates already present in Tier 1-3 (they already are); do not use `formed_on` for as-of logic (D-21-11). Follow `test_ta_confirmation_walk_forward.py`.

### Pitfall 6: Provisional weekly/monthly
Higher-timeframe evidence is provisional between period closes (`TimeframeState.provisional`). Use it only via `Alignment`, and disclose provisional status when citing weekly/monthly refs.

### Pitfall 7: Unavailable handling
`atr14`, `close`, `distance_atr`, `vol_ratio` can be `None`; `no_closed_bars` timeframes exist. Every rule needs an explicit unavailable branch with a reason-code enum (D-03/D-05) rather than raising or silently dropping.

### Pitfall 8: Sizing/order semantics
D-07 requires a test that no output field implies sizing/orders. Implement as dataclass-field and JSON-key token scan (size, qty, quantity, lots, shares, stop, limit, order, allocation, weight, stake, leverage) plus "ratio fields are Decimal-or-None and never referenced by any function returning a rating-like type". Name the invalidation concept `invalidation_zone`, never `stop`.

## Code Examples

Pattern (repo precedent, abridged) for enum-only frozen types with validation in `__post_init__`:
```python
# Source: engine/ta/types.py (Phase 21-23 conventions)
SetupType = Literal["bullish_breakout", "bearish_breakdown", "bullish_reversal", "bearish_reversal",
                    "trend_continuation", "range_bound", "pullback_bullish_trend",
                    "pullback_bearish_trend", "failed_breakout", "failed_breakdown"]
SETUP_TYPES: Final[tuple[SetupType, ...]] = typing.get_args(SetupType)  # or explicit tuple like repo

@dataclass(frozen=True)
class SetupZone:
    role: Literal["entry_zone", "target_zone", "invalidation_zone"]
    label: Literal["next_level", "measured_move", "level", "pattern_boundary", "last_pivot"]
    ref: ZoneRef | None
    price_low: Decimal | None
    price_high: Decimal | None
    distance_pct: Decimal | None
    distance_atr: Decimal | None
    status: Literal["available", "unavailable"]
    reason: ReasonCode | None
    def __post_init__(self) -> None:
        if self.status == "available" and not (self.price_low is not None and self.price_high is not None and self.price_low < self.price_high):
            raise ValueError("TA-21: an available zone needs price_low < price_high")
```
(Repo's types.py spells out `*_NAMES` tuples explicitly next to each Literal; follow that.)

Attachment point:
```python
# engine/ta/evidence.py end of compute_ta_evidence
return TAEvidence(ticker, as_of, TA_ENGINE_VER, tuple(per_tf), alignment, synthesis=synthesize(per_tf, alignment))
# TAEvidence gains: synthesis: SynthesisSet | None = None  (last field, default)
```

## State of the Art

Not applicable externally; internal evolution: Tier 3 (1.4.2) -> Tier 4 adds `TAEvidence.synthesis` (1.5.0). Tier 2 `textbook_bias` is a fixed family classification, not a forecast (D-22-11): setups may cite it but must not treat it as a prediction.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Daily-anchored synthesis only (weekly/monthly via Alignment) | Architecture | Operator may want per-timeframe setups; larger scope |
| A2 | Setup activation windows reuse existing params (FOLLOW_THROUGH_BARS, RETEST_WINDOW_BARS, FAILED_MOVE_LIVE_BARS, MTF_NEAR_ATR); any new activation param (e.g. pullback proximity in ATR) lives in `synth_params.py` with policy status UNSIGNED | Taxonomy | Setup firing rates may be off; needs report review like 22-16 |
| A3 | Primary precedence order listed above | Taxonomy | Different operator preference |
| A4 | Component states enum supportive/neutral/contradicting/unavailable | TA-22 | Operator may prefer integer points like Tier 2 |
| A5 | Field naming (`zone_distance_ratio`, `components`) to dodge banned tokens | Zones | Cosmetic; vocab policy decides |
| A6 | Pullback "near support" uses Tier 1 zone `distance_atr` <= MTF_NEAR_ATR-like threshold | Taxonomy | New tunable required, conflicts with spirit of D-06 if padded |

## Open Questions (RESOLVED)

1. **Measured-move target as a zone**
   - Known: `PatternCandidate.height` and breakout/neckline `PatternLevel` give a projected price; zones need two bounds.
   - Unclear: how to produce bounds without ATR padding (D-06).
   - Recommendation: expose the projection as a single-sided reached/not-reached boundary only if a Tier 1 zone overlaps it; otherwise emit measured_move with `status=unavailable, reason=no_zone_at_projection`. Planner should ask the operator or pick this default and log it in policy Decisions.
   - RESOLVED: D-24-14 / ZON-02 (plan 24-01).
2. **Which timeframe(s)** to synthesise on (see A1). Default daily.
   - RESOLVED: daily-anchored (D-24-01).
3. **Pullback proximity definition** without a new tunable (A6). Default: price inside the support zone, or the Tier 1 breakout `retest` is `pending`/`tested_held`.
   - RESOLVED: D-24-11, reusing MTF_NEAR_ATR.
4. **Real-fixture coverage:** confirm `deep_fixture_paths()` includes enough tickers where each of the 10 setups fires; otherwise synthetic fixtures (TA-25 style) must be hand-built per setup. Firing-rate report (like TA-26) recommended.
   - RESOLVED: synthetic builders (plan 24-02) plus firing-rate report (plan 24-09).

## Environment Availability

Step 2.6: SKIPPED (code/config-only; no external dependencies). Tests run hermetically except DB-shell tests which already exist.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest + syrupy snapshot (existing) |
| Config file | repo pytest config (existing; no new) |
| Quick run command | `uv run pytest engine/tests/test_ta_setups.py engine/tests/test_ta_scenarios.py engine/tests/test_ta_synth_zones.py engine/tests/test_ta_synth_vocab.py engine/tests/test_ta_synth_policy_parity.py -x` |
| Full suite command | `uv run pytest engine/tests -q -k "ta_"` then `uv run pytest` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TA-19 | Each of 10 setups fires on synthetic positive, rejects on negative; every setup has non-empty `EvidenceRef`s that resolve to real Tier 1-3 objects; policy rules == registry; each rule has code marker | unit + parity | `uv run pytest engine/tests/test_ta_setups.py engine/tests/test_ta_synth_policy_parity.py` | Wave 0 |
| TA-19 | Walk-forward no repainting | golden | `uv run pytest engine/tests/test_ta_synth_walk_forward.py` | Wave 0 |
| TA-20 | Always 3 scenarios; unavailable carries reason; text only from template table; banned-vocab over all strings/enums on synthetic + real fixtures | unit | `uv run pytest engine/tests/test_ta_scenarios.py engine/tests/test_ta_synth_vocab.py` | Wave 0 |
| TA-21 | Zones have low<high, reuse Tier 1 bounds, no single price, entry only on pullback/retest, none for breakouts, invalidation missing -> entry/target unavailable, ratio descriptive, no sizing/order tokens | unit | `uv run pytest engine/tests/test_ta_synth_zones.py` | Wave 0 |
| TA-22 | No composite field/token; 8 components present; policy `## Decisions` states deliberate non-shipment | unit | `uv run pytest engine/tests/test_ta_synth_vocab.py -k composite` | Wave 0 |
| Carry | TA_ENGINE_VER 1.5.0 + both snapshots; CFL-01 scanners still green and extended | snapshot | `uv run pytest engine/tests/test_ta_engine_ver.py engine/tests/test_ta_confirmation_vocab.py` | exists (update) |

### Sampling Rate
- Per task commit: quick run command above
- Per wave merge: `uv run pytest engine/tests -q -k "ta_"`
- Phase gate: full suite + `ruff` + `mypy engine/` green before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `engine/tests/test_ta_setups.py`, `test_ta_scenarios.py`, `test_ta_synth_zones.py`, `test_ta_synth_vocab.py`, `test_ta_synth_policy_parity.py`, `test_ta_synth_walk_forward.py`
- [ ] Synthetic fixtures per setup (extend `engine/tests/ta_fixtures.py` / `test_ta_synthetic_fixtures.py` conventions)
- [ ] `policy/ta-setups.md` skeleton (parity tests read it)

## Security Domain

Not a network/auth surface (pure compute, nothing persisted, no I/O added).

| ASVS Category | Applies | Control |
|---------------|---------|---------|
| V2/V3/V4 | no | — |
| V5 Input Validation | yes (light) | Reuse `_validate_ticker`/`_validate_as_of`; `__post_init__` invariants on new types |
| V6 Cryptography | no | — |

Domain/regulatory threat (CLAUDE.md): output must never read as licensed investment advice (OJK). Mitigation = D-02 banned-vocab CI, no-order/no-sizing test, evidence-only policy preamble ("never carries BUY, SELL or HOLD, a rating, a target..." mirrored with the same assertion text used in the other policy parity tests, adjusted since "target" now exists as a zone role).

## Project Constraints (from CLAUDE.md)
- A-tier analysts may not emit ratings; synthesis is evidence only. LLMs never compute numbers code can compute.
- No dual-write; nothing persisted (D-21-01).
- Python 3.13, mypy strict on `engine/`, ruff, uv; Decimal for prices.
- Repo stays private; output never distributed.
- GSD workflow: edits only through GSD commands (plans execute via `/gsd-execute-phase`).
- Existing policy parity pattern requires the phrase "never carries BUY, SELL or HOLD, a rating" in policy preambles; a Tier 4 parity test should assert an equivalent.

## Sources

### Primary (HIGH confidence, read this session)
- `engine/ta/types.py`, `evidence.py`, `conflicts.py`, `confirmation.py`, `alignment.py`, `params.py`, `confirm_params.py`, `confirm_rules.py`, `pattern_rules.py`
- `engine/compute/version.py` (TA_ENGINE_VER 1.4.2 and bump procedure)
- `engine/tests/test_ta_engine_ver.py`, `test_ta_confirmation_vocab.py`, `test_ta_confirmation_policy_parity.py`, `test_ta_policy_parity.py`, `test_ta_evidence.py` (BANNED regex)
- `policy/ta-confirmation.md`; operator brief §11-14; `.planning/REQUIREMENTS.md`; 24-CONTEXT.md

### Secondary / Tertiary
- None. No external sources were needed.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH (no new deps)
- Architecture: HIGH for integration points; MEDIUM for taxonomy thresholds (operator sign-off needed)
- Pitfalls: HIGH (derived from existing tests)

**Research date:** 2026-10-11
**Valid until:** until Phase 23 modules change (stable repo-internal)
