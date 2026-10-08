---
phase: 22-ta-tier-2-chart-patterns
reviewed: 2026-10-08T00:00:00Z
depth: standard
files_reviewed: 18
files_reviewed_list:
  - engine/compute/version.py
  - engine/ta/evidence.py
  - engine/ta/pattern_confidence.py
  - engine/ta/pattern_params.py
  - engine/ta/pattern_rules.py
  - engine/ta/patterns_converging.py
  - engine/ta/patterns_cup.py
  - engine/ta/patterns_flags.py
  - engine/ta/patterns_reversal.py
  - engine/ta/patterns.py
  - engine/ta/swings.py
  - engine/ta/trendlines.py
  - engine/ta/types.py
  - scripts/ta_pattern_report.py
  - policy/ta-patterns.md
  - engine/tests/test_ta_pattern_policy_parity.py
  - engine/tests/test_ta_pattern_report.py
  - engine/tests/test_ta_patterns_lifecycle.py
findings:
  critical: 0
  warning: 2
  info: 5
  total: 7
status: issues_found
---

# Phase 22: Code Review Report

**Reviewed:** 2026-10-08
**Depth:** standard
**Files Reviewed:** 18
**Status:** issues_found

## Summary

The Tier 2 pattern code is in good shape. No critical issues.

Focus areas checked:

- **Walk-forward and lookahead:** no leak found.
  - `significant_swings` reads ATR14 only at each pivot's confirmation bar.
  - A swing is replaced only while it is the provisional tail. `settled_on` is stamped by the pivot that appends the next swing, and `settled_by` filters on `settled_on <= on`.
  - Detectors run only at the bar where the last anchor becomes known.
  - `known_raw` keys on `confirmed_date`.
  - `trend_by_bar` from `analyze_structure` is causal (pivots consumed by `confirmed_date <= bar.closed_on`).
  - `pattern_context` rejects pivots confirmed after the last closed bar.
- **Swing index math:** `Swing.index = idx - FRACTAL_K` and `atr14[s.index + FRACTAL_K]` are consistent with `detect_pivots` (`confirmed_date = bars[i + K].closed_on`).
- **Trendline math:**
  - `level_at`, `slope_atr`, `converges` and `lines_meet_index` are consistent with TL-01..07.
  - The `lines_meet_index` ceiling arithmetic is correct.
  - A pre-existing meet makes the pattern expire on its first evaluation bar, which is the intended PSTAT-05 behaviour.
- **Decimal usage:** no float enters the pattern modules. Quantisation happens only at the emit boundary (`_quant`, `height.quantize`). Gates use unquantised values.
- **Confidence ceiling:** `compose` applies the ceiling via `min(..., key=CONFIDENCE_BANDS.index)`, and `CONFIDENCE_BANDS` is ordered low, medium, high. `build_event` is the only non-test `PatternEvent` constructor, and a test guards that. The cup cap cannot be bypassed.
- **CLAUDE.md constraints:** evidence-only enum labels, no rating vocabulary, no persistence or I/O in `engine/ta/patterns*.py` (the I/O shell is in `evidence.py`), no new floats and no new dependencies.

Two warnings and five info items follow.

## Warnings

### WR-01: Re-detection of flags and triangles on the same structure after the first instance leaves "developing"

**File:** `engine/ta/patterns.py:129-148, 286-302` and `engine/ta/patterns_flags.py:98-130`
**Issue:**
- PAT-09 suppresses new triangle/wedge and flag/pennant candidates only while an instance is developing.
- Flag identity is `(family, tf, anchors)`, and `anchors` includes every post-pole pivot (`patterns_flags.py:191-193`), so each new pivot produces a new identity.
- Once the first flag on a pole is confirmed or invalidated, a later raw pivot within `flag_max` of the same pole (and still inside the span, retrace and containment gates) can create a second instance for the same pole.
- That second instance would be a near-duplicate with a different identity.
- This inflates reported instances and the firing-rate and conflict statistics, and can evict real patterns from the `MAX_PATTERNS_REPORTED` window.
- The same applies to overlapping triangle runs (`patterns_converging.py:160-183`) after the previous one confirms.
- I could not prove this occurs on the fixtures (the lifecycle tests pass), so confidence is moderate. The spec (PAT-09) allows it literally, so this may be a spec gap rather than a code bug.
**Fix:** either document it as accepted in PAT-09, or extend `_suppressed` so a flag or pennant is rejected when any live instance in the group shares the same `pole_end` anchor, and a triangle or wedge is rejected when it shares its first anchor with a live instance:
```python
def _shares_first_anchor(live, cand, roles=("pole_end",)):
    key = {(a.role, a.formed_on) for a in cand.anchors if a.role in roles}
    return any(key <= {(a.role, a.formed_on) for a in s.candidate.anchors} for s in live
               if s.candidate.family in _FLAG_GROUP)
```
A spec change would require a `TA_ENGINE_VER` bump.

### WR-02: `raw_swings` raises on any pivot whose `confirmed_date` matches no bar, which can crash the whole evidence computation

**File:** `engine/ta/swings.py:37-39` (reached via `engine/ta/evidence.py:73-79`)
**Issue:**
- `compute_ta_evidence` accepts an injected `pivots` mapping (`evidence.py:60, 69-71`).
- If a caller supplies pivots from a different bar set (for example stale stored `ta_pivots` after a re-adjustment or a backfill), `raw_swings` and `pattern_context` raise `ValueError`.
- Because `pattern_evidence` is now called unconditionally inside the per-timeframe loop, one inconsistent timeframe aborts the entire Tier 1 and Tier 2 evidence.
- CLAUDE.md prefers degrading (such as `STALE_DATA`) over crashing. A hard raise is defensible as an integrity check, but it should not take down Tier 1.
**Fix:** catch `ValueError` around `pattern_evidence` in `compute_ta_evidence` and emit `patterns=None` (the field is already optional), or log a data-integrity alert, so Tier 1 output survives:
```python
try:
    patterns = pattern_evidence(tf_bars, pv, ind, structure.trend_by_bar, timeframe=tf)
except ValueError:
    patterns = None  # pivots inconsistent with bars; Tier 1 still valid
```

## Info

### IN-01: Stale value in policy decision D-22-02

**File:** `policy/ta-patterns.md:183`
**Issue:** The D-22-02 text still says "converging 2.0 ATR". The parameter table (line 112) and `pattern_params.py:17` are now 3.0 after plan 22-16. The parity test does not cover decision prose.
**Fix:** annotate it as superseded (for example "converging 2.0 ATR, raised to 3.0 in 22-16") or update the sentence. Keep the planning-time measurement note, since it describes the 2x/3x/4x grid.

### IN-02: `assert` used for a runtime invariant

**File:** `engine/ta/patterns.py:79`
**Issue:** `assert spec.line is not None` is stripped under `python -O`. `LevelSpec.__post_init__` already guarantees exactly one of price or line is set, so this is only a type-narrowing aid.
**Fix:** replace it with `if spec.line is None: raise RuntimeError("unreachable: LevelSpec invariant")`, or restructure to narrow the type without `assert`.

### IN-03: Duplicate quantisation helpers and a repeated span computation

**File:** `engine/ta/patterns.py:221`, `patterns_reversal.py:36`, `patterns_cup.py:34`, `patterns_flags.py:96`, `patterns_converging.py:106`; `patterns_converging.py:107` and `169`
**Issue:**
- Five modules each re-implement `value.quantize(Decimal(1).scaleb(-params.PRICE_QUANT_DP))`.
- `patterns_converging._candidate` recomputes `span`, which `detect_converging` already computed.
- The trailing run lengths `(6, 5, 4)` at `patterns_converging.py:160` are magic numbers. TRI-01 fixes them in the spec but they are not in `pattern_params`.
**Fix:** add one `quantize_price()` helper (for example in `engine/ta/pattern_confidence.py` or a small util) and pass `span` into `_candidate`. Name the run lengths, for example `_RUN_LENGTHS: Final = (6, 5, 4)`.

### IN-04: Report "developing" column also counts expired instances

**File:** `scripts/ta_pattern_report.py:178-188`
**Issue:** An expired instance keeps `status == "developing"` (only `expired_index` is set). The `developing/confirmed/invalidated/expired` column therefore double-counts expired instances in the developing bucket, which can mislead the sign-off review.
**Fix:** compute `developing = status['developing'] - expired`, or document that `expired` is a subset of `developing` in the table header.

### IN-05: `pole_start` anchor uses `bar.ts` while other anchors use `Swing.formed_on`

**File:** `engine/ta/patterns_flags.py:188`
**Issue:**
- `Pivot.formation_date` is the pivot bar's `ts` (`pivots.py`), so the two are consistent today.
- Anchors and identity depend on this equivalence. If the pivot formation convention ever changes, `pole_start` identity would silently diverge.
**Fix:** a one-line comment (or a shared helper) noting that `formed_on` is the bar's `ts`.

---

_Reviewed: 2026-10-08_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
