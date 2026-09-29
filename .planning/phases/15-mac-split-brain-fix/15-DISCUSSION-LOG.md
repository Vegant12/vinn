# Phase 15: Mac Split-Brain Fix - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-09-29
**Phase:** 15-mac-split-brain-fix
**Areas discussed:** Push-failure recovery, Scope: Mac-only vs. idx-journal too

---

## Gray Areas Presented

| Area | Description | Selected for discussion |
|---|---|---|
| Push-failure recovery | Roll back local commit vs. leave it and retry push only | ✓ |
| Hard-stop blast radius | Fail the one step vs. abort the whole day's run | |
| Scope: Mac-only vs. idx-journal too | Confirm interim inconsistency between Mac (new discipline) and idx-journal (unchanged) is intentional | ✓ |
| Concurrent-write test design | Real production callers vs. synthetic two-thread harness | |

---

## Push-Failure Recovery

| Option | Description | Selected |
|--------|-------------|----------|
| Roll back the local commit (recommended) | On push failure, `git reset` the commit away entirely; next run re-attempts the whole write from scratch | ✓ |
| Leave commit locally, retry push only | Keep the local commit, retry push next run; local HEAD can be temporarily ahead of origin | |
| Other / describe your own policy | — | |

**User's choice:** Roll back the local commit.
**Notes:** Matches the ROADMAP's literal "leaves the commit un-landed" wording and keeps
Mac local HEAD always equal to what's provably on origin.

---

## Scope: Mac-Only vs. idx-journal Too

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, Mac-only (recommended) | Stick to ROADMAP's scoping; idx-journal's writes.py is Phase 16's job | ✓ |
| Also make idx-journal push-strict now | Apply the same rollback discipline to writes.py in this phase too | |

**User's choice:** Yes, Mac-only.
**Notes:** The interim inconsistency (Mac push-strict, idx-journal push-tolerant) is
accepted as real but low-risk for the one phase between 15 and 16.

---

## Claude's Discretion

- Hard-stop blast radius — whether a CAS/push failure fits the existing `step()`
  per-step-isolation model or something stronger
- Concurrent-write test design — real production callers vs. synthetic harness
- `LocalCloneBackend`'s exact retry/rebuild contract on fast-forward conflict

## Deferred Ideas

None — discussion stayed within phase scope.
