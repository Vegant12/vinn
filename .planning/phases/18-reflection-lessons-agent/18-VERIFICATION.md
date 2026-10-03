---
phase: 18-reflection-lessons-agent
verified: 2026-10-03T00:00:00Z
status: passed
score: 5/5 must-haves verified
overrides_applied: 0
gaps: []
---

# Phase 18: Reflection & Lessons Agent Verification Report

**Phase Goal:** An R-tier reflection agent reads thesis diffs, the override log and stored R3 artifacts into `policy/lessons.md`, scoped to process-conformance only, honestly bannered against the ledger's current zero-graded state.
**Status:** passed (with hardening warnings WR-01..WR-04 carried forward)
**Re-verification:** No

## Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Reflection agent reads thesis diffs, override log, R3 artifacts, writes lessons.md | VERIFIED | `engine/reflection/{evidence,detectors,drafts,agent}.py`, `scripts/run_reflection.py`, `.claude/agents/reflect.md` (single-tool allowlist `write_lessons`), `write_lessons` in idx_journal writes.py with CAS at `expected_head`. Real run committed `policy/lessons.md` with one unpromoted entry citing real BBCA/BBRI thesis-diff SHAs. |
| 2 | Lessons injected into the decision prompt | VERIFIED | `get_lessons` in reads.py (active, floor-met, capped, citations omitted); `.claude/agents/r3.md` lists `mcp__idx-journal__get_lessons` and instructs its use (line 58). Tier-config and agent-definition tests pass. |
| 3 | OBSERVATION separate from HYPOTHESIS; every claim cites its artifact | VERIFIED | `engine/schema/lesson.py` has separate `observation`/`hypothesis` fields; unpromoted lessons carry no hypothesis; citations required and `instance_count` checked against `len(citations)`. `resolve_citation` is enforced in `write_lessons` and the CI test. See WR-01 caveat. |
| 4 | Generalisation gated by operator floor declared in policy | VERIFIED | `policy/IPS.md` has `min_lesson_occurrences: 3`; `floor_violations` enforced in `check_lessons_file` inside `write_lessons`, in `select_active`, and in CI test `test_lessons_respect_floor`. Live file: 2 instances, status `unpromoted` (correct). |
| 5 | Banner names graded count (0); CI bans probability/hit-rate language | VERIFIED | lessons.md banner "Graded predictions ... 0"; `test_banner_matches_live_graded_count` and `test_banner_free_of_banned_terms` in `engine/tests/test_lessons_policy.py`; `policy/lessons_banned_terms.yml` covers hit/win/success rate, probability, odds, likelihood, percentages (including bare `%`), brier, alpha, calibration, edge, etc. Banner regenerated from the ledger by code, not agent-supplied. |

**Score:** 5/5

## Tests

`uv run python -m pytest` on engine/tests/test_lessons_*.py, test_run_reflection.py, test_mcp_tier_configs.py, test_agent_definitions.py, test_agent_isolation.py: all passed (1 skip). Known pre-existing failures (phase9 coverage, spike_idx_access, mypy/ruff repo-wide) are outside phase 18 and not counted.

## Requirements Coverage

| Requirement | Plans | Status | Evidence |
|---|---|---|---|
| REFL-01 | 03, 04, 06, 07, 08 | SATISFIED | Truth 1 |
| REFL-02 | 04, 06, 08 | SATISFIED | Truth 2 |
| REFL-05 | 01, 02, 05 | SATISFIED | Truth 3 |
| REFL-06 | 01, 02, 03, 05 | SATISFIED | Truth 4 |
| REFL-07 | 01, 02, 05, 08 | SATISFIED | Truth 5 |

All five IDs appear in plan frontmatter and are marked complete in REQUIREMENTS.md (the traceability table at line 173 still says "Pending", a doc-only staleness to update). REFL-03/04 are explicitly deferred to later work, not orphaned. No orphaned requirements.

## Review Warnings Judgement (WR-01..WR-04)

None makes a success criterion untrue. They are hardening items, because each requires an adversarial or malfunctioning agent rather than the designed flow, and the structural guarantees named by the criteria hold.

- **WR-01 (forgeable floor via existence-only citations):** SC3/SC4 state structure and a code-enforced floor; both hold (instance_count must equal citation count, floor enforced in code, citations must resolve). Weakness: a resolved citation need not prove the commit touched the file or matched the date. The reflect agent also gets draft instances from code and has no read tool. Hardening, and the highest-priority follow-up (verify the commit touched the path, date match, reachability, or subset-of-detected-instances). Not triggered today: the only lesson is unpromoted.
- **WR-02 (post-commit verification):** affects the integrity of the commit pipeline, not any criterion. Mitigated because the only promotion path to R3 injection is the floor-gated `active` status. Hardening.
- **WR-03 (raw evidence in prompt):** limited by the one-tool allowlist, schema, and banned-term and citation checks. Hardening.
- **WR-04 (unverified evidence_through):** cosmetic header date; not a criterion. Hardening.
- IN-04 (digit ban): the banned-terms policy does include `bare_percentage` and `percent_word`; bare digits in prose are instruction-only, which is outside the criteria.

## Anti-Patterns

No blocker stubs found. Phase files are substantive and wired (agent -> write_lessons -> lessons.md -> get_lessons -> r3).

## Human Verification

None required. The operator checkpoint (plan 18-08, first real run) was performed and its output is in the repo. A live R3 run consuming `get_lessons` has not yet happened. That is a future-run property, and with zero active lessons it returns an empty set by design.

## Recommended Follow-ups (non-blocking)

1. Tighten `resolve_citation` (WR-01) before any lesson can reach the floor of 3.
2. Move draft verification pre-commit or add a rollback (WR-02).
3. Sanitize evidence in the prompt (WR-03); derive `evidence_through` from lessons (WR-04).
4. Update the REQUIREMENTS.md traceability table from "Pending" to "Complete".

_Verifier: Claude (gsd-verifier)_
