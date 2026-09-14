---
phase: 13
slug: cloud-foundation-sizing-cas-spike
status: draft
nyquist_compliant: false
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
| 13-01-0N | 01 | 0 | CLOUD-05 | V2/V6 credential handling | Neon DSN sourced from `Settings`, never hardcoded | unit | `uv run pytest engine/tests/test_config.py -q` | ❌ W0 | ⬜ pending |
| 13-0N-0N | TBD | 1 | CLOUD-05 | — | `pg_dump`/`pg_restore` round trip reconciles per-table row counts exactly | integration (one-time, real Neon) | `uv run python scripts/migrate_to_neon.py --verify-only` | ❌ W0 | ⬜ pending |
| 13-0N-0N | TBD | 1 | CLOUD-04 | — | WAN-write completes within the measured, agreed budget | integration (one-time timing + repeatable smoke) | `uv run python scripts/measure_wan_write.py --cold` / `--warm` | ❌ W0 | ⬜ pending |
| 13-0N-0N | TBD | 1 | JRNL-10 | Pitfall 4 (PITFALLS.md) | Lost-response scenario resolves correctly, verified by git-history re-read | manual-only (standalone spike, real GitHub API, throwaway repo) | `uv run python scripts/spike_graphql_cas.py --scenario lost-response` | ❌ W0 | ⬜ pending |
| 13-0N-0N | TBD | 1 | JRNL-13 | Pitfall 4 (PITFALLS.md) | Genuine two-writer race rejected by `expectedHeadOid` | manual-only (standalone spike, real GitHub API, throwaway repo), mirrors `engine/tests/test_idx_journal_cas.py`'s threading-based race test | `uv run python scripts/spike_graphql_cas.py --scenario two-writer-race` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

*Exact task IDs are assigned by the planner; this table's Requirement/Test-Type/Command columns are the binding contract regardless of final numbering.*

---

## Wave 0 Requirements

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

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references (3 scripts + 1 result artifact)
- [ ] No watch-mode flags
- [ ] Feedback latency < 180s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
