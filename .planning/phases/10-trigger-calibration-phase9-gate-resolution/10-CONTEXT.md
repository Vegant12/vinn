# Phase 10: Trigger Calibration & Phase 9 Gate Resolution (GAP CLOSURE) - Context

**Gathered:** 2026-09-02
**Status:** Ready for planning

<domain>
## Phase Boundary

Resolve the TRIG-06 gate honestly: either a real recalibration clears the 80% quiet-day floor
with a checked-in change, or the operator gives a fresh, dated, explicit decision to proceed
with Phase 9 already built on the sub-80% rate. This is a decision checkpoint, not a rebuild —
`05-CALIBRATION.md` already proved the 80% floor is close to the achievable ceiling (81.35%)
under today's data volume. Do not re-litigate the whole calibration.

</domain>

<decisions>
## Implementation Decisions

### Recalibrate vs. accept-as-is
- **D-01:** Accept the 68.25% quiet-day rate as-is. No recalibration attempt in this phase.
  Grounding checked before this decision was made: all three of 05-CALIBRATION.md's own
  "what would invalidate this calibration" triggers are still unfired as of 2026-09-02 —
  `positions/*.md` still carry `buy_zone`/`stop`/`targets` all null on BBCA/BBRI/CBDK,
  `DATA-15` (commodity ingestion) is still `Pending` in REQUIREMENTS.md, and the book is
  still 3 holdings. The one untested lever — recapturing the replay fixture window to include
  Aug–Sep 2026 data — was explicitly considered and declined: it could just as easily add
  another BI-rate-change window as remove one, and the existing record already shows 80% is
  mathematically unreachable through `thresholds.py` constants alone at this data volume.
- **D-02 (consequence of D-01):** No fixture recapture, no threshold tuning, no `xfail` marker
  change in `engine/tests/test_trigger_replay.py::test_trigger_replay_quiet_day_rate` in this
  phase. The marker stays `xfail(strict=True)` exactly as 05-CALIBRATION.md left it.

### Sign-off mechanics
- **D-03:** The new dated sign-off is appended to `05-CALIBRATION.md` as a new
  `## Phase 10 Operator Re-Sign-off` section, placed after the existing
  `## Operator sign-off` section — not a new standalone file. This keeps the full history
  (original 68.25% finding → 2026-08-20 sign-off → this decision) in one file, following the
  same format precedent as the existing sign-off section (Date / Decision / rate / rationale).
- **D-04:** The new sign-off section MUST explicitly acknowledge the Phase 9 sequencing bypass
  — state plainly that Phase 9 was built and run for real on 2026-08-25/26
  (`09-SIGNOFF.md`, `09-VERIFICATION.md`) without a fresh waiver against the sub-80% number,
  and that this new sign-off is the retroactive, explicit decision to let that stand. Do not
  soften this into a forward-looking-only note — the whole point of this phase is that the
  bypass needs to be on the record honestly, the same way 05-12's original sign-off was
  honest about the shortfall itself.
- **D-05:** The new sign-off section must be dated 2026-09-02 (today), distinct from the
  2026-08-20 date on the original sign-off, so it reads as a fresh, current decision rather
  than a silent edit of the prior honest record (per the phase's own success criterion 2).

### STATE.md blockers scope
- **D-06:** Phase 10 updates ONLY the `TRIG-06 is a gate` line in STATE.md's
  `### Blockers/Concerns` section, to reflect that TRIG-06 has been resolved via operator
  accept-as-is sign-off (with a pointer to the new `05-CALIBRATION.md` section). Other stale
  lines in that same section (e.g. "Nothing is provisioned", Spike 1/2/3 status, IND-05 gate
  status) are explicitly OUT OF SCOPE for this phase — do not touch them, do not expand into a
  general STATE.md freshness audit. That is separate work, not this gap-closure phase's job.

### Claude's Discretion
- Exact prose wording of the new `05-CALIBRATION.md` section and the STATE.md line update,
  as long as it satisfies D-03 through D-06 above.
- Whether the plan is 1 plan (operator-checkpoint-only, since no recalibration is attempted
  per D-01) — the roadmap's own "Plans: 1-2 plans" note anticipates this outcome ("otherwise a
  single operator-checkpoint plan").
- How the plan's `<verification>` step confirms the sign-off section and STATE.md line were
  written correctly (e.g. grep for the new heading, grep for updated blocker text).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase 10 source-of-truth records
- `.planning/phases/05-trigger-risk-engine/05-CALIBRATION.md` — the original D-04 calibration
  record: 68.25% quiet-day rate, the `_load_macro` bug fix, the 5-iteration tuning cap, the
  "what would invalidate this calibration" list, and the 2026-08-20 operator sign-off this
  phase's new section gets appended after.
- `.planning/v1.0-MILESTONE-AUDIT.md` — the finding this phase closes (TRIG-06 gap: Phase 9
  built and run without a fresh waiver against the sub-80% number). See the `gaps.requirements`
  entry for `TRIG-06` and the `## Recommendation` section's item 1.
- `.planning/STATE.md` — `### Blockers/Concerns` section, specifically the `TRIG-06 is a gate`
  line this phase updates.
- `.planning/REQUIREMENTS.md` — TRIG-06 requirement text and the Phase 10 traceability row.
- `.planning/ROADMAP.md` — Phase 10 section (goal, success criteria, depends-on, notes).

### Evidence checked during this discussion (not to be re-derived by planner/researcher)
- `positions/BBCA.md`, `positions/BBRI.md`, `positions/CBDK.md` — confirmed `buy_zone: null`,
  `stop: null`, `targets: []` unchanged as of 2026-09-02.
- `.planning/REQUIREMENTS.md` line for `DATA-15` — confirmed still `Pending`.
- `engine/tests/fixtures/trigger_replay/macro.json` — the committed, static replay fixture
  (window 2025-07-15..2026-07-31); re-running the existing replay against it unmodified would
  reproduce 68.25% exactly, not a fresh number.
- `engine/tests/test_trigger_replay.py::test_trigger_replay_quiet_day_rate` — confirmed still
  `xfail(strict=True)`, stays that way per D-02.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- None needed — this phase is a documentation/decision-record change, not a code change.
  No engine code, no new tests, no threshold edits (per D-01/D-02).

### Established Patterns
- `05-CALIBRATION.md`'s existing `## Operator sign-off` section is the format template for
  the new `## Phase 10 Operator Re-Sign-off` section (D-03): Date / Decision /
  `TRIGGER_RULESET_VER` in force / Quiet-day rate / rationale prose, ending with an explicit
  acknowledgement paragraph (mirrors "On the 68.25% rate being below the TRIG-06 80% floor:
  acknowledged and accepted...").

### Integration Points
- `05-CALIBRATION.md` (edit: append new section).
- `.planning/STATE.md` `### Blockers/Concerns` (edit: one line, per D-06).
- No other files are touched by this phase's decisions.

</code_context>

<specifics>
## Specific Ideas

- The new sign-off section should read as continuous with the original — same file, same
  "honest failure is a finding" tone the original section already established, not a
  defensive or minimizing rewrite.
- STATE.md's TRIG-06 line should point back to the new `05-CALIBRATION.md` section rather than
  duplicating its full rationale — STATE.md is a pointer/status file, not the record of truth.

</specifics>

<deferred>
## Deferred Ideas

- **Fixture-window recapture** (recalibration attempt) — explicitly declined for this phase
  (D-01). Worth revisiting if a real trigger from `05-CALIBRATION.md`'s own invalidation list
  fires: a position gains `buy_zone`/`stop`/`targets`, DATA-15 lands, or the book grows past
  3 positions.
- **Full STATE.md blockers-section freshness pass** (provisioning status, Spike 1/2/3
  resolution, IND-05 gate status) — explicitly out of scope for Phase 10 (D-06). Belongs in
  its own gap-closure or maintenance pass.

</deferred>

---

*Phase: 10-trigger-calibration-phase9-gate-resolution*
*Context gathered: 2026-09-02*
