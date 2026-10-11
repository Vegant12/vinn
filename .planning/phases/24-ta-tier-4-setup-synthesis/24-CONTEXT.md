# Phase 24: TA Tier 4 — Setup Synthesis - Context

**Gathered:** 2026-10-11
**Status:** Ready for planning

<domain>
## Phase Boundary

A deterministic synthesis layer that composes existing Tier 1–3 evidence (structure, levels, patterns, confirmation, divergence, alignment, conflicts) into technical setups, bullish/neutral/bearish scenarios, and entry/target/invalidation zones, with the composite score gated behind its documentation condition (TA-19..TA-22). No new indicator or pattern calculations. Nothing here emits a rating, order, or position size.

</domain>

<decisions>
## Implementation Decisions

### Scenarios & forbidden language (TA-20)
- **D-01 (text production):** Scenarios are enum-coded. The engine emits condition and implication enums plus numeric parameters (zone bounds etc.); wording comes from a fixed template table. No ad hoc sentence building.
- **D-02 (language ban):** A CI banned-vocabulary test walks every emitted string and enum across synthetic and real fixtures and fails on BUY/SELL/HOLD, valuation language and similar terms.
- **D-03 (shape):** Bullish, neutral and bearish scenarios are always all emitted. A scenario whose condition cannot be formed (e.g. no support zone) is marked unavailable with a reason code, never silently dropped.

### Entry / target / invalidation zones (TA-21)
- **D-04 (targets):** Default target zone is the next Tier 1 level zone. When a confirmed pattern defines a mathematical measured move, expose it as a second, labelled target zone.
- **D-05 (invalidation required):** Every setup type has a defined invalidation source (broken level, pattern boundary, last confirmed pivot). If none can be derived, the setup still ships but its entry/target zones are marked unavailable.
- **D-06 (zone shape):** Zones reuse Tier 1 zone bounds with traceable IDs; no ATR padding or new tunable. An entry zone exists only where a retest/pullback setup defines one; breakouts get none.
- **D-07 (distances / ratio):** Zone distance from last close is exposed as percent and ATR multiples. The operator chose to also expose a reward/risk ratio. It is a descriptive ratio of zone distances only, never an input to sizing, orders or ratings; a test must show no output field carries sizing or order semantics.

### Carried forward / constraints
- On-demand compute, nothing persisted (D-21-01); outputs are evidence, never ratings; `TA_ENGINE_VER` bump enforced by test; every setup traceable to the specific Tier 1–3 evidence that composed it (Success Criterion 1).

### Claude's Discretion
- **Setup taxonomy & precedence:** not discussed. Default: all 10 setups from the operator brief (bullish/bearish breakout, bullish/bearish reversal, trend continuation, range-bound, pullback in bullish/bearish trend, failed breakout, failed breakdown) as rule-based synthesis; multiple may be active with a primary flag; tie/conflict resolution via existing `conflicts.py` evidence.
- **Composite score (TA-22):** not discussed. Default: ship decomposed sub-scores only (trend_structure, pattern, volume_confirmation, momentum, support_resistance, divergence, multi_timeframe_alignment, conflicts) and record that as a deliberate decision, not an omission, unless a fully documented policy weighting is produced.
- Module layout under `engine/ta/`, rule/parameter file structure (following `rules.py`/`params.py` precedent), task and wave breakdown.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Operator brief
- `VINN Technical Analysis Enhancement — Implementation Request.md` §11–14 — setup, scenario, zone and scoring requirements

### Planning
- `.planning/ROADMAP.md` — Phase 24 goal and success criteria
- `.planning/REQUIREMENTS.md` — TA-19..TA-22
- `.planning/phases/20-ta-foundation-confirmed-pivots-timeframes-test-harness/20-CONTEXT.md` — TA foundation decisions (TA_ENGINE_VER, walk-forward)
- `.planning/phases/23-ta-tier-3-confirmation-signals/23-RESEARCH.md` and `23-PATTERNS.md` — latest tier conventions

### Code
- `engine/ta/evidence.py` — `compute_ta_evidence`, evidence assembly entry point
- `engine/ta/conflicts.py`, `engine/ta/alignment.py`, `engine/ta/confirmation.py`, `engine/ta/levels.py`, `engine/ta/patterns.py`, `engine/ta/types.py`

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `compute_ta_evidence` / `compute_ta_evidence_for`: pure function plus I/O shell pattern to extend.
- `levels.build_zones`, `level_context`: zone bounds to reuse for entry/target/invalidation.
- `conflicts.py`, `alignment.py`: contradiction and multi-timeframe inputs for setup risk factors and sub-scores.

### Established Patterns
- Rules and tunables live in `*_rules.py` / `*_params.py`; enum evidence with numeric fields; `TA_ENGINE_VER` stamping.

### Integration Points
- New synthesis output attaches to `TAEvidence`; Phase 25 will expose it to A2 via `get_technical_setup`.

</code_context>

<specifics>
## Specific Ideas

- Scenario examples from the brief: "close above resistance with volume → continuation more likely"; "price remains in range → consolidation continues"; "support breaks → bullish structure weakens".

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 24-ta-tier-4-setup-synthesis*
*Context gathered: 2026-10-11*
