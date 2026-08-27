---
id: SEED-001
status: dormant
planted: 2026-08-27
planted_during: Phase 9 (analysis-pipeline) close-out, v1.0 milestone
trigger_when: Start of v2 milestone planning, after M4 (debate tier) and M5 (feedback/calibration loop) are built and there is real calibration data (Brier scores / hit rate) from the v1.0 prediction ledger showing the existing rating process is trustworthy
scope: Large
---

# SEED-001: Weekly stock screener (blueprint M6 / P4)

## Why This Matters

Everything shipped through v1.0 (Phases 1–9) is monitoring-only: it watches tickers you already
hold or are already watching (`positions/`, `watchlist/`) and produces theses/deltas on them. It
never surfaces a brand-new ticker you don't already know about. A weekly screener — scanning
candidate tickers beyond the current book, running a shallow A1/A2 pass, and shortlisting up to 3
for deeper coverage (blueprint §9.4, P4) — is the natural next step toward idea *generation*, not
just idea *monitoring*.

But the blueprint is explicit (§12.1) that idea generation must not scale before idea quality can
be measured: this project's whole philosophy is measured decision quality over accumulated
positions. Building a screener before M4 (debate tier: D1–D3/R1–R2) and M5 (feedback/calibration
loop — reading the prediction ledger and writing `policy/lessons.md`) exist would mean generating
more calls before there's any track record proving the existing calls are good. The blueprint's own
sequencing table states this directly: "Debate (M4) before screener (M6)" and "Feedback loop (M5)
before screener (M6) — otherwise you scale idea generation before you can measure idea quality."

The hard rule the screener must satisfy whenever it IS built: it must be able to return zero ideas.
A screener that always fills its template is manufacturing candidates — instrument
`nothing_qualified`, and if it never fires in 12 weeks, the threshold is wrong.

## When to Surface

**Trigger:** Start of v2 milestone planning, after M4 and M5 are built and there is real
calibration data (Brier scores / hit rate) from the v1.0 prediction ledger showing the existing
rating process is trustworthy.

This seed should be presented during `/gsd-new-milestone` when the milestone scope matches any of
these conditions:
- The new milestone explicitly scopes M4 (debate tier) and/or M5 (feedback/calibration loop)
- The new milestone mentions "new ideas," "screener," "expanding the watchlist," or "finding new
  tickers" as a goal
- The prediction ledger (`ledger/predictions.jsonl`) has accumulated enough graded predictions to
  compute a real Brier score / hit rate, and that calibration data is being reviewed as part of
  scoping the next milestone

Do NOT surface this seed for a milestone that doesn't yet include M4/M5 — planting a screener
before the debate tier and calibration loop exist would repeat exactly the sequencing mistake this
seed exists to prevent.

## Scope Estimate

**Large** — the blueprint scopes this as its own milestone (M6, target 1–2 weeks), not a phase
within an existing one. It needs: a candidate-universe definition (beyond the current ~7-ticker
watchlist/positions set), a shallow-analysis pass reusing A1/A2's evidence-extraction pattern but
over many tickers instead of one, a `nothing_qualified` circuit breaker with real instrumentation,
a new weekly cron distinct from the existing daily `launchd` job, and its own rubric
(`screener.md`, already named as a placeholder in `engine/tests/test_policy_docs.py::RUBRIC_FILES`).

## Breadcrumbs

Related code and decisions found in the current codebase:

- `IDX_RESEARCH_BLUEPRINT.md:731` — P4 Weekly Screener row in the pipeline table (A1/A2 shallow →
  P3 on shortlist ≤3, cron Sat 09:00, medium priority)
- `IDX_RESEARCH_BLUEPRINT.md:797` — §9.4 "Weekly screener (P4)" full design section, including the
  `[HARD RULE]` on returning zero ideas
- `IDX_RESEARCH_BLUEPRINT.md:867` — `weekly-screener` cron entry, Sat 09:00 WIB → P4
- `IDX_RESEARCH_BLUEPRINT.md:991` — "M6 — Screener (target: 1–2 weeks)" milestone definition and
  exit criteria ("the screener returns zero ideas at least once in the first eight weeks")
- `IDX_RESEARCH_BLUEPRINT.md:1007-1008` — explicit sequencing table: debate (M4) before screener
  (M6); feedback loop (M5) before screener (M6)
- `.planning/PROJECT.md:72,105,156` — Out of Scope entry and the "Scope this milestone to M0–M3"
  Key Decision, both naming the screener as deferred
- `engine/tests/test_policy_docs.py:273` — `RUBRIC_FILES` list already includes a `"screener.md"`
  placeholder alongside `initial.md`/`delta.md`/`earnings.md`/`risk-sweep.md`
- `mcp_servers/idx_data/tools/peers.py:25` — `get_peers`'s docstring notes "a real peer dataset is
  M6 (screener) scope and is deliberately out" of the current thin, self-declared peer set
- `.planning/phases/999.1-fundamental-ratio-computation-nim-casa-credit-cost-net-geari/` — backlog
  item 999.1, a separate and unrelated gap (fundamental ratio computation for existing holdings),
  surfaced in the same Phase 9 close-out session but not connected to the screener

## Notes

Raised by the operator directly during Phase 9's close-out conversation, after asking whether a
"weekly stock recommendation feature" was enabled (it is not, and nothing beyond these placeholder
references currently exists). The operator explicitly wants this deferred to a v2 milestone rather
than worked now, which matches the blueprint's own sequencing intent — this seed exists so that
intent isn't lost by the time v2 planning starts.
