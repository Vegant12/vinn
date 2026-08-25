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

| Behaviour | Requirement | Observed on | Result | Evidence |
|---|---|---|---|---|
| `launchd` install (schedule loaded) | OPS-01 | 2026-08-24 | PASS, after two bugs fixed | `launchctl print gui/$(id -u)/com.idxresearch.dailyengine` showed five calendar intervals once a stale, root-owned duplicate plist at `/Library/LaunchAgents/` (pointing at a nonexistent volume path — missing the trailing ` 1`) was removed and the correct `~/Library/LaunchAgents/` copy was reloaded. |
| `launchd` firing the pipeline unattended | OPS-01 | 2026-08-24 | PASS, after two more bugs fixed | `launchctl kickstart -p gui/$(id -u)/com.idxresearch.dailyengine` initially failed instantly with exit 78 (`EX_CONFIG`) via `posix_spawn ... error 0x1 - Operation not permitted` — confirmed via isolated tests that `launchd` refuses to open `StandardOutPath`/`StandardErrorPath` on this external SSD, even for a fully-trusted binary like `/bin/sh`. Fixed by moving stdout/stderr to `~/Library/Logs/idxresearch/` (boot volume) and naming `/bin/sh` explicitly in `ProgramArguments` — see `launchd/com.idxresearch.dailyengine.plist` and RUNBOOK.md. A second bug (`.venv`'s editable `engine` install was stale, since `run_daily.sh` calls `.venv/bin/python` directly and never triggers `uv run`'s auto-sync) caused `ModuleNotFoundError` until `uv sync` repaired it; `run_daily.sh` now fails loudly with a fix instruction instead. After both fixes, the job fires via `launchd` and runs to completion (exit 1, no crash) — blocked only by a Phase 3 data-freshness gap (Postgres market data loaded only through 2026-07-31, so `daily_engine.py` reports a controlled `ERROR ... outside the loaded range` for today rather than producing a brief). Accepted as a known, documented gap — not a Phase 7 defect. |
| Acknowledge button (DELIV-04) | DELIV-04 | 2026-08-24 | PASS, after two bugs fixed, then a real test-fixture gap | `Notification.argv()` built single-dash flags (`-title`, `-message`, ...) but the installed `alerter` (26.5, a Swift rewrite) accepts only double-dash long options — confirmed against `alerter --help`; fixed in `scripts/notify_daily.py`. Separately, `alerter` 26.5 has **no `--open`/URL flag at all**, so DELIV-03's "tap to open" had no mechanism to hang off; reworked so `main()` calls `open(1)` itself when the operator clicks Acknowledge. **No run-log row existed on this machine at all** (nothing had completed successfully yet), so a synthetic `RunLogRow` (status=OK, decisions=1, dated 2026-08-24) was constructed via `engine.ledger.run_log_store.upsert_run_row` purely to exercise this check — **this synthetic row is what appears in `ledger/run_log.jsonl` and the `ack(DELIV-04): 2026-08-24 acknowledged...` commit; it is test fixture data, not a real production run.** Also found: macOS notification permissions for the `com.apple.Terminal` sender identity (which `alerter` impersonates by default) were initially restricted (`content_visibility = 0` in `com.apple.ncprefs`) and had to be enabled by the operator in System Settings before the banner displayed at all. After all of the above, clicking Acknowledge correctly stamped `ack_at` and produced the `ack(DELIV-04):` commit within seconds. |
| Watchdog dispatch + forced failure (OPS-04) | OPS-04 | 2026-08-25 | PASS, but only after `main` was pushed to GitHub for the first time | `daily-watchdog.yml` had been committed (plan 07-04) but never pushed — local `main` was 31 commits ahead of `origin/main`, so `gh workflow list` couldn't even see it. Pushed (repo confirmed private first) before this check could run at all. The dispatched run (`gh workflow run daily-watchdog`) itself came back **failed** — not a bug: real wall-clock time had crossed into 2026-08-25 WIB with no real pipeline run yet that day, so the watchdog correctly detected the missing row (`OPS-04: no run_log row for 2026-08-25 -- the daily pipeline did not run`, exit 1) and this dispatch doubled as a genuine, real-world failure-path exercise. The local forced check (`watchdog_logic 1999-01-01`) printed the exact expected `::error title=watchdog::` line and exited 1. **A real GitHub notification for the failing run was confirmed received by the operator** — the one link nothing in the repository could otherwise verify. |
| Sleep/wake (OPS-01) | OPS-01 | — | NOT ATTEMPTED (operator choice) | Optional per 07-06-PLAN.md Task 2 check 5. Not exercised this session. The watchdog (OPS-04, confirmed working above) is therefore the real safety net for a missed wake, not `pmset repeat` — record this as the honest current state rather than an assumed guarantee, per RUNBOOK.md's existing "Named risk" note. |

**Separately discovered and fixed:** the full test suite (`uv run pytest -q`) hung indefinitely once `alerter` was actually installed, because `engine/tests/test_daily_engine.py` and `engine/tests/test_daily_engine_idempotent.py` never mocked `notify_daily.main` — every action-day test invocation called the real `alerter` with a blocking Acknowledge button and nothing was there to click it. Fixed by mocking `notify_daily.main` in both files' shared fixtures (`daily_repo` / `patched`). Also fixed an unrelated pre-existing failure in `test_settings.py` where `Settings()` picked up the real repo-root `.env`'s `IDX_POSTGRES_DSN` instead of testing bare defaults (`_env_file=None` now used).

## Open items

- Sleep/wake (Task 2 check 5, optional) was not attempted by operator choice. The watchdog is the verified real safety net for a missed unattended run, not `pmset repeat` waking the Mac — this should not be treated as a guarantee.
- The market-data staleness gap (loaded through 2026-07-31) blocks a fully clean end-to-end launchd smoke test with real data; a real trading-day run has not yet been observed end-to-end.
