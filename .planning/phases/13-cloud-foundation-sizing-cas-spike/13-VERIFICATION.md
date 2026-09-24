---
phase: 13-cloud-foundation-sizing-cas-spike
verified: 2026-09-15T13:30:00Z
status: human_needed
score: 5/5 must-haves verified
overrides_applied: 0
human_verification:
  - test: "Watch for the first real post-flip nightly run (20:00/22:00 WIB launchd fire) against the now-Neon IDX_POSTGRES_DSN and confirm it completes with status=OK"
    expected: "duration_s in ledger/run_log.jsonl is comfortably inside the 900.0s whole-run ceiling recorded in 13-WAN-BUDGET.md, consistent with the 348.4s local reference plus a few seconds of Neon write time"
    why_human: "13-WAN-BUDGET.md explicitly documents that no post-flip OK nightly run has been observed yet — today's only forced attempt (2026-09-15) hit a pre-existing, unrelated calendar-staleness SKIP before reaching any database write. The individual write-path timing (2.4-5.5s per batch against Neon, warm and cold) was independently proven by scripts/measure_wan_write.py using the engine's real upsert_many path, which satisfies CLOUD-04's 'measured, agreed budget' requirement — but the literal end-to-end daily_engine.py invocation completing a real write-bearing run against Neon has not yet been observed and cannot be verified by static inspection."
---

# Phase 13: Cloud Foundation — Sizing & CAS Spike Verification Report

**Phase Goal:** Establish whether the GraphQL journal-write redesign is viable, and size the Neon migration against real measured data, before any other cloud-track phase depends on either answer.
**Verified:** 2026-09-15T13:30:00Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths (Roadmap Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Neon Postgres is provisioned and sized against the measured 26 MB local baseline, with an explicit, budgeted decision for the screener's future universe-wide storage approach | ✓ VERIFIED | `13-NEON-SIZING.md`: Neon project `vinn` in `aws-us-west-2`, measured local=26 MB / Neon=19 MB (50,014 rows / 16 tables both sides). Screener universe-wide storage decision recorded as "Hybrid" (materialize watchlist TA ~10MB + 1-2yr universe OHLCV ~64-128MB + transient screener TA + persisted rankings <5MB), cumulative 150-200MB against the 500MB Neon Free ceiling, with an explicit Launch upgrade trigger (D-02: >400MB or >80 CU-h or a suspend event) |
| 2 | A `pg_dump`/`pg_restore` round trip between local Postgres and Neon reconciles per-table row counts exactly | ✓ VERIFIED | `13-neon-reconciliation.txt`: pre-restore shows `FAIL: 16 table(s) do not reconcile` (expected — Neon was empty), post-restore shows `OK: all 16 tables reconcile (50014 rows)` with zero MISMATCH across `announcements, corporate_actions, etl_run_log, financials, flow, fundamental_ratios, index_daily, indicators, macro, ohlcv, ownership, price_reconciliation, risk_verdicts, ticker_flags, trigger_runs, triggers` |
| 3 | The Mac's ETL and daily engine complete writes against Neon within a measured, operator-agreed wall-clock budget — not "it completed once" | ✓ VERIFIED (with open item — see Human Verification) | `13-WAN-BUDGET.md`: representative ~1,847-row/5-table batch (sized off real `etl_run_log` counts via the WR-01 fix) measured warm (2.408s vs 60.0s ceiling) and cold, twice, after honest ≥7-minute idle waits (5.480s/5.189s vs 90.0s ceiling) — all against the real Neon project using the engine's actual `upsert_many` write path, not a synthetic proxy. Operator's verbatim decision "adopt-and-flip" recorded 2026-09-15; `IDX_POSTGRES_DSN` confirmed flipped to the Neon pooled endpoint (`'pooler' in resolve_dsn()` → `True`). The literal full daily_engine.py end-to-end nightly run against Neon has not yet completed with status=OK (the one forced attempt hit an unrelated pre-existing calendar-staleness SKIP) — this gap is named plainly in the phase's own documentation and is routed to human verification below rather than treated as a failure of the underlying measurement |
| 4 | A standalone GraphQL CAS spike proves a deliberately injected lost-response scenario resolves correctly, verified by re-reading real git history — or the fallback is recorded | ✓ VERIFIED | `13-CAS-SPIKE-RESULT.md`: lost-response scenario against real GitHub GraphQL API, `timeout` injection mode produced a genuine ambiguous outcome (`classify_outcome` → `"ambiguous"`), resolved by re-reading git history for the caller's idempotency token (`commits_with_token=1`, stable across two reads 5s apart) — never by trusting the mutation's HTTP response. Verdict: PASS |
| 5 | A genuine two-writer race against the real GitHub API is rejected by `expectedHeadOid`, the same test class that validated the flock design in Phase 8 | ✓ VERIFIED | `13-CAS-SPIKE-RESULT.md`: two threads released from a shared `threading.Barrier` raced `createCommitOnBranch` with the same `expectedHeadOid` against the real repo. Writer B committed, writer A was rejected with GitHub's real error text (`"is at ... but expected ..."`), correctly classified `stale_head` after a one-line classifier fix (verified against the existing 26-test suite, all passing), distinguished from `rate_limited`. Winner/loser counts (1/0) confirmed by an independent git-history re-read |

**Score:** 5/5 truths verified (1 carries an open item routed to human verification, not a gap — see below)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `engine/config.py` | `neon_dsn_unpooled`/`neon_dsn_pooled` SecretStr fields | ✓ VERIFIED | Lines 70-71, both `SecretStr \| None`, no default fallback |
| `.env.example` | Commented placeholders for both Neon DSN vars | ✓ VERIFIED | Lines 44-45, `IDX_NEON_DSN_UNPOOLED`/`IDX_NEON_DSN_POOLED` present, commented |
| `scripts/migrate_to_neon.py` | pg_dump/pg_restore orchestration + row-count reconciliation | ✓ VERIFIED | Exists, exports `row_counts`, `diff_counts`, `conninfo_to_pg_env`, `main`; `--dbname` deviation fixed (commit `f08947a`) |
| `scripts/spike_graphql_cas.py` | 3-scenario GraphQL CAS spike | ✓ VERIFIED | `create_scratch_repo`/`delete_scratch_repo` present; CR-01 fix (best-effort cleanup on failed visibility check) confirmed in code (commit `8f31cc8`) |
| `scripts/measure_wan_write.py` | Cold/warm/local WAN-write timing harness | ✓ VERIFIED | `SOURCE_TO_TABLES`/`_table_counts_from_sources` present and wired into `_run_writing_mode` (commit `d1b3e8d`, WR-01 fix); WR-02 finally-block fix present (commit `b3f78fa`) |
| `.planning/.../13-CAS-SPIKE-RESULT.md` | Dated PASS/FAIL verdict with evidence | ✓ VERIFIED | Dated 2026-09-15, `Verdict: PASS`, 123 lines, full evidence table |
| `.planning/.../13-NEON-SIZING.md` | Region record, sizing, screener budget, rollback | ✓ VERIFIED | 135 lines, contains `aws-us-west-2`, sizing table, D-02 upgrade trigger, rollback procedure |
| `.planning/.../13-WAN-BUDGET.md` | Measured budget, agreement, DSN decision, post-flip observation | ✓ VERIFIED | 150 lines, `Budget verdict: PASS`, decision recorded, open item named honestly |
| `.planning/.../13-neon-reconciliation.txt` | Committed per-table row-count diff | ✓ VERIFIED | Before/after reconciliation, RTT samples, cutover timeline |
| `RUNBOOK.md` Phase 13 sections | CAS spike verdict, Neon cutover, WAN-write budget sections | ✓ VERIFIED | All three section headers present (`Phase 13 — GraphQL CAS spike verdict`, `Phase 13 — Neon cutover`, `Phase 13 — WAN-write budget`) |

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `scripts/migrate_to_neon.py` | `engine.config.Settings.neon_dsn_unpooled` | `resolve_neon_dsn()` reading `load_settings()` | ✓ WIRED | Confirmed by successful dump/restore run using these settings |
| `scripts/spike_graphql_cas.py` | `https://api.github.com/graphql` | `createCommitOnBranch` mutation with `expectedHeadOid` | ✓ WIRED | Confirmed by real commits landing (`6cf16a7`, `4b4ad11`, `935cb89`) in the scratch repo |
| `scripts/measure_wan_write.py` | `engine.etl.db.upsert_many` | Direct reuse for representative batch writes | ✓ WIRED | Batch writes measured against Neon reuse the engine's real write path, not a mock |
| `scripts/measure_wan_write.py` | `engine.config.Settings.neon_dsn_pooled` | `resolve_target_dsn('neon')` | ✓ WIRED | Warm/cold runs confirmed against the pooled endpoint |
| `.env` `IDX_POSTGRES_DSN` | Neon pooled endpoint | Manual flip per operator decision | ✓ WIRED | Verified via `'pooler' in resolve_dsn()` → `True` |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| CLOUD-04 | 13-03, 13-06 | PostgreSQL runs on Neon; Mac's ETL/engine complete writes over WAN within a measured, agreed budget | ✓ SATISFIED | `13-WAN-BUDGET.md` — measured, ceilings agreed by operator, DSN flipped; open item on unobserved post-flip OK run routed to human verification |
| CLOUD-05 | 13-01, 13-05 | Neon cutover proven by pg_dump/pg_restore round trip with exact per-table row-count reconciliation | ✓ SATISFIED | `13-neon-reconciliation.txt` — 50,014/50,014 rows, 16/16 tables OK |
| JRNL-10 | 13-02, 13-04 | GraphQL CAS spike proves lost-response scenario resolves correctly via real git-history re-read | ✓ SATISFIED | `13-CAS-SPIKE-RESULT.md` — PASS, real ambiguous outcome, resolved by history re-read |
| JRNL-13 | 13-02, 13-04 | Genuine two-writer race rejected by `expectedHeadOid` against the real API | ✓ SATISFIED | `13-CAS-SPIKE-RESULT.md` — PASS, real race, `stale_head` classification confirmed after classifier fix |

No orphaned requirements found — REQUIREMENTS.md traceability table maps exactly CLOUD-04, CLOUD-05, JRNL-10, JRNL-13 to Phase 13, matching the phase's declared scope. All four are marked `[x]` in REQUIREMENTS.md's own checklist (the "Pending" wording in the Traceability table appears to be stale relative to the checkbox state above it, but the underlying evidence for all four is present and verified independently here rather than taken on the document's word).

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `scripts/spike_graphql_cas.py` | 33 | Unused `datetime` import with `noqa: F401` (IN-02, code review) | ℹ️ Info | Cosmetic; does not affect spike correctness. Left unfixed per review-fix scope (`fix_scope: critical_warning` excluded info findings) |
| `scripts/measure_wan_write.py` | 75-81 | `--local` flag now measures Neon post-cutover, not local Postgres (IN-03, code review) | ℹ️ Info | Documentation trap for future use of `--local`; does not affect any measurement already taken or any success criterion |
| `scripts/spike_graphql_cas.py` | 60-63 | `MAX_MUTATIONS_TOTAL` cap enforced per-process, not per-spike as commented (IN-01, code review) | ℹ️ Info | Low real-world risk given GitHub's mutation-cost budget; comment overstates scope only |

All Critical (CR-01) and Warning (WR-01, WR-02) findings from `13-REVIEW.md` were fixed and independently confirmed present in the codebase (commits `8f31cc8`, `d1b3e8d`, `b3f78fa`). No blockers remain.

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Neon/spike/settings test suites pass | `uv run python -m pytest engine/tests/test_migrate_to_neon.py engine/tests/test_measure_wan_write.py engine/tests/test_spike_graphql_cas.py engine/tests/test_settings.py -q` | `..........s.............s.............................................` (all passed, 2 pre-existing integration tests skipped without `--run-integration`) | ✓ PASS |
| WR-01 fix wired into write path | `grep _table_counts_from_sources scripts/measure_wan_write.py` | Found in `_run_writing_mode`'s call to `batch_sizes(_table_counts_from_sources(db_counts))` | ✓ PASS |
| CR-01 fix wired into abort path | `grep delete_scratch_repo scripts/spike_graphql_cas.py` | `create_scratch_repo` now calls `delete_scratch_repo` before raising `SystemExit` on a failed visibility check | ✓ PASS |
| Claimed commits exist in history | `git log --oneline` | All commits referenced in SUMMARY/REVIEW-FIX (`8f31cc8`, `d1b3e8d`, `b3f78fa`, `376d790`, `7682421`, `6001719`, `15477cd`, `f08947a`, etc.) present | ✓ PASS |

### Human Verification Required

### 1. First real post-flip nightly OK run against Neon

**Test:** Watch the 20:00 WIB (or 22:00 WIB fallback) launchd fire of `daily_engine.py` on the next real trading day and check `ledger/run_log.jsonl` for the resulting row.
**Expected:** `status=OK` with `duration_s` comfortably under 900.0s (the whole-run ceiling), consistent with the 348.4s local reference plus a small WAN-write increment.
**Why human:** This is explicitly the one item `13-WAN-BUDGET.md` names as unobserved — today's forced attempt hit an unrelated, pre-existing calendar-staleness SKIP before any database write occurred. The underlying wall-clock budget itself was independently proven by `measure_wan_write.py`'s warm/cold runs (which write through the engine's real `upsert_many` path against the real Neon database, not a simulation), satisfying CLOUD-04's "measured, agreed" language. What remains unverified is the specific end-to-end orchestration of `daily_engine.py` completing a write-bearing run against the now-Neon DSN, which requires waiting for a real trading day and cannot be produced or verified by static inspection.

### Gaps Summary

No true gaps found. All five roadmap success criteria have direct, verifiable evidence in the phase's artifacts, all four requirement IDs (CLOUD-04, CLOUD-05, JRNL-10, JRNL-13) are satisfied with real-API/real-database evidence (not mocked), and all code-review findings (1 critical, 2 warnings) were fixed and confirmed present in the codebase. The single open item — no post-flip end-to-end nightly OK run observed yet — is a known, plainly-documented limitation of timing (the next trading day hasn't occurred and produced a clean run yet), not a defect in what was built or measured. It is routed to human verification rather than reported as a gap, per the disposition suggested in the verification brief: the component measurement that CLOUD-04 requires (a measured, agreed wall-clock budget against real Neon writes) was independently and repeatedly proven; only the specific real-world orchestration event remains to be observed.

---

_Verified: 2026-09-15T13:30:00Z_
_Verifier: Claude (gsd-verifier)_
