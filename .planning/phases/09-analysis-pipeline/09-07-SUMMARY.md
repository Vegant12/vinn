---
phase: 09-analysis-pipeline
plan: 07
subsystem: infra
tags: [claude-code-cli, mcp, budget-gate, spike, ips-policy]

# Dependency graph
requires:
  - phase: 09-analysis-pipeline
    provides: "09-01's scripts/spike3_probe.py and engine/analysis/cli_result.py; 09-04's policy/IPS.md LLM Run Ceilings and engine/analysis/budget.py"
provides:
  - "A committed PASS verdict for ROADMAP Phase 9 Success Criterion #1: a headless claude -p session reaches idx-journal from both A-tier and R-tier MCP scopes with zero permission denials and no blocking approval prompt"
  - "Raw production-host probe evidence (spike3/a-tier.stdout.json, a-tier.stderr.txt, r3.stdout.json, r3.stderr.txt, summary.json) as operator-verbatim originals"
  - "A revised policy/IPS.md LLM Run Ceilings section (per-agent 210,000 / per-run 1,260,000 / monthly 12,600,000 tokens) with the measured-overhead arithmetic appended to the derivation, original 09-04 derivation prose preserved"
  - "Confirmation that the r3-scoped MCP config structurally excludes mcp__idx-data__* tools (PIPE-04)"
  - "Confirmation that journal_health answers writability from a headless, never-idx-data-loaded session (PIPE-17)"
affects: [09-09, 09-11, 09-12]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Spike verdicts are committed as evidence (09-SPIKE3.md) before any dependent artifact (agent definitions) is written"
    - "Mechanical ceiling-revision rule: per-agent = ceil((M+30000)/10000)*10000, per-run = 6x, monthly = 10x, applied from a measured token count rather than improvised"

key-files:
  created:
    - .planning/phases/09-analysis-pipeline/09-SPIKE3.md
    - .planning/phases/09-analysis-pipeline/spike3/a-tier.stdout.json
    - .planning/phases/09-analysis-pipeline/spike3/a-tier.stderr.txt
    - .planning/phases/09-analysis-pipeline/spike3/r3.stdout.json
    - .planning/phases/09-analysis-pipeline/spike3/r3.stderr.txt
    - .planning/phases/09-analysis-pipeline/spike3/summary.json
  modified:
    - policy/IPS.md
    - engine/tests/test_budget_gate.py

key-decisions:
  - "Spike 3 verdict: PASS. Local headless `claude -p` (D-01) reaches idx-journal from both a-tier and r3 MCP scopes with permission_denials: [], is_error: false, exit 0, no interactive prompt. No fallback surface (cloud Routines OAuth connector, Agent SDK) is needed."
  - "policy/IPS.md LLM Run Ceilings revised per the mechanical rule: measured a-tier overhead of 174,889 tokens exceeded the 70,000-token assumption in the 09-04 derivation, so per-agent -> 210,000, per-run -> 1,260,000, monthly -> 12,600,000 tokens; per-agent USD circuit-breaker unchanged at $1.50 (no probe's total_cost_usd exceeded it)."
  - "The single-server (r3) probe measured 174,237 tokens, nearly identical to the two-server (a-tier) figure of 174,889 -- most of the overhead is a fixed per-session floor, not per-extra-server schema cost. Recorded as a note for 09-11's dispatch design."
  - "Operator approved the verdict and the IPS.md diff in Task 3 with no corrections requested."

requirements-completed: [PIPE-04, PIPE-15, PIPE-17]

# Metrics
duration: ~15min (this continuation agent's portion: Task 3 sign-off recording + verification)
completed: 2026-08-26
---

# Phase 09 Plan 07: Spike 3 -- MCP Inside a Scheduled Headless Session Summary

**Operator-verified PASS: headless `claude -p` reaches both MCP tiers with zero permission denials, no approval prompt; IPS.md ceilings revised to 210k/1.26M/12.6M tokens (per-agent/per-run/monthly) from the measured 174,889-token connection overhead.**

## Performance

- **Tasks:** 3 (Task 1: operator runs probe on production host; Task 2: verdict + ceiling revision; Task 3: operator sign-off)
- **Files modified:** 8 (09-SPIKE3.md, 5 spike3/ evidence files, policy/IPS.md, engine/tests/test_budget_gate.py)

## Accomplishments

- Resolved ROADMAP Phase 9 Success Criterion #1 and the STATE.md "Spike 3 (Phase 9) — unresolved" blocker: a scheduled/headless Claude Code session reaches both `idx-data` and `idx-journal` MCP servers (a-tier scope) and `idx-journal` alone (r3 scope) with no blocking approval prompt, confirmed on the operator's own production host.
- Confirmed PIPE-04 (tier isolation): the r3-scoped session's `.mcp.json` mounts only `idx-journal`, and `--strict-mcp-config` makes `mcp__idx-data__*` structurally absent from that session, not merely denied.
- Confirmed PIPE-17 (journal reachable before spend): `journal_health` returned `writable: true` from a headless session that never had `idx-data` loaded, proving the preflight check works without an interactive login.
- Revised `policy/IPS.md`'s LLM Run Ceilings mechanically from the measured worst-case overhead (174,889 tokens), preserving the original 09-04 derivation prose and appending the new arithmetic, keeping `engine/analysis/budget.py`'s exact-format parsing intact.
- Closed an evidence-provenance gap: four of the five `spike3/` files were initially reconstructed in an isolated worktree from operator-reported summary figures (disclosed at the time); this continuation confirms the operator's byte-for-byte verbatim originals are now in place for all five files, and updates `09-SPIKE3.md`'s provenance note accordingly.
- Recorded operator sign-off on the verdict and the `policy/IPS.md` diff, unblocking wave 5's agent definitions.

## Task Commits

Each task was committed atomically (spanning the full plan across prior sessions and this continuation):

1. **Task 1: Operator runs the Spike 3 probe on the production host** (`checkpoint:human-action`) — no commit of its own; operator ran `uv run python scripts/spike3_probe.py` on their own logged-in machine and reported exit code `0`, both summary lines, `claude --version 2.1.246 (Claude Code)`, `claude mcp list` showing both servers connected, and "no prompt appeared."
2. **Task 2: Write the verdict record and confirm or revise the declared ceilings** — `73ebcd8` (docs): created `09-SPIKE3.md` with the PASS verdict, Evidence table, measured-overhead table, and ceiling decision; revised `policy/IPS.md`'s LLM Run Ceilings section; updated `engine/tests/test_budget_gate.py`'s hard-coded expected values (Rule 1 — the test encoded pre-revision 09-04 numbers this plan's authorized revision intentionally changes).
3. **Follow-up (orchestrator-applied):** `c824257` (fix) — swapped reconstructed `spike3/` evidence files for the operator's verbatim originals after the operator supplied them, per the disclosed provenance gap.
4. **Task 3: Operator signs off the Spike 3 verdict** (`checkpoint:human-verify`) — `c9ca5ae` (docs, this continuation agent) — recorded the operator's approval (no corrections requested) and updated `09-SPIKE3.md`'s evidence-provenance note to reflect that all five `spike3/` files are now real, unreconstructed operator originals; the VERDICT and IPS.md ceiling numbers were not altered.

**Plan metadata:** this file's own commit (docs: complete plan)

## Files Created/Modified

- `.planning/phases/09-analysis-pipeline/09-SPIKE3.md` — Spike 3 verdict (PASS), Evidence table, measured MCP connection overhead, ceiling decision, PIPE-04/PIPE-17 resolution, evidence-provenance note (now resolved), operator sign-off record
- `.planning/phases/09-analysis-pipeline/spike3/a-tier.stdout.json` — raw `claude -p` JSON result for the two-server (idx-data + idx-journal) probe; operator's verbatim original
- `.planning/phases/09-analysis-pipeline/spike3/a-tier.stderr.txt` — empty (no stderr output); operator's verbatim original
- `.planning/phases/09-analysis-pipeline/spike3/r3.stdout.json` — raw `claude -p` JSON result for the single-server (idx-journal only) probe; operator's verbatim original
- `.planning/phases/09-analysis-pipeline/spike3/r3.stderr.txt` — empty; operator's verbatim original
- `.planning/phases/09-analysis-pipeline/spike3/summary.json` — machine-readable per-probe ok/tokens/cost plus `claude_version` and `probed_at`; operator's verbatim original
- `policy/IPS.md` — LLM Run Ceilings section revised: per-agent 100,000 -> 210,000, per-run 600,000 -> 1,260,000, monthly 6,000,000 -> 12,600,000 tokens; `As of` 2026-08-25 -> 2026-08-26; per-agent USD circuit-breaker unchanged at $1.50; original derivation prose preserved with a new "Revised 2026-08-26 after Spike 3 measurement" paragraph appended
- `engine/tests/test_budget_gate.py` — `test_load_ceilings_against_real_ips`'s hard-coded expected ceiling values updated to match the authorized revision, with an inline comment pointing to the derivation

## Decisions Made

- **Spike 3 verdict is PASS** — the local-headless `claude -p` surface (D-01) is confirmed with real production-host evidence; no fallback surface (cloud Routines + OAuth connector, or Agent SDK over localhost) is needed for Phase 9.
- **Ceiling revision applied mechanically, not improvised** — measured `M = 174,889` tokens for the a-tier probe exceeded the 70,000-token assumption, so `per_agent = ceil((174889+30000)/10000)*10000 = 210,000`; `per_run = 6 * 210,000 = 1,260,000`; `monthly = 10 * 1,260,000 = 12,600,000`. The per-agent USD circuit-breaker stayed at $1.50 because neither probe's `total_cost_usd` ($0.1983 / $0.1970) exceeded it.
- **The single-server and two-server token counts are nearly identical** (174,237 vs 174,889) — most of the measured overhead is a fixed per-session floor (prompt/session/context scaffolding), not per-extra-MCP-server schema cost. This is recorded as a note for 09-11's dispatch design, since it means trimming the server set further is unlikely to reduce the floor much.
- **Evidence-provenance gap closed, not re-litigated** — the operator's earlier disclosure that four of five `spike3/` files had been reconstructed (not copied) in an isolated worktree is resolved by the operator supplying the real files (commit `c824257`); this continuation only updates the provenance note to reflect the resolved state and does not touch the VERDICT or ceiling numbers, which were already correct and unaffected by which copy of the files was present.

## Deviations from Plan

None in this continuation's scope (Task 3 recording). The plan's own Task 2 deviation (Rule 1 — updating `test_load_ceilings_against_real_ips`'s stale hard-coded expected values to match the authorized revision) was applied and committed in `73ebcd8`, prior to this continuation.

## Issues Encountered

None. The evidence-provenance gap disclosed in the prior session was a known, tracked condition (not a bug) and was resolved by the orchestrator swapping in the operator's verbatim files before this continuation began; this continuation's job was to reflect that resolution in `09-SPIKE3.md` and record sign-off.

## Verification

- `uv run pytest engine/tests/test_budget_gate.py -x` — **13 passed**, 0 failed. Confirms `policy/IPS.md`'s revised format still parses and the declared relations hold (`per_run == 6 * per_agent`, `monthly == 10 * per_run`, `per_agent >= 100000`).
- `uv run pytest engine/tests/ -q` — **1744 passed, 216 skipped**, exit code 0. The one line reading "1 snapshot failed. 10 snapshots passed." in the output is `syrupy`'s own internal bookkeeping tally from `test_formula_change_without_version_bump_is_caught` in `engine/tests/test_indicators.py` — a documented, intentional artifact of that test's design (it asserts a tampered snapshot does NOT match, which syrupy's terminal summary always counts as "1 snapshot failed" even though the Python-level `assert` passes). Not a regression; the full suite is green.
- Manually confirmed in `09-SPIKE3.md`: `## VERDICT` present, `**PASS**` on its own line, `## Measured MCP connection overhead` present, `## Ceiling decision` present, `PIPE-04` and `PIPE-17` both present, no empty Evidence-table cells.
- Manually confirmed all five `spike3/` files no longer carry any `_reconstruction_note` field and their token/cost figures reconcile exactly against the Evidence table (a-tier: `6 + 42271 + 132335 + 277 = 174889` tokens, `$0.198333`; r3: `6 + 42056 + 131934 + 241 = 174237` tokens, `$0.197033`).

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- Wave 5's agent definitions (`.claude/agents/*.md`, plan 09-09 and onward) are now unblocked — Spike 3's verdict is committed as evidence per the plan's `must_haves` gate.
- 09-11's `engine/analysis/dispatch.py` should carry forward the note that per-session MCP overhead is dominated by a fixed floor rather than per-server cost, since that shapes expectations for further ceiling tuning.
- No blockers remain from this plan. `policy/IPS.md`'s ceilings are live at the revised, evidence-backed numbers.

---
*Phase: 09-analysis-pipeline*
*Completed: 2026-08-26*
