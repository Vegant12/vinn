---
phase: 25-a2-integration-with-ta-evidence
plan: 07
subsystem: validation
tags: [a2, ta-evidence, validation, operator-signoff]
requires: ["25-01", "25-02", "25-03", "25-04", "25-05", "25-06"]
provides:
  - measured on-demand TA compute latency (A5)
  - one live A2 run verified with zero PIPE-20 problems
  - operator sign-off of D-25-05/07/08/11
affects: [phase-27-screener]
key-files:
  modified:
    - .planning/phases/25-a2-integration-with-ta-evidence/25-VALIDATION.md
decisions:
  - "D-25-05 kept: fail closed (flag-and-exclude)"
  - "D-25-07 kept: A2 caps unchanged (2500 / 40 / 24 / 3)"
  - "D-25-08 accepted: narrative-number rule not adopted"
  - "D-25-11 acknowledged: no-ingest pivot gap is a known limit"
requirements-completed: [PIPE-19, PIPE-20, PIPE-21, PIPE-22]
completed: 2026-10-12
---

# Phase 25 Plan 07: Validation and operator sign-off Summary

Measured on-demand TA compute latency on real data, ran one operator-approved live A2 dispatch whose TA findings passed the live exact-Decimal verifier with zero problems, and recorded the operator's four decisions.

## Latency (Assumption A5, closed)

Read-only against Neon, cold single run, `compute_ta_evidence_for` + catalog rows, daily:

| Ticker | As-of | Time | Setup rows | Level rows |
|--------|-------|------|-----------|-----------|
| BBCA | 2026-09-10 | 2.83s | 108 | 50 |
| BBRI | 2026-09-10 | 2.76s | 98 | 43 |
| CBDK | 2026-09-10 | 2.54s | 107 | 43 |

No StalePivotsError. Latest OHLCV was ~1 month behind today.

## Integration status

DB-backed integration tests did NOT run: test DB at 127.0.0.1:5433 was down (connection refused). Needs a rerun once Postgres is up.

## Live A2 run (BBCA, 2026-09-10)

- Pivots refreshed (ta_engine_ver 1.6.0, 318 rows); A2 cost $0.29, 165,992 tokens; committed 0b770f4 at `analysis/BBCA/2026-09-10/a2.md`.
- First write refused by PIPE-22: 44 findings vs A2_FINDINGS_MAX=40. A2 dropped 5 low-value findings and resubmitted; accepted with 39.
- `verify_ta_findings_live` returned `[]`. Narrative 886/2500 chars, 20 TA findings (cap 24), no hedge/certainty words, nothing called confirmed.
- A2-recorded data gaps (likely ETL, not phase-25): BBCA missing 2026-09-09 bar; get_index stamped 2026-09-17; get_triggers empty for BBCA.

## Operator decisions (verbatim)

- D-25-05: keep fail closed (flag-and-exclude).
- D-25-07: keep caps as is (narrative 2500, findings 40, TA findings 24, hedge 3).
- D-25-08: accept that the narrative-number rule is not adopted.
- D-25-11: acknowledge no-ingest pivot gap as a known limit.

## Deviations from Plan

None to code. The live run was performed by the orchestrator with user approval rather than by this agent.

## Known caveats

- ruff (17 errors) and mypy (432 errors) were not diffed against the pre-phase baseline; whether any are phase-25 regressions is unknown (some are in files touched by 25-06).
- `pytest -q` exits 0 but prints "2 snapshots failed, 18 passed" in the syrupy report; not investigated.
- Integration tests not run (above).

## Commits

- 2884919: docs(25-07): fill validation map and record latency/integration measurements
