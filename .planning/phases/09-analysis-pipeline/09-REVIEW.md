---
phase: 09-analysis-pipeline
reviewed: 2026-08-26T23:30:00Z
depth: standard
files_reviewed: 20
files_reviewed_list:
  - .claude/agents/a2.md
  - .claude/agents/a4.md
  - .claude/agents/a5.md
  - .claude/agents/r3.md
  - engine/analysis/artifact_io.py
  - engine/analysis/budget.py
  - engine/analysis/citation_resolver.py
  - engine/analysis/cli_result.py
  - engine/analysis/cooling_off.py
  - engine/analysis/dispatch.py
  - engine/analysis/miscalibration.py
  - engine/analysis/pending.py
  - engine/analysis/routing.py
  - engine/checks/analysis_artifacts.py
  - engine/schema/analysis_artifact.py
  - engine/schema/routing.py
  - mcp_servers/idx_data/tools/corporate.py
  - mcp_servers/idx_data/tools/market.py
  - mcp_servers/idx_data/tools/peers.py
  - mcp_servers/idx_journal/tools/writes.py
  - policy/IPS.md
  - policy/routing.yml
  - scripts/daily_engine.py
  - scripts/spike3_probe.py
findings:
  critical: 0
  warning: 5
  info: 8
  total: 13
status: issues_found
---

# Phase 09: Code Review Report

**Reviewed:** 2026-08-26
**Depth:** standard (8-angle multi-agent fan-out, run twice)
**Status:** issues_found

## Note on how this report was produced

The automated code-review skill was invoked twice against this phase's diff. Both times, all 8
finder angles (correctness line-scan, removed-behavior audit, cross-file tracer, reuse,
simplification, efficiency, altitude, CLAUDE.md conventions) completed and reported real findings,
but the skill's own adversarial-verification and compile step was interrupted before it could
produce a final report — both invocations were cut short by a session re-entry that appears to
tear down the fork's background state. Rather than trigger a third attempt at the same expensive
fan-out, this report is a manual synthesis of the 16 finder-agent transcripts collected across both
runs (34 raw findings total before dedup), weighted by cross-confirmation: a finding independently
reported by 2+ angles or across both runs, or reproduced with an executable test by a finder agent,
is treated as high-confidence and listed as a **Warning**; single-angle findings are listed as
**Info**. This did not go through the skill's own adversarial refutation pass, so treat Warnings as
strong leads rather than fully adjudicated verdicts — worth a look, not a re-open of Phase 9's
sign-off.

## Summary

Phase 9's pipeline is well-built and its own architectural boundaries (four-plane separation, A/R-tier
enforcement, journal-as-sole-writer, fail-closed budget gate) held up under review — the CLAUDE.md
conventions angle found **zero violations** in both runs across all 35 changed files. The real
findings cluster in two places: (1) two genuine correctness bugs, both reproduced empirically, that
would surface in ordinary operation rather than edge cases; and (2) a per-agent token ceiling
(`policy/IPS.md`'s documented 210,000-token limit) that is parsed but never actually enforced,
alongside a related accounting gap where a budget-exhausted agent call silently records `tokens=0`.
None of these are security issues and none contradict the real end-to-end run's success (that run's
figures — 1,232,291 tokens across 5 agent calls, well under both the run and per-agent ceilings —
would not have been affected by the enforcement gap). A long tail of reuse/simplification/efficiency
observations is included as Info for future cleanup, not because any of them are urgent.

## Warnings

### WR-01: `citation_resolver.py`'s uncited-number scan drops unit suffixes that citation values carry

**File:** `engine/analysis/citation_resolver.py:220-221`
**Confirmed:** reproduced empirically by two independent finder agents (run 2, angles A and C)
**Issue:** `_NUMERIC_TOKEN` (used by `uncited_numbers()`, PIPE-08's gate) does not recognize the
`k|m|bn|tn` unit suffixes that `_NUMBER` (used to parse citation/finding values) does. A prose
figure like `"Rp5.2tn"` is captured as `"Rp5.2"` (unit lost), so it no longer matches a citation
that correctly cites the same figure as `value="Rp5.2tn"`.
**Failure scenario:** R3 writes a fully-correct, fully-cited synthesis that repeats a cited IDR
figure using thousand/million/billion/trillion shorthand — a routine convention for IDX market
caps and revenues. `uncited_numbers()` reports the shorthand figure as uncited, `verify_synthesis`
sets `ok=False`, and `write_analysis_artifact` raises `ToolError`, blocking a legitimately-cited
artifact from ever being committed. No test in `engine/tests/test_citation_resolver.py` exercises
this suffix class.
**Fix:** Extend `_NUMERIC_TOKEN` to recognize the same `k|m|bn|tn` suffix alternation `_NUMBER`
already has, and add a golden test for a cited shorthand figure.

### WR-02: `open_pending_decisions()` can leave a resolved PENDING_DECISION showing as open forever

**File:** `engine/analysis/pending.py:108-118`
**Confirmed:** reproduced empirically (run 2, angle A) against a synthetic event log
**Issue:** The module's own docstring defines a `PENDING_DECISION` row as open "when no `DECISION`
row appears AFTER it." But when a second `PENDING_DECISION` supersedes a first, the first is
flushed into the open-results list immediately, before the loop has seen whether a later `DECISION`
row resolves the whole chain.
**Failure scenario:** A position's event log has `PENDING_DECISION` (day 1), `PENDING_DECISION`
(day 2), `DECISION` (day 3, the operator's actual resolution). The day-1 entry is still returned as
open by `open_pending_decisions()` even though day 3's `DECISION` resolves it — the daily brief's
"Open pending decisions" section (PIPE-12) keeps showing an already-resolved thesis-status change
indefinitely.
**Fix:** Defer classifying a superseded row until the whole event log has been scanned; only rows
still open after a full pass (no later `DECISION`) belong in the result.

### WR-03: `policy/IPS.md`'s per-agent token ceiling is parsed but never enforced

**File:** `engine/analysis/budget.py:55`, `engine/analysis/dispatch.py:297-369`
**Confirmed:** independently reported 3+ times across both runs (efficiency angle, cross-file
tracer in both runs, altitude angle)
**Issue:** `BudgetCeilings.per_agent_tokens` is parsed from IPS.md's "Per-agent token ceiling:
210,000 tokens" line and asserted-correct-on-parse by tests, but no code path anywhere compares a
single agent's actual token spend against it. Only `ceilings.per_agent_usd` (a dollar
circuit-breaker passed as `--max-budget-usd` to the CLI) and `ceilings.per_run_tokens` (the
cumulative total across the whole run, checked after each call) are enforced.
**Failure scenario:** A single agent call whose token spend is high relative to its dollar cost
(e.g., heavy prompt-cache reads, which are token-expensive but dollar-cheap) can blow past the
documented 210,000-token per-agent figure without tripping any gate, as long as the USD breaker and
cumulative per-run total aren't separately exceeded. The policy value is currently decorative.
**Fix:** Add a per-call check of `AgentCall.tokens` against `ceilings.per_agent_tokens` inside
`dispatch()`'s success path, raising the same class of error the USD breaker does on overshoot.

### WR-04: A budget-exhausted or permission-denied agent call is recorded as spending zero tokens

**File:** `engine/analysis/cli_result.py:82`, propagating through `dispatch.py` and
`scripts/daily_engine.py::_build_run_log_row`
**Confirmed:** single-angle (run 2, cross-file tracer), but well-evidenced with a specific call chain
**Issue:** `parse_cli_result` raises `AgentBudgetExhausted`/`AgentPermissionDenied` before it
reaches the code that reads the CLI's `usage` block, even when that JSON envelope has real token
figures. `dispatch()`'s exception handler then records `AgentCall(tokens=0, cost_usd=0.0, ...)`.
**Failure scenario:** An agent call runs close to its `--max-budget-usd` ceiling and the CLI
returns a `budget_exhausted` result with a populated `usage` block — real tokens were spent, but
they vanish from `DispatchOutcome.total_tokens`, which is exactly the figure
`budget.py::trailing_month_tokens` sums for PIPE-15's monthly ceiling. The scenario this
contradicts is precisely the one the ceiling exists to catch: heavy real spend from an
over-budget agent becomes invisible to the monthly gate.
**Fix:** Read `usage`/`total_cost_usd` from the payload before the terminal-reason branch, or in
the exception handler, so a budget-exhausted call still reports its real spend.

### WR-05: `get_peers`'s sibling-entry filter treats a missing `status` inconsistently with `name`/`last_reviewed`

**File:** `mcp_servers/idx_data/tools/peers.py:111`
**Confirmed:** independently reported 3 times across both runs (removed-behavior angle in both
runs, altitude angle)
**Issue:** A malformed sibling frontmatter file missing `name` or `last_reviewed` is correctly
excluded from the peer set (`continue`d). A sibling missing `status` instead gets
`metadata.get("status", "")` — silently included with a blank status rather than excluded.
**Failure scenario:** `positions/XYZR.md` has a partially-edited or corrupted frontmatter block
missing `status:`. `get_peers` for a same-sector ticker now includes XYZR with `status=""`,
indistinguishable from an intentionally-blank state, instead of surfacing the malformed file the
way the other two required fields do.
**Fix:** Apply the same `if ... is None: continue` guard to `status` that `name`/`last_reviewed`
already have.

## Info

### INFO-01: R3's dispatch-cap escalation isn't wired into the brief as its own docstring claims

`engine/analysis/routing.py`'s docstring states a PIPE-03 collision (>2 trigger classes for one
ticker) "surfaces as a deterministic `escalated=True` row that plan 09-12 renders into the brief's
decisions-needed section" — but `DispatchOutcome.escalated`/`TickerDispatch.escalated` is never
threaded into `BriefInputs`; it's currently visible only via the generic `## Errors` bullet list in
`reports/status.md`, not the daily brief's decisions-needed section. (Cross-file tracer, run 1.)

### INFO-02: `.claude/agents/r3.md`'s prompt omits required schema fields

`AnalysisArtifact` requires `findings`/`data_gaps`/`data_confidence`/`data_asof`/`sources`
non-empty for every `agent_id` including R3, but `r3.md`'s "What to write" section only mentions
`thesis_status`/`disconfirming_evidence`/`citations`. Mitigated by the MCP tool's own schema being
visible to the model, but a session that follows the prose literally risks a `ValidationError` on
`write_analysis_artifact` with tokens already spent and nothing persisted. (Cross-file tracer, run 1.)

### INFO-03: `_cooling_off_map`'s per-ticker exception handler fails open, by design — worth reconsidering

`scripts/daily_engine.py:319`'s `except Exception: continue` is explicitly documented (the
function's own docstring) as intentional — a bad `last_reviewed` on one position must not silence
cooling-off evaluation for every other ticker. Verified against the current code: this is not an
oversight. But the specific consequence — a ticker with a data error gets *no* cooling-off
constraint (dispatches normally) rather than being conservatively treated as still-cooling — sits
oddly next to `budget.py`'s explicit fail-closed precedent elsewhere in this same phase, and the
swallowed exception never reaches `DailyRunOutcome.errors`, so an operator has no visibility when
this fires. Worth a design review, not necessarily a code change. (Line-by-line + removed-behavior
angles, run 1; re-verified by cross-file tracer, run 2, which concluded it's intentional.)

### INFO-04: `report` column in the pending-decisions brief table isn't pipe-escaped like `note`

`engine/brief/render.py`'s `_section_pending_decisions` escapes the `note` column via
`_escape_cell` but renders `report_path` verbatim — a report path containing a literal or escaped
pipe character (round-tripped from the same event-log data `note` comes from) could corrupt the
brief's markdown table. (Line-by-line angle, run 1.)

### INFO-05: The A-tier/R-tier agent-id vocabulary is independently declared 2–3 times

`dispatch.py::_AGENT_IDS`, `routing.py::DISPATCHING_ANALYSTS`, and
`analysis_artifact.py::ANALYST_IDS` all separately enumerate the same value set, and R3 itself is
represented only as a bare `"R3"` string literal compared with `==`/`!=` at 8+ call sites across 6
files — notable because both new schema modules' own docstrings state the project's principle that
a vocabulary "must never be a second copy." One new agent added in M4 requires updating multiple
independent sites to stay in sync. (Altitude + reuse angles, both runs.)

### INFO-06: The git "stage → check empty diff → commit" idiom is reimplemented 3–4 times

`mcp_servers/idx_journal/tools/writes.py::write_analysis_artifact`,
`engine/analysis/miscalibration.py::write_miscalibration_report`, and
`scripts/daily_engine.py::_persist_run_log` each hand-roll the same sequence `write_with_cas`
already implements in `engine/journal/cas.py`. Similarly, the markdown-cell-escaping one-liner is
triplicated verbatim across `writes.py`, `artifact_io.py`, and `render.py`. A future fix to either
pattern requires finding and patching every copy. (Reuse + simplification angles, both runs.)

### INFO-07: Several avoidable redundant reads/round-trips in the daily run's hot path

`policy/routing.yml` is loaded twice in `_llm_analysis_step` (once via `load_escalation_stats`'s
default, once explicitly for `plan_dispatch`); `positions/*.md` is globbed and parsed up to three
times in one `run_date` call (risk engine, `_cooling_off_map`, `load_open_pending_decisions`); the
trading-day range is requeried once per dispatched ticker inside the cooling-off loop instead of
once per run; each committed artifact triggers its own `git push` rather than one batched push at
the end of the run; and analyst subprocesses for a given ticker (and across tickers) dispatch
strictly sequentially despite having no data dependency on each other, so wall-clock scales with
total agent count rather than the dependency-chain depth. None are correctness bugs; all compound
with watchlist size. (Efficiency angle, both runs.)

### INFO-08: Cooling-off and escalation-rate thresholds are hardcoded, unlike this same phase's token ceilings

`COOLING_OFF_TRADING_DAYS`, `ESCALATION_RATE_KPI`, `ESCALATION_RATE_GATE`,
`ESCALATION_WINDOW_TRADING_DAYS`, and `MIN_EVALUATED_DAYS_FOR_GATE` are Python module constants,
while this same phase's LLM token ceilings were deliberately moved into `policy/IPS.md` specifically
so an operator can retune them with a reviewable git diff instead of a code change. Retuning the
escalation gate after real-world experience (its whole purpose) currently requires a redeploy.
(Altitude angle, both runs.)

## What's Not a Problem

CLAUDE.md conventions: zero violations found across all 35 changed files, in both runs. The
four-plane boundary, A/R-tier enforcement (`_hard_rules` validator + CI re-check +
process-isolation via tool allowlists), journal-as-sole-writer, journal-unreachable-aborts, and
`ruamel.yaml`-not-PyYAML conventions all held up under direct inspection. The escalation-rate
fail-open gate (PIPE-16, distinct from WR-03/INFO-03) is explicitly documented as an intentional
"fails open, not closed" design choice with its own inline rationale — reviewed, not flagged as a
defect. The `corporate.py`/`market.py` truncation-flag rewrites in this diff are themselves
correctness fixes for a pre-existing off-by-one, not regressions.
