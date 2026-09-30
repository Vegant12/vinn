---
phase: 16
slug: idx-journal-to-cloud-run-graphqlbackend-cutover
status: draft
nyquist_compliant: true
wave_0_complete: false
created: 2026-09-30
---

# Phase 16 — Validation Strategy

> Per-phase validation contract. Full requirement-to-test map lives in 16-RESEARCH.md § Validation Architecture.

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest >= 9.1.1 (`--strict-markers`, `testpaths=engine/tests`) |
| **Config file** | `pyproject.toml` `[tool.pytest.ini_options]` |
| **Quick run command** | `uv run pytest engine/tests/test_journal_backend.py engine/tests/test_graphql_backend.py engine/tests/test_idx_journal_writes.py engine/tests/test_idx_journal_reads.py engine/tests/test_idx_journal_auth.py engine/tests/test_idx_journal_server_startup.py -x -q` |
| **Full suite command** | `uv run pytest -x && uv run ruff check engine/ mcp_servers/ && uv run mypy` |
| **Estimated runtime** | ~60 seconds |

## Sampling Rate

- **After every task commit:** quick run command + ruff + mypy
- **After every plan wave:** full suite command
- **Before `/gsd-verify-work`:** full suite green plus live evidence
- **Max feedback latency:** 60 seconds

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------------|-----------|-------------------|-------------|--------|
| 16-01-01 | 01 | 1 | JRNL-11 | probe harness never mutates production; paths in GraphQL variables | lint + static | `uv run ruff check scripts/probe_graphql_journal.py` | ❌ W0 | ⬜ pending |
| 16-01-02 | 01 | 1 | JRNL-11 | PATs only in Secret Manager (checkpoint) | manual + CLI | `gcloud secrets describe vinn-idx-journal-github-token --project=vinn-idx` | n/a | ⬜ pending |
| 16-01-03 | 01 | 1 | JRNL-11, JRNL-12 | A1-A9 verdicts recorded, no token leak | live probe | `grep -q "\| A3" 16-PROBE-RESULT.md && ! grep -rE "github_pat_\|ghp_" .` | ❌ W0 | ⬜ pending |
| 16-02-01 | 02 | 1 | JRNL-11 | path validator; uuid4 idem token in headline; blob hash parity vs git | unit (tdd) | `uv run pytest engine/tests/test_journal_paths.py engine/tests/test_journal_message.py -q` | ❌ W0 | ⬜ pending |
| 16-02-02 | 02 | 1 | JRNL-12 | bytes render parity (thesis, ledger, conviction scale) | unit (tdd) | `uv run pytest engine/tests/test_frontmatter_bytes.py engine/tests/test_ledger_store.py -q` | ❌ W0 | ⬜ pending |
| 16-03-01 | 03 | 1 | JRNL-11 | shared auth; idx-data unchanged | unit | `uv run pytest engine/tests/test_idx_data_auth.py -q` | ✅ | ⬜ pending |
| 16-03-02 | 03 | 1 | JRNL-11 | D-05/D-06 allowlist fail-closed, numeric sub, pinned redirect URIs | unit | `uv run pytest engine/tests/test_idx_journal_auth.py -q` | ❌ W0 | ⬜ pending |
| 16-04-01 | 04 | 1 | JRNL-11 | PAT only as --set-secrets ref; per-service verifier (CLOUD-06) | unit | `uv run pytest engine/tests/test_cloud_run_deploy_scripts.py engine/tests/test_verify_cloud_run_scripts.py -q` | ✅ | ⬜ pending |
| 16-04-02 | 04 | 1 | JRNL-11 | journal KV table provisioned; secrets inventoried | unit + grep | `uv run pytest engine/tests/test_cloud_run_deploy_scripts.py -q` | ✅ | ⬜ pending |
| 16-05-01 | 05 | 2 | JRNL-11 | Protocol read contract; D-10 docstring | static | `uv run mypy engine/journal/backend.py` | ✅ | ⬜ pending |
| 16-05-02 | 05 | 2 | JRNL-11 | local reads never fetch/lock; dirty-path guard | contract (tdd) | `uv run pytest engine/tests/test_journal_backend.py -q` | ✅ | ⬜ pending |
| 16-06-01 | 06 | 3 | JRNL-11 | FakeGitHub reproduces stale/lost/rate-limit/truncation | static | `uv run mypy engine/tests/fake_github.py` | ❌ W0 | ⬜ pending |
| 16-06-02 | 06 | 3 | JRNL-11 | variable-bound reads; truncation/hash-mismatch fail loud; token redacted | unit (tdd) | `uv run pytest engine/tests/test_graphql_backend.py -k "read or head or list_dir or probe" -q` | ❌ W0 | ⬜ pending |
| 16-06-03 | 06 | 3 | JRNL-11, JRNL-12 | one mutation per attempt; stale -> CASConflict; idem resolution; rate limit never conflict | unit (tdd) | `uv run pytest engine/tests/test_graphql_backend.py -q` | ❌ W0 | ⬜ pending |
| 16-07-01 | 07 | 4 | JRNL-11 | http refuses start without PAT/OAuth/allowlist; stdio unchanged | unit + subprocess | `uv run pytest engine/tests/test_idx_journal_backends.py engine/tests/test_idx_journal_server_startup.py -q` | ❌ W0 | ⬜ pending |
| 16-07-02 | 07 | 4 | JRNL-11 | D-04 graphql health probes never mutate | unit | `uv run pytest engine/tests/test_journal_health.py -q` | ✅ | ⬜ pending |
| 16-08-01 | 08 | 4 | JRNL-11 | contract suite on local/fake/live; live opt-in | contract | `uv run pytest engine/tests/test_journal_backend.py -q` | ✅ | ⬜ pending |
| 16-08-02 | 08 | 4 | JRNL-11, JRNL-12 | real-API race, lost response, blob parity, multi-file single mutation | live | `uv run pytest engine/tests/test_journal_backend.py engine/tests/test_graphql_backend_live.py --run-live -q` (PAT via gcloud) | ❌ W0 | ⬜ pending |
| 16-09-01 | 09 | 5 | JRNL-11 | reads via backend only; path guard kept; uncommitted invisible (D-10) | integration | `uv run pytest engine/tests/test_idx_journal_reads.py -q` | ✅ | ⬜ pending |
| 16-09-02 | 09 | 5 | JRNL-11 | SC #1 reads with no disk; local/graphql parity | integration (fake) | `uv run pytest engine/tests/test_idx_journal_http_backend.py -q` | ❌ W0 | ⬜ pending |
| 16-10-01 | 10 | 6 | JRNL-11 | idem token per call; push-strict rollback; no overwrite of dirty files | integration | `uv run pytest engine/tests/test_idx_journal_writes.py -q` | ✅ | ⬜ pending |
| 16-10-02 | 10 | 6 | JRNL-12 | commit_decision exactly one mutation with both files; failures leave zero commits | integration (fake) | `uv run pytest engine/tests/test_idx_journal_http_backend.py -k commit_decision_single_mutation -q` | ❌ W0 | ⬜ pending |
| 16-11-01 | 11 | 7 | JRNL-11, JRNL-12 | all four write tools with no disk (SC #1); writes.py single path | integration (fake) | `uv run pytest engine/tests/test_idx_journal_http_backend.py -k all_write_tools_without_disk -q` | ❌ W0 | ⬜ pending |
| 16-11-02 | 11 | 7 | JRNL-11 | RUNBOOK documents operation, refusals, rotation, rollback, SC #4 | static | `uv run pytest engine/tests/test_phase8_coverage.py -q` | ✅ | ⬜ pending |
| 16-12-01 | 12 | 8 | JRNL-11 | OAuth App secret in Secret Manager (checkpoint) | manual + CLI | `gcloud secrets describe vinn-idx-journal-github-oauth-client-secret --project=vinn-idx` | n/a | ⬜ pending |
| 16-12-02 | 12 | 8 | JRNL-11 | OAuth gate 401; no plaintext secrets; idx-data still healthy | live | `uv run python scripts/verify_oauth_gate.py https://idx-journal-323878773208.us-west1.run.app` | ✅ | ⬜ pending |
| 16-12-03 | 12 | 8 | JRNL-11 | allowlist denies non-listed identity on write-capable server | live (checkpoint) | `gcloud logging read '... "idx-journal authz denied"' \| grep 135119143` | n/a | ⬜ pending |
| 16-13-01 | 13 | 9 | JRNL-11 | real allowlist live | live | `uv run python scripts/verify_no_plaintext_secrets.py --service idx-journal --region us-west1 --project vinn-idx` | ✅ | ⬜ pending |
| 16-13-02 | 13 | 9 | JRNL-11 | remote write lands with idem token; stale tokens refused; Mac fast-forwards | live (checkpoint) | `git log origin/main -3 --format=%s \| grep -c "\[idem:"` | n/a | ⬜ pending |
| 16-13-03 | 13 | 9 | JRNL-11 | rollback via ingress internal; Mac stdio unaffected | live | `uv run python scripts/verify_oauth_gate.py https://idx-journal-323878773208.us-west1.run.app --expect-unreachable` | ✅ | ⬜ pending |

*Planner fills task IDs. Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

## Wave 0 Requirements

- [ ] `engine/tests/test_graphql_backend.py` — classifier, token, ambiguous resolution, blob-hash parity (16-06)
- [ ] `engine/tests/test_journal_backend.py` — `local`/`fake`/`graphql` params; `live` marker + `--run-live` (16-05, 16-08)
- [ ] `engine/tests/test_idx_journal_auth.py` (16-03), `test_idx_journal_http_backend.py` (16-09..16-11)
- [ ] Reusable in-memory fake GitHub `engine/tests/fake_github.py` (16-06), validated against the live contract test (16-08)
- [ ] Live probes settling research assumptions A1, A2, A3, A5, A6, A7, A8, A9 (16-01, before any backend code)

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| PAT and OAuth App creation | JRNL-11 | Browser-only GitHub steps | Operator creates fine-grained PAT (Contents RW, single repo) and OAuth App |
| Real write via remote connector; Mac clone fast-forwards | JRNL-11 | Needs live Cloud Run + connector | `append_event` REVIEW row, then confirm Mac clone fast-forward; run `verify_oauth_gate.py` |

## Validation Sign-Off

- [x] All tasks have automated verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 60s (live tests excluded; opt-in via --run-live)
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
