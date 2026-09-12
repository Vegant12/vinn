# Roadmap: IDX Research System

## Milestones

- ✅ **v1.0 MVP** — Phases 1-12 + backlog Phase 999.1 (shipped 2026-09-12). Full detail archived in [.planning/milestones/v1.0-ROADMAP.md](milestones/v1.0-ROADMAP.md).

## Phases

<details>
<summary>✅ v1.0 MVP (Phases 1-12, 999.1) — SHIPPED 2026-09-12</summary>

- [x] Phase 1: Governance, Policy & Thesis Foundation (11/11 plans) — completed 2026-08-10
- [x] Phase 2: IDX Access & Host Foundation (7/7 plans) — completed 2026-08-11
- [x] Phase 3: Market Data Ingestion (15/15 plans) — completed 2026-08-19
- [x] Phase 4: Adjusted Series, Indicators & Grading Primitives (7/7 plans) — completed 2026-08-20
- [x] Phase 5: Trigger & Risk Engine (12/12 plans) — completed 2026-08-21
- [x] Phase 6: Daily Brief & Ledger Automation (13/13 plans) — completed 2026-08-22
- [x] Phase 7: Scheduling, Delivery & Operations (6/6 plans) — completed 2026-08-25
- [x] Phase 8: MCP Services (idx-data, idx-journal) (10/10 plans) — completed 2026-08-25
- [x] Phase 9: Analysis Pipeline (14/14 plans) — completed 2026-08-26
- [x] Phase 999.1: Fundamental Ratio Computation (NIM, CASA, credit cost, net gearing) (7/7 plans, backlog) — completed 2026-08-27
- [x] Phase 10: Trigger Calibration & Phase 9 Gate Resolution (GAP CLOSURE) (3/3 plans) — completed 2026-09-02
- [x] Phase 11: Schedule the Data & Compute Pipeline (GAP CLOSURE) (4/4 plans) — completed 2026-09-10
- [x] Phase 12: Ledger Write Safety & Grading Fix (GAP CLOSURE) (4/4 plans) — completed 2026-09-11

**Milestone re-audit (2026-09-12):** confirmed all three defects the original 2026-09-02 audit found (TRIG-06 gate, unscheduled ETL/compute layer, unlocked ledger write) are genuinely closed by Phases 10-12. Known, accepted limitations carried into the next milestone: Phases 4/5 never got a formal VERIFICATION.md (process gap, strong secondary evidence); DELIV-02/03 (quiet-day push, action-day deep-link) await a real quiet trading day and a human visual confirmation respectively. See `.planning/v1.0-MILESTONE-AUDIT.md` and `.planning/PROJECT.md`'s Current State / Next Milestone Goals sections.

</details>

---

*Roadmap created: 2026-08-05*
*v1.0 milestone closed 2026-09-12 — see [.planning/milestones/v1.0-ROADMAP.md](milestones/v1.0-ROADMAP.md) for full phase-by-phase detail, success criteria, and evolution notes. Next milestone starts with `/gsd-new-milestone`.*
