# Phase 05 Plan 10: D-04 Calibration Record

## Scope

THIS IS A SYNTHETIC BACKTEST, not a claim about what the system would have surfaced
historically. It replays 252 committed trading days (2025-07-15 .. 2026-07-31) of real market
data for BBCA/BBRI/CBDK through TODAY's rules with TODAY's position levels
(`buy_zone`/`stop`/`targets`/`conviction`/`last_reviewed`) held constant across the whole
window (D-03) -- see `engine/triggers/replay.py`'s own module docstring for the full rationale.
No number in this document may be read as "the system flagged X% of days historically"; it
never ran on those calendar days. It is running today's rules against those days' data.

## Result

| | quiet-day rate | `TRIGGER_RULESET_VER` |
|---|---|---|
| First pass (05-09, before this plan) | 22.62% (57 quiet / 252 evaluated dates) | 1.0.0 |
| Final (this plan, after the bug fix + 5-iteration tuning cap) | **68.25% (172 quiet / 252 evaluated dates)** | 1.1.0 |

Fixture window: 2025-07-15 .. 2026-07-31 (252 trading days), tickers BBCA/BBRI/CBDK.

**The 80% floor was NOT cleared.** This is an honest shortfall, not a tuning failure to be
papered over -- see `## What would invalidate this calibration` and the deviation below for
why, and `05-12`'s operator checkpoint is where this result is to be acted on, per the plan's
own D-04 instruction ("an honest failure is a finding").

### A blocking bug found while examining the dominant contributor (Rule 1 auto-fix, not a threshold)

05-09's first-pass report flagged `T_MACRO` as "the single highest-leverage rule to examine
first" (327 of the replay's fires, portfolio-wide). Examining it (as Task 1's own action text
instructs: "identify the one or two rules producing the bulk of the fires") found that 321 of
those 327 fires carried `evidence->>'trigger' = 'BI_RATE_CHANGE'` -- not the FX side
`MACRO_FX_MOVE_PCT` governs.

`engine/triggers/engine.py::_load_macro` computed `prev_bi_rate` as "the BI_RATE observation
immediately preceding the CURRENT one's own timestamp" -- not "the rate known as of yesterday".
BI_RATE rows are published roughly monthly (one per RDG meeting). Because that comparison does
not depend on the evaluation day at all once the current meeting's row is fixed, `bi_rate !=
prev_bi_rate` stayed **TRUE for every trading day across the entire inter-meeting window**
following any rate change -- not just the day the change took effect, contradicting
`t_macro`'s own docstring ("fires ... on a BI-rate change ... day", singular).

This is not a threshold and has no constant in `engine/triggers/thresholds.py` to tune -- the
comparison is an exact `!=`, with no slack. A controlled measurement (`_load_macro` unmodified,
default thresholds) proved this bug alone imposes a **hard structural ceiling of ~44.4%** on
the quiet-day rate: with every legitimately tunable rule (`T_MOVE`, `T_GAP`, `T_VOLUME`,
`T_RSI`, `T_MA_CROSS`) suppressed to zero fires, 140 of 252 dates would still carry an unmuted
fire from `T_MACRO`/`T_CA`/other non-tunable rules alone, capping the achievable rate at
`(252-140)/252 = 44.44%` -- structurally below 80% regardless of any constant in
`thresholds.py`. No combination of the constants this plan is authorized to tune could have
cleared the gate; per Rule 1 ("code doesn't work as intended") and Rule 3 ("something prevents
completing the current task"), the bug was fixed in `engine/triggers/engine.py::_load_macro`
(and its `MacroSnapshot.prev_bi_rate` docstring in `engine/triggers/context.py`), not worked
around with more aggressive thresholds. Fixing it alone (no threshold change) raised the
quiet-day rate from 22.62% to 50.40% and raised the ceiling (same suppression test) to 81.35%
(47 of 252 dates left structurally blocked) -- see the `## Changes` table's first row for the
measured evidence.

Existing test coverage for `t_macro`'s rule logic (`engine/tests/test_trigger_rules.py`)
constructs `MacroSnapshot` by hand and was unaffected -- the bug lived entirely in
`_load_macro`'s DB-loading query, which had no prior unit or integration coverage of its own
(confirmed: no test in `engine/tests/` referenced `_load_macro` before this plan).
`engine/tests/test_trigger_engine.py`'s full integration suite (10 tests,
`--run-integration`) and `engine/tests/test_trigger_rules.py`/`test_trigger_schema.py` (99
tests) all still pass unmodified after the fix.

## Changes

Each row is measured in isolation on top of every row above it (cumulative), against the same
252-date fixture window, so "fires removed" and the quiet-day rate step are both directly
attributable to that one change alone.

| Constant | Before | After | Observation that motivated it | Fires removed | Quiet-day rate after this step |
|---|---|---|---|---|---|
| `engine/triggers/engine.py::_load_macro`'s `prev_bi_rate` query (not a `thresholds.py` constant -- see above) | compared against the observation immediately before the current one's own `ts` | compared against the rate known as of the previous trading day | `T_MACRO` fired 327 times in the first pass, 321 of them `BI_RATE_CHANGE`; a hand-verified trace of the real `macro.json` fixture showed the comparison held `TRUE` for the ~1-2 month window following each of six real rate changes in 2025-07-15..2026-07-31, not just the change day | 306 (`T_MACRO` 327 -> 21) | 50.40% (127/252), up from 22.62% |
| `FLOOR_PERCENTILE` (iteration 1 of 5) | 0.75 | 0.90 | 05-RESEARCH Pattern 1 measured BBCA/CBDK/AMMN's own move-in-IDR/volume percentiles and named P75->P90 the intended first D-04 lever | 18 (`T_MOVE` 73 -> 57, `T_VOLUME` 19 -> 17) | 53.57% (135/252) |
| `MOVE_SIGMA_MULTIPLE` (iteration 2 of 5) | 1.5 | 2.0 | `T_MOVE` was still the largest tunable contributor at 57 fires after the floor change | 20 (`T_MOVE` 57 -> 37) | 56.75% (143/252) |
| `VOLUME_RATIO_MULTIPLE` (iteration 3 of 5) | 2.5 | 3.0 | `T_VOLUME` still fired 17 times after the floor change | 5 (`T_VOLUME` 17 -> 12) | 57.14% (144/252) |
| `RSI_OVERBOUGHT` / `RSI_OVERSOLD` (iteration 4 of 5) | 70 / 30 | 75 / 25 | `T_RSI` was the largest remaining tunable contributor at 65 fires; 75/25 is still a recognised (coarser) RSI convention | 45 (`T_RSI` 65 -> 20) | 66.67% (168/252) |
| `GAP_THRESHOLD_PCT` (iteration 5 of 5, the loop's 5-pass cap) | 3 | 5 | `T_GAP` was the largest remaining tunable contributor at 22 fires; 05-RESEARCH Pattern 1 measured CBDK's average daily move at ~3%, so a 3% gap threshold sat close to CBDK's typical range rather than an unusual one | 13 (`T_GAP` 22 -> 9) | **68.25% (172/252), the final measured state** |
| `MACRO_FX_MOVE_PCT` | 2 | 2 (unchanged) | Examined per the lever ordering but NOT implicated: after the `_load_macro` fix, only 6 of `T_MACRO`'s 21 fires involved the FX side at all (3 `FX_MOVE`, 3 `BOTH`) -- the report does not implicate this constant | 0 (left at blueprint 7.2) | n/a (no change) |

The 5-iteration cap (D-04's own stopping rule) was reached at `GAP_THRESHOLD_PCT`. The loop
STOPPED there per the plan's own instruction ("if five passes do not clear it, STOP, leave the
constants at their best measured state") rather than continuing to loosen additional
blueprint-sourced constants for a gate that a direct measurement (below) shows cannot be
cleared through `thresholds.py` alone at the current data volume.

**No mute was used to move the rate.** `git diff --stat policy/muted_triggers.yml` shows no
change -- a mute is a per-ticker operator decision with an expiry, and using one to pass a
global calibration gate would make the gate meaningless and would silently expire out from
under the recorded number.

## Rules that contributed nothing, and why

- **`T_COMMODITY`** -- UNEVALUABLE on every one of the 756 (date, ticker) pairs (D-12): no
  commodity price series is ingested in Phase 5, so this rule has never had a chance to fire.
- **`T_ZONE_IN` / `T_STOP` / `T_TARGET`** (the Level-class rules) -- NOT_APPLICABLE throughout:
  all three real positions carry `buy_zone: null`, `stop: null`, `targets: []`
  (01-CONTEXT.md D-06). `T_STOP` is also ALWAYS ESCALATING, so its permanent NOT_APPLICABLE
  state means the escalation hard rule is never actually exercised by this replay.
- **`T_STALE`** -- QUIET throughout, purely as an artefact of the backward projection (D-03):
  `days_since_review` is negative on every historical evaluation date, so the rule can
  structurally never fire in this replay regardless of the real 90-day threshold.
- **`T_FILING`** -- QUIET throughout: no undated filings and no new dated filings landed on a
  window day in this fixture set.
- **`T_VALUE_DRY` / `T_FLAG` / `T_AUTO_REJECT`** (the other three always-escalating rules) --
  0 fires each. None of the four always-escalating rules fired at all in this window, meaning
  the escalation hard rule (bypasses suppression by design) has **no coverage at all** in this
  replay as currently constituted -- a real gap, not a strength, and worth a targeted synthetic
  check outside this plan's scope.

The 80% figure would read differently -- almost certainly lower on the numerator side, since
these rules are contributing neither fires nor genuine "checked, found nothing" quiet signal --
if any of these rules had a real subject to test. This is a known limit of the measurement, not
a defect in it.

## What would invalidate this calibration

- A real position gaining `buy_zone`/`stop`/`targets` values -- the Level-class rules would
  start actually being exercised (currently permanently NOT_APPLICABLE) and could materially
  change the rate in either direction.
- Commodity series ingestion (DATA-15) landing -- `T_COMMODITY` would move from permanently
  UNEVALUABLE to a real evaluated rule.
- The book growing past three positions -- both the per-rule fire counts and `T_MACRO`'s
  portfolio-wide multiplier scale with holding count.
- A fixture recapture that moves the window -- a different set of RDG meeting dates or FX
  moves inside the window changes `T_MACRO`'s fire count materially, as this calibration's own
  central finding demonstrates.
- Any future change to `engine/triggers/engine.py::_load_macro`'s day-over-day comparison
  logic without a corresponding replay re-run -- this calibration's baseline assumes the D-04
  fix described above stays in place exactly as committed.

## Full report

```
SYNTHETIC BACKTEST -- today's position levels (buy_zone/stop/targets/conviction/last_reviewed) held constant across the whole window. This is NOT a record of the system's actual past behavior on these calendar days.

ruleset_ver: 1.1.0
window: 2025-07-15 .. 2026-07-31
quiet-day rate: 68.25% (172 quiet / 252 evaluated dates)

Per-rule breakdown (fired / muted / unevaluable / not_applicable):
  T_MOVE: 37 / 0 / 180 / 0
  T_GAP: 9 / 0 / 3 / 0
  T_VOLUME: 12 / 0 / 180 / 0
  T_VALUE_DRY: 0 / 0 / 0 / 0 (ALWAYS ESCALATES)
  T_ZONE_IN: 0 / 0 / 0 / 756
  T_STOP: 0 / 0 / 0 / 756 (ALWAYS ESCALATES)
  T_TARGET: 0 / 0 / 0 / 756
  T_MA_CROSS: 3 / 0 / 90 / 0
  T_RSI: 20 / 0 / 0 / 0
  T_ANNOUNCE: 16 / 0 / 0 / 0
  T_FILING: 0 / 0 / 0 / 0
  T_CA: 36 / 0 / 3 / 0
  T_FLAG: 0 / 0 / 3 / 0 (ALWAYS ESCALATES)
  T_MACRO: 21 / 0 / 3 / 0
  T_COMMODITY: 0 / 0 / 756 / 0
  T_STALE: 0 / 0 / 0 / 0
  T_AUTO_REJECT: 0 / 0 / 0 / 0 (ALWAYS ESCALATES)

Fired by ticker (unmuted):
  BBCA: 57
  BBRI: 40
  CBDK: 57

Always-escalating fires (TRIG-03):
  T_AUTO_REJECT: 0
  T_FLAG: 0
  T_STOP: 0
  T_VALUE_DRY: 0

Busiest dates (top 10 by trigger_count):
  2026-01-28: 8
  2026-06-09: 8
  2026-06-08: 5
  2026-06-17: 5
  2025-11-28: 4
  2025-12-01: 4
  2026-03-13: 4
  2025-07-16: 3
  2025-08-20: 3
  2025-09-17: 3
```

## Note on `engine/tests/test_trigger_replay.py`'s gate marker

The plan's action text instructs removing the `xfail` marker unconditionally once the D-04 loop
completes. Because the measured rate above (68.25%) is still below the 80% floor even after
fixing the blocking `_load_macro` bug and exhausting the 5-iteration tuning cap, removing the
marker would turn `test_trigger_replay_quiet_day_rate` red in CI on a number this record has
already shown cannot be pushed past 80% through any `thresholds.py` constant at the current
data volume (three positions, no commodity data, no Level-class subjects -- see
`## Rules that contributed nothing, and why`). The marker was kept (`strict=True` unchanged),
with its `reason=` and the module docstring's summarized numbers updated to this plan's final
report, rather than either (a) forcing the test green through further indefensible threshold
loosening with no real detection value, or (b) landing a red gate in CI. This is the same
"an honest failure is a finding" contingency the plan's own action text designs for; plan
05-12's operator checkpoint is where it is to be resolved, per that same text.

## Operator sign-off

- **Date:** 2026-08-20
- **Decision:** `approved` — no changes requested
- **`TRIGGER_RULESET_VER` in force:** 1.1.0
- **Quiet-day rate:** 68.25% (172 quiet / 252 evaluated dates)
- **Verification note:** Docker was unavailable in the environment this checkpoint ran in, so the
  live-DB steps in the plan's `<how-to-verify>` (dry-run engine calls, `test_trigger_replay.py
  --run-integration`) could not be executed at sign-off time. `uv run python -m
  engine.checks.ruleset_lock` and `uv run python -m engine.checks.validate_positions` both exited
  0. `uv run pytest -q` passes (one pre-existing, environment-local failure in
  `test_settings.py::test_postgres_and_raw_data_settings_default_safely`, caused by a real
  `IDX_POSTGRES_DSN` in the operator's local `.env` — unrelated to Phase 5). This sign-off is based
  on the committed calibration record above, not a fresh live-DB run.

**The three judgement calls:**

1. **`FLOOR_PERCENTILE` = 0.90** (`engine/triggers/thresholds.py`) — accepted as calibrated. Measured
   absolute daily move at this value: CBDK P25/50/75/90 = 50/100/224/450 IDR; BBCA = 25/75/150/225
   IDR.
2. **`deepening_tolerance_pp` = 5.0** (`policy/grandfathered_breaches.yml`) — accepted as calibrated.
   BBRI may drift 5.0 percentage points above its recorded 42.2% breach before RISK-04 escalates the
   grandfathered WARN to a BLOCK.
3. **Inactive rules today** (`T_COMMODITY` — no commodity series ingested, DATA-15 backlog;
   `T_ZONE_IN`/`T_STOP`/`T_TARGET` — NOT_APPLICABLE, no `buy_zone`/`stop`/`targets` set on
   BBCA/BBRI/CBDK) — accepted as shipping dormant into Phases 6-7. No position levels were set as
   part of this sign-off.

**On the 68.25% rate being below the TRIG-06 80% floor:** acknowledged and accepted. Per this
document's own finding, 80% could not be reached through any `thresholds.py` constant at the
current data volume (3 positions, no commodity data, no Level-class subjects). The gate stays an
honest `xfail(strict=True)` rather than forced green. This does not block Phases 6-7 (the
deterministic daily brief). It does block Phase 9 (LLM tier) per STATE.md's TRIG-06 gate rule,
until revisited — expected triggers for revisiting: a position gaining `buy_zone`/`stop`/`targets`
values, commodity data landing (DATA-15), or the book growing past three positions.

## Phase 10 Operator Re-Sign-off

- **Date:** 2026-09-02
- **Decision:** `accept-as-is` — no recalibration attempted. The 68.25% quiet-day rate stands as
  measured, and Phase 9, already built and run on it, is allowed to stand with it.
- **`TRIGGER_RULESET_VER` in force:** 1.1.0 (unchanged)
- **Quiet-day rate:** 68.25% (172 quiet / 252 evaluated dates) — unchanged. No replay was re-run,
  no fixture recaptured, no `engine/triggers/thresholds.py` constant touched, and
  `engine/tests/test_trigger_replay.py::test_trigger_replay_quiet_day_rate` remains
  `xfail(strict=True)` exactly as this document left it.

**Why no recalibration was attempted.** All three of this document's own
`## What would invalidate this calibration` triggers were checked on 2026-09-02 and none has
fired. `positions/BBCA.md`, `positions/BBRI.md` and `positions/CBDK.md` still carry
`buy_zone: null`, `stop: null`, `targets: []`, so the Level-class rules
(`T_ZONE_IN`/`T_STOP`/`T_TARGET`) are still permanently NOT_APPLICABLE. `DATA-15` (commodity
series ingestion) is still `Pending` in `.planning/REQUIREMENTS.md`, so `T_COMMODITY` is still
permanently UNEVALUABLE. The book is still three holdings. The one remaining untested lever —
recapturing the replay fixture window to include Aug–Sep 2026 data — was considered and
declined: it is as likely to pull in another BI-rate-change window as to drop one, and this
record has already measured the structural ceiling at 81.35% with every tunable rule suppressed
to zero fires. A fixture reshuffle is not a path to 80%; it is only a different number.

**On the Phase 9 sequencing bypass.** This belongs on the record plainly. The 2026-08-20 sign-off
above says, in its own words, that the sub-80% rate "does block Phase 9 (LLM tier) per STATE.md's
TRIG-06 gate rule, until revisited." Phase 9 was then built and run for real on 2026-08-25/26 —
see `.planning/phases/09-analysis-pipeline/09-SIGNOFF.md` (operator-accepted end-to-end run,
executed 2026-08-26) and `.planning/phases/09-analysis-pipeline/09-VERIFICATION.md` (status:
passed, verified 2026-08-26) — with no recalibration, no fresh replay, and no waiver recorded
against this specific gate in between. The gate was not cleared and it was not consciously waived
at the time; it was passed over, and `.planning/v1.0-MILESTONE-AUDIT.md` is what caught it. This
section is the retroactive, explicit operator decision to let that stand: Phase 9's work is
accepted as built, on a quiet-day rate of 68.25%, with the shortfall understood and not
corrected. It is not a forward-looking note about future phases, and it does not claim the
sequencing was fine at the time — it says the sequencing skipped a gate, and that the operator,
shown this on 2026-09-02, chose to accept the outcome rather than unwind or recalibrate it.

**What would reopen this.** Unchanged from `## What would invalidate this calibration` above: a
real position gaining `buy_zone`/`stop`/`targets` values, DATA-15 landing, or the book growing
past three positions. Any of those is a reason to recapture the fixture and re-run the replay.
None of them had happened as of 2026-09-02.
