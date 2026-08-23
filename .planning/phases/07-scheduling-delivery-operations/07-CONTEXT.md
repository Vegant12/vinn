# Phase 7: Scheduling, Delivery & Operations - Context

**Gathered:** 2026-08-23
**Status:** Ready for planning

<domain>
## Phase Boundary

The brief arrives without anyone remembering to ask for it, exactly once a day, and its absence is louder than its failure. This phase wires: (1) unattended local scheduling of the already-built daily pipeline, (2) an external absence-detecting watchdog, (3) exactly one daily push with a measurable acknowledgement, and (4) per-run logging with bounded alert volume. No new brief content or trigger/risk logic — that is Phase 5/6's completed work; this phase operationalizes it.

</domain>

<decisions>
## Implementation Decisions

### Scheduler Mechanism (OPS-01, OPS-03)
- **D-01:** Hybrid scheduling. `launchd` on the operator's own MacBook is the primary trigger — it is the mechanism that actually invokes `daily_engine.py` after IDX close, because it preserves the residential/Jakarta-edge egress IP that Spike 1 (`.planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md`) proved passes Cloudflare cleanly (1250/1250, zero challenges). GitHub Actions cron is a secondary, alert-only watcher — see D-02.
- **D-02:** GitHub Actions never touches IDX and never re-invokes the pipeline itself. Its only job is: after a cutoff time (e.g. 18:30 WIB), check for a heartbeat/status signal (e.g. today's commit landing in `reports/daily/`, or a dedicated status file per OPS-07) and fire an alert if it's missing. This decision directly supersedes any need for a separate third-party watchdog — see D-03.
- **Note:** `launchd` firing depends on the Mac being awake and unlocked at the scheduled time. The plan must account for this (e.g. `caffeinate`-wrapped invocation, or documenting the operator's responsibility to keep the machine reachable) — Claude's discretion on exact mechanism, but the risk itself must be named, not silently assumed away.

### Dead-Man's Switch (OPS-04)
- **D-03:** No separate third-party monitor (no healthchecks.io, no Cronitor). The GitHub Actions alert-only watcher from D-02 **is** the dead-man's switch — it satisfies OPS-04's "external, alerts on absence not on presence of failure" requirement on its own: it lives outside the Mac, and it fires precisely when nothing happened rather than when something errored. One mechanism, not two, for a single-user MVP.

### Push Delivery Channel & Acknowledgement (DELIV-01..04)
- **D-04:** The daily push is a macOS local notification (via `terminal-notifier` or `osascript`), fired from the same local run that produces the brief — no external push vendor (Pushover/ntfy/Telegram) for v1. Rationale: the operator's Mac is already the production host per Phase 2's hosting decision, so a local notification has zero new external dependency, no account, no cost. Accepted tradeoff: it only reaches the operator when at that machine — noted, not treated as a blocker for v1.
- **D-05:** Quiet-day and action-day pushes are exactly one per day (never per-trigger), per DELIV-01 — this was already the Phase 5/6 contract and carries forward unchanged; Phase 7 only wires the transport.
- **D-06:** DELIV-04's acknowledgement is a real one-tap interaction, not an inferred proxy: the local notification carries an "Acknowledge" action button. Clicking it runs a small local script that stamps `ack_at` into the run's status/log record (OPS-07's committed status file, or a sibling log — planner's call on exact storage). This makes read-rate genuinely measurable rather than approximated from file-access timestamps.

### Alert-Worthiness & Bounding (OPS-05, OPS-06)
- **D-07:** Three conditions raise an operational alert (as opposed to being silently logged / visible only inline in the brief):
  1. **No run** — nothing landed by the GH Actions cutoff (D-02/D-03's dead-man's switch).
  2. **Partial run** — a run started but did not finish/commit (OPS-05's literal requirement: as loud as a failure).
  3. **Degraded-but-completed with a BLOCKING gap** — the run completed and committed, but at least one ticker hit Phase 6's existing BLOCKING data-gap tier (a rating change was refused; see `06-CONTEXT.md` D-01..D-04's three-tier taxonomy). STRUCTURAL and DEGRADED (plain STALE_DATA) tiers do **not** alert operationally — they remain visible only as the existing inline caution markers inside the brief itself.
- **D-08:** This reuses Phase 6's already-built gap taxonomy rather than inventing a new numeric threshold (e.g. "N tickers stale") — no new tuning knob, and it keeps alert volume anchored to genuinely rare events (a refused rating change), consistent with OPS-06's roughly-one-per-week target.

### Claude's Discretion
- Exact `launchd` plist configuration and `caffeinate`/sleep-prevention mechanism.
- Exact GitHub Actions workflow structure (cron expression, cutoff time, how it reads the heartbeat/status signal from a private repo).
- Exact schema/location for the run-log and `ack_at` stamp (informed by OPS-07's "committed status file" requirement and `engine/checks/event_log.py`'s existing append-only pattern).
- `terminal-notifier` vs raw `osascript` for the notification + action-button mechanism.
- Exact wording/format of the quiet-day vs action-day notification body.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase 7 requirements & roadmap
- `.planning/ROADMAP.md` — Phase 7 section (goal, success criteria, dependencies)
- `.planning/REQUIREMENTS.md` — OPS-01..08, DELIV-01..04

### Prior-phase decisions this phase depends on
- `.planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md` — the hosting decision: no VM provisioned, operator's own MacBook is the candidate production host, 1250/1250 IDX requests passed cleanly from that machine's residential/Jakarta-edge IP
- `.planning/phases/06-daily-brief-ledger-automation/06-CONTEXT.md` D-01..D-04 — the existing STRUCTURAL/DEGRADED/BLOCKING data-gap taxonomy that D-07/D-08 above reuse directly for alert bounding
- `CLAUDE.md` §7 (STACK.md content) — GitHub Actions `schedule:` trigger reliability caveat (routinely 5-30min late or silently skipped) and Claude Code Routines' 1-hour-minimum/preview-status caveats, both of which informed ruling those out as the *primary* scheduler in D-01

### Existing code this phase integrates with
- `scripts/daily_engine.py` — the pipeline `launchd` invokes; already produces `reports/daily/{date}.md` and commits it
- `engine/checks/event_log.py` — append-only log pattern to mirror for the run-log / `ack_at` record

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `scripts/daily_engine.py` — the complete, already-working pipeline entrypoint; this phase wraps it with scheduling, watchdog, and notification, not new engine logic.
- `engine/checks/event_log.py` — append-only, git-diffable log pattern already established for `STATE-07`/`ledger/overrides.jsonl`; the natural template for the run-log this phase needs.

### Established Patterns
- STALE_DATA / BLOCKING data-gap tiers already exist and are fully specified in Phase 6 — Phase 7's alert logic reads from this, it doesn't redefine it.
- Secrets live outside the repo in a gitignored `.env` (OPS-08, already satisfied) — any GitHub Actions secret (e.g. a token to read the private repo's status) should follow the same posture (GitHub Actions Secrets, not committed).

### Integration Points
- `launchd` plist → invokes `scripts/daily_engine.py` on the Mac.
- GitHub Actions workflow (scheduled) → reads a status/heartbeat signal from the repo (private repo, needs auth) → fires an alert on absence or on a BLOCKING-gap/partial-run condition surfaced in that status file.
- Local notification (post-run, on the Mac) → carries the Acknowledge action button → writes back to the run-log.

</code_context>

<specifics>
## Specific Ideas

No specific UI/copy examples given beyond what's captured in the decisions above — open to standard approaches for exact notification wording and plist/workflow structure.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 07-scheduling-delivery-operations*
*Context gathered: 2026-08-23*
