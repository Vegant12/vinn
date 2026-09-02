# Phase 10: Trigger Calibration & Phase 9 Gate Resolution (GAP CLOSURE) - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-09-02
**Phase:** 10-trigger-calibration-phase9-gate-resolution
**Areas discussed:** Recalibrate vs accept-as-is, Sign-off mechanics, STATE.md blockers scope, Recalibration attempt scope

---

## Grounding done before any question was asked

- `positions/BBCA.md`, `positions/BBRI.md`, `positions/CBDK.md` — confirmed `buy_zone`/`stop`/`targets` still null/empty.
- `.planning/REQUIREMENTS.md` — confirmed `DATA-15` still `Pending`.
- `engine/tests/fixtures/trigger_replay/macro.json` — confirmed the replay fixture is a committed, static file; re-running against it unmodified reproduces 68.25% exactly.
- `.planning/STATE.md` — confirmed the blockers section is stale (still says "Nothing is provisioned" despite Phases 3/7/8/9 being built).

This grounding was presented to the user before the gray-area selection so the options below reflect actual current state, not assumptions.

---

## Gray area selection

| Option | Description | Selected |
|--------|-------------|----------|
| Recalibrate vs accept-as-is | The central call: attempt a fixture-window recapture, or accept 68.25% and sign off | ✓ |
| Sign-off mechanics | Where/how the decision gets recorded | ✓ |
| STATE.md blockers scope | Narrow fix vs broader freshness pass | ✓ |
| Recalibration attempt scope | Where a recapture would live if attempted | ✓ |

**User's choice:** All four areas selected for discussion.

---

## Recalibrate vs accept-as-is

| Option | Description | Selected |
|--------|-------------|----------|
| Accept as-is now (recommended) | Dated sign-off on 68.25%; matches 05-CALIBRATION.md's own finding that 80% is mathematically unreachable at current data volume | ✓ |
| Attempt fixture recapture first | Recapture the replay window to include Aug–Sep 2026 data before deciding; costs a real IDX data pull + replay re-run | |

**User's choice:** Accept as-is now.
**Notes:** No follow-up requested — decision was clear and self-contained. Resolves "Recalibration attempt scope" as moot (no recalibration attempted).

---

## Sign-off mechanics

### Where should the new dated sign-off be recorded?

| Option | Description | Selected |
|--------|-------------|----------|
| Append to 05-CALIBRATION.md (recommended) | New `## Phase 10 Operator Re-Sign-off` section after the existing sign-off section, same file | ✓ |
| New file in Phase 10's directory | e.g. `10-SIGNOFF.md`, cross-referenced from both | |

**User's choice:** Append to 05-CALIBRATION.md.

### What should the new sign-off explicitly say about the Phase 9 sequencing problem?

| Option | Description | Selected |
|--------|-------------|----------|
| Acknowledge the bypass directly (recommended) | State plainly that Phase 9 was built/run without a fresh waiver, and this sign-off is the retroactive explicit decision to let that stand | ✓ |
| Forward-looking only | Record the decision without re-litigating that Phase 9 was already built ahead of a clean sign-off | |

**User's choice:** Acknowledge the bypass directly.

---

## STATE.md blockers scope

| Option | Description | Selected |
|--------|-------------|----------|
| TRIG-06 line only (recommended) | Update just the TRIG-06 blocker line; other stale lines out of scope | ✓ |
| Full blockers-section freshness pass | Also correct provisioning status, Spike 1/2/3, IND-05 gate status while in there | |

**User's choice:** TRIG-06 line only.

---

## Recalibration attempt scope

**Status:** Moot — not discussed further, since "Recalibrate vs accept-as-is" resolved to accept-as-is (no recalibration attempted).

---

## Claude's Discretion

- Exact prose wording of the new 05-CALIBRATION.md section and the STATE.md line update.
- Whether the plan is 1 plan (operator-checkpoint-only) or 2 — leaning 1 plan given no recalibration is attempted.
- How the plan's verification step confirms the sign-off and STATE.md edits landed correctly.

## Deferred Ideas

- Fixture-window recapture (recalibration attempt) — declined for this phase, worth revisiting if a real invalidation trigger fires (position gains levels, DATA-15 lands, book grows past 3 positions).
- Full STATE.md blockers-section freshness pass — explicitly out of scope for Phase 10.
