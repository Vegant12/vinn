# Phase 11: Schedule the Data & Compute Pipeline - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-09-02
**Phase:** 11-schedule-data-compute-pipeline
**Areas discussed:** Historical gap closure, Orchestrator mechanism, Failure/alert semantics, Live observation requirement

---

## Historical gap closure

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, catch up first | One-time month/date-range backfill closing the gap, then switch to daily `--top-up` | ✓ |
| No, go-forward only | Wire daily top-up starting today; leave the gap as a documented known limitation | |
| Depends on gap size — check first | Have research/planning verify actual current staleness before deciding | |

**User's choice:** Yes, catch up first.
**Notes:** `--top-up`'s trailing window tops out at `1Y` (`VALID_CHART_PERIODS`), so it structurally cannot close an 18-month gap by itself — criterion 2's "within one trading day of each other" is literal.

| Option | Description | Selected |
|--------|-------------|----------|
| One-time operator-run step | Separate scripted catch-up run once before the schedule goes live | ✓ |
| Self-healing daily orchestrator | Daily job auto-detects staleness and backfills automatically each run | |

**User's choice:** One-time operator-run step.
**Notes:** Keeps the recurring daily job fast and simple; avoids a surprise unattended multi-hour paced IDX backfill.

| Option | Description | Selected |
|--------|-------------|----------|
| Full closed-gap range | Recompute indicators/adjust across the entire backfilled range | ✓ |
| Just enough to seed today's window | Only recompute the trailing ~52 weeks before today | |

**User's choice:** Full closed-gap range.
**Notes:** Matches IND-06's "non-NULL for every ticker-date the window should cover" literally, not just for recent dates.

---

## Orchestrator mechanism

| Option | Description | Selected |
|--------|-------------|----------|
| In-process, inside daily_engine.py | Extend run_date()'s step() wrapper; import each ETL/compute module's main() as another step() | ✓ |
| Shell-level, in run_daily.sh | Subprocess calls from the shell script, own exit-code checks, chain continues on failure | |
| New orchestrator script, subprocess calls | New scripts/daily_pipeline.py subprocessing each module then daily_engine.py | |

**User's choice:** In-process, inside daily_engine.py.
**Notes:** Makes criterion 1's "existing run-log/alert machinery" literally true — one process, one run-log row, no second parallel failure-recording path. `run_daily.sh`'s existing `.venv/bin/python` (not `uv run`) invocation shape is unaffected.

---

## Failure/alert semantics

| Option | Description | Selected |
|--------|-------------|----------|
| Both — brief gap tier AND ops alert if severe | Reuse Phase 6's gap taxonomy for brief rendering, and widen Phase 7's OPS-05/06 alert gate to include ETL/compute failures that cascade to BLOCKING | ✓ |
| Brief gap tier only | No new operational alert; STALE_DATA rendering is enough | |
| Ops alert only, not folded into brief gaps | Distinct operational failure category, skip the gap taxonomy | |

**User's choice:** Both — brief gap tier AND ops alert if severe.

| Option | Description | Selected |
|--------|-------------|----------|
| Only if it cascades into a BLOCKING gap | Alerts only on D-07's existing "partial run"/"BLOCKING gap" categories | ✓ |
| Any ETL/compute step failure alerts | Every failed step fires an alert, even single-ticker/single-feed hiccups | |

**User's choice:** Only if it cascades into a BLOCKING gap.
**Notes:** Keeps alert volume anchored to OPS-06's ~1/week target; a STRUCTURAL/DEGRADED-tier hiccup the brief renders around stays silent.

---

## Live observation requirement

| Option | Description | Selected |
|--------|-------------|----------|
| Real overnight launchd fire | Operator-blocking checkpoint: install updated job, let it fire unattended, confirm next morning | ✓ |
| Manual same-day run is enough | Operator manually invokes the pipeline once in-session | |

**User's choice:** Real overnight launchd fire.
**Notes:** Matches every prior phase's pattern of an operator-blocking live-verification plan; only this proves the scheduled trigger itself (Mac awake, launchd firing on time) works, which is specifically what was never observed.

---

## Claude's Discretion

- The exact seam for calling each ETL/compute module's `main(argv)` from inside a new `step()` call (constructing the equivalent argv per module, capturing return codes) — no CLI refactor implied.
- Exact catch-up date range — research/planning should confirm the live database's actual current staleness before finalizing, since the "18+ months" figure is from the original integration-checker finding and may have moved.

## Deferred Ideas

None — discussion stayed within phase scope.
