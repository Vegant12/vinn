---
phase: 24-ta-tier-4-setup-synthesis
plan: 07
subsystem: ta
tags: [synthesis, tier4, engine-ver, ta-19, ta-20, ta-21, ta-22]
requires: ["24-04", "24-05", "24-06"]
provides:
  - "engine/ta/synthesis.py: synthesize(timeframes, alignment, *, bar_dates) -> SynthesisSet"
  - "TAEvidence.synthesis (last field, default None), populated by compute_ta_evidence"
  - "TA_ENGINE_VER 1.5.0 with regenerated snapshots"
affects: [24-08, 24-09, 24-10]
key-files:
  created:
    - engine/ta/synthesis.py
    - engine/tests/test_ta_synthesis.py
  modified:
    - engine/ta/types.py
    - engine/ta/evidence.py
    - engine/compute/version.py
    - engine/tests/test_ta_engine_ver.py
    - engine/tests/__snapshots__/test_ta_engine_ver.ambr
decisions:
  - "ZON-09 AST scan exempts the Setup dataclass's own self.zone_distance_ratio invariant check in engine/ta/types.py (validation of its own field, not consumption)"
  - "Real-fixture zone traceability accepts breakout_trigger refs from daily breakouts or confirmation failures (failed-move setups cite the failure trigger)"
metrics:
  tasks: 2
  completed: 2026-10-11
---

# Phase 24 Plan 07: Tier 4 Assembler and Wiring Summary

Pure `synthesize` composes setups, zones, risk factors, scenarios and components; `compute_ta_evidence` now returns `TAEvidence.synthesis`; TA_ENGINE_VER is 1.5.0 with both snapshots regenerated in one commit.

## Commits
- 2508b70: feat(24-07) pure Tier 4 assembler synthesize() and tests
- d71d6c3: feat(24-07) wire TAEvidence.synthesis, bump to 1.5.0, regenerate snapshots

## Verification
- test_ta_synthesis (15 tests incl. real-fixture traceability on all deep fixtures, 3 scenarios / 8 components), test_ta_engine_ver, test_ta_evidence, test_ta_types, test_ta_confirmation_vocab pass.
- Snapshot .ambr diff: removed lines are only `ta_engine_ver` stamps (0 other removals); `.1` entry deleted. mypy clean on engine/ta and engine/compute.
- Pre-existing issues (not touched): mypy errors in engine/tests (e.g. test_agent_definitions.py), ruff E501 on long history comments in version.py (new 1.5.0 line follows the same convention).

## Deviations from Plan

**1. [Rule 1 - Bug in plan's test spec] ZON-09 scanner exemption**
- Setup.__post_init__ in engine/ta/types.py reads `self.zone_distance_ratio` for its own invariant; the literal "no ast.Attribute" scan flagged it. The scanner exempts `self.` reads in that one file only; all other reads still fail (bite test retained).

**2. [Rule 1] Trigger traceability includes failures**
- Failed-breakout setups cite the trigger of a confirmation failure, which can fall outside the last-3 reported daily breakouts. The test resolves breakout_trigger refs against daily breakouts and confirmation failures (the plan's "reported daily breakout or failure trigger").

Worktree base was reset to 182cc53 at start per the branch check.

## Known Stubs
None.

## Self-Check: PASSED
