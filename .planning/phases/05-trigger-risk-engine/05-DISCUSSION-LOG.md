# Phase 5: Trigger & Risk Engine - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-17
**Phase:** 5-trigger-risk-engine
**Areas discussed:** Absolute liquidity floors, Calibration methodology (TRIG-06 gate), Output persistence, Trigger mute storage (TRIG-07)

---

## Absolute liquidity floors (TRIG-04)

| Option | Description | Selected |
|--------|-------------|----------|
| Per-ticker, derived from data | Each ticker's floor computed from its own ADTV/volume history | ✓ |
| One universal floor | Single IDR-value and volume floor across all tracked tickers | |
| You decide | Claude picks during implementation | |

**User's choice:** Per-ticker, derived from data.

**Follow-up — derivation method:**

| Option | Description | Selected |
|--------|-------------|----------|
| Percentile of the ticker's own move/volume history | Floor set just below the ticker's typical (median/P25) daily move and volume | ✓ |
| Fixed multiple of adtv20_idr | Floor = adtv20_idr × some fraction | |

**User's choice:** Percentile of the ticker's own move/volume history.
**Notes:** CBDK-vs-BBCA liquidity contrast was the motivating example throughout this area.

---

## Calibration methodology (TRIG-06 gate)

**Question 1 — replay position state:**

| Option | Description | Selected |
|--------|-------------|----------|
| Project today's live levels back | Today's buy_zone/stop/targets/conviction held constant across the whole replay window, honestly labeled synthetic | ✓ |
| Only replay from first_covered forward | Restrict window to days each position has actually existed (~a week) | |
| You decide | Claude picks during planning/research | |

**User's choice:** Project today's live levels back.

**Question 2 — tuning approach on gate miss:**

| Option | Description | Selected |
|--------|-------------|----------|
| One-time manual calibration, hardcoded + documented | Follow IND-05 precedent: inspect, adjust by hand, document rationale, hardcode, CI-gate | ✓ |
| Automated threshold search | Grid-search over multipliers/floors, then review and hardcode | |

**User's choice:** One-time manual calibration, hardcoded + documented (IND-05 precedent).

---

## Output persistence

**Question 1 — persistence mechanism:**

| Option | Description | Selected |
|--------|-------------|----------|
| Typed Postgres tables | New `triggers`/`risk_verdicts` tables, typed columns like `indicators` | ✓ |
| Function output only, no persistence | Pure functions consumed synchronously by Phase 6 | |

**User's choice:** Typed Postgres tables.

**Question 2 — quiet-day record:**

| Option | Description | Selected |
|--------|-------------|----------|
| Always write a run record, even when empty | Distinguishes "ran, found nothing" from "never ran" | ✓ |
| Only write rows when something fires | No row on a quiet day | |

**User's choice:** Always write a run record, even when empty.

---

## Trigger mute storage (TRIG-07)

**Question 1 — storage location:**

| Option | Description | Selected |
|--------|-------------|----------|
| Human-edited policy YAML | e.g. `policy/muted_triggers.yml`, same pattern as `auto_rejection_regimes.yml` | ✓ |
| Postgres table, CLI-managed | `muted_triggers` table with a small CLI | |
| You decide | Claude picks during implementation | |

**User's choice:** Human-edited policy YAML.

**Question 2 — mute granularity:**

| Option | Description | Selected |
|--------|-------------|----------|
| Per specific trigger rule | Mute names ticker AND trigger ID; always-escalating triggers rejected as targets | ✓ |
| Whole-ticker, all mutable triggers at once | Mute names only the ticker | |

**User's choice:** Per specific trigger rule.

---

## Claude's Discretion

- Exact table/column schema for the new `triggers`/`risk_verdicts` tables
- Exact percentile/statistic used to derive per-ticker liquidity floors
- Risk-verdict object shape (PASS/WARN/BLOCK + evidence)
- Correlated-cluster check (RISK-05) implementation detail — spec is fully numeric already

## Deferred Ideas

None raised during this session.
