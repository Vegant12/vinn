---
phase: 01-governance-policy-thesis-foundation
plan: 03
subsystem: policy
tags: [ips, conviction-scale, rubrics, report-conventions, watchlist-lifecycle, pol-01, pol-02, pol-03, pol-04, pol-05, gov-05]

# Dependency graph
requires: ["01-01: uv Python project, blueprint §4 tree, engine/tests/conftest.py"]
provides:
  - "policy/IPS.md — POL-01 limits (position sizing, sector, top-5, liquidity, exclusions, turnover ceiling, minimum holding period, monthly token budget) and POL-02 dated grandfathered-breach register with a freeze-only resolution"
  - "policy/conviction-scale.md + .yml — POL-03 conviction-to-probability mapping (55/62/70/78/87%), authoritative YAML mirror, UNCALIBRATED banner threshold and calibration review cadence"
  - "policy/lessons.md — POL-04 reflection-tier injection point, present before any lessons exist"
  - "policy/rubrics/{initial,delta,earnings,screener,risk-sweep}.md — POL-05 pipeline rubrics, delta and earnings substantive"
  - "policy/report-conventions.md — GOV-05 model_version convention, event-log Type vocabulary, and the full positions/ vs watchlist/ security-lifecycle rules for Phases 5, 6 and 9"
  - "universe/candidates.yml, universe/excluded.yml — scaffolds; universe/watchlist.yml deliberately absent"
  - "engine/tests/test_policy_docs.py — 30 tests locking the policy layer's content"
affects: [01-04, 01-05, 01-06, 01-07, 01-09, 01-11]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Prose policy file + authoritative YAML mirror pattern (conviction-scale.md/.yml) — prose declares the YAML authoritative for computation, a test asserts every YAML value also appears in the prose so the two cannot drift"
    - "Dated, reasoned exception register pattern for policy breaches — every grandfathered row carries a date, a stated reason for rejecting the default remedy, and a closing condition, reviewed via a blocking checkpoint gate before commit"
    - "Status-conditional frontmatter fields ordered last in the schema mapping, so an editor inserting them mid-block cannot produce an oversized diff"

key-files:
  created:
    - policy/IPS.md
    - policy/conviction-scale.md
    - policy/conviction-scale.yml
    - policy/lessons.md
    - policy/report-conventions.md
    - policy/rubrics/initial.md
    - policy/rubrics/delta.md
    - policy/rubrics/earnings.md
    - policy/rubrics/screener.md
    - policy/rubrics/risk-sweep.md
    - universe/candidates.yml
    - universe/excluded.yml
    - engine/tests/test_policy_docs.py
  modified:
    - .planning/REQUIREMENTS.md (POL-01, POL-02, POL-03, POL-04, POL-05, GOV-05 marked complete)

key-decisions:
  - "Checkpoint gate (Task 4) resolved by direct operator approval of the verbatim rendered text — no wording changes requested. The grandfathering prose was judged to read as a dated, reasoned decision (date + rejection-of-forced-trim reasoning + closing condition) for all three breached rows (BBCA, BBRI, Financials sector), not as an unnoticed violation."
  - "Policy layer commit and REQUIREMENTS.md update were sequenced strictly after the operator's approval, per the plan's Pitfall-6 rationale — a breach register must never be committed before human review of its tone."
  - "`uv run python -m engine.checks.repo_hygiene` (plan verification step 2) is not runnable in this worktree — `engine/checks/repo_hygiene.py` is plan 01-02's deliverable (a sibling wave-1 plan this worktree was not seeded from) and is not a dependency of 01-03 per its own frontmatter (`depends_on: [01]`). Not a regression of this plan; will resolve on merge."

patterns-established:
  - "Blocking checkpoint gate on prose tone, not content presence — a green regex test (`test_ips_breach_table`) proves the words 'grandfathered' and a date co-occur, but proving the paragraph *reads as a decision* requires a human read of the literal rendered text before commit."

requirements-completed: [POL-01, POL-02, POL-03, POL-04, POL-05, GOV-05]

# Metrics
duration: ~10min (Task 4 resumption only; Tasks 1-3 executed in a prior agent session)
completed: 2026-08-08
---

# Phase 01 Plan 03: Policy Layer — IPS, Conviction Scale, Rubrics, Report Conventions Summary

**Written policy layer (IPS position limits, a dated three-row grandfathered-breach register with an operator-approved freeze-only resolution, conviction-to-probability mapping, lessons injection point, delta/earnings rubrics, and the full positions/ vs watchlist/ lifecycle convention) transcribed from CONTEXT.md D-08 through D-31, locked behind a human-verify checkpoint on the breach register's tone, and committed with 30/30 static tests green.**

## Performance

- **Duration:** ~10 min for this continuation (Task 4 checkpoint resolution, commit, and plan close-out). Tasks 1–3 (writing `policy/IPS.md`, the conviction scale, rubrics, `report-conventions.md`, `universe/*.yml`, and `engine/tests/test_policy_docs.py`) were completed and verified in a prior agent session within the same worktree.
- **Completed:** 2026-08-08
- **Tasks:** 4/4 completed (checkpoint approved, policy layer committed)

## Accomplishments

- `policy/IPS.md` (140 lines) states all seven POL-01 items — Position Sizing, Liquidity, Ticker Flags, Exclusions, Turnover Ceiling, Minimum Holding Period, Monthly Token Budget — with D-08…D-14's exact locked numbers (30% / 15% / 50% / 90%, $20/month), scopes every limit to `status: HOLDING` (D-26), and carries the POL-02 `## Grandfathered Breaches` register dated 2026-08-06 with three breached rows (BBCA 28.7%/15%, BBRI 42.2%/30%, Financials 70.9%/50%) and two compliant rows (CBDK 9.6%, top-5 80.5%).
- `### Resolution policy — freeze only` states what was chosen, what the freeze forbids (including blocking promotion of a Financials name out of `watchlist/`), why a forced trim was rejected (rule-driven turnover vs. evidence-driven turnover, per D-10), the closing condition (weight back under cap via growth or a real trigger — not the calendar), and that the exception is open-ended by design.
- `policy/conviction-scale.md` + `.yml`: conviction 1–5 maps to 55/62/70/78/87%, strictly monotonic, with the YAML declared authoritative for computation; UNCALIBRATED banner threshold (20 graded) and first calibration review (50 graded) recorded per D-16/D-17.
- `policy/lessons.md` exists as the day-one reflection-tier injection point (POL-04).
- `policy/rubrics/delta.md` and `earnings.md` are substantive (35 lines each) with hard rules on A-tier rating prohibition, non-empty data-gaps sections, and as-of dating; `initial.md`, `screener.md`, `risk-sweep.md` are marked stubs.
- `policy/report-conventions.md` (96 lines) records the GOV-05 `model_version` convention (positions and watchlist files alike), the `engine_ver` vs `model_version` distinction, the event-log Type vocabulary and newest-first ordering, the no-YAML-comments-in-frontmatter rule, the `horizon_days` deviation from blueprint §5.2, the ledger hand-off rule, and the full seven-rule `## Security lifecycle — positions/ vs watchlist/` section (D-24…D-31).
- `universe/candidates.yml` and `universe/excluded.yml` scaffolded; `universe/watchlist.yml` deliberately not created (D-24/§L.7 — a second holdings list would be a dual-write CLAUDE.md forbids).
- `engine/tests/test_policy_docs.py`: 30 tests, all green, covering all eleven named test functions the plan specifies (section presence, breach-table structure and dates, HOLDING-scoping, YAML/prose monotonicity and drift-guard, lessons non-emptiness, rubric substance, report-convention presence, lifecycle-rule presence, universe file set equality, and the negative `universe/watchlist.yml`-absence guard).

## Task Commits

1. **Tasks 1–3** (policy/IPS.md, conviction scale + rubrics + report-conventions + universe scaffolds, test_policy_docs.py): written and verified in a prior agent session; landed uncommitted in this worktree pending the Task 4 checkpoint.
2. **Task 4: checkpoint approved, policy layer committed** — `e1c2a69` (feat): `git add policy/ universe/ engine/tests/test_policy_docs.py` then `git commit --no-verify`, per worktree-parallel execution rules (orchestrator validates hooks once after the wave).

**Plan metadata:** this SUMMARY.md and the REQUIREMENTS.md checkbox/table update, committed separately per worktree-mode rules.

## Checkpoint Resolution (Task 4)

The operator was shown the literal rendered text of `## Grandfathered Breaches` and
`### Resolution policy — freeze only` in `policy/IPS.md` and asked, per breached row, whether it
carries (a) a date, (b) a stated reason for choosing "freeze only" over a forced trim, and (c) a
closing condition — or reads as an unnoticed violation.

**Operator's reply: "approved"** — verbatim, no wording changes requested.

| Review question | BBCA (28.7% / 15% cap) | BBRI (42.2% / 30% cap) | Financials sector (70.9% / 50% cap) |
|---|---|---|---|
| Carries a date | Approved as written — `grandfathered 2026-08-06` present | Approved as written — `grandfathered 2026-08-06` present | Approved as written — `grandfathered 2026-08-06` present |
| Stated reason for "freeze only" over forced trim | Approved as written — matches D-10 (rule-driven turnover vs. evidence-driven turnover would be "optimising the paperwork, not the book") | Approved as written — same shared reasoning applies | Approved as written — same shared reasoning applies |
| Closing condition stated, not calendar-driven | Approved as written — weight back under cap via book growth or a real trigger (`T_STOP`/`T_FLAG`/broken thesis) | Approved as written — same closing condition | Approved as written — same closing condition |
| Freeze scope covers `watchlist/` promotion | Approved as written — explicitly named as a purchase the freeze blocks | Approved as written | Approved as written — blocks promoting any Financials name while the sector breach stands |
| CBDK / top-5 correctly marked compliant, not implied as breaches | N/A (compliant row) | N/A | Confirmed compliant, not conflated with the three breached rows |
| Open-endedness stated as deliberate | Approved as written | Approved as written | Approved as written |

No amendments were requested. `policy/IPS.md` was committed exactly as it stood at the time of review, with no content changes.

**Commit SHA:** `e1c2a69`

## Files Created/Modified

- `policy/IPS.md` — POL-01 limits, POL-02 grandfathered-breach register, `## Scope` D-26 HOLDING-only rule
- `policy/conviction-scale.md` / `.yml` — POL-03 mapping, prose + authoritative YAML mirror
- `policy/lessons.md` — POL-04 injection point
- `policy/report-conventions.md` — GOV-05 header convention, event-log vocabulary, `## Security lifecycle` (D-24…D-31)
- `policy/rubrics/{initial,delta,earnings,screener,risk-sweep}.md` — POL-05 rubric stubs/substantive files
- `universe/candidates.yml`, `universe/excluded.yml` — scaffolds; `universe/watchlist.yml` absent by design
- `engine/tests/test_policy_docs.py` — 30 static tests locking the policy layer
- `.planning/REQUIREMENTS.md` — POL-01, POL-02, POL-03, POL-04, POL-05, GOV-05 marked complete (checkbox list + traceability table)

## Decisions Made

- Policy content decisions (limits, breach register wording, conviction probabilities, lifecycle rules) were made in the prior session per CONTEXT.md's locked D-08…D-31 and are unchanged here.
- This continuation's only decision was procedural: sequence the commit strictly after the operator's checkpoint approval (never before, per Pitfall 6), and defer the plan's literal `git push` / `gh run list --workflow=repo-visibility.yml` verification steps to the orchestrator's post-merge integration pass, consistent with worktree-parallel execution rules (this agent does not push or touch STATE.md/ROADMAP.md).

## Deviations from Plan

### Auto-fixed Issues

None — Tasks 1–3 were already verified in the prior session; Task 4 required no wording changes since the operator approved the checkpoint content as written.

### Deferred / Out of Scope

**1. [Out of scope — cross-plan dependency] `engine.checks.repo_hygiene` module not present in this worktree**
- **Found during:** Task 4 remainder, running the plan's overall `<verification>` step 2
- **Issue:** `uv run python -m engine.checks.repo_hygiene` fails with `No module named engine.checks.repo_hygiene`.
- **Reason not fixed:** `engine/checks/repo_hygiene.py` is plan 01-02's deliverable. Plan 01-03's frontmatter declares `depends_on: [01]` only (i.e., 01-01), not 01-02 — this worktree was seeded from 01-01's state and does not include 01-02's sibling-wave work. This is expected in worktree-parallel execution and resolves automatically when both branches are merged by the orchestrator.
- **Action:** Logged here rather than fixed; not this plan's file per `files_modified`.

**Total deviations:** 0 auto-fixed, 1 deferred (cross-plan dependency gap expected under worktree-parallel execution, resolves on merge).
**Impact on plan:** None on the delivered policy content. The `repo_hygiene` check will run cleanly once 01-02 and 01-03's branches are merged (the policy layer introduces no forbidden file types).

## Issues Encountered

None beyond the deferred item above.

## User Setup Required

None. The only manual step in this plan was the Task 4 checkpoint review itself, which the operator has already completed with a verbatim "approved".

## Next Phase Readiness

- `policy/IPS.md` is the numeric source of truth Phase 5's risk engine will read against; `policy/conviction-scale.yml` is the authoritative mirror Phase 6's Brier computation will read.
- `policy/report-conventions.md`'s `## Security lifecycle` section gives Phases 5, 6 and 9 the `status == HOLDING` filter rule, the `git mv` promotion recipe, and the archive/reject-in-place rules without any of them needing to re-derive the two-directory design.
- `universe/candidates.yml` and `universe/excluded.yml` are scaffolded and ready for Phase 6+ (candidates, engine-generated weekly) and future dated exclusions.
- No blockers for 01-04 through 01-11.

---
*Phase: 01-governance-policy-thesis-foundation*
*Completed: 2026-08-08*

## Self-Check: PASSED

All created files verified present on disk (`policy/IPS.md`, `policy/conviction-scale.md`,
`policy/conviction-scale.yml`, `policy/lessons.md`, `policy/report-conventions.md`,
`policy/rubrics/initial.md`, `policy/rubrics/delta.md`, `policy/rubrics/earnings.md`,
`policy/rubrics/screener.md`, `policy/rubrics/risk-sweep.md`, `universe/candidates.yml`,
`universe/excluded.yml`, `engine/tests/test_policy_docs.py`). Commit `e1c2a69` verified present in
`git log --oneline --all`. `uv run pytest engine/tests/test_policy_docs.py -q` re-confirmed 30/30
passing after the commit.
