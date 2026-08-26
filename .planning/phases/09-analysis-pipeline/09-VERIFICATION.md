---
phase: 09-analysis-pipeline
verified: 2026-08-26T16:37:22Z
status: passed
score: 5/5 roadmap success criteria verified; 18/18 PIPE requirements satisfied
overrides_applied: 0
---

# Phase 9: Analysis Pipeline Verification Report

**Phase Goal:** On a triggered day, isolated analysts extract evidence and a research manager
synthesizes a thesis status — with structural guarantees that an analyst cannot rate, a
researcher cannot invent a fact, and nothing reaches state except through the journal.
**Verified:** 2026-08-26T16:37:22Z
**Status:** passed
**Re-verification:** No — initial verification

## Method

This verification combined three sources of evidence, cross-checked against each other rather
than trusting any one in isolation:

1. **Static verification** — read every module named in the 14 plans' `must_haves`, confirmed
   every declared export/artifact exists and is substantive (not a stub), and manually traced
   every `key_link` import by grepping the actual source (the automated `gsd-tools verify
   key-links` check reported 15/22 links as unverified — spot-checking every one of those by
   hand found the pattern-matcher was producing false negatives on multi-line/parenthesized
   import statements; every import it flagged as missing was in fact present. See "Tooling note"
   below).
2. **Dynamic verification** — ran the phase's full test suite (11 files, 86 tests, 2 intentionally
   skipped live-CLI tests) and the CI-equivalent `engine.checks.analysis_artifacts` command
   directly; all passed.
3. **Real-world evidence** — cross-checked `09-SIGNOFF.md` (a real `claude -p` end-to-end run on
   2026-06-15 production-shaped data, operator-reviewed and accepted) and `09-SPIKE3.md` (the
   MCP-reachability spike, PASS) against the actual committed artifacts (`analysis/BBCA/...`,
   `analysis/CBDK/...`, `positions/BBCA.md`, `positions/CBDK.md`, `reports/daily/2026-06-15.md`,
   `ledger/run_log.jsonl`) and `git log`, confirming the sign-off's claims match what is actually
   in the repository.

`09-REVIEW.md`'s findings (5 warnings, 8 info, 0 critical) were cross-referenced against the
must-haves below; see "Review findings assessed against must-haves" for the disposition of each
warning.

## Goal Achievement

### Observable Truths (ROADMAP Success Criteria)

| # | Truth | Status | Evidence |
|---|---|---|---|
| 1 | Spike 3 resolved before any agent definition written; scheduled run reaches both MCP servers, lands a commit, no blocking approval prompt | VERIFIED | `09-SPIKE3.md` VERDICT: PASS, evidence files in `spike3/` confirmed as operator-verbatim (not reconstructed). Confirmed again by the real run: `git log` shows real commits (`9b50445`, `1283b3d`, `e02777e`, `0d64ca9`, `25f5e62`, `4e7c808`, `7e960fe`, `775c2ae`, `b169702`) landed with the operator reporting no approval prompt. |
| 2 | Empty trigger set dispatches/spends nothing; routing by testable rule file; ≤2 analysts/ticker, escalate at 3; abort on budget breach | VERIFIED | `engine/analysis/dispatch.py:264-269` returns before `load_agent_specs` on an empty plan (`test_dispatch_empty_plan_spawns_nothing`). `policy/routing.yml` has exactly 9 rows (one per `TriggerClass`), validated at load (`engine/schema/routing.py`, `test_schema_complete_validator_raises_on_missing_class`). `engine/analysis/routing.py::plan_dispatch` caps at `MAX_ANALYSTS_PER_TICKER = 2` and escalates with zero dispatch above that (`test_escalation_cap`). `engine/analysis/budget.py::assert_budget_available`/`assert_run_within_ceiling` abort before/during a run (`test_assert_budget_available_raises_when_already_at_ceiling`, `test_dispatch_stops_at_per_run_ceiling`). Real run: BBCA fired 2 trigger classes → dispatched exactly A2+A4 (the cap, not exceeded). |
| 3 | Rating/valuation vocabulary blocked; empty data-gaps blocked; analysts isolated; every figure has an as-of date | VERIFIED | `engine/schema/analysis_artifact.py::_hard_rules` raises `ValueError` on any `RATING_LITERALS`/`VALUATION_PHRASES` hit (A-tier) or `RATING_LITERALS` hit (R3); `data_gaps: Field(min_length=1)` makes an empty list structurally unconstructible; `Finding.as_of: dt.date` has no default. Isolation: no `.claude/agents/{a2,a4,a5}.md` grants `read_analysis_artifacts`; `dispatch.py` launches one OS subprocess per agent with no shared session; R3 is launched with `.claude/mcp-configs/r3.json` (`idx-journal` only) + `--strict-mcp-config`. `uv run python -m engine.checks.analysis_artifacts` re-run against the real committed artifacts: exit 0. |
| 4 | Every synthesis claim cited; numbers resolved/compared, not presence-checked; disconfirming evidence mandatory and non-empty | VERIFIED | `AnalysisArtifact._hard_rules` requires non-empty `citations` and non-empty `disconfirming_evidence` on R3. `engine/analysis/citation_resolver.py::resolve_citations` looks up the named `Finding.label` and compares `NumericValue(amount, unit)`, reporting `MISMATCH` on a wrong value even when the citation is to a real artifact (`test_citation_resolver.py`, unit-aware comparison confirmed by reading, e.g. `12.3% != 12.3`). Real run: both `r3.md` files have populated Citations tables (9 rows BBCA, 3 rows CBDK) and non-empty Disconfirming-evidence sections arguing the opposite of the stated status. |
| 5 | Thesis-status compare against stored thesis; INTACT appends event only; unresolved status change parks PENDING_DECISION; cooling-off honoured unless always-escalating; sustained high escalation files a report; orchestrator writes no file directly | VERIFIED | `mcp_servers/idx_journal/tools/writes.py::append_event` is the only path from R3 to `positions/*.md`; `UpdatePositionPatch` (used by `update_position`, not `append_event`) structurally excludes `rating`/`conviction`. `engine/analysis/cooling_off.py::evaluate_cooling_off` suppresses within 5 trading days unless `always_escalating`. `engine/analysis/miscalibration.py` gates at 30% over a 60-trading-day window with a 20-day minimum sample, filing `reports/miscalibration/YYYY-MM.md` and skipping dispatch (`_llm_analysis_step` gate 4). `dispatch.py`/`miscalibration.py`/`writes.py` write zero files directly for analysis/position state — every persisted change goes through `write_analysis_artifact`, `append_event`, or `journal_lock`-guarded aggregation writes. Real run: CBDK got exactly one appended `REVIEW` row with unchanged `rating`/`conviction`/`thesis_status` (commit `775c2ae`); BBCA got exactly one appended `PENDING_DECISION` row with unchanged frontmatter (commit `7e960fe`), surfaced in `reports/daily/2026-06-15.md`'s `## Open pending decisions`. |

**Score:** 5/5 ROADMAP success criteria verified.

### Requirements Coverage (PIPE-01..18)

| Requirement | Description (abridged) | Status | Evidence |
|---|---|---|---|
| PIPE-01 | Non-empty trigger set dispatches; empty does not | SATISFIED | `dispatch.py:264-269`; `test_dispatch_empty_plan_spawns_nothing` |
| PIPE-02 | Trigger class routes to analyst by rule file, not prose | SATISFIED | `policy/routing.yml`, `engine/schema/routing.py` completeness validator |
| PIPE-03 | ≤2 analysts/ticker; more escalates | SATISFIED | `routing.py::plan_dispatch` cap pass; `test_escalation_cap` |
| PIPE-04 | Analysts isolated, cannot read siblings' output | SATISFIED | Process-per-agent + tool omission + MCP scoping; `test_agent_isolation.py`; `09-SPIKE3.md` r3-scoped probe |
| PIPE-05 | No rating/recommendation/valuation — schema + vocabulary check | SATISFIED | `analysis_artifact.py::_hard_rules`, `RATING_LITERALS`/`VALUATION_PHRASES` |
| PIPE-06 | Every figure carries an as-of date | SATISFIED | `Finding.as_of: dt.date` (required, no default) |
| PIPE-07 | Empty data-gaps is a schema violation | SATISFIED | `data_gaps: Field(min_length=1)` |
| PIPE-08 | Synthesis cites every claim | SATISFIED | R3 `citations` non-empty enforced; `uncited_numbers()` scans prose — see WR-01 note below for a real edge-case bug in this scanner |
| PIPE-09 | Numeric citations resolved/compared, not presence-checked | SATISFIED | `citation_resolver.py::resolve_citations`, unit + value comparison |
| PIPE-10 | Mandatory non-empty disconfirming-evidence section | SATISFIED | `_hard_rules` R3 branch |
| PIPE-11 | Synthesis compares evidence to stored thesis, emits status | SATISFIED | R3 `thesis_status` required; real run emitted WEAKENED (BBCA) and INTACT (CBDK) |
| PIPE-12 | Unresolved status change routes to PENDING_DECISION | SATISFIED | `EventType` includes `PENDING_DECISION`; `pending.py::open_pending_decisions`; brief section wired in `engine/brief/load.py`/`render.py` — see WR-02 note below for a real edge-case bug in the open-item query |
| PIPE-13 | Intact thesis appends event, changes no rating | SATISFIED | `append_event` never touches frontmatter/`rating`; real run CBDK REVIEW confirmed byte-identical frontmatter |
| PIPE-14 | No action within 5 trading days unless always-escalating fired | SATISFIED | `cooling_off.py::evaluate_cooling_off`, calendar-oracle-based |
| PIPE-15 | Token spend checked pre-run, aborts per-run/per-month | SATISFIED | `budget.py::assert_budget_available`/`assert_run_within_ceiling`; real run 1,232,291/1,260,000 tokens, inside ceiling |
| PIPE-16 | Sustained high escalation rate files report instead of escalating | SATISFIED | `miscalibration.py`, `ESCALATION_RATE_GATE=0.30`, `MIN_EVALUATED_DAYS_FOR_GATE=20` |
| PIPE-17 | Orchestrator writes no file directly — journal is sole writer | SATISFIED | `dispatch.py`/`miscalibration.py` write no analysis/position file directly; `write_analysis_artifact`/`append_event` are the only paths; `check_journal` gate aborts before spend if unwritable |
| PIPE-18 | Date-stamped paths, rerun overwrites | SATISFIED | `artifact_rel_path` = `analysis/<ticker>/<date>/<agent>.md`; `write_analysis_artifact` takes no CAS token, explicit overwrite-on-rerun design; real run's artifacts follow this path convention |

All 18 PIPE requirements traced to concrete, working code and cross-confirmed by
`engine/tests/test_phase9_coverage.py`, which asserts every id is bound to a test file, a plan, a
CI step and `09-VALIDATION.md`'s test map (test passes).

**Note on REQUIREMENTS.md checkbox staleness:** `.planning/REQUIREMENTS.md` shows 16 of 18 PIPE
items still as `[ ]`/"Pending" (only PIPE-04 and PIPE-15 are checked) and `STATE.md`/`ROADMAP.md`'s
progress tables still read "Phase 9 ... 0/14 ... Planned". This is bookkeeping lag, not a code
gap — the plans themselves are all marked `[x]` complete in `ROADMAP.md`'s Phase 9 plan list, all
14 `*-SUMMARY.md` files exist, and the code audit above independently confirms every requirement
is satisfied in the actual codebase. Recommend updating these tracking tables as part of phase
close-out.

### Required Artifacts

All artifacts declared across the 14 plans' `must_haves.artifacts` exist, are substantive
(none are stubs — `gsd-tools verify artifacts` reports 14/14 plans at `all_passed=True`), and are
wired into their consumers (manually confirmed for every import the automated key-link checker
flagged — see Tooling note).

| Artifact | Status |
|---|---|
| `.claude/mcp-configs/r3.json`, `a-tier.json` | VERIFIED |
| `engine/analysis/cli_result.py` | VERIFIED |
| `scripts/spike3_probe.py` | VERIFIED |
| `policy/routing.yml`, `engine/schema/routing.py`, `engine/analysis/routing.py` | VERIFIED |
| `engine/schema/analysis_artifact.py`, `engine/analysis/artifact_io.py` | VERIFIED |
| `policy/IPS.md` `## LLM Run Ceilings`, `engine/analysis/budget.py`, `engine/analysis/cooling_off.py` | VERIFIED |
| `engine/analysis/miscalibration.py` | VERIFIED |
| `engine/analysis/citation_resolver.py` | VERIFIED |
| `.planning/phases/09-analysis-pipeline/09-SPIKE3.md`, `spike3/summary.json` | VERIFIED |
| `mcp_servers/idx_journal/tools/writes.py` (`write_analysis_artifact`, `PENDING_DECISION`) | VERIFIED |
| `.claude/agents/{a2,a4,a5,r3}.md`, `engine/tests/test_agent_definitions.py` | VERIFIED |
| `engine/analysis/pending.py`, `engine/brief/render.py` | VERIFIED |
| `engine/analysis/dispatch.py` | VERIFIED |
| `scripts/daily_engine.py` (`_llm_analysis_step`) | VERIFIED |
| `engine/checks/analysis_artifacts.py`, `.github/workflows/ci.yml`, `engine/tests/test_phase9_coverage.py` | VERIFIED |
| `.planning/phases/09-analysis-pipeline/09-SIGNOFF.md` | VERIFIED |

### Key Link Verification

Manually traced (see Method/Tooling note); every link declared in the 14 plans resolves to a
real import or a real call site:

| From | To | Via | Status |
|---|---|---|---|
| `scripts/spike3_probe.py` | `engine/analysis/cli_result.py` | `parse_cli_result` import | WIRED |
| `.claude/mcp-configs/a-tier.json` | `.mcp.json` | identical stdio server blocks | WIRED |
| `engine/schema/routing.py` | `engine/schema/trigger.py` | `TriggerClass` import | WIRED |
| `engine/analysis/routing.py` | `policy/routing.yml` | ruamel YAML load + Pydantic | WIRED |
| `engine/schema/analysis_artifact.py` | `engine/brief/gaps.py`, `engine/schema/position.py` | `GapTier`, `ThesisStatus` imports | WIRED |
| `engine/analysis/artifact_io.py` | `engine/journal/frontmatter_io.py` | `RuamelYAMLHandler` | WIRED |
| `engine/analysis/budget.py` | `ledger/run_log.jsonl` | `read_run_log` (call-site, not budget.py itself) | WIRED |
| `engine/analysis/cooling_off.py` | `engine/etl/calendar.py` | `from engine.etl import calendar` | WIRED |
| `engine/analysis/miscalibration.py` | `engine/analysis/routing.py` | `analyst_for`, `load_routing` import | WIRED |
| `engine/analysis/miscalibration.py` | `engine/journal/cas.py` | `journal_lock` | WIRED |
| `engine/analysis/citation_resolver.py` | `engine/schema/analysis_artifact.py` | `AnalysisArtifact`, `Citation` import | WIRED |
| `.planning/.../09-SPIKE3.md` | `policy/IPS.md` | ceiling revision | WIRED |
| `mcp_servers/idx_journal/tools/writes.py` | `engine/schema/analysis_artifact.py`, `engine/analysis/citation_resolver.py`, `engine/journal/cas.py` | direct imports + `journal_lock` | WIRED |
| `engine/tests/test_agent_definitions.py` | `engine/schema/routing.py` | `AnalystId` import | WIRED |
| `engine/brief/load.py` | `engine/analysis/pending.py` | `load_open_pending_decisions` import | WIRED |
| `engine/analysis/dispatch.py` | `engine/analysis/cli_result.py`, `engine/analysis/budget.py` | direct imports | WIRED |
| `scripts/daily_engine.py` | `mcp_servers/idx_journal/health.py`, `engine/analysis/dispatch.py` | `check_journal`, `dispatch` imports | WIRED |
| `engine/checks/analysis_artifacts.py` | `engine/schema/analysis_artifact.py` | indirectly via `artifact_io.parse_artifact` → `AnalysisArtifactAdapter` | WIRED |

**Tooling note:** `gsd-tools verify key-links` reported 15 of 22 declared links as unverified
(pattern not found). Manually grepping every flagged file's actual imports found all of them
present — e.g. `scripts/spike3_probe.py:22` has `from engine.analysis.cli_result import
AgentDispatchError, parse_cli_result` exactly matching the declared pattern. This appears to be a
false-negative in the automated checker (likely multi-line/comma-continued import handling), not
a real wiring gap. All 22 links were confirmed wired by direct source inspection.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|---|---|---|---|
| Full Phase 9 unit/integration suite (offline, stubbed subprocess) | `uv run pytest engine/tests/test_{routing,analysis_artifact,citation_resolver,agent_definitions,pending_decision,budget_gate,cooling_off,dispatch,miscalibration,phase9_coverage,write_analysis_artifact}.py -q` | 84 passed, 2 skipped (live-CLI, gated by design) | PASS |
| CI's third enforcement layer against real committed artifacts | `uv run python -m engine.checks.analysis_artifacts` | `analysis artifacts: OK`, exit 0 | PASS |
| Real committed analysis artifacts exist and match the E2E claims | `git log --oneline`, `find analysis -type f` | 5 artifact files + 2 journal event commits + 1 ledger commit, all present | PASS |

### Data-Flow Trace (Level 4)

Not applicable in the conventional sense (no rendered UI component consuming a data variable),
but the equivalent trace — real trigger data → real dispatch → real subprocess → real MCP write →
real git commit → real brief render — was independently confirmed end-to-end by the 2026-06-15
production run and its evidence chain (`ledger/run_log.jsonl` line 1, `git log`, the five
`analysis/**` files, the two `positions/*.md` event rows, `reports/daily/2026-06-15.md`). This is
stronger evidence than a synthetic data-flow trace would provide.

### Review findings assessed against must-haves

`09-REVIEW.md` found 0 critical, 5 warnings, 8 info. None were found to violate a must-have
literally as worded in the plans, but two are flagged here for near-term follow-up because their
practical exposure is broader than "Warning" might suggest on its own:

- **WR-01 (citation_resolver.py's uncited-number scan drops `k|m|bn|tn` unit suffixes).**
  Confirmed by direct code reading: `_NUMERIC_TOKEN`'s suffix alternation is `(?:%|x|bps|pp)?`,
  omitting `k|m|bn|tn` that `_NUMBER` (used for citation/finding parsing) recognizes. This means a
  correctly-cited R3 narrative figure written in IDR trillion/billion shorthand (routine for IDX
  market caps and revenues) gets flagged as "uncited" by `uncited_numbers()` even though a real
  citation covers it, causing `write_analysis_artifact` to refuse a valid, fully-cited synthesis.
  **This fails in the safe direction** — it can only cause false rejection of good work, never
  false acceptance of a hallucinated number — so it does not violate PIPE-08's or PIPE-09's core
  guarantee, and the real 2026-06-15 run did not use trillion/billion shorthand in its narratives
  (confirmed by grep), so it was not exercised. It is not yet listed in `RUNBOOK.md`'s Known
  Limits (Phase 9) section. Recommend fixing before the next real run touches a large-cap ticker
  whose narrative would naturally use "Rp5.2tn"-style figures — a straightforward regex fix,
  already scoped in `09-REVIEW.md`.
- **WR-02 (`open_pending_decisions()` can leave a resolved chain's first row open forever).**
  Confirmed by direct code reading of `engine/analysis/pending.py::open_pending_decisions`: a
  second `PENDING_DECISION` flushes the first into the open-results list immediately, before the
  loop has seen whether a later `DECISION` resolves the whole chain. Requires two consecutive
  unresolved `PENDING_DECISION` rows before a `DECISION` — not exercised by the real run (single
  `PENDING_DECISION` per ticker) and not covered by `test_pending_decision.py` (its
  `test_decision_between_two_pending_closes_only_the_first` test covers a different ordering: a
  `DECISION` between two `PENDING_DECISION`s, not two `PENDING_DECISION`s followed by one
  `DECISION`). **This also fails in the safe direction** — a resolved thesis-status change keeps
  showing in the brief rather than silently disappearing — so it does not create an unlogged
  rating change or lose a thesis; it is operator-visible noise, not a correctness violation of
  "never lose a thesis." Worth fixing, not blocking.
- **WR-03/WR-04 (per-agent token ceiling parsed but not enforced; a budget-exhausted call records
  0 tokens)** and **WR-05 (`get_peers`'s malformed-`status` inclusion)** were reviewed and found
  consistent with `09-REVIEW.md`'s own assessment: real, worth fixing, but non-blocking — the
  per-agent USD circuit-breaker (which IS enforced, live, via `--max-budget-usd`) and the
  per-run/monthly token ceilings (which ARE enforced) cover the abort guarantee PIPE-15 actually
  requires; `get_peers` is Phase-8 code exercised by this phase's agents but not itself a Phase-9
  deliverable.

None of these five warnings contradict a must-have's literal wording, and all five fail toward
*more* conservatism (blocking, over-showing, or under-crediting) rather than toward silently
producing wrong output or an unlogged state change — the failure direction CLAUDE.md's own
architecture cares most about avoiding.

### Human Verification Required

None. The phase's real end-to-end behavioral acceptance already happened and is documented in
`09-SIGNOFF.md`: the operator reviewed R3's full reasoning chain on both tickers, explicitly
assessed disconfirming-evidence quality and data-gap honesty, and signed off. This satisfies what
would otherwise be an unavoidable human-verification item for an LLM-driven synthesis pipeline.

### Gaps Summary

No gaps block phase goal achievement. All 5 ROADMAP success criteria and all 18 PIPE requirements
are satisfied by working, tested, and — for the core synthesis path — real-model-verified code.
Two real, narrow-scope bugs (WR-01, WR-02) were confirmed during this verification and are
recommended for near-term follow-up; both fail safe and neither is required by any must-have as
literally worded. Documentation staleness in `REQUIREMENTS.md`/`STATE.md`'s progress tables should
be corrected as part of phase close-out but is not a code gap.

---

_Verified: 2026-08-26T16:37:22Z_
_Verifier: Claude (gsd-verifier)_
