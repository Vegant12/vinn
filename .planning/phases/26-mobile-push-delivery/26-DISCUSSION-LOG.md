# Phase 26: Mobile & Push Delivery - Discussion Log

> **Audit trail only.** Decisions are in 26-CONTEXT.md.

**Date:** 2026-10-13
**Areas discussed:** Read-only enforcement, Push channel test, Notification content & ack, Digest & screener delivery

| Area | Chosen | Alternatives |
|------|--------|--------------|
| Connector scoping | Separate read-only Cloud Run service | Tool filter on same service; OAuth scope |
| Allowlist/CI | Repo file + live tools/list diff | Static code check |
| CI auth | Static bearer token for tools/list | Post-deploy local check; you decide |
| Push test | Scheduled job, lock screen, both channels, two days | One-shot manual; ntfy only |
| Device | iPhone | Android |
| Push body | Headline + link, no positions | Full summary; tickers only |
| Alerter/ack | Phone added, alerter and ack stay on Mac | Replace alerter; phone ack button |
| Cadence | Weekend combined push | Two pushes; decide after Phase 27 spike |
| Quiet week | Silent | One-line confirmation; silent + missed-run alert |

## Deferred Ideas
- Phone-side Acknowledge.
