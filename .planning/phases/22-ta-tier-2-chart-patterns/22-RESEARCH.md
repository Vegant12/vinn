# Phase 22: TA Tier 2 — Chart Patterns - Research

**Researched:** 2026-10-08
**Domain:** Deterministic chart-pattern detection over Phase 20/21 confirmed pivots, zones and closed timeframe bars (pure Python / Decimal / numpy, compute plane only)
**Confidence:** HIGH on the codebase foundation and reuse points (read directly, two small experiments run); MEDIUM on per-family criteria (numeric ranges come from the project's own FEATURES.md research, which cites converging commercial/OSS conventions); LOW-MEDIUM on every concrete parameter value (all are `[ASSUMED]` starting points that need the Wave 0 measurement and operator sign-off, exactly as Phase 21 did)

No CONTEXT.md exists for this phase (discuss-phase skipped). There are no locked user decisions; the roadmap success criteria, TA-08..TA-14/TA-25/TA-26 text and CLAUDE.md are the binding scope. Everything under "Recommended rules" is a proposal the planner carries into plans and the operator can veto at the final checkpoint.

<user_constraints>
## User Constraints (from CONTEXT.md)

No CONTEXT.md exists for Phase 22. Binding constraints come from ROADMAP.md, REQUIREMENTS.md and CLAUDE.md:

### Locked (roadmap / requirements / CLAUDE.md)
- Scope is TA-08, TA-09, TA-10, TA-11, TA-12, TA-13, TA-14, TA-25, TA-26 (ROADMAP Phase 22 success criteria 1-5).
- Thirteen families: Double Top, Double Bottom, Head and Shoulders, Inverse H&S, Ascending Triangle, Descending Triangle, Symmetrical Triangle, Bull Flag, Bear Flag, Pennant, Rising Wedge, Falling Wedge, Cup and Handle.
- Each pattern is detected against explicit numeric criteria, never shape similarity; carries a decomposable confidence, status developing/confirmed/invalidated, a neckline or breakout level, and an explicit invalidation level.
- Cup and Handle ships with a capped confidence ceiling that structurally prevents it alone driving a high-confidence setup.
- The trendline-construction convention is a declared policy decision made before any pattern depends on it.
- Synthetic positive and negative fixtures per family: detection, rejection on insufficient shape, developing vs confirmed, invalidated, multiple simultaneous, conflicting, no-pattern.
- Firing rate is instrumented and reviewed from the first run over real tickers; an implausible share means the threshold is wrong.
- Built on Phase 20/21: consume pivots only by `confirmed_date`, closed-only weekly/monthly bars, `TA_ENGINE_VER` gate, walk-forward harness. No second pivot detector.
- CLAUDE.md: compute plane is pure code, no LLM computes a number; A-tier never rates; output is evidence (enums and numbers), never BUY/SELL/HOLD or valuation language; no dual-write (no persisted copy of derived TA); repository stays private.

### Claude's Discretion
Module layout, rule definitions, parameter values, output schema, confidence scheme, persistence choice, test design.

### Deferred Ideas (OUT OF SCOPE)
Volume confirmation / divergence / failed-breakout linkage / momentum conflicts (Phase 23), setups, scenarios, entry/target zones and the composite score (Phase 24), A2/MCP exposure (Phase 25), screener and digest (Phase 27). Measured-move price targets are Phase 24 (TA-21); Phase 22 exposes only the raw pattern height as a fact.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TA-08 | Double Top/Bottom, H&S, Inverse H&S with explicit numeric criteria | Per-family criteria table (Families 1-2); significant-swing series; neckline rule |
| TA-09 | Ascending/Descending/Symmetrical Triangle, Bull/Bear Flag, Pennant | Trendline convention (TA-14); exhaustive two-line geometry decision table; flagpole impulse rule |
| TA-10 | Rising/Falling Wedge | Same geometry table; same-direction converging lines |
| TA-11 | Cup and Handle with capped confidence ceiling | Dwell-time-near-low proxy; ceiling enforced in the single confidence composer; property test |
| TA-12 | Confidence composed of documented, individually inspectable components | Fixed component vocabulary, integer points, ordinal band; `confidence_points` tuple on every event |
| TA-13 | Status developing/confirmed/invalidated + neckline/breakout level + invalidation level | Lifecycle state machine; `PatternLevel(role, side, price)` tuples; per-family invalidation table |
| TA-14 | Trendline convention declared in policy as a decision | Decision D-22-01: two-anchor line through first and last qualifying same-kind swing, containment test, bar-index space, ATR-per-bar slope |
| TA-25 | Synthetic fixtures per family covering seven case classes | Fixture builder extending `ta_fixtures.py`; case matrix; generated geometry-table test |
| TA-26 | Firing rate instrumented and reported from first run | `scripts/ta_pattern_report.py` + committed measurements doc + IMPLAUSIBLE flags + bite test, copying the Phase 21 report precedent |
</phase_requirements>

## Summary

Phase 21 left everything Tier 2 needs: frozen `Pivot`/`LabeledSwing`/`Zone`/`BreakoutEvent` types, `swing_order`, `confirmed_as_of`, timeframe-generic `compute_tf_indicators` (ATR14, `vol_ratio`), `analyze_structure` (per-bar `trend_by_bar`), `build_zones`, a policy-doc + `rules.py` + `params.py` + parity-test mechanism, a walk-forward harness with `assert_events_walk_forward` and `assert_future_invariant`, spike/crash future perturbers, a two-snapshot `TA_ENGINE_VER` gate (currently `1.1.1`), and a firing-rate report script with `IMPLAUSIBLE:` flags. Tier 2 is therefore new pure modules over `(tf_bars, confirmed pivots, ATR, vol_ratio, structure trend)` plus a new policy doc, new params, and a new report. No new dependency, no new table, no new I/O. `[VERIFIED: codebase read]`

The decisive finding is that raw k=2 Williams fractals are far too dense to anchor chart patterns. Measured on the committed 5-year fixtures: BBCA daily has 225 confirmed pivots in 1141 bars (about one per 5 bars), BBRI 258, CBDK 92 in 390. Every four-to-six-pivot pattern criterion applied to that series would fire on noise. An ATR-threshold zigzag over the SAME confirmed pivots (a significance filter, not a second detector) reduces BBCA daily to 91 / 45 / 23 swings at 2x / 3x / 4x ATR (weekly 21 / 15 / 4). Tier 2 therefore needs a declared "significant swing" convention before any family, and that convention must be append-only on its settled prefix or patterns will repaint. `[VERIFIED: ran engine.ta.pivots + indicators over engine/tests/fixtures/ta/*_5y.json this session]`

The second risk is the one PITFALLS Pitfall 6 names: a golden test only proves determinism, and a pattern that fires on 25% of ticker-days looks legitimate every time. Phase 21's own measurement shows the failure mode is real: its first breakout rule triggered on 32-43% of daily bars before operator veto and de-bounce (final 14-20%). Tier 2 must ship the firing-rate report and a bite test in the same phase as the first family, not after all thirteen exist, and must expect flags/pennants (small-scale, impulse-gated) to be the first families to breach a plausibility cap.

**Primary recommendation:** Build `engine/ta/swings.py` (causal ATR-zigzag significant swings with a settled/provisional split), `engine/ta/trendlines.py` (the declared convention), one module per family group (`patterns_reversal.py`, `patterns_converging.py`, `patterns_flags.py`, `patterns_cup.py`) behind one `patterns.py` orchestrator and one `pattern_confidence.py` composer (the only place the Cup ceiling lives), with a SEPARATE `pattern_params.py` / `pattern_rules.py` / `policy/ta-patterns.md` / parity test (so the hard-coded Phase 21 counts of 34 rules and 29 params stay untouched), bump `TA_ENGINE_VER` to `1.2.0`, and ship `scripts/ta_pattern_report.py` with a flag-bite test in the first wave.

## Architectural Responsibility Map

VINN's tiers are the four planes, not web tiers.

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Significant-swing series, trendlines, pattern geometry and lifecycle | Compute plane (`engine/ta/`) | — | Pure numeric function of confirmed pivots and closed bars; an LLM would hallucinate geometry |
| Confidence components and Cup ceiling | Compute plane | Policy plane (documented weights) | Integer points from fixed rules; ceiling must be structural in code, not prompt guidance |
| Pattern rule + parameter documentation | Judgment/policy plane (`policy/ta-patterns.md`, git) | — | Human-authoritative, parity-tested against code (Phase 21 mechanism) |
| Firing-rate instrumentation | Compute plane script (`scripts/ta_pattern_report.py`) | State plane (committed measurements doc) | Derived metric, reviewed by operator; mirrors `scripts/ta_tier1_report.py` |
| Persistence of pattern output | None (computed on demand) | — | No dual-write; second copy would go stale on every `adj_factor` recompute (Phase 20 D-07, Phase 21 D-21-01) |
| Exposure to A2 / MCP | Not this phase | Phase 25 | No new MCP tool, no `read_policy` wiring here |
| Setup/target synthesis from patterns | Not this phase | Phase 24 | Phase 22 emits pattern height as a fact only |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | 3.13 | engine | project stack [VERIFIED: 21-RESEARCH environment audit, python3 3.13.13] |
| `decimal.Decimal` | stdlib | all emitted prices, levels, line projections | `engine/ta/` is Decimal-exact; floats only at the numpy/talib boundary |
| numpy | already pinned | float boundary only (ATR arrays already produced by `compute_tf_indicators`) | existing precedent [VERIFIED: codebase] |
| `engine.ta.*` Phase 20/21 modules | in-repo | pivots, bars, ATR/vol_ratio, structure trend, zones | all Tier 2 inputs; do not fork |
| pytest 9.1.1 + syrupy 5.x | existing | tests, golden snapshots | project standard [VERIFIED: pyproject.toml via 21-RESEARCH] |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `engine.tests.walk_forward` | Phase 20/21 | `assert_events_walk_forward`, `assert_future_invariant`, `spike_future`, `crash_future`, `decimate` | extend only if a new perturbation is needed |
| `engine.tests.ta_fixtures` | Phase 20/21 | `synthetic_bars`, `zigzag_bars`, `flat_bars`, `staircase_bars`, deep fixture loaders | add Tier 2 builders next to them |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| In-repo geometry rules | Open-source chart-pattern packages (`chart_patterns` by zeta-zetra, `tradingpattern`, PatternPy) | Surfaced by search but not evaluated in depth. Each embeds its own pivot detector and thresholds, which conflicts with the "one pivot series" rule and cannot be documented as stable rule IDs with parity tests. Hand-written is dictated by the policy-parity requirement. `[CITED: github.com/zeta-zetra/chart_patterns, pypi.org/project/tradingpattern]` `[ASSUMED: not code-reviewed]` |
| 2-anchor trendlines | Least-squares / regression lines | Regression adds a fit-window choice and float nondeterminism; FEATURES.md §4.6 recommends the simple two-point line as the most auditable choice |
| `scipy.signal.find_peaks` / `argrelextrema` | — | A second pivot detector; violates Phase 20 D-02 and FEATURES.md foundational rule; also a new dependency |
| TA-Lib `CDL*` functions | — | These are candlestick patterns, not multi-week chart geometry; wrong abstraction `[ASSUMED]` |
| Separate Tier 2 policy/params/rules files | Extending `ta-structure.md`/`params.py`/`rules.py` | Extending is possible but `test_ta_policy_parity.py` hard-codes 34 rules, 29 params and scans all of `params.py`; a separate set isolates tiers and keeps Tier 1 green. Recommended: separate |

**Installation:** none. No new dependencies. `[VERIFIED: codebase]`

**Version verification:** no new packages are introduced, so no registry check applies.

## Architecture Patterns

### System Architecture Diagram

```
 adjusted daily bars --to_timeframe(closed only)--> TimeframeBar[]  (daily | weekly | monthly)
                                                         |
 confirmed_as_of(detect_pivots) ---(confirmed_date <= bar close)---+
        |                                                         |
        v                                                         v
 swings.py: ATR-zigzag over CONFIRMED pivots ----------> compute_tf_indicators (ATR14, vol_ratio)
   two scales (reversal / converging), alternate H/L,           |
   settled prefix (append-only) + provisional tail              |
        |                                                       |
        v                                                       |
 trendlines.py: 2-anchor line (first,last qualifying swing),    |
   containment test, bar-index space, slope in ATR per bar      |
        |                                                       |
        +--> patterns_reversal.py  (double top/bottom, H&S, inverse H&S)         [significant swings]
        +--> patterns_converging.py (asc/desc/sym triangle, rising/falling wedge) [two lines + geometry table]
        +--> patterns_flags.py     (bull/bear flag, pennant)   [impulse pole on closes + raw fractal lines]
        +--> patterns_cup.py       (cup and handle)            [rims + dwell-time-near-low]
                |   each: hard numeric gates -> candidate or reject
                v
 patterns.py orchestrator: event-driven candidate creation (at each swing-settle bar),
   per-bar lifecycle replay  developing -> confirmed | invalidated  (close-based, closed bars only)
                |                         ^
                |                         +-- structure trend_by_bar[t] (Tier 1) feeds trend_context
                v
 pattern_confidence.py: fixed components -> integer points -> ordinal band
                        family ceiling applied HERE ONLY (cup_and_handle <= medium)
                v
 PatternSet per timeframe: events (capped), conflicts  --> TimeframeEvidence.patterns (default ())
                v
 evidence.py JSON / golden snapshot            scripts/ta_pattern_report.py -> firing rates + IMPLAUSIBLE flags
 (nothing persisted; Phase 25 wraps for A2)
```

### Recommended Project Structure
```
engine/ta/
├── pattern_params.py     # every Tier 2 constant (Decimal/int), one place; edits bump TA_ENGINE_VER
├── pattern_rules.py      # PATTERN_RULES: rule_id -> statement (parity-tested vs policy doc)
├── swings.py             # significant swings (ATR zigzag over confirmed pivots), settled/provisional
├── trendlines.py         # TA-14 convention: line construction, containment, projection, slope
├── patterns_reversal.py  # double top/bottom, H&S, inverse H&S
├── patterns_converging.py# triangles + wedges, geometry decision table
├── patterns_flags.py     # bull/bear flag, pennant
├── patterns_cup.py       # cup and handle (own module: lowest objectivity, capped)
├── pattern_confidence.py # component vocabulary, points, band, family ceilings
├── patterns.py           # orchestrator: candidates, lifecycle replay, conflicts, caps
└── types.py              # + Tier 2 types appended (PatternEvent, PatternLevel, PatternPoint, PatternSet)
policy/ta-patterns.md     # rule IDs + parameter table + decisions D-22-xx (human, git-authoritative)
scripts/ta_pattern_report.py            # firing rates, IMPLAUSIBLE flags, sensitivity grid
engine/tests/test_ta_swings.py, test_ta_trendlines.py, test_ta_patterns_reversal.py,
  test_ta_patterns_converging.py, test_ta_patterns_flags.py, test_ta_patterns_cup.py,
  test_ta_pattern_confidence.py, test_ta_patterns_lifecycle.py,
  test_ta_pattern_policy_parity.py, test_ta_patterns_walk_forward.py, test_ta_pattern_report.py
```
Planner may merge the four family modules into fewer files if sizing demands; keep Cup separate because the ceiling test and policy section target it.

### Pattern 1: Significant swings (the decision everything depends on)
**What:** Walk the CONFIRMED pivots in `confirmed_date` order (strictly via `confirmed_as_of`/`pivots_as_of`). Maintain a zigzag: alternate high/low; a same-kind pivot more extreme than the open last swing REPLACES it; an opposite-kind pivot is accepted as a new swing only when its price differs from the last swing by at least `SWING_MIN_ATR x ATR14` (ATR at the later pivot's confirmation bar, the STRUCT-02 precedent). The accepted list is split into a **settled prefix** (every swing except the last) and a **provisional tail** (the last swing, which a later more-extreme same-kind pivot can still replace). Each swing carries `settled_on` (the bar on which the next opposite swing was accepted).
**Why:** raw fractals are noise-dense (measured above); a filter over the same series respects "no second pivot detector". The settled prefix is append-only by construction, which is what makes pattern identity stable and what the walk-forward harness can check as an immutable-facts stream (`assert_events_walk_forward(known_on=settled_on)`).
**Rule:** patterns anchor ONLY on settled swings (all anchors settled); the provisional tail may serve only as the "reaction leg" evidence, never as an anchor. This costs some detection lag and buys non-repainting. `[ASSUMED]`
**Measured:** confirmed raw pivots vs ATR-zigzag swings (ATR at formation bar, quick experiment): BBCA daily 225 -> 91/45/23 at 2x/3x/4x; BBCA weekly 58 -> 21/15/4; BBRI daily 258 -> 107/51/33; BBRI weekly 62 -> 23/15/7; CBDK daily 92 -> 39/25/13; CBDK weekly 18 -> 7/5/3. `[VERIFIED: scratch experiment this session]`
**Two scales (declared, not tuned per ticker):** `SWING_MIN_ATR_REVERSAL` (start 3.0; double top/bottom, H&S, cup rims) and `SWING_MIN_ATR_CONVERGING` (start 2.0; triangles, wedges, which need at least two highs and two lows inside a shorter window). Flags/pennants use raw confirmed fractals inside the consolidation window after an impulse pole measured on closes, because a 20-bar consolidation cannot contain 2x-ATR swings. `[ASSUMED]` Monthly will rarely produce enough settled swings; `insufficient` is a normal outcome and the report must not read it as a failure.
**D-03 constraint:** the scan fails any non-allowlisted file that contains the token `formation_date`. Swing code must order with `pivots.swing_order` and carry `formed_on` (as `LabeledSwing.from_pivot` does). Do not write the string `formation_date` in any new module, docstring or comment. `[VERIFIED: engine/tests/test_ta_pivots.py regex \bformation_date\b over engine/, mcp_servers/, scripts/]`

### Pattern 2: Trendline construction convention (TA-14, decide first)
**Decision D-22-01 (recommended, `[ASSUMED]` pending operator sign-off):**
1. A boundary line is a straight line through exactly two anchors: the FIRST and the LAST qualifying same-kind settled swing inside the pattern window (not the two most extreme, not a regression). Rationale: first/last spans the window, is deterministic, and cannot silently choose different anchors as intermediate swings shift; "two most extreme" can produce a line that does not bound the pattern at all.
2. **Containment:** every intermediate same-kind swing must lie on the inner side of the line within `TRENDLINE_TOL_ATR x ATR14`; one violation rejects the candidate (no re-fitting).
3. Lines live in (bar index, price) space using the timeframe's own bar index (not calendar days), so weekends, holidays and weekly/monthly bars do not distort slope.
4. Slope is expressed in ATR14-per-bar (ATR at the pattern's last anchor bar) so flat/sloped/converging tests are comparable between BBCA (about 1.15% daily) and CBDK (about 3%). Price is linear, not log (adjusted-price basis; declared).
5. Projection to the evaluation bar uses the two anchors only; breakouts are close-based (D-21-06 precedent), swings/containment use swing highs/lows.
6. Convergence: width(end) <= (1 - `CONVERGENCE_MIN`) x width(start), measured at the first and last anchor bars.
This lives in `policy/ta-patterns.md` as rule IDs `TL-01..TL-06` before any family module depends on it, and `trendlines.py` is the only code allowed to construct a line (source scan test, like the `formation_date` scan).

**Two-line geometry decision table (generated exhaustive test, mirroring Phase 21's 64-combination alignment table).** With flat meaning `|slope| <= FLAT_SLOPE_ATR_PER_BAR` and sloped meaning `|slope| >= MIN_SLOPE_ATR_PER_BAR` (keep a gap between them, so no slope pair is ambiguous):

| Upper line | Lower line | Converging? | Family |
|------------|------------|-------------|--------|
| flat | rising | yes | ascending_triangle |
| falling | flat | yes | descending_triangle |
| falling | rising | yes (and slope ratio within `SYMMETRY_SLOPE_RATIO_MIN..MAX`) | symmetrical_triangle |
| rising | rising | yes (lower rises faster) | rising_wedge |
| falling | falling | yes (upper falls faster) | falling_wedge |
| anything else (parallel, diverging, flat/flat, in-between slopes) | | | none (channel/rectangle are not in scope) |
Test: sweep a grid of (upper, lower) slope pairs and assert every pair maps to exactly one outcome and that families are mutually exclusive by construction. Flag/pennant exclusivity vs triangle/wedge is enforced by DISJOINT duration windows (`FLAG_MAX_BARS` < `TRIANGLE_MIN_BARS`) plus the pole requirement, so one set of anchors cannot be both a pennant and a symmetrical triangle. `[ASSUMED]`

### Pattern 3: Pattern lifecycle as a replayed state machine (TA-13)
**What:** Candidate creation is event-driven: at each bar where a new swing settles (and for flags, where a pole completes), run each family's stateless gate over the settled snapshot known at that bar. A candidate that passes all hard gates becomes an instance with immutable identity `(family, timeframe, anchor formed_on dates)` and a creation date. Then replay bars forward through `as_of` applying close-based transitions:
- `developing`: gates passed; no close beyond the breakout level by `PATTERN_CONFIRM_MARGIN_ATR` x ATR14 and none beyond the invalidation level.
- `confirmed`: first close beyond the breakout/neckline level by that margin, on a bar strictly after the last anchor's `settled_on` (a pattern can never confirm on the bar its last defining swing settled; PITFALLS Pitfall 5). Volume is NOT a confirmation gate; breakout-bar `vol_ratio` is a confidence component (a pattern can be confirmed with low confidence). Phase 23 owns volume confirmation (TA-15).
- `invalidated`: a close beyond the family's invalidation level at any time between creation and expiry (before or after confirmation). Post-confirmation return through the breakout level that has not reached the invalidation level is NOT invalidation here; that linkage is TA-17 (Phase 23).
- Expiry: a still-developing instance older than `PATTERN_MAX_AGE_BARS` is dropped from the report (counted in instrumentation as `expired`). Confirmed and invalidated instances stay reported for `PATTERN_REPORT_BARS` after their transition, then drop. Cap reported instances per timeframe (`MAX_PATTERNS_REPORTED`), deterministic sort (family order, then anchors).
**Why replay:** a stateless "recompute from the final swing list" loses a confirmed pattern the day a later pivot changes the zigzag tail. Anchors are settled, so identity cannot change; lifecycle is a function of bars only. Same lesson as Tier 1 BOS/CHoCH (Pattern 2 of 21-RESEARCH). `[ASSUMED]`
**Per-family invalidation levels (explicit, proposed):**

| Family | Breakout / neckline level | Invalidation level |
|--------|--------------------------|--------------------|
| double_top | neckline (the trough between the peaks) | higher of the two peaks |
| double_bottom | neckline (the peak between the troughs) | lower of the two troughs |
| head_and_shoulders | neckline line through the two troughs, projected to the bar | head high |
| inverse_head_and_shoulders | neckline line through the two peaks, projected | head low |
| ascending_triangle | flat upper line (breakout up) | lower line projected |
| descending_triangle | flat lower line (breakout down) | upper line projected |
| symmetrical_triangle | both lines (breakout up on upper, down on lower) | the opposite line for whichever side is thesis; carry both as levels, see Open Question 2 |
| bull_flag | upper channel line | flag low (lowest consolidation swing) |
| bear_flag | lower channel line | flag high |
| pennant | upper line if pole up, lower line if pole down | opposite line projected |
| rising_wedge | lower line (textbook down-break) | upper-line breach: close above the last swing high |
| falling_wedge | upper line (textbook up-break) | close below the last swing low |
| cup_and_handle | handle high / right rim | handle low |
Levels are emitted as `PatternLevel(role: neckline|breakout|invalidation, side: up|down, price)` tuples, so sloped lines project to the evaluation bar and symmetrical triangles carry two-sided levels. Each event carries the two line anchors so the planner/tests can check the projection by numeric equality (Phase 25 will need that).

### Pattern 4: Decomposable confidence (TA-12)
**Scheme (recommended; mirrors Phase 21 D-21-07 and FEATURES.md §4.7):** integer points per documented component, fixed vocabulary across families, an ordinal band `low|medium|high`, never a percentage. Hard numeric gates REJECT (weak shapes never become a "low confidence pattern"); components only grade patterns that already passed.

| Component | Range | Meaning |
|-----------|-------|---------|
| `swing_prominence` | 0-2 | how far the defining swings exceed the swing filter, in ATR |
| `similarity` | 0-2 | equal-peaks / shoulder symmetry / line containment tightness vs the gate |
| `duration` | 0-1 | span and separation comfortably inside min/max bar bounds |
| `reaction_depth` | 0-2 | peak-to-neckline depth, or pole strength for flags, in ATR |
| `trend_context` | 0-1 | Tier 1 same-timeframe trend at creation is the textbook precondition (reversals: opposite trend; continuations: trend aligned with pole) |
| `breakout_volume` | 0-2 | breakout-bar `vol_ratio` vs `PATTERN_BREAKOUT_VOL_RATIO_MIN`; 0 while developing |
Max total 10. Starting bands: `high >= 8`, `medium >= 5`, else `low` (so a developing pattern, which cannot score breakout_volume, effectively cannot be `high`: conservative on purpose; operator may change). `[ASSUMED]` Cross-timeframe agreement is NOT a Phase 22 component (it would couple per-timeframe detection to alignment); Phase 24 synthesis owns it.
**Cup ceiling (TA-11), structural not advisory:** the family registry `FAMILY_CEILING = {"cup_and_handle": "medium", others: "high"}` is applied in exactly one function, `pattern_confidence.compose(...)`, which is the only constructor of the confidence field. Additionally the Cup's applicable component maxima sum below `high` (belt and braces), the event exposes `confidence_ceiling` and `ceiling_applied: bool`, and tests (a) enumerate every component-points combination for the cup and assert band never `high`, (b) assert via `inspect` that no module other than `pattern_confidence.py` builds the confidence band, (c) a mutant that removes the ceiling must fail test (a). Phase 24 consumes `confidence_ceiling` so a cup alone cannot satisfy a "high-confidence" setup rule.
**Labelling:** name fields `confidence_*` and document in policy that this is a classification, not a measurement (PITFALLS Pitfall 6 mitigation 1).

### Pattern 5: Per-family numeric criteria (hard gates; all values `[ASSUMED]` starting points)
Ranges come from FEATURES.md §4.6 (`[CITED: .planning/research/FEATURES.md §4.6]`, itself MEDIUM). Values below are single starting points to be measured in Wave 0 and fixed in `pattern_params.py`. Bar-count parameters are declared per timeframe (daily/weekly/monthly triplets), like `LEVEL_LOOKBACK_BARS_*`.

| Family | Anchors (settled swings) | Hard gates (starting values) | Notes |
|--------|--------------------------|------------------------------|-------|
| Double top / bottom | P1, N (between), P2 (alternating, exactly one opposite swing between) | `abs(P2-P1) <= DOUBLE_SIMILARITY_ATR (1.0) x ATR`; `DOUBLE_MIN_SEP_BARS` daily 10 / weekly 5 / monthly 3; span <= `DOUBLE_MAX_SPAN_BARS` daily 130 / weekly 52 / monthly 24; reaction N vs peaks is >= swing filter by construction (do not duplicate; use as a confidence component) | Neckline = N. Pick ONE similarity test (ATR) and document it |
| Head and shoulders / inverse | LS, T1, H, T2, RS (5 alternating) | head beyond the higher shoulder by >= `HS_HEAD_PROMINENCE_ATR (1.0)`; `abs(LS-RS) <= HS_SHOULDER_TOL_ATR (1.5) x ATR`; neckline slope magnitude <= `NECKLINE_MAX_SLOPE_ATR_PER_BAR (0.15)`; span cap as double | Neckline = 2-point line through T1,T2 (or the two peaks for inverse). Time symmetry (shoulder-to-head bars within 2x) = confidence component only |
| Ascending / descending / symmetrical triangle | >= 2 swings of each kind (converging scale) | geometry table; `CONVERGENCE_MIN (0.30)`; duration >= `TRIANGLE_MIN_BARS` daily 21 / weekly 10 / monthly 6; containment tol `TRENDLINE_TOL_ATR (0.5)`; symmetrical slope ratio 0.5-2.0 | Flat side is the breakout level (asc/desc) |
| Rising / falling wedge | same | same lines/convergence, both slopes same sign per geometry table | `textbook_bias` is a registry label, not a verdict (Open Question 3) |
| Bull / bear flag | pole on closes + >= 2 raw confirmed highs and lows after the pole | pole >= `POLE_MIN_ATR (5.0)` ATR within <= `POLE_MAX_BARS` daily 10; consolidation <= `FLAG_MAX_BARS` daily 20 and <= 3x pole bars; retrace <= `FLAG_MAX_RETRACE (0.50)` of pole; channel lines near-parallel (slope difference <= `FLAG_PARALLEL_TOL_ATR_PER_BAR`) and sloping against the pole | Bull = pole up. Highest false-positive risk family (see Pitfall 3) |
| Pennant | pole as flag | consolidation converging per `CONVERGENCE_MIN`, <= `FLAG_MAX_BARS`, lines from raw fractals | Disjoint duration from symmetrical triangle |
| Cup and handle | left rim, cup low, right rim (swings), handle low | cup span >= `CUP_MIN_BARS` daily 30; `abs(rimL-rimR) <= CUP_RIM_TOL_ATR`; depth `CUP_DEPTH_PCT_MIN..MAX` (12-50) of the rim; dwell: >= `CUP_DWELL_MIN_BARS (5)` bars within `CUP_DWELL_BAND_PCT (3)` of the cup low (U-vs-V proxy, this project's convention, labelled so); handle retrace <= 1/3 of cup depth and <= 1/3 of cup duration | Lowest objectivity; ceiling `medium` |
IDX note: a 12% cup depth and a 5-ATR pole mean very different things on BBCA vs CBDK; ATR-relative gates where possible, percent only where the family is defined in percent (cup depth).

### Pattern 6: Conflicts and multiple simultaneous patterns
- Multiple simultaneous patterns are reported side by side; no suppression, except the disjointness already built into the geometry/duration definitions.
- `PatternSet.conflicts`: pairs of active (developing or confirmed) instances in the same timeframe with opposite registry `textbook_bias` (bullish vs bearish) whose spans overlap, formatted `<family>_vs_<family>` in deterministic order (MTF-04 formatting precedent). Exposed as structured evidence only; no code path resolves a conflict (CLAUDE.md, mirrors TA-18 intent).
- Success criterion 4 "conflicting" fixture = a series built to hold a double top and an ascending-triangle-like structure active at once; assert both reported and the conflict string present.

### Pattern 7: Instrumentation (TA-26) copying the Phase 21 precedent
`scripts/ta_pattern_report.py` (new, mirrors `scripts/ta_tier1_report.py`): for each fixture ticker and timeframe replay the as-of-date evaluation over the last 250 daily bars (decimated for weekly/monthly if runtime bites). Metrics per family: (a) **active share**, fraction of ticker-days with at least one developing/confirmed instance (this is the PITFALLS "fires on more than 10-15% of ticker-days" number), (b) **onset rate**, new instances per 100 bars (active share alone is inflated by long-lived developing patterns, so both are required), (c) status mix (developing/confirmed/invalidated/expired), (d) confidence band mix, (e) any-family active share, (f) conflict-day share, (g) per-family totals across tickers with the ticker count printed (3 tickers cannot prove a family never fires). Flags (`IMPLAUSIBLE:` prefix, same as Phase 21): active share over `PATTERN_ACTIVE_SHARE_MAX` (start 0.12, in the report script's own constants and mirrored in the policy doc), any-family share over a second cap, and every family at 100% `high` or 0% `confirmed` as a distribution-collapse flag. A committed `22-PATTERN-MEASUREMENTS.md` is generated from it. Required tests: smoke test (sections present, runtime < 30 s), a bite test (a stub detector that fires every day MUST produce an `IMPLAUSIBLE` flag), and a regression test that the committed fixtures produce zero flags at the frozen parameters. Threshold edits after the measurement require a `TA_ENGINE_VER` bump and a sensitivity grid entry (PITFALLS Pitfall 6 mitigation 4).
Real tickers: three committed deep fixtures exist (BBCA, BBRI, CBDK; 5y). The tracked universe is seven (PANI, PTRO, AMMN, RAJA not yet captured); capturing the other four with `scripts/capture_ta_fixtures.py --tickers` is an optional operator step that makes the firing review materially more representative of volatile names. Committed files must stay under the GOV-02 cap (1,048,576 bytes; the capture script uses 1,000,000). `[VERIFIED: universe/tracked.yml header, capture_ta_fixtures.py constants]`

### Pattern 8: Policy, params, versioning
- `policy/ta-patterns.md` with stable IDs, e.g. `SWING-01..`, `TL-01..06`, `DBL-`, `HS-`, `TRI-`, `WEDGE-`, `FLAG-`, `CUP-`, `CONF-`, `PSTAT-`, plus a fenced `| \`NAME\` | value |` parameter table and decisions `D-22-xx`; `engine/ta/pattern_rules.py`, `engine/ta/pattern_params.py`; `engine/tests/test_ta_pattern_policy_parity.py` reuses `parse_rules`/`parse_params`/`param_mismatches` from `test_ta_policy_parity.py` (import them) and enforces: IDs equal registry, table equals code, every ID has a test (docstring begins with the ID, the existing marker convention `"""BOS-01`), no fractional `Decimal("x.y")` literals outside `pattern_params.py` in the new modules, public signatures carry no tunables. Add the new modules to the fractional-literal scan list.
- `TA_ENGINE_VER` `1.1.1 -> 1.2.0` (minor: outputs added) in the same commit that adds `patterns` to the evidence; both `test_ta_engine_ver.py` snapshots regenerate; delete any stray `.1` entry left by the tamper test (documented quirk in that file). Existing constructors of `TimeframeEvidence` (test_ta_alignment.py, test_ta_types.py, evidence.py) stay green only if the new field is appended with a default (`patterns: PatternSet | tuple = ()`); keep the field last and defaulted. `[VERIFIED: grep TimeframeEvidence( over engine/, scripts/]`
- Live `ta_pivots` rows carry the stamp `1.1.1`; pivot content is unchanged. Re-stamping after the bump is the same idempotent operator step as D-21-14 (`python -m engine.ta.store`). Evidence does not fail on version mismatch (it compares pivot content), so this is hygiene, not a blocker. `[VERIFIED: evidence.py StalePivotsError compares pivots]`
- Not persisted, no pipeline step, no schema change.

### Anti-Patterns to Avoid
- **Applying family criteria to raw k=2 pivots.** Measured one pivot per ~5 bars; the series is noise. Use significant swings.
- **Anchoring on the provisional tail swing.** The last swing can be replaced by a later more-extreme pivot; a pattern anchored on it repaints.
- **Recomputing patterns statelessly from the final swing list for history.** A confirmed pattern disappears when the zigzag tail later changes. Replay with immutable identity.
- **Making volume a confirmation gate or building a volume module.** TA-15 is Phase 23; use only the breakout-bar `vol_ratio` as a confidence component.
- **Percentage-style confidence or a composite number.** Integer points, ordinal band; composite scoring is Phase 24 and gated.
- **Tuning thresholds until the patterns you can see by eye are found.** That is the exact overfitting mechanism PITFALLS names; thresholds are frozen from the measured report, with the sensitivity grid recorded.
- **Per-ticker or per-pattern ad hoc trendline fits.** One convention, one module.
- **Putting the Cup ceiling in a prompt, a doc or per-call-site code.** One composer function only.
- **Directional verdict language.** Enum labels and numbers only; `textbook_bias` is a documented family classification, not a prediction; add a banned-terms test over the new output schema (T-21-02 precedent).
- **Writing `formation_date` in a new module.** Fails the D-03 scan.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Weekly/monthly bars | resampler / `pandas.resample` | `engine.ta.timeframes.to_timeframe` | closed-only, holiday-correct, adjusted basis (Phase 20) |
| Pivot detection / confirmation | new peak finder, `find_peaks`, `argrelextrema` | `detect_pivots`, `confirmed_as_of`, `store.pivots_as_of` | k=2 and `confirmed_date` settled and tested |
| ATR, vol ratio | own rolling math | `compute_tf_indicators` (ATR14, `vol_ratio`) | same definitions across timeframes |
| Trend context at a bar | second trend classifier | `analyze_structure(...).trend_by_bar` | one trend definition (Tier 1 CHOCH-02 logic) |
| Zone/level proximity | own S/R clustering | `build_zones` / `level_context` where a pattern needs nearby zones (optional) | Tier 1 owns zones |
| Regression/curve fitting for lines or cups | `numpy.polyfit`, shape similarity | declared 2-anchor line + dwell-time proxy | auditable, no float drift, no similarity scoring |
| Walk-forward replay | ad hoc truncation loops | `engine/tests/walk_forward.py` | four+ mutants already prove it bites |
| Version gate | new digest mechanism | `test_ta_engine_ver.py` payload + two-snapshot gate | TA-23 mechanism exists |
| Firing-rate report | new framework | copy `scripts/ta_tier1_report.py` structure and flag idiom | operator already reviews that format |
| Candlestick patterns | TA-Lib `CDL*` | not applicable | different problem `[ASSUMED]` |

**Key insight:** the hard parts (confirmation lag, closed bars, adjusted basis, version discipline, leak detection, policy parity, firing-rate review) are already solved by Phases 20-21. The new work is the swing-significance and trendline conventions, rule design, and proving the rules are what the code does.

## Common Pitfalls

### Pitfall 1: Pattern repaints when the swing tail changes
**What goes wrong:** a double bottom confirmed Monday is absent in Wednesday's recompute because a new lower pivot replaced the last zigzag swing.
**Why:** anchoring on the provisional swing, or recomputing statelessly.
**How to avoid:** settled-only anchors, replayed lifecycle, immutable identity; future-invariance test plus an events-walk-forward test on the settled-swing stream.
**Warning signs:** a historical pattern list that changes when later bars are appended.

### Pitfall 2: Same-day confirmation (temporal leakage variant)
**What goes wrong:** pattern shown confirmed on the day its last defining swing is formed or settled.
**How to avoid:** confirmation requires a close strictly after the last anchor's `settled_on`; add a mutant (confirm on the settle bar) that the harness must fail; carry `settled_on`/lag in the event so A2 can later disclose it (PITFALLS Pitfall 5 point 5).

### Pitfall 3: Flags and pennants fire constantly
**What goes wrong:** a 3x-ATR pole inside 10 bars is routine on liquid names (BBCA daily ATR is about 1.2% so 3 ATR is about 3.6%); with generous channel tolerance the family fires on a large share of days.
**How to avoid:** start `POLE_MIN_ATR` at 5, require the pole to end at a swing, require contraction/channel geometry, measure active share and onset rate first, expect this family to hit the cap; treat a flag as evidence the threshold is wrong, not as a finding.

### Pitfall 4: Long-lived developing patterns inflate active share (and the opposite: hide it)
**What goes wrong:** a 60-bar developing triangle counts as 60 firing days, or an onset-only metric hides how long noise persists.
**How to avoid:** report both active share and onset rate; `PATTERN_MAX_AGE_BARS` expiry.

### Pitfall 5: Trendline overfit through intermediate swings
**What goes wrong:** lines through first/last anchors can cut through intermediate swings and still be reported.
**How to avoid:** the containment gate (D-22-01 item 2); a fixture where one intermediate swing breaches the line by more than tolerance must be rejected.

### Pitfall 6: Hidden tunables and hard-coded literals
**What goes wrong:** a gate hard-coded in a family module escapes policy parity and the version gate.
**How to avoid:** parity scan for fractional `Decimal` literals in new modules, signature test for no tunables, every constant in `pattern_params.py` with a rule ID comment.

### Pitfall 7: ATR and price-scale effects on IDX (low-priced, illiquid, off-tick adjusted prices)
**What goes wrong:** tiny ATR makes every gate trivially satisfied; zero-volume days give `vol_ratio` `None`.
**How to avoid:** ATR unavailable means no candidates (Tier 1 ZONE-02 precedent); `vol_ratio` `None` scores 0 on `breakout_volume`, never invented; flat-bar synthetic fixture must yield no patterns. April 2025 ARA/ARB regime blending is a documented limitation inherited from Tier 1 (no price-band table).

### Pitfall 8: Higher-timeframe sparsity read as failure
**What goes wrong:** monthly has about 57 bars (19 for CBDK); settled swings are few; "zero patterns" is flagged as a bug or the gates are loosened to find something.
**How to avoid:** report insufficient-swing counts separately; do not tune gates to monthly.

### Pitfall 9: Golden tests prove determinism, not correctness
**What goes wrong:** snapshots pass forever on a miscalibrated detector.
**How to avoid:** hand-built synthetic series with a known unambiguous answer per family (positive, near-miss negative, no-pattern), plus the firing-rate review, plus a documented known-false-positive section. Real tickers give plausibility only, not ground truth. `[CITED: .planning/research/PITFALLS.md Pitfall 6]`

## Code Examples

### Significant-swing zigzag over confirmed pivots (sketch, determinism and settled prefix)
```python
# Source: proposed rule SWING-01..03 (this research); uses engine.ta.pivots.swing_order
def significant_swings(pivots, atr_at, min_atr):
    """pivots already confirmed_as_of(as_of). Returns (settled, provisional_tail)."""
    out: list[Swing] = []
    for p in swing_order(pivots):                  # formation order, tie-broken (ts, kind)
        a = atr_at(p)                              # ATR14 at the pivot's confirmation bar
        if a is None:
            continue                               # no ATR -> no swing (ZONE-02 precedent)
        if not out:
            out.append(Swing.from_pivot(p)); continue
        last = out[-1]
        if p.kind == last.kind:
            if (p.kind == "high" and p.price > last.price) or (p.kind == "low" and p.price < last.price):
                out[-1] = Swing.from_pivot(p)      # replaces ONLY the provisional tail
            continue
        if abs(p.price - last.price) >= min_atr * a:
            out.append(Swing.from_pivot(p, settles_previous_on=p.confirmed_date))
    return tuple(out[:-1]), (out[-1] if out else None)
```
Caveat: `swing_order` sorts by formation order but availability still keys off `confirmed_date`; two confirmed pivots can have crossed confirmation order, so planning must test that replaying in `confirmed_date` order (the live arrival order) and formation order agree on the settled prefix, or pick `confirmed_date` order explicitly and document it. `[ASSUMED]` — this is a real subtlety to settle in Wave 0.

### Two-anchor line and containment (sketch)
```python
# Source: proposed rule TL-01..TL-04 (this research)
def make_line(a: Anchor, b: Anchor) -> Line:        # Anchor = (bar_index:int, price:Decimal)
    slope = (b.price - a.price) / Decimal(b.index - a.index)   # price per BAR, not per day
    return Line(a, b, slope)

def at(line: Line, index: int) -> Decimal:
    return line.a.price + line.slope * Decimal(index - line.a.index)

def contained(line, swings, kind, tol) -> bool:     # every intermediate same-kind swing inside
    return all(
        (s.price <= at(line, s.index) + tol) if kind == "high" else (s.price >= at(line, s.index) - tol)
        for s in swings
    )
```

### Confidence composer with the single ceiling site (sketch)
```python
# Source: proposed rule CONF-01..CONF-04, CUP-05 (this research)
FAMILY_CEILING: Final[dict[PatternFamily, Confidence]] = {f: "high" for f in FAMILIES} | {"cup_and_handle": "medium"}
ORDER = ("low", "medium", "high")

def compose(family, points: tuple[tuple[str, int], ...]) -> tuple[Confidence, bool]:
    total = sum(p for _, p in points)
    raw = "high" if total >= CONF_HIGH_MIN else "medium" if total >= CONF_MEDIUM_MIN else "low"
    capped = min(raw, FAMILY_CEILING[family], key=ORDER.index)
    return capped, capped != raw          # (band, ceiling_applied)
```

### Future-invariance and settled-stream tests reuse existing harness
```python
# Source: engine/tests/walk_forward.py (existing signatures)
assert_future_invariant(patterns_fn, bars, days, decimate(dates, step=5), perturb=spike_future)
assert_future_invariant(patterns_fn, bars, days, decimate(dates, step=5), perturb=crash_future)
assert_events_walk_forward(settled_swings_fn, bars, days, dates, known_on=lambda s: s.settled_on)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Pivot known at formation | Pivot known at `confirmed_date` | Phase 20 | patterns must also respect settle lag |
| Pattern libraries with embedded detectors and free thresholds | Policy-documented rule IDs + parity test + versioned params | Phase 21 mechanism | Tier 2 inherits it |
| Snapshot-only golden tests | Walk-forward + future-invariance + mutants + firing-rate review | Phase 20-22 | detects repainting and miscalibration, not just drift |

**Deprecated/outdated:** `pandas-ta` (repo deleted), pandas 3.x, `scipy`-style peak finders for this project's pivots; none needed.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | Anchor patterns on an ATR-zigzag of confirmed pivots with a settled/provisional split (not on raw fractals) | Pattern 1 | Different pattern counts; operator may prefer raw fractals + prominence filter as FEATURES §4.4 suggests |
| A2 | Two swing scales (3.0 reversal, 2.0 converging) and raw fractals for flags | Pattern 1, 5 | Too few/many patterns; Wave 0 measurement resolves |
| A3 | D-22-01 trendline: first/last qualifying same-kind swing, containment gate, bar-index space, ATR/bar slope, linear price | Pattern 2 | Lines differ from reader expectation; FEATURES recommends "two most extreme"; operator decision required |
| A4 | Confirmation = first close beyond level by margin, strictly after last anchor settle; volume only a confidence component | Pattern 3 | Operator may want volume as a gate (FEATURES §4.6 says confirmed with volume); would overlap Phase 23 |
| A5 | Invalidation = structural boundary per family table, any time before expiry, incl. after confirmation | Pattern 3 | Overlap with TA-17 failed-breakout if drawn differently |
| A6 | Confidence: six components, max 10, bands high>=8 / medium>=5; developing effectively never `high` | Pattern 4 | Too conservative or too lax |
| A7 | Cup ceiling = `medium`, enforced in one composer plus component-sum cap | Pattern 4 | Operator may want `low`; changing is one constant |
| A8 | All numeric gate values in Pattern 5 and the active-share cap 0.12 | Pattern 5, 7 | Implausible firing rates; mitigated by first-run report and sensitivity grid |
| A9 | Event-driven candidate creation plus per-bar lifecycle replay, identity by anchor dates | Pattern 3 | Cost or complexity; replay is also what Tier 1 did |
| A10 | Not persisted; evidence only; `TA_ENGINE_VER` 1.2.0; `patterns` appended with default to `TimeframeEvidence` | Pattern 8 | Phase 25 may need stored copy later; small cost |
| A11 | Textbook bias registry (wedges included) used only for conflict pairing | Pattern 6 | FEATURES says wedge direction is context-dependent; may exclude wedges from conflicts |
| A12 | Open-source pattern libraries not reviewed in depth; rejection reasoning is architectural | Alternatives | Low; they conflict with the one-pivot-series rule regardless |
| A13 | Pole/flag gates (5 ATR in 10 bars, 20-bar cap, 50% retrace) | Pattern 5 | Highest false-positive risk family |
| A14 | Replay order (confirmed_date vs formation order) yields the same settled prefix | Code Examples | If they differ, settled-stream identity changes; settle in Wave 0 |

## Open Questions (RESOLVED)

1. **Swing significance: zigzag (recommended) vs raw fractals with a prominence window (FEATURES §4.4)?**
   - RESOLVED: D-22-02 (zigzag for patterns); operator confirms at the 22-05 gate.
   - Known: raw fractals measured at about 1 per 5 bars; zigzag at 3x ATR about 1 per 25.
   - Unclear: operator preference; Phase 21 zones deliberately used raw confirmed pivots, so Tier 1 and Tier 2 will use different swing sets.
   - Recommendation: zigzag for patterns, document the difference in policy so A2 never conflates zone anchors with pattern anchors; confirm at the checkpoint.
2. **Symmetrical triangle invalidation with two-sided levels.**
   - RESOLVED: D-22-12 (two-sided level tuples), built in 22-08.
   - What we know: TA-13 demands an explicit invalidation level for every pattern; symmetrical has no directional thesis until a break.
   - Unclear: single level vs two.
   - Recommendation: emit two-sided `PatternLevel` tuples (both lines as breakout levels; opposite line as invalidation for each side); exhaustively test that every event has at least one breakout/neckline level and one invalidation level.
3. **Wedge `textbook_bias` and conflicts.**
   - RESOLVED: D-22-11 (wedges excluded from conflict pairing), built in 22-11.
   - Recommendation: keep the registry label (rising_wedge bearish, falling_wedge bullish) but exclude wedges from conflict pairing unless the operator wants otherwise; documented as a classification, not a verdict.
4. **Which timeframes run which families.**
   - RESOLVED: all families run on daily, weekly and monthly (22-11/22-12); monthly not tuned.
   - Recommendation: run all families on daily and weekly; run monthly too for uniformity, expect mostly empty, and do not tune for monthly.
5. **Extra real tickers for the first-run review.**
   - RESOLVED: n=3 limitation stated in 22-PATTERN-MEASUREMENTS.md (22-14); optional capture confirmed at 22-15.
   - Three committed fixtures; seven tracked. Recommendation: operator captures PANI/PTRO/AMMN/RAJA before the measurement plan (needs live DB access); if unavailable, state the n=3 limitation in the measurements doc.
6. **Final checkpoint.** Follow Phase 21 (plans 21-10/21-12): last plan is an operator sign-off of all `[ASSUMED]` rules/params/decisions plus the live `ta_pivots` re-stamp; budget a gap-closure plan because the first measurement is likely to veto at least one family's gates.
   - RESOLVED: 22-15 operator sign-off + re-stamp; 22-16 budgeted gap closure.
7. **Detection-vs-confirmed-date ordering (A14).** Verify in Wave 0 that replay in `confirmed_date` order is the single causal definition, and add a test pinning it.
   - RESOLVED: D-22-13; A14 pinned by test in 22-02.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | all | yes | 3.13.x (uv run verified this session) | — |
| `ta-lib`, numpy, pytest, syrupy | indicators, tests | yes (Phase 20/21 ran them) | per pyproject | — |
| Committed 5y fixtures (BBCA, BBRI, CBDK) | walk-forward, firing report | yes | engine/tests/fixtures/ta/*_5y.json | — |
| Neon DB (`IDX_POSTGRES_DSN`) | live evidence CLI, optional extra fixture capture, ta_pivots re-stamp | operator-credentialed | — | fixtures cover everything except the extra-ticker capture and re-stamp |
| Local Postgres / `--run-integration` | store integration tests | partial | — | not needed for Tier 2 itself |

Missing with no fallback: none. Tier 2 compute needs no network.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.1.1 + syrupy 5.x (existing) |
| Config file | `pyproject.toml` `[tool.pytest.ini_options]`, testpaths `engine/tests` |
| Quick run command | `uv run pytest engine/tests/test_ta_swings.py engine/tests/test_ta_trendlines.py engine/tests/test_ta_patterns_reversal.py engine/tests/test_ta_patterns_converging.py engine/tests/test_ta_patterns_flags.py engine/tests/test_ta_patterns_cup.py engine/tests/test_ta_pattern_confidence.py engine/tests/test_ta_patterns_lifecycle.py engine/tests/test_ta_pattern_policy_parity.py engine/tests/test_ta_patterns_walk_forward.py engine/tests/test_ta_pattern_report.py engine/tests/test_ta_engine_ver.py engine/tests/test_ta_pivots.py -q` |
| Full suite command | `uv run pytest -q` (add `--run-integration` with Postgres) |
| Known pre-existing failures | 2 in `test_phase9_coverage.py` (unrelated); "snapshot failed" lines from the intentional tamper test are expected `[CITED: 21-RESEARCH.md validation section]` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TA-08 | Double top/bottom, H&S, inverse H&S: textbook synthetic detected; near-miss (similarity just outside gate, head not prominent, span/sep out of bounds) rejected | unit (synthetic) | `pytest engine/tests/test_ta_patterns_reversal.py` | no, Wave 0 |
| TA-09 | Triangles, flags, pennant detected / rejected; geometry decision table exhaustive over a slope-pair grid, families mutually exclusive | unit + generated | `pytest engine/tests/test_ta_patterns_converging.py engine/tests/test_ta_patterns_flags.py` | no, Wave 0 |
| TA-10 | Rising/falling wedge detected, parallel channel and diverging lines rejected | unit | `pytest engine/tests/test_ta_patterns_converging.py -k wedge` | no, Wave 0 |
| TA-11 | Cup detected; V-shaped spike rejected by dwell proxy; band never `high` over all component combinations; ceiling-removal mutant fails; no module but the composer builds the band | unit + property + mutant | `pytest engine/tests/test_ta_patterns_cup.py engine/tests/test_ta_pattern_confidence.py` | no, Wave 0 |
| TA-12 | Every event has non-empty `confidence_points` summing to the band input; unavailable `vol_ratio` scores 0 | unit | `pytest engine/tests/test_ta_pattern_confidence.py` | no, Wave 0 |
| TA-13 | Lifecycle: developing -> confirmed; developing -> invalidated; confirmed -> invalidated; cannot confirm on the settle bar; every event carries >= 1 breakout/neckline level and >= 1 invalidation level; sloped neckline projects to the bar | unit | `pytest engine/tests/test_ta_patterns_lifecycle.py` | no, Wave 0 |
| TA-14 | Trendline rules TL-01..06 in policy equal code; only `trendlines.py` constructs lines (source scan); containment violation rejects | parity + scan + unit | `pytest engine/tests/test_ta_pattern_policy_parity.py engine/tests/test_ta_trendlines.py` | no, Wave 0 |
| TA-25 | Seven case classes per family present (detect, reject, developing vs confirmed, invalidated, multiple simultaneous, conflicting, no-pattern); generated coverage test lists missing cells | fixture-matrix | `pytest engine/tests/test_ta_patterns_lifecycle.py -k matrix` | no, Wave 0 |
| TA-26 | Report has all sections; a stub detector firing daily is flagged IMPLAUSIBLE; committed fixtures produce zero flags at frozen params; runtime < 30 s | smoke + bite | `pytest engine/tests/test_ta_pattern_report.py` | no, Wave 0 |
| TA-08..14 | Patterns future-invariant (spike and crash tails) on BBCA/BBRI/CBDK daily/weekly; settled-swing stream walk-forward immutable | walk-forward | `pytest engine/tests/test_ta_patterns_walk_forward.py` | no, Wave 0 |
| TA-08..14 | Harness fails every new mutant: anchor on provisional swing; confirm on settle bar; breakout reads a bar after as_of; trendline anchor from a future swing; cup ceiling removed | mutant | `pytest engine/tests/test_ta_patterns_walk_forward.py -k mutant` | no, Wave 0 |
| TA-23 (guard) | `TA_ENGINE_VER` 1.2.0; payload snapshot includes patterns for BBCA; any param edit requires bump | snapshot | `pytest engine/tests/test_ta_engine_ver.py` | exists, extend |
| TA-01 (guard) | D-03 `formation_date` allowlist scan still green | source scan | `pytest engine/tests/test_ta_pivots.py -k allowlist` | exists |
| Tier 1 (guard) | Phase 21 parity (34 rules, 29 params) and constructors of `TimeframeEvidence` unaffected | regression | `pytest engine/tests/test_ta_policy_parity.py engine/tests/test_ta_types.py engine/tests/test_ta_alignment.py` | exists |

### Sampling Rate
- **Per task commit:** the quick run command
- **Per wave merge:** `uv run pytest -q`
- **Phase gate:** full suite green (modulo the 2 known unrelated failures), mypy strict and ruff clean on `engine/ta/` and the new test files, firing report generated with zero unreviewed flags, before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `engine/tests/ta_fixtures.py`: Tier 2 builders (double top/bottom, H&S, converging two-line series with controllable slopes, pole + consolidation, cup with controllable dwell, near-miss variants, multi-pattern and conflict composites, flat/illiquid)
- [ ] Measure first (as Phase 21 did): raw vs settled swing counts per scale and timeframe, family candidate counts at starting params, on the three fixtures, before freezing parameters
- [ ] Decide A14 (replay order) with a pinning test
- [ ] `policy/ta-patterns.md`, `pattern_rules.py`, `pattern_params.py` skeletons so the parity test exists first
- [ ] `scripts/ta_pattern_report.py` skeleton with the flag-bite test, in the first wave alongside the first family
- [ ] `engine/tests/test_ta_pattern_policy_parity.py` importing helpers from `test_ta_policy_parity.py`
- [ ] Framework install: none

## Security Domain

`security_enforcement` is absent from `.planning/config.json`, so treated as enabled. This phase adds pure compute: no network surface, endpoint, secret or MCP tool.

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | no | — |
| V3 Session Management | no | — |
| V4 Access Control | no (no tool exposed; Phase 25 gates by allowlist) | — |
| V5 Input Validation | yes | evidence/report entry points reuse `_validate_ticker` (`^[A-Z]{4}$`), `_validate_as_of` (date not datetime), timeframe enum; parameterised SQL only (no new SQL expected) |
| V6 Cryptography | no | — |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Output read as advice or distributed | Information disclosure (regulatory) | enum labels and numbers only, no BUY/SELL/HOLD, rating, target or valuation words; `textbook_bias` documented as classification; banned-terms test over the output schema; repo stays private |
| Stale or repainted derived data presented as current | Repudiation / integrity | immutable anchors, `settled_on`/lag reported, `ta_engine_ver` stamped on evidence, future-invariance tests |
| Miscalibrated detector silently trusted | Integrity | firing-rate report, IMPLAUSIBLE flags, bite test, version bump on threshold change |
| SQL injection via new CLI args | Tampering | none expected (no new SQL); if a report CLI takes tickers, use existing validators |

## Sources

### Primary (HIGH confidence)
- Codebase read this session: `engine/ta/{types,params,rules,pivots,structure,levels,breakouts,alignment,indicators,evidence}.py`, `engine/compute/version.py`, `engine/tests/{walk_forward,ta_fixtures,test_ta_pivots,test_ta_policy_parity,test_ta_engine_ver,test_ta_tier1_report}.py`, `policy/ta-structure.md`, `scripts/{ta_tier1_report,capture_ta_fixtures}.py`, `universe/tracked.yml`
- `.planning/phases/21-ta-tier-1-market-structure-levels/21-RESEARCH.md` and `21-TIER1-MEASUREMENTS.md` (firing-rate precedent and measured breakout rates)
- `.planning/ROADMAP.md` (Phases 20-25), `.planning/REQUIREMENTS.md` (TA-08..14, 25, 26), `CLAUDE.md`
- Scratch experiment (this session): raw confirmed-pivot density vs ATR-zigzag swing counts on the three 5y fixtures

### Secondary (MEDIUM confidence)
- `.planning/research/FEATURES.md` §4.6-4.7, §4.12 (per-pattern numeric criteria, confidence scheme, measured-move conventions) `[CITED]`
- `.planning/research/PITFALLS.md` Pitfalls 5, 6 (temporal leakage, unfalsifiable confidence, 10-15% firing-rate heuristic, freeze-before-screener) `[CITED]`

### Tertiary (LOW confidence)
- Web search for open-source chart-pattern packages: [zeta-zetra/chart_patterns](https://github.com/zeta-zetra/chart_patterns), [tradingpattern on PyPI](https://pypi.org/project/tradingpattern), PatternPy. Existence noted only; not code-reviewed; used solely to justify that an in-repo, parity-tested implementation is still the right call.
- All concrete parameter values and the swing-scale and confidence-band choices are design proposals with no external authority (`[ASSUMED]`, see Assumptions Log).

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH, no new dependencies; reuse points verified in-repo
- Architecture / integration points: HIGH, read directly (including the D-03 scan, parity-test hard-coded counts, `TimeframeEvidence` constructors)
- Swing-significance finding: HIGH for the density measurement; MEDIUM for the chosen thresholds
- Per-family criteria and parameter values: MEDIUM-LOW, design proposals needing Wave 0 measurement and operator approval
- Pitfalls: HIGH for lookahead/version/parity (documented repo precedent), MEDIUM for IDX-specific flag/pole behaviour (not yet measured)

**Research date:** 2026-10-08
**Valid until:** stable internal codebase; re-verify if Phase 20/21 modules, `walk_forward.py` or the parity test counts change before planning (30 days)
