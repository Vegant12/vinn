---
phase: 24-ta-tier-4-setup-synthesis
reviewed: 2026-10-11T00:00:00Z
depth: standard
files_reviewed: 13
files_reviewed_list:
  - engine/compute/version.py
  - engine/ta/components.py
  - engine/ta/evidence.py
  - engine/ta/scenarios.py
  - engine/ta/setups.py
  - engine/ta/synth_evidence.py
  - engine/ta/synth_params.py
  - engine/ta/synth_rules.py
  - engine/ta/synth_zones.py
  - engine/ta/synthesis.py
  - engine/ta/types.py
  - scripts/ta_tier4_report.py
  - policy/ta-setups.md
findings:
  critical: 0
  warning: 3
  info: 5
  total: 8
status: issues_found
---

# Phase 24: Code Review Report

**Reviewed:** 2026-10-11
**Depth:** standard
**Files Reviewed:** 13
**Status:** issues_found

## Summary

Tier 4 is pure and deterministic. It reads only confirmed Tier 1-3 outputs (swings, patterns, failures and breakouts as of the as-of bar), so I found no look-ahead. It emits no rating, order or size vocabulary. Risk factors and conflicts never feed setup selection, and `engine.ta.conflicts` is never imported (CFL-01). Parameters are read at call time through `sp.` and `params.`, so the sensitivity grid patch works. The implementation matches the SYN/SET/ZON/SCN/CMP rule text on every point I checked. There are no security issues. The findings below are edge-case correctness and robustness items.

## Warnings

### WR-01: measured_move target is not checked to lie beyond the close

**File:** `engine/ta/synth_zones.py:196-205`
**Issue:** The measured-move projection (`level.price +/- height`) is resolved to whichever Tier 1 zone contains it. Nothing checks that this zone lies on the target side of the close, or that it differs from the `next_level` zone. A live pattern confirmed up to 10 bars ago can have a projection that price has already passed, or that falls in the same zone as `next_level`. The output can then show a "target" behind price, or a duplicated target. ZON-07 as written permits this, but the field is presented as a target zone. The check is cheap, and the rule text would need a matching amendment.
**Fix:** Either add the guard and amend ZON-07, or accept and document it as a known limitation.
```python
z = zone_at_price(daily, projection)
beyond = z is not None and (
    z.price_low > close if act.side == "bullish" else z.price_high < close
)
if not beyond:
    out.append(_unavailable(role, "measured_move", "no_zone_at_projection"))
```

### WR-02: A Tier 4 consistency check aborts the entire TA evidence computation

**File:** `engine/ta/synthesis.py:31-32` (called from `engine/ta/evidence.py:108`); `engine/ta/setups.py:63`
**Issue:** If `bar_dates` does not end at the daily as-of bar, `synthesize` raises `ValueError`. `compute_ta_evidence` calls it unguarded, so Tier 1-3 evidence for that ticker is lost. `setups.activations` also uses a bare `assert daily.close is not None`, which is stripped under `python -O`. The CLI loop in `evidence.py:main` swallows the exception per ticker, but a Tier 4 internal invariant should not discard valid Tier 1-3 output.
**Fix:** The error can only come from an internal bug, since `daily_dates` and `state.as_of_bar` come from the same bars. Either keep it fail-loud on purpose and document that, or degrade to an unavailable synthesis. Replace the `assert` with an explicit `if daily.close is None: return ()`.

### WR-03: `distance_pct` and `distance_atr` on zones take their sign from the zone, not from the target direction

**File:** `engine/ta/synth_zones.py:38-51`
**Issue:** `distances()` returns signed distance to the nearest edge, and 0 when the close is inside the zone. Two cases follow:
- For `range_bound` (support low to resistance high) and for a pullback whose entry zone is the contested zone, the invalidation distance is always 0.
- The invalidation of a pullback is its entry zone, so `zone_distance_ratio` is structurally `None` for contested-entry pullbacks (ZON-09 zero-distance branch) and for every `range_bound`.

This is spec-conformant, and the report's `Ratio present` column will show it. It is worth noting so the instrumentation reader does not treat it as a bug. It is also a Phase 25 consumer trap, because a `None` ratio looks like missing data and not a defined absence.
**Fix:** No code change required. Add a line to the "Known limitations" section of `policy/ta-setups.md`, and consider a distinct reason code when the invalidation distance is zero.

## Info

### IN-01: `resolve_evidence` does not guarantee "exactly one object" (SYN-05)

**File:** `engine/ta/synth_evidence.py:297-344`
**Issue:** The rebuilt references are keyed on kind, timeframe, name, dates and prices. Two Tier 1 zones of the same type with identical bounds, or two identical conflicts, would resolve to more than one object. This is unlikely in practice, but the docstring claim is stronger than the construction.
**Fix:** Have the parity test assert `len(resolved) == 1` on the fixtures, which it presumably already does. Soften the docstring.

### IN-02: `_swing_invalidation` uses `type: ignore` and a loose `Sequence[str]`

**File:** `engine/ta/synth_zones.py:95-101`
**Issue:** `labels` is typed `Sequence[str]` and then cast away with `# type: ignore[arg-type]`.
**Fix:** Type it as `Sequence[SwingLabel] | None` and drop the ignore.

### IN-03: `_breakout`, `_reversal` and `_pullback` take `str` for closed-vocabulary arguments

**File:** `engine/ta/setups.py:81, 107, 185`
**Issue:** `direction: str` and `side: str` forfeit the Literal checking that mypy strict would give. `live_breakout` is then called with `"breakout" if up else "breakdown"`.
**Fix:** Use `BreakoutDirection` and `Literal["bullish", "bearish"]`.

### IN-04: Production script imports `unittest.mock`

**File:** `scripts/ta_tier4_report.py:21, 229`
**Issue:** `mock.patch.object` is used to patch module parameters for the sensitivity grid. It works and restores on exit, but it couples a script to a test utility.
**Fix:** A small context manager using `setattr` in a try/finally would be clearer. This is optional.

### IN-05: `render()` formats a placeholder `""` for a missing volume threshold

**File:** `engine/ta/scenarios.py:48`
**Issue:** When `vol_ratio_min` is `None`, the placeholder is silently rendered as an empty string. The neutral and bearish templates contain no such placeholder today, so this path is dead. A future template that did use the placeholder would produce silently malformed text.
**Fix:** Raise `ValueError` when a template needs `vol_ratio_min` and it is `None`.

---

_Reviewed: 2026-10-11_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_

## Resolution

- WR-01 -> fixed in 24-12 (ZON-07 guard: projection_not_beyond_price, projection_zone_is_next_level).
- WR-02 -> fixed in 24-11 (bar_dates_mismatch unavailable synthesis; explicit close guard; no-assert scan).
- WR-03 -> fixed in 24-12 (zone_distance_ratio_reason, close_inside_invalidation_zone, Known limitations).

Shipped at TA_ENGINE_VER 1.6.0; operator sign-off 24-14 (2026-10-12, option approve-all). Info items remain open.
