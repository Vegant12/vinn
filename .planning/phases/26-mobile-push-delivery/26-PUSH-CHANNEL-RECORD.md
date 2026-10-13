# Phase 26 push channel record

Evidence for the D-07 channel choice. Production phone dispatch (`engine/delivery/push.py`)
refuses to send until `chosen_channel` names a channel with 2 passing probes on 2 different
days, and `IDX_PUSH_CHANNEL` equals it.

Pass rule: notification visible on the lock screen with the app closed and the phone locked,
latency (`seen_at - sent_at`) <= `latency_threshold_s`, on two separate days. Proposed threshold
is 60 seconds; the operator confirms it in Plan 06 (`threshold_confirmed`).

```yaml
latency_threshold_s: 60
threshold_confirmed: false
chosen_channel: null
probes: []
# Example entry:
# - day: "2026-10-14"
#   channel: ntfy
#   sent_at: "2026-10-14T01:00:00Z"
#   seen_at: "2026-10-14T01:00:07Z"
#   latency_s: 7
#   app_closed: true
#   locked: true
#   pass: true
```
