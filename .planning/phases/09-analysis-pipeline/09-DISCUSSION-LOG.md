# Phase 9: Analysis Pipeline - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-25
**Phase:** 09-analysis-pipeline
**Areas discussed:** Execution surface for Spike 3, Agent roster scope & routing fallback, Pending-decision mechanism (PIPE-12), Token budget & miscalibration gate

---

## Execution surface for Spike 3

| Option | Description | Selected |
|--------|-------------|----------|
| Local: headless Claude Code / Agent SDK via launchd | Reuses the launchd job Phase 7 already installed and today's stdio .mcp.json unchanged — no network exposure, no approval-prompt risk, no OAuth conversion. idx-journal already git-pushes after each commit, so this is a drop-in extension of the existing local pipeline. | ✓ |
| Cloud: Claude Code Routines + OAuth connector | Managed infra, runs even if the operator's machine is off. Requires converting idx-data/idx-journal to a publicly-reachable OAuth-authenticated remote transport and switches billing to subscription usage. | |
| Cloud: Claude Code Routines + committed .mcp.json | Simplest server-side, but hits the documented enableAllProjectMcpServers untrusted-folder caveat flagged as an unresolved risk in STACK.md. | |

**User's choice:** Local execution via headless Claude Code / Agent SDK invoked by launchd.

**Follow-up: Runtime (CLI vs SDK)**

| Option | Description | Selected |
|--------|-------------|----------|
| Headless Claude Code CLI | No new dependency; subagents work exactly as designed; billing draws on the existing subscription. | ✓ |
| Python Claude Agent SDK | Direct Anthropic API billing, more programmatic control, but a new dependency and a separate cost stream. | |

**User's choice:** Headless Claude Code CLI.

**Follow-up: Timing (synchronous vs staged)**

| Option | Description | Selected |
|--------|-------------|----------|
| Synchronous, same run | One launchd invocation, one script; brief renders after the thesis-status update. | ✓ |
| Separate step, signaled after P0 | Matches blueprint §7.4's two-stage picture; more moving parts (handoff file/flag, second job). | |

**User's choice:** Synchronous, same run.

**Notes:** Confirmed via code inspection that `mcp_servers/idx_journal/tools/writes.py:156` (`_push_tolerantly`) already pushes every commit to `main`, which is what made the local-execution path a real (not just simpler) option rather than a compromise.

---

## Agent roster scope & routing fallback

**Q1: Roster scope**

| Option | Description | Selected |
|--------|-------------|----------|
| Yes — A2, A4, A5, R3 only | Matches PROJECT.md's M3 list exactly. | ✓ |
| Also build A1 (fundamentals) | Expands scope beyond PROJECT.md's stated M3 list. | |

**User's choice:** A2, A4, A5, R3 only — no scope expansion.

**Q2: Liquidity/Risk-flag routing (A3+D2 don't exist)**

| Option | Description | Selected |
|--------|-------------|----------|
| Skip the LLM pipeline entirely | These triggers already bypass suppression and appear in the brief via the existing deterministic path. | ✓ |
| Route to A2 or A4 as a substitute | Dispatches an analyst anyway using the nearest available one. | |

**User's choice:** Skip the LLM pipeline entirely for Liquidity/Risk-flag classes.

**Follow-up: T_FILING and T_STALE edge cases**

| Option | Description | Selected |
|--------|-------------|----------|
| T_FILING→A4, T_STALE→skip | T_FILING is disclosure-adjacent (A4 can handle it without P2's earnings machinery); T_STALE is a data-quality signal, not an analysis trigger. | ✓ |
| Both skip the LLM pipeline | Treat T_FILING the same as Liquidity/Risk — no analyst until P2 exists. | |

**User's choice:** T_FILING → A4, T_STALE → skip.

---

## Pending-decision mechanism (PIPE-12)

**Q1: Storage mechanism**

| Option | Description | Selected |
|--------|-------------|----------|
| New EventType: PENDING_DECISION | Stays inside the existing append_event vocabulary and journal schema. | ✓ |
| Separate ledger/pending_decisions.jsonl | Dedicated queue file, purpose-built for "awaiting resolution" items. | |

**User's choice:** New EventType: PENDING_DECISION.

**Q2: Resolution mechanism**

| Option | Description | Selected |
|--------|-------------|----------|
| Plain commit_decision() call closes it | The operator reviews and calls the existing tool; the later commit is itself the resolution signal. | ✓ |
| New resolve_pending_decision() tool | Dedicated tool that explicitly closes the pending item. | |

**User's choice:** Plain commit_decision() call closes it.

**Q3: Surfacing until resolved**

| Option | Description | Selected |
|--------|-------------|----------|
| Keep surfacing until resolved | Matches the project's core value; brief checks for open PENDING_DECISION events with no later commit_decision. | ✓ |
| Surface once, operator tracks manually | Simpler, but risks the exact failure mode the project is designed to prevent. | |

**User's choice:** Keep surfacing until resolved.

---

## Token budget & miscalibration gate

**Q1: How the pre-run spend check works given subscription billing**

| Option | Description | Selected |
|--------|-------------|----------|
| Parse CLI's own usage/cost JSON output | `claude -p --output-format json` reports token counts and estimated cost per invocation; write into RunLogRow.token_usage, sum trailing month, abort if it would exceed IPS.md ceiling. | ✓ |
| Track a fixed per-run token budget only | Skip cost estimation; cap total tokens per run using raw token counts, no dollar conversion. | |

**User's choice:** Parse CLI's own usage/cost JSON output.

**Q2: Per-run ceiling**

| Option | Description | Selected |
|--------|-------------|----------|
| 100k tokens per run (Claude decides exact figure) | Comfortably above blueprint §12.4's 30-60k estimate for 2 analysts + R3; revisit once real run data exists. | ✓ |
| I'll specify the number | Operator picks a different concrete ceiling. | |

**User's choice:** 100k tokens per run, Claude's discretion on exact figure going forward.

**Q3: Reconciling the 20% KPI vs 30% circuit-breaker discrepancy**

| Option | Description | Selected |
|--------|-------------|----------|
| 20% = watch, 30% = hard gate | Keep both numbers with distinct meanings — one informational KPI, one automated circuit-breaker. | ✓ |
| Single threshold, pick one number | Collapse to one number used for both purposes. | |

**User's choice:** 20% = watch (KPI), 30% = hard gate (circuit-breaker) — kept distinct.

**Q4: Miscalibration report filing and blocking behavior**

| Option | Description | Selected |
|--------|-------------|----------|
| Committed markdown report, log-only | Dated file summarizing over-firing tickers/trigger classes; does not block future runs. | ✓ |
| Report + auto-suspend LLM dispatch for that ticker | Same report, plus stops dispatching analysts for the offending ticker until acknowledged. | |

**User's choice:** Committed markdown report, log-only — no auto-suspend.

---

## Claude's Discretion

- Exact wording/structure of the `PENDING_DECISION` open-items query in the brief
- Precise per-run token ceiling constant beyond the 100k starting point
- Vocabulary-check word list and disconfirming-evidence section structure (not raised as a discussion area — build per blueprint §8.2/PIPE-07/PIPE-10 and research/ARCHITECTURE.md §A3's three-layer enforcement mechanism)
- Data-gap tiering inside analyst artifacts — reuse Phase 6's STRUCTURAL/DEGRADED/BLOCKING taxonomy

## Deferred Ideas

None — discussion stayed entirely within Phase 9's scope.
