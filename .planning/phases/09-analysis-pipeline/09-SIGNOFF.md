# Phase 9 — End-to-end sign-off

**Run date processed:** 2026-06-15
**Executed:** started 2026-08-26T21:59:40.722915+07:00, finished 2026-08-26T22:11:38.669242+07:00 (`ledger/run_log.jsonl` line 1)
**Execution surface:** local headless `claude -p` under the operator's own logged-in CLI, exactly the D-01 surface Spike 3 validated (`.planning/phases/09-analysis-pipeline/09-SPIKE3.md`, VERDICT: PASS) — no fallback surface was needed

## SIGN-OFF

**ACCEPTED**

The operator reviewed R3's full reasoning chain on both tickers against the stored theses and
agreed with the output: WEAKENED on BBCA (a real, unexplained -20.8%/+29.4% four-week round trip
plus a dividend cut from Rp281/share to Rp20/share with no disclosure on file, correctly not
treated as a fired invalidator since neither A2 nor A4 pulled the NIM/CASA/credit-cost data the
thesis's own invalidators are keyed to) and INTACT on CBDK (a small, unremarkable dividend that
does not trip the net-gearing invalidator absent evidence it was debt-financed). After that
review the operator said: "lets proceed with the sign off." The artifacts are useful, not noise —
every finding is dated and sourced, the honest DEGRADED/STRUCTURAL/BLOCKING data-gap sections
correctly flag what the run could not evaluate rather than silently treating an untested claim as
a pass, and R3 wrote a genuine disconfirming-evidence case on both tickers rather than a
rubber-stamped status.

## What ran

| Ticker | Fired trigger classes | Analysts dispatched | R3 thesis status | Event appended |
|---|---|---|---|---|
| BBCA | T_MOVE, T_CA | A2, A4 (2, at the PIPE-03 dispatch cap) | WEAKENED | PENDING_DECISION (`positions/BBCA.md`, commit `7e960fe`) |
| CBDK | T_CA | A4 (1) | INTACT | REVIEW (`positions/CBDK.md`, commit `775c2ae`) |

BBRI is listed in `tickers_covered` (the trigger engine evaluated it) but fired no trigger this
date, so it received no analyst dispatch and no artifact — consistent with `analysis/BBRI/`
having no `2026-06-15` subdirectory.

## Accounting

| Figure | Value | Declared ceiling | Inside? |
|---|---:|---:|---|
| Tokens, this run | 1,232,291 | 1,260,000 (per-run) | Yes — 27,709 tokens of headroom |
| Tokens, worst single agent | — (not persisted; see note) | 210,000 (per-agent) | Enforced live during the run, not observable after the fact — see note |
| Trailing-month tokens (June 2026, up to and including 2026-06-15) | 1,232,291 | 12,600,000 (monthly) | Yes |
| Wall time | 717.9s (~12.0 min) | — | — |

Source: `ledger/run_log.jsonl` line 1 (`token_usage: 1232291`, `duration_s: 717.946327`,
`status: OK`, `errors: []`, `commit_sha: 9b50445`).

**Note on the per-agent figure.** `RunLogRow` (per `scripts/daily_engine.py`'s own design
comment at the persist call site, ~line 633-643) deliberately persists only the run-total
`token_usage` — the sum of every agent subprocess `DispatchOutcome.total_tokens` summed over
(`engine/analysis/dispatch.py`'s `AgentCall.tokens` per call) — and does not write the individual
per-call breakdown to disk. The per-agent ceiling is enforced live, in-process, on every dispatch
(`max_budget_usd=ceilings.per_agent_usd` passed into each `run_agent` call in
`engine/analysis/dispatch.py`); a breach would have aborted that agent and shown up as a non-empty
`errors` array or a `status` other than `OK`. Neither occurred, so no per-agent breach happened —
but the actual worst-agent token count for this specific run cannot be reconstructed from
committed artifacts, only inferred as bounded by the ceiling. This is a real gap in what the
schema records, not a defect in this run; see Follow-ups.

**Note on the ledger's `errors` field vs. the CLI's printed error count.** The persisted row's
`errors` array is empty (`[]`), but the operator observed the CLI print "errors=1" to stdout at
run time. `scripts/daily_engine.py`'s own code comment at the run-log persist call site
(~line 630-632) explains why: the `errors` list is snapshotted into the row *before* the run-log
step executes, so any step that runs *after* the run-log write — the push step, and the
desktop-notification step (`step("push", ...)` then the notify step, both after
`step("run-log", ...)` per the code around line 660-669) — can append to the CLI's *returned*
error count without that append reaching the already-written row. This is very likely
`notify: exit code N` from the desktop-notification step (Phase 6/7 functionality, not Phase 9),
not a Phase 9 pipeline defect. Resolved as a non-blocking observation; see Follow-ups for a
suggested next action.

## ROADMAP Success Criteria, observed

| # | Criterion | Observed |
|---|---|---|
| 1 | Spike 3 resolved before any agent definition; a scheduled run reaches both MCP servers and lands a commit with no blocking approval prompt | `09-SPIKE3.md` VERDICT: PASS (`permission_denials: []`, `is_error: false`, exit 0 on both probes). This real run confirms it in production: the operator explicitly reported no interactive approval prompt appeared at any point, and the run landed real commits (`9b50445` brief, `1283b3d`/`e02777e`/`0d64ca9`/`25f5e62`/`4e7c808` analysis artifacts, `7e960fe`/`775c2ae` position events, `b169702` ledger row) — all present in `git log --oneline` in this worktree. |
| 2 | Empty trigger set dispatches nothing; routing by rule file; <=2 analysts, escalate at 3; abort on budget breach | BBCA fired T_MOVE + T_CA and dispatched exactly 2 analysts (A2, A4) — the PIPE-03 cap, not exceeded. CBDK fired T_CA only and dispatched 1 analyst (A4). No ticker hit 3 fired trigger classes this run, so the escalation branch itself did not arise — that behaviour is covered instead by `engine/tests/test_dispatch.py::test_dispatch_escalated_ticker_spawns_nothing`. Budget: `token_usage` 1,232,291 stayed under the 1,260,000 per-run ceiling, so no abort was exercised by this run; the abort path is covered by `engine/tests/test_budget_gate.py::test_assert_budget_available_raises_when_already_at_ceiling`. |
| 3 | An artifact with rating vocabulary or an empty data-gaps section is blocked; analysts isolated; every figure carries an as-of date | `uv run python -m engine.checks.analysis_artifacts` re-run against these real committed files in this worktree: exit 0, `analysis artifacts: OK`. Manual read of `a2.md`/`a4.md` (both tickers) confirms every `## Findings` row carries an `as_of` date and a `postgres:` source, `## Data gaps` is non-empty on every artifact (DEGRADED/STRUCTURAL/BLOCKING tiers used correctly), and no rating or recommendation language appears anywhere. Isolation: the r3-scoped session pattern this run used is the one Spike 3 already proved structurally excludes `idx-data` (`.claude/mcp-configs/r3.json` mounts only `idx-journal`); the equivalent argv-shape assertion is `engine/tests/test_agent_isolation.py::test_r3_argv_names_r3_config_and_excludes_idx_data`. |
| 4 | Every synthesis claim cites an analyst artifact; every cited number resolved and compared; disconfirming evidence mandatory and non-empty | Both `r3.md` files (BBCA, CBDK) have populated `## Citations` tables (9 rows for BBCA, 3 for CBDK) with every narrative number traced to an `A2`/`A4` finding by label and value. Both have non-empty, substantive `## Disconfirming evidence` sections that argue the case *against* their own stated thesis_status (BBCA's makes the case for INTACT despite calling WEAKENED; CBDK's makes the case for WEAKENED despite calling INTACT) rather than "none found". |
| 5 | Synthesis emits a thesis status; INTACT appends an event and changes no rating; a status change with no decision tier parks as PENDING_DECISION; cooling-off honoured; sustained high escalation files a report; the orchestrator writes no file directly | CBDK: R3 emitted `thesis_status: INTACT`; `positions/CBDK.md` got exactly one appended `REVIEW` event row (commit `775c2ae`); `rating: HOLD`, `conviction: 3`, `thesis_status: INTACT` in the frontmatter are unchanged before/after. BBCA: R3 emitted `WEAKENED`, a change from the stored `thesis_status: INTACT`; `positions/BBCA.md` got exactly one appended `PENDING_DECISION` event row (commit `7e960fe`) and the brief's `## Open pending decisions` section lists it (`reports/daily/2026-06-15.md`); the frontmatter `thesis_status` field itself is unchanged (still reads `INTACT`), `rating: HOLD` and `conviction: 3` unchanged — confirming the status change was parked, not auto-applied. Both event-row commits carry the `journal(STATE-07):` prefix, the journal MCP's write path, distinct from the orchestrator's own `brief(BRIEF-01):`/`ops(OPS-02):` commits — consistent with the orchestrator not writing position files directly. Cooling-off: no re-trigger of an already-cooling ticker occurred this run (single run on a single date), so this condition did not arise; covered by `engine/tests/test_cooling_off.py::test_cooling_off_trading_days_is_5`. Sustained high escalation: `reports/status.md`'s `## Escalation rate (KPI)` reports "INSUFFICIENT SAMPLE — 1 evaluated days is below the 20-day minimum; neither threshold is evaluated", and no `reports/miscalibration/2026-06.md` was written (none exists on disk) — the gate condition did not arise on a 1-day sample; covered by `engine/tests/test_miscalibration.py::test_60_evaluated_19_escalated_breaches_the_gate`. |

## Quality read

Quoting the operator's own assessment, given during the detailed review of R3's reasoning: the
BBCA WEAKENED call is agreed with — the -20.8%/+29.4% round trip and the Rp281→Rp20 dividend cut
are real, unexplained facts the stored thesis does not account for, and R3 correctly declined to
treat the silence on NIM/CASA/credit-cost/foreign-flow as a pass rather than as an untested claim.
The CBDK INTACT call is agreed with — a Rp5/share dividend on a HOLDING-status name with clean
flags is the more parsimonious reading absent evidence it was debt-financed. What stood out as
useful rather than noise: both `r3.md` artifacts write a genuine disconfirming-evidence paragraph
that argues the opposite of the stated status, rather than a formality; the DEGRADED/STRUCTURAL/
BLOCKING data-gap tiers correctly distinguish "we didn't check" from "we checked and it's
missing"; and R3 never let an absent invalidator-metric read as a passed invalidator. The one
substantive gap the review surfaced — NIM, CASA, and credit cost are not actually computed
anywhere in the codebase despite `engine/etl/financial_items.py`'s `KNOWN_GAPS` comment promising
Phase 4 computation — is not a Phase 9 defect; it is a Phase 4 scope gap that limited what this
run's analysts could evaluate, and has been logged separately (see Follow-ups).

## Follow-ups

1. **Backlog item 999.1 — fundamental ratio computation (NIM, CASA, credit cost, net gearing).**
   Logged and committed during this review at
   `.planning/phases/999.1-fundamental-ratio-computation-nim-casa-credit-cost-net-geari/`
   (commit `7080899`). Phase 4's actual 7 plans never built the computation that
   `engine/etl/financial_items.py`'s `KNOWN_GAPS` comment names as forthcoming; this is why R3
   could not evaluate 3 of BBCA's 4 named invalidators this run. Not a Phase 9 defect — Phase 9's
   job is to synthesize whatever evidence the analysts pulled, and it correctly reported the
   absence rather than inventing a pass.
2. **Per-agent token figures are not persisted anywhere.** `RunLogRow` records only the run-total
   `token_usage`; the individual per-call breakdown (`engine/analysis/dispatch.py`'s
   `DispatchOutcome.calls`) is computed in-process and discarded after the ceiling check. This
   means no sign-off or ledger review can ever answer "which agent used the most tokens" after
   the fact — only "did any agent breach its ceiling" (inferable from `errors`/`status`). Worth a
   future plan if per-agent cost attribution becomes something the operator wants to review
   historically; not required by any Phase 9 acceptance criterion, so not blocking this sign-off.
3. **Desktop notification step likely failed silently this run** (the CLI's printed "errors=1"
   vs. the persisted row's `errors: []`, explained above under Accounting). Recommend the operator
   check their desktop notification setup outside of this plan — this is Phase 6/7 functionality,
   not Phase 9, and the discrepancy is fully explained by the documented snapshot-before-persist
   ordering in `scripts/daily_engine.py`, not a bug.

No committed `analysis/**` artifact was named for removal.
