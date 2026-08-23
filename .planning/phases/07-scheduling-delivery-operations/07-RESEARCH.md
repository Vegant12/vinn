# Phase 7: Scheduling, Delivery & Operations - Research

**Researched:** 2026-08-23
**Domain:** macOS `launchd` scheduling, GitHub Actions dead-man's-switch, macOS local notifications with real acknowledgement callbacks, append-only run-log design
**Confidence:** MEDIUM-HIGH (launchd/pmset behavior and GitHub Actions semantics verified against man pages and official docs; the notification-tooling finding overturns an assumption in CONTEXT.md and is the single most important correction in this document)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Scheduler Mechanism (OPS-01, OPS-03)**
- **D-01:** Hybrid scheduling. `launchd` on the operator's own MacBook is the primary trigger — it is the mechanism that actually invokes `daily_engine.py` after IDX close, because it preserves the residential/Jakarta-edge egress IP that Spike 1 proved passes Cloudflare cleanly (1250/1250, zero challenges). GitHub Actions cron is a secondary, alert-only watcher — see D-02.
- **D-02:** GitHub Actions never touches IDX and never re-invokes the pipeline itself. Its only job is: after a cutoff time (e.g. 18:30 WIB), check for a heartbeat/status signal (e.g. today's commit landing in `reports/daily/`, or a dedicated status file per OPS-07) and fire an alert if it's missing. This decision directly supersedes any need for a separate third-party watchdog — see D-03.
- **Note:** `launchd` firing depends on the Mac being awake and unlocked at the scheduled time. The plan must account for this (e.g. `caffeinate`-wrapped invocation, or documenting the operator's responsibility to keep the machine reachable) — Claude's discretion on exact mechanism, but the risk itself must be named, not silently assumed away.

**Dead-Man's Switch (OPS-04)**
- **D-03:** No separate third-party monitor (no healthchecks.io, no Cronitor). The GitHub Actions alert-only watcher from D-02 **is** the dead-man's switch — it satisfies OPS-04's "external, alerts on absence not on presence of failure" requirement on its own: it lives outside the Mac, and it fires precisely when nothing happened rather than when something errored. One mechanism, not two, for a single-user MVP.

**Push Delivery Channel & Acknowledgement (DELIV-01..04)**
- **D-04:** The daily push is a macOS local notification (via `terminal-notifier` or `osascript`), fired from the same local run that produces the brief — no external push vendor (Pushover/ntfy/Telegram) for v1. Rationale: the operator's Mac is already the production host per Phase 2's hosting decision, so a local notification has zero new external dependency, no account, no cost. Accepted tradeoff: it only reaches the operator when at that machine — noted, not treated as a blocker for v1.
- **D-05:** Quiet-day and action-day pushes are exactly one per day (never per-trigger), per DELIV-01 — this was already the Phase 5/6 contract and carries forward unchanged; Phase 7 only wires the transport.
- **D-06:** DELIV-04's acknowledgement is a real one-tap interaction, not an inferred proxy: the local notification carries an "Acknowledge" action button. Clicking it runs a small local script that stamps `ack_at` into the run's status/log record (OPS-07's committed status file, or a sibling log — planner's call on exact storage). This makes read-rate genuinely measurable rather than approximated from file-access timestamps.

**Alert-Worthiness & Bounding (OPS-05, OPS-06)**
- **D-07:** Three conditions raise an operational alert (as opposed to being silently logged / visible only inline in the brief):
  1. **No run** — nothing landed by the GH Actions cutoff (D-02/D-03's dead-man's switch).
  2. **Partial run** — a run started but did not finish/commit (OPS-05's literal requirement: as loud as a failure).
  3. **Degraded-but-completed with a BLOCKING gap** — the run completed and committed, but at least one ticker hit Phase 6's existing BLOCKING data-gap tier (a rating change was refused; see `06-CONTEXT.md` D-01..D-04's three-tier taxonomy). STRUCTURAL and DEGRADED (plain STALE_DATA) tiers do **not** alert operationally — they remain visible only as the existing inline caution markers inside the brief itself.
- **D-08:** This reuses Phase 6's already-built gap taxonomy rather than inventing a new numeric threshold (e.g. "N tickers stale") — no new tuning knob, and it keeps alert volume anchored to genuinely rare events (a refused rating change), consistent with OPS-06's roughly-one-per-week target.

### Claude's Discretion
- Exact `launchd` plist configuration and `caffeinate`/sleep-prevention mechanism.
- Exact GitHub Actions workflow structure (cron expression, cutoff time, how it reads the heartbeat/status signal from a private repo).
- Exact schema/location for the run-log and `ack_at` stamp (informed by OPS-07's "committed status file" requirement and `engine/checks/event_log.py`'s existing append-only pattern — see Correction below: the actual reusable pattern is `ledger/*.jsonl` + `engine/schema/*.py`, not `event_log.py`).
- `terminal-notifier` vs raw `osascript` for the notification + action-button mechanism — **research below shows neither one supports action-button callbacks; see Summary.**
- Exact wording/format of the quiet-day vs action-day notification body.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope (per 07-CONTEXT.md `<deferred>`).
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| OPS-01 | Pipeline runs automatically after close on every trading day | `launchd` `StartCalendarInterval` plist pattern below; `pmset repeat wakeorpoweron` mitigation for sleep |
| OPS-02 | Every run is logged with status, timing, tickers, token usage | Run-log JSONL schema proposal, mirroring `ledger/overrides.jsonl` + `engine/schema/override.py` conventions |
| OPS-03 | Rerun for the same date produces the same result | Already satisfied by `daily_engine.py::brief_path_for` (overwrite-by-path) and `git add`+conditional commit (no-op if nothing changed) — verified by reading the file, no new code needed for the pipeline itself; run-log append must add its own idempotency note (see Pitfalls) |
| OPS-04 | External dead-man's switch alerts on absence | GitHub Actions `schedule:` workflow reading repo state after a WIB cutoff; GITHUB_TOKEN-only auth (no PAT needed) |
| OPS-05 | Partial run surfaces as loudly as a failed run | Run-log `status` enum design + GH Actions watcher reading `status` field, not just file presence |
| OPS-06 | Alert volume bounded to ~1/week | D-07/D-08 alert-worthiness gate (reused unchanged); GH Actions failure → GitHub's built-in notification (zero extra code) |
| OPS-07 | Committed status file gives human-readable heartbeat | `reports/status.md` or `ops/run_log.jsonl` design (see Architecture) |
| DELIV-01 | One consolidated push per day | Already the Phase 5/6 contract; Phase 7 only adds the transport call at the end of `daily_engine.py` |
| DELIV-02 | Quiet-day push self-contained | Notification body composition rule (see Code Examples) |
| DELIV-03 | Action-day push short + deep-links | `osascript`/`alerter` `-open`/URL argument opens `reports/daily/{date}.md` locally |
| DELIV-04 | Action day requires acknowledgement, read-rate measurable | **Critical finding:** `terminal-notifier` removed action-button support in 2.0; `osascript display notification` never had button callbacks. `alerter` (vjeantet fork) is the only current tool with a real action-button callback captured on stdout. |
</phase_requirements>

## Summary

This phase wires already-built pipeline output to three new surfaces: a local scheduler, an
external absence watcher, and a local notification with a real acknowledgement. Two research
findings materially change what CONTEXT.md assumed going in:

1. **`terminal-notifier` cannot do what D-04/D-06 need.** Its 2.0 rewrite explicitly dropped
   action-button/sticky-notification support in favor of a sibling tool, `alerter`
   (`vjeantet/alerter`, a Swift rewrite of the original `vjeantet/terminal-notifier` fork,
   requiring macOS 13+). `osascript display notification` never supported button callbacks at
   all — a clicked notification just re-activates the app that posted it, there is no per-button
   event. If DELIV-04's "real one-tap interaction, not an inferred proxy" is taken literally,
   **`alerter` is not optional — it is the only viable tool of the three named/considered.**
   `[VERIFIED: GitHub project docs — julienXX/terminal-notifier, vjeantet/alerter]`

2. **launchd has no "wake the Mac for me" key.** `StartCalendarInterval` and `StartInterval` both
   coalesce and fire on next wake if the Mac was asleep at the scheduled time, but neither key
   proactively wakes the machine. The documented mechanism for that is `pmset repeat
   wakeorpoweron <weekdays> <time>`, scheduled a few minutes before the `launchd` trigger time —
   these are two separate subsystems (IOKit power management vs. launchd) that must be paired
   manually. `[VERIFIED: launchd.plist(5) man page + pmset(1) man page, read directly on the
   operator's own Sonoma/Sequoia machine]`

3. **GitHub Actions' dead-man's-switch watcher needs no PAT.** Because the watcher only reads its
   *own* repository's commit history / status file via `actions/checkout`, the default
   `GITHUB_TOKEN` (scoped `contents: read`) is sufficient. A PAT is only needed if the watcher
   must call the REST/GraphQL API from *outside* a checkout of that repo, which this design does
   not require. If the watcher additionally opens a GitHub Issue as a durable alert, that needs
   `issues: write` on the same free token — still no PAT, no secret to manage.
   `[VERIFIED: docs.github.com/actions — automatic token authentication]`

4. **The simplest zero-infrastructure alert channel is a workflow that fails on purpose.**
   GitHub already emails/notifies the workflow's creator when a scheduled run fails, configurable
   under "Only notify for failed workflows." Making the watcher's check step `exit 1` when the
   heartbeat is missing gets OPS-04/OPS-06 for free with zero application code — no issue-creation
   logic, no notification API integration, and it naturally caps at ~1 email per incident rather
   than accumulating open issues. `[CITED: docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs]`

5. **The correct in-repo append-only-JSONL precedent is `ledger/*.jsonl` + `engine/schema/*.py`
   Pydantic models, not `engine/checks/event_log.py`.** `event_log.py` is a CI diff-checker for
   the `## Event log` markdown table inside `positions/*.md` — it enforces that rows are never
   removed/reordered across a diff, but it is not a writer and has no JSONL involvement. The
   actual reusable pattern for a new append-only, git-diffable, Pydantic-validated log is
   `ledger/overrides.jsonl` + `engine/schema/override.py` (built in the just-completed Phase 6):
   one JSON object per line, `schema_version` first field, fixed key order matching the model's
   declaration order, single designated writer script, and a documented immutability rule in
   `ledger/README.md`. The run-log for this phase should follow that template exactly.
   `[VERIFIED: read engine/checks/event_log.py, engine/ledger/store.py, engine/schema/override.py, ledger/README.md directly]`

**Primary recommendation:** Build the run-log as `ledger/run_log.jsonl` (schema-versioned Pydantic
rows, one per invocation, written by `daily_engine.py` itself), commit it alongside the brief in
the same commit `daily_engine.py` already makes. Use `alerter` (Homebrew tap
`vjeantet/tap/alerter`) for the local notification with a real Acknowledge button, whose stdout
result drives a tiny follow-up script that appends `ack_at` as a run-log patch (mirroring
`write_graded_fields`'s "only these fields may mutate" pattern from `ledger/predictions.jsonl`).
Use `pmset repeat wakeorpoweron` + a `launchd` `StartCalendarInterval` job set a few minutes later
to survive sleep. Use a GitHub Actions `schedule:` workflow that checks out the repo, inspects
`ledger/run_log.jsonl` for today's row and its `status`, and `exit 1`s (triggering GitHub's
built-in failure notification) when the row is missing, `status != "OK"`, or a `blocking_gap` flag
is set — no PAT, no third-party vendor, no issue-creation code required for v1.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Pipeline invocation trigger (OPS-01) | OS scheduler (`launchd`, operator's Mac) | Power management (`pmset`) | The pipeline must run from the residential/Jakarta-edge IP (Spike 1); only a local OS scheduler on that exact machine preserves that egress path. No cloud compute tier is in scope for this trigger per D-01. |
| Sleep/wake reliability | OS power management (`pmset`) | `launchd` (fires on wake if missed) | `pmset` is the only subsystem that can proactively wake hardware; `launchd` only reacts to calendar time once awake. |
| Run status/log persistence (OPS-02, OPS-07) | Application code (`daily_engine.py` + `ledger/run_log.jsonl`) | Git (commit = durability) | Same tier that already writes `reports/daily/*.md` and commits — no new persistence layer, consistent with "no dual-write." |
| Absence detection (OPS-04) | External CI (GitHub Actions) | GitHub's own notification system | Must run somewhere that is not the Mac itself — an absent Mac cannot alert on its own absence. GitHub Actions is already the project's CI surface (GOV-01..04), zero new vendor. |
| Alert delivery for absence/partial/blocking (OPS-05, OPS-06) | GitHub's built-in workflow-failure notification | (optional) GitHub Issue | A failing scheduled job is itself the alert primitive; no external push vendor needed per D-03. |
| Daily push delivery (DELIV-01..03) | macOS local notification (`alerter`) | — | Local-only per D-04; no cloud push service in scope. |
| Acknowledgement capture (DELIV-04) | `alerter`'s stdout result | Local callback script → `ledger/run_log.jsonl` patch | Only `alerter` exposes a real per-button callback; the write-back reuses the existing JSONL-patch pattern (`write_graded_fields`). |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `alerter` (vjeantet fork) | 26.5 (2024-02-19, Swift rewrite) | macOS local notification with a real action-button callback | The only maintained macOS CLI notifier that still supports action buttons with a captured callback. `terminal-notifier` 2.0 explicitly removed this feature and its own README redirects users to `alerter`. `[VERIFIED: GitHub README + releases page, fetched 2026-08-23]` |
| `launchd` (built-in) | macOS 15.5 (Sequoia/Sonoma-class, confirmed on operator's machine) | OS-level scheduler invoking `daily_engine.py` | Apple's mandated replacement for cron since 10.4; the only mechanism that runs unattended jobs tied to wall-clock time on macOS without a third-party daemon. |
| `pmset` (built-in) | macOS 15.5 | Wakes the Mac shortly before the scheduled `launchd` fire time | The only OS primitive that can power-on/wake hardware on a schedule; `launchd` alone cannot do this (verified — no `WakeSystem` key exists in `launchd.plist(5)`). |
| GitHub Actions `schedule:` | n/a (platform feature) | External absence-detecting watcher | Already the project's CI platform (GOV-01..04); needs no new account, no new secret beyond the default `GITHUB_TOKEN`. |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `caffeinate` (built-in) | macOS 15.5 | Keep system awake **for the duration of the pipeline run itself** (not for waking it up) | Wrap the actual `daily_engine.py` invocation: `caffeinate -s -w $PID` or `caffeinate -s python scripts/daily_engine.py …` so a mid-run idle-sleep does not truncate a paced IDX backfill/brief run. This is a different problem from "wake the Mac at 17:15" — solve both. |
| `pydantic` 2.13.4 | already a project dependency | Run-log row schema (`RunLogRow`) | Same schema-version + fixed-key-order convention as every other `engine/schema/*.py` model in this repo. |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `alerter` | `terminal-notifier` + `-execute` (single-click, no distinct Yes/No) | `-execute` runs a shell command on *any* click of the notification body, not a labelled action button — it cannot distinguish "Acknowledge" from "dismiss," which is exactly the ambiguity DELIV-04 exists to remove. Rejected. |
| `alerter` | Raw `osascript display notification` | No button/callback support at all, confirmed — a notification click just brings the originating app to front; there is no way to run code from that click without a background app polling Notification Center's SQLite store, which is fragile and unsupported. Rejected outright, contrary to CONTEXT.md's tentative framing of osascript as a viable option. |
| GitHub Issue auto-creation | Workflow-failure `exit 1` → GitHub's built-in notification | Issue creation is more durable/visible in the repo's own UI but accumulates open issues needing manual closing, and needs `issues: write` permission plus idempotency logic to avoid duplicate issues per week. A failing job is simpler, needs no new code, and naturally self-resolves (green again tomorrow) — better fit for OPS-06's "roughly one alert per week" volume target. Recommended as the default; issue-creation is a reasonable enhancement if the operator later reports missing the email. |
| `pmset repeat wakeorpoweron` | Caffeinate running 24/7 as a LaunchDaemon | Keeping the machine permanently un-sleepable defeats the purpose of a laptop and burns battery/thermal budget for a once-a-day job; a scheduled wake is the standard, narrowly-scoped mitigation. |

**Installation:**
```bash
brew install vjeantet/tap/alerter
# launchd, pmset, caffeinate, osascript are all built into macOS -- no install step.
```

**Version verification:**
```bash
brew info vjeantet/tap/alerter   # confirms 26.5, Feb 2024, requires macOS 13+
sw_vers                          # operator machine: macOS 15.5 (Sequoia), 2026-08-23 -- compatible
```
Note: `brew search alerter` on this machine (no `vjeantet` tap added yet) returned no formula —
the tap must be added first (`brew tap vjeantet/tap` or use the fully-qualified install command
above, which auto-taps). This is an environment gap to close in Wave 0, not a research gap.

## Architecture Patterns

### System Architecture Diagram

```
 [launchd StartCalendarInterval, weekday 17:15 WIB]
              │  (fires; if Mac was asleep, runs on next wake --
              │   pmset repeat wakeorpoweron @17:10 WIB pre-wakes it)
              ▼
 [caffeinate -s  wraps invocation ──► scripts/daily_engine.py --date today]
              │
              ├─ triggers.write_date / risk.write_date / grading (existing, Phase 5/6)
              ├─ render_brief / render_scorecard (existing, Phase 6)
              ├─ NEW: append RunLogRow to ledger/run_log.jsonl
              │        (status: OK | PARTIAL | FAILED, timing, tickers, tokens=0,
              │         blocking_gap: bool, ack_at: null)
              ├─ git add reports/daily/*.md reports/scorecard.md ledger/*.jsonl
              │        └─ existing conditional commit (no-op if nothing changed → OPS-03)
              └─ NEW: fire local notification (quiet-day: self-contained body,
                       action-day: short body + "Acknowledge" button via `alerter`)
                       │
                       ▼ (operator taps Acknowledge)
                 small callback script reads alerter's stdout result,
                 patches this run's RunLogRow.ack_at, commits the one-line diff

 ── separate process, separate host ──────────────────────────────────────────
 [GitHub Actions schedule: cron, e.g. 30 11 * * 1-5 UTC == 18:30 WIB weekdays]
              │
              ▼
 actions/checkout (default GITHUB_TOKEN, contents: read)
              │
              ▼
 read ledger/run_log.jsonl -- does a row exist for today (WIB date)?
   status == OK and blocking_gap == false?  ──► exit 0, no alert (quiet week)
   missing row / status in {PARTIAL, FAILED} / blocking_gap == true
              │
              ▼
        exit 1  ──► GitHub's built-in failed-scheduled-workflow notification
                     fires to the operator (email / GitHub notification centre) --
                     zero application code, zero new secret.
```

### Recommended Project Structure
```
scripts/
├── daily_engine.py          # existing -- gains two new steps: run-log append, notify
├── notify_daily.py          # NEW -- composes quiet/action body, calls `alerter`, returns result
├── ack_callback.py          # NEW -- patches ack_at into the day's RunLogRow given a run date
ledger/
├── run_log.jsonl            # NEW -- one RunLogRow per invocation, append-only
engine/
├── schema/
│   ├── run_log.py           # NEW -- RunLogRow Pydantic model, mirrors override.py conventions
.github/
├── workflows/
│   ├── daily-watchdog.yml   # NEW -- the GH Actions dead-man's-switch
launchd/
├── com.idxresearch.dailyengine.plist   # NEW -- not installed via git; copied to
│                                          ~/Library/LaunchAgents/ manually or by a setup script
```
(`launchd/` as a source-of-truth directory for the plist template, distinct from the actual
installed copy in `~/Library/LaunchAgents/`, is a common pattern so the plist is versioned even
though `launchd` itself reads from the user Library path, not the repo.)

### Pattern 1: `launchd` weekday-only `StartCalendarInterval`
**What:** An array of `StartCalendarInterval` dictionaries, one per weekday, each specifying
`Hour`/`Minute`/`Weekday`. `launchd` treats a missing key as a wildcard, so `Weekday: 1` alone
(no Hour/Minute) would fire every minute of every Monday — every dictionary in the array must
fully specify `Hour`, `Minute`, and `Weekday` together.
**When to use:** OPS-01's "after close on every trading day" requirement. `Weekday` values are
0 or 7 = Sunday, 1 = Monday, … 6 = Saturday (cron-style); the array below covers Mon–Fri.
**Example:**
```xml
<!-- Source: launchd.plist(5) man page, StartCalendarInterval semantics verified 2026-08-23 -->
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.idxresearch.dailyengine</string>

    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/caffeinate</string>
        <string>-s</string>
        <string>/path/to/.venv/bin/python</string>
        <string>/path/to/idx-research/scripts/daily_engine.py</string>
        <string>--date</string>
        <string>today</string> <!-- NOTE: daily_engine.py's --date must accept 'today' or the
                                      plist must shell out to compute today's ISO date; verify
                                      CLI accepts this, else wrap in a one-line shell script. -->
    </array>

    <key>StartCalendarInterval</key>
    <array>
        <dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>17</integer><key>Minute</key><integer>15</integer></dict>
        <dict><key>Weekday</key><integer>2</integer><key>Hour</key><integer>17</integer><key>Minute</key><integer>15</integer></dict>
        <dict><key>Weekday</key><integer>3</integer><key>Hour</key><integer>17</integer><key>Minute</key><integer>15</integer></dict>
        <dict><key>Weekday</key><integer>4</integer><key>Hour</key><integer>17</integer><key>Minute</key><integer>15</integer></dict>
        <dict><key>Weekday</key><integer>5</integer><key>Hour</key><integer>17</integer><key>Minute</key><integer>15</integer></dict>
    </array>

    <key>StandardOutPath</key>
    <string>/path/to/idx-research/logs/daily_engine.out.log</string>
    <key>StandardErrorPath</key>
    <string>/path/to/idx-research/logs/daily_engine.err.log</string>

    <key>RunAtLoad</key>
    <false/>
</dict>
</plist>
```
Note `Hour: 17, Minute: 15` is WIB local wall-clock time **only if** the plist's launchd instance
runs in the Mac's local timezone set to Asia/Jakarta, or the operator is physically in WIB. If the
operator's Mac is set to a different timezone, the Hour must be converted accordingly — `launchd`
has no timezone key; it always uses system local time. Flag this as an operator-environment
assumption to confirm at plan time (see Open Questions).

### Pattern 2: Pre-waking the Mac with `pmset repeat`
**What:** A one-time (not per-plist) `pmset` schedule that wakes/powers-on the Mac a few minutes
before the `launchd` fire time, every weekday.
**When to use:** Mitigates the CONTEXT.md-named risk that `launchd` does not fire while the Mac is
fully asleep — `pmset` is the only subsystem that can initiate a hardware wake on a schedule.
**Example:**
```bash
# Source: pmset(1) man page, read directly 2026-08-23. Must run as root (sudo).
# "MTWRF" = Monday..Friday; wakes/powers on 5 minutes before the 17:15 launchd trigger.
sudo pmset repeat wakeorpoweron MTWRF 17:10:00
# Verify:
pmset -g sched
```
**Caveats (see Pitfalls):** `pmset repeat` supports only **one** wake/poweron pair globally — it
cannot coexist with an unrelated existing wake schedule the operator may already have (e.g. a
Time Machine backup wake window). This must be confirmed empty or reconciled at execution time,
not assumed.

### Pattern 3: `alerter` notification with a real Acknowledge button
**What:** `alerter`'s `--actions` flag posts one or more labelled buttons; its process blocks
and prints the clicked label (or a sentinel like `@TIMEOUT`/`@CLOSED`) to stdout on exit.
**When to use:** DELIV-04's action-day push.
**Example:**
```bash
# Source: vjeantet/alerter README, fetched 2026-08-23.
ANSWER="$(alerter -title "IDX Brief — Action Needed" \
  -message "2 decisions needed. Tap to acknowledge." \
  -actions "Acknowledge" \
  -timeout 3600 \
  -open "file:///path/to/idx-research/reports/daily/${DATE}.md")"

case "$ANSWER" in
  "Acknowledge") python scripts/ack_callback.py --date "${DATE}" ;;
  "@TIMEOUT"|"@CLOSED") : ;; # no ack recorded -- this is the measurable non-read the
                              # feature exists to detect, not an error
esac
```
For the **quiet-day** push (DELIV-02, "self-contained, no tap to read"), skip `--actions`
entirely and put the full quiet-day summary directly in `-message` — no button, no `-open`, no
ack expected (D-05/D-06 only require acknowledgement on an *action* day).

### Anti-Patterns to Avoid
- **Relying on `terminal-notifier -execute` as an ack proxy:** it fires on any click of the
  notification body, including an accidental dismiss-area tap, and cannot distinguish
  "acknowledged" from "closed." This would make DELIV-04's "genuinely measurable" claim false
  while looking implemented. Use `alerter`'s labelled `--actions` instead.
- **Treating `launchd`'s wake-on-schedule coalescing as sufficient**: two missed
  `StartCalendarInterval` firings while asleep collapse into a single firing on wake, which is
  correct for "don't double-run," but does nothing to guarantee the Mac wakes *close to* 17:15 —
  it could sit asleep until the operator manually opens the lid the next morning, at which point
  `daily_engine.py --date today` would run for the wrong `today`. Pairing with `pmset repeat
  wakeorpoweron` is not optional if unattended reliability is the goal.
- **Running the GH Actions watcher on the same schedule as the engine invocation:** the cutoff
  must be materially later than 17:15 WIB (CONTEXT.md's own example, 18:30 WIB) to leave slack for
  a slow run, and to absorb GitHub Actions' own documented scheduling jitter/delay at the top of
  the hour — do not choose a cutoff on the hour boundary.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| macOS notification with a real button callback | A custom PyObjC/`UNUserNotificationCenter` listener polling Notification Center | `alerter` | This exact problem (action buttons + captured callback) is what `alerter` was written and is maintained for; a hand-rolled listener needs an always-running background process and undocumented SQLite/XPC access. |
| Waking a sleeping Mac on a schedule | A LaunchDaemon that polls `pmset -g` in a loop | `pmset repeat wakeorpoweron` | This is a single, purpose-built OS primitive; a polling daemon would itself need to survive sleep to check whether it's time to wake up, which is circular. |
| Detecting "did today's commit land" from outside the Mac | A custom external server/webhook receiver | GitHub Actions `schedule:` + `actions/checkout` reading the repo it's already hosted in | The repo is already on GitHub (GOV-01..04); no new infrastructure is needed to read its own commit history or a committed status file. |
| Append-only, git-diffable, schema-validated log | A bespoke append function / ad hoc dict-to-JSON writer | The `ledger/*.jsonl` + `engine/schema/*.py` Pydantic pattern already established by `predictions.jsonl`/`overrides.jsonl` | Four other logs in this codebase already solve "append-only, one-JSON-object-per-line, fixed key order, single designated writer, immutability rule documented in `ledger/README.md`" — reusing it is a net-new ~5 lines of schema code, not a new format decision. |

**Key insight:** every piece of this phase has an existing, narrowly-scoped tool or in-repo
pattern that solves it exactly — the risk in this phase is not "no tool exists" but "the tool
CONTEXT.md assumed (`terminal-notifier`) turns out not to do the one thing (DELIV-04) it was
picked for." Verify tool capability before locking the plan to it, which is what this research
does for all three named tools (`terminal-notifier`, `osascript`, `alerter`).

## Common Pitfalls

### Pitfall 1: Assuming `launchd` will wake the Mac
**What goes wrong:** The scheduled run silently never happens on a day the Mac was asleep/lid
closed at 17:15 WIB, and nothing alerts until the 18:30 WIB GH Actions cutoff — which is correct
behavior for OPS-04, but avoidable entirely with `pmset`.
**Why it happens:** `launchd`'s own documentation describes wake-on-fire behavior in a way that
reads as if it wakes the machine; it only *reacts* to an already-awake state or a wake the OS
initiated for another reason (lid open, external wake event).
**How to avoid:** Pair every `launchd` `StartCalendarInterval` job with a `pmset repeat
wakeorpoweron` a few minutes earlier, as shown in Pattern 2.
**Warning signs:** `pmset -g sched` shows no repeating wake event, or shows one already claimed by
something else (only one pair is allowed system-wide).

### Pitfall 2: `pmset repeat` only allows one wake/poweron pair, globally
**What goes wrong:** If the operator's Mac already has a scheduled wake for something else (Time
Machine, a corporate MDM policy), setting a new `pmset repeat wakeorpoweron` silently replaces it
rather than adding a second schedule.
**Why it happens:** `pmset(1)`'s own man page states plainly: "you may only have one pair of
repeating events scheduled."
**How to avoid:** Run `pmset -g sched` before writing the new schedule and require the operator to
confirm no conflicting wake event exists, or reconcile explicitly (e.g. treat the daily-brief wake
as authoritative and document the tradeoff).
**Warning signs:** An existing scheduled backup or maintenance task stops running after this
phase's setup step.

### Pitfall 3: `daily_engine.py --date today` on a `launchd`-fired process is a bare string, not a live date
**What goes wrong:** If the plist's `ProgramArguments` array literally contains the string
`"today"`, and `daily_engine.py`'s `--date` argument expects an ISO `YYYY-MM-DD` (per
`_parse_args`'s `dt.date.fromisoformat(args.date)`), the run will crash with a `ValueError` on
every single invocation.
**Why it happens:** `launchd`'s `ProgramArguments` are static strings baked into the plist at
write time — there is no shell expansion of `$(date +%F)` inside a plist array.
**How to avoid:** Confirmed by reading `scripts/daily_engine.py` directly: `_parse_args` calls
`dt.date.fromisoformat(args.date)` with no special-case for `"today"`. The plist must instead
invoke a tiny wrapper shell script (`scripts/run_daily.sh`) that computes `TODAY=$(date +%F)` and
calls `daily_engine.py --date "$TODAY"`, or `daily_engine.py` needs a new `--date today` branch
added in this phase. **This is a genuine planning decision, not solved by existing code.**
**Warning signs:** `StandardErrorPath` log shows a traceback on every scheduled run despite manual
`--date 2026-08-24` invocations working fine.

### Pitfall 4: GitHub Actions `schedule:` firing late enough to give a false negative
**What goes wrong:** The watchdog workflow itself is delayed by GitHub's documented queueing
(worse at the top of the hour, can be 15-60+ minutes under load), and could check for today's
commit *before* a legitimately-slightly-late local run has landed, firing a false alert.
**Why it happens:** `schedule:` events are explicitly best-effort, not guaranteed-on-time,
per GitHub's own docs (already flagged in CLAUDE.md §7).
**How to avoid:** Do not schedule the cutoff check exactly on the hour; and build in the cutoff
buffer CONTEXT.md's own example already uses (18:30 WIB cutoff vs. 17:15 WIB run — 75 minutes of
slack), which comfortably absorbs GH Actions' typical jitter *and* a slow pipeline run.
**Warning signs:** Repeated "false" absence alerts on days the brief did in fact land, just
slightly late.

### Pitfall 5: Confusing OPS-02's "logged" with the brief markdown itself
**What goes wrong:** Treating `reports/daily/{date}.md`'s existence as sufficient evidence of
"status, timing, tickers covered, and token usage" (OPS-02's literal wording) — the brief markdown
has no structured `status`/`timing`/`token_usage` fields; `_degraded_brief_markdown` proves a
brief file can exist even when everything downstream of trigger evaluation failed, so "brief
exists" is not the same signal as "run succeeded cleanly."
**Why it happens:** The brief and the run-log look like they should be the same artifact since
they're written in the same commit.
**How to avoid:** Treat `ledger/run_log.jsonl` (or `reports/status.md`, whichever the plan
chooses) as the OPS-02/OPS-07 source of truth, separate from the brief markdown. `daily_engine.py`
already distinguishes these internally via `DailyRunOutcome`'s fields (`quiet`, `decisions`,
`graded`, `committed`, `errors`) — this dataclass is the natural source for populating a
`RunLogRow`, since every field OPS-02 asks for already exists on it except `tickers_covered` and
`token_usage` (token usage is trivially `0` for this LLM-free phase, per BRIEF-02's zero-token
quiet-day contract — but OPS-02 still requires the *field* to be present and honest, not omitted).
**Warning signs:** Planner writes tasks that parse markdown to extract "status" instead of adding
one new field to `DailyRunOutcome`'s construction path.

## Code Examples

### Composing a `RunLogRow` from `daily_engine.py`'s existing `DailyRunOutcome`
```python
# Source: read directly from scripts/daily_engine.py, DailyRunOutcome dataclass (lines 57-71)
# The plan should add a status derivation function, e.g.:
def run_status(outcome: DailyRunOutcome) -> Literal["OK", "PARTIAL", "FAILED"]:
    if outcome.skipped:
        return "OK"  # not a trading day is not a failure
    if not outcome.committed and outcome.errors:
        return "FAILED"       # nothing landed at all
    if outcome.errors:
        return "PARTIAL"      # something landed, but a step broke (OPS-05: as loud as FAILED)
    return "OK"
```

### GitHub Actions watchdog workflow (fails on purpose to trigger GitHub's own notification)
```yaml
# Source: pattern assembled from docs.github.com/en/actions (schedule event, GITHUB_TOKEN docs),
# fetched 2026-08-23. No PAT required -- default token is checkout-scoped read access.
name: daily-watchdog
on:
  schedule:
    - cron: "35 11 * * 1-5"   # 18:35 WIB (UTC+7) = 11:35 UTC, Mon-Fri; offset from :30 to
                               # dodge GH Actions' documented top-of-hour congestion
permissions:
  contents: read
jobs:
  check-heartbeat:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: verify today's run landed cleanly
        run: |
          TODAY=$(TZ="Asia/Jakarta" date +%F)
          ROW=$(grep "\"date\": \"$TODAY\"" ledger/run_log.jsonl || true)
          if [ -z "$ROW" ]; then
            echo "::error::No run_log row for $TODAY -- pipeline did not run"
            exit 1
          fi
          echo "$ROW" | grep -q '"status": "OK"' && \
          echo "$ROW" | grep -q '"blocking_gap": false' || {
            echo "::error::Today's run was PARTIAL/FAILED or hit a BLOCKING gap: $ROW"
            exit 1
          }
```
(A real implementation should parse JSON with `jq` or Python rather than `grep`, shown minimally
here; the exact parsing approach is a planning decision, not a research finding.)

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|---------------|--------|
| `terminal-notifier` with `-actions` for button clicks | `alerter` (vjeantet fork) for action buttons; `terminal-notifier` for simple fire-and-forget notifications only | `terminal-notifier` 2.0 (project README states the removal plainly, no exact date captured beyond "2.0") | Any plan or prior blueprint text assuming `terminal-notifier` handles DELIV-04 needs correcting before task-writing. |
| `cron` for scheduled macOS jobs | `launchd` | macOS 10.4+ (long-standing) | Already correctly assumed in CONTEXT.md; noted for completeness. |

**Deprecated/outdated:**
- `terminal-notifier -actions`: removed in 2.0; do not plan around it.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The operator's Mac's system timezone is set to Asia/Jakarta (WIB), so `launchd`'s local-time `Hour: 17, Minute: 15` maps directly to 17:15 WIB | Pattern 1 | If the Mac is on a different timezone, the plist's Hour/Minute must be recalculated, or the pipeline fires at the wrong wall-clock time relative to IDX close. Cheap to confirm (`ls -la /etc/localtime` or asking the operator) — flagged as an Open Question, not assumed silently. |
| A2 | `daily_engine.py --date` has no `"today"` literal support today, based on reading `_parse_args`'s `dt.date.fromisoformat` call with no special-casing | Pitfall 3 | If wrong (some special-casing exists elsewhere the research didn't find), the wrapper-script task in the plan would be unnecessary busywork; if right and unaddressed, every scheduled run crashes. Low risk either way since the fix is cheap and the current code was read directly, not inferred. |
| A3 | No existing `pmset repeat` schedule occupies the operator's Mac already | Pitfall 2 | If wrong, installing this phase's wake schedule silently breaks an existing scheduled task (e.g. backups). Must be checked live at execution time with `pmset -g sched`, not assumed from research. |

**If this table is empty:** N/A — three assumptions logged above, all flagged as cheap-to-verify
Wave-0/execution-time checks rather than locked research facts.

## Open Questions (RESOLVED)

1. **Does `daily_engine.py` need a `--date today` mode, or should the plist call a wrapper shell
   script that resolves the date before invoking Python?**
   - What we know: the current CLI requires an ISO date string; `launchd` plists cannot do shell
     expansion inline.
   - What's unclear: which the planner prefers — a one-line change to `daily_engine.py`'s
     `_parse_args`, or a separate `scripts/run_daily.sh` wrapper (cleaner separation, matches
     "don't touch Phase 6's finished code" spirit, but adds a file).
   - Recommendation: wrapper script — lower blast radius on an already-tested, already-merged
     Phase 6 file.
   - **RESOLVED:** Wrapper script, as recommended. See `scripts/run_daily.sh` (07-02-PLAN.md, Task 3).

2. **What is the exact operator machine timezone, and does IDX close time (typically ~16:00-16:15
   WIB depending on session) leave enough buffer before a 17:15 WIB `launchd` trigger?**
   - What we know: CONTEXT.md's own example uses 17:15 WIB as "after close."
   - What's unclear: whether this research session's environment (which returned macOS 15.5, no
     explicit timezone probe run) matches the operator's actual production Mac timezone setting.
   - Recommendation: confirm with `sudo systemsetup -gettimezone` (or the GUI) as an execution-time
     check, not a research-time one — this doesn't block planning, just needs a task to verify.
   - **RESOLVED:** Deferred to execution-time verification, as recommended. See the
     `sudo systemsetup -gettimezone` check in 07-06-PLAN.md (Task 1).

3. **Should the GitHub Actions watchdog also create/update a GitHub Issue as a durable,
   dashboard-visible backup to the email notification, or is the fail-and-notify pattern
   sufficient for v1?**
   - What we know: fail-and-notify needs zero extra code and fits OPS-06's alert-volume target.
   - What's unclear: whether email/GitHub-notification-centre delivery is reliable enough for a
     single-user system where a missed alert has real consequences (a silently-broken pipeline
     could run unnoticed for days).
   - Recommendation: ship fail-and-notify for v1 (simplest, satisfies all locked requirements);
     note issue-creation as a fast, low-risk v1.1 enhancement if the operator ever reports missing
     an email.
   - **RESOLVED:** Fail-and-notify shipped for v1, as recommended — no issue-creation code. See
     `.github/workflows/daily-watchdog.yml` (07-04-PLAN.md, Task 2), which explicitly rejects the
     issue-creation alternative.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| `launchd` | OPS-01 | ✓ | built-in (macOS 15.5) | — |
| `pmset` | Sleep/wake mitigation | ✓ | built-in (macOS 15.5) | — |
| `caffeinate` | Prevent mid-run idle sleep | ✓ | built-in (macOS 15.5) | — |
| `osascript` | Considered for notifications | ✓ | built-in (macOS 15.5) | Not viable for DELIV-04 (no action-button callback) — see Summary |
| `terminal-notifier` | Considered for notifications | ✗ (not installed) | — | Not viable for DELIV-04 either way (no action-button support in 2.0+) — do not install |
| `alerter` (`vjeantet/tap/alerter`) | DELIV-04 acknowledgement | ✗ (not installed; tap not added) | latest is 26.5 (2024-02-19) | None — this is the load-bearing tool; install via `brew install vjeantet/tap/alerter` in Wave 0 |
| GitHub Actions | OPS-04 | ✓ (repo already uses GH Actions per GOV-01..04 CI) | platform | — |
| `git` | Commit run-log/status file | ✓ | already a hard project dependency | — |

**Missing dependencies with no fallback:**
- `alerter` is not yet installed on the operator's machine. This is a Wave-0 setup task
  (`brew install vjeantet/tap/alerter`), not a blocker to planning, but must be sequenced before
  any notification task is executable/testable.

**Missing dependencies with fallback:**
- None with a viable fallback for DELIV-04 specifically — `terminal-notifier` and `osascript`
  were both evaluated and rejected on capability grounds, not availability grounds.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | `pytest` (already the project standard, per CLAUDE.md Development Tools) |
| Config file | existing `pyproject.toml`/`pytest.ini` (not modified by this research) |
| Quick run command | `uv run pytest engine/tests/test_run_log.py -x` (new file, Wave 0) |
| Full suite command | `uv run pytest` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| OPS-02 | `RunLogRow` schema validates required fields (status, timing, tickers, token_usage) | unit | `pytest engine/tests/test_run_log_schema.py -x` | ❌ Wave 0 |
| OPS-03 | Rerunning `daily_engine.py --date` for an already-run date does not duplicate the run-log row (append-once-per-date, or overwrite-by-date) | unit | `pytest engine/tests/test_daily_engine_idempotent.py -x` | ❌ Wave 0 — new behavior this phase introduces on top of existing brief-overwrite idempotency |
| OPS-05 | A `PARTIAL` run (some step errored, brief still committed) is classified distinctly from `OK`, not silently folded into success | unit | `pytest engine/tests/test_run_log_schema.py::test_partial_status_derivation -x` | ❌ Wave 0 |
| OPS-06/D-07 | Alert-worthiness gate only fires for {no-run, partial, blocking-gap}, never for STRUCTURAL/DEGRADED-only days | unit | `pytest engine/tests/test_alert_gate.py -x` | ❌ Wave 0 |
| DELIV-04 | `ack_callback.py` patches exactly `ack_at` on the matching run-log row and rejects any other field mutation (mirrors `write_graded_fields`'s guard) | unit | `pytest engine/tests/test_ack_callback.py -x` | ❌ Wave 0 |
| GH Actions watchdog logic | The "did today's run land cleanly" check, isolated from the CI platform itself | unit (pure function over a `run_log.jsonl` fixture, not an actual scheduled workflow run) | `pytest engine/tests/test_watchdog_logic.py -x` | ❌ Wave 0 — the actual `.github/workflows/daily-watchdog.yml` cannot be unit-tested directly; extract its decision logic into a small pure Python/shell function that IS testable, and keep the YAML as a thin wrapper |

### Sampling Rate
- **Per task commit:** `uv run pytest engine/tests/test_run_log*.py engine/tests/test_ack_callback.py -x`
- **Per wave merge:** `uv run pytest`
- **Phase gate:** Full suite green before `/gsd-verify-work`; additionally, a manual one-time
  end-to-end smoke test is unavoidable for this phase specifically (`launchd`, `pmset`, and
  `alerter` are OS-level integrations that no unit test can exercise — CONTEXT.md and this
  research both treat this as an explicit operational verification step, not a gap in coverage).

### Wave 0 Gaps
- [ ] `engine/schema/run_log.py` — `RunLogRow` Pydantic model, mirrors `override.py` conventions
- [ ] `engine/tests/test_run_log_schema.py` — schema + status-derivation unit tests
- [ ] `engine/tests/test_daily_engine_idempotent.py` — rerun-same-date behavior for the new run-log step specifically (existing brief-overwrite idempotency is already covered by Phase 6, do not re-test that)
- [ ] `engine/tests/test_alert_gate.py` — pure-function test of the D-07 alert-worthiness gate
- [ ] `engine/tests/test_ack_callback.py` — ack-patch mutation guard
- [ ] `engine/tests/test_watchdog_logic.py` — extracted pure-function version of the GH Actions decision logic
- [ ] `brew install vjeantet/tap/alerter` — framework/tool install, not a test file, but blocks any notification-behavior verification

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No | Single-user local system; GH Actions uses platform-default token, no user auth surface added |
| V3 Session Management | No | N/A |
| V4 Access Control | Marginal | GitHub Actions workflow permissions block (`permissions: contents: read` / `issues: write` only) — least-privilege, no broader token scope requested |
| V5 Input Validation | Yes | `RunLogRow` (Pydantic, `extra="forbid"`) validates every field written by `daily_engine.py` and every patch written by `ack_callback.py`, mirroring `OverrideEntry`'s existing pattern |
| V6 Cryptography | No | No secrets/crypto introduced by this phase — `GITHUB_TOKEN` is platform-managed, never a repo secret |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| A malformed/hand-edited `run_log.jsonl` row causes the GH Actions watchdog to silently pass a bad day as OK | Tampering | Pydantic validation (`extra="forbid"`, `Literal` status enum) on write; the watchdog should fail closed (treat unparseable JSON as FAILED, not OK) |
| Overly broad `GITHUB_TOKEN` permissions on the watchdog workflow (e.g. defaulting to `write-all`) | Elevation of Privilege | Explicit `permissions:` block scoped to `contents: read` (+ `issues: write` only if issue-creation is added later) |
| `ack_callback.py` allowing any field, not just `ack_at`, to be patched via a compromised or buggy invocation | Tampering | Reuse `write_graded_fields`'s existing guard pattern: validate the patch keys against an explicit allow-list (`{"ack_at"}`) before writing, raising rather than silently ignoring extras |

## Sources

### Primary (HIGH confidence)
- `launchd.plist(5)` man page — `StartCalendarInterval`, `StartInterval` semantics, confirmed no `WakeSystem` key exists — read directly via WebFetch of manpagez.com mirror, 2026-08-23
- `pmset(1)` man page — read directly via `man pmset` on the actual research environment (Darwin, macOS 15.5), 2026-08-23 — `repeat wakeorpoweron`, "only one pair of repeating events" constraint
- `caffeinate(8)` man page — read directly via `man caffeinate`, 2026-08-23
- `github.com/julienXX/terminal-notifier` README — action-button removal in 2.0, `-execute` flag semantics — fetched 2026-08-23
- `github.com/vjeantet/alerter` README + releases page — `--actions`, `--json`, stdout result, macOS 13+ requirement, v26.5 (2024-02-19) — fetched 2026-08-23
- `docs.github.com/en/actions/using-workflows/events-that-trigger-workflows` — `schedule:` cron minimum interval (5 min), 60-day public-repo auto-disable, load-based delay caveat — fetched 2026-08-23
- `docs.github.com/en/actions/how-tos/security-for-github-actions/security-guides/use-github_token-in-workflows` — default `GITHUB_TOKEN` scoping, no PAT needed for same-repo checkout+read — fetched 2026-08-23
- Direct repo reads: `scripts/daily_engine.py`, `engine/checks/event_log.py`, `engine/ledger/store.py`, `engine/schema/override.py`, `ledger/README.md`, `ledger/overrides.jsonl`, `.planning/phases/02-idx-access-host-foundation/02-SPIKE-1-RECORD.md`, `.planning/phases/06-daily-brief-ledger-automation/06-CONTEXT.md`, `.planning/phases/07-scheduling-delivery-operations/07-CONTEXT.md`, `.planning/REQUIREMENTS.md`, `.planning/STATE.md`

### Secondary (MEDIUM confidence)
- `docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs` — failed-scheduled-workflow notification behavior, configurable "only notify for failed workflows" — summarized via WebSearch, cross-referenced against GitHub Community Discussions on the same topic

### Tertiary (LOW confidence)
- None retained as load-bearing — all WebSearch findings above were cross-verified against an official doc or a man page before being stated as fact in this document.

## Metadata

**Confidence breakdown:**
- Standard stack (`alerter` vs `terminal-notifier`/`osascript`): HIGH — verified against both projects' own documentation, not just secondary commentary
- launchd/pmset architecture: HIGH — verified against man pages read directly in this environment
- GitHub Actions dead-man's-switch design: MEDIUM-HIGH — cron/token mechanics verified against official docs; the exact notification UX (email vs. in-app) depends on the operator's personal GitHub notification settings, which this research cannot inspect
- Run-log/status-file schema: HIGH — directly modeled on an existing, working, tested in-repo pattern (`overrides.jsonl`/`override.py`), not invented from scratch

**Research date:** 2026-08-23
**Valid until:** 30 days for the launchd/pmset/GitHub Actions mechanics (stable OS/platform APIs); 90 days is reasonable for the `alerter` tool choice specifically, since it is a small, infrequently-updated project — re-check its release page if this phase's execution slips past several months.
