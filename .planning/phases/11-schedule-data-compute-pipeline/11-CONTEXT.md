# Phase 11: Schedule the Data & Compute Pipeline - Context

**Gathered:** 2026-09-02
**Status:** Ready for planning

<domain>
## Phase Boundary

The daily pipeline becomes unattended end to end. Today `run_daily.sh` (the only installed scheduled job) invokes only `daily_engine.py` — no ETL, no indicator/adjustment compute — which is why the calendar oracle went 18+ months stale and `ohlcv.adj_factor` was NULL on every row in the live-tested environment, and why the push/notification path has never been observed firing in real production. This phase wires the missing first half of the chain (`ihsg`/`ohlcv_flow`/`ticker_flags`/`announcements`/`reconcile`, then `engine.compute.indicators`/`engine.compute.adjust`) into the same schedule that already runs `daily_engine.py`, closes the historical staleness gap that caused this finding, and gets a real, observed unattended run reaching the push/notify step at least once.

No new brief content, trigger logic, ETL source, or indicator formula — those are Phase 3/4/6's completed work. This phase is wiring and one-time catch-up, not new capability.

</domain>

<decisions>
## Implementation Decisions

### Historical Gap Closure
- **D-01:** Phase 11 includes a one-time historical catch-up backfill — not just the go-forward daily top-up. Close the existing gap (month-range/date-range ETL calls: `ihsg --start/--end`, `ohlcv_flow --start/--end`, `ticker_flags --start/--end`, `announcements --start/--end`) before switching the schedule over to the trailing `--top-up` cadence. Rationale: `ihsg --top-up`'s trailing window tops out at `1Y` (`VALID_CHART_PERIODS`), which cannot close an 18-month gap on its own, and criterion 2's "oracle and ohlcv stay within one trading day of each other" is a literal, checkable requirement, not an aspiration.
- **D-02:** The catch-up is a distinct, one-time, operator-run step — not logic baked into the recurring daily orchestrator. The daily job stays simple and fast (small top-ups only); it does not self-detect staleness and launch a surprise multi-hour paced IDX backfill unattended overnight. Matches this project's existing pattern of operator-run, one-time backfill plans (`03-15-PLAN.md`'s `backfill_phase3.py` orchestrator, `02-05-PLAN.md`'s Spike 1 session).
- **D-03:** The catch-up recomputes `engine.compute.indicators`/`engine.compute.adjust` over the **entire** closed gap range, not just a trailing window seeded from today. Every historical date the gap touches gets a correct `high_52w`/`low_52w`/`adj_factor`, satisfying IND-06's "non-NULL for every ticker-date the window should cover" literally rather than only for the most recent dates.
- Research/planning should confirm the live database's actual current staleness before finalizing the catch-up's exact date range — the "18+ months" figure comes from the integration-checker finding and may have moved since.

### Orchestrator Mechanism
- **D-04:** The new ETL/compute steps are wired **in-process, inside `scripts/daily_engine.py`**, reusing the existing `step()` wrapper pattern from `run_date()` — not a shell-level addition to `run_daily.sh`, and not a new standalone orchestrator script that subprocesses each module. Each ETL/compute module's `main(argv)` (or an equivalent callable) is invoked as another `step()` call ahead of the trigger/risk/LLM steps already there. A failure records into `DailyRunOutcome.errors` and the run log exactly the way every other step does today — one Python process, one run-log row. This is what makes criterion 1's "surfaced through the existing run-log/alert machinery rather than silently blocking the next" literally true rather than approximated by a second, parallel failure-recording path.
- `run_daily.sh` itself does not change its invocation shape — it still calls `.venv/bin/python daily_engine.py --date "$TODAY"` directly (not `uv run`), per its existing venv-drift guard; the new steps live inside that same process.
- Claude's discretion: the exact seam for calling each ETL/compute module's `main(argv)` from inside `step()` (e.g. constructing the equivalent `--start/--end`/`--top-up` argv list per module and capturing its return code) — no refactor of the ETL/compute modules' CLI surfaces is implied or required.

### Failure / Alert Semantics
- **D-05:** An ETL/compute step failure surfaces through **both** existing channels, not a new third one:
  1. **Brief gap tier (always):** it becomes another STALE_DATA source feeding Phase 6's existing STRUCTURAL/DEGRADED/BLOCKING taxonomy (`06-CONTEXT.md` D-01..D-04) — the same rendering path any other stale feed already uses.
  2. **Ops alert (conditionally):** it additionally counts toward Phase 7's existing OPS-05/06 alert-worthiness gate (`07-CONTEXT.md` D-07) **only when** it cascades into a BLOCKING-tier gap (a rating change refused) or prevents the brief from committing at all — i.e., it is folded into D-07's existing "partial run" / "BLOCKING gap" categories, not a new numeric threshold.
- **D-06:** A single-ticker or single-feed ETL/compute hiccup that the brief still renders and commits around (STRUCTURAL/DEGRADED tier only) stays silent operationally, consistent with OPS-06's roughly-one-alert-per-week budget. No new alert tier is invented for "ETL failed but the brief still shipped."

### Live Observation Requirement
- **D-07:** Closing OPS-04/DELIV-01..04's "never observed in production" gap requires a **real overnight `launchd` fire** — not a manual same-day invocation. The phase's final plan blocks on the operator: install the updated plist/`run_daily.sh`, let it fire unattended after close on a real trading day with no operator action, and confirm the next morning that the notification arrived and was acknowledged. This matches every prior phase's pattern of an operator-blocking live-verification plan (`02-05`, `03-15`, `07-06`, `08-09`, `09-14`) and is the only way to prove the scheduled trigger itself works (Mac awake, `launchd` fires on time), which is specifically what was never observed before.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase 11 requirements & roadmap
- `.planning/ROADMAP.md` — Phase 11 section (goal, success criteria, gap-closure rationale, dependencies)
- `.planning/REQUIREMENTS.md` — OPS-01, DATA-06, DATA-07, IND-06, OPS-04, DELIV-01, DELIV-02, DELIV-03, DELIV-04

### Prior-phase decisions this phase extends
- `.planning/phases/07-scheduling-delivery-operations/07-CONTEXT.md` — D-01..D-08: the `launchd`-primary/GitHub-Actions-watchdog scheduling design, and specifically D-07/D-08's alert-worthiness gate that D-05/D-06 above extend rather than replace
- `.planning/phases/06-daily-brief-ledger-automation/06-CONTEXT.md` D-01..D-04 — the STRUCTURAL/DEGRADED/BLOCKING gap taxonomy that D-05 above feeds ETL/compute failures into
- `RUNBOOK.md` — "The daily-cadence subset Phase 7 will schedule" section (the `--top-up`/date-range command list this phase wires in) and the full-backfill procedure (`scripts/backfill_phase3.py --dry-run` / real run) that D-01/D-02's catch-up reuses the pattern of

### Existing code this phase integrates with
- `scripts/run_daily.sh` — the `launchd` entry point; invocation shape (direct `.venv/bin/python`, not `uv run`) stays unchanged per D-04
- `scripts/daily_engine.py` — `run_date()`'s `step()` wrapper (records exceptions into `DailyRunOutcome.errors` without aborting the chain) is the mechanism D-04 extends
- `engine/etl/ihsg.py`, `engine/etl/ohlcv_flow.py`, `engine/etl/ticker_flags.py`, `engine/etl/announcements.py`, `engine/etl/reconcile.py` — the five ETL modules in the new chain; `ihsg.py`'s `VALID_CHART_PERIODS = {"1D","1W","1M","1Q","1Y"}` is why D-01's catch-up can't be done via `--top-up` alone
- `engine/compute/indicators.py`, `engine/compute/adjust.py` — the two compute modules; both already support `--tickers`/date-range/`--dry-run` CLI flags, no per-ticker abort on error (matches the `step()` non-blocking pattern D-04 relies on)
- `scripts/backfill_phase3.py` — the existing one-time/occasional full-backfill orchestrator whose `(source, run_key)` idempotency-gated, Ctrl-C-safe resume pattern is the template for D-01/D-02's catch-up

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `scripts/daily_engine.py::run_date()`'s `step()` wrapper — the exact mechanism this phase's new ETL/compute steps plug into (D-04)
- `scripts/backfill_phase3.py` — idempotent, resumable, `(source, run_key)`-gated backfill orchestration pattern, directly reusable for the one-time catch-up (D-01/D-02)
- Phase 6's STRUCTURAL/DEGRADED/BLOCKING gap taxonomy and Phase 7's alert-worthiness gate — both extended, not rebuilt, by D-05/D-06

### Established Patterns
- Every prior phase with an operator-dependent live verification ends its plan sequence with a dedicated, explicitly-blocking plan (e.g. `02-05`, `03-15`, `05-12`, `07-06`, `08-09`, `09-14`) — D-07 follows this exactly.
- ETL/compute modules never abort a whole run on one bad ticker/date (`adjust.py`'s docstring: "one bad ticker must not silently abort the rest of the run") — consistent with `step()`'s non-blocking philosophy.
- `run_daily.sh` deliberately avoids `uv run` for the scheduled invocation to sidestep a sync-on-run failure mode; this constraint is unaffected by D-04 since the new steps run inside the same already-`.venv`-bound process.

### Integration Points
- New `step()` calls inside `run_date()`, positioned before the existing trigger/risk/LLM steps, each wrapping one ETL or compute module's callable
- The one-time catch-up is a separate script/procedure (not part of `run_date()`), run by the operator once before cutting the schedule over

</code_context>

<specifics>
## Specific Ideas

No specific UI/copy examples — this is a backend wiring and scheduling phase with no rendered surface beyond what Phases 6/7 already produce.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 11-schedule-data-compute-pipeline*
*Context gathered: 2026-09-02*
