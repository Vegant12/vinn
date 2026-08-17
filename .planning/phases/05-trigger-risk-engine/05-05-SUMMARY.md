---
phase: 05-trigger-risk-engine
plan: 05
subsystem: triggers
tags: [pydantic, decimal, trigger-rules, four-state-result, registry]

# Dependency graph
requires:
  - phase: 05-trigger-risk-engine
    provides: "plan 05-04's TickerFacts/RuleResult contract (engine/triggers/context.py), EVIDENCE_KEYS/evidence_payload (engine/triggers/evidence.py), and the first nine rule functions (engine/triggers/rules.py)"
provides:
  - "engine/triggers/rules.py: the remaining eight rule functions (t_announce, t_filing, t_ca, t_flag, t_macro, t_commodity, t_stale, t_auto_reject) plus the ALL_RULES registry enumerating all seventeen against TRIGGER_IDS"
  - "engine/triggers/context.py: TickerFacts.undated_filings/announcements_below_retention, FlagsSnapshot.auto_rejection_regime"
  - "engine/triggers/evidence.py: the eight remaining EVIDENCE_KEYS entries, plus dict/Mapping support in evidence_payload's JSON-safe coercion"
affects: [05-06-trigger-orchestrator, 05-09-calibration-report, 05-10-hand-tuning-loop]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "UNEVALUABLE for a provable data-retention/lookahead gap (T_ANNOUNCE below RETENTION_FLOOR, T_CA with no upcoming_trading_days, T_COMMODITY unconditionally) vs. QUIET for a genuinely-checked negative (T_STALE with a negative days_since_review) -- the same UNEVALUABLE/QUIET distinction plan 05-04 established, extended to data-gap and calendar-gap cases"
    - "A permanent 'data unavailable' stub rule (t_commodity, D-12) that always returns UNEVALUABLE and is asserted, by test, to never return QUIET or FIRED for any input shape"
    - "Registry pattern: ALL_RULES: Mapping[TriggerId, Callable[[TickerFacts], RuleResult]] as the single call surface the orchestrator (05-06) and the TRIG-03 always-escalating check both use, instead of enumerating rule functions by name anywhere else"

key-files:
  created: []
  modified:
    - engine/triggers/context.py
    - engine/triggers/evidence.py
    - engine/triggers/rules.py
    - engine/tests/test_trigger_rules.py

key-decisions:
  - "FlagsSnapshot gained an auto_rejection_regime field (defaulting to None) that plan 05-04's dataclass did not carry -- T_AUTO_REJECT's declared evidence contract requires it for the audit trail, and no existing field could stand in for it."
  - "evidence_payload's _coerce() gained Mapping/dict support -- T_FLAG's before/after evidence keys are dicts restricted to the changed fields, and the plan 05-04 coercion function only handled scalars, Decimal/date, and tuple/list."
  - "t_ca evaluates the same-day ('new_action') condition before checking whether upcoming_trading_days is empty, so a corporate action happening today still fires even when the calendar oracle could not resolve the forward lookahead window -- UNEVALUABLE is reserved for the case where there is no same-day action AND the lookahead is unresolved."
  - "Two docstring/comment mentions of the auto-rejection classifier's module path were reworded to avoid the literal substring the task's own acceptance grep treats as evidence of an import (`engine.etl.auto_rejection` matches as a regex against slash-separated paths too, since '.' is a wildcard) -- same class of grep/prose collision documented in 05-04's SUMMARY for `ohlcv.close`."

patterns-established:
  - "t_commodity's docstring is the canonical place documenting D-12's rationale (05-RESEARCH.md Pitfall 3): a rule that has never had a chance to fire must never read as quiet, because a data gap that manufactures a quiet day is worse than an admitted gap."

requirements-completed: [TRIG-01, TRIG-02, TRIG-03]

# Metrics
duration: ~55min
completed: 2026-08-17
---

# Phase 5 Plan 5: The Remaining Eight Trigger Rules and the ALL_RULES Registry Summary

**Completes all seventeen blueprint 7.2 trigger rules (T_ANNOUNCE, T_FILING, T_CA, T_FLAG, T_MACRO, T_COMMODITY, T_STALE, T_AUTO_REJECT) behind one `ALL_RULES` registry, with T_COMMODITY shipping as a permanent, test-proven "never fires" stub (D-12) and T_AUTO_REJECT proven distinct from T_MOVE on the same synthetic limit-up bar**

## Performance

- **Duration:** ~55 min
- **Started:** 2026-08-17T13:00Z (approx)
- **Completed:** 2026-08-17T13:40Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- `engine/triggers/rules.py` now defines all seventeen rule functions (`grep -c "^def t_"` returns 17) and the `ALL_RULES: Mapping[TriggerId, Callable[[TickerFacts], RuleResult]]` registry, whose key set exactly equals `engine.schema.trigger.TRIGGER_IDS`.
- `T_ANNOUNCE`/`T_FILING` distinguish a provable data-retention/undated-filing gap (`UNEVALUABLE`) from a genuinely quiet day with no new events (`QUIET`); `T_CA` fires with `reason="new_action"` or `reason="ex_date_upcoming"` and reserves `UNEVALUABLE` for an unresolved lookahead window with no same-day action.
- `T_MACRO` is documented and tested as portfolio-wide (it reads only `facts.macro`, which the orchestrator populates identically for every holding), fires on a BI-rate change, a >2% five-day USD/IDR move, or both (`trigger="BOTH"`).
- `T_STALE` fires past 90 calendar days since `last_reviewed` and is proven `QUIET` (not an error) for the negative `days_since_review` the D-03 replay's backward-projected review date produces.
- `T_FLAG` (always-escalates) compares exactly five ticker-property fields (`uma`, `suspended`, `special_notation` as sorted tuples, `full_call_auction`, `listing_board`) and is proven `QUIET` when only `limit_hit` differs and when `special_notation` differs only in order — the explicit proof it never shadows `T_AUTO_REJECT`.
- `T_COMMODITY` (D-12) is an unconditional `UNEVALUABLE` stub, proven across five distinct `TickerFacts` shapes to never return `QUIET` or `FIRED`, with a `TODO(DATA-15)` marker naming what real ingestion would need.
- `T_AUTO_REJECT` (TRIG-02, always-escalates) reads the already-computed `ticker_flags.limit_hit` without importing the auto-rejection classifier module, and is proven to fire alongside `T_MOVE` on the same synthetic limit-up bar — TRIG-02's "distinct from a large-move trigger" requirement.
- 30 new tests added (54 → 84 total in `test_trigger_rules.py`), all offline, all green; `uv run ruff check engine/` and `uv run mypy engine/` both clean.

## Task Commits

Each task was committed atomically:

1. **Task 1: The corporate, macro and hygiene rules — T_ANNOUNCE, T_FILING, T_CA, T_MACRO, T_STALE** - `60108bf` (feat)
2. **Task 2: T_FLAG, T_COMMODITY (D-12 stub), T_AUTO_REJECT (TRIG-02), and the ALL_RULES registry** - `21341ec` (feat)

_This SUMMARY commit is added separately by the executor per worktree convention._

## Files Created/Modified
- `engine/triggers/context.py` - added `TickerFacts.undated_filings`/`announcements_below_retention` and `FlagsSnapshot.auto_rejection_regime`
- `engine/triggers/evidence.py` - eight new `EVIDENCE_KEYS` entries; `_coerce()` extended to handle `Mapping`/`dict` values (needed by T_FLAG's `before`/`after`)
- `engine/triggers/rules.py` - `t_announce`, `t_filing`, `t_ca`, `t_macro`, `t_stale`, `t_flag`, `t_commodity`, `t_auto_reject`, and `ALL_RULES`
- `engine/tests/test_trigger_rules.py` - 30 new tests: per-rule unit tests for all eight new rules, plus registry-level tests (`test_all_rules_registry_is_complete`, `test_every_rule_returns_a_ruleresult`, `test_always_escalates_denormalized_all_seventeen`, `test_every_fired_result_carries_evidence` parametrized over all 16 fireable trigger IDs)

## Decisions Made
- `FlagsSnapshot` (plan 05-04) had no field for `auto_rejection_regime`, but `T_AUTO_REJECT`'s declared evidence contract requires it as an audit-trail value. Added `auto_rejection_regime: str | None = None` to the dataclass, mirroring `engine/etl/ticker_flags.py`'s own column and its "NULL unless operator-confirmed" discipline, rather than inventing a workaround or dropping the evidence key.
- `evidence_payload`'s JSON-safe coercer (plan 05-04) only handled `Decimal`/`date`/`tuple`/`list`/scalars — no `dict` support. `T_FLAG`'s `before`/`after` evidence keys are dicts by the plan's own spec, so `_coerce()` was extended to recurse over `Mapping` values. Without this, every `T_FLAG` `FIRED` result would raise `TypeError` at evidence-payload construction.
- `t_ca` evaluates the same-day (`"new_action"`) condition first, independent of whether `upcoming_trading_days` resolved — a corporate action happening today is evaluable regardless of the lookahead window's state. `UNEVALUABLE` is reserved for "no same-day action AND the lookahead window itself is empty."

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] `FlagsSnapshot` had no field for `T_AUTO_REJECT`'s `auto_rejection_regime` evidence key**
- **Found during:** Task 2 (`t_auto_reject`)
- **Issue:** The plan's evidence spec for `T_AUTO_REJECT` includes `auto_rejection_regime`, but plan 05-04's `FlagsSnapshot` dataclass (which the plan's own interface excerpt referenced without listing its full field set) does not carry that field.
- **Fix:** Added `auto_rejection_regime: str | None = None` to `FlagsSnapshot` in `engine/triggers/context.py`, with a docstring comment cross-referencing why it is excluded from `t_flag`'s comparison (a policy-lookup id, not a ticker property).
- **Files modified:** engine/triggers/context.py
- **Verification:** `uv run mypy engine/` and `uv run pytest engine/tests/test_trigger_rules.py -q` both green; `t_auto_reject`'s evidence payload matches `EVIDENCE_KEYS["T_AUTO_REJECT"]` exactly (asserted by `test_every_fired_result_carries_evidence`).
- **Committed in:** 21341ec (Task 2 commit)

**2. [Rule 1 - Bug] `evidence_payload`'s coercer raised `TypeError` on `T_FLAG`'s dict-valued evidence keys**
- **Found during:** Task 2 (`t_flag`)
- **Issue:** `_coerce()` in `engine/triggers/evidence.py` (plan 05-04) had no branch for `dict`/`Mapping`, so any call to `evidence_payload("T_FLAG", ..., before={...}, after={...})` would raise `TypeError: cannot coerce value of type <class 'dict'>`, making it impossible for `T_FLAG` ever to fire.
- **Fix:** Added a `Mapping` branch to `_coerce()` that recurses over dict values, applying the same `Decimal`/`date`/`tuple` coercion one level deep.
- **Files modified:** engine/triggers/evidence.py
- **Verification:** `test_t_flag_fires_on_field_change` (parametrized over all five compared fields) constructs a real `FIRED` result and asserts the evidence key set matches; `uv run pytest engine/tests/test_trigger_rules.py -q` green.
- **Committed in:** 21341ec (Task 2 commit)

**3. [Rule 3 - Blocking] The plan's own acceptance grep for "must not import the auto-rejection classifier" false-positived on explanatory prose**
- **Found during:** Task 2 (`t_auto_reject`)
- **Issue:** `grep -q "from engine.etl.auto_rejection import\|engine.etl.auto_rejection" engine/triggers/rules.py` is required to exit non-zero (no match), but the module and function docstrings named the exact dotted-and-slashed module path in prose explaining what NOT to import — and since `.` is a regex wildcard, `engine/etl/auto_rejection.py` (slashes) also matches the literal pattern `engine.etl.auto_rejection`. Same class of collision documented in plan 05-04's SUMMARY for the `ohlcv.close` grep.
- **Fix:** Reworded both docstring mentions to "the ETL layer's auto-rejection `classify_limit_hit` classifier" — same meaning, no longer matches the literal grep pattern.
- **Files modified:** engine/triggers/rules.py
- **Verification:** `grep -q "from engine.etl.auto_rejection import\|engine.etl.auto_rejection" engine/triggers/rules.py` now exits 1 (no match); `grep -n "^import\|^from" engine/triggers/rules.py` confirms no actual import of that module.
- **Committed in:** 21341ec (Task 2 commit)

---

**Total deviations:** 3 auto-fixed (1 missing critical, 1 bug, 1 blocking/grep-prose collision)
**Impact on plan:** All three are necessary corrections to fulfil the plan's own stated evidence contracts and acceptance criteria — no scope creep, no design changes beyond what T_FLAG/T_AUTO_REJECT already required.

## Issues Encountered
- `uv run pytest -q` (full suite) reports a pre-existing, unrelated `syrupy` "1 snapshot failed. 8 snapshots passed." summary line from `engine/tests/test_indicators.py`, already logged in `.planning/phases/05-trigger-risk-engine/deferred-items.md` under plans 05-02/05-03 as a reporting quirk that does not fail any individual test or the overall run (`exit 0`). Reconfirmed here as unrelated to this plan's files; not re-logged.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- `engine/triggers/rules.py::ALL_RULES` is the single registry plan 05-06's orchestrator needs to iterate; every rule function is a pure `(TickerFacts) -> RuleResult` call with no I/O.
- `engine/triggers/context.py::TickerFacts` now carries every field plan 05-06 must populate, including `undated_filings`, `announcements_below_retention`, and `FlagsSnapshot.auto_rejection_regime`.
- `EVIDENCE_KEYS` in `engine/triggers/evidence.py` is complete for all 17 trigger IDs (16 fireable + `T_COMMODITY`'s empty tuple).
- No blockers identified for downstream plans in this wave.

## Self-Check: PASSED

All 4 modified files verified present on disk with the expected content. Both task commits (`60108bf`, `21341ec`) verified present in `git log --oneline`.

---
*Phase: 05-trigger-risk-engine*
*Completed: 2026-08-17*
