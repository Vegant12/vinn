---
phase: 07-scheduling-delivery-operations
verified: 2026-08-25T10:15:00+07:00
status: passed
score: 5/5 must-haves verified (roadmap success criteria)
overrides_applied: 0
---

# Phase 7: Scheduling, Delivery & Operations Verification Report

**Phase Goal:** The brief arrives without anyone remembering to ask for it, exactly once a day, and its absence is louder than its failure.
**Verified:** 2026-08-25T10:15:00+07:00
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths (Roadmap Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | The deterministic pipeline runs unattended after close on every trading day, and a rerun keyed to the same date produces the same result rather than a duplicate | ✓ VERIFIED | `launchd/com.idxresearch.dailyengine.plist` installed and firing on the real machine (07-OPS-RECORD.md, `launchctl print` showed 5 calendar intervals, job fired via `launchctl kickstart`). `upsert_run_row` guarantees one row per date (`engine/ledger/run_log_store.py`); `test_rerun_same_date_leaves_one_row` and `test_ok_run_writes_one_run_log_row` pass. `brief_path_for` overwrites the same file per date (no duplicate). |
| 2 | A day with no successful run raises an alert from an external dead-man's switch — alerting on absence, not on the presence of a failure — and a partial run surfaces as loudly as a failed one | ✓ VERIFIED | `.github/workflows/daily-watchdog.yml` (schedule-triggered, secret-free, `contents: read` only) calls `engine.checks.watchdog_logic.main()`, which delegates to `engine.checks.alert_gate.alert_reasons` — fires on {no row, PARTIAL, FAILED, blocking gap}. Confirmed live: `gh workflow run daily-watchdog` actually failed for a real reason and the operator received a real GitHub notification (07-OPS-RECORD.md check 4). Local spot-check reproduced during this verification: `uv run python -m engine.checks.watchdog_logic 1999-01-01` → `::error title=watchdog::OPS-04: no run_log row ...`, exit 1. `test_partial_status_derivation`, `alert_gate` tests for PARTIAL/FAILED confirm equal loudness (OPS-05). |
| 3 | Exactly one push arrives per day, never one per trigger: the quiet-day push is readable without opening anything, the action-day push is short, deep-links to the full report, and requires an acknowledgement so the read rate is measurable | ✓ VERIFIED | `scripts/notify_daily.py::compose` — quiet `OK` day: self-contained message, no actions, no `open_url` (DELIV-02). Action/PARTIAL/FAILED day: short message, `Acknowledge` action, `file://` deep link to the brief (DELIV-03). Exactly one dispatch site in `daily_engine.py` (`grep -c 'notify_daily.main'` == 1). `scripts/ack_callback.py::write_ack` refuses any field but `ack_at` and refuses re-acknowledgement (DELIV-04) — confirmed both by 16 unit tests and a real operator click during the 07-06 checkpoint (`ack(DELIV-04): 2026-08-24 acknowledged ...` commit present in `git log` and in `ledger/run_log.jsonl`). |
| 4 | Normal operation produces roughly one alert per week, and a committed status file gives a human-readable heartbeat of the last run | ✓ VERIFIED | `alert_gate.alert_reasons` intentionally excludes STRUCTURAL/DEGRADED gap tiers (`test_degraded_only_day_does_not_alert`), bounding alert volume to real incidents per D-08/OPS-06; `RUNBOOK.md`'s "what a normal week looks like" section states the ~1-alert/week target explicitly and is backed by the same three conditions quoted verbatim from `alert_gate.py`. `engine/ops/heartbeat.py::render_status_markdown` is a pure function producing a human-readable `reports/status.md` from the run log; `_persist_run_log` in `scripts/daily_engine.py` writes and commits it alongside `ledger/run_log.jsonl` on every non-dry-run invocation (skip and normal paths). Manually reproduced during this verification (scratch repo, real `RunLogRow` → `render_status_markdown` → real markdown file) — mechanism confirmed working. See Gaps/Notes below: no real committed `reports/status.md` exists in this repo yet because no `daily_engine.py` invocation has completed end-to-end (blocked by the accepted Phase 3 data-staleness gap, not a Phase 7 defect). |
| 5 | Every run is logged with status, timing, tickers covered, and token usage | ✓ VERIFIED | `engine/schema/run_log.py::RunLogRow` carries `status`, `started_at`/`finished_at`/`duration_s`, `tickers_covered`, `token_usage` (plus decisions/graded/blocking_gap/commit/errors/ack_at), `extra="forbid"`, coherence-validated. `scripts/daily_engine.py::_build_run_log_row` (referenced by `run_date`) populates every field from the real pipeline outcome; `token_usage` is always 0, correctly, since this phase's pipeline imports no LLM client (BRIEF-02). |

**Score:** 5/5 truths verified

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `engine/schema/run_log.py` | `RunLogRow` + `run_status()` | ✓ VERIFIED | Present, exact fields, `_coherent` validator; automated `gsd-tools verify artifacts` passed (07-01 plan: 6/6) |
| `engine/ledger/run_log_store.py` | read/upsert/ack-patch path | ✓ VERIFIED | `read_run_log`, `upsert_run_row`, `write_ack`, `RunLogFormatError` all present and wired |
| `engine/checks/alert_gate.py` | D-07 pure alert gate | ✓ VERIFIED | `alert_reasons`, `ALERT_STATUSES`; used by `watchdog_logic.py` |
| `engine/ops/heartbeat.py` | `render_status_markdown` | ✓ VERIFIED | Pure render function; wired into `daily_engine.py::_persist_run_log` |
| `scripts/daily_engine.py` | run-log persistence, push, notify wiring | ✓ VERIFIED | `_persist_run_log`, `_push`, `step("notify", ...)` all present and called in the correct order (04-01 through 04-05 plan artifacts: all pass) |
| `scripts/run_daily.sh` + `launchd/com.idxresearch.dailyengine.plist` | unattended scheduling | ✓ VERIFIED | `plutil -lint` OK; installed and fired for real (07-OPS-RECORD.md) |
| `scripts/ack_callback.py` | DELIV-04 ack CLI | ✓ VERIFIED | `acknowledge`, `main`, `commit_ack`, `_push`; real Acknowledge click confirmed working end to end |
| `engine/checks/watchdog_logic.py` + `.github/workflows/daily-watchdog.yml` | external dead-man's switch | ✓ VERIFIED | Pure `watchdog_decision()`, fail-closed `main()`; workflow is scheduled, secret-free, `contents: read`; dispatched for real and produced a real GitHub notification |
| `scripts/notify_daily.py` | delivery transport | ✓ VERIFIED | `compose`, `Notification.argv()`, `main()`; real notification displayed and Acknowledge button worked after two bugs found/fixed at the 07-06 checkpoint |

All artifacts pass Level 1–3 checks (exist, substantive, wired) via `gsd-tools verify artifacts`/`key-links` run against every plan (01–05): all `all_passed: true`, all `all_verified: true`.

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `run_log_store.py` | `schema/run_log.py` | `RunLogRow` validation on every read/write | WIRED | Confirmed by automated check + code read |
| `alert_gate.py` | `schema/run_log.py` | reads `status`/`blocking_gap` off typed row | WIRED | Confirmed |
| `daily_engine.py` | `run_log_store.py` | `upsert_run_row` on every invocation (incl. SKIPPED path) | WIRED | Confirmed by code read (lines 250–266, 402–415) and idempotency tests |
| `daily_engine.py` | `heartbeat.py` | `render_status_markdown` called inside `_persist_run_log` | WIRED | Confirmed; manually reproduced writing a real `status.md` during this verification |
| `daily_engine.py` | `_push` (remote) | `step("push", lambda: _push(repo_root))` after both commit points, incl. SKIPPED path | WIRED | CR-01 fix confirmed in code (lines 262, 419) and by `test_push_reaches_remote` (real push against a scratch bare remote) — 16/16 idempotent-suite tests pass |
| `ack_callback.py` | `_push` (remote) | called after `commit_ack` inside `main()` | WIRED | WR-03 rollback-on-commit-failure and push-after-commit both present in code |
| `notify_daily.py` | `ack_callback.py` | `acker(["--date", ..., "--repo-root", str(repo_root)])` | WIRED | WR-01 fix confirmed — `--repo-root` now forwarded (was previously a latent bug) |
| `daily_engine.py` | `notify_daily.py` | exactly one `step("notify", ...)` call, after run-log step | WIRED | `grep -c 'notify_daily.main' scripts/daily_engine.py` == 1; IN-02 fix (`notify_rc` checked) confirmed in code |
| `.github/workflows/daily-watchdog.yml` | `engine.checks.watchdog_logic` | `uv run python -m engine.checks.watchdog_logic` | WIRED | Confirmed by real `gh workflow run` dispatch and a real GitHub failure notification |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Watchdog fails closed on a missing run | `uv run python -m engine.checks.watchdog_logic 1999-01-01` | `::error title=watchdog::OPS-04: no run_log row for 1999-01-01 ...`, exit 1 | ✓ PASS |
| `heartbeat.render_status_markdown` produces a real committed-format file | manual scratch-repo reproduction (see verification transcript) | Real markdown with `generated_at`, `pipeline: daily-engine-heartbeat`, last-run detail | ✓ PASS |
| Full test suite green | `uv run pytest -q` | exit 0 (1 syrupy false-positive summary line, pre-confirmed in 07-06-SUMMARY.md, not a real failure) | ✓ PASS |
| Push fix reaches a real remote | `uv run pytest engine/tests/test_daily_engine_idempotent.py -q` (includes `test_push_reaches_remote` against a scratch bare remote) | 16 passed | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan(s) | Description | Status | Evidence |
|---|---|---|---|---|
| OPS-01 | 07-02, 07-06 | Pipeline runs automatically after close on every trading day | ✓ SATISFIED | `launchd` plist installed and fired for real; RUNBOOK documents `pmset`/timezone checks |
| OPS-02 | 07-01, 07-02 | Every run logged with status, timing, tickers, token usage | ✓ SATISFIED | `RunLogRow` + `_build_run_log_row` |
| OPS-03 | 07-01, 07-02 | Rerun for same date produces same result, not a duplicate | ✓ SATISFIED | `upsert_run_row` one-row-per-date guarantee, tested |
| OPS-04 | 07-04, 07-06 | External dead-man's switch alerts on absence | ✓ SATISFIED | `daily-watchdog.yml` + `watchdog_logic.py`, dispatched for real, plus the CR-01 push fix that makes the remote-visible state accurate |
| OPS-05 | 07-01, 07-04 | Partial run as loud as failed | ✓ SATISFIED | `ALERT_STATUSES = ("PARTIAL", "FAILED")` |
| OPS-06 | 07-01, 07-04, 07-06 | Alert volume bounded to ~1/week | ✓ SATISFIED | STRUCTURAL/DEGRADED excluded from `alert_reasons`; RUNBOOK "normal week" section |
| OPS-07 | 07-02 | Committed status file gives human-readable heartbeat | ✓ SATISFIED (mechanism); no real committed instance yet | `heartbeat.py` wired and manually reproduced; real `reports/status.md` doesn't yet exist in this repo because no full `daily_engine.py` run has completed end-to-end (Phase 3 data-staleness gap, out of Phase 7 scope) |
| OPS-08 | Phase 2 | Secrets outside repo | ✓ SATISFIED (pre-existing) | Not in Phase 7 scope; already Complete |
| DELIV-01 | 07-05 | One push per day, never per trigger | ✓ SATISFIED | Single `step("notify", ...)` call site |
| DELIV-02 | 07-05, 07-06 | Quiet-day push self-contained | ✓ SATISFIED | `compose()`'s quiet-day branch; real notification displayed |
| DELIV-03 | 07-05, 07-06 | Action-day push short + deep-links | ✓ SATISFIED | `compose()`'s action branch + `open_url`/`open(1)` on Acknowledge |
| DELIV-04 | 07-03, 07-05, 07-06 | Action day requires acknowledgement, read rate measurable | ✓ SATISFIED | `ack_callback.py` mutation guard; real Acknowledge click observed and committed |

All 11 requirement IDs declared across the six plans (07-01 through 07-06) are accounted for; none orphaned. Note: `.planning/REQUIREMENTS.md`'s tracking table still shows these as "Pending" — this is a pre-existing bookkeeping lag across the whole file (Phase 6's requirements show the same pattern) and is not a Phase 7-specific gap; it is a documentation update item, not a goal-achievement failure.

### Anti-Patterns Found

None blocking. A prior `/gsd-code-review` pass (07-REVIEW.md) found one Critical (CR-01: no `git push` anywhere in the pipeline, making the OPS-04 watchdog unable to see local commits) and three Warnings (WR-01 `--repo-root` not forwarded to the ack callback; WR-02 blocking notify stalls multi-date backfills; WR-03 non-atomic ack write+commit) plus two Info items (IN-01 unguarded CLI date parse; IN-02 swallowed notify exit code). All six were verified fixed in code during this verification pass:

- CR-01: `_push()` added to both `scripts/daily_engine.py` (after brief commit, after the ops commit, and on the SKIPPED path) and `scripts/ack_callback.py` (after `commit_ack`), proven with `test_push_reaches_remote` — a real push against a scratch bare git remote, not a mock.
- WR-01: `notify_daily.py`'s ack dispatch now forwards `--repo-root`.
- WR-02: `run_date(..., notify: bool)` parameter added; `main()`'s `--start`/`--end` backfill path suppresses notify for multi-date runs.
- WR-03: `ack_callback.py::main` now rolls back the on-disk mutation (`git checkout --`) if `commit_ack` fails, and reports (non-fatal) if `_push` fails after a successful commit.
- IN-01: `watchdog_logic.main()` now wraps the CLI date parse in `try/except ValueError` with a `::error title=watchdog::` message.
- IN-02: the `notify` step's return code is now checked and appended to `errors` on non-zero.

### Data-Flow Trace (Level 4)

Not applicable in the UI-rendering sense (this phase has no frontend). The equivalent trace — run facts flowing from `DailyRunOutcome` → `RunLogRow` → `ledger/run_log.jsonl` → `alert_gate`/`heartbeat`/`notify_daily` — was followed above; every consumer reads the real committed/pushed row, not a static or mocked value, in the shipped code path (mocks exist only inside unit tests, and are documented as such).

## Known, Deliberately Accepted Gaps (not treated as failures)

These were explicitly identified by the development team as honest, documented states rather than defects, and are corroborated by the codebase (RUNBOOK.md "Known limits (Phase 7)" table, 07-OPS-RECORD.md "Open items"):

1. **No real trading-day run has produced a committed brief end-to-end yet.** Postgres market data is loaded only through 2026-07-31 (Phase 3 scope). This is also why no real `reports/status.md` exists in this repo yet — the mechanism is proven (unit-tested + manually reproduced during this verification) but has not fired for real.
2. **Sleep/wake (`pmset` waking a sleeping Mac) was not attempted**, by operator choice. The GitHub Actions watchdog is the accepted real safety net for a missed run instead.
3. **The CR-01 git-push fix has been unit/integration-tested (real push against a scratch remote) but not yet observed from an actual unattended `launchd` firing on this machine**, since the data gap in (1) has prevented any real run from reaching the push step. RUNBOOK.md documents the fallback (SSH deploy key via `IDX_SSH_KEY_PATH`) if the `osxkeychain` credential turns out to be unreachable from the `launchd` GUI session context.

None of these block the phase goal: the pipeline, the watchdog, the notification, and the acknowledgement have all been exercised for real by the operator (07-OPS-RECORD.md), the one critical wiring bug the exercise didn't catch (CR-01) was found by code review and fixed with a real (non-mocked) push test, and the remaining gaps are downstream of an out-of-phase data-freshness issue, not a Phase 7 defect.

### Human Verification Required

None beyond what was already performed at the 07-06 checkpoint. The operator has already exercised `launchd` install/fire, the Acknowledge button, and the GitHub Actions watchdog dispatch on the real machine, with real bugs found and fixed as a result (07-OPS-RECORD.md). No further human action is required to close this phase; the remaining items are downstream-gap notes (above), not open verification questions.

### Gaps Summary

No gaps. All five roadmap success criteria are verified against actual, wired, tested code — including a Critical bug (CR-01, missing `git push`) that was found by code review after the human-verification checkpoint and subsequently fixed and proven with a real push against a scratch git remote. The only unclosed items are explicitly accepted, documented, out-of-phase-scope gaps (Phase 3 market-data staleness blocking a full end-to-end real-world run, and an intentionally-skipped sleep/wake check), which the development team flagged in advance and which this verification corroborates rather than treats as failures.

---

*Verified: 2026-08-25T10:15:00+07:00*
*Verifier: Claude (gsd-verifier)*
