# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v1.0 — MVP

**Shipped:** 2026-09-12
**Phases:** 13 (1-12 + backlog 999.1) | **Plans:** 113 | **Sessions:** many, spanning 2026-08-05 to 2026-09-12

### What Was Built

- A private, CI-governed thesis repository with a prediction ledger that grades itself
- Reachable IDX market data (Cloudflare TLS-fingerprint impersonation) feeding a full 5-year data plane
- Self-computed, golden-tested adjusted series and indicators, gated on a corporate-action replay test
- A calibrated, deterministic trigger/risk engine and a zero-token daily brief that is the true MVP
- Unattended end-to-end scheduling with external dead-man's-switch monitoring
- Two MCP servers (read-only `idx-data`, CAS-guarded `idx-journal`) and an isolated-analyst LLM analysis pipeline with structural (not prompt-level) rating/citation guarantees

### What Worked

- **The "gate, not checklist item" pattern.** Making the corporate-action replay test (IND-05) and the quiet-day calibration rate (TRIG-06) explicit go/no-go gates in the roadmap, rather than line items, meant a real problem (TRIG-06's 68.25% shortfall) was visible and traceable rather than silently waved through.
- **Live evidence over unit tests for operational claims.** Phase 11's OPS-01 and Phase 12's LEDGER-04 were both re-verified against real production runs (a real overnight `launchd` fire, a real grading pass), not just green test suites — this is what let the 2026-09-12 audit distinguish "genuinely fixed" from "claimed fixed" with confidence.
- **Naming a defect plainly instead of softening it.** Phase 10's calibration re-sign-off explicitly named the Phase 9 sequencing bypass rather than burying it; this made the 2026-09-02 audit's finding auditable and the eventual acceptance decision an honest one instead of a rationalization.

### What Was Inefficient

- **Verification steps were sometimes skipped without anyone noticing for weeks.** Phases 4 and 5 shipped without a `VERIFICATION.md` ever running, and this stayed undetected until the 2026-09-02 milestone audit — and was *still* open 10 days later at the 2026-09-12 re-audit. A phase-completion checklist that hard-blocks on a missing VERIFICATION.md (rather than relying on someone noticing) would have caught this immediately.
- **REQUIREMENTS.md's checkbox table drifted from reality repeatedly.** Multiple audits independently rediscovered the same "checkbox says Pending, VERIFICATION.md says done" pattern across different phases. A mechanical sync step (derive the checkbox from the traceability status + VERIFICATION.md evidence, rather than hand-editing both) would remove this recurring cost.
- **Test-suite runs corrupted live production data twice** (Phase 12's `daily_engine.py::main()` lacking `--repo-root` threading). Both incidents were caught and fixed, but the second one happened specifically *while verifying the fix for the first* — a reminder that a regression-sweep command's blast radius needs checking before it's declared safe, not just its assertions.
- **A tool bug in the GSD toolkit itself** (`gsd-tools audit-open` referencing an undefined `output` function) blocked this exact milestone close until fixed inline — worth a quick smoke-test pass over `gsd-tools.cjs` commands least-frequently exercised (audit-open is only called once per milestone).

### Patterns Established

- Gap-closure phases (10, 11, 12) as first-class roadmap phases, not side-fixes — each got its own goal, requirements reassignment, and VERIFICATION.md, making the audit trail as legible as original work.
- Milestone audits get re-run rather than trusted stale: this close explicitly refused to act on a 10-day-old `gaps_found` audit without independently re-verifying whether the underlying defects were actually fixed.
- "Known, accepted limitation" as a distinct milestone-close category from "defect" — DELIV-02/03 and the Phase 4/5 verification gap were carried forward explicitly rather than either blocking the close or being silently dropped.

### Key Lessons

1. A phase cannot be trusted "complete" from its own SUMMARY.md alone — cross-phase integration checking caught three real defects (TRIG-06 sequencing, unscheduled ETL, unlocked ledger write) that no single phase's self-report surfaced, because each required reading two phases together.
2. An audit's `gaps_found` verdict has a shelf life — re-verify against current source before treating an old audit as authoritative for a milestone-close decision, especially when gap-closure phases have shipped since.
3. "Missing verification artifact" and "confirmed defect" are different severities and should be tracked differently — conflating them either overstates risk (blocking a close over paperwork) or understates it (waving through an unverified claim).

### Cost Observations

- Sessions: many, spanning over a month of real calendar time including live production observation windows (Phase 11's 9-day watch, Phase 12's multi-pass verification)
- Notable: the milestone-close process itself (re-audit + archive + PROJECT.md evolution) was deliberately delegated to background subagents for the two most token-heavy passes (requirements cross-reference, integration re-check), keeping the orchestrating session's own context bounded while still getting full-depth, source-level verification rather than a summary-of-summaries.

---

## Cross-Milestone Trends

### Process Evolution

| Milestone | Sessions | Phases | Key Change |
|-----------|----------|--------|------------|
| v1.0 | many | 13 | First milestone — gap-closure phases (10-12) introduced as a first-class pattern after the 2026-09-02 audit |

### Cumulative Quality

| Milestone | Tests | Coverage | Zero-Dep Additions |
|-----------|-------|----------|-------------------|
| v1.0 | 133+ (Phase 12 alone) across the full suite | Not centrally tracked — golden-file + integration tests per phase | — |

### Top Lessons (Verified Across Milestones)

1. Cross-phase integration checking finds defects no single phase's self-verification can — worth running at every milestone boundary, not just when something feels wrong.
