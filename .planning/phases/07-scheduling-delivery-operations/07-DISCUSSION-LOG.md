# Phase 7: Scheduling, Delivery & Operations - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-23
**Phase:** 07-scheduling-delivery-operations
**Areas discussed:** Scheduler mechanism, Push delivery channel, Dead-man's switch, Alert-worthiness & bounding

---

## Scheduler mechanism

| Option | Description | Selected |
|--------|-------------|----------|
| macOS launchd on the Mac | Runs locally at 17:15 WIB regardless of network; risk: only fires if Mac is awake | |
| GitHub Actions cron | No Mac-awake dependency, but flagged unreliable (5-30min late/skipped) and wrong egress IP for IDX | |
| Claude Code Routines | 1hr-minimum interval, preview status, unvalidated | |
| Hybrid — launchd primary, GH Actions as backup trigger | Local launchd does the real work; GH Actions checks/alerts if it didn't happen | ✓ |

**User's choice:** Hybrid — launchd primary, GH Actions as backup trigger

**Follow-up: what should the GH Actions backup actually do?**

| Option | Description | Selected |
|--------|-------------|----------|
| Alert-only | Checks a heartbeat/status signal after a cutoff time and alerts if missing; never touches IDX or re-runs the pipeline | ✓ |
| Retry-capable | Attempts to invoke the pipeline itself as a fallback, accepting IDX access risk | |

**User's choice:** Alert-only

---

## Dead-man's switch

**Question:** Given GH Actions alert-only now covers "detect absence, fire an alert" — should this BE the dead-man's switch (OPS-04), or should there still be a separate third-party monitor?

| Option | Description | Selected |
|--------|-------------|----------|
| GH Actions alert-only IS the dead-man's switch | One mechanism, not two — GH Actions checking a heartbeat/status file after cutoff and alerting on absence satisfies OPS-04 directly | ✓ |
| Add a third-party monitor (e.g. healthchecks.io) as well | Belt-and-suspenders second independent watchdog | |

**User's choice:** GH Actions alert-only IS the dead-man's switch

---

## Push delivery channel

| Option | Description | Selected |
|--------|-------------|----------|
| Pushover | One-time $5 app purchase, reliable delivery, no native read-receipts | |
| ntfy.sh | Free, self-hostable, no native read-receipts | |
| Telegram bot | Free, inline "Acknowledge" button IS a real read-receipt | |
| macOS local notification only | Zero external dependency; only reaches operator when physically at the machine | ✓ |

**User's choice:** macOS local notification only (first attempt at this question was interrupted/rejected by the user and re-asked once; the re-ask produced the same options and the answer above)

**Follow-up: how should DELIV-04's acknowledgement be captured?**

| Option | Description | Selected |
|--------|-------------|----------|
| Notification action button | "Acknowledged" action button on the notification stamps ack_at via a local script | ✓ |
| CLI command | Operator manually runs a command to record acknowledgement | |
| No hard ack — infer from git/file access | Treat opening the report file as implicit ack | |

**User's choice:** Notification action button

---

## Alert-worthiness & bounding

**Question:** Which conditions should actually alert (vs. just log silently), balancing OPS-05 (partial run as loud as failure) against OPS-06 (~1 alert/week)?

| Option | Description | Selected |
|--------|-------------|----------|
| No run + partial run + degraded-but-completed | Alert on absence, incompleteness, AND a completed-but-degraded run severe enough to matter | ✓ |
| No run + partial run only | Alert strictly on absence/incompleteness; degraded-but-completed stays inline-only | |

**User's choice:** No run + partial run + degraded-but-completed

**Follow-up: what threshold defines "degraded-but-completed" severe enough to alert?**

| Option | Description | Selected |
|--------|-------------|----------|
| Any BLOCKING gap present | Reuses Phase 6's existing STRUCTURAL/DEGRADED/BLOCKING taxonomy — only a BLOCKING gap (refused rating change) triggers the operational alert | ✓ |
| Count-based (e.g. >N tickers STALE_DATA) | A new numeric threshold to pick and tune | |

**User's choice:** Any BLOCKING gap present

---

## Claude's Discretion

- Exact `launchd` plist configuration and sleep-prevention mechanism (`caffeinate` or equivalent)
- Exact GitHub Actions workflow structure (cron expression, cutoff time, private-repo auth for reading the status signal)
- Exact schema/location for the run-log and `ack_at` stamp
- `terminal-notifier` vs raw `osascript` for the notification + action button
- Exact wording/format of quiet-day vs action-day notification body

## Deferred Ideas

None — discussion stayed within phase scope.
