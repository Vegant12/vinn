---
phase: 07
recorded: 2026-08-23
---

# Phase 07 — Operational Evidence Record

> Observed evidence for the OS-level integrations no unit test can cover.
> Per 07-VALIDATION.md's "Manual-Only Verifications" table and 07-RESEARCH.md's
> Assumptions Log (A1/A2/A3) and Open Questions 1/2.

## Environment

| Assumption | Research claim | Observed | Verdict |
|------------|-----------------|----------|---------|
| A1 machine timezone | `Asia/Jakarta` | `sudo systemsetup -gettimezone` → `Time Zone: Asia/Jakarta` | CONFIRMED — no plist `Hour`/`Minute` adjustment needed |
| A3 no existing pmset repeat | none | `pmset -g sched` → empty output (no repeating wake events) | CONFIRMED — safe to install `pmset repeat` without reconciling a prior schedule |
| alerter availability | not installed, install via `vjeantet/tap/alerter` | `which alerter` → `/opt/homebrew/bin/alerter`; `alerter -help` lists `--actions <actions>` (dropdown-capable action buttons); version 26.5 installed via the tap | CONFIRMED — installed clean after a one-time unrelated Homebrew ownership fix (`sudo chown -R ssd /opt/homebrew`, pre-existing local environment issue, not a research or plan defect) |
| macOS version | 15.5, alerter needs 13+ | `sw_vers` → `ProductVersion: 15.5`, `BuildVersion: 24F74` | CONFIRMED — well above the 13+ floor |

**Note on the install hiccup:** the first `brew install vjeantet/tap/alerter` attempt failed with
`/opt/homebrew is not writable` — a pre-existing local Homebrew ownership issue on this machine
(unrelated to this phase's code or research), not a discrepancy in 07-RESEARCH.md's claims. Fixed
once with `sudo chown -R ssd /opt/homebrew`; the retry succeeded cleanly.

## Observed integrations

*(To be completed after Task 2's operator smoke test — see 07-06-PLAN.md Task 2 for the five checks.)*
