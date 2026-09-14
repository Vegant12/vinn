---
phase: 13
slug: cloud-foundation-sizing-cas-spike
status: planned
nyquist_compliant: true
wave_0_complete: false
created: 2026-09-14
---

# Phase 13 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (existing project standard) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` — `testpaths = ["engine/tests"]`, `--strict-markers`, existing `integration` marker gated by `--run-integration` |
| **Quick run command** | `uv run pytest engine/tests/ -q` |
| **Full suite command** | `uv run pytest engine/tests/ -q --run-integration` (requires `docker compose up -d postgres`) |
| **Estimated runtime** | ~30s quick / ~2-3 min full (excludes the one-time, real-network CAS spike and Neon cutover, which are not per-push CI jobs) |

This phase's work splits between (a) automatable pytest-style tests for the Neon reconciliation logic, and (b) a standalone spike script whose PASS/FAIL verdict is inherently a one-time, manually-run artifact — a live network CAS race against the real GitHub API is not something to run on every CI push. Treat the spike as a documented, reproducible SCRIPT with a recorded result artifact (`13-CAS-SPIKE-RESULT.md`), not a permanent CI test — this matches PITFALLS.md's own framing (a pre-cutover gate, not a per-push CI job) and GitHub's rate limits (5,000 points/hour; mutations at 5 points each).

---

## Sampling Rate

- **After every task commit:** Run `uv run pytest engine/tests/ -q`. For the Neon migration scripts, use their `--dry-run`/`--verify-only` (read-only) modes, safe to run repeatedly during development.
- **After every plan wave:** Run `uv run pytest engine/tests/ -q --run-integration` (against local Postgres 18 via docker compose).
- **Before `/gsd-verify-work`:** Full suite must be green, AND the actual `pg_dump`/`pg_restore` cutover + row-count reconciliation, the WAN-write timing runs, and the CAS spike must each have been run exactly once, deliberately, as a scheduled operator action — not as an automated gate.
- **Max feedback latency:** 180 seconds (full suite, excluding the one-time real-network operations).

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 13-01-T1 | 01 | 1 | CLOUD-05 | T-13-01 | Neon DSNs sourced from `Settings` as `SecretStr`, never hardcoded, masked in repr | unit | `uv run pytest engine/tests/test_settings.py -q` | ➕ created by this task | ⬜ pending |
| 13-01-T2 | 01 | 1 | CLOUD-05 | T-13-02 | Neon password passed via `PGPASSWORD` env, never argv | smoke | `uv run python scripts/migrate_to_neon.py --help && uv run ruff check scripts/migrate_to_neon.py` | ➕ created by this task | ⬜ pending |
| 13-01-T3 | 01 | 1 | CLOUD-05 | T-13-02, T-13-03 | Row-count diff catches every mismatch shape; password provably absent from argv | unit | `uv run pytest engine/tests/test_migrate_to_neon.py -q` | ➕ created by this task | ⬜ pending |
| 13-02-T1 | 02 | 1 | JRNL-10, JRNL-13 | T-13-07, T-13-09 | PAT redacted from all logs; scratch repo verified PRIVATE on create | unit | `uv run pytest engine/tests/test_spike_graphql_cas.py -q` | ➕ created by this task | ⬜ pending |
| 13-02-T2 | 02 | 1 | JRNL-10 | Pitfall 4 (PITFALLS.md) | Ambiguous outcome resolved by history re-read BEFORE any retry decision | unit | `uv run pytest engine/tests/test_spike_graphql_cas.py -q` | ✅ (T1) | ⬜ pending |
| 13-02-T3 | 02 | 1 | JRNL-13 | T-13-11, Pitfall 5 | Stale-head rejection distinguished from secondary rate limit by parsed error class | unit | `uv run pytest engine/tests/test_spike_graphql_cas.py -q` | ✅ (T1) | ⬜ pending |
| 13-03-T1 | 03 | 2 | CLOUD-04 | T-13-14 | Synthetic rows are `ZZWAN*`/`wan_measure`/year-1900 tagged and fully deletable | unit | `uv run pytest engine/tests/test_measure_wan_write.py -q` | ➕ created by this task | ⬜ pending |
| 13-03-T2 | 03 | 2 | CLOUD-04 | T-13-16, T-13-37 | Pooled-endpoint guard; `--cold` refuses a dishonest warm sample | unit + integration | `uv run pytest engine/tests/test_measure_wan_write.py -q` | ✅ (T1) | ⬜ pending |
| 13-03-T3 | 03 | 2 | CLOUD-04 | T-13-14 | Local baseline measured for real; zero synthetic rows survive | integration (local Postgres) | `uv run python scripts/measure_wan_write.py --baseline && uv run python scripts/measure_wan_write.py --local` + synthetic-row count query = 0 | ✅ (T1/T2) | ⬜ pending |
| 13-04-T1 | 04 | 2 | JRNL-10, JRNL-13 | T-13-21 | Scratch repo is verifiably PRIVATE before any mutation | manual-run + automated assertion | `gh repo view Vegant12/vinn-cas-spike --json visibility,isPrivate` = `PRIVATE true` | n/a (external resource) | ⬜ pending |
| 13-04-T2 | 04 | 2 | JRNL-10, JRNL-13 | T-13-19, T-13-20 | Fine-grained PAT sees only the scratch repo; 404 on `Vegant12/vinn` | checkpoint + automated assertion | scoped-PAT curl pair (200 on spike repo, 404 on vinn) + `git grep -q "github_pat_"` returns nothing | n/a (credential) | ⬜ pending |
| 13-04-T3 | 04 | 2 | JRNL-10, JRNL-13 | T-13-22, T-13-23 | Verdict derived from git history re-read; scratch repo provably deleted | manual-only (real GitHub API, throwaway repo) | `scripts/spike_graphql_cas.py --scenario {baseline,lost-response,two-writer-race}` then verdict/deletion assertions | ➕ `13-CAS-SPIKE-RESULT.md` created here | ⬜ pending |
| 13-05-T1 | 05 | 3 | CLOUD-05 | T-13-26, T-13-30 | Both Neon DSNs load as SecretStr; `.env` 0600 and untracked; unpooled is not `-pooler.` | checkpoint + automated assertion | `uv run python -c "from engine.config import load_settings; ..."` + `stat -f '%Lp' .env` = 600 | n/a (console action) | ⬜ pending |
| 13-05-T2 | 05 | 3 | CLOUD-05 | T-13-28, T-13-29 | `pg_dump`/`pg_restore` round trip reconciles per-table row counts exactly | integration (one-time, real Neon) | `uv run python scripts/migrate_to_neon.py --verify-only` | ✅ (13-01) | ⬜ pending |
| 13-05-T3 | 05 | 3 | CLOUD-05 | T-13-26 | Region, sizing, screener budget and rollback recorded without leaking credentials | doc assertion | `grep` for `aws-us-west-2` / `us-west1` / `400 MB` / `80 CU-h` in `13-NEON-SIZING.md`; `Phase 13 — Neon cutover` in RUNBOOK.md | ➕ created by this task | ⬜ pending |
| 13-06-T1 | 06 | 4 | CLOUD-04 | T-13-34, T-13-37 | Warm + two honest cold samples; zero synthetic rows left in Neon; CLOUD-05 still reconciles | integration (one-time timing, real Neon) | `uv run python scripts/measure_wan_write.py --warm` / `--cold` + Neon synthetic-row count = 0 + `migrate_to_neon.py --verify-only` | ✅ (13-03) | ⬜ pending |
| 13-06-T2 | 06 | 4 | CLOUD-04 | T-13-36 | Operator agreement is recorded, not assumed; rollback target still present | checkpoint + automated assertion | warm/cold summary rows present in `13-wan-write-log.jsonl` + `docker compose ps postgres` | ✅ (13-03) | ⬜ pending |
| 13-06-T3 | 06 | 4 | CLOUD-04 | T-13-35 | Post-decision nightly run inside the whole-run ceiling, or rollback executed and recorded | integration (one real nightly run) | `uv run pytest engine/tests/ -q` + `**Budget verdict:**` line present + `ledger/run_log.jsonl` `duration_s` check | ➕ `13-WAN-BUDGET.md` created here | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

*Task IDs assigned by the planner 2026-09-14. Deviation from the draft: the draft named `engine/tests/test_config.py` for the Settings test; that file does not exist in this repository — the established file is `engine/tests/test_settings.py`, which plan 13-01 extends. The Requirement/Test-Type columns are otherwise unchanged.*

---

## Wave 0 Requirements

All four Wave 0 gaps are created inside this phase's own plans — no task references a `MISSING`
command that nothing creates:

- [x] `scripts/migrate_to_neon.py` — created by plan 13-01 Task 2 (wave 1), consumed by 13-05 Task 2 (wave 3)
- [x] `scripts/measure_wan_write.py` — created by plan 13-03 Tasks 1–2 (wave 2), consumed by 13-06 Task 1 (wave 4)
- [x] `scripts/spike_graphql_cas.py` — created by plan 13-02 Tasks 1–3 (wave 1), consumed by 13-04 Task 3 (wave 2)
- [x] `13-CAS-SPIKE-RESULT.md` — produced by plan 13-04 Task 3 (wave 2)
- [x] `engine/config.py` Neon DSN extension — plan 13-01 Task 1 (wave 1), the earliest task in the phase

Original draft list, retained for traceability:

- [ ] `scripts/migrate_to_neon.py` — cutover orchestration + row-count reconciliation (CLOUD-05)
- [ ] `scripts/measure_wan_write.py` — cold/warm WAN-write timing harness (CLOUD-04)
- [ ] `scripts/spike_graphql_cas.py` — standalone CAS spike, 3 scenarios (baseline, lost-response, two-writer-race) (JRNL-10, JRNL-13)
- [ ] `.planning/phases/13-cloud-foundation-sizing-cas-spike/13-CAS-SPIKE-RESULT.md` — the dated PASS/FAIL verdict artifact itself, a required deliverable, not a test file
- [ ] No existing test file covers any of the above — all three scripts and the result artifact are net-new for this phase

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|--------------------|
| Lost-response scenario resolves correctly on real GitHub API | JRNL-10 | Requires a live, disposable GitHub repo and a deliberately injected network failure against the real GraphQL endpoint — not mockable without losing the exact ambiguous-outcome behavior under test | Run `scripts/spike_graphql_cas.py --scenario lost-response`; verify via `gh api` / GraphQL history query that exactly one commit landed with the expected idempotency token; record PASS/FAIL in `13-CAS-SPIKE-RESULT.md` |
| Genuine two-writer race rejected by `expectedHeadOid` | JRNL-13 | Requires two concurrent processes racing against the real GitHub API; a mock cannot reproduce GitHub's actual stale-head rejection semantics | Run `scripts/spike_graphql_cas.py --scenario two-writer-race`; confirm one writer succeeds and the other receives the expected stale-`expectedHeadOid` error; record result in `13-CAS-SPIKE-RESULT.md` |
| `pg_dump`/`pg_restore` cutover against real Neon | CLOUD-05 | Requires an actual Neon-provisioned database and real network conditions; a local-only test cannot validate the operator's live migration | Run `scripts/migrate_to_neon.py --verify-only` after cutover; confirm per-table row counts match exactly between source and Neon |
| WAN-write wall-clock budget | CLOUD-04 | Requires measuring real network latency to Neon from the Mac's actual ETL/engine environment; cannot be simulated locally | Run `scripts/measure_wan_write.py --cold` and `--warm`; compare against the operator-agreed budget derived from the `etl_run_log` local baseline |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies — all 18 tasks across 6 plans carry an `<automated>` command, including the three checkpoint tasks
- [x] Sampling continuity: no 3 consecutive tasks without automated verify — every task has one
- [x] Wave 0 covers all MISSING references (3 scripts + 1 result artifact + the `config.py` extension) — each is created in an earlier wave than any task that consumes it
- [x] No watch-mode flags — every command terminates
- [x] Feedback latency < 180s — `uv run pytest engine/tests/ -q` is ~30s, full integration suite ~2-3 min; the one-time real-network operations (cutover, cold-idle waits, CAS spike) are deliberately excluded per this document's Test Infrastructure note
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** approved at planning, 2026-09-14 — 6 plans, 4 waves
