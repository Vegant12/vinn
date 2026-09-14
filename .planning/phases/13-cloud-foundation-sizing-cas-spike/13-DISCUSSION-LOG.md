# Phase 13: Cloud Foundation — Sizing & CAS Spike - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-09-14
**Phase:** 13-cloud-foundation-sizing-cas-spike
**Areas discussed:** Neon account & region

---

## Gray Areas Presented

| Area | Description | Selected for discussion |
|------|-------------|--------------------------|
| WAN-write budget | SUMMARY.md-named open decision: acceptable wall-clock ceiling for Mac ETL/engine writes over the network | ✗ |
| CAS spike rigor | How much effort/timebox for the lost-response and two-writer-race tests before declaring PASS/FAIL | ✗ |
| Neon account & region | New vs existing account, tier choice, region choice | ✓ |
| Cutover execution | Maintenance-window scheduling and rollback plan for the pg_dump/restore cutover | ✗ |

---

## Neon Account & Region

| Question | Option | Description | Selected |
|----------|--------|-------------|----------|
| Existing Neon account? | Start from scratch | No existing account — create one as part of this phase | |
| | I have an account already | Provision a project inside an existing account | ✓ |
| Starting tier? | Free (recommended) | 26 MB baseline is ~5% of Free's 0.5 GB ceiling; upgrade only if it binds | ✓ |
| | Launch from day one | Skip Free, provision PAYG immediately | |
| Region priority? | Match future Cloud Run region (recommended) | Optimize the read path Phase 14 will add, accept higher WAN-write latency from Jakarta now | ✓ |
| | Closest to Jakarta | Optimize the nightly ETL/engine write path | |
| | Decide both regions together now | Lock Cloud Run's region in this phase too | |
| Which specific US region? | us-central1 (Iowa) | Google's most commonly recommended default | |
| | us-west1 (Oregon) | West-coast alternative | |
| | us-east1 (South Carolina) | East-coast alternative | |
| | No strong pick — use Neon's best free-tier default | Let researcher/planner choose based on actual Neon availability | ✓ |

**User's choice:** Existing Neon account; start on Free tier; region should match whichever US region (us-central1/us-east1/us-west1) Cloud Run eventually deploys to in Phase 14, with no personal preference among them — left to Claude's discretion, but the chosen region must be recorded so Phase 14 inherits it rather than re-deciding independently.

**Notes:** None additional.

---

## Claude's Discretion

The operator declined to discuss three other named gray areas, leaving them to research/planning's judgment (informed by the canonical refs in CONTEXT.md):
- WAN-write wall-clock budget (SUMMARY.md open item #10)
- CAS spike rigor/timebox and exact PASS/FAIL trigger
- Cutover maintenance-window scheduling and rollback plan

## Deferred Ideas

None — discussion stayed within phase scope.
